from __future__ import annotations

import json
import os
import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest
from click.testing import CliRunner
from jinja2 import TemplateNotFound, TemplateSyntaxError
from pytest import MonkeyPatch

import agent_flow.structured_surfaces as structured_surfaces
import agent_flow.workflow as workflow_module
from agent_flow import __version__
from agent_flow.adapters.agent_cli import (
    AgentCliCommandNotFoundError,
    AgentCliInvocation,
    AgentCliResult,
    SubprocessAgentCliAdapter,
)
from agent_flow.adapters.git import GitBranchMutation, GitCommandResult, SubprocessGitAdapter
from agent_flow.api_surface import validate_api_surface
from agent_flow.brief import read_brief, validate_brief
from agent_flow.cli import cli
from agent_flow.config import load_config
from agent_flow.flavors import SURFACE_CATALOG, default_surfaces_for_flavor
from agent_flow.models import GateName
from agent_flow.project import Project
from agent_flow.workflow import (
    EMBEDDED_METADATA_NAME,
    _embedded_source_hash,
    _read_embedded_artifact_metadata,
    artifacts_add,
    artifacts_list,
    gate_status,
    mark_gate_clean,
    render_prompts,
    start_change,
    sync_project,
    update_agents_md_instruction,
)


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


VALID_DBML_PAYLOAD = """Table users {
  id integer [pk]
  email varchar [not null, unique]
}

Enum membership_role {
  admin
  member
}
"""

VALID_API_BULLET_PAYLOAD = """- notes:
  - JSON request and response bodies are inherited conventions for all endpoints in this surface.
- POST /data-locations
  - purpose: create a data location for indexed datasets
  - access: qucit users with data indexation write permission
  - request:
    - body:
      - name: string
      - ingestion_mode: "realtime" | "non_realtime"
      - dataset_category_scope: DataLocationDatasetCategoryScope
        - "realtime"
        - "non_realtime"
      - timezone: DataLocationDateTimezone
        - "UTC"
        - "Europe/Paris"
      - filters:
        - country_codes: string[]
      - windows: []
        - starts_at: datetime
        - ends_at?: datetime?
    - headers:
      - X-Idempotency-Key?: string
  - responses:
    - 201: DataLocationResponse
      - id: string readonly server-set
      - name: string
      - dataset_category_scope: DataLocationDatasetCategoryScope
      - timezone: DataLocationDateTimezone
    - 400: ErrorResponse
      - code: string
      - message: string
- GET /data-locations
  - purpose: list data locations
  - access: qucit users with data indexation read permission
  - query:
    - dataset_category_scope?: DataLocationDatasetCategoryScope
  - responses:
    - 200: DataLocationListResponse
      - data: []
        - id: string
        - name: string
        - dataset_category_scope: DataLocationDatasetCategoryScope
    - 400: ErrorResponse
- PUT /data-locations/{data_location_id}
  - purpose: update a data location
  - access: qucit users with data indexation write permission
  - path:
    - data_location_id: string
  - request:
    - body:
      - name?: string
  - responses:
    - 200: DataLocationResponse
    - 400: ErrorResponse
    - 404: ErrorResponse
"""


def _write_structured_backend_contract(
    path: Path,
    *,
    persistence_payload: str = VALID_DBML_PAYLOAD,
    api_payload: str = VALID_API_BULLET_PAYLOAD,
) -> None:
    text = path.read_text()
    start = text.index("## Critical Contact Surfaces")
    end = text.index("## Context", start)
    contact_surface_section = (
        "## Critical Contact Surfaces\n\n"
        "### persistence\n\n"
        f"{persistence_payload.rstrip()}\n\n"
        "### api\n\n"
        f"{api_payload.rstrip()}\n\n"
    )
    path.write_text(text[:start] + contact_surface_section + text[end:])


class FakeAgentCliAdapter:
    invocations: list[AgentCliInvocation] = []

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        self.invocations.append(invocation)
        return AgentCliResult(0)


def use_fake_agent_cli(monkeypatch: MonkeyPatch) -> list[AgentCliInvocation]:
    FakeAgentCliAdapter.invocations = []
    monkeypatch.setattr("agent_flow.cli.SubprocessAgentCliAdapter", FakeAgentCliAdapter)
    return FakeAgentCliAdapter.invocations


def write_fake_python(path: Path, *, version: str, version_ok: bool) -> None:
    path.write_text(
        "\n".join(
            [
                "#!/usr/bin/env sh",
                'if [ "$1" = "-c" ]; then',
                '  case "$2" in',
                '    *"print("*)',
                f'      echo "{version}"',
                "      exit 0",
                "      ;;",
                "  esac",
                f"  if [ {1 if version_ok else 0} -eq 1 ]; then",
                "    exit 0",
                "  fi",
                "  exit 1",
                "fi",
                'echo "$0 $*"',
                "",
            ]
        )
    )
    path.chmod(0o755)


