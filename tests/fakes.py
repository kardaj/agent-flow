"""Stateful fakes for outside-world adapters used by workflow tests."""

from __future__ import annotations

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
