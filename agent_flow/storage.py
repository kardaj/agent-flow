"""Remote-based discovery and external storage; discovery never writes files."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import tomllib
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterator
from urllib.parse import urlsplit
from uuid import uuid4

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.models import ProjectPaths


@dataclass(frozen=True)
class StorageOptions:
    home: Path | None = None
    config: Path | None = None
    mode: str | None = None
    execution: str | None = None


DEFAULT_OPTIONS = StorageOptions()
OPTIONS: ContextVar[StorageOptions] = ContextVar("storage_options", default=DEFAULT_OPTIONS)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def normalize_remote(value: str) -> str:
    """Normalize network Git URLs without retaining credentials or contacting hosts."""
    if "://" not in value:
        match = re.fullmatch(r"(?:[^/@:]+@)?([^/:]+):(.+)", value)
        if match:
            value = f"ssh://{match[1]}/{match[2]}"
        else:
            value = "https://" + value
    url = urlsplit(value)
    if url.scheme not in {"ssh", "https", "http", "git"} or not url.hostname:
        raise ValueError("remote must identify a network Git repository")
    host = url.hostname.lower()
    port = url.port
    if port and (url.scheme, port) not in {("ssh", 22), ("https", 443), ("http", 80), ("git", 9418)}:
        host += f":{port}"
    path = url.path.strip("/").removesuffix(".git")
    if not path or any(part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError("remote must contain a repository path")
    return f"{host}/{path}"


def user_settings() -> Path:
    return Path(
        os.environ.get("AGENT_FLOW_USER_CONFIG", str(Path.home() / ".config/agent-flow/settings.toml"))
    ).expanduser()


def work_home() -> Path:
    if OPTIONS.get().home is not None:
        return OPTIONS.get().home.expanduser().resolve()  # type: ignore[union-attr]
    if value := os.environ.get("AGENT_FLOW_HOME"):
        return Path(value).expanduser().resolve()
    settings = user_settings()
    if settings.exists():
        value = tomllib.loads(settings.read_text()).get("work_home")
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError(f"invalid work_home in {settings}")
        return Path(value).resolve()
    return (Path.home() / ".local/share/agent-flow/work").resolve()


def state_home() -> Path:
    return (
        Path(os.environ.get("AGENT_FLOW_STATE_HOME", str(Path.home() / ".local/state/agent-flow")))
        .expanduser()
        .resolve()
    )


def outside_checkout(root: Path, *paths: Path) -> None:
    for path in paths:
        if path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"stealth storage must be outside the source checkout: {path}")


def check_write_paths(paths: ProjectPaths, *destinations: Path) -> None:
    """Validate actual write targets, including existing symlinked leaf files."""
    if paths.mode == "stealth":
        outside_checkout(paths.root, *destinations)


def initialize_home(path: Path) -> Path:
    path = path.expanduser().resolve()
    settings = user_settings()
    checkout = SubprocessGitAdapter(Path.cwd()).checkout_info()
    if checkout is not None:
        outside_checkout(checkout.root, path, path / "agent-flow.toml", settings)
    path.mkdir(parents=True, exist_ok=True)
    marker = path / "agent-flow.toml"
    if not marker.exists():
        marker.write_text("schema_version = 1\n")
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(f"work_home = {json.dumps(str(path))}\n")
    return path


def project_records(home: Path) -> list[tuple[Path, dict]]:
    records = []
    seen: set[str] = set()
    for path in sorted((home / "projects").glob("*/project.json")):
        record = json.loads(path.read_text())
        if record.get("schema_version") != 1 or record.get("id") != path.parent.name:
            raise ValueError(f"invalid project registration: {path}")
        remotes = record.get("remotes")
        if not isinstance(remotes, list) or not remotes or any(not isinstance(x, str) for x in remotes):
            raise ValueError(f"invalid project remotes: {path}")
        for remote in remotes:
            if remote in seen:
                raise ValueError(f"ambiguous registered remote: {remote}")
            seen.add(remote)
        records.append((path.parent, record))
    return records


def match_project(home: Path, remotes: dict[str, str]) -> tuple[Path, dict, str] | None:
    records = project_records(home)
    candidates = {"origin": remotes["origin"]} if "origin" in remotes else remotes
    matches = {}
    for url in candidates.values():
        try:
            identity = normalize_remote(url)
        except ValueError:
            continue
        for directory, record in records:
            if identity in record["remotes"]:
                matches[record["id"]] = (directory, record, identity)
    if len(matches) > 1:
        raise ValueError("multiple configured remotes match; configure origin to select a project")
    return next(iter(matches.values()), None)


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"invalid workflow record: {path}")
    return value


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def local_lock(path: Path) -> Iterator[None]:
    """An OS lock, released on process exit; never synchronized through the work repo."""
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("another agent-flow operation is using this context") from exc
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def resolve_paths(root: Path) -> ProjectPaths:
    root = root.resolve()
    options = OPTIONS.get()
    local = root / "agent-flow.config"
    explicit = options.config.expanduser().resolve() if options.config else None
    if options.mode != "stealth" and (local.exists() or options.mode == "embedded") and explicit is None:
        return ProjectPaths.from_root(root)
    home = work_home()
    git = SubprocessGitAdapter(root)
    checkout = git.checkout_info()
    matched = match_project(home, checkout.remotes) if checkout else None
    if matched is None and explicit is None:
        if options.mode == "stealth":
            raise ValueError("repository is not registered; run agent-flow init --mode stealth")
        return ProjectPaths.from_root(root)
    if checkout is None:
        raise ValueError("stealth mode requires a Git checkout")
    root = checkout.root
    if matched:
        directory, record, remote = matched
    else:
        # Explicit external config still uses remote identity for briefs and executions.
        if "origin" not in checkout.remotes:
            raise ValueError("an explicit external config requires an origin remote or registered project")
        remote = normalize_remote(checkout.remotes["origin"])
        record = {"id": digest(remote)}
        directory = home / "projects" / record["id"]
    state = state_home() / digest(str(home)) / record["id"]
    config_path = explicit or directory / "agent-flow.config"
    outside_checkout(root, home, state, directory, config_path)
    outside_checkout(
        root,
        *(directory / name for name in ("briefs", "executions", "templates", "done", "project.json")),
        *(state / name for name in ("checkouts", "executions", "brief-gates", "execution.lock", "briefs.lock")),
    )
    checkout_id = digest(str(root) + "\0" + str(checkout.git_dir))
    context = state / "checkouts" / checkout_id / digest(checkout.branch or "detached")
    binding = context / "binding.json"
    execution_id = options.execution or (read_json(binding).get("execution_id", "") if binding.exists() else "")
    current = _execution_directory(
        directory, state, context, execution_id, checkout_id, checkout.branch, explicit=bool(options.execution)
    )
    gates = state / "executions" / execution_id / "gates" if execution_id else context / "gates"
    outside_checkout(
        root,
        binding,
        current,
        gates,
        current / "CHANGE.md",
        current / "execution.json",
        current / "WORKBOOK.md",
        current / "artifacts.json",
        current / "artifacts",
    )
    return ProjectPaths(
        root=root,
        agent_flow_dir=directory,
        config=config_path,
        templates=directory / "templates",
        briefs=directory / "briefs",
        current=current,
        done=directory / "done",
        agents_md=directory / "AGENTS.md",
        gate_dir=gates,
        artifacts_registry=current / "artifacts.json",
        mode="stealth",
        project_id=record["id"],
        remote=remote,
        branch=checkout.branch,
        checkout_id=checkout_id,
        execution_id=execution_id,
        work_home=home,
        project_store=directory,
        local_state=state,
        binding=binding,
    )


def _execution_directory(
    directory: Path, state: Path, context: Path, execution_id: str, checkout_id: str, branch: str, *, explicit: bool
) -> Path:
    current = context / "unbound"
    if execution_id:
        if not isinstance(execution_id, str) or re.fullmatch(r"[0-9a-f]{32}", execution_id) is None:
            raise ValueError("invalid execution ID")
        current = directory / "executions" / execution_id
        execution = read_json(current / "execution.json")
        owner = state / "executions" / execution_id / "owner.json"
        if not owner.exists() or read_json(owner).get("checkout_id") != checkout_id:
            raise ValueError("execution belongs to another checkout; start a new attempt here")
        if execution.get("status") not in {"active", "paused"}:
            raise ValueError("execution is no longer active")
        if not explicit and execution.get("branch") != branch:
            raise ValueError("execution branch changed; explicitly rebind the execution")
    return current


def register_project(root: Path, *, name: str | None, flavor: str) -> ProjectPaths:
    from agent_flow.config import initial_config_text, sync_model_defaults

    checkout = SubprocessGitAdapter(root).checkout_info()
    if checkout is None:
        raise ValueError("stealth mode requires a Git checkout")
    home = work_home()
    outside_checkout(checkout.root, home, state_home(), state_home() / "registry.lock", home / "projects")
    urls = checkout.remotes
    if "origin" in urls:
        remote = normalize_remote(urls["origin"])
    elif len(urls) == 1:
        remote = normalize_remote(next(iter(urls.values())))
    else:
        raise ValueError("registration requires origin or exactly one remote")
    with local_lock(state_home() / "registry.lock"):
        matched = match_project(home, urls)
        if matched is None:
            directory = home / "projects" / digest(remote)
            directory.mkdir(parents=True, exist_ok=False)
            try:
                (directory / "agent-flow.config").write_text(
                    initial_config_text(name or checkout.root.name, flavor, update_agents_md=False)
                )
                sync_model_defaults(directory / "agent-flow.config")
                write_json(directory / "project.json", {"schema_version": 1, "id": directory.name, "remotes": [remote]})
            except Exception:
                import shutil

                shutil.rmtree(directory)
                raise
    token = OPTIONS.set(replace(OPTIONS.get(), mode="stealth"))
    try:
        return resolve_paths(checkout.root)
    finally:
        OPTIONS.reset(token)


def add_remote_alias(paths: ProjectPaths, remote: str) -> str:
    if paths.mode != "stealth" or paths.project_store is None or paths.work_home is None:
        raise ValueError("remote aliases require a registered stealth project")
    identity = normalize_remote(remote)
    check_write_paths(paths, state_home() / "registry.lock", paths.project_store / "project.json")
    with local_lock(state_home() / "registry.lock"):
        for directory, record in project_records(paths.work_home):
            if identity in record["remotes"] and directory != paths.project_store:
                raise ValueError("remote already belongs to another project")
        path = paths.project_store / "project.json"
        record = read_json(path)
        record["remotes"] = sorted({*record["remotes"], identity})
        write_json(path, record)
    return identity


def cli_command(paths: ProjectPaths) -> str:
    if paths.mode == "embedded":
        return ".agent-flow/cli.sh"
    args = ["agent-flow", "--mode", "stealth", "--home", str(paths.work_home), "--config", str(paths.config)]
    if OPTIONS.get().execution:
        args += ["--execution", paths.execution_id]
    return shlex.join(args)


def agent_command(paths: ProjectPaths) -> str:
    """Keep the allowlisted agent prefix before any storage selectors."""
    args = shlex.split(cli_command(paths))
    return shlex.join([args[0], "agent", *args[1:]])


def explain(paths: ProjectPaths) -> dict:
    return {
        key: str(getattr(paths, key) or "")
        for key in (
            "mode",
            "project_id",
            "remote",
            "root",
            "config",
            "work_home",
            "local_state",
            "branch",
            "checkout_id",
            "execution_id",
        )
    }
