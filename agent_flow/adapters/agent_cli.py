"""Agent CLI adapter boundary for external agent processes."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class AgentCliInvocation:
    """Invocation for an external agent CLI."""

    adapter: str
    command: str
    args: list[str]
    prompt: str
    mode: str
    prompt_via_stdin: bool = False
    cwd: Path | None = None

    def command_line(self) -> list[str]:
        """Build the command line shared by real adapters and fakes."""

        prompt_argument = "-" if self.prompt_via_stdin else self.prompt
        return [self.command, *self.args, prompt_argument]

    def stdin_text(self) -> str | None:
        """Return prompt input when the invocation reads instructions from stdin."""

        return self.prompt if self.prompt_via_stdin else None


@dataclass(frozen=True)
class AgentCliResult:
    """Result from launching an external agent CLI."""

    returncode: int


class AgentCliCommandNotFoundError(RuntimeError):
    """Raised when an external agent CLI executable is missing."""

    def __init__(self, command: str) -> None:
        super().__init__(f"adapter command not found: {command}")
        self.command = command


class AgentCliAdapter(Protocol):
    """Small interface for launching external agent CLIs."""

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        """Launch an agent process."""


AgentCliRunner = Callable[[list[str], str | None, Path | None], AgentCliResult]


class SubprocessAgentCliAdapter:
    """Agent CLI adapter backed by subprocess."""

    def __init__(self, runner: AgentCliRunner | None = None) -> None:
        self._runner = runner or _run_agent_cli

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        """Launch the requested agent CLI."""

        try:
            return self._runner(invocation.command_line(), invocation.stdin_text(), invocation.cwd)
        except FileNotFoundError as exc:
            raise AgentCliCommandNotFoundError(invocation.command) from exc


def _run_agent_cli(command: list[str], stdin_text: str | None, cwd: Path | None) -> AgentCliResult:
    completed = subprocess.run(command, check=False, cwd=cwd, input=stdin_text, text=True)
    return AgentCliResult(completed.returncode)
