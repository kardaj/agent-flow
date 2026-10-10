"""Implementation launch UX exercised through disposable embedded projects."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from agent_flow.project import Project
from agent_flow.workflow import mark_gate_clean


def launch_project(root: Path, *, automatic: bool = False, available: bool = True) -> tuple[Path, bytes]:
    """Replace the provider process with a tiny executable that captures its prompt."""

    Project.init(root, update_agents_md=False)
    provider = root / "fake-codex"
    if available:
        provider.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > launch.txt\n")
        provider.chmod(0o755)
    config = root / "agent-flow.config"
    config.write_text(
        '[project]\nname = "Example"\nflavor = "python-lib"\n\n'
        f"[workflow]\nstart_launches_agent = {str(automatic).lower()}\n\n"
        f"[adapters.codex]\ncommand = {json.dumps(str(provider))}\n"
    )
    return root / ".agent-flow/cli.sh", config.read_bytes()


@pytest.mark.parametrize("answer,launched", [("y\n", True), ("n\n", False), ("\n", False)])
def test_implement_offers_one_time_launch_when_automatic_launch_is_disabled(
    tmp_path: Path, answer: str, launched: bool
) -> None:
    local_cli, original_config = launch_project(tmp_path)
    project = Project.discover(tmp_path)
    brief = project.new_change("example").path
    mark_gate_clean(project.config, "brief-review", brief, "reviewer")

    result = subprocess.run(
        [str(local_cli), "implement", brief.stem], cwd=tmp_path, input=answer, capture_output=True, text=True
    )

    assert result.returncode == 0, result.stderr
    assert "workflow.start_launches_agent = false" in result.stdout
    assert "Start implementation with codex anyway? [y/N]" in result.stdout
    assert '"enabled": false' not in result.stdout
    assert (tmp_path / "agent-flow.config").read_bytes() == original_config
    capture = tmp_path / "launch.txt"
    assert capture.exists() is launched
    if launched:
        assert "brief-targeted implementation" in capture.read_text()
        assert str(tmp_path / "changes/current/CHANGE.md") in capture.read_text()
        assert (tmp_path / "changes/current/WORKBOOK.md").exists()
    else:
        assert "Implementation session was not started." in result.stdout
        assert not (tmp_path / "changes/current/CHANGE.md").exists()


def test_implement_keeps_automatic_launch_and_ad_hoc_objective(tmp_path: Path) -> None:
    local_cli, _ = launch_project(tmp_path, automatic=True)

    result = subprocess.run(
        [str(local_cli), "implement", "Fix the frobnicator"],
        cwd=tmp_path,
        input="",
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "anyway?" not in result.stdout
    prompt = (tmp_path / "launch.txt").read_text()
    assert "ad hoc implementation" in prompt
    assert "Fix the frobnicator" in prompt


@pytest.mark.parametrize("automatic", [False, True])
@pytest.mark.parametrize(
    "reference",
    ["0001", "0001-missing", "0001-missing.md", "./0001-missing.md", "changes/briefs/0001-missing.md", "absolute"],
)
def test_missing_numbered_brief_fails_without_launch_or_confirmation(
    tmp_path: Path, automatic: bool, reference: str
) -> None:
    local_cli, original_config = launch_project(tmp_path, automatic=automatic)
    if reference == "absolute":
        reference = str(tmp_path / "0001-missing.md")
    result = subprocess.run(
        [str(local_cli), "implement", reference], cwd=tmp_path, input="y\n", capture_output=True, text=True
    )
    assert result.returncode != 0
    assert f"could not resolve brief: {reference}" in result.stderr
    assert str(tmp_path / "changes/briefs") in result.stderr
    assert "--home" in result.stderr
    assert "anyway?" not in result.stdout
    assert not (tmp_path / "launch.txt").exists()
    assert not (tmp_path / "changes/current/CHANGE.md").exists()
    assert (tmp_path / "agent-flow.config").read_bytes() == original_config


@pytest.mark.parametrize("answer,launched", [("y\n", True), ("n\n", False)])
def test_markdown_request_honors_confirmation_without_managed_activation(tmp_path, answer, launched):
    local_cli, original_config = launch_project(tmp_path)
    request = tmp_path / "PLAN.md"
    request.write_text("# Ad hoc request\n\nAdd a frobnicator.\n")
    result = subprocess.run(
        [str(local_cli), "implement", "./PLAN.md"], cwd=tmp_path, input=answer, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "Start implementation with codex anyway? [y/N]" in result.stdout
    assert (tmp_path / "agent-flow.config").read_bytes() == original_config
    assert not (tmp_path / "changes/current/CHANGE.md").exists()
    capture = tmp_path / "launch.txt"
    assert capture.exists() is launched
    if launched:
        assert "Mode: ad hoc implementation" in capture.read_text()
        assert request.read_text() in capture.read_text()


@pytest.mark.parametrize("automatic", [False, True])
def test_implement_reports_missing_command_instead_of_offering_an_unavailable_launch(
    tmp_path: Path, automatic: bool
) -> None:
    local_cli, _ = launch_project(tmp_path, automatic=automatic, available=False)

    result = subprocess.run(
        [str(local_cli), "implement", "Fix the frobnicator"],
        cwd=tmp_path,
        input="y\n",
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "adapter command not found:" in result.stderr
    assert "anyway?" not in result.stdout
    assert not (tmp_path / "launch.txt").exists()


def test_implement_does_not_launch_without_a_confirmation_response(tmp_path: Path) -> None:
    local_cli, original_config = launch_project(tmp_path)

    result = subprocess.run([str(local_cli), "implement"], cwd=tmp_path, input="", capture_output=True, text=True)

    assert result.returncode != 0
    assert not (tmp_path / "launch.txt").exists()
    assert (tmp_path / "agent-flow.config").read_bytes() == original_config


def test_implement_confirmation_uses_the_selected_provider(tmp_path: Path) -> None:
    local_cli, _ = launch_project(tmp_path)
    provider = tmp_path / "claude"
    provider.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > launch.txt\n")
    provider.chmod(0o755)

    result = subprocess.run(
        [str(local_cli), "implement", "Fix the frobnicator", "--provider", "claude"],
        cwd=tmp_path,
        input="y\n",
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"},
    )

    assert result.returncode == 0, result.stderr
    assert "Start implementation with claude anyway? [y/N]" in result.stdout
    assert "Fix the frobnicator" in (tmp_path / "launch.txt").read_text()


@pytest.mark.parametrize("mode", ["configure", "init-config"])
def test_configuration_prompts_explain_the_one_time_implementation_launch(tmp_path: Path, mode: str) -> None:
    local_cli, _ = launch_project(tmp_path)

    result = subprocess.run([str(local_cli), "agent", "prompt", mode], cwd=tmp_path, capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert "explicit `implement` command offers a one-time launch confirmation" in result.stdout
    assert "[adapters.codex.env]" in result.stdout
    assert "CODEX_HOME" in result.stdout
    assert "[adapters.claude.env]" in result.stdout
    assert "CLAUDE_CONFIG_DIR" in result.stdout
    assert "inherited variables take precedence" in result.stdout
    assert "there is no `start` command" in result.stdout
    assert "never creates or switches Git branches" in result.stdout
    assert "unique padded sequence such as `0001`" in result.stdout
    assert "Missing numbered references fail before launch" in result.stdout
    assert "`implement <ordinary.md>`" in result.stdout
    assert "It needs no brief-review gate" in result.stdout


def test_disabled_launch_plan_does_not_expose_personal_environment_defaults(tmp_path: Path) -> None:
    local_cli, _ = launch_project(tmp_path)
    settings = Path(os.environ["AGENT_FLOW_USER_CONFIG"])
    settings.write_text(
        '[adapters.codex.env]\nCODEX_HOME = "/private/personal-home"\nPRIVATE_DEFAULT = "do-not-print"\n'
    )
    result = subprocess.run([str(local_cli), "clarify"], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["enabled"] is False
    assert "personal-home" not in result.stdout
    assert "do-not-print" not in result.stdout
    assert "PRIVATE_DEFAULT" not in result.stdout


def test_other_commands_keep_automatic_launch_disabled(tmp_path: Path) -> None:
    local_cli, _ = launch_project(tmp_path)

    result = subprocess.run([str(local_cli), "clarify"], cwd=tmp_path, input="y\n", capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["enabled"] is False
    assert not (tmp_path / "launch.txt").exists()
