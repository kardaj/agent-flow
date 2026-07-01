"""Agent CLI adapter boundary for external agent processes."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class AgentCliInvocation:
    """Invocation for an external agent CLI."""

    adapter: str
    command: str
    args: list[str]
    prompt: str
    mode: str

    def command_line(self) -> list[str]:
        """Build the command line shared by real adapters and fakes."""

        return [self.command, *self.args, self.prompt]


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


AgentCliRunner = Callable[[list[str]], AgentCliResult]


class SubprocessAgentCliAdapter:
    """Agent CLI adapter backed by subprocess."""

    def __init__(self, runner: AgentCliRunner | None = None) -> None:
        self._runner = runner or _run_agent_cli

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        """Launch the requested agent CLI."""

        try:
            return self._runner(invocation.command_line())
        except FileNotFoundError as exc:
            raise AgentCliCommandNotFoundError(invocation.command) from exc


def _run_agent_cli(command: list[str]) -> AgentCliResult:
    completed = subprocess.run(command, check=False)
    return AgentCliResult(completed.returncode)
