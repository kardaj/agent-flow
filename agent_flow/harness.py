"""Read-only, project-independent exports consumed by user-level harnesses."""

from __future__ import annotations

import tomllib
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

import click
from harness_manifest import ToolManifest, from_dict

# No heading: consumers place the bullets in AGENTS.md or CLAUDE.md.
INSTRUCTIONS = """\
- Before repository work, run `agent-flow agent discover` (or `.agent-flow/cli.sh agent discover` for an embedded installation). If configured, follow its returned instruction; otherwise continue normally without initializing agent-flow.
- Use only the `agent` command group, with storage options after `agent`. Use `agent current` and `agent paths` to find the current brief, execution, and workflow files; repeat discovery after changing checkout or branch. Keep stealth workflow files outside the source checkout.
- Root commands are operator-only. Do not work around a denied command or a discovery error.
"""

INSTALLED_COMMANDS = ("agent-flow",)
EMBEDDED_COMMANDS = (".agent-flow/cli.sh", "./.agent-flow/cli.sh", "agent-flow/cli.sh", "./agent-flow/cli.sh")


def manifest_source() -> Traversable:
    """Find the bundled manifest, or its canonical file in a source installation."""
    bundled = resources.files("agent_flow.assets").joinpath("tool-manifest.toml")
    if bundled.is_file():
        return bundled
    return Path(__file__).resolve().parents[1] / "tool-manifest.toml"


def tool_manifest() -> ToolManifest:
    """Load the tool-owned manifest without resolving any environment values."""
    return from_dict(tomllib.loads(manifest_source().read_text(encoding="utf-8")))


def command_policy(installed: click.Group, embedded: click.Group) -> dict:
    """Export the same schema-1 prefix policy accepted by harness-factory.

    A broad executable deny would also deny the agent prefix, so enumerate
    operator commands from Click's registry instead. Unknown invocations are
    not granted permission by this policy.
    """
    allow = []
    deny = []
    unsandboxed = []
    for commands, group in ((INSTALLED_COMMANDS, installed), (EMBEDDED_COMMANDS, embedded)):
        with click.Context(group, **group.context_settings) as context:
            root_options = [option for param in group.get_params(context) for option in param.opts]
        for command in commands:
            allow.append({"command": [command, "agent"], "reason": "agent-flow agent workflow operations"})
            unsandboxed.append(
                {
                    "command": [command, "agent"],
                    "reason": "configured reviewers need their provider home and native sandbox; stealth state is external",
                }
            )
            for name in sorted((set(group.commands) - {"agent"}) | set(root_options)):
                deny.append(
                    {
                        "command": [command, name],
                        "reason": "operator-only entry point; agents must use the agent group with options after agent",
                    }
                )
    return {"schema": 1, "allow": allow, "deny": deny, "unsandboxed": unsandboxed}
