"""Adapter helpers and the supported agent provider table."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from agent_flow.adapters.agent_cli import reject_review_arguments

if TYPE_CHECKING:  # pragma: no cover - typing only
    from agent_flow.models import ProjectConfig

CLAUDE_HOST_ENV = "CLAUDECODE"

CODEX_REVIEW_OWNED_FLAGS = frozenset(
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
    }
)
CODEX_REVIEW_OWNED_CONFIG_KEYS = frozenset(
    {"model", "model_reasoning_effort", "service_tier", "sandbox_mode", "sandbox_permissions", "approval_policy"}
)
CLAUDE_REVIEW_OWNED_FLAGS = frozenset(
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
    }
)


def codex_review_args(
    args: list[str], model: str, effort: str | None, *, delegation: bool = False, tier: str | None = None
) -> list[str]:
    """Build the native isolated, read-only Codex reviewer options."""

    delegation_keys = {
        "agents",
        "agents.enabled",
        "agents.default_subagent_model",
        "agents.default_subagent_reasoning_effort",
    }
    reject_review_arguments(
        args,
        "codex",
        CODEX_REVIEW_OWNED_FLAGS,
        CODEX_REVIEW_OWNED_CONFIG_KEYS | delegation_keys if delegation else CODEX_REVIEW_OWNED_CONFIG_KEYS,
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
        f"model_reasoning_effort={json.dumps(effort)}",
        *(["-c", f"service_tier={json.dumps(tier)}"] if tier is not None else []),
        *(
            [
                "-c",
                "agents.enabled=true",
                "-c",
                f"agents.default_subagent_model={json.dumps(model)}",
                "-c",
                f"agents.default_subagent_reasoning_effort={json.dumps(effort)}",
            ]
            if delegation
            else []
        ),
    ]


def claude_review_args(args: list[str], model: str | None, effort: str | None) -> list[str]:
    """Build a non-interactive Claude reviewer with native plan permissions."""

    reject_review_arguments(args, "claude", CLAUDE_REVIEW_OWNED_FLAGS)
    return [
        *args,
        "--print",
        "--permission-mode",
        "plan",
        "--output-format",
        "stream-json",
        "--verbose",
        *(["--model", model] if model else []),
        *(["--effort", effort] if effort is not None else []),
    ]


@dataclass(frozen=True, kw_only=True)
class Provider:
    """One supported agent CLI provider."""

    name: str
    default_command: str
    review_args_builder: Callable[[list[str], str, str | None], list[str]] = field(repr=False)
    interactive_args: tuple[str, ...] = ()
    exec_args: tuple[str, ...] = ()
    prompt_via_stdin: bool = False

    def launch_args(self, mode: str, extra_args: Sequence[str]) -> list[str]:
        """Return the launch arguments for a configured adapter mode."""

        leading = self.exec_args if mode == "exec" else self.interactive_args
        return [*leading, *extra_args]

    def review_args(self, extra_args: Sequence[str], model: str, effort: str | None) -> list[str]:
        """Return the provider-native isolated read-only reviewer arguments."""

        return self.review_args_builder(list(extra_args), model, effort)


PROVIDERS: dict[str, Provider] = {
    "codex": Provider(
        name="codex",
        default_command="codex",
        exec_args=("exec",),
        prompt_via_stdin=True,
        review_args_builder=codex_review_args,
    ),
    "claude": Provider(
        name="claude",
        default_command="claude",
        exec_args=("-p",),
        review_args_builder=claude_review_args,
    ),
}


def resolve_provider(explicit: str | None, environ: Mapping[str, str], config: "ProjectConfig") -> str:
    """Resolve the launch provider from an explicit choice, the host environment, then config."""

    provider = explicit or ("claude" if CLAUDE_HOST_ENV in environ else config.adapters.default)
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider: {provider!r}; expected one of: {', '.join(sorted(PROVIDERS))}")
    return provider
