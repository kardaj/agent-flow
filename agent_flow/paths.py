"""Project discovery and path helpers."""

from __future__ import annotations

from pathlib import Path


def discover_root(start: Path | None = None) -> Path:
    """Find the nearest configured project root, or return the current directory."""

    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "agent-flow.config").exists() or (candidate / ".agent-flow" / "config.toml").exists():
            return candidate
    return current


def ensure_relative(path: Path, root: Path) -> str:
    """Return a stable project-relative path where possible."""

    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)
