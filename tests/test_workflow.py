from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner
from pytest import MonkeyPatch

from agent_flow.adapters.agent_cli import (
    AgentCliCommandNotFoundError,
    AgentCliInvocation,
    AgentCliResult,
    SubprocessAgentCliAdapter,
)
from agent_flow.adapters.git import GitBranchMutation, GitCommandResult, SubprocessGitAdapter
from agent_flow.brief import read_brief, validate_brief
from agent_flow.cli import cli
from agent_flow.config import load_config
from agent_flow.models import GateName
from agent_flow.project import Project
from agent_flow.workflow import gate_status, mark_gate_clean, start_change, update_agents_md_instruction


class FakeGitAdapter:
    def __init__(self, branches: set[str] | None = None, current_branch: str = "main") -> None:
        self.branches = branches or {current_branch}
        self.current_branch = current_branch
        self.calls: list[str] = []

    def ensure_branch(self, branch: str) -> GitBranchMutation:
        self.calls.append(branch)
        previous_branch = self.current_branch
        if self.current_branch == branch:
            return GitBranchMutation("already_current", branch, previous_branch=previous_branch)
        if branch in self.branches:
            self.current_branch = branch
            return GitBranchMutation("switched", branch, previous_branch=previous_branch)
        self.branches.add(branch)
        self.current_branch = branch
        return GitBranchMutation("created", branch, previous_branch=previous_branch)


class ObservingGitAdapter(FakeGitAdapter):
    def __init__(self, source: Path) -> None:
        super().__init__()
        self.source = source
        self.started_at_during_git_call: list[str] = []

    def ensure_branch(self, branch: str) -> GitBranchMutation:
        self.started_at_during_git_call.append(str(read_brief(self.source).frontmatter["started_at"]))
        return super().ensure_branch(branch)


class FakeAgentCliAdapter:
    invocations: list[AgentCliInvocation] = []

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        self.invocations.append(invocation)
        return AgentCliResult(0)


def use_fake_agent_cli(monkeypatch: MonkeyPatch) -> list[AgentCliInvocation]:
    FakeAgentCliAdapter.invocations = []
    monkeypatch.setattr("agent_flow.cli.SubprocessAgentCliAdapter", FakeAgentCliAdapter)
    return FakeAgentCliAdapter.invocations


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