def initialize_git_worktree(root: Path, *, agents_text: str | None = None) -> None:
    subprocess.run(["git", "init", "--quiet"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "tests@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "agent-flow tests"], cwd=root, check=True)
    (root / "README.md").write_text("# Test project\n")
    tracked = ["README.md"]
    if agents_text is not None:
        (root / "AGENTS.md").write_text(agents_text)
        tracked.append("AGENTS.md")
    subprocess.run(["git", "add", "--", *tracked], cwd=root, check=True)
    subprocess.run(["git", "commit", "--quiet", "-m", "initial"], cwd=root, check=True)


def run_management_cli(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    executable = shutil.which("agent-flow")
    assert executable is not None
    return subprocess.run(
        [executable, *args],
        cwd=root,
        capture_output=True,
        check=check,
        text=True,
    )


def write_minimal_config(path: Path, *, name: str = "Example", extra: list[str] | None = None) -> None:
    lines = [
        "[project]",
        f'name = "{name}"',
        'flavor = "python-lib"',
        "",
        "[surfaces]",
        'enabled = ["public_api", "packaging", "configuration", "observability", "tests"]',
        "",
    ]
    if extra:
        lines.extend(extra)
    path.write_text("\n".join(lines))


def test_backend_integration_catalog_and_flavor_defaults_match_ownership_boundaries() -> None:
    surface = SURFACE_CATALOG["backend_integration"]

    assert surface.label == "Backend integration"
    assert {"first-party backend", "application backend", "backend API consumption"} <= set(surface.aliases)
    assert "backend_integration" in default_surfaces_for_flavor("web-app")
    assert "api" not in default_surfaces_for_flavor("web-app")
    assert "backend_integration" in default_surfaces_for_flavor("swift-app")
    assert "api" not in default_surfaces_for_flavor("swift-app")
    assert default_surfaces_for_flavor("python-backend") == [
        "api",
        "persistence",
        "background_jobs",
        "external_integrations",
        "auth",
        "observability",
        "configuration",
        "tests",
    ]
    assert default_surfaces_for_flavor("python-lib") == [
        "public_api",
        "packaging",
        "configuration",
        "observability",
        "tests",
    ]


@pytest.mark.parametrize("flavor", ["web-app", "swift-app"])
def test_client_project_init_writes_backend_integration_default(tmp_path: Path, flavor: str) -> None:
    Project.init(tmp_path, name="Client", flavor=flavor, update_agents_md=False)

    config_data = tomllib.loads((tmp_path / "agent-flow.config").read_text())

    assert config_data["surfaces"]["enabled"] == default_surfaces_for_flavor(flavor)
    assert "backend_integration" in config_data["surfaces"]["enabled"]
    assert "api" not in config_data["surfaces"]["enabled"]


def test_init_creates_config_prompts_without_default_templates_and_gitignored_current(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-backend")
    config_data = tomllib.loads(project.config.paths.config.read_text())

    assert project.config.paths.config.exists()
    assert project.config.paths.config == tmp_path / "agent-flow.config"
    assert config_data == {
        "project": {"name": "Example", "flavor": "python-backend"},
        "surfaces": {"enabled": default_surfaces_for_flavor("python-backend")},
    }
    assert not (tmp_path / ".agent-flow" / "config.toml").exists()
    assert (tmp_path / ".agent-flow" / "cli.sh").exists()
    assert (tmp_path / ".agent-flow" / "agent-flow.pyz").exists()
    assert project.config.paths.gate_dir == tmp_path / "changes" / "current" / "gates"
    assert project.config.paths.artifacts_registry == tmp_path / "changes" / "current" / "artifacts.json"
    assert (tmp_path / "changes" / "current" / "gates").is_dir()
    assert not (tmp_path / ".agent-flow" / "gates").exists()
    assert (tmp_path / "prompts" / "agent-flow-implement.md").exists()
    assert (tmp_path / "prompts" / "agent-flow-configure.md").exists()
    assert (tmp_path / "prompts" / "agent-flow-init-config.md").exists()
    assert not (tmp_path / ".agent-flow" / "templates").exists()
    assert (tmp_path / "changes" / "briefs").is_dir()
    assert (tmp_path / "changes" / "current").is_dir()
    assert (tmp_path / "changes" / "done").is_dir()
    assert "changes/current/" in (tmp_path / ".gitignore").read_text()
    agents_md = (tmp_path / "AGENTS.md").read_text()
    assert "# AGENTS.md instructions" not in agents_md
    assert "<!-- agent-flow:start -->" in agents_md
    assert "<!-- agent-flow:end -->" in agents_md
    assert "This section is managed by `agent-flow sync`" in agents_md
    assert "prompts/agent-flow-implement.md" in agents_md
    assert "quality gates, prompts, or project knowledge" in agents_md
    assert ".agent-flow/cli.sh agent config help" in agents_md
    assert ".agent-flow/cli.sh agent validate config --intended <path>" in agents_md
    assert "do not edit generated prompts directly" in agents_md
    assert "keep `agent_flow/assets/templates` prompts in sync" not in agents_md


def test_cli_init_installs_embedded_assets_in_temporary_project(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "host-project"\n')
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli,
        ["init", "--name", "Example", "--flavor", "python-lib", "--no-agents-md", "--no-agent"],
        catch_exceptions=False,
    )
    status_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    embedded_sync_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )

    prompt = (tmp_path / "prompts" / "agent-flow-implement.md").read_text()
    pyproject = tomllib.loads((tmp_path / "pyproject.toml").read_text())
    config_data = tomllib.loads((tmp_path / "agent-flow.config").read_text())
    status_data = json.loads(status_result.stdout)

    assert result.exit_code == 0
    assert "Synchronized agent-flow" in embedded_sync_result.stdout
    assert (tmp_path / ".agent-flow" / "cli.sh").exists()
    assert (tmp_path / ".agent-flow" / "agent-flow.pyz").exists()
    assert not (tmp_path / ".agent-flow" / "templates").exists()
    assert (tmp_path / "agent-flow.config").exists()
    assert not (tmp_path / ".agent-flow" / "config.toml").exists()
    assert config_data["instructions"] == {"update_agents_md": False}
    assert "catalog" not in config_data["surfaces"]
    assert ".agent-flow/cli.sh agent status" in prompt
    assert "agent-flow agent " not in prompt
    assert pyproject["tool"]["agent-flow"] == {"mode": "embedded", "local_cli": ".agent-flow/cli.sh"}
    assert status_data["project"] == {"name": "Example", "flavor": "python-lib"}


def test_cli_init_local_installs_complete_ignored_workflow_without_tracked_edits(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    source = "# Repository Instructions\n\nKeep tracked guidance.\n"
    initialize_git_worktree(tmp_path, agents_text=source)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "tracked-host"\n')
    subprocess.run(["git", "add", "--", "pyproject.toml"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "--quiet", "-m", "add pyproject"], cwd=tmp_path, check=True)
    pyproject_before = (tmp_path / "pyproject.toml").read_bytes()
    monkeypatch.chdir(tmp_path)

    result = run_management_cli(
        tmp_path,
        "init",
        "--local",
        "--name",
        "Local Example",
        "--flavor",
        "python-lib",
        "--no-agent",
    )
    embedded_status = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    embedded_doctor = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "doctor"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )

    config = tomllib.loads((tmp_path / "agent-flow.config").read_text())
    override = (tmp_path / "AGENTS.override.md").read_text()
    status_data = json.loads(embedded_status.stdout)
    doctor_data = json.loads(embedded_doctor.stdout)
    git_status = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    exclude_path = subprocess.run(
        ["git", "rev-parse", "--git-path", "info/exclude"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    exclude = (tmp_path / exclude_path).resolve().read_text()

    assert result.returncode == 0
    assert "Installation mode: local" in result.stdout
    assert config["installation"] == {"mode": "local"}
    assert config["instructions"] == {
        "update_agents_md": True,
        "agents_md_mode": "generated_override",
        "agents_md_source_path": "AGENTS.md",
        "agents_md_path": "AGENTS.override.md",
    }
    assert config["integration"] == {
        "update_pyproject": False,
        "manage_gitignore": False,
        "require_generated_files_ignored": True,
    }
    assert config["git"]["enabled"] is False
    assert (tmp_path / "AGENTS.md").read_text() == source
    assert override.startswith(source.rstrip() + "\n\n<!-- agent-flow:start -->")
    assert override.count("<!-- agent-flow:start -->") == 1
    assert (tmp_path / "pyproject.toml").read_bytes() == pyproject_before
    assert not (tmp_path / ".gitignore").exists()
    assert git_status.stdout == ""
    assert "/.agent-flow/" in exclude
    assert "/agent-flow.config" in exclude
    assert "/prompts/agent-flow-*.md" in exclude
    assert "/changes/" in exclude
    assert "/AGENTS.override.md" in exclude
    assert ".agents/skills" not in exclude
    assert status_data["installation_mode"] == "local"
    assert status_data["agents_override"] == {
        "source": "AGENTS.md",
        "output": "AGENTS.override.md",
        "source_exists": True,
        "fresh": True,
        "ignored": True,
        "tracked": False,
    }
    assert status_data["repository_clean"] is True
    assert status_data["last_sync_tracked_state_unchanged"] is True
    assert status_data["pyproject_integration"] is False
    assert status_data["gitignore_management"] is False
    assert doctor_data["ok"] is True


def test_local_sync_is_noop_for_managed_files_and_preserves_dirty_tracked_source(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n\nOriginal.\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--name", "Example", "--no-agent")
    assert init_result.returncode == 0
    managed_paths = [
        tmp_path / "agent-flow.config",
        tmp_path / "AGENTS.override.md",
        tmp_path / ".agent-flow" / "agent-flow.pyz",
        tmp_path / ".agent-flow" / "cli.sh",
        tmp_path / ".agent-flow" / "local-sync.json",
        *sorted((tmp_path / "prompts").glob("agent-flow-*.md")),
    ]
    mtimes_before = {path: path.stat().st_mtime_ns for path in managed_paths}

    no_op_sync = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )

    assert "Tracked/index state verification: unchanged" in no_op_sync.stdout
    assert {path: path.stat().st_mtime_ns for path in managed_paths} == mtimes_before

    (tmp_path / "AGENTS.md").write_text("# Instructions\n\nStaged tracked guidance.\n")
    subprocess.run(["git", "add", "--", "AGENTS.md"], cwd=tmp_path, check=True)
    (tmp_path / "AGENTS.md").write_text("# Instructions\n\nLocally edited tracked guidance.\n")
    (tmp_path / "scratch.txt").write_text("unrelated untracked work\n")
    working_diff_before = subprocess.run(
        ["git", "diff", "--binary", "--no-ext-diff", "--"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    staged_diff_before = subprocess.run(
        ["git", "diff", "--cached", "--binary", "--no-ext-diff", "--"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    working_diff_after = subprocess.run(
        ["git", "diff", "--binary", "--no-ext-diff", "--"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    staged_diff_after = subprocess.run(
        ["git", "diff", "--cached", "--binary", "--no-ext-diff", "--"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    status_data = json.loads(
        subprocess.run(
            [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
            cwd=tmp_path,
            capture_output=True,
            check=True,
            text=True,
        ).stdout
    )

    assert working_diff_after == working_diff_before
    assert staged_diff_after == staged_diff_before
    assert "Locally edited tracked guidance." in (tmp_path / "AGENTS.override.md").read_text()
    assert (tmp_path / "scratch.txt").read_text() == "unrelated untracked work\n"
    assert status_data["repository_clean"] is False
    assert status_data["last_sync_tracked_state_unchanged"] is True


def test_local_init_accepts_missing_agents_source_and_rejects_incompatible_or_unsafe_targets(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    missing_source_root = tmp_path / "missing-source"
    missing_source_root.mkdir()
    initialize_git_worktree(missing_source_root)
    monkeypatch.chdir(missing_source_root)

    result = run_management_cli(missing_source_root, "init", "--local", "--no-agent")
    doctor_result = subprocess.run(
        [str(missing_source_root / ".agent-flow" / "cli.sh"), "agent", "doctor"],
        cwd=missing_source_root,
        capture_output=True,
        check=True,
        text=True,
    )

    assert result.returncode == 0
    assert (missing_source_root / "AGENTS.override.md").read_text().startswith("<!-- agent-flow:start -->")
    assert json.loads(doctor_result.stdout)["ok"] is True

    intended = missing_source_root / "intended.toml"
    intended.write_text(
        (missing_source_root / "agent-flow.config")
        .read_text()
        .replace('agents_md_source_path = "AGENTS.md"', 'agents_md_source_path = "AGENTS.override.md"')
        .replace("update_pyproject = false", "update_pyproject = true")
    )
    validation_result = CliRunner().invoke(
        cli,
        ["agent", "validate", "config", "--intended", str(intended)],
        catch_exceptions=False,
    )
    validation = json.loads(validation_result.output)
    assert validation["ok"] is False
    assert {error["code"] for error in validation["errors"]} >= {
        "agents_md_paths_equal",
        "local_installation_contract_invalid",
    }

    config_path = missing_source_root / "agent-flow.config"
    valid_config = config_path.read_text()
    for unsafe_path in (str(missing_source_root / "absolute.md"), "local/../traversal.md"):
        config_path.write_text(
            valid_config.replace(
                'agents_md_path = "AGENTS.override.md"',
                f'agents_md_path = "{unsafe_path}"',
            )
        )
        unsafe_sync = subprocess.run(
            [str(missing_source_root / ".agent-flow" / "cli.sh"), "sync"],
            cwd=missing_source_root,
            capture_output=True,
            check=False,
            text=True,
        )
        assert unsafe_sync.returncode != 0
        assert "instructions.agents_md_path must be a non-empty project-relative path" in unsafe_sync.stderr
    config_path.write_text(valid_config)

    no_agents_result = run_management_cli(
        missing_source_root,
        "init",
        "--local",
        "--no-agents-md",
        "--no-agent",
    )
    assert no_agents_result.returncode == 2
    assert "--local cannot be combined with --no-agents-md" in no_agents_result.stderr

    tracked_target_root = tmp_path / "tracked-target"
    tracked_target_root.mkdir()
    initialize_git_worktree(tracked_target_root, agents_text="# Instructions\n")
    (tracked_target_root / "AGENTS.override.md").write_text("tracked override\n")
    subprocess.run(["git", "add", "--", "AGENTS.override.md"], cwd=tracked_target_root, check=True)
    subprocess.run(["git", "commit", "--quiet", "-m", "track override"], cwd=tracked_target_root, check=True)
    monkeypatch.chdir(tracked_target_root)

    tracked_result = run_management_cli(tracked_target_root, "init", "--local", "--no-agent")

    assert tracked_result.returncode == 1
    assert "local generated targets are tracked: AGENTS.override.md" in tracked_result.stderr
    assert "separate cleanup commit" in tracked_result.stderr
    assert not (tracked_target_root / "agent-flow.config").exists()

    no_git_root = tmp_path / "no-git"
    no_git_root.mkdir()
    monkeypatch.chdir(no_git_root)
    no_git_result = run_management_cli(no_git_root, "init", "--local", "--no-agent")

    assert no_git_result.returncode == 1
    assert "local installation requires a usable Git worktree" in no_git_result.stderr


def test_local_sync_cleans_one_managed_source_block_and_detects_stale_or_malformed_override(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    source = (
        "# Repository Instructions\n\n"
        "Keep this.\n\n"
        "<!-- agent-flow:start -->\n"
        "## Agent Workflow\n\n"
        "Old generated guidance.\n"
        "<!-- agent-flow:end -->\n\n"
        "## More Guidance\n\n"
        "Keep this too.\n"
    )
    initialize_git_worktree(tmp_path, agents_text=source)
    monkeypatch.chdir(tmp_path)
    result = run_management_cli(tmp_path, "init", "--local", "--no-agent")

    override = (tmp_path / "AGENTS.override.md").read_text()
    assert result.returncode == 0
    assert "Old generated guidance." not in override
    assert "Keep this." in override
    assert "Keep this too." in override
    assert override.count("<!-- agent-flow:start -->") == 1

    config_path = tmp_path / "agent-flow.config"
    config_path.write_text(
        config_path.read_text().replace(
            'agents_md_path = "AGENTS.override.md"',
            'agents_md_path = "AGENTS.override.md"\nimplementation_prompt_path = "custom/implement.md"',
        )
    )
    subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    assert "`custom/implement.md`" in (tmp_path / "AGENTS.override.md").read_text()

    (tmp_path / "AGENTS.md").write_text(source + "\n<!-- agent-flow:start -->\n")
    failed_sync = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
    )
    status_data = json.loads(
        subprocess.run(
            [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
            cwd=tmp_path,
            capture_output=True,
            check=True,
            text=True,
        ).stdout
    )
    doctor_data = json.loads(
        subprocess.run(
            [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "doctor"],
            cwd=tmp_path,
            capture_output=True,
            check=True,
            text=True,
        ).stdout
    )

    assert failed_sync.returncode != 0
    assert "malformed or duplicate agent-flow markers" in failed_sync.stderr
    assert status_data["agents_override"]["fresh"] is False
    assert status_data["last_sync_tracked_state_unchanged"] is False
    assert doctor_data["ok"] is False
    assert any(error["code"] == "agents_override_stale" for error in doctor_data["errors"])


def test_local_uninstall_removes_generated_assets_and_preserves_data_templates_and_user_excludes(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    workflow_note = tmp_path / "changes" / "current" / "notes" / "keep.md"
    workflow_note.parent.mkdir(parents=True)
    workflow_note.write_text("preserve workflow data\n")
    template = tmp_path / ".agent-flow" / "templates" / "prompts" / "implement.md.j2"
    template.parent.mkdir(parents=True)
    template.write_text("intentional override\n")
    exclude_path_text = subprocess.run(
        ["git", "rev-parse", "--git-path", "info/exclude"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    exclude_path = (tmp_path / exclude_path_text).resolve()
    exclude_path.write_text(exclude_path.read_text() + "\n/user-owned.cache\n")

    result = run_management_cli(tmp_path, "uninstall")

    assert result.returncode == 0
    assert '"tracked_state_unchanged": true' in result.stdout
    assert not (tmp_path / "agent-flow.config").exists()
    assert not (tmp_path / "AGENTS.override.md").exists()
    assert not (tmp_path / ".agent-flow" / "agent-flow.pyz").exists()
    assert not (tmp_path / ".agent-flow" / "cli.sh").exists()
    assert not list((tmp_path / "prompts").glob("agent-flow-*.md"))
    assert workflow_note.read_text() == "preserve workflow data\n"
    assert template.read_text() == "intentional override\n"
    assert "agent-flow local installation:start" not in exclude_path.read_text()
    assert "/user-owned.cache" in exclude_path.read_text()
    tracked_diff = subprocess.run(
        ["git", "diff", "--binary", "--no-ext-diff", "--"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    assert tracked_diff.stdout == ""


def test_local_status_and_doctor_report_missing_and_unsafe_generated_state(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0

    (tmp_path / ".agent-flow" / "local-sync.json").unlink()
    (tmp_path / "prompts" / "agent-flow-clarify.md").unlink()
    wrapper = tmp_path / ".agent-flow" / "cli.sh"
    wrapper.chmod(0o644)
    subprocess.run(
        ["git", "add", "--force", "--", ".agent-flow/agent-flow.pyz"],
        cwd=tmp_path,
        check=True,
    )

    status_result = subprocess.run(
        ["/bin/sh", str(wrapper), "agent", "status"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    doctor_result = subprocess.run(
        ["/bin/sh", str(wrapper), "agent", "doctor"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    status_data = json.loads(status_result.stdout)
    doctor_data = json.loads(doctor_result.stdout)

    assert status_data["last_sync_tracked_state_unchanged"] is None
    assert status_data["repository_clean"] is False
    assert doctor_data["ok"] is False
    assert {error["code"] for error in doctor_data["errors"]} >= {
        "prompt_missing",
        "local_git_safety_failed",
        "embedded_wrapper_invalid",
        "local_sync_verification_missing",
    }
    safety_error = next(error for error in doctor_data["errors"] if error["code"] == "local_git_safety_failed")
    assert ".agent-flow/agent-flow.pyz" in safety_error["message"]


@pytest.mark.parametrize("unsafe_path", ["agents_override", "current_directory"])
def test_local_status_and_doctor_report_unsafe_config_paths_without_crashing(
    tmp_path: Path, monkeypatch: MonkeyPatch, unsafe_path: str
) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0

    config_path = tmp_path / "agent-flow.config"
    config_text = config_path.read_text()
    if unsafe_path == "agents_override":
        config_text = config_text.replace(
            'agents_md_path = "AGENTS.override.md"',
            'agents_md_path = "../outside.md"',
        )
    else:
        config_text += '\n[workflow]\ncurrent_dir = "../outside-current"\n'
    config_path.write_text(config_text)

    status_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
    )
    doctor_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "doctor"],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
    )

    assert status_result.returncode == 0
    status_data = json.loads(status_result.stdout)
    assert status_data["current"] is None
    assert status_data["briefs"] == []
    assert status_data["agents_override"]["fresh"] is False
    assert status_data["agents_override"]["ignored"] is False
    assert status_data["agents_override"]["tracked"] is False
    assert status_data["checks"]["prompts_exist"] is False
    assert status_data["checks"]["current_gitignored"] is False
    assert status_data["checks"]["brief_review_gate"]["state"] == "QUALITY_GATE_REQUIRED"
    assert status_data["checks"]["implementation_review_gate"]["state"] == "QUALITY_GATE_REQUIRED"

    assert doctor_result.returncode == 0
    doctor_data = json.loads(doctor_result.stdout)
    assert doctor_data["ok"] is False
    config_error = next(error for error in doctor_data["errors"] if error["code"] == "local_config_invalid")
    assert "must be a non-empty project-relative path" in config_error["message"]


def test_local_status_and_doctor_report_ineffective_clone_excludes(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    exclude_path_text = subprocess.run(
        ["git", "rev-parse", "--git-path", "info/exclude"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    exclude_path = (tmp_path / exclude_path_text).resolve()
    exclude_path.write_text("")

    status_data = json.loads(
        subprocess.run(
            [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
            cwd=tmp_path,
            capture_output=True,
            check=True,
            text=True,
        ).stdout
    )
    doctor_data = json.loads(
        subprocess.run(
            [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "doctor"],
            cwd=tmp_path,
            capture_output=True,
            check=True,
            text=True,
        ).stdout
    )

    assert status_data["agents_override"]["ignored"] is False
    assert status_data["repository_clean"] is False
    assert doctor_data["ok"] is False
    safety_error = next(error for error in doctor_data["errors"] if error["code"] == "local_git_safety_failed")
    assert "local generated targets are not effectively ignored" in safety_error["message"]
    assert "AGENTS.override.md" in safety_error["message"]


def test_local_uninstall_rejects_shared_tracked_and_ambiguous_installations(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    shared_root = tmp_path / "shared"
    shared_root.mkdir()
    initialize_git_worktree(shared_root)
    monkeypatch.chdir(shared_root)
    Project.init(shared_root, name="Shared", update_agents_md=False)
    shared_result = run_management_cli(shared_root, "uninstall")
    assert shared_result.returncode == 1
    assert "installation.mode = local" in shared_result.stderr

    tracked_root = tmp_path / "tracked"
    tracked_root.mkdir()
    initialize_git_worktree(tracked_root, agents_text="# Instructions\n")
    monkeypatch.chdir(tracked_root)
    init_result = run_management_cli(tracked_root, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    subprocess.run(
        ["git", "add", "--force", "--", "AGENTS.override.md"],
        cwd=tracked_root,
        check=True,
    )
    tracked_result = run_management_cli(tracked_root, "uninstall")
    assert tracked_result.returncode == 1
    assert "local generated targets are tracked: AGENTS.override.md" in tracked_result.stderr
    assert (tracked_root / "AGENTS.override.md").is_file()
    assert (tracked_root / "agent-flow.config").is_file()

    ambiguous_root = tmp_path / "ambiguous"
    ambiguous_root.mkdir()
    initialize_git_worktree(ambiguous_root, agents_text="# Instructions\n")
    monkeypatch.chdir(ambiguous_root)
    init_result = run_management_cli(ambiguous_root, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    exclude_path_text = subprocess.run(
        ["git", "rev-parse", "--git-path", "info/exclude"],
        cwd=ambiguous_root,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    exclude_path = (ambiguous_root / exclude_path_text).resolve()
    exclude_path.write_text(exclude_path.read_text() + "\n# agent-flow local installation:start\n")
    ambiguous_result = run_management_cli(ambiguous_root, "uninstall")
    assert ambiguous_result.returncode == 1
    assert "malformed or duplicate agent-flow ownership markers" in ambiguous_result.stderr
    assert (ambiguous_root / "AGENTS.override.md").is_file()
    assert (ambiguous_root / "agent-flow.config").is_file()


def test_local_uninstall_accepts_partially_missing_generated_outputs(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    workflow_note = tmp_path / "changes" / "current" / "notes" / "keep.md"
    workflow_note.parent.mkdir(parents=True)
    workflow_note.write_text("preserve partial installation data\n")
    template = tmp_path / ".agent-flow" / "templates" / "prompts" / "implement.md.j2"
    template.parent.mkdir(parents=True)
    template.write_text("preserve partial installation override\n")
    (tmp_path / ".agent-flow" / "cli.sh").unlink()
    (tmp_path / "prompts" / "agent-flow-configure.md").unlink()

    result = run_management_cli(tmp_path, "uninstall")

    assert result.returncode == 0
    assert '"tracked_state_unchanged": true' in result.stdout
    assert not (tmp_path / "agent-flow.config").exists()
    assert workflow_note.read_text() == "preserve partial installation data\n"
    assert template.read_text() == "preserve partial installation override\n"


def test_local_sync_reconciles_moved_generated_paths_and_uninstall_removes_current_outputs(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    old_override = tmp_path / "AGENTS.override.md"
    old_prompts = sorted((tmp_path / "prompts").glob("agent-flow-*.md"))
    config_path = tmp_path / "agent-flow.config"
    config_path.write_text(
        config_path.read_text().replace(
            'agents_md_path = "AGENTS.override.md"',
            'agents_md_path = "local/instructions.md"',
        )
        + '\n[templates]\nrendered_prompts_dir = "local-prompts"\n'
    )

    sync_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    exclude_path_text = subprocess.run(
        ["git", "rev-parse", "--git-path", "info/exclude"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    exclude = (tmp_path / exclude_path_text).resolve().read_text()

    assert "Tracked/index state verification: unchanged" in sync_result.stdout
    assert not old_override.exists()
    assert all(not prompt.exists() for prompt in old_prompts)
    assert (tmp_path / "local" / "instructions.md").is_file()
    assert len(list((tmp_path / "local-prompts").glob("agent-flow-*.md"))) == 6
    assert "/AGENTS.override.md" not in exclude
    assert "/prompts/agent-flow-*.md" not in exclude
    assert "/local/instructions.md" in exclude
    assert "/local-prompts/agent-flow-*.md" in exclude

    uninstall_result = run_management_cli(tmp_path, "uninstall")

    assert uninstall_result.returncode == 0
    assert not (tmp_path / "local" / "instructions.md").exists()
    assert not list((tmp_path / "local-prompts").glob("agent-flow-*.md"))
    assert not old_override.exists()
    assert all(not prompt.exists() for prompt in old_prompts)


def test_local_sync_rejects_modified_obsolete_generated_output(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    old_override = tmp_path / "AGENTS.override.md"
    original_override = old_override.read_text()
    old_override.write_text(original_override + "\nLocal user content.\n")
    config_path = tmp_path / "agent-flow.config"
    config_path.write_text(
        config_path.read_text().replace(
            'agents_md_path = "AGENTS.override.md"',
            'agents_md_path = "local/instructions.md"',
        )
    )

    sync_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
    )

    assert sync_result.returncode != 0
    assert "local generated-file ownership is ambiguous for AGENTS.override.md" in sync_result.stderr
    assert old_override.read_text().endswith("\nLocal user content.\n")
    assert not (tmp_path / "local" / "instructions.md").exists()

    old_override.write_text(original_override)
    retry_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    assert "Tracked/index state verification: unchanged" in retry_result.stdout
    assert not old_override.exists()
    assert (tmp_path / "local" / "instructions.md").is_file()


def test_local_init_uses_git_resolved_exclude_path_in_linked_worktree(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    main_worktree = tmp_path / "main"
    linked_worktree = tmp_path / "linked"
    main_worktree.mkdir()
    initialize_git_worktree(main_worktree, agents_text="# Linked worktree instructions\n")
    subprocess.run(
        ["git", "worktree", "add", "--quiet", "--detach", str(linked_worktree), "HEAD"],
        cwd=main_worktree,
        check=True,
    )
    monkeypatch.chdir(linked_worktree)

    result = run_management_cli(linked_worktree, "init", "--local", "--no-agent")
    exclude_path_text = subprocess.run(
        ["git", "rev-parse", "--git-path", "info/exclude"],
        cwd=linked_worktree,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    exclude_path = (linked_worktree / exclude_path_text).resolve()
    git_status = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=linked_worktree,
        capture_output=True,
        check=True,
        text=True,
    )

    assert result.returncode == 0
    assert (linked_worktree / ".git").is_file()
    assert "agent-flow local installation:start" in exclude_path.read_text()
    assert git_status.stdout == ""


def test_local_sync_reports_ineffective_ignore_and_records_artifact_build_failure(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    initialize_git_worktree(tmp_path, agents_text="# Instructions\n")
    monkeypatch.chdir(tmp_path)
    init_result = run_management_cli(tmp_path, "init", "--local", "--no-agent")
    assert init_result.returncode == 0
    artifact = tmp_path / ".agent-flow" / "agent-flow.pyz"
    artifact_before = artifact.read_bytes()

    monkeypatch.setattr(SubprocessGitAdapter, "is_ignored", lambda self, path: False)
    with pytest.raises(RuntimeError, match="local generated targets are not effectively ignored"):
        sync_project(tmp_path)
    assert artifact.read_bytes() == artifact_before
    monkeypatch.undo()

    def fail_artifact_build() -> Path:
        raise RuntimeError("simulated artifact build failure")

    monkeypatch.setattr(workflow_module, "_build_embedded_artifact", fail_artifact_build)
    with pytest.raises(RuntimeError, match="simulated artifact build failure"):
        sync_project(tmp_path)

    verification = json.loads((tmp_path / ".agent-flow" / "local-sync.json").read_text())
    assert verification["installation_mode"] == "local"
    assert verification["tracked_state_unchanged"] is False
    assert {record["path"] for record in verification["generated_files"]} == {
        "AGENTS.override.md",
        *{f"prompts/agent-flow-{name}.md" for name in workflow_module.PROMPT_NAMES},
    }
    assert all(len(record["sha256"]) == 64 for record in verification["generated_files"])
    assert artifact.read_bytes() == artifact_before


def test_init_embedded_cli_outputs_agent_status_json(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)

    result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    data = json.loads(result.stdout)

    assert data["project"] == {"name": "Example", "flavor": "python-lib"}
    assert data["checks"]["config_exists"] is True


def test_embedded_cli_prefers_python_311_over_python3(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    write_fake_python(fake_bin / "python3.11", version="3.11.9", version_ok=True)
    write_fake_python(fake_bin / "python3", version="3.9.18", version_ok=False)

    result = subprocess.run(
        ["/bin/sh", str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        env={"PATH": f"{fake_bin}:/usr/bin:/bin"},
        text=True,
    )

    assert "python3.11" in result.stdout
    assert "agent-flow.pyz agent status" in result.stdout


def test_embedded_cli_rejects_python_older_than_311(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    fake_python = tmp_path / "python3"
    write_fake_python(fake_python, version="3.9.18", version_ok=False)

    result = subprocess.run(
        ["/bin/sh", str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "status"],
        cwd=tmp_path,
        capture_output=True,
        env={"PYTHON": str(fake_python), "PATH": os.environ["PATH"]},
        text=True,
    )

    assert result.returncode == 1
    assert "agent-flow requires Python 3.11 or newer" in result.stderr
    assert "Python 3.9.18" in result.stderr


def test_sync_overwrites_agent_flow_preserves_config_and_adds_defaults(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    config_path = project.config.paths.config
    config_path.write_text(
        "\n".join(
            [
                "[project]",
                'name = "Custom Name"',
                'flavor = "web-app"',
                "",
                "[workflow]",
                'briefs_dir = "work/items"',
                "",
                "[custom]",
                'value = "preserved"',
                "",
            ]
        )
    )
    stale_file = tmp_path / ".agent-flow" / "stale.txt"
    stale_file.write_text("remove me")

    synced = sync_project(tmp_path)
    data = tomllib.loads(synced.paths.config.read_text())

    assert not stale_file.exists()
    assert data["project"]["name"] == "Custom Name"
    assert data["project"]["flavor"] == "web-app"
    assert data["workflow"]["briefs_dir"] == "work/items"
    assert "sequence_digits" not in data["workflow"]
    assert data["surfaces"]["enabled"] == default_surfaces_for_flavor("web-app")
    assert data["custom"]["value"] == "preserved"
    assert "quality_gate" not in data
    assert (tmp_path / ".agent-flow" / "cli.sh").exists()
    assert (tmp_path / ".agent-flow" / "agent-flow.pyz").exists()
    assert (tmp_path / "work" / "items").is_dir()


def test_sync_preserves_explicit_client_api_surface_configuration(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Client", flavor="web-app", update_agents_md=False)
    (tmp_path / "agent-flow.config").write_text(
        "\n".join(
            [
                "[project]",
                'name = "Client"',
                'flavor = "web-app"',
                "",
                "[surfaces]",
                'enabled = ["api", "tests"]',
                "",
            ]
        )
    )

    sync_project(tmp_path)

    config_data = tomllib.loads((tmp_path / "agent-flow.config").read_text())
    clarify_prompt = (tmp_path / "prompts" / "agent-flow-clarify.md").read_text()
    assert config_data["surfaces"]["enabled"] == ["api", "tests"]
    assert "- `api`: API contracts" in clarify_prompt
    assert "`api`: write the `### api` subsection as strict Markdown bullets" in clarify_prompt


def test_sync_removes_old_default_template_copies(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    template_copy = tmp_path / ".agent-flow" / "templates" / "prompts" / "implement.md.j2"
    template_copy.parent.mkdir(parents=True)
    template_copy.write_text(Path("agent_flow/assets/templates/prompts/implement.md.j2").read_text())

    sync_project(tmp_path)

    assert not (tmp_path / ".agent-flow" / "templates").exists()
    assert (tmp_path / "prompts" / "agent-flow-implement.md").exists()


def test_sync_preserves_intentional_template_override_and_renders_from_it(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    override = tmp_path / ".agent-flow" / "templates" / "prompts" / "implement.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text("Override for {{ project_name }}\n")

    sync_project(tmp_path)

    assert override.exists()
    assert (tmp_path / "prompts" / "agent-flow-implement.md").read_text() == "Override for Example"

    old_timestamp = 946684800
    os.utime(override, (old_timestamp, old_timestamp))
    prompt = tmp_path / "prompts" / "agent-flow-implement.md"
    before = {
        override: (override.read_bytes(), override.stat().st_mtime_ns),
        prompt: (prompt.read_bytes(), prompt.stat().st_mtime_ns),
    }

    sync_project(tmp_path)

    assert {path: path.read_bytes() for path in before} == {path: content for path, (content, _mtime) in before.items()}
    assert {path: path.stat().st_mtime_ns for path in before} == {
        path: mtime for path, (_content, mtime) in before.items()
    }


def test_sync_removes_template_copy_matching_previous_embedded_artifact(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    copied_default = tmp_path / ".agent-flow" / "templates" / "prompts" / "configure.md.j2"
    copied_default.parent.mkdir(parents=True)
    copied_default.write_text("old embedded default\n")
    override = tmp_path / ".agent-flow" / "templates" / "prompts" / "implement.md.j2"
    override.write_text("Override for {{ project_name }}\n")
    with zipfile.ZipFile(tmp_path / ".agent-flow" / "agent-flow.pyz", "w") as archive:
        archive.writestr("agent_flow/assets/templates/prompts/configure.md.j2", "old embedded default\n")
        archive.writestr("agent_flow/assets/templates/prompts/implement.md.j2", "old embedded implement default\n")

    sync_project(tmp_path)

    assert not copied_default.exists()
    assert override.exists()
    assert (tmp_path / "prompts" / "agent-flow-implement.md").read_text() == "Override for Example"


def test_agent_templates_reports_package_defaults_and_overrides(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    override = tmp_path / ".agent-flow" / "templates" / "prompts" / "implement.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text("Override for {{ project_name }}\n")
    sync_project(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["agent", "templates"], catch_exceptions=False)
    data = json.loads(result.output)
    templates = {template["name"]: template for template in data["templates"]}

    assert result.exit_code == 0
    assert data["default_source"] == "package:agent_flow.assets.templates"
    assert data["override_dir_exists"] is True
    assert templates["prompts/clarify.md.j2"]["source"] == "package"
    assert templates["prompts/implement.md.j2"]["source"] == "override"
    assert templates["prompts/implement.md.j2"]["rendered_path"] == str(
        tmp_path / "prompts" / "agent-flow-implement.md"
    )


def test_embedded_source_hash_includes_package_templates() -> None:
    import hashlib

    package_root = Path("agent_flow")
    digest = hashlib.sha256()
    for path in sorted(path for pattern in ("*.py", "*.j2") for path in package_root.rglob(pattern)):
        digest.update(str(path.relative_to(package_root)).encode())
        digest.update(path.read_bytes())

    assert _embedded_source_hash() == digest.hexdigest()[:12]


def test_sync_is_noop_for_current_managed_outputs(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "host-project"\n')
    project = Project.init(tmp_path, name="Example", flavor="python-lib")
    managed_paths = [
        tmp_path / ".agent-flow" / "agent-flow.pyz",
        tmp_path / ".agent-flow" / "cli.sh",
        tmp_path / "agent-flow.config",
        tmp_path / "pyproject.toml",
        tmp_path / ".gitignore",
        tmp_path / "AGENTS.md",
        *sorted((tmp_path / "prompts").glob("agent-flow-*.md")),
    ]
    old_timestamp = 946684800
    for path in managed_paths:
        os.utime(path, (old_timestamp, old_timestamp))
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in managed_paths}

    sync_project(project.config.paths.root)

    assert {path: path.read_bytes() for path in managed_paths} == {
        path: content for path, (content, _mtime) in before.items()
    }
    assert {path: path.stat().st_mtime_ns for path in managed_paths} == {
        path: mtime for path, (_content, mtime) in before.items()
    }


def test_embedded_cli_sync_is_noop_for_current_managed_outputs(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "host-project"\n')
    Project.init(tmp_path, name="Example", flavor="python-lib")
    managed_paths = [
        tmp_path / ".agent-flow" / "agent-flow.pyz",
        tmp_path / ".agent-flow" / "cli.sh",
        tmp_path / "agent-flow.config",
        tmp_path / "pyproject.toml",
        tmp_path / ".gitignore",
        tmp_path / "AGENTS.md",
        *sorted((tmp_path / "prompts").glob("agent-flow-*.md")),
    ]
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in managed_paths}

    result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "sync"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )

    assert "Synchronized agent-flow" in result.stdout
    assert {path: path.read_bytes() for path in managed_paths} == {
        path: content for path, (content, _mtime) in before.items()
    }
    assert {path: path.stat().st_mtime_ns for path in managed_paths} == {
        path: mtime for path, (_content, mtime) in before.items()
    }


def test_sync_updates_legacy_artifact_without_metadata(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    artifact = tmp_path / ".agent-flow" / "agent-flow.pyz"
    with zipfile.ZipFile(artifact, "w") as archive:
        archive.writestr("__main__.py", "print('legacy')\n")

    sync_project(tmp_path)

    assert _read_embedded_artifact_metadata(artifact) is not None
    with zipfile.ZipFile(artifact) as archive:
        assert EMBEDDED_METADATA_NAME in archive.namelist()


def test_sync_replaces_artifact_with_matching_metadata_but_missing_payload(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    artifact = tmp_path / ".agent-flow" / "agent-flow.pyz"
    metadata = _read_embedded_artifact_metadata(artifact)
    assert metadata is not None
    with zipfile.ZipFile(artifact, "w") as archive:
        archive.writestr(EMBEDDED_METADATA_NAME, json.dumps(metadata))

    sync_project(tmp_path)

    with zipfile.ZipFile(artifact) as archive:
        assert "agent_flow/cli.py" in archive.namelist()


def test_sync_updates_artifact_when_package_identity_changes_without_version_bump(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    artifact = tmp_path / ".agent-flow" / "agent-flow.pyz"
    first_bytes = artifact.read_bytes()

    identity = workflow_module._embedded_artifact_identity()
    changed_identity = {
        **identity,
        "source_hash": "changed-source",
        "embedded_input_hash": "changed-input",
    }
    monkeypatch.setattr(workflow_module, "_EMBEDDED_ARTIFACT_CACHE", None)
    monkeypatch.setattr(workflow_module, "_EMBEDDED_ARTIFACT_CACHE_KEY", None)
    monkeypatch.setattr(workflow_module, "_embedded_artifact_identity", lambda: changed_identity)

    sync_project(tmp_path)

    assert artifact.read_bytes() != first_bytes
    assert _read_embedded_artifact_metadata(artifact) == changed_identity


def test_sync_updates_artifact_when_bundled_dependency_identity_changes(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    artifact = tmp_path / ".agent-flow" / "agent-flow.pyz"
    first_bytes = artifact.read_bytes()

    identity = workflow_module._embedded_artifact_identity()
    changed_identity = {
        **identity,
        "bundled_dependency_hash": "changed-deps",
        "embedded_input_hash": "changed-input",
    }
    monkeypatch.setattr(workflow_module, "_EMBEDDED_ARTIFACT_CACHE", None)
    monkeypatch.setattr(workflow_module, "_EMBEDDED_ARTIFACT_CACHE_KEY", None)
    monkeypatch.setattr(workflow_module, "_embedded_artifact_identity", lambda: changed_identity)

    sync_project(tmp_path)

    assert artifact.read_bytes() != first_bytes
    assert _read_embedded_artifact_metadata(artifact) == changed_identity


def test_git_commit_identity_uses_direct_url_metadata_without_checkout(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    commit = "0123456789abcdef0123456789abcdef01234567"

    class FakeDistribution:
        def read_text(self, name: str) -> str | None:
            if name != "direct_url.json":
                return None
            return json.dumps(
                {
                    "url": "https://github.com/kardaj/agent-flow.git",
                    "vcs_info": {"vcs": "git", "commit_id": commit},
                }
            )

    monkeypatch.setattr(workflow_module.importlib.metadata, "distribution", lambda name: FakeDistribution())

    assert workflow_module._git_commit_identity(tmp_path / "package") == commit


def test_git_commit_identity_ignores_unrelated_parent_checkout(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    package_root = tmp_path / ".venv" / "lib" / "python3.14" / "site-packages" / "agent_flow"
    package_root.mkdir(parents=True)
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(workflow_module, "_direct_url_commit_identity", lambda distribution_name: None)

    def fail_if_called(*args: object, **kwargs: object) -> object:
        raise AssertionError("unrelated parent checkout should not be used for agent-flow commit identity")

    monkeypatch.setattr(workflow_module.subprocess, "run", fail_if_called)

    assert workflow_module._git_commit_identity(package_root) is None


def test_embedded_artifact_cache_invalidates_when_source_hash_changes(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    stale_cache = tmp_path / "old" / "agent-flow.pyz"
    stale_cache.parent.mkdir()
    stale_cache.write_text("stale")
    identity = {
        "schema": 1,
        "package": "agent-flow",
        "version": __version__,
        "source_hash": "new",
        "bundled_dependency_hash": "deps",
        "artifact_payload_hash": "payload",
        "git_commit": None,
        "embedded_input_hash": "input",
    }
    monkeypatch.setattr(workflow_module, "_EMBEDDED_ARTIFACT_CACHE", stale_cache)
    monkeypatch.setattr(workflow_module, "_EMBEDDED_ARTIFACT_CACHE_KEY", "source:old")
    monkeypatch.setattr(workflow_module, "_running_embedded_artifact", lambda: None)
    monkeypatch.setattr(workflow_module, "_embedded_artifact_identity", lambda: identity)

    def copy_fake_package(package: str, destination_root: Path) -> None:
        package_dir = destination_root / package
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("")

    monkeypatch.setattr(workflow_module, "_copy_import_package", copy_fake_package)

    artifact = workflow_module._build_embedded_artifact()

    assert artifact != stale_cache
    assert artifact.name == "agent-flow.pyz"
    assert workflow_module._EMBEDDED_ARTIFACT_CACHE_KEY == f"source:{workflow_module._identity_hash(identity)[:12]}"


def test_invalid_local_template_override_fails_instead_of_falling_back(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    override = tmp_path / ".agent-flow" / "templates" / "briefs" / "change.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text("{% if broken %}\n")

    with pytest.raises(TemplateSyntaxError):
        project.new_change("Broken override")


def test_missing_include_in_local_template_override_fails_instead_of_falling_back(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    override = tmp_path / ".agent-flow" / "templates" / "briefs" / "change.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text('{% include "missing.md.j2" %}\n')

    with pytest.raises(TemplateNotFound):
        project.new_change("Broken include")


def test_sync_uses_committed_root_config_when_agent_flow_dir_is_missing(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    shutil.rmtree(tmp_path / ".agent-flow")

    synced = sync_project(tmp_path)

    assert synced.paths.config == tmp_path / "agent-flow.config"
    assert (tmp_path / "agent-flow.config").exists()
    assert (tmp_path / ".agent-flow" / "cli.sh").exists()
    assert (tmp_path / ".agent-flow" / "agent-flow.pyz").exists()
    assert not (tmp_path / ".agent-flow" / "config.toml").exists()


def test_sync_migrates_legacy_agent_flow_config_to_root_config(tmp_path: Path) -> None:
    legacy_dir = tmp_path / ".agent-flow"
    legacy_dir.mkdir()
    legacy_config = legacy_dir / "config.toml"
    legacy_config.write_text(
        "\n".join(
            [
                "[project]",
                'name = "Legacy"',
                'flavor = "web-app"',
                "",
            ]
        )
    )

    synced = sync_project(tmp_path)
    data = tomllib.loads((tmp_path / "agent-flow.config").read_text())

    assert synced.name == "Legacy"
    assert data["project"] == {"name": "Legacy", "flavor": "web-app"}
    assert data["surfaces"]["enabled"] == default_surfaces_for_flavor("web-app")
    assert not legacy_config.exists()


def test_sync_prunes_expanded_generated_config_to_project_contract(tmp_path: Path) -> None:
    (tmp_path / "agent-flow.config").write_text(
        "\n".join(
            [
                "[project]",
                'name = "Expanded"',
                'flavor = "python-lib"',
                "",
                "[workflow]",
                "single_current_change = true",
                'briefs_dir = "planned/briefs"',
                "sequence_digits = 4",
                "",
                "[surfaces]",
                'enabled = ["public_api", "packaging", "configuration", "observability", "tests"]',
                "",
                "[surfaces.catalog.public_api]",
                'label = "Public API"',
                'aliases = ["library api", "exported api", "backward compatibility"]',
                "",
                "[canonical_docs.architecture]",
                'paths = ["ARCHITECTURE.md"]',
                'inject_into = ["clarify", "implement", "review"]',
                "optional = true",
                "",
                "[canonical_docs.behaviors]",
                'paths = ["docs/behaviors.md"]',
                'inject_into = ["clarify", "implement", "review"]',
                "optional = true",
                "",
                "[canonical_docs.testing]",
                'paths = ["docs/testing.md"]',
                'inject_into = ["clarify", "implement", "review"]',
                "optional = true",
                "",
                "[quality_gate]",
                'review_agent_model = "gpt-5.5"',
                'review_agent_reasoning_effort = "high"',
                'mode = "diff-review"',
                'on_unavailable = "block"',
                "",
                "[adapters.claude]",
                "enabled = false",
                'command = "claude"',
                "args = []",
                'commands_dir = ".claude/commands"',
                "",
                "[custom]",
                'value = "preserved"',
                "",
            ]
        )
    )

    synced = sync_project(tmp_path)
    data = tomllib.loads(synced.paths.config.read_text())

    assert data == {
        "project": {"name": "Expanded", "flavor": "python-lib"},
        "workflow": {"briefs_dir": "planned/briefs"},
        "surfaces": {"enabled": default_surfaces_for_flavor("python-lib")},
        "custom": {"value": "preserved"},
    }


def test_sync_preserves_custom_canonical_doc_legacy_fields(tmp_path: Path) -> None:
    (tmp_path / "agent-flow.config").write_text(
        "\n".join(
            [
                "[project]",
                'name = "Knowledge Hooks"',
                'flavor = "python-lib"',
                "",
                "[surfaces]",
                'enabled = ["public_api", "packaging", "configuration", "observability", "tests"]',
                "",
                "[canonical_docs.quality_policy]",
                'paths = ["docs/quality-policy.md"]',
                'inject_into = ["implement", "review"]',
                "optional = false",
                "",
                "[quality_gate]",
                'review_agent_model = "gpt-5.5"',
                'review_agent_reasoning_effort = "high"',
                'mode = "strict-diff-review"',
                'on_unavailable = "block"',
                "",
            ]
        )
    )

    synced = sync_project(tmp_path)
    data = tomllib.loads(synced.paths.config.read_text())

    assert data["canonical_docs"]["quality_policy"] == {
        "paths": ["docs/quality-policy.md"],
        "inject_into": ["implement", "review"],
        "optional": False,
    }
    assert data["quality_gate"] == {"mode": "strict-diff-review"}


def test_sync_preserves_test_review_config_and_review_prompt_references_file(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "test-scenario-checklist.md").write_text("# Checklist\n\n- Covers behavior.\n")
    write_minimal_config(
        tmp_path / "agent-flow.config",
        extra=[
            "[test_review]",
            'checklist_path = "docs/test-scenario-checklist.md"',
            "",
        ],
    )

    synced = sync_project(tmp_path)
    data = tomllib.loads(synced.paths.config.read_text())
    review_prompt = (tmp_path / "prompts" / "agent-flow-review.md").read_text()

    assert data["test_review"] == {"checklist_path": "docs/test-scenario-checklist.md"}
    assert "Apply the configured checklist to every new or edited test scenario" in review_prompt
    assert "Checklist file: `docs/test-scenario-checklist.md`" in review_prompt
    assert "Checklist section:" not in review_prompt


def test_sync_preserves_test_review_section_and_review_prompt_references_section(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "testing.md").write_text("# Testing\n\n## Test Scenario Quality Checklist\n\n- Covers behavior.\n")
    write_minimal_config(
        tmp_path / "agent-flow.config",
        extra=[
            "[test_review]",
            'checklist_path = "docs/testing.md"',
            'checklist_section = "Test Scenario Quality Checklist"',
            "",
        ],
    )

    sync_project(tmp_path)
    review_prompt = (tmp_path / "prompts" / "agent-flow-review.md").read_text()

    assert "Checklist file: `docs/testing.md`" in review_prompt
    assert "Checklist section: `Test Scenario Quality Checklist`" in review_prompt


def test_review_prompt_omits_checklist_instructions_when_unconfigured(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)

    review_prompt = (tmp_path / "prompts" / "agent-flow-review.md").read_text()

    assert "Configured test review checklist" not in review_prompt
    assert "Apply the configured checklist to every new or edited test scenario" not in review_prompt


def test_review_prompt_does_not_require_git_mutation_for_untracked_files(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)

    review_prompt = (tmp_path / "prompts" / "agent-flow-review.md").read_text()

    assert "Git status and diffs as discovery aids, not as the definition of review scope or readiness" in review_prompt
    assert "Inspect relevant untracked files directly" in review_prompt
    assert "Do not require staging, committing, or any other Git mutation" in review_prompt
    assert "An untracked, unstaged, or uncommitted file is not by itself a finding or blocker" in review_prompt


def test_review_prompt_renders_effective_canonical_inventory_and_alignment_contract(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    rules = docs / "rules"
    rules.mkdir(parents=True)
    for path in (
        docs / "architecture.md",
        docs / "behaviors.md",
        docs / "testing.md",
        rules / "quality.md",
        rules / "release.md",
        docs / "test-scenario-checklist.md",
    ):
        path.write_text(f"# {path.stem}\n")
    write_minimal_config(
        tmp_path / "agent-flow.config",
        extra=[
            "[canonical_docs.architecture]",
            'paths = ["docs/architecture.md"]',
            "",
            "[canonical_docs.behaviors]",
            'paths = ["docs/behaviors.md"]',
            "",
            "[canonical_docs.testing]",
            'paths = ["docs/testing.md"]',
            "",
            "[canonical_docs.quality_policy]",
            'paths = ["docs/rules/quality.md", "docs/rules/release.md"]',
            "",
            "[canonical_docs.unavailable]",
            'paths = ["docs/missing.md"]',
            "",
            "[test_review]",
            'checklist_path = "docs/test-scenario-checklist.md"',
            "",
        ],
    )

    sync_project(tmp_path)
    review_prompt = (tmp_path / "prompts" / "agent-flow-review.md").read_text()

    for group_id, paths in {
        "architecture": ["docs/architecture.md"],
        "behaviors": ["docs/behaviors.md"],
        "testing": ["docs/testing.md"],
        "quality_policy": ["docs/rules/quality.md", "docs/rules/release.md"],
        "unavailable": ["docs/missing.md"],
    }.items():
        assert f"- `{group_id}`:" in review_prompt
        for canonical_path in paths:
            assert f"  - `{canonical_path}`" in review_prompt
    assert "read every listed canonical document that exists" in review_prompt
    assert "disclose it in `Scope Notes` and do not claim it was reviewed" in review_prompt
    assert "compare the applicable rules in these documents with both the final workspace change" in review_prompt
    assert "active brief or objective" in review_prompt
    assert "Return `needs work` for a material canonical mismatch or an unresolved conflict" in review_prompt
    assert "do not silently choose one contract over the other" in review_prompt
    assert "identify the canonical document and rule or section" in review_prompt
    assert "identify the conflicting implementation location" in review_prompt
    assert "Use only the Change Brief reported by `.agent-flow/cli.sh agent current`" in review_prompt
    assert "Queued briefs under `changes/briefs/` are not contracts for ad hoc work" in review_prompt
    assert "- `public_api`: Public API" in review_prompt
    assert "Apply the configured checklist to every new or edited test scenario" in review_prompt


def test_sync_preserves_review_prompt_template_override(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    override = tmp_path / ".agent-flow" / "templates" / "prompts" / "review.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text("Custom review for {{ project_name }}\n")

    sync_project(tmp_path)

    assert override.exists()
    assert (tmp_path / "prompts" / "agent-flow-review.md").read_text() == "Custom review for Example"


def test_default_owner_prompts_require_independent_canned_quality_gates(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)

    clarify_prompt = (tmp_path / "prompts" / "agent-flow-clarify.md").read_text()
    implement_prompt = (tmp_path / "prompts" / "agent-flow-implement.md").read_text()

    assert "configured separate independent read-only review agent" in clarify_prompt
    assert "canned prompt `prompts/agent-flow-review-brief.md`" in clarify_prompt
    assert ".agent-flow/cli.sh agent gate review --gate brief-review --target <brief>" in clarify_prompt
    assert (
        "resolves the configured reviewer prompt, provider, model, reasoning effort, and adapter invocation"
        in clarify_prompt
    )
    assert "Self-review, a lower-tier reviewer, or hand-written review instructions do not satisfy" in clarify_prompt
    assert "must not edit files, implement fixes, mark gates clean, or spawn further agents" in clarify_prompt
    assert (
        "convert material findings into user-facing understanding questions with recommended answers before behavior-changing brief edits"
        in clarify_prompt
    )
    assert "do not silently convert material reviewer findings into accepted assumptions" in clarify_prompt
    assert "agent gate mark-clean --gate brief-review --target <brief>" in clarify_prompt
    assert "agent gate status --gate brief-review --target <brief>` reports `QUALITY_GATE_FRESH`" in clarify_prompt
    assert "report a blocker and do not claim `Clarification Complete`" in clarify_prompt
    assert "A fresh `brief-review` gate is evidence of a past review" in clarify_prompt
    assert (
        "run the independent brief reviewer even if `.agent-flow/cli.sh agent gate status --gate brief-review --target <brief>` reports `QUALITY_GATE_FRESH`"
        in clarify_prompt
    )

    assert "configured separate independent read-only review agent" in implement_prompt
    assert "canned prompt `prompts/agent-flow-review.md`" in implement_prompt
    assert ".agent-flow/cli.sh agent gate review --gate implementation-review" in implement_prompt
    assert (
        "resolves the configured reviewer prompt, provider, model, reasoning effort, and adapter invocation"
        in implement_prompt
    )
    assert "Self-review, a lower-tier reviewer, or an ad hoc diff summary does not satisfy" in implement_prompt
    assert "must not edit files, implement fixes, mark gates clean, or spawn further agents" in implement_prompt
    assert "append a summarized `review` workbook entry" in implement_prompt
    assert "review-agent id, readiness, actionable findings or `No findings`" in implement_prompt
    assert "append a `review-resolution` workbook entry" in implement_prompt
    assert "disposition, implementation action, changed files, and verification evidence" in implement_prompt
    assert (
        "Before resolving each review/fix iteration, re-read the active Change Brief or objective" in implement_prompt
    )
    assert "against the freshly read brief or objective, code, tests, and canonical docs" in implement_prompt
    assert "repeat the independent review/fix loop until the reviewer reports `ready`" in implement_prompt
    assert "report a blocker and do not claim implementation completion or gate freshness" in implement_prompt


def test_default_clarify_prompt_requires_user_approval_for_material_ambiguity(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)

    clarify_prompt = (tmp_path / "prompts" / "agent-flow-clarify.md").read_text()

    assert "Material ambiguity is user-owned" in clarify_prompt
    assert (
        "before writing behavior-changing choices into a brief, ask understanding-level user-facing questions with recommended answers"
        in clarify_prompt
    )
    assert (
        "This applies to initial requests and to material `needs clarification` or `conflicted` reviewer findings"
        in clarify_prompt
    )
    assert (
        "If the initial request has material ambiguity, ask user-facing understanding questions with recommended answers before making behavior-changing brief edits"
        in clarify_prompt
    )
    assert (
        "Update the same pointed-at brief only after user answers, explicit approval of recommended answers, or an explicitly delegated low-risk assumption"
        in clarify_prompt
    )
    assert "no fixed approval phrase is required" in clarify_prompt
    assert (
        "Do not silently turn material ambiguity or material reviewer findings into accepted assumptions before user approval"
        in clarify_prompt
    )
    assert (
        "Purely mechanical no-behavior-change drafting, formatting, validation fixes, and structural cleanup may proceed without another user round"
        in clarify_prompt
    )
    assert "Attach recommended answers to the relevant questions" in clarify_prompt
    assert (
        "convert material findings into focused clarification questions or explicit accepted assumptions"
        not in clarify_prompt
    )


def test_clarify_and_review_brief_prompts_define_contact_surface_contracts(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-backend", update_agents_md=False)

    clarify_prompt = (tmp_path / "prompts" / "agent-flow-clarify.md").read_text()
    review_prompt = (tmp_path / "prompts" / "agent-flow-review-brief.md").read_text()

    assert "Start `Desired Behavior` with BLUF-style plain-English sentences" in clarify_prompt
    assert "why it matters in the project's concepts, and the practical outcome" in clarify_prompt
    assert (
        "Keep `Critical Contact Surfaces` as the durable place for material implementation contracts" in clarify_prompt
    )
    assert (
        "do not scatter the same explanation across `Request`, `Desired Behavior`, `Context`, `Edge Cases`, and `Critical Contact Surfaces`"
        in clarify_prompt
    )
    assert "Keep `Desired Behavior` at the level of user-visible capability" in clarify_prompt
    assert "API requests/responses, DB tables, queues, retries, dependencies, or behavior under test" in clarify_prompt
    assert "keep only the human-readable implication in narrative sections" in clarify_prompt
    assert "Keep `Context` focused on existing system facts and tradeoffs" in clarify_prompt
    assert "move duplicated contract detail from narrative sections into `Critical Contact Surfaces`" in clarify_prompt
    assert (
        "expand dense multi-field `request`, `response`, `columns`, `args`, or equivalent contract shapes into nested bullets"
        in clarify_prompt
    )
    assert "## Bottom Line" not in clarify_prompt

    for prompt in (clarify_prompt, review_prompt):
        assert "`field: Type` means required unless marked with `?`" in prompt
        assert "`Type[]` means list" in prompt
        assert '`"a" | "b"` means enum literals' in prompt
        assert "`readonly`, `server-set`, `client-set`, `derived`, and `immutable after ...`" in prompt
        assert "only for enabled surfaces touched by the requested change" in prompt or (
            "Enforce contact-surface detail proportionally for surfaces the brief actually touches" in prompt
        )
        assert "spend detail where ambiguity is expensive" in prompt
        assert "`persistence`: write the `### persistence` subsection body as raw DBML" in prompt or (
            "`persistence`: require the `### persistence` subsection body to be raw DBML" in prompt
        )
        assert "not a fenced `dbml` block" in prompt
        assert "`api`: write the `### api` subsection as strict Markdown bullets" in prompt or (
            "`api`: require the `### api` subsection to be strict Markdown bullets" in prompt
        )
        assert "not API Blueprint, not OpenAPI, not a fenced block" in prompt
        assert "exactly two spaces per nesting level" in prompt
        assert "endpoint bullets such as `- GET /users`" in prompt
        assert "arbitrary Markdown outside `notes:`" in prompt
        assert "`- 200: UserResponse` or `- 204: empty`" in prompt
        assert "`field:` with child bullets is an anonymous object" in prompt
        assert "`field: []` with child bullets is an anonymous array of objects" in prompt
        assert "`field: TypeName` with quoted literal children defines a reusable enum type" in prompt
        assert "duplicate reusable definitions fail" in prompt
        assert "previously defined types" in prompt
        assert "`public_api`: each CLI/library item should use `- <callable_or_command>`" in prompt
        assert "use the structured `api` subsection instead when the public API is HTTP" in prompt
        assert "`backend_integration`" in prompt
        assert "first-party application backend without owning or changing the HTTP contract" in prompt
        assert "authoritative API specification link or repository path" in prompt
        assert "selection or routing among existing endpoints" in prompt
        assert "request serialization, response/domain-model mapping, client-side error mapping" in prompt
        assert "caching, retries, timeouts, and test fake expectations" in prompt
        assert "unchanged endpoint schemas and server-side validation rules" in prompt
        assert "`external_integrations` for a direct third-party provider or service boundary" in prompt
        assert "forwarding established backend authentication headers" in prompt
        assert "login, sessions, authorization policy, credentials, or permissions change" in prompt
        assert "`persistence`: each model/table item should use `- <ModelName> table <table_name>`" not in prompt
        assert "ordinary endpoint access" in prompt
        assert "concise `access:` bullet naming allowed principals and required permissions" in prompt
        assert "expanded denied principals, bypasses" in prompt
        assert (
            "only needed when nonstandard or material" in prompt
            or "only required when nonstandard or material" in prompt
        )
        assert "straightforward settings, routes, imports, and worker configuration" in prompt
        assert "`background_jobs`: each task item should use `- <task_name>`" in prompt
        assert "Celery tasks fall under this surface" in prompt
        assert "`tests`: each test group should identify behavior under test" in prompt

    assert "CLI rebases those headings into a temporary `.apib` file for validation" not in clarify_prompt

    assert "Evaluate whether `Desired Behavior` begins with BLUF-style plain-English sentences" in review_prompt
    assert (
        "Flag missing BLUF, needless repetition, duplicated narrative, checklist phrasing, or hard-to-scan writing"
        in review_prompt
    )
    assert (
        "when those issues obscure the requested behavior, accepted assumptions, or actionable implementation contract"
        in review_prompt
    )
    assert "not a mechanical word-count, bullet-count, section-count, or anti-repetition rule" in review_prompt
    assert (
        "Allow repetition inside `Critical Contact Surfaces` when the expected contract shape needs a key fact in context"
        in review_prompt
    )
    assert "`Desired Behavior`, `Context`, or `Edge Cases` as duplicative" in review_prompt
    assert "endpoint request/response field lists, table columns, exhaustive enum lists" in review_prompt
    assert "queue routing, retry schedules, package dependency decisions, or test matrices" in review_prompt
    assert "when removing that prose would not lose the reader's understanding of the change" in review_prompt
    assert "or when duplication makes it unclear which section is authoritative" in review_prompt
    assert (
        "Return `needs clarification` when multi-field shapes under `request`, `response`, `columns`, `args`, or equivalent contract keys"
        in review_prompt
    )
    assert "compressed into dense inline comma-separated backtick lists" in review_prompt
    assert "nested bullets with one field or logical object member per bullet" in review_prompt
    assert "Do not reject compact single-field bullets or simple scalar contracts" in review_prompt
    assert "Prefer nesting object members under the parent array or object response field" in review_prompt
    assert "`data_partitions: DataPartition[]` with child field bullets" in review_prompt
    assert "long repeated sibling bullets such as `each DataPartition includes ...`" in review_prompt
    assert "raw DBML belongs in `### persistence`" in review_prompt
    assert "strict Markdown bullets belong in `### api`" in review_prompt
    assert "Return `needs clarification` when a touched contact surface is missing" in review_prompt
    assert "is materially underspecified" in review_prompt
    assert "Do not require every enabled surface to have a detailed subsection" in review_prompt
    assert "compact auth/config bullets are acceptable when they remove implementation ambiguity" in review_prompt
    assert (
        "over-specified briefs when repeated checklist labels, duplicated contract prose, or minutia obscure the actionable contract"
        in review_prompt
    )
    assert (
        "Do not mark a brief `needs clarification` merely because a compact contact-surface bullet omits obvious denied principals"
        in review_prompt
    )
    assert "recommend that structural fix instead of asking the user a question" in review_prompt
    assert (
        "only when the move or rewrite would require a behavior, scope, compatibility, or test expectation decision"
        in review_prompt
    )
    assert "## Brief Findings" in review_prompt
    assert "## Clarification Questions To Ask" in review_prompt
    assert "## Readiness" in review_prompt
    assert "## Bottom Line" not in review_prompt


def test_configuration_prompts_select_surfaces_by_service_ownership(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Client", flavor="web-app", update_agents_md=False)

    init_prompt = (tmp_path / "prompts" / "agent-flow-init-config.md").read_text()
    configure_prompt = (tmp_path / "prompts" / "agent-flow-configure.md").read_text()

    for prompt in (init_prompt, configure_prompt):
        assert "Contact-surface ownership model" in prompt
        assert "`backend_integration` when a client consumes its first-party application backend" in prompt
        assert "`api` when the repository owns, introduces, or modifies an HTTP contract" in prompt
        assert "`external_integrations` for direct third-party provider or service boundaries" in prompt
        assert "Forwarding established authentication headers" in prompt
        assert "stays within `backend_integration`" in prompt


def test_contact_surface_documentation_matches_prompt_ownership_model() -> None:
    text = Path("docs/contact-surfaces.md").read_text()

    assert "Select them by ownership" in text
    assert "Use `api` when the change owns, introduces, or modifies an HTTP contract" in text
    assert "Use `backend_integration` when a client application consumes its first-party application backend" in text
    assert "Use `external_integrations` when the application talks directly to a third-party provider" in text
    assert "`/filters`" in text
    assert "`/systems/{system_id}/filters`" in text
    assert "backend API specification remains authoritative for unchanged endpoint schemas" in text
    assert "Select `auth` in addition only when" in text


def test_owner_prompts_render_custom_review_prompt_paths_and_reviewer_settings(tmp_path: Path) -> None:
    write_minimal_config(
        tmp_path / "agent-flow.config",
        extra=[
            "[brief_review]",
            'prompt_path = "custom/brief review.md"',
            "",
            "[review.diff]",
            'prompt_path = "custom/implementation review.md"',
            "",
            "[quality_gate]",
            'review_agent_model = "reviewer model"',
            'review_agent_reasoning_effort = "medium"',
            "",
            "[adapters.codex]",
            'command = "/opt/Codex Tools/codex"',
            'args = ["--profile", "review team"]',
            "",
        ],
    )

    sync_project(tmp_path)
    clarify_prompt = (tmp_path / "prompts" / "agent-flow-clarify.md").read_text()
    implement_prompt = (tmp_path / "prompts" / "agent-flow-implement.md").read_text()

    assert "canned prompt `custom/brief review.md`" in clarify_prompt
    assert ".agent-flow/cli.sh agent gate review --gate brief-review --target <brief>" in clarify_prompt
    assert (
        "separate non-interactive read-only process even when the owner session uses interactive mode" in clarify_prompt
    )
    assert "prompts/agent-flow-review-brief.md" not in clarify_prompt

    assert "canned prompt `custom/implementation review.md`" in implement_prompt
    assert ".agent-flow/cli.sh agent gate review --gate implementation-review" in implement_prompt
    assert (
        "separate non-interactive read-only process even when the owner session uses interactive mode"
        in implement_prompt
    )
    assert "prompts/agent-flow-review.md" not in implement_prompt


def test_sync_writes_python_pyproject_metadata_without_scripts(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "host-project"',
                "",
                "[tool.black]",
                "line-length = 100",
                "",
            ]
        )
    )

    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    data = tomllib.loads((tmp_path / "pyproject.toml").read_text())

    assert data["tool"]["agent-flow"] == {"mode": "embedded", "local_cli": ".agent-flow/cli.sh"}
    assert "scripts" not in data["project"]
    assert data["tool"]["black"]["line-length"] == 100


def test_sync_updates_existing_pyproject_metadata_and_preserves_other_keys(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "host-project"',
                "",
                "[tool.agent-flow]",
                'mode = "legacy"',
                'local_cli = "bin/agent-flow"',
                'owner = "team"',
                "",
            ]
        )
    )

    Project.init(tmp_path, name="Example", flavor="python-backend", update_agents_md=False)
    data = tomllib.loads((tmp_path / "pyproject.toml").read_text())

    assert data["tool"]["agent-flow"]["mode"] == "embedded"
    assert data["tool"]["agent-flow"]["local_cli"] == ".agent-flow/cli.sh"
    assert data["tool"]["agent-flow"]["owner"] == "team"


def test_sync_skips_pyproject_metadata_for_non_python_flavor(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "host-project"\n')

    Project.init(tmp_path, name="Example", flavor="swift-app", update_agents_md=False)
    data = tomllib.loads((tmp_path / "pyproject.toml").read_text())

    assert "tool" not in data
    assert (tmp_path / ".agent-flow" / "cli.sh").exists()


def test_rendered_prompts_do_not_expose_project_name_or_flavor(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Sensitive Name", flavor="python-backend", update_agents_md=False)

    prompt_text = "\n".join(path.read_text() for path in sorted((tmp_path / "prompts").glob("agent-flow-*.md")))

    assert "Sensitive Name" not in prompt_text
    assert "Project flavor" not in prompt_text
    assert "python-backend" not in prompt_text
    assert "You are implementing a repository change." in prompt_text
    assert "You are clarifying a repository change request." in prompt_text
    assert "You are reviewing implementation work." in prompt_text
    assert "You are reviewing a Change Brief." in prompt_text
    assert "You are configuring an initialized repository for agent-flow." in prompt_text
    assert "You are performing first-run agent-flow configuration" in prompt_text
    assert "API contracts" in prompt_text
    assert "Repository-specific focus" in prompt_text


def test_sync_updates_managed_agents_block_and_preserves_project_instructions(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib")
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text(
        "<!-- agent-flow:start -->\n"
        "## Agent Workflow\n\n"
        "- Stale managed instruction.\n"
        "<!-- agent-flow:end -->\n\n"
        "## Project Instructions\n\n"
        "- Keep local project guidance here.\n"
    )

    sync_project(tmp_path)
    text = agents_md.read_text()

    assert "Stale managed instruction" not in text
    assert "This section is managed by `agent-flow sync`" in text
    assert "prompts/agent-flow-implement.md" in text
    assert "durable hooks in `agent-flow.config`" in text
    assert ".agent-flow/cli.sh agent config help" in text
    assert "## Project Instructions" in text
    assert "- Keep local project guidance here." in text


def test_asset_prompts_use_embedded_cli_for_project_workflow_commands() -> None:
    prompt_paths = [
        Path("agent_flow/assets/templates/prompts/clarify.md.j2"),
        Path("agent_flow/assets/templates/prompts/configure.md.j2"),
        Path("agent_flow/assets/templates/prompts/implement.md.j2"),
        Path("agent_flow/assets/templates/prompts/init-config.md.j2"),
        Path("agent_flow/assets/templates/prompts/review.md.j2"),
        Path("agent_flow/assets/templates/prompts/review-brief.md.j2"),
        Path("agent_flow/assets/templates/partials/implementation-workflow.md.j2"),
    ]

    text = "\n".join(path.read_text() for path in prompt_paths)

    assert ".agent-flow/cli.sh agent status" in text
    assert ".agent-flow/cli.sh agent validate brief <path>" in text
    assert ".agent-flow/cli.sh agent validate config --intended <path>" in text
    assert ".agent-flow/cli.sh agent gate status" in text
    assert "agent-flow agent " not in text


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
    assert "This section is managed by `agent-flow sync`" in first_update
    assert ".agent-flow/cli.sh agent config help" in first_update
    assert ".agent-flow/cli.sh agent validate config --intended <path>" in first_update
    assert "Old agent-flow instruction" not in first_update


def test_new_change_allocates_sequence_and_validates(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)

    first = project.new_change("Add Public API")
    second = project.new_change("Improve errors")
    first_text = first.path.read_text()

    assert first.id == "0001-add-public-api"
    assert second.id == "0002-improve-errors"
    assert "## Critical Contact Surfaces" in first_text
    assert "## Current Behavior" not in first_text
    assert validate_brief(project.config, first.path).ok


@pytest.mark.parametrize(
    ("payload", "expected_detail", "expected_line"),
    [
        ("- GET /users\n\t- purpose: list users", "spaces, not tabs", 11),
        ("- GET /users\n    - purpose: list users", "increase by only one level", 11),
        ("GET /users", "must be a bullet", 10),
        ("- GET users", "unknown top-level bullet", 10),
        ("- OPTIONS /users", "unsupported endpoint method OPTIONS", 10),
        ("- users", "unknown top-level bullet", 10),
        ("- notes:\n- notes:", "duplicate root notes block", 11),
        ("", "api payload must contain at least one bullet", 10),
    ],
)
def test_api_surface_parser_rejects_malformed_bullet_input(
    payload: str, expected_detail: str, expected_line: int
) -> None:
    errors = validate_api_surface(Path("brief.md"), payload, 10)

    assert len(errors) == 1
    assert errors[0].code == "structured_surface_format_invalid"
    assert expected_detail in errors[0].message
    assert errors[0].path == f"brief.md:{expected_line}"


@pytest.mark.parametrize(
    ("payload", "expected_detail"),
    [
        ("- GET /users\n  - side effects: sends email", 'unknown endpoint section "side effects"; use notes for prose'),
        ("- GET /users\n  - responses:\n    - ok: UserResponse", 'invalid response status "ok: UserResponse"'),
        ("- GET /users\n  - responses:\n    - 200: 2User", 'invalid type expression "2User"'),
        ("- GET /users\n  - responses:\n    - 200: UserResponse", "unknown type reference UserResponse"),
        (
            "- GET /users\n"
            "  - responses:\n"
            "    - 200: ErrorResponse\n"
            "      - code: string\n"
            "    - 400: ErrorResponse\n"
            "      - message: string",
            "duplicate type definition ErrorResponse",
        ),
        (
            "- GET /users\n"
            "  - responses:\n"
            "    - 200: UserResponse\n"
            "      - status: UserStatus\n"
            "        - active\n"
            "        - inactive",
            "invalid enum definition UserStatus",
        ),
        (
            "- GET /users\n  - responses:\n    - 200: UserResponse\n      - prose outside notes",
            "invalid enum definition UserResponse",
        ),
        (
            "- DELETE /users/{user_id}\n  - responses:\n    - 204: empty\n      - id: string",
            "empty responses may include notes only",
        ),
    ],
)
def test_api_surface_semantic_validation_reports_contract_errors(payload: str, expected_detail: str) -> None:
    errors = validate_api_surface(Path("brief.md"), payload, 1)

    assert any(expected_detail in error.message for error in errors)


def test_validate_brief_accepts_structured_contact_surfaces_through_embedded_cli(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-backend", update_agents_md=False)
    brief = project.new_change("Add backend contract")
    _write_structured_backend_contract(brief.path)

    direct_result = validate_brief(project.config, brief.path)
    cli_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "validate", "brief", str(brief.path)],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    cli_data = json.loads(cli_result.stdout)

    assert direct_result.ok
    assert cli_data["ok"] is True
    assert not [error for error in cli_data["errors"] if str(error["code"]).startswith("structured_surface_")]


def test_validate_brief_accepts_unstructured_backend_integration_through_embedded_cli(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    project = Project.init(tmp_path, name="Client", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Consume backend filters")
    text = brief.path.read_text()
    frontmatter_start = text.index("contact_surfaces:\n")
    frontmatter_end = text.index("---\n", frontmatter_start)
    text = text[:frontmatter_start] + "contact_surfaces:\n  - backend_integration\n  - tests\n" + text[frontmatter_end:]
    text = text.replace(
        "## Critical Contact Surfaces\n\n",
        "## Critical Contact Surfaces\n\n"
        "### backend_integration\n\n"
        "- filter adapter\n"
        "  - authoritative API specification: `backend/openapi.yaml`\n"
        "  - route global requests to `/filters` and scoped requests to `/systems/{system_id}/filters`\n"
        "  - map backend failures to the existing client error model\n\n",
    )
    brief.path.write_text(text)

    def fail_api_validation(*args: object, **kwargs: object) -> list[object]:
        raise AssertionError("backend_integration must not invoke strict api validation")

    monkeypatch.setattr(structured_surfaces, "validate_api_surface", fail_api_validation)
    direct_result = validate_brief(project.config, brief.path)
    cli_result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "agent", "validate", "brief", str(brief.path)],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    cli_data = json.loads(cli_result.stdout)

    assert direct_result.ok
    assert cli_data["ok"] is True
    assert not [error for error in cli_data["errors"] if str(error["code"]).startswith("structured_surface_")]


@pytest.mark.parametrize(
    ("persistence_payload", "expected_code"),
    [
        ("", "structured_surface_payload_missing"),
        ("```dbml\nTable users {\n  id integer [pk]\n}\n```", "structured_surface_payload_ambiguous"),
        ("- users table users\n  - id: integer", "structured_surface_payload_ambiguous"),
        ("Table users {\n  id integer [pk]", "structured_surface_format_invalid"),
    ],
)
def test_validate_brief_rejects_invalid_persistence_payloads(
    tmp_path: Path, persistence_payload: str, expected_code: str
) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-backend", update_agents_md=False)
    brief = project.new_change("Add backend contract")
    _write_structured_backend_contract(brief.path, persistence_payload=persistence_payload)

    result = validate_brief(project.config, brief.path)

    assert not result.ok
    assert any(error.code == expected_code and "persistence" in error.message for error in result.errors)


@pytest.mark.parametrize(
    ("api_payload", "expected_code", "expected_detail"),
    [
        (
            "#### Group Users\n##### /users\n###### GET\n+ Response 200 (application/json)",
            "structured_surface_format_invalid",
            "every nonblank api line must be a bullet",
        ),
        (
            "- GET /users\n  - side effects: sends email",
            "structured_surface_format_invalid",
            'unknown endpoint section "side effects"; use notes for prose',
        ),
        (
            "- GET /users\n    - purpose: list users",
            "structured_surface_format_invalid",
            "indentation may increase by only one level at a time",
        ),
        (
            "- GET /users\n  - responses:\n    - 200: DataLocationResponse",
            "structured_surface_format_invalid",
            "unknown type reference DataLocationResponse",
        ),
        (
            "```apib\n# GET /users\n+ Response 200\n```",
            "structured_surface_payload_ambiguous",
            "not a fenced code block",
        ),
    ],
)
def test_validate_brief_rejects_invalid_api_payloads(
    tmp_path: Path, api_payload: str, expected_code: str, expected_detail: str
) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-backend", update_agents_md=False)
    brief = project.new_change("Add backend contract")
    _write_structured_backend_contract(brief.path, api_payload=api_payload)

    result = validate_brief(project.config, brief.path)

    assert not result.ok
    assert any(
        error.code == expected_code and "api" in error.message and expected_detail in error.message
        for error in result.errors
    )


def test_validate_brief_reports_unavailable_structured_validator(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-backend", update_agents_md=False)
    brief = project.new_change("Add backend contract")
    _write_structured_backend_contract(brief.path)

    def raise_unavailable() -> object:
        raise structured_surfaces.StructuredSurfaceValidatorUnavailable("DBML validator unavailable")

    monkeypatch.setattr(structured_surfaces, "_load_pydbml", raise_unavailable)

    result = validate_brief(project.config, brief.path)

    assert not result.ok
    assert any(
        error.code == "structured_surface_validator_unavailable" and "persistence" in error.message
        for error in result.errors
    )


def test_validate_brief_does_not_require_structured_surfaces_when_untouched(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add public API")

    result = validate_brief(project.config, brief.path)

    assert result.ok
    assert not [error for error in result.errors if error.code.startswith("structured_surface_")]


def test_validate_brief_accepts_legacy_current_behavior_but_requires_contact_surfaces(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Validate contracts")

    legacy_text = brief.path.read_text().replace(
        "## Desired Behavior",
        "## Current Behavior\n\nLegacy notes.\n\n## Desired Behavior",
    )
    brief.path.write_text(legacy_text)
    legacy_result = validate_brief(project.config, brief.path)

    brief.path.write_text(legacy_text.replace("## Critical Contact Surfaces\n\n", ""))
    missing_surface_result = validate_brief(project.config, brief.path)

    assert legacy_result.ok
    assert not missing_surface_result.ok
    assert any(
        error.code == "required_slot_missing" and "contact_surfaces" in error.message
        for error in missing_surface_result.errors
    )


def test_start_requires_fresh_brief_gate(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")

    result = gate_status(project.config, GateName.BRIEF_REVIEW.value, brief.path)

    assert result["state"] == "QUALITY_GATE_REQUIRED"


def test_gate_records_are_current_work_state(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")

    record = mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")

    assert record == tmp_path / "changes" / "current" / "gates" / "brief-review.json"
    assert not (tmp_path / ".agent-flow" / "gates").exists()
    assert gate_status(project.config, GateName.BRIEF_REVIEW.value, brief.path)["state"] == "QUALITY_GATE_FRESH"


def test_artifact_registry_is_current_work_state(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    artifact = tmp_path / "example.txt"
    artifact.write_text("example")

    registry = artifacts_add(project.config, artifact, "note", "example")

    assert registry == tmp_path / "changes" / "current" / "artifacts.json"
    assert artifacts_list(project.config) == [{"kind": "note", "name": "example", "path": str(artifact)}]
    assert not (tmp_path / ".agent-flow" / "artifacts.toml").exists()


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
    workbook = (tmp_path / "changes" / "current" / "WORKBOOK.md").read_text()
    assert f'agent_flow_cli_version: "{__version__}"' in workbook


def test_workbook_package_template_includes_agent_flow_version(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")

    start_change(project.config, brief.id)
    workbook = (tmp_path / "changes" / "current" / "WORKBOOK.md").read_text()

    assert f'agent_flow_cli_version: "{__version__}"' in workbook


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

    def runner(command: list[str], stdin_text: str | None, cwd: Path | None) -> AgentCliResult:
        calls.append(command)
        assert stdin_text is None
        assert cwd is None
        return AgentCliResult(0)

    result = SubprocessAgentCliAdapter(runner=runner).launch(invocation)

    assert result.returncode == 0
    assert calls == [invocation.command_line()]


def test_subprocess_agent_cli_adapter_reports_missing_command() -> None:
    invocation = AgentCliInvocation("claude", "claude", [], "Prompt", "implement")

    def runner(command: list[str], stdin_text: str | None, cwd: Path | None) -> AgentCliResult:
        raise FileNotFoundError

    try:
        SubprocessAgentCliAdapter(runner=runner).launch(invocation)
    except AgentCliCommandNotFoundError as exc:
        assert str(exc) == "adapter command not found: claude"
    else:
        raise AssertionError("expected missing command")


def test_subprocess_agent_cli_adapter_delivers_review_prompt_via_stdin(tmp_path: Path) -> None:
    calls: list[tuple[list[str], str | None, Path | None]] = []
    invocation = AgentCliInvocation(
        "codex",
        "codex",
        ["exec", "--sandbox", "read-only"],
        "Review prompt",
        "brief-review",
        prompt_via_stdin=True,
        cwd=tmp_path,
    )

    def runner(command: list[str], stdin_text: str | None, cwd: Path | None) -> AgentCliResult:
        calls.append((command, stdin_text, cwd))
        return AgentCliResult(0)

    result = SubprocessAgentCliAdapter(runner=runner).launch(invocation)

    assert result.returncode == 0
    assert calls == [(["codex", "exec", "--sandbox", "read-only", "-"], "Review prompt", tmp_path)]


def test_finish_archives_current_and_removes_source_brief(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Add Public API")
    mark_gate_clean(project.config, GateName.BRIEF_REVIEW.value, brief.path, "review-agent")
    project.start(brief.id)
    artifacts_dir = tmp_path / "changes" / "current" / "artifacts"
    artifacts_dir.mkdir()
    artifact = artifacts_dir / "example.txt"
    artifact.write_text("example")
    artifacts_add(project.config, artifact, "note", "example")

    result = project.finish()
    archive = Path(result["archive"])

    assert (archive / "CHANGE.md").exists()
    assert (archive / "WORKBOOK.md").exists()
    assert (archive / "SUMMARY.md").exists()
    assert (archive / "artifacts.json").exists()
    assert (archive / "artifacts" / "example.txt").exists()
    assert (archive / "gates" / "brief-review.json").exists()
    assert not brief.path.exists()
    assert not (tmp_path / "changes" / "current" / "CHANGE.md").exists()
    assert not (tmp_path / "changes" / "current" / "artifacts.json").exists()
    assert read_brief(archive / "CHANGE.md").frontmatter["status"] == "done"


def test_cli_agent_status_outputs_json(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["agent", "status"], catch_exceptions=False)

    assert result.exit_code == 0
    assert '"project"' in result.output


def test_cli_agent_gate_review_uses_configured_reviewer_via_stdin(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    write_minimal_config(
        tmp_path / "agent-flow.config",
        extra=[
            "[brief_review]",
            'prompt_path = "custom/review brief.md"',
            "",
            "[quality_gate]",
            'review_agent_model = "reviewer-model"',
            'review_agent_reasoning_effort = "xhigh"',
            "",
            "[adapters.codex]",
            'command = "/opt/Codex Tools/codex"',
            'args = ["--profile", "review team"]',
            "",
        ],
    )
    prompt = tmp_path / "custom" / "review brief.md"
    prompt.parent.mkdir()
    prompt.write_text("Configured brief review prompt.\n")
    target = tmp_path / "changes" / "briefs" / "0001-example.md"
    target.parent.mkdir(parents=True)
    target.write_text("# Example\n")
    monkeypatch.chdir(tmp_path)
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(
        cli,
        ["agent", "gate", "review", "--gate", "brief-review", "--target", str(target)],
        catch_exceptions=False,
    )

    assert result.exit_code == 0
    invocation = invocations[0]
    assert invocation.command == "/opt/Codex Tools/codex"
    assert invocation.args == [
        "exec",
        "--profile",
        "review team",
        "--ephemeral",
        "--sandbox",
        "read-only",
        "--model",
        "reviewer-model",
        "-c",
        'model_reasoning_effort="xhigh"',
    ]
    assert invocation.command_line()[-1] == "-"
    assert invocation.stdin_text() == invocation.prompt
    assert invocation.cwd == tmp_path
    assert invocation.prompt.startswith("Configured brief review prompt.")
    assert "Gate: brief-review" in invocation.prompt
    assert "Target: changes/briefs/0001-example.md" in invocation.prompt


def test_cli_agent_gate_review_requires_target_for_brief_review(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["agent", "gate", "review", "--gate", "brief-review"])

    assert result.exit_code == 2
    assert "--target is required for brief-review" in result.output


def test_embedded_cli_agent_gate_review_runs_configured_read_only_reviewer(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("Example")
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    codex = fake_bin / "codex"
    codex.write_text(
        "#!/usr/bin/env sh\n"
        'printf "%s\\n" "$*" > review-args.txt\n'
        "sed -n '1,999p' > review-prompt.txt\n"
        'printf "%s\\n" "review complete"\n'
    )
    codex.chmod(0o755)

    result = subprocess.run(
        [
            str(tmp_path / ".agent-flow" / "cli.sh"),
            "agent",
            "gate",
            "review",
            "--gate",
            "brief-review",
            "--target",
            str(brief.path),
        ],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
        text=True,
    )

    assert "review complete" in result.stdout
    assert (tmp_path / "review-args.txt").read_text().strip() == (
        'exec --ephemeral --sandbox read-only --model gpt-5.5 -c model_reasoning_effort="high" -'
    )
    review_prompt = (tmp_path / "review-prompt.txt").read_text()
    assert review_prompt.startswith("You are reviewing a Change Brief.")
    assert "Gate: brief-review" in review_prompt
    assert "Target: changes/briefs/0001-example.md" in review_prompt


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
    assert "canned prompt `prompts/agent-flow-review-brief.md`" in invocations[0].prompt
    assert "configured separate independent read-only review agent" in invocations[0].prompt
    assert ".agent-flow/cli.sh agent gate review --gate brief-review --target <brief>" in invocations[0].prompt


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
    assert "canned prompt `prompts/agent-flow-review.md`" in invocations[0].prompt
    assert "configured separate independent read-only review agent" in invocations[0].prompt
    assert ".agent-flow/cli.sh agent gate review --gate implementation-review" in invocations[0].prompt


def test_cli_implement_with_raw_objective_launches_ad_hoc_chat(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(cli, ["implement", "Fix the frobnicator"], catch_exceptions=False)

    assert result.exit_code == 0
    assert invocations[0].command == "codex"
    assert "ad hoc implementation" in invocations[0].prompt
    assert "Fix the frobnicator" in invocations[0].prompt


def test_cli_configure_launches_configuration_assistant(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(cli, ["configure"], catch_exceptions=False)

    assert result.exit_code == 0
    assert invocations[0].command == "codex"
    assert invocations[0].mode == "configure"
    assert "agent-flow.config" in invocations[0].prompt
    assert ".agent-flow/cli.sh agent templates" in invocations[0].prompt
    assert ".agent-flow/templates guidance" not in invocations[0].prompt
    assert ".agent-flow/cli.sh agent validate config --intended <path>" in invocations[0].prompt
    assert ".agent-flow/cli.sh sync" in invocations[0].prompt
    assert "raw configuration chat" in invocations[0].prompt


def test_embedded_cli_configure_launches_configuration_assistant(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    captured = tmp_path / "prompt.txt"
    codex = fake_bin / "codex"
    codex.write_text("#!/usr/bin/env sh\nprintf '%s' \"$1\" > prompt.txt\n")
    codex.chmod(0o755)

    result = subprocess.run(
        [str(tmp_path / ".agent-flow" / "cli.sh"), "configure"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
        text=True,
    )

    assert "Launching codex configure session" in result.stdout
    assert "agent-flow.config" in captured.read_text()
    assert ".agent-flow/cli.sh agent validate config --intended <path>" in captured.read_text()


def test_cli_init_bootstraps_and_launches_initial_configuration_assistant(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    invocations = use_fake_agent_cli(monkeypatch)

    result = CliRunner().invoke(cli, ["init", "--name", "Example", "--flavor", "python-lib"], catch_exceptions=False)

    assert result.exit_code == 0
    assert (tmp_path / "agent-flow.config").exists()
    assert (tmp_path / ".agent-flow" / "cli.sh").exists()
    assert invocations[0].mode == "init-config"
    assert "first-run agent-flow configuration" in invocations[0].prompt
    assert ".agent-flow/cli.sh agent validate config --intended <path> --initial" in invocations[0].prompt
    assert ".agent-flow/cli.sh sync" in invocations[0].prompt


def test_cli_init_leaves_default_workflow_when_agent_launch_is_unavailable(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    class MissingAgentCliAdapter:
        def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
            raise AgentCliCommandNotFoundError(invocation.command)

    monkeypatch.setattr("agent_flow.cli.SubprocessAgentCliAdapter", MissingAgentCliAdapter)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["init", "--name", "Example"], catch_exceptions=False)

    assert result.exit_code == 0
    assert (tmp_path / "agent-flow.config").exists()
    assert (tmp_path / ".agent-flow" / "cli.sh").exists()
    assert "Agent-assisted configuration did not run" in result.output


def test_agent_validate_config_accepts_valid_intended_config(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    intended = tmp_path / "intended.config"
    intended.write_text((tmp_path / "agent-flow.config").read_text())
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
    )
    data = json.loads(result.output)

    assert result.exit_code == 0
    assert data["ok"] is True


def test_embedded_cli_accepts_backend_integration_config_and_rejects_unknown_surface(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Client", flavor="web-app", update_agents_md=False)
    valid = tmp_path / "valid.config"
    valid.write_text(
        '[project]\nname = "Client"\nflavor = "web-app"\n\n[surfaces]\nenabled = ["backend_integration", "tests"]\n'
    )
    invalid = tmp_path / "invalid.config"
    invalid.write_text(
        '[project]\nname = "Client"\nflavor = "web-app"\n\n'
        '[surfaces]\nenabled = ["backend_integration", "unknown_surface"]\n'
    )

    valid_result = subprocess.run(
        [
            str(tmp_path / ".agent-flow" / "cli.sh"),
            "agent",
            "validate",
            "config",
            "--intended",
            str(valid),
        ],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    invalid_result = subprocess.run(
        [
            str(tmp_path / ".agent-flow" / "cli.sh"),
            "agent",
            "validate",
            "config",
            "--intended",
            str(invalid),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert json.loads(valid_result.stdout)["ok"] is True
    invalid_data = json.loads(invalid_result.stdout)
    assert invalid_data["ok"] is False
    assert any(error["code"] == "surface_id_invalid" for error in invalid_data["errors"])


def test_agent_validate_config_rejects_invalid_toml_without_modifying_current(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    original = (tmp_path / "agent-flow.config").read_text()
    intended = tmp_path / "intended.config"
    intended.write_text("[project\n")
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
    )
    data = json.loads(result.output)

    assert data["ok"] is False
    assert data["errors"][0]["code"] == "config_toml_invalid"
    assert (tmp_path / "agent-flow.config").read_text() == original


def test_agent_validate_config_rejects_flavor_change_for_configure(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    intended = tmp_path / "intended.config"
    intended.write_text('[project]\nname = "Example"\nflavor = "web-app"\n')
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
    )
    data = json.loads(result.output)

    assert data["ok"] is False
    assert data["errors"][0]["code"] == "project_flavor_change"


def test_agent_validate_config_allows_initial_supported_flavor_change(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    intended = tmp_path / "intended.config"
    intended.write_text('[project]\nname = "Example"\nflavor = "web-app"\n')
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli,
        ["agent", "validate", "config", "--intended", str(intended), "--initial"],
        catch_exceptions=False,
    )
    data = json.loads(result.output)

    assert data["ok"] is True


def test_agent_validate_config_rejects_invalid_surface_and_adapter_mode(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    intended = tmp_path / "intended.config"
    intended.write_text(
        "\n".join(
            [
                "[project]",
                'name = "Example"',
                'flavor = "python-lib"',
                "",
                "[surfaces]",
                'enabled = ["public_api", "missing"]',
                "",
                "[adapters.codex]",
                'mode = "batch"',
                "",
                "[workflow]",
                "sequence_digits = 0",
                'briefs_dir = "../outside"',
                "",
            ]
        )
    )
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
    )
    data = json.loads(result.output)
    codes = {error["code"] for error in data["errors"]}

    assert data["ok"] is False
    assert {"surface_id_invalid", "adapter_mode_invalid", "sequence_digits_invalid", "path_value_invalid"} <= codes


def test_agent_validate_config_rejects_invalid_canonical_doc_paths(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    intended = tmp_path / "intended.config"
    intended.write_text(
        "\n".join(
            [
                "[project]",
                'name = "Example"',
                'flavor = "python-lib"',
                "",
                "[canonical_docs.parent]",
                'paths = ["../outside.md"]',
                "",
                "[canonical_docs.absolute]",
                'paths = ["/outside.md"]',
                "",
                "[canonical_docs.not_a_list]",
                'paths = "docs/quality-policy.md"',
                "",
                "[canonical_docs.non_string_item]",
                'paths = ["docs/quality-policy.md", 123]',
                "",
            ]
        )
    )
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
    )
    data = json.loads(result.output)
    codes = {error["code"] for error in data["errors"]}

    assert data["ok"] is False
    assert {"path_value_invalid", "string_list_invalid"} <= codes


def test_agent_validate_config_accepts_legacy_canonical_doc_fields(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    intended = tmp_path / "intended.config"
    intended.write_text(
        "\n".join(
            [
                "[project]",
                'name = "Example"',
                'flavor = "python-lib"',
                "",
                "[canonical_docs.quality_policy]",
                'paths = ["docs/quality-policy.md"]',
                'inject_into = ["unknown"]',
                'optional = "yes"',
                "",
            ]
        )
    )
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
    )
    data = json.loads(result.output)

    assert data["ok"] is True
    assert data["errors"] == []


def test_agent_validate_config_accepts_test_review_file_and_section(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "testing.md").write_text(
        "# Testing\n\nTest guidance.\n\nScenario Checklist\n------------------\n\n- Has assertions.\n"
    )
    file_intended = tmp_path / "file-intended.config"
    write_minimal_config(
        file_intended,
        extra=[
            "[test_review]",
            'checklist_path = "docs/testing.md"',
            "",
        ],
    )
    section_intended = tmp_path / "section-intended.config"
    write_minimal_config(
        section_intended,
        extra=[
            "[test_review]",
            'checklist_path = "docs/testing.md"',
            'checklist_section = "Scenario Checklist"',
            "",
        ],
    )
    monkeypatch.chdir(tmp_path)

    for intended in (file_intended, section_intended):
        result = CliRunner().invoke(
            cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
        )
        data = json.loads(result.output)

        assert result.exit_code == 0
        assert data["ok"] is True


def test_agent_validate_config_rejects_invalid_test_review_paths(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)
    cases = {
        "missing": ("[test_review]", "test_review_checklist_path_missing"),
        "empty": ('[test_review]\nchecklist_path = ""', "test_review_checklist_path_invalid"),
        "absolute": ('[test_review]\nchecklist_path = "/tmp/checklist.md"', "test_review_checklist_path_invalid"),
        "parent": ('[test_review]\nchecklist_path = "../checklist.md"', "test_review_checklist_path_invalid"),
        "missing_file": ('[test_review]\nchecklist_path = "docs/missing.md"', "test_review_checklist_missing"),
    }

    for name, (test_review_config, expected_code) in cases.items():
        intended = tmp_path / f"{name}.config"
        write_minimal_config(intended, extra=[test_review_config, ""])

        result = CliRunner().invoke(
            cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
        )
        data = json.loads(result.output)
        codes = {error["code"] for error in data["errors"]}

        assert data["ok"] is False
        assert expected_code in codes


def test_agent_validate_config_rejects_empty_and_missing_test_review_section(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "testing.md").write_text("# Testing\n\n## Existing Checklist\n\n- Has assertions.\n")
    monkeypatch.chdir(tmp_path)
    cases = {
        "empty": ('checklist_section = ""', "test_review_checklist_section_invalid"),
        "missing": (
            'checklist_section = "Missing Checklist"',
            "test_review_checklist_section_missing",
        ),
    }

    for name, (section_config, expected_code) in cases.items():
        intended = tmp_path / f"{name}.config"
        write_minimal_config(
            intended,
            extra=[
                "[test_review]",
                'checklist_path = "docs/testing.md"',
                section_config,
                "",
            ],
        )

        result = CliRunner().invoke(
            cli, ["agent", "validate", "config", "--intended", str(intended)], catch_exceptions=False
        )
        data = json.loads(result.output)
        errors = {error["code"]: error for error in data["errors"]}

        assert data["ok"] is False
        assert expected_code in errors

    missing_error = errors["test_review_checklist_section_missing"]
    assert "Missing Checklist" in missing_error["message"]
    assert "docs/testing.md" in missing_error["message"]


def test_sync_and_prompt_rendering_reject_invalid_test_review_section(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "testing.md").write_text("# Testing\n\n## Existing Checklist\n\n- Has assertions.\n")
    write_minimal_config(
        tmp_path / "agent-flow.config",
        extra=[
            "[test_review]",
            'checklist_path = "docs/testing.md"',
            'checklist_section = "Missing Checklist"',
            "",
        ],
    )

    with pytest.raises(RuntimeError, match="test_review_checklist_section_missing"):
        sync_project(tmp_path)
    project.config = load_config(tmp_path)
    with pytest.raises(RuntimeError, match="test_review_checklist_section_missing"):
        render_prompts(project.config)


def test_agent_config_help_describes_config_extension_points(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(cli, ["agent", "config", "help"], catch_exceptions=False)
    data = json.loads(result.output)
    tables = {entry["table"] for entry in data["extension_points"]}

    assert result.exit_code == 0
    assert "canonical_docs.<id>" in tables
    assert "test_review" in tables
    canonical_docs_help = next(entry for entry in data["extension_points"] if entry["table"] == "canonical_docs.<id>")
    assert canonical_docs_help["fields"] == {"paths": "list of project-relative documentation paths"}
    assert "selected agent prompts" not in canonical_docs_help["use"]
    test_review_help = next(entry for entry in data["extension_points"] if entry["table"] == "test_review")
    assert "checklist_path" in test_review_help["fields"]
    assert "checklist_section" in test_review_help["fields"]
    surfaces_help = next(entry for entry in data["extension_points"] if entry["table"] == "surfaces")
    assert "backend_integration" in surfaces_help["fields"]["enabled"]
    assert "quality_gate" in tables
    assert ".agent-flow/cli.sh agent validate config --intended <path>" in "\n".join(data["safe_update_flow"])
    assert "prompts/agent-flow-*.md" in data["do_not_edit_directly"]
