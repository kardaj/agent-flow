"""Workspace lifecycle, deletion safety and collection."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from agent_flow.adapters.git import CheckoutInfo, SubprocessGitAdapter
from agent_flow.adapters.git_write import GitWriter
from agent_flow.adapters.github import GitHubAdapter
from agent_flow.catalog import Catalog, Repository, valid_branch
from agent_flow.executions import timestamp
from agent_flow.storage import local_lock, read_json, write_json
from agent_flow.watch import find_pull_request
from agent_flow.workspace_records import (
    Member,
    Workspace,
    workspace_location,
    workspace_record,
    workspace_records,
    workspace_root,
)


@contextmanager
def locked_workspace(workspace_id: str, home: Path) -> Iterator[Workspace]:
    with local_lock(workspace_location(workspace_id, home).lock):
        yield workspace_record(workspace_id, home)


def _members(catalog: Catalog, changed: tuple[str, ...], references: tuple[str, ...]) -> tuple[Member, ...]:
    proposed = tuple(Member(repo, "changed") for repo in changed) + tuple(
        Member(repo, "reference") for repo in references
    )
    if not proposed:
        raise ValueError("specify at least one member with --repo or --reference")
    for member in proposed:
        if member.repository not in catalog.repositories:
            raise ValueError(f"{catalog.path}: {member.repository!r} is not in the repository catalog")
    _check_names(proposed)
    return proposed


def _check_names(members: tuple[Member, ...]) -> None:
    seen = set()
    for member in members:
        name = member.name.casefold()
        if name in seen:
            raise ValueError(f"duplicate member directory {member.name!r}")
        seen.add(name)


def _check_protection(workspace: Workspace, members: tuple[Member, ...], catalog: Catalog) -> None:
    for member in members:
        if member.role == "changed" and (rule := catalog.repositories[member.repository].protection(workspace.branch)):
            raise ValueError(f"{member.repository}: branch {workspace.branch!r} is protected by {rule}")


def create(
    home: Path,
    catalog: Catalog,
    writer: GitWriter,
    workspace_id: str,
    changed: tuple[str, ...],
    references: tuple[str, ...],
    branch: str | None,
) -> Workspace:
    location = workspace_location(workspace_id, home)
    members = _members(catalog, changed, references)
    branch = f"feature/{workspace_id}" if branch is None else branch
    if not valid_branch(branch):
        raise ValueError(f"invalid workspace branch: {branch!r}")
    root = workspace_root(home)
    directory = location.store / "clones" if root == location.store.parent else root / workspace_id
    if home.is_relative_to(directory):
        raise ValueError(f"workspace directory would contain the work home: {directory}")
    workspace = replace(location, branch=branch, members=members, directory=directory)
    _check_protection(workspace, members, catalog)
    with local_lock(workspace.lock):
        if workspace.record.exists():
            raise ValueError(f"{workspace_id}: workspace record already exists at {workspace.record}")
        if directory.exists() or directory.is_symlink() or workspace.binding.exists():
            raise ValueError(f"{workspace_id}: workspace directory or binding already exists: {directory}")
        try:
            _create_clone_directory(workspace, directory)
        except PermissionError as exc:
            raise ValueError(f"{exc}; set AGENT_FLOW_WORKSPACE_ROOT to a writable clone directory") from exc
        try:
            for member in members:
                _clone(workspace, member, catalog.repositories[member.repository], writer)
            write_json(workspace.binding, {"path": str(directory)})
            write_json(workspace.record, workspace.to_record())
        except Exception as exc:
            _undo_create(workspace, directory)
            if isinstance(exc, PermissionError):
                raise ValueError(f"{exc}; grant write access to AGENT_FLOW_WORKSPACE_ROOT") from exc
            raise
    return workspace


def _create_clone_directory(workspace: Workspace, directory: Path) -> None:
    if directory.parent != workspace.store:
        directory.mkdir(parents=True)
        return
    workspace.store.parent.mkdir(parents=True, exist_ok=True)
    # Take ownership only of a new directory; existing records or user files are preserved.
    workspace.store.mkdir()
    try:
        directory.mkdir()
        (workspace.store / ".gitignore").write_text("/clones/\n")
    except OSError:
        _undo_create(workspace, directory)
        raise


def _undo_create(workspace: Workspace, directory: Path) -> None:
    if directory.is_dir():
        shutil.rmtree(directory)
    workspace.binding.unlink(missing_ok=True)
    if directory.parent == workspace.store:
        (workspace.store / ".gitignore").unlink(missing_ok=True)
        if not any(workspace.store.iterdir()):
            workspace.store.rmdir()


def _clone(workspace: Workspace, member: Member, repository: Repository, writer: GitWriter) -> None:
    assert workspace.directory is not None
    path = workspace.member_path(member)
    try:
        writer.clone(workspace.directory, repository.url, repository.trunk, path)
    except RuntimeError as exc:
        raise RuntimeError(f"{member.repository}: {exc}; check write access to AGENT_FLOW_WORKSPACE_ROOT") from exc
    require_member_checkout(workspace, member, repository.trunk)
    if member.role == "changed":
        _require_new_remote_branch(workspace, member)
        writer.create_branch(path, workspace.branch, f"refs/remotes/origin/{repository.trunk}")


def _require_new_remote_branch(workspace: Workspace, member: Member) -> None:
    path = workspace.member_path(member)
    if SubprocessGitAdapter(path).remote_branch_exists("origin", workspace.branch):
        raise ValueError(f"{member.repository}: branch {workspace.branch!r} already exists on the remote")


def require_member_checkout(workspace: Workspace, member: Member, branch: str | None = None) -> CheckoutInfo:
    path = workspace.member_path(member)
    if path.is_symlink():
        raise ValueError(f"{member.repository}: workspace clone is a symbolic link: {path}")
    checkout = SubprocessGitAdapter(path).checkout_info()
    if checkout is None or checkout.root != path:
        raise ValueError(f"{member.repository}: missing workspace clone at {path}")
    if branch is not None and checkout.branch != branch:
        raise ValueError(
            f"{member.repository}: clone must be on its trunk {branch!r} (current: {checkout.branch or 'detached HEAD'})"
        )
    return checkout


def add(
    home: Path,
    catalog: Catalog,
    writer: GitWriter,
    workspace_id: str,
    changed: tuple[str, ...],
    references: tuple[str, ...],
) -> Workspace:
    requested = _members(catalog, changed, references)
    with locked_workspace(workspace_id, home) as workspace:
        if workspace.directory is None or not workspace.directory.is_dir():
            raise ValueError(f"{workspace_id}: no workspace clones on this machine")
        additions, promotions = _plan_additions(workspace, requested, catalog)
        for member in promotions:
            _require_new_remote_branch(workspace, member)
        promoted_repositories = {member.repository for member in promotions}
        next_members = tuple(
            replace(member, role="changed") if member.repository in promoted_repositories else member
            for member in workspace.members
        ) + tuple(additions)
        updated = replace(workspace, members=next_members)
        clones: list[Path] = []
        promoted: list[tuple[Path, str]] = []
        try:
            for member in additions:
                clones.append(workspace.member_path(member))
                _clone(workspace, member, catalog.repositories[member.repository], writer)
            for member, trunk in promotions.items():
                path = workspace.member_path(member)
                writer.create_branch(path, workspace.branch, f"refs/heads/{trunk}")
                promoted.append((path, trunk))
            write_json(workspace.record, updated.to_record())
        except Exception as exc:
            for path, trunk in reversed(promoted):
                writer.undo_promotion(path, workspace.branch, trunk)
            for path in clones:
                if path.is_dir():
                    shutil.rmtree(path)
            if isinstance(exc, PermissionError):
                raise ValueError(f"{exc}; grant write access to AGENT_FLOW_WORKSPACE_ROOT") from exc
            raise
    return updated


def _plan_additions(
    workspace: Workspace,
    requested: tuple[Member, ...],
    catalog: Catalog,
) -> tuple[list[Member], dict[Member, str]]:
    known = {member.repository: member for member in workspace.members}
    additions: list[Member] = []
    promotions: dict[Member, str] = {}
    for member in requested:
        trunk = catalog.repositories[member.repository].trunk
        if old := known.get(member.repository):
            if old.role == "changed" or member.role == "reference":
                raise ValueError(f"{member.repository}: already a {old.role} member")
            checkout = require_member_checkout(workspace, member, trunk)
            if SubprocessGitAdapter(checkout.root).branch_tip(workspace.branch) is not None:
                raise ValueError(f"{member.repository}: workspace branch {workspace.branch!r} already exists locally")
            promotions[member] = trunk
        else:
            path = workspace.member_path(member)
            if path.exists() or path.is_symlink():
                raise ValueError(f"{member.repository}: member destination already exists: {path}")
            additions.append(member)
    _check_names((*workspace.members, *additions))
    _check_protection(workspace, requested, catalog)
    return additions, promotions


def creation_result(workspace: Workspace, catalog: Catalog) -> dict:
    included = {member.repository for member in workspace.members}
    return {
        "id": workspace.id,
        "branch": workspace.branch,
        "path": str(workspace.directory),
        "members": [
            {
                "name": member.name,
                "repository": member.repository,
                "role": member.role,
                "path": str(workspace.member_path(member)),
                "branch": require_member_checkout(workspace, member).branch,
                "trunk": repository.trunk if (repository := catalog.repositories.get(member.repository)) else None,
            }
            for member in workspace.members
        ],
        "neighbours": sorted(set(catalog.neighbours(included)) - included),
    }


@dataclass(frozen=True)
class Inspection:
    rows: list[dict]
    reasons: list[str]
    ignored: int
    last_activity: str | None


class WorkspaceFiles:
    """Local filesystem boundary for deletion and activity inspection."""

    def remove(self, path: Path) -> None:
        if path.is_dir():
            shutil.rmtree(path)

    def latest_write(self, root: Path, paths: tuple[str, ...]) -> float:
        newest = root.stat().st_mtime
        for relative in paths:
            path = root / relative
            if not path.parent.resolve().is_relative_to(root):
                continue
            try:
                newest = max(newest, path.lstat().st_mtime, path.parent.stat().st_mtime)
            except FileNotFoundError:
                continue
        return newest


def inspect(workspace: Workspace, files: WorkspaceFiles) -> Inspection:
    rows = []
    reasons: list[str] = []
    ignored = 0
    activity = 0.0
    local = workspace.directory is not None and workspace.directory.is_dir()
    for member in workspace.members:
        path = workspace.member_path(member) if local else None
        findings: list[str] = []
        if path is not None:
            try:
                require_member_checkout(workspace, member)
                git = SubprocessGitAdapter(path)
                findings, has_ignored = git.local_work()
                ignored += has_ignored
                activity = max(activity, git.latest_commit_time(), files.latest_write(path, git.workspace_files()))
            except (OSError, ValueError, RuntimeError) as exc:
                findings.append(str(exc))
        reasons.extend(f"{member.name}: {finding}" for finding in findings)
        rows.append(
            {
                "name": member.name,
                "repository": member.repository,
                "role": member.role,
                "path": str(path) if path is not None else None,
                "findings": findings,
            }
        )
    if local and workspace.directory is not None:
        names = {member.name for member in workspace.members}
        reasons.extend(
            f"unexpected entry in workspace: {path.name}"
            for path in sorted(workspace.directory.iterdir())
            if path.name not in names
        )
    return Inspection(
        rows, reasons, ignored, datetime.fromtimestamp(activity).astimezone().isoformat() if activity else None
    )


def _report(workspace: Workspace, inspection: Inspection) -> dict:
    local = workspace.directory is not None and workspace.directory.is_dir()
    return {
        "id": workspace.id,
        "branch": workspace.branch,
        "path": str(workspace.directory) if local else None,
        "last_activity": inspection.last_activity,
        "deletion": {
            "status": "unsafe" if inspection.reasons else "safe",
            "reasons": inspection.reasons,
        }
        if local
        else None,
        "members": inspection.rows,
    }


def list_workspaces(home: Path, files: WorkspaceFiles, *, all_records: bool) -> dict:
    return {
        "schema_version": 1,
        "workspaces": [
            _report(workspace, inspect(workspace, files))
            for workspace in workspace_records(home)
            if all_records or (workspace.directory is not None and workspace.directory.is_dir())
        ],
    }


def delete(
    home: Path,
    files: WorkspaceFiles,
    workspace_id: str,
    *,
    force: bool,
    collection: tuple[Workspace, dict[str, str]] | None = None,
) -> dict:
    with locked_workspace(workspace_id, home) as workspace:
        inspection = inspect(workspace, files)
        if inspection.reasons and not force:
            raise ValueError(f"{workspace_id}: unsafe to delete:\n" + "\n".join(inspection.reasons))
        if collection is not None:
            _check_collection_snapshot(workspace, *collection)
        present = workspace.directory is not None and workspace.directory.is_dir()
        if workspace.directory is not None:
            files.remove(workspace.directory)
        for owner in (workspace.state / "executions").glob("*/owner.json"):
            record_path = workspace.store / "executions" / owner.parent.name / "execution.json"
            record = read_json(record_path)
            if record["status"] in {"active", "paused"}:
                record.update(status="abandoned", finished_at=timestamp())
                write_json(record_path, record)
        files.remove(workspace.state)
        return {
            "id": workspace_id,
            "deleted": present,
            "bindings_cleared": True,
            "findings": inspection.reasons,
            "members_with_ignored_files": inspection.ignored,
        }


def _check_collection_snapshot(workspace: Workspace, observed: Workspace, tips: dict[str, str]) -> None:
    if workspace != observed:
        raise ValueError(f"{workspace.id}: workspace membership or clone location changed during collection")
    for member in workspace.members:
        if member.role != "changed":
            continue
        checkout = require_member_checkout(workspace, member)
        git = SubprocessGitAdapter(checkout.root)
        if checkout.branch != workspace.branch or git.branch_tip(workspace.branch) != tips.get(member.name):
            raise ValueError(f"{member.repository}: branch or tip changed during collection")


def _member_state(
    workspace: Workspace,
    member: Member,
    repo: Repository | None,
    github: GitHubAdapter,
) -> tuple[str, str | None, str | None]:
    url = None
    tip = None
    off_branch = False
    try:
        checkout = require_member_checkout(workspace, member)
        off_branch = checkout.branch != workspace.branch
        git = SubprocessGitAdapter(checkout.root)
        tip = git.branch_tip(workspace.branch)
        parent = github.repository(member.repository).parent
        request = find_pull_request(
            github,
            member.repository,
            workspace.branch,
            [member.repository, *([parent] if parent else [])],
        )
        url = request.url if request is not None else None
        if off_branch:
            return "off branch", url, tip
        if repo is None or tip is None:
            return "unknown", url, tip
        if request is None:
            return ("unpublished" if git.beyond_trunk(workspace.branch, repo.trunk) else "untouched"), url, tip
        if request.state == "merged":
            return ("merged" if tip == request.head else "ahead of merge"), url, tip
        return {"open": "in review", "closed": "rejected upstream"}.get(request.state, "unknown"), url, tip
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        pass
    return ("off branch" if off_branch else "unknown"), url, tip


def _verdict(states: list[str], reasons: list[str]) -> tuple[str, str]:
    if reasons:
        return "unsafe", "; ".join(reasons)
    for state in ("off branch", "unknown", "in review", "ahead of merge", "unpublished", "rejected upstream"):
        if state in states:
            return state, f"at least one changed member is {state}"
    if not states:
        return "reference only", "no changed members"
    if all(state == "untouched" for state in states):
        return "empty", "all changed members are untouched"
    return "collectable", "every changed member is merged or untouched and at least one is merged"


def collect(home: Path, catalog: Catalog, github: GitHubAdapter, files: WorkspaceFiles, *, apply: bool) -> dict:
    rows = []
    for workspace in workspace_records(home):
        if workspace.directory is None or not workspace.directory.is_dir():
            continue
        inspection = inspect(workspace, files)
        row = _report(workspace, inspection)
        states = []
        tips = {}
        for member, member_row in zip(workspace.members, row["members"], strict=True):
            state, url = (None, None)
            if member.role == "changed":
                state, url, tip = _member_state(workspace, member, catalog.repositories.get(member.repository), github)
                states.append(state)
                if tip is not None:
                    tips[member.name] = tip
            member_row.update(state=state, pull_request=url)
        verdict, reason = _verdict(states, inspection.reasons)
        deleted = False
        if apply and verdict == "collectable":
            try:
                deleted = delete(home, files, workspace.id, force=False, collection=(workspace, tips))["deleted"]
            except (OSError, ValueError, RuntimeError) as exc:
                verdict, reason = "unsafe", str(exc)
                updated = _report(workspace, inspect(workspace, files))
                for member, old in zip(updated["members"], row["members"], strict=True):
                    member.update(state=old["state"], pull_request=old["pull_request"])
                row = updated
        row.update(verdict=verdict, reason=reason, deleted=deleted)
        rows.append(row)
    return {"schema_version": 1, "workspaces": rows}
