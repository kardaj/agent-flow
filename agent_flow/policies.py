"""Explicit policy configuration, anchored to machine settings rather than CLI storage overrides."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.adapters.policy_checks import visibility
from agent_flow.catalog import load_catalog
from agent_flow.storage import Homes, digest, normalize_remote, outside_checkout, project_key

EVENTS = ("review", "commit", "push")
SELECTORS = {"all", "organizations", "repositories", "tags", "visibility"}


def strings(data: dict, key: str) -> tuple[str, ...]:
    items = data.get(key, [])
    if not isinstance(items, list) or any(not isinstance(i, str) or not i.strip() for i in items):
        raise ValueError(f"Expected nonempty strings in {key}")
    return tuple(items)


def glob(pattern: str, position: int) -> re.Pattern[str]:
    parts = pattern.split("/")
    if any(c in pattern for c in "?[]{}\\") or any(p in {"", ".", ".."} or ("**" in p and p != "**") for p in parts):
        raise ValueError(f"Invalid exempt_paths entry {position}")
    expression = ""
    for i, part in enumerate(parts):
        if part == "**":
            expression += r"(?:[^/]+/)*" if i < len(parts) - 1 else ".*"
        else:
            expression += re.escape(part).replace(r"\*", "[^/]*")
            if i < len(parts) - 1:
                expression += "/"
    return re.compile(expression)


@dataclass(frozen=True)
class Identity:
    name: str

    @cached_property
    def tags(self) -> tuple[str, ...]:
        # A tag may be declared by any catalog, including an otherwise unrelated route.
        if not self.name.startswith("github.com/"):
            return ()
        catalog = load_catalog(required=bool(os.environ.get("AGENT_FLOW_REPOS_CONFIG")))
        if catalog is None:
            return ()
        key = self.name.removeprefix("github.com/").casefold()
        matches = [repo for name, repo in catalog.repositories.items() if name.casefold() == key]
        if len(matches) > 1:
            raise ValueError(f"{catalog.path}: ambiguous catalog repository {key}")
        return matches[0].tags if matches else ()

    @cached_property
    def access(self) -> str:
        return visibility(self.name)


@dataclass(frozen=True)
class Selector:
    all: bool
    organizations: tuple[str, ...]
    repositories: tuple[str, ...]
    tags: tuple[str, ...]
    visibility: tuple[str, ...]

    @classmethod
    def parse(cls, data: dict) -> Selector:
        if not isinstance(data, dict) or set(data) - SELECTORS or not isinstance(data.get("all", False), bool):
            raise ValueError("Invalid policy selector")

        def qualify(key: str, count: int) -> tuple[str, ...]:
            result = []
            for item in strings(data, key):
                if len(item.split("/")) == count:
                    item = "github.com/" + item
                if len(item.split("/")) != count + 1 or not re.fullmatch(r"[\w.:-]+(?:/[\w.-]+)+", item):
                    raise ValueError(f"Invalid {key} selector")
                result.append(project_key(item))
            return tuple(result)

        access = strings(data, "visibility")
        if set(access) - {"private", "public", "internal"}:
            raise ValueError("Unknown visibility")
        return cls(
            data.get("all", False),
            qualify("organizations", 1),
            qualify("repositories", 2),
            strings(data, "tags"),
            access,
        )

    def match(self, repo: Identity) -> str:
        if self.all:
            return "all"
        if repo.name in self.repositories:
            return "repository"
        if repo.name.rpartition("/")[0] in self.organizations:
            return "organization"
        if self.tags and set(self.tags).intersection(repo.tags):
            return "tag"
        if self.visibility and repo.access in self.visibility:
            return "visibility"
        return ""


@dataclass(frozen=True)
class Rule:
    home: Path
    name: str
    include: Selector
    exclude: Selector
    events: tuple[str, ...]
    blocking: bool
    instructions: str
    patterns: tuple[re.Pattern[str], ...]
    exemptions: tuple[re.Pattern[str], ...]
    key: str

    @classmethod
    def parse(cls, home: Path, data: dict) -> Rule:
        keys = SELECTORS | {
            "name",
            "exclude",
            "events",
            "enforcement",
            "instructions",
            "forbidden_literals",
            "forbidden_regexes",
            "exempt_paths",
        }
        if (
            not isinstance(data, dict)
            or set(data) - keys
            or not isinstance(data.get("name"), str)
            or not data["name"].strip()
        ):
            raise ValueError("Expected a named policy with supported keys")
        include = Selector.parse({k: v for k, v in data.items() if k in SELECTORS})
        if not any(vars(include).values()):
            raise ValueError("Missing inclusion selector")
        events = strings(data, "events") if "events" in data else EVENTS
        enforcement = data.get("enforcement", "blocking")
        if not events or set(events) - set(EVENTS) or enforcement not in ("blocking", "advisory"):
            raise ValueError("Invalid policy events or enforcement")
        instructions = ""
        if "instructions" in data:
            value = data["instructions"]
            if (
                not isinstance(value, str)
                or Path(value).is_absolute()
                or not (home / value).resolve().is_relative_to(home)
            ):
                raise ValueError("Expected relative instructions within the work home")
            check_policy_storage((home / value).resolve().parent)
            instructions = (home / value).read_text()
            if not instructions.strip():
                raise ValueError("Empty policy instructions")
        try:
            patterns = [re.compile(re.escape(s), re.I) for s in strings(data, "forbidden_literals")]
            patterns.extend(re.compile(s) for s in strings(data, "forbidden_regexes"))
        except re.error as exc:
            raise ValueError("Invalid forbidden_regexes expression") from exc
        if not patterns and not instructions:
            raise ValueError("Missing policy checks")
        return cls(
            home,
            data["name"],
            include,
            Selector.parse(data.get("exclude", {})),
            events,
            enforcement == "blocking",
            instructions,
            tuple(patterns),
            tuple(glob(value, i) for i, value in enumerate(strings(data, "exempt_paths"), start=1)),
            digest(repr((home, data, instructions))),
        )


def check_policy_storage(directory: Path) -> None:
    """Only inspect Git metadata when the resolved storage path is inside a checkout."""
    from agent_flow.catalog_runs import check_home

    directory = directory.resolve()
    if any((parent / ".git").exists() for parent in (directory, *directory.parents)):
        catalog = load_catalog(policy_lookup=True)
        check_home(directory, catalog.repositories if catalog else {}, compliance=True)


def rules(home: Path) -> list[Rule]:
    path = home / "config/policies.toml"
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        if path.is_symlink():
            raise ValueError(f"Broken policy file: {path}")
        return []
    try:
        data = tomllib.loads(raw.decode())
        if set(data) - {"policies"} or not isinstance(data.get("policies", []), list):
            raise ValueError("Expected [[policies]]")
    except (ValueError, OSError) as exc:
        raise ValueError(f"Invalid {path}: {exc}") from exc
    parsed = []
    for position, item in enumerate(data.get("policies", []), start=1):
        try:
            parsed.append(Rule.parse(home, item))
        except OSError as exc:
            raise ValueError(f"Invalid {path}: policy {position}: cannot read instructions") from exc
        except ValueError as exc:
            raise ValueError(f"Invalid {path}: policy {position}: {exc}") from exc
    return parsed


def policy_identity(url: str) -> str:
    """Use one local identity for file transports without exposing filesystem paths."""
    if Path(url).is_absolute() or url.startswith("file://"):
        return "local"
    try:
        return project_key(normalize_remote(url))
    except ValueError as exc:
        raise ValueError("Cannot resolve policy identity") from exc


def identities(root: Path) -> list[str]:
    git = SubprocessGitAdapter(root)
    checkout = git.checkout_info()
    if not checkout:
        raise ValueError("Cannot establish policy repository")
    names = ["origin"] if "origin" in checkout.remotes else list(checkout.remotes)
    result = []
    for name in names:
        for url in (git.remote_url(name), checkout.remotes[name]):
            if url and (identity := policy_identity(url)) != "local":
                result.append(identity)
    return list(dict.fromkeys(result)) or ["local"]


@dataclass(frozen=True)
class Match:
    rule: Rule
    identity: str
    reason: str
    access: str | None


def configured() -> bool:
    homes = Homes.load()
    # Resolve the identity before requiring a routed home. A disconnected
    # unrelated scope is irrelevant even if no readable policy file exists.
    for home in homes.configured():
        try:
            (home / "config/policies.toml").lstat()
        except FileNotFoundError:
            if homes.routes and not home.is_dir():
                return True
            continue
        except PermissionError:
            # Defer the error until the identity selects this home.
            return True
        return True
    return False


def select(root: Path, event: str, destinations: tuple[str, ...] = ()) -> tuple[Match, ...]:
    if not configured():
        return ()
    return matches_for(root, event, (*identities(root), *destinations))


def matches_for(root: Path, event: str, names: tuple[str, ...]) -> tuple[Match, ...]:
    homes = Homes.load()
    matches = []
    for name in dict.fromkeys(names):
        repo = Identity(name)
        for home in dict.fromkeys([homes.personal, homes.route(name) or homes.personal]):
            outside_checkout(root, home, home / "config/policies.toml")
            if not home.is_dir():
                raise ValueError(f"Required policy home unavailable: {home}")
            check_policy_storage(home)
            check_policy_storage((home / "config/policies.toml").resolve().parent)
            for rule in rules(home):
                if event and event not in rule.events:
                    continue
                try:
                    if (reason := rule.include.match(repo)) and not rule.exclude.match(repo):
                        matches.append(Match(rule, name, reason, vars(repo).get("access")))
                except RuntimeError:
                    if rule.blocking:
                        raise
                    import click

                    click.echo(f"Warning: advisory policy {rule.key} selection incomplete", err=True)
    return tuple(matches)
