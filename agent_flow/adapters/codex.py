"""Codex adapter helpers."""

from __future__ import annotations

from pathlib import Path

from agent_flow.models import ProjectConfig
from agent_flow.workflow import install_codex, launch_plan


def install(config: ProjectConfig) -> Path:
    """Install the repo-local Codex skill."""

    return install_codex(config)


def plan(config: ProjectConfig, mode: str, brief_path: Path | None = None) -> dict[str, object]:
    """Return a Codex invocation plan."""

    return launch_plan(config, mode, brief_path)
