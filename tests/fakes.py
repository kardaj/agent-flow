"""Stateful fakes for outside-world adapters used by workflow tests."""

from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

from agent_flow.adapters.agent_cli import AgentCliCommandNotFoundError, AgentCliInvocation, AgentCliResult


class FakeAgentCli:
    """Agent CLI adapter that records launches instead of starting a provider process.

    Inject it through the root Click context object: `CliRunner().invoke(cli, args, obj=CliAdapters(agent_cli=fake))`.
    """

    def __init__(self, *, installed: bool = True) -> None:
        self.installed = installed
        self.invocations: list[AgentCliInvocation] = []

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        if not self.installed:
            raise AgentCliCommandNotFoundError(invocation.command)
        self.invocations.append(invocation)
        return AgentCliResult(0)


class StructuredReviewProvider:
    """Replay native provider events and record actual CLI arguments outside the project."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        directory.mkdir()
        self.events = directory / "events.jsonl"
        self.exit_status = directory / "exit-status"
        self.args = directory / "args"
        self.prompt = directory / "prompt"
        self.cwd = directory / "cwd"
        self.calls = directory / "calls"
        for provider in ("codex", "claude"):
            executable = directory / provider
            executable.write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' launch >> {shlex.quote(str(self.calls))}\n"
                f"pwd > {shlex.quote(str(self.cwd))}\n"
                f"printf '%s\\n' \"$@\" > {shlex.quote(str(self.args))}\n"
                'while [ "$#" -gt 1 ]; do shift; done\n'
                f'if [ "$1" = "-" ]; then cat > {shlex.quote(str(self.prompt))}; '
                f'else printf "%s" "$1" > {shlex.quote(str(self.prompt))}; fi\n'
                f"cat {shlex.quote(str(self.events))}\n"
                "printf '%s\\n' 'provider diagnostic' >&2\n"
                f'exit "$(cat {shlex.quote(str(self.exit_status))})"\n'
            )
            executable.chmod(0o755)

    def complete(self, report: Any, *, provider: str = "codex", returncode: int = 0) -> None:
        if provider == "codex":
            events = [
                {"type": "thread.started", "thread_id": "test-review-session"},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "PRIVATE EXPLORATION"}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(report)}},
                {"type": "turn.completed"},
            ]
        else:
            events = [
                {
                    "type": "result",
                    "subtype": "success",
                    "is_error": False,
                    "session_id": "test-review-session",
                    "structured_output": report,
                }
            ]
        self.events.write_text("".join(json.dumps(event) + "\n" for event in events))
        self.exit_status.write_text(str(returncode))
