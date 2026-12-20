"""Remote-based discovery and external storage; discovery never writes files."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
from collections.abc import Callable
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Iterator
from urllib.parse import urlsplit
from uuid import uuid4

from agent_flow.adapters.git import CheckoutInfo, SubprocessGitAdapter
from agent_flow.models import ProjectConfig, ProjectPaths
from agent_flow.user_settings import load_user_settings, user_settings

if TYPE_CHECKING:
    from agent_flow.workspace_records import Workspace


@dataclass(frozen=True)
class StorageOptions:
    home: Path | None = None
    config: Path | None = None
    mode: str | None = None
    execution: str | None = None
    workspace: str | None = None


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


def project_key(identity: str) -> str:
    """Compare GitHub paths without changing other hosts' case semantics."""
    host, separator, path = identity.partition("/")
    host = host.lower()
    return host + separator + (path.casefold() if host == "github.com" else path)


def work_home() -> Path:
    if OPTIONS.get().home is not None:
        return OPTIONS.get().home.expanduser().resolve()  # type: ignore[union-attr]
    if value := os.environ.get("AGENT_FLOW_HOME"):
        return Path(value).expanduser().resolve()
    value = load_user_settings().get("work_home")
    if value is not None:
        return Path(value).expanduser().resolve()
    return (Path.home() / ".local/share/agent-flow/work").resolve()


@dataclass(frozen=True)
class Homes:
    personal: Path
    routes: dict[str, Path]

    @classmethod
    def load(cls) -> "Homes":
        settings = load_user_settings()
        personal = Path(settings.get("work_home", "~/.local/share/agent-flow/work")).expanduser().resolve()
        scopes = settings.get("scopes", {})
        if not isinstance(scopes, dict):
            raise ValueError("Expected scopes table in user settings")
        routes = {}
        for key, entry in scopes.items():
            if not isinstance(entry, dict) or set(entry) != {"work_home"} or not isinstance(entry["work_home"], str):
                raise ValueError(f"Expected scopes.{key}.work_home")
            path = Path(entry["work_home"]).expanduser()
            if (
                not path.is_absolute()
                or not re.fullmatch(r"[^/\s]+/[^/\s]+(?:/[^/\s]+)?", key)
                or project_key(key) in routes
            ):
                raise ValueError(f"Invalid or ambiguous work home route: {key}")
            routes[project_key(key)] = path.resolve()
        return cls(personal, routes)

    def configured(self) -> list[Path]:
        return list(dict.fromkeys([self.personal, *self.routes.values()]))

    def route(self, identity: str) -> Path | None:
        key = project_key(identity)
        return self.routes.get(key) or self.routes.get("/".join(key.split("/")[:2]))

    def require_available(self) -> None:
        for path in self.configured():
            if not path.is_dir():
                raise ValueError(f"Configured work home unavailable: {path}")


def workspace_home() -> Path:
    """Keep workspace coordination in the personal home when project routing is active."""
    homes = Homes.load()
    return homes.personal if homes.routes else work_home()


def _has_portable_records(home: Path, identity: str) -> bool:
    directory = home / "config/projects" / digest(identity)
    config = directory / "agent-flow.config"
    branches = directory / "overlays/branch"
    if config.exists() or config.is_symlink() or branches.is_symlink():
        return True
    try:
        return any(path.suffix == ".json" for path in branches.iterdir())
    except FileNotFoundError:
        return False


def project_home(remotes: dict[str, str], fallback: Path) -> Path:
    homes = Homes.load()
    if not homes.routes:
        return fallback
    homes.require_available()
    identities = set()
    for url in [remotes["origin"]] if "origin" in remotes else remotes.values():
        try:
            identities.add(normalize_remote(url))
        except ValueError:
            continue
    identities.update({project_key(i) for i in identities})
    choices = {homes.route(i) or fallback for i in identities}
    if len(choices) > 1:
        raise ValueError("Ambiguous home routes. Configure origin to select a project.")
    selected = next(iter(choices), fallback)
    for previous in homes.configured():
        if previous == selected:
            continue
        if any(
            identities.intersection(map(project_key, record["remotes"])) for _, record in project_records(previous)
        ) or any(_has_portable_records(previous, identity) for identity in identities):
            raise ValueError(
                f"Existing project records in {previous} would be stranded or duplicated. Move project records and portable configuration manually to {selected} before retrying."
            )
    return selected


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
    if paths.external:
        outside_checkout(paths.root, *destinations)


