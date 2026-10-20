"""Verify exports with the user's actual parser and both provider renderers."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/Users/hassene/.dotfiles")

from harness_factory import ClaudeAdapter, CodexAdapter, Environment, block, instructions
from harness_factory.command_policy import parse_command_policy


def export(name):
    return subprocess.check_output([sys.executable, "-c", "from agent_flow.cli import main; main()", name], text=True)


payload = export("lockdown")
policy = parse_command_policy(payload, name="agent-flow")
body = export("instructions").strip()
environment = Environment(
    name="test", rules=(policy,), instruction_sets=(instructions("agent-flow", block("Agent workflow", body)),)
)
with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    CodexAdapter().write_policy_preview(environment, root / "codex")
    ClaudeAdapter().write_policy_preview(environment, root / "claude")
    codex = (root / "codex/rules/agent-flow.rules").read_text()
    claude = json.loads((root / "claude/settings.json").read_text())
    assert 'pattern = ["agent-flow", "agent"]' in codex
    assert 'pattern = ["agent-flow", "init"]' in codex
    for entry in json.loads(payload)["allow"]:
        prefix = " ".join(entry["command"])
        assert f"Bash({prefix} *)" in claude["permissions"]["allow"]
        assert f"{prefix} *" in claude["sandbox"]["excludedCommands"]
    for entry in json.loads(payload)["deny"]:
        prefix = " ".join(entry["command"])
        assert f"Bash({prefix} *)" in claude["permissions"]["deny"]
    for path in (root / "codex/AGENTS.md", root / "claude/CLAUDE.md"):
        assert body in path.read_text()
print("Actual harness-factory parser and Codex/Claude renderers accepted both exports.")
