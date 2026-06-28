"""Claude adapter placeholder."""

from __future__ import annotations

from agent_flow.models import ProjectConfig


def install(config: ProjectConfig) -> dict[str, object]:
    """Return unsupported status for Claude in the MVP."""

    return {"adapter": "claude", "enabled": False, "project": config.name}