def initialize_home(path: Path) -> Path:
    path = path.expanduser().resolve()
    settings = user_settings()
    document = load_user_settings()
    document["work_home"] = str(path)
    checkout = SubprocessGitAdapter(Path.cwd()).checkout_info()
    if checkout is not None:
        outside_checkout(checkout.root, path, path / "agent-flow.toml", settings)
    path.mkdir(parents=True, exist_ok=True)
    marker = path / "agent-flow.toml"
    if not marker.exists():
        marker.write_text("schema_version = 1\n")
    settings.parent.mkdir(parents=True, exist_ok=True)
    content = document.as_string()
    if not settings.exists() or settings.read_text() != content:
        settings.write_text(content)
    return path


def _registration_paths(home: Path) -> list[Path]:
    projects = home / "projects"
    try:
        try:
            folders = sorted(projects.iterdir())
        except FileNotFoundError:
            if projects.is_symlink():
                raise
            return []
        paths = []
        for folder in folders:
            path = folder / "project.json"
            try:
                path.lstat()
            except FileNotFoundError:
                if folder.is_symlink() and not folder.exists():
                    raise
                continue
            except NotADirectoryError:
                continue
            paths.append(path)
        return paths
    except OSError as exc:
        raise ValueError(f"Cannot inspect project registrations under {projects}. Restore access and retry.") from exc


def project_records(home: Path) -> list[tuple[Path, dict]]:
    records = []
    seen: set[str] = set()
    for path in _registration_paths(home):
        record = json.loads(path.read_text())
        if record.get("schema_version") != 1 or record.get("id") != path.parent.name:
            raise ValueError(f"invalid project registration: {path}")
        remotes = record.get("remotes")
        if not isinstance(remotes, list) or not remotes or any(not isinstance(x, str) for x in remotes):
            raise ValueError(f"invalid project remotes: {path}")
        for remote in {project_key(r) for r in remotes}:
            if remote in seen:
                raise ValueError(f"ambiguous registered remote: {remote}")
            seen.add(remote)
        records.append((path.parent, record))
    return records


def match_project(home: Path, remotes: dict[str, str]) -> tuple[Path, dict, str] | None:
    home = project_home(remotes, home)
    records = project_records(home)
    candidates = {"origin": remotes["origin"]} if "origin" in remotes else remotes
    matches = {}
    for url in candidates.values():
        try:
            identity = normalize_remote(url)
        except ValueError:
            continue
        for directory, record in records:
            if project_key(identity) in map(project_key, record["remotes"]):
                matches[record["id"]] = (directory, record, identity)
    if len(matches) > 1:
        raise ValueError("multiple configured remotes match; configure origin to select a project")
    return next(iter(matches.values()), None)


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"invalid workflow record: {path}")
    return value


