"""Installed CLI migration exercised in disposable embedded projects."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest


def invoke(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["agent-flow", *args], cwd=root, capture_output=True, text=True)


def initialized(root: Path) -> None:
    result = invoke(root, "init", "--no-agent")
    assert result.returncode == 0, result.stderr


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}


MANAGED_BLOCK = "<!-- agent-flow:start -->\n## Agent Workflow\nold instructions\n<!-- agent-flow:end -->\n"


def legacy_installation(root: Path, *, unmanaged: bool) -> None:
    """Model files written by the pre-migration init and a user-edited template."""
    initialized(root)
    assets = root / ".agent-flow"
    (assets / "templates/prompts").mkdir(parents=True)
    (assets / "cli.sh").write_text("old wrapper\n")
    (assets / "agent-flow.pyz").write_bytes(b"old binary")
    (assets / "templates/prompts/implement.md.j2").write_text("custom template\n")
    if unmanaged:
        (assets / "notes.txt").write_text("user notes\n")
    (root / "AGENTS.md").write_text("# Before\n\n" + MANAGED_BLOCK + "\n## After\nUser instructions.\n")
    (root / "pyproject.toml").write_text(
        '# host comment\n[project]\nname = "host"\n\n'
        '[tool.agent-flow]\nmode = "embedded"\nlocal_cli = ".agent-flow/cli.sh"\nextra = true\n\n'
        '[tool.other]\nvalue = "preserve" # user comment\n'
    )


@pytest.mark.parametrize("unmanaged", [False, True])
def test_sync_removes_legacy_installation_and_preserves_user_content_idempotently(
    tmp_path: Path, unmanaged: bool
) -> None:
    legacy_installation(tmp_path, unmanaged=unmanaged)
    result = invoke(tmp_path, "sync")
    assert result.returncode == 0, result.stderr
    assert "Local CLI:" not in result.stdout
    assert "Embedded artifact:" not in result.stdout
    assets = tmp_path / ".agent-flow"
    assert not (assets / "cli.sh").exists()
    assert not (assets / "agent-flow.pyz").exists()
    assert not (assets / "templates").exists()
    if unmanaged:
        assert (assets / "notes.txt").read_text() == "user notes\n"
    else:
        assert not assets.exists()
    assert (tmp_path / "AGENTS.md").read_text() == "# Before\n\n## After\nUser instructions.\n"
    assert (tmp_path / "pyproject.toml").read_text() == (
        '# host comment\n[project]\nname = "host"\n\n[tool.other]\nvalue = "preserve" # user comment\n'
    )
    before = snapshot(tmp_path)
    assert invoke(tmp_path, "sync").returncode == 0
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("extra", [False, True])
def test_sync_deletes_hand_edited_skill_and_keeps_other_skill_files(tmp_path: Path, extra: bool) -> None:
    initialized(tmp_path)
    skill = tmp_path / ".agents/skills/agent-flow"
    other = tmp_path / ".agents/skills/other/SKILL.md"
    skill.mkdir(parents=True)
    other.parent.mkdir()
    (skill / "SKILL.md").write_text("hand edited\n")
    other.write_text("unrelated\n")
    if extra:
        (skill / "notes.txt").write_text("keep\n")
    assert invoke(tmp_path, "sync").returncode == 0
    assert not (skill / "SKILL.md").exists()
    assert skill.exists() is extra
    if extra:
        assert (skill / "notes.txt").read_text() == "keep\n"
    assert other.read_text() == "unrelated\n"


@pytest.mark.parametrize("text", [MANAGED_BLOCK, "## Agent Workflow\nlegacy instructions\n", "# User\n"])
def test_sync_only_removes_marked_instructions(tmp_path: Path, text: str) -> None:
    initialized(tmp_path)
    path = tmp_path / "AGENTS.md"
    path.write_text(text)
    assert invoke(tmp_path, "sync").returncode == 0
    if text == MANAGED_BLOCK:
        assert not path.exists()
    else:
        assert path.read_text() == text


@pytest.mark.parametrize("target", ["assets", "skill", "instructions", "pyproject"])
def test_sync_preserves_cleanup_targets_outside_checkout(tmp_path: Path, target: str) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    initialized(checkout)
    external = tmp_path / "external"
    (external / "templates/prompts").mkdir(parents=True)
    (external / "templates/prompts/implement.md.j2").write_text("external template\n")
    (external / "SKILL.md").write_text("external skill\n")
    (external / "AGENTS.md").write_text("# User instructions\n\n" + MANAGED_BLOCK)
    (external / "pyproject.toml").write_text("[tool.agent-flow]\nextra = true\n")
    if target == "assets":
        link = checkout / ".agent-flow"
        link.symlink_to(external, target_is_directory=True)
    elif target == "skill":
        link = checkout / ".agents/skills/agent-flow"
        link.parent.mkdir(parents=True)
        link.symlink_to(external, target_is_directory=True)
    else:
        name = "AGENTS.md" if target == "instructions" else "pyproject.toml"
        link = checkout / name
        link.symlink_to(external / name)
    before = snapshot(external)
    result = invoke(checkout, "sync")
    assert result.returncode == 0, result.stderr
    assert snapshot(external) == before
    assert link.is_symlink()


def test_sync_from_source_checkout_never_reinstalls_global_tool(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    legacy_installation(checkout, unmanaged=False)
    source = Path(__file__).resolve().parents[1]
    shutil.copytree(source / "agent_flow", checkout / "agent_flow", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(source / "tool-manifest.toml", checkout / "tool-manifest.toml")
    binaries = tmp_path / "bin"
    binaries.mkdir()
    uv = binaries / "uv"
    uv.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > uv-invocation\nexit 97\n')
    uv.chmod(0o755)
    result = subprocess.run(
        ["agent-flow", "sync"],
        cwd=checkout,
        env={**os.environ, "PATH": f"{binaries}{os.pathsep}{os.environ['PATH']}", "PYTHONPATH": str(checkout)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert not (checkout / "uv-invocation").exists()
    assert "global agent-flow tool" not in result.stderr
    assert not (checkout / ".agent-flow").exists()


def use_legacy_cleanup_paths(config: Path) -> None:
    """Select custom instruction and skill cleanup paths through legacy settings."""

    config.write_text(
        config.read_text()
        + (
            '\n[instructions]\nupdate_agents_md = false\nagents_md_path = "docs/AGENTS.md"\n'
            "[integration]\nupdate_pyproject = true\n"
            '[adapters.codex]\nskill_dir = "tools/codex-skill"\n'
        )
    )


def test_legacy_config_validates_and_only_selects_cleanup_paths(tmp_path: Path) -> None:
    initialized(tmp_path)
    config = tmp_path / "agent-flow.config"
    use_legacy_cleanup_paths(config)
    agents = tmp_path / "docs/AGENTS.md"
    agents.parent.mkdir()
    agents.write_text(MANAGED_BLOCK)
    skill = tmp_path / "tools/codex-skill/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("hand edited")
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "host"\n')
    result = invoke(tmp_path, "agent", "validate", "config", "--intended", str(config))
    assert json.loads(result.stdout)["ok"] is True
    assert invoke(tmp_path, "sync").returncode == 0
    assert not agents.exists()
    assert not skill.parent.exists()
    assert pyproject.read_text() == '[project]\nname = "host"\n'


def test_init_creates_embedded_workflow_and_status_discoverable_by_the_installed_cli(tmp_path: Path) -> None:
    result = invoke(tmp_path, "init", "--name", "Example", "--flavor", "python-backend", "--no-agent")
    assert result.returncode == 0, result.stderr

    config = tomllib.loads((tmp_path / "agent-flow.config").read_text())
    assert config == {
        "project": {"name": "Example", "flavor": "python-backend"},
        "surfaces": {
            "enabled": [
                "api",
                "persistence",
                "background_jobs",
                "external_integrations",
                "auth",
                "observability",
                "configuration",
            ]
        },
    }
    assert not (tmp_path / ".agent-flow").exists()
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / "pyproject.toml").exists()
    assert not (tmp_path / "prompts").exists()
    for directory in ("briefs", "current/gates", "done"):
        assert (tmp_path / "changes" / directory).is_dir()
    ignored = (tmp_path / ".gitignore").read_text().splitlines()
    assert "changes/current/" in ignored
    assert "changes/briefs/.gates/" in ignored

    status = invoke(tmp_path, "agent", "status")
    assert status.returncode == 0, status.stderr
    data = json.loads(status.stdout)
    assert data["project"] == {"name": "Example", "flavor": "python-backend"}
    assert data["checks"]["config_exists"] is True


def test_init_preserves_existing_instructions_and_pyproject(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    pyproject = tmp_path / "pyproject.toml"
    agents.write_text(MANAGED_BLOCK)
    pyproject.write_text("[tool.agent-flow]\nextra = true\n")
    before = {path: path.read_bytes() for path in (agents, pyproject)}
    initialized(tmp_path)
    assert {path: path.read_bytes() for path in before} == before


@pytest.mark.parametrize("flag", ["--agents-md", "--no-agents-md"])
def test_init_rejects_retired_options_before_writing(tmp_path: Path, flag: str) -> None:
    result = invoke(tmp_path, "init", flag)
    assert result.returncode == 2
    assert "No such option" in result.stderr
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("args", [("install", "codex"), ("agent", "templates")])
def test_retired_commands_fail_as_unknown_commands(tmp_path: Path, args: tuple[str, ...]) -> None:
    result = invoke(tmp_path, *args)
    assert result.returncode == 2
    assert "No such command" in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_prompts_and_new_briefs_ignore_retired_templates_before_sync(tmp_path: Path) -> None:
    initialized(tmp_path)
    templates = tmp_path / ".agent-flow/templates"
    (templates / "prompts").mkdir(parents=True)
    (templates / "briefs").mkdir()
    (templates / "prompts/implement.md.j2").write_text("retired custom prompt")
    (templates / "briefs/change.md.j2").write_text("retired custom brief")
    result = invoke(tmp_path, "agent", "prompt", "implement")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("You are implementing a repository change.")
    assert "agent-flow agent status" in result.stdout
    assert "cli.sh" not in result.stdout
    assert "retired custom" not in result.stdout
    discovery = invoke(tmp_path, "agent", "discover")
    assert discovery.returncode == 0, discovery.stderr
    assert "agent-flow agent prompt" in discovery.stdout
    assert "cli.sh" not in discovery.stdout
    result = invoke(tmp_path, "new", "example")
    assert result.returncode == 0, result.stderr
    brief = next((tmp_path / "changes/briefs").glob("*.md")).read_text()
    assert "# Change Brief" in brief
    assert "retired custom" not in brief
