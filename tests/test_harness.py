"""Exercise the public exports and embedded interface in disposable projects."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from harness_manifest import expand_shell_command, from_json, load_manifest, to_json


def run_cli(root: Path, *args: str, embedded: bool = False) -> subprocess.CompletedProcess:
    command = (
        ["./.agent-flow/cli.sh"] if embedded else [sys.executable, "-c", "from agent_flow.cli import main; main()"]
    )
    return subprocess.run(
        [*command, *args],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
        text=True,
        capture_output=True,
        check=True,
    )


def decision(policy: dict, command: list[str]) -> str | None:
    """The schema-1 consumer matches prefixes, with deny taking precedence."""
    for effect in ("deny", "allow"):
        if any(command[: len(entry["command"])] == entry["command"] for entry in policy[effect]):
            return effect
    return None


@pytest.mark.parametrize("embedded", [False, True])
def test_exports_are_project_independent_and_leave_no_files(tmp_path, embedded):
    if embedded:
        run_cli(tmp_path, "init", "--no-agent")
    (tmp_path / "agent-flow.config").write_text("invalid TOML [[[")
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    policy = json.loads(run_cli(tmp_path, "lockdown", embedded=embedded).stdout)
    assert set(policy) == {"schema", "allow", "deny", "unsandboxed"}
    assert policy["schema"] == 1
    instructions = run_cli(tmp_path, "instructions", embedded=embedded).stdout
    assert all(line.startswith("- ") for line in instructions.splitlines())
    assert "agent-flow agent discover" in instructions
    assert "operator-only" in instructions
    manifest_output = run_cli(tmp_path, "manifest", embedded=embedded).stdout
    manifest = load_manifest(Path(__file__).resolve().parents[1] / "tool-manifest.toml")
    assert from_json(to_json(manifest)) == manifest
    assert from_json(manifest_output) == manifest
    assert manifest_output == to_json(manifest)
    assert manifest.vars == ("AGENT_FLOW_HOME",)
    assert manifest.writable_roots == (Path("${AGENT_FLOW_HOME}"), Path("~/.local/state/agent-flow"))
    assert manifest.installs == ()
    assert manifest.instructions.blocks[0].body == instructions
    assert manifest.network_domains == ()
    assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert not Path(os.environ["AGENT_FLOW_HOME"]).exists()
    assert not Path(os.environ["AGENT_FLOW_STATE_HOME"]).exists()


def test_policy_allows_agent_prefixes_and_denies_registered_operator_commands(tmp_path):
    policy = json.loads(run_cli(tmp_path, "lockdown").stdout)
    for executable in (
        "agent-flow",
        ".agent-flow/cli.sh",
        "./.agent-flow/cli.sh",
        "agent-flow/cli.sh",
        "./agent-flow/cli.sh",
    ):
        for args in (
            ["discover"],
            ["--home", "/work", "--mode", "stealth", "current"],
            ["execution", "update", "adopt"],
            ["sync"],
        ):
            assert decision(policy, [executable, "agent", *args]) == "allow"
        for name in (
            "new",
            "sync",
            "configure",
            "clarify",
            "implement",
            "finish",
            "status",
            "lockdown",
            "instructions",
            "manifest",
            "--help",
            "-h",
        ):
            assert decision(policy, [executable, name]) == "deny"
        assert decision(policy, [executable, "start"]) is None
        assert decision(policy, [executable]) is None
    for name in ("home", "init", "close", "remote-alias", "install", "--home", "--config", "--mode", "--execution"):
        assert decision(policy, ["agent-flow", name]) == "deny"
    assert {tuple(entry["command"]) for entry in policy["unsandboxed"]} == {
        tuple(entry["command"]) for entry in policy["allow"]
    }


def test_manifest_rules_match_the_registered_command_policy(tmp_path):
    """Keep the inline policy aligned as operator commands and options evolve."""
    manifest = from_json(run_cli(tmp_path, "manifest").stdout)
    policy = json.loads(run_cli(tmp_path, "lockdown").stdout)
    for effect in ("allow", "deny"):
        prefixes = {
            prefix
            for rule in manifest.rules.rules
            if rule.effect == effect
            for prefix in expand_shell_command(rule.target)
        }
        assert prefixes == {tuple(entry["command"]) for entry in policy[effect]}
    assert set(manifest.rules.sandbox_excluded_commands) == {
        " ".join(entry["command"]) + " *" for entry in policy["unsandboxed"]
    }


def test_manifest_exports_without_environment_variable_values(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_FLOW_HOME")
    manifest = from_json(run_cli(tmp_path, "manifest").stdout)
    assert manifest.writable_roots == (Path("${AGENT_FLOW_HOME}"), Path("~/.local/state/agent-flow"))
    assert list(tmp_path.iterdir()) == []


def test_embedded_agent_sync_and_prompts_stay_under_agent_prefix(tmp_path):
    run_cli(tmp_path, "init", "--no-agent")
    result = run_cli(tmp_path, "agent", "sync", embedded=True)
    assert "Synchronized agent-flow" in result.stdout
    for mode in ("init-config", "configure", "implement", "clarify"):
        prompt = run_cli(tmp_path, "agent", "prompt", mode, embedded=True).stdout
        assert ".agent-flow/cli.sh agent" in prompt
        assert ".agent-flow/cli.sh sync" not in prompt