def write_bytes_atomic(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(value)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path: Path, value: dict) -> None:
    write_bytes_atomic(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def portable_config(directory: Path) -> Path:
    return directory.parent.parent / "config" / "projects" / directory.name / "agent-flow.config"


def registered_config(directory: Path) -> Path:
    portable = portable_config(directory)
    legacy = directory / "agent-flow.config"
    return legacy if not portable.exists() and legacy.is_file() else portable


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


LockOpener = Callable[[Path], AbstractContextManager[None]]


@contextmanager
def workflow_lock(config: ProjectConfig, purpose: str, acquire: LockOpener = local_lock) -> Iterator[None]:
    """Keep local workspace lifecycle and workflow writes in the same lock."""
    if not config.paths.external:
        yield
        return
    workspace = config.workspace
    state = config.paths.local_state
    assert state is not None
    with acquire(workspace.record.lock if workspace else state / f"{purpose}.lock"):
        if workspace:
            from agent_flow.workspace_records import workspace_record

            assert config.paths.work_home is not None
            current = workspace_record(workspace.record.id, config.paths.work_home)
            if current != workspace.record or not current.directory or not current.directory.is_dir():
                raise ValueError(f"{workspace.record.id}: workspace changed while resolving the command; retry")
        yield


def routed_checkout(checkout: CheckoutInfo) -> CheckoutInfo:
    if not Homes.load().routes:
        return checkout
    git = SubprocessGitAdapter(checkout.root)
    urls = {name: git.remote_url(name) or url for name, url in checkout.remotes.items()}
    for name, url in urls.items():
        try:
            effective = normalize_remote(checkout.remotes[name])
        except ValueError:
            continue
        if effective != normalize_remote(url) and project_home({name: url}, work_home()) != project_home(
            {name: checkout.remotes[name]}, work_home()
        ):
            raise ValueError("Ambiguous stored and effective work home routes")
    return replace(checkout, remotes=urls)


def select_project_config(
    root: Path, embedded: Path, options: StorageOptions, *, require_identity: bool = False
) -> tuple[Path, CheckoutInfo | None, tuple[Path, dict, str] | None]:
    explicit = options.config.expanduser().resolve() if options.config else None
    if explicit is not None and not require_identity:
        return explicit, None, None
    if explicit is None and options.mode != "stealth" and (embedded.exists() or options.mode == "embedded"):
        return embedded, None, None
    checkout = SubprocessGitAdapter(root).checkout_info()
    if checkout:
        checkout = routed_checkout(checkout)
    matched = match_project(work_home(), checkout.remotes) if checkout else None
    if explicit is not None:
        return explicit, checkout, matched
    if matched:
        return registered_config(matched[0]), checkout, matched
    if options.mode == "stealth":
        raise ValueError("repository is not registered; run agent-flow init --mode stealth")
    return embedded, None, None


def resolve_paths(root: Path) -> ProjectPaths:
    root = root.resolve()
    options = OPTIONS.get()
    if options.workspace is not None and (options.mode is not None or options.config is not None):
        raise ValueError("--workspace cannot be combined with --mode or --config")
    if options.mode is None and options.config is None:
        from agent_flow.workspace_records import select_workspace

        if workspace := select_workspace(root, options.workspace):
            return _workspace_paths(workspace)
    local = root / "agent-flow.config"
    config_path, checkout, matched = select_project_config(root, local, options, require_identity=True)
    if config_path == local and options.config is None:
        return ProjectPaths.from_root(root)
    home = work_home()
    if checkout is None:
        raise ValueError("stealth mode requires a Git checkout")
    root = checkout.root
    if matched:
        directory, record, remote = matched
        home = directory.parent.parent
    else:
        # Explicit external config still uses remote identity for briefs and executions.
        if "origin" not in checkout.remotes:
            raise ValueError("an explicit external config requires an origin remote or registered project")
        home = project_home(checkout.remotes, home)
        remote = normalize_remote(checkout.remotes["origin"])
        record = {"id": digest(project_key(remote))}
        directory = home / "projects" / record["id"]
    _check_routed_home(home)
    state = state_home() / digest(str(home)) / record["id"]
    outside_checkout(root, home, state, directory, config_path)
    outside_checkout(
        root,
        *(directory / name for name in ("briefs", "executions", "done", "project.json")),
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
        briefs=directory / "briefs",
        current=current,
        done=directory / "done",
        agents_md=directory / "AGENTS.md",
        gate_dir=gates,
        artifacts_registry=current / "artifacts.json",
        mode="stealth",
        layered=options.config is None,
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


def _workspace_paths(workspace: Workspace) -> ProjectPaths:
    root = workspace.directory
    assert root is not None
    store, state = workspace.store, workspace.state
    outside_checkout(root, store, state, *(store / name for name in ("briefs", "executions", "done")))
    checkout_id = digest(str(root))
    context = state / "checkouts" / checkout_id / digest(workspace.branch)
    binding = context / "binding.json"
    explicit = OPTIONS.get().execution
    execution_id = explicit or (read_json(binding).get("execution_id", "") if binding.exists() else "")
    current = _execution_directory(
        store, state, context, execution_id, checkout_id, workspace.branch, explicit=bool(explicit)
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
        agent_flow_dir=store,
        config=workspace.record,
        briefs=store / "briefs",
        current=current,
        done=store / "done",
        agents_md=root / "AGENTS.md",
        gate_dir=gates,
        artifacts_registry=current / "artifacts.json",
        mode="workspace",
        project_id=workspace.id,
        branch=workspace.branch,
        checkout_id=checkout_id,
        execution_id=execution_id,
        work_home=workspace_home(),
        project_store=store,
        local_state=state,
        binding=binding,
        workspace_id=workspace.id,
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


def _check_routed_home(home: Path) -> None:
    if Homes.load().routes:
        from agent_flow.catalog import load_catalog
        from agent_flow.catalog_runs import check_home

        catalog = load_catalog()
        check_home(home, catalog.repositories if catalog else {})


@contextmanager
def project_registration(checkout: CheckoutInfo) -> Iterator[Path]:
    """Serialize portable configuration changes and publish new registrations last."""
    checkout = routed_checkout(checkout)
    home = project_home(checkout.remotes, work_home())
    _check_routed_home(home)
    outside_checkout(checkout.root, home, state_home(), state_home() / "registry.lock", home / "projects")
    with local_lock(state_home() / "registry.lock"):
        urls = checkout.remotes
        matched = match_project(home, urls)
        if matched:
            directory, _, remote = matched
        else:
            if "origin" not in urls and len(urls) != 1:
                raise ValueError("registration requires origin or exactly one remote")
            remote = normalize_remote(urls.get("origin") or next(iter(urls.values())))
            directory = home / "projects" / digest(project_key(remote))
        portable = portable_config(directory)
        outside_checkout(
            checkout.root,
            directory,
            directory / "project.json",
            directory / "agent-flow.config",
            portable.parent,
            portable,
        )
        yield directory
        if matched is None:
            write_json(directory / "project.json", {"schema_version": 1, "id": directory.name, "remotes": [remote]})


def migrate_registered_config(directory: Path) -> Path:
    portable = portable_config(directory)
    legacy = directory / "agent-flow.config"
    if legacy.exists():
        if portable.exists() and legacy.read_bytes() != portable.read_bytes():
            raise ValueError(f"conflicting legacy and portable configs: {legacy} and {portable}")
        if not portable.exists():
            write_bytes_atomic(portable, legacy.read_bytes())
        legacy.unlink()
    return portable


def register_project(root: Path, *, name: str | None, flavor: str) -> ProjectPaths:
    from agent_flow.config import initial_config_text

    checkout = SubprocessGitAdapter(root).checkout_info()
    if checkout is None:
        raise ValueError("stealth mode requires a Git checkout")
    with project_registration(checkout) as directory:
        config = migrate_registered_config(directory)
        if not config.exists() and not (directory / "project.json").exists():
            write_bytes_atomic(
                config, initial_config_text(name or checkout.root.name, flavor, implicit_surfaces=True).encode()
            )
    token = OPTIONS.set(replace(OPTIONS.get(), mode="stealth"))
    try:
        return resolve_paths(checkout.root)
    finally:
        OPTIONS.reset(token)


def add_remote_alias(paths: ProjectPaths, remote: str) -> str:
    if paths.mode != "stealth" or paths.project_store is None or paths.work_home is None:
        raise ValueError("remote aliases require a registered stealth project")
    identity = normalize_remote(remote)
    if project_home({"origin": remote}, work_home()) != paths.work_home:
        raise ValueError("A remote alias cannot cross configured project homes")
    check_write_paths(paths, state_home() / "registry.lock", paths.project_store / "project.json")
    with local_lock(state_home() / "registry.lock"):
        for directory, record in project_records(paths.work_home):
            if project_key(identity) in map(project_key, record["remotes"]) and directory != paths.project_store:
                raise ValueError("remote already belongs to another project")
        path = paths.project_store / "project.json"
        record = read_json(path)
        record["remotes"] = sorted({*record["remotes"], identity})
        write_json(path, record)
    return identity


def cli_command(paths: ProjectPaths) -> str:
    if paths.mode == "embedded":
        return "agent-flow"
    if paths.workspace_id:
        args = ["agent-flow", "--workspace", paths.workspace_id, "--home", str(paths.work_home)]
    else:
        args = ["agent-flow", "--mode", "stealth", "--home", str(paths.work_home)]
        if not paths.layered:
            args += ["--config", str(paths.config)]
    if OPTIONS.get().execution:
        args += ["--execution", paths.execution_id]
    return shlex.join(args)


def agent_command(paths: ProjectPaths) -> str:
    """Keep the allowlisted agent prefix before any storage selectors."""
    args = shlex.split(cli_command(paths))
    return shlex.join([args[0], "agent", *args[1:]])


def explain(paths: ProjectPaths) -> dict:
    result = {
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
    if paths.workspace_id:
        from agent_flow.catalog import catalog_path

        result.update(
            workspace_id=paths.workspace_id,
            workspace_root=str(
                paths.root.parent.parent if paths.root.parent == paths.project_store else paths.root.parent
            ),
            catalog=str(catalog_path()),
        )
    return result
