"""Claude adapter helpers."""

from __future__ import annotations

from agent_flow.adapters.agent_cli import reject_review_arguments
from agent_flow.models import ProjectConfig


def install(config: ProjectConfig) -> dict[str, object]:
    """Return unsupported status for Claude in the MVP."""

    return {"adapter": "claude", "enabled": False, "project": config.name}


def review_args(args: list[str], model: str, reasoning_effort: str | None) -> list[str]:
    """Build a non-interactive Claude reviewer with native plan permissions."""

    reject_review_arguments(
        args,
        "claude",
        {
            "--print",
            "-p",
            "--permission-mode",
            "--output-format",
            "--input-format",
            "--verbose",
            "--model",
            "--effort",
            "--dangerously-skip-permissions",
            "--allow-dangerously-skip-permissions",
        },
    )
    return [
        *args,
        "--print",
        "--permission-mode",
        "plan",
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        model,
        *(["--effort", reasoning_effort] if reasoning_effort is not None else []),
    ]
