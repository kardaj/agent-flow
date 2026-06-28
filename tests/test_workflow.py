from __future__ import annotations

from pathlib import Path
from typing import Any

from click.testing import CliRunner
from pytest import MonkeyPatch

from agent_flow.brief import read_brief, validate_brief
from agent_flow.cli import cli
from agent_flow.config import load_config
from agent_flow.models import GateName
from agent_flow.project import Project
from agent_flow.workflow import gate_status, mark_gate_clean, start_change, update_agents_md_instruction


def test_init_creates_config_prompts_templates_and_gitignored_current(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-backend")

    assert project.config.paths.config.exists()
    assert (tmp_path / "prompts" / "agent-flow-implement.md").exists()
    assert (tmp_path / ".agent-flow" / "templates" / "prompts" / "implement.md.j2").exists()
    assert (tmp_path / "changes" / "briefs").is_dir()
    assert (tmp_path / "changes" / "current").is_dir()
    assert (tmp_path / "changes" / "done").is_dir()
    assert "changes/current/" in (tmp_path / ".gitignore").read_text()
    agents_md = (tmp_path / "AGENTS.md").read_text()
    assert "# AGENTS.md instructions" not in agents_md
    assert "<!-- agent-flow:start -->" in agents_md
    assert "<!-- agent-flow:end -->" in agents_md
    assert "prompts/agent-flow-implement.md" in agents_md


def test_agents_md_update_migrates_legacy_section_and_preserves_content(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text(
        "# Existing Instructions\n\n"
        "Keep this.\n\n"
        "## Agent Workflow\n\n"
        "- Old agent-flow instruction.\n\n"
        "## Other Section\n\n"
        "Keep this too.\n"
    )

    update_agents_md_instruction(project.config)
    first_update = agents_md.read_text()
    update_agents_md_instruction(project.config)

    assert agents_md.read_text() == first_update
    assert "# Existing Instructions" in first_update
    assert "## Other Section" in first_update
    assert "<!-- agent-flow:start -->" in first_update
    assert "<!-- agent-flow:end -->" in first_update
    assert "Old agent-flow instruction" not in first_update


def test_new_change_allocates_sequence_and_validates(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)

    first = project.new_change("Add Public API")
    second = project.new_change("Improve errors")

    assert first.id == "0001-add-public-api"
    assert second.id == "0002-improve-errors"
    assert validate_brief(project.config, first.path).ok


def test_start_requires_fresh_brief_gate(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")

    result = gate_status(project.config, GateName.BRIEF_REVIEW.value, brief.path)

    assert result["state"] == "QUALITY_GATE_REQUIRED"


def test_start_prepares_current_after_gate(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")

    result = start_change(project.config, brief.id)
    current_change = result["current"]
    source = read_brief(brief.path)

    assert current_change["id"] == brief.id
    assert (tmp_path / "changes" / "current" / "CHANGE.md").exists()
    assert (tmp_path / "changes" / "current" / "WORKBOOK.md").exists()
    assert source.frontmatter["started_at"]


def test_finish_archives_current_and_removes_source_brief(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")
    project.start(brief.id)

    result = project.finish()
    archive = Path(result["archive"])

    assert (archive / "CHANGE.md").exists()
    assert (archive / "WORKBOOK.md").exists()
    assert (archive / "SUMMARY.md").exists()
    assert not brief.path.exists()
    assert not (tmp_path / "changes" / "current" / "CHANGE.md").exists()
    assert read_brief(archive / "CHANGE.md").frontmatter["status"] == "done"


def test_cli_agent_status_outputs_json(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["agent", "status"], catch_exceptions=False)

    assert result.exit_code == 0
    assert '"project"' in result.output


def test_cli_new_uses_discovered_config(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["new", "Add thing"], catch_exceptions=False)

    assert result.exit_code == 0
    config = load_config(tmp_path)
    assert (config.paths.briefs / "0001-add-thing.md").exists()


def test_cli_clarify_without_argument_launches_raw_interactive_chat(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    calls: list[list[str]] = []

    def fake_run(command: list[str], check: bool = False) -> Any:
        calls.append(command)

        class Completed:
            returncode = 0

        return Completed()

    monkeypatch.setattr("agent_flow.cli.subprocess.run", fake_run)

    result = CliRunner().invoke(cli, ["clarify"], catch_exceptions=False)

    assert result.exit_code == 0
    assert calls[0][0] == "codex"
    assert "raw clarification chat" in calls[0][-1]
    assert "No Change Brief was provided" in calls[0][-1]


def test_cli_clarify_with_brief_launches_brief_targeted_chat(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add thing")
    monkeypatch.chdir(tmp_path)
    calls: list[list[str]] = []

    def fake_run(command: list[str], check: bool = False) -> Any:
        calls.append(command)

        class Completed:
            returncode = 0

        return Completed()

    monkeypatch.setattr("agent_flow.cli.subprocess.run", fake_run)

    result = CliRunner().invoke(cli, ["clarify", str(brief.path)], catch_exceptions=False)

    assert result.exit_code == 0
    assert calls[0][0] == "codex"
    assert "brief-targeted clarification" in calls[0][-1]
    assert str(brief.path) in calls[0][-1]