def test_start_creates_branch_before_workflow_file_mutations(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")
    git = ObservingGitAdapter(brief.path)

    result = start_change(project.config, brief.id, git_adapter=git)
    expected_branch = f"change/{brief.id}"

    assert result["branch_action"] == "created"
    assert result["git"]["previous_branch"] == "main"
    assert git.current_branch == expected_branch
    assert expected_branch in git.branches
    assert git.started_at_during_git_call == [""]


def test_start_switches_to_existing_branch(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")
    expected_branch = f"change/{brief.id}"
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")
    git = FakeGitAdapter(branches={"main", expected_branch})

    result = start_change(project.config, brief.id, git_adapter=git)

    assert result["branch_action"] == "switched"
    assert git.current_branch == expected_branch


def test_start_skips_git_when_branch_creation_is_disabled(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    project.config.create_branch_on_start = False
    brief = project.new_change("Add Public API")
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")
    git = FakeGitAdapter()

    result = start_change(project.config, brief.id, git_adapter=git)

    assert result["branch_action"] == "not_mutated"
    assert result["git"]["message"] == "branch creation on start disabled"
    assert git.calls == []


def test_subprocess_git_adapter_creates_missing_branch(tmp_path: Path) -> None:
    branches = {"main"}
    current = {"branch": "main"}
    commands: list[list[str]] = []

    def runner(command: list[str], cwd: Path) -> GitCommandResult:
        commands.append(command)
        assert cwd == tmp_path
        if command == ["git", "branch", "--show-current"]:
            return GitCommandResult(0, current["branch"])
        if command == ["git", "rev-parse", "--verify", "--quiet", "refs/heads/change/test"]:
            return GitCommandResult(0 if "change/test" in branches else 1)
        if command == ["git", "switch", "-c", "change/test"]:
            branches.add("change/test")
            current["branch"] = "change/test"
            return GitCommandResult(0)
        return GitCommandResult(1, stderr="unexpected command")

    mutation = SubprocessGitAdapter(tmp_path, runner=runner).ensure_branch("change/test")

    assert mutation.action == "created"
    assert mutation.previous_branch == "main"
    assert current["branch"] == "change/test"
    assert commands[-1] == ["git", "switch", "-c", "change/test"]


def test_subprocess_git_adapter_reports_unavailable_repository(tmp_path: Path) -> None:
    def runner(command: list[str], cwd: Path) -> GitCommandResult:
        return GitCommandResult(128, stderr="not a git repository")

    mutation = SubprocessGitAdapter(tmp_path, runner=runner).ensure_branch("change/test")

    assert mutation.action == "unavailable"
    assert mutation.message == "git repository unavailable"


def test_subprocess_git_adapter_surfaces_switch_failures(tmp_path: Path) -> None:
    def runner(command: list[str], cwd: Path) -> GitCommandResult:
        if command == ["git", "branch", "--show-current"]:
            return GitCommandResult(0, "main")
        if command == ["git", "rev-parse", "--verify", "--quiet", "refs/heads/change/test"]:
            return GitCommandResult(0)
        return GitCommandResult(1, stderr="local changes would be overwritten")

    try:
        SubprocessGitAdapter(tmp_path, runner=runner).ensure_branch("change/test")
    except RuntimeError as exc:
        assert str(exc) == "local changes would be overwritten"
    else:
        raise AssertionError("expected switch failure")


def test_subprocess_git_adapter_handles_missing_git_executable(tmp_path: Path) -> None:
    def runner(command: list[str], cwd: Path) -> GitCommandResult:
        raise FileNotFoundError

    mutation = SubprocessGitAdapter(tmp_path, runner=runner).ensure_branch("change/test")

    assert mutation.action == "unavailable"


def test_agent_cli_invocation_builds_codex_command_line() -> None:
    invocation = AgentCliInvocation("codex", "codex", [], "Prompt", "implement")

    assert invocation.command_line() == ["codex", "Prompt"]


def test_agent_cli_invocation_builds_claude_command_line() -> None:
    invocation = AgentCliInvocation("claude", "claude", [], "Prompt", "clarify")

    assert invocation.command_line() == ["claude", "Prompt"]


def test_subprocess_agent_cli_adapter_uses_shared_command_line() -> None:
    calls: list[list[str]] = []
    invocation = AgentCliInvocation("codex", "codex", ["exec"], "Prompt", "implement")

    def runner(command: list[str]) -> AgentCliResult:
        calls.append(command)
        return AgentCliResult(0)

    result = SubprocessAgentCliAdapter(runner=runner).launch(invocation)

    assert result.returncode == 0
    assert calls == [invocation.command_line()]


def test_subprocess_agent_cli_adapter_reports_missing_command() -> None:
    invocation = AgentCliInvocation("claude", "claude", [], "Prompt", "implement")

    def runner(command: list[str]) -> AgentCliResult:
        raise FileNotFoundError

    try:
        SubprocessAgentCliAdapter(runner=runner).launch(invocation)
    except AgentCliCommandNotFoundError as exc:
        assert str(exc) == "adapter command not found: claude"
    else:
        raise AssertionError("expected missing command")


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
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(cli, ["clarify"], catch_exceptions=False)

    assert result.exit_code == 0
    assert invocations[0].command == "codex"
    assert "raw clarification chat" in invocations[0].prompt
    assert "No Change Brief was provided" in invocations[0].prompt


def test_cli_clarify_with_brief_launches_brief_targeted_chat(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add thing")
    monkeypatch.chdir(tmp_path)
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(cli, ["clarify", str(brief.path)], catch_exceptions=False)

    assert result.exit_code == 0
    assert invocations[0].command == "codex"
    assert "brief-targeted clarification" in invocations[0].prompt
    assert str(brief.path) in invocations[0].prompt


def test_cli_implement_without_argument_launches_current_change(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add thing")
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")
    project.start(brief.id)
    monkeypatch.chdir(tmp_path)
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(cli, ["implement"], catch_exceptions=False)

    assert result.exit_code == 0
    assert invocations[0].command == "codex"
    assert "brief-targeted implementation" in invocations[0].prompt
    assert str(tmp_path / "changes" / "current" / "CHANGE.md") in invocations[0].prompt


def test_cli_implement_with_raw_objective_launches_ad_hoc_chat(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(cli, ["implement", "Fix the frobnicator"], catch_exceptions=False)

    assert result.exit_code == 0
    assert invocations[0].command == "codex"
    assert "ad hoc implementation" in invocations[0].prompt
    assert "Fix the frobnicator" in invocations[0].prompt
