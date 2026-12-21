"""Exercise the public exports and embedded interface in disposable projects."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import click
from harness_manifest import InstructionBlock, expand_shell_command, from_json, load_manifest, resolve_manifest, to_json

from agent_flow.cli import cli


def run_cli(root: Path, *args: str) -> subprocess.CompletedProcess:
    command = ["agent-flow"]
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


def test_exports_are_project_independent_and_leave_no_files(tmp_path):
    (tmp_path / "agent-flow.config").write_text("invalid TOML [[[")
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    policy = json.loads(run_cli(tmp_path, "lockdown").stdout)
    assert set(policy) == {"schema", "allow", "deny", "unsandboxed"}
    assert policy["schema"] == 1
    manifest_output = run_cli(tmp_path, "manifest").stdout
    assert "cli.sh" not in json.dumps(policy)
    assert "cli.sh" not in manifest_output
    manifest = load_manifest(Path(__file__).resolve().parents[1] / "tool-manifest.toml")
    assert from_json(to_json(manifest)) == manifest
    assert from_json(manifest_output) == manifest
    assert manifest_output == to_json(manifest)
    assert manifest.vars == ("AGENT_FLOW_HOME",)
    assert manifest.optional_vars == ("AGENT_FLOW_REPOS_CONFIG", "AGENT_FLOW_WORKSPACE_ROOT")
    assert manifest.writable_roots == (
        Path("${AGENT_FLOW_HOME}"),
        Path("~/.local/state/agent-flow"),
        Path("${AGENT_FLOW_WORKSPACE_ROOT}"),
    )
    assert manifest.installs == ()
    assert manifest.instructions is not None
    assert manifest.instructions.harnesses == ("codex", "claude")
    assert manifest.instructions.blocks == (
        InstructionBlock(
            "Agent-flow work homes",
            "Do not use agent-flow work homes as scratch space or store anything there outside agent-flow records "
            "and managed workspaces.\n",
        ),
    )
    assert [(skill.name, skill.invocation) for skill in manifest.skills] == [
        ("clarify-brief", "user"),
        ("implement-brief", "user"),
    ]
    assert json.loads(manifest_output)["schema_version"] == 4
    assert manifest.network_domains == ()
    resolved = resolve_manifest(manifest, home=tmp_path, variables={"AGENT_FLOW_HOME": str(tmp_path / "work")})
    assert resolved.writable_roots == (tmp_path / "work", tmp_path / ".local/state/agent-flow")
    resolved = resolve_manifest(
        manifest,
        home=tmp_path,
        variables={"AGENT_FLOW_HOME": str(tmp_path / "work"), "AGENT_FLOW_WORKSPACE_ROOT": str(tmp_path / "clones")},
    )
    assert resolved.writable_roots[-1] == tmp_path / "clones"
    assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert not Path(os.environ["AGENT_FLOW_HOME"]).exists()
    assert not Path(os.environ["AGENT_FLOW_STATE_HOME"]).exists()


def test_policy_allows_agent_prefixes_and_denies_registered_operator_commands(tmp_path):
    policy = json.loads(run_cli(tmp_path, "lockdown").stdout)
    with click.Context(cli, **cli.context_settings) as context:
        root_options = {option for parameter in cli.get_params(context) for option in parameter.opts}
    operator_entries = (set(cli.commands) - {"agent"}) | root_options
    assert {tuple(entry["command"]) for entry in policy["deny"]} == {("agent-flow", name) for name in operator_entries}
    for name in operator_entries:
        assert decision(policy, ["agent-flow", name]) == "deny"
    for executable in ("agent-flow",):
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
            "manifest",
            "--help",
            "-h",
        ):
            assert decision(policy, [executable, name]) == "deny"
        assert decision(policy, [executable, "start"]) is None
        assert decision(policy, [executable, "instructions"]) is None
        assert decision(policy, [executable]) is None
    for name in ("home", "init", "close", "remote-alias", "--home", "--config", "--mode", "--execution"):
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


def test_agent_sync_and_prompts_stay_under_installed_agent_prefix(tmp_path):
    run_cli(tmp_path, "init", "--no-agent")
    result = run_cli(tmp_path, "agent", "sync")
    assert "Synchronized agent-flow" in result.stdout
    for mode in ("init-config", "configure", "implement", "clarify"):
        prompt = run_cli(tmp_path, "agent", "prompt", mode).stdout
        assert "agent-flow agent" in prompt
        assert "cli.sh" not in prompt


def test_exported_skills_enter_their_workflow_through_the_agent_group(tmp_path):
    manifest = from_json(run_cli(tmp_path, "manifest").stdout)
    policy = json.loads(run_cli(tmp_path, "lockdown").stdout)
    run_cli(tmp_path, "init", "--no-agent")
    initialized = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    for skill, mode in zip(manifest.skills, ("clarify", "implement"), strict=True):
        assert skill.invocation == "user"
        assert skill.body.index("`agent-flow agent discover`") < skill.body.index(f"`agent-flow agent {mode} ")
        assert '`"configured": false`' in skill.body
        assert "do not initialize it" in skill.body
        assert "Do not start a separate" in skill.body
        assert "Root commands are operator-only" in skill.body
        assert decision(policy, ["agent-flow", "agent", mode]) == "allow"
        workflow = run_cli(tmp_path, "agent", "prompt", mode).stdout
        assert all(line not in skill.body for line in workflow.splitlines() if len(line) > 40)
        assert run_cli(tmp_path, "agent", mode, "--ad-hoc" if mode == "clarify" else "Fix it").stdout.startswith(
            workflow.rstrip()
        )
    assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == initialized
