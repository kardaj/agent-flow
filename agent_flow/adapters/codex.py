"""Codex adapter helpers."""

from __future__ import annotations

import json
from pathlib import Path

from agent_flow.adapters.agent_cli import reject_review_arguments
from agent_flow.models import ProjectConfig


def install(config: ProjectConfig) -> Path:
    """Install the repo-local Codex skill."""

    from agent_flow.workflow import install_codex

    return install_codex(config)


def plan(config: ProjectConfig, mode: str, brief_path: Path | None = None) -> dict[str, object]:
    """Return a Codex invocation plan."""

    from agent_flow.workflow import launch_plan

    return launch_plan(config, mode, brief_path)


def review_args(args: list[str], model: str, reasoning_effort: str) -> list[str]:
    """Build the native isolated, read-only Codex reviewer options."""

    reject_review_arguments(
        args,
        "codex",
        {
            "--model",
            "-m",
            "--sandbox",
            "-s",
            "--cd",
            "-C",
            "--ephemeral",
            "--json",
            "--output-schema",
            "--output-last-message",
            "-o",
            "--dangerously-bypass-approvals-and-sandbox",
            "--yolo",
            "-y",
            "--dangerously-bypass-hook-trust",
            "--approve-for-me",
            "--full-auto",
        },
        {"model", "model_reasoning_effort", "sandbox_mode", "sandbox_permissions", "approval_policy"},
    )
    return [
        "exec",
        *args,
        "--ephemeral",
        "--sandbox",
        "read-only",
        "--model",
        model,
        "-c",
        f"model_reasoning_effort={json.dumps(reasoning_effort)}",
    ]
