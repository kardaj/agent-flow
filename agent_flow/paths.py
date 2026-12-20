"""Project discovery helpers."""

from __future__ import annotations

import tomllib
from pathlib import Path

CONFIG_NAME = "agent-flow.config"


def discover_root(start: Path | None = None) -> Path:
    """Find the nearest configured project root, or return the current directory.

    A component-aware repository has one root configuration and lifecycle, so a configuration nested in one of
    its directories never selects a separate workflow.
    """

    from agent_flow.adapters.git import SubprocessGitAdapter
    from agent_flow.storage import workspace_home

    current = (start or Path.cwd()).resolve()
    boundary = None
    nearest = None
    for path in (current, *current.parents):
        if path.name == "clones" and path.parent.parent == workspace_home() / "workspaces":
            boundary = path
            break
        if (path / CONFIG_NAME).exists():
            nearest = path
            break
    if nearest is None:
        checkout = SubprocessGitAdapter(current).checkout_info()
        if boundary and (checkout is None or not checkout.root.is_relative_to(boundary)):
            return boundary
        return checkout.root if checkout else current
    # Find the enclosing checkout from the filesystem, so ordinary discovery starts no Git process.
    root = next((path for path in (nearest, *nearest.parents) if (path / ".git").exists()), None)
    if root is None or root == nearest:
        return nearest
    if _declares_components(root / CONFIG_NAME):
        return root
    try:
        checkout = SubprocessGitAdapter(root).checkout_info()
    except (OSError, RuntimeError, ValueError):
        return nearest
    if checkout is not None and checkout.root == root and _registered_components(checkout.remotes):
        return root
    return nearest


def _declares_components(config: Path) -> bool:
    try:
        return bool(tomllib.loads(config.read_text(encoding="utf-8")).get("components"))
    except (OSError, ValueError):
        return False


def _registered_components(remotes: dict[str, str]) -> bool:
    from agent_flow.storage import match_project, registered_config, work_home

    try:
        matched = match_project(work_home(), remotes)
    except (OSError, ValueError):
        return False
    return matched is not None and _declares_components(registered_config(matched[0]))
