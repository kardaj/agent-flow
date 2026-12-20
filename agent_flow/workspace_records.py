"""Portable workspace definitions and machine-local clone bindings."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.catalog import NAME, valid_branch
from agent_flow.storage import digest, read_json, state_home, workspace_home
from agent_flow.user_settings import load_user_settings, user_settings

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True)
class Member:
    repository: str
    role: str

    @property
    def name(self) -> str:
        return self.repository.split("/")[1]


@dataclass(frozen=True)
class Workspace:
    id: str
    branch: str
    members: tuple[Member, ...]
    store: Path
    state: Path
    directory: Path | None

    @property
    def record(self) -> Path:
        return self.store / "workspace.json"

    @property
    def binding(self) -> Path:
        return self.state / "clones.json"

    @property
    def lock(self) -> Path:
        return self.state.with_name(self.id + ".lock")

    def member_path(self, member: Member) -> Path:
        if self.directory is None:
            raise ValueError(f"{self.id}: no workspace clones on this machine")
        return self.directory / member.name

    def to_record(self) -> dict:
        return {
            "schema_version": 1,
            "id": self.id,
            "branch": self.branch,
            "members": [{"repository": member.repository, "role": member.role} for member in self.members],
        }


def workspace_root(home: Path) -> Path:
    value = os.environ.get("AGENT_FLOW_WORKSPACE_ROOT")
    if value is None:
        value = load_user_settings().get("workspace_root")
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError(
            f"set AGENT_FLOW_WORKSPACE_ROOT or workspace_root in {user_settings()} to an absolute clone directory"
        )
    root = Path(value).resolve()
    nested = root == home / "workspaces"
    if root.is_relative_to(home) and not nested:
        raise ValueError(f"workspace_root must be separate from the work home: {root}")
    existing = next(path for path in (root, *root.parents) if path.exists())
    if not existing.is_dir():
        raise ValueError(f"workspace_root is not a directory: {existing}")
    checkout = SubprocessGitAdapter(existing).checkout_info()
    if checkout is not None and not (nested and checkout.root == home):
        raise ValueError(f"workspace_root must be outside a Git checkout: {root}")
    return root


def workspace_location(workspace_id: str, home: Path) -> Workspace:
    if not ID.fullmatch(workspace_id):
        raise ValueError(f"invalid workspace ID: {workspace_id!r}")
    store = home / "workspaces" / workspace_id
    state_parent = state_home() / digest(str(home)) / "workspaces"
    state = state_parent / workspace_id
    for path in (store.parent, store, state_parent, state):
        if path.is_symlink():
            raise ValueError(f"workspace storage cannot be a symbolic link: {path}")
    return Workspace(workspace_id, "", (), store, state, None)


def workspace_record(workspace_id: str, home: Path) -> Workspace:
    location = workspace_location(workspace_id, home)
    if not location.record.is_file():
        raise ValueError(f"unknown workspace {workspace_id!r}; no record at {location.record}")
    raw = read_json(location.record)
    branch = raw.get("branch")
    rows = raw.get("members")
    if (
        raw.get("schema_version") != 1
        or raw.get("id") != workspace_id
        or not isinstance(branch, str)
        or not valid_branch(branch)
        or not isinstance(rows, list)
        or not rows
    ):
        raise ValueError(f"invalid workspace record: {location.record}")
    members = _parse_members(rows, location.record)
    directory = _read_binding(location, home)
    return Workspace(workspace_id, branch, members, location.store, location.state, directory)


def _parse_members(rows: list, record: Path) -> tuple[Member, ...]:
    members = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"invalid member in {record}")
        repository, role = row.get("repository"), row.get("role")
        if not isinstance(repository, str):
            raise ValueError(f"invalid repository in {record}")
        parts = repository.split("/")
        if len(parts) != 2 or not all(NAME.fullmatch(part) for part in parts) or role not in ("changed", "reference"):
            raise ValueError(f"invalid member in {record}")
        members.append(Member(repository, role))
    if len({member.name.casefold() for member in members}) != len(members):
        raise ValueError(f"duplicate member directory in {record}")
    return tuple(members)


def _read_binding(location: Workspace, home: Path) -> Path | None:
    directory = None
    if location.binding.is_file():
        path = read_json(location.binding).get("path")
        if not isinstance(path, str):
            raise ValueError(f"invalid workspace clone binding: {location.binding}")
        directory = Path(path)
        nested = directory == location.store / "clones"
        if (
            not directory.is_absolute()
            or directory != directory.resolve()
            or (not nested and (directory.name != location.id or directory.is_relative_to(home)))
            or home.is_relative_to(directory)
        ):
            raise ValueError(f"invalid workspace clone directory in {location.binding}: {directory}")
    return directory


def workspace_records(home: Path) -> list[Workspace]:
    return [
        workspace_record(record.parent.name, home) for record in sorted((home / "workspaces").glob("*/workspace.json"))
    ]


def select_workspace(directory: Path, workspace_id: str | None = None) -> Workspace | None:
    home = workspace_home()
    if workspace_id is not None:
        workspace = workspace_record(workspace_id, home)
        if workspace.directory is None or not workspace.directory.is_dir():
            raise ValueError(f"{workspace_id}: workspace has a record but no clones on this machine")
        return workspace
    directory = directory.resolve()
    for workspace in workspace_records(home):
        if (
            workspace.directory is not None
            and workspace.directory.is_dir()
            and directory.is_relative_to(workspace.directory)
        ):
            return workspace
    return None
