"""Project discovery helpers."""

from __future__ import annotations

from pathlib import Path


def discover_root(start: Path | None = None) -> Path:
    """Find the nearest configured project root, or return the current directory."""

    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "agent-flow.config").exists():
            return candidate
    from agent_flow.adapters.git import SubprocessGitAdapter

    checkout = SubprocessGitAdapter(current).checkout_info()
    return checkout.root if checkout else current
