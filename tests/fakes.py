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
    """Replay native provider events and record actual CLI arguments outside the project.

    Launch `n` replays `events-n.jsonl` when present and the final completion otherwise.
    """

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
                f"launch=$(wc -l < {shlex.quote(str(self.calls))} | tr -d ' ')\n"
                f"pwd > {shlex.quote(str(self.cwd))}\n"
                f"printf '%s\\n' \"$@\" > {shlex.quote(str(self.args))}\n"
                'while [ "$#" -gt 1 ]; do shift; done\n'
                f'if [ "$1" = "-" ]; then cat > {shlex.quote(str(self.prompt))}; '
                f'else printf "%s" "$1" > {shlex.quote(str(self.prompt))}; fi\n'
                f'events={shlex.quote(str(directory))}/events-"$launch".jsonl\n'
                f'if [ -f "$events" ]; then cat "$events"; else cat {shlex.quote(str(self.events))}; fi\n'
                "printf '%s\\n' 'provider diagnostic' >&2\n"
                f'exit "$(cat {shlex.quote(str(self.exit_status))})"\n'
            )
            executable.chmod(0o755)

    def complete(self, *reports: Any, provider: str = "codex", returncode: int = 0) -> None:
        """Serve `reports` to successive launches, repeating the last one."""

        for stale in self.directory.glob("events-*.jsonl"):
            stale.unlink()
        for launch, report in enumerate(reports, start=1):
            session = "test-review-session" if launch == 1 else f"test-review-session-{launch}"
            lines = "".join(json.dumps(event) + "\n" for event in self._events(report, provider, session))
            (self.directory / f"events-{launch}.jsonl").write_text(lines)
            self.events.write_text(lines)
        self.exit_status.write_text(str(returncode))

    @staticmethod
    def _events(report: Any, provider: str, session: str) -> list[dict[str, Any]]:
        if provider == "codex":
            return [
                {"type": "thread.started", "thread_id": session},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "PRIVATE EXPLORATION"}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(report)}},
                {"type": "turn.completed"},
            ]
        return [
            {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "session_id": session,
                "structured_output": report,
            }
        ]
