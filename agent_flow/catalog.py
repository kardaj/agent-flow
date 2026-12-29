"""Read-only, user-owned catalog of GitHub repositories."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from agent_flow.adapters.git import CheckoutInfo, SubprocessGitAdapter
from agent_flow.storage import normalize_remote, work_home

NAME = re.compile(r"(?!(?:\.|\.\.|\.git)$)[A-Za-z0-9._-]+", re.IGNORECASE | re.ASCII)


@dataclass(frozen=True)
class Repository:
    key: str
    trunk: str
    protected: tuple[str, ...]
    depends_on: tuple[str, ...]
    deploys: tuple[str, ...]
    agent_commit: bool
    tags: tuple[str, ...] = ()
    disable_operator_publish_protection_on: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        return self.key.split("/")[1]

    @property
    def url(self) -> str:
        return f"ssh://git@github.com/{self.key}.git"

    def protection(self, branch: str) -> str | None:
        if branch == self.trunk:
            return f"catalog trunk {self.trunk!r}"
        for pattern in self.protected:
            expression = "".join({"*": ".*", "?": "."}.get(character, re.escape(character)) for character in pattern)
            if re.fullmatch(expression, branch):
                return f"protected pattern {pattern!r}"
        return None


@dataclass(frozen=True)
class Catalog:
    path: Path
    repositories: dict[str, Repository]

    def edges(self) -> list[tuple[str, str, str]]:
        return [
            (repo.key, relation, target)
            for repo in self.repositories.values()
            for relation in ("depends_on", "deploys")
            for target in getattr(repo, relation)
        ]

    def neighbours(self, keys: set[str]) -> list[str]:
        return sorted(
            {target for source, _, target in self.edges() if source in keys}
            | {source for source, _, target in self.edges() if target in keys}
        )

    def match(self, git: SubprocessGitAdapter, checkout: CheckoutInfo) -> Repository | None:
        names = ["origin"] if "origin" in checkout.remotes else list(checkout.remotes)
        matches = {}
        by_identity = {key.casefold(): repo for key, repo in self.repositories.items()}
        for name in names:
            url = git.remote_url(name)
            if url is None:
                continue
            try:
                identity = normalize_remote(url)
            except ValueError:
                continue
            if identity.startswith("github.com/"):
                key = identity.removeprefix("github.com/").casefold()
                if key in by_identity:
                    matches[key] = by_identity[key]
        if len(matches) > 1:
            raise ValueError(f"{self.path}: multiple catalog repositories match this checkout")
        return next(iter(matches.values()), None)


def _catalog_source(path: Path) -> Path:
    if path.is_symlink() and not path.is_file():
        raise ValueError(f"Broken repository catalog link: {path}")
    return path


def catalog_path() -> Path:
    if override := os.environ.get("AGENT_FLOW_REPOS_CONFIG"):
        return _catalog_source(Path(override).expanduser()).resolve()
    from agent_flow.storage import Homes

    homes = Homes.load()
    portable = (homes.personal if homes.routes else work_home()) / "config/repos.toml"
    legacy = Path.home() / ".config/agent-flow/repos.toml"
    if _catalog_source(portable).exists():
        return portable
    return legacy if _catalog_source(legacy).is_file() else portable


def require_catalog() -> Catalog:
    catalog = load_catalog(required=True)
    assert catalog is not None
    return catalog


def load_catalog(*, required: bool = False, policy_lookup: bool = False) -> Catalog | None:
    from agent_flow.storage import Homes

    path = catalog_path()
    homes = Homes.load()
    sources = [path]
    if homes.routes and not os.environ.get("AGENT_FLOW_REPOS_CONFIG"):
        # Policy inspection checks availability for the selected identities itself.
        # Catalog-wide operations still require the complete configured set.
        if not policy_lookup:
            homes.require_available()
        sources.extend(home / "config/repos.toml" for home in homes.configured()[1:])
    combined: dict = {"schema_version": 1, "orgs": {}, "repos": {}}
    found = False
    for source in sources:
        try:
            data = tomllib.loads(_catalog_source(source).read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as exc:
            raise ValueError(f"cannot read repository catalog {source}: {exc}") from exc
        found = True
        if len(sources) == 1:
            return _parse_catalog(path, data)
        _merge_catalog(source, data, combined)
    if not found:
        if required:
            raise ValueError(f"repository catalog is missing: {path}")
        return None
    return _parse_catalog(path, combined)


def _merge_catalog(path: Path, data: dict, combined: dict) -> None:
    _table(path, "", data, {"schema_version", "orgs", "repos"})
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise _error(path, "schema_version", "expected integer 1")
    for group in ("orgs", "repos"):
        for key, value in _table(path, group, data.get(group, {})).items():
            if group == "repos" and isinstance(value, dict):
                for relation in ("depends_on", "deploys"):
                    if relation in value:
                        value[relation] = [ref.casefold() for ref in _strings(path, relation, value[relation])]
            if combined[group].setdefault(key.casefold(), value) != value:
                raise _error(path, key, "conflicting catalog declarations")


def _error(path: Path, key: str, message: str) -> ValueError:
    return ValueError(f"{path}: {key}: {message}")


def _table(path: Path, name: str, value: object, allowed: set[str] | None = None) -> dict:
    if not isinstance(value, dict):
        raise _error(path, name, "expected a table")
    if allowed is not None:
        for key in value:
            if key not in allowed:
                raise _error(path, f"{name}.{key}" if name else key, "unknown key")
    return value


def _trunk(path: Path, name: str, value: object) -> str:
    if not isinstance(value, str) or not valid_branch(value):
        raise _error(path, f"{name}.trunk", "expected a valid Git branch name")
    return value


def valid_branch(branch: str) -> bool:
    return bool(
        branch
        and branch != "HEAD"
        and not branch.startswith("-")
        and not branch.endswith(".")
        and ".." not in branch
        and "@{" not in branch
        and not re.search(r"[\x00-\x20\x7f~^:?*\[\\]", branch)
        and all(part and not part.startswith(".") and not part.endswith(".lock") for part in branch.split("/"))
    )


def _strings(path: Path, key: str, value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise _error(path, key, "expected an array of nonempty strings")
    return tuple(value)


def _parse_catalog(path: Path, data: dict) -> Catalog:
    _table(path, "", data, {"schema_version", "orgs", "repos"})
    schema = data.get("schema_version")
    if type(schema) is not int or schema != 1:
        raise _error(path, "schema_version", "expected integer 1")
    defaults = {}
    for owner, value in _table(path, "orgs", data.get("orgs", {})).items():
        name = f"orgs.{owner}"
        if NAME.fullmatch(owner) is None:
            raise _error(path, name, "invalid owner")
        org = _table(path, name, value, {"trunk", "protected"})
        defaults[owner] = (
            _trunk(path, name, org.get("trunk")),
            _strings(path, f"{name}.protected", org.get("protected", [])),
        )
    repositories = {}
    identities: set[str] = set()
    for key, value in _table(path, "repos", data.get("repos", {})).items():
        name = f"repos.{key}"
        if key.casefold() in identities:
            raise _error(path, name, "ambiguous catalog repository")
        identities.add(key.casefold())
        parts = key.split("/")
        if len(parts) != 2 or not all(NAME.fullmatch(part) for part in parts):
            raise _error(path, name, "expected a GitHub owner/name")
        if parts[0] not in defaults:
            raise _error(path, name, f"missing orgs.{parts[0]}")
        repo = _table(
            path,
            name,
            value,
            {
                "trunk",
                "protected",
                "depends_on",
                "deploys",
                "agent_commit",
                "tags",
                "disable_operator_publish_protection_on",
            },
        )
        agent_commit = repo.get("agent_commit", True)
        if not isinstance(agent_commit, bool):
            raise _error(path, f"{name}.agent_commit", "expected a boolean")
        trunk, protected = defaults[parts[0]]
        repositories[key] = Repository(
            key,
            _trunk(path, name, repo.get("trunk", trunk)),
            _strings(path, f"{name}.protected", repo["protected"]) if "protected" in repo else protected,
            _strings(path, f"{name}.depends_on", repo.get("depends_on", [])),
            _strings(path, f"{name}.deploys", repo.get("deploys", [])),
            agent_commit,
            _strings(path, f"{name}.tags", repo.get("tags", [])),
            _strings(
                path,
                f"{name}.disable_operator_publish_protection_on",
                repo.get("disable_operator_publish_protection_on", []),
            ),
        )
    catalog = Catalog(path, repositories)
    _validate_edges(catalog)
    return catalog


def _validate_edges(catalog: Catalog) -> None:
    outgoing: dict[str, list[tuple[str, str]]] = {key: [] for key in catalog.repositories}
    for source, relation, target in catalog.edges():
        key = f"repos.{source}.{relation}"
        if target == source or target not in outgoing:
            raise _error(catalog.path, key, f"invalid edge to {target!r}")
        outgoing[source].append((key, target))
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(source: str) -> None:
        visiting.add(source)
        for key, target in outgoing[source]:
            if target in visiting:
                raise _error(catalog.path, key, f"cycle through {target!r}")
            if target not in visited:
                visit(target)
        visiting.remove(source)
        visited.add(source)

    for source in outgoing:
        if source not in visited:
            visit(source)
