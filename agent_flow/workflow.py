"""Workflow operations for agent-flow."""

from __future__ import annotations

import fnmatch
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import tempfile
import zipapp
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from agent_flow import __version__
from agent_flow.adapters.claude import review_args as claude_review_args
from agent_flow.adapters.codex import review_args as codex_review_args
from agent_flow.adapters.git import (
    GitAdapter,
    GitBranchMutation,
    GitRepositoryAdapter,
    GitTrackedState,
    SubprocessGitAdapter,
)
from agent_flow.brief import create_brief, read_brief, resolve_brief_path, validate_brief, write_brief
from agent_flow.config import (
    _project_config_from_data,
    default_config_dict,
    load_config,
    merge_default_config,
    sparse_config_dict,
    validate_prompt_config,
    validate_prompt_config_data,
    validate_review_config_data,
    write_config,
)
from agent_flow.flavors import surface_rows
from agent_flow.models import GateName, GateState, ProjectConfig, ValidationMessage, ValidationResult
from agent_flow.templates import (
    PACKAGE_TEMPLATE_SOURCE,
    local_template_names,
    package_template_bytes,
    package_template_names,
    render_optional_template,
    render_template,
)

PROMPT_NAMES = ("clarify", "review-brief", "implement", "review", "configure", "init-config")
EMBEDDED_ARTIFACT_NAME = "agent-flow.pyz"
LOCAL_SYNC_METADATA_NAME = "local-sync.json"
EMBEDDED_METADATA_NAME = "agent_flow/_embedded_artifact.json"
EMBEDDED_DEPENDENCY_PACKAGES = ("click", "jinja2", "markupsafe", "pydbml", "pyparsing")
EMBEDDED_MAIN = "\n".join(
    [
        "from agent_flow.cli import embedded_main",
        "",
        "if __name__ == '__main__':",
        "    embedded_main()",
        "",
    ]
)
LOCAL_CLI_NAME = "cli.sh"
AGENTS_SNIPPET_HEADING = "## Agent Workflow"
AGENTS_SNIPPET_CONFIG_BULLET = (
    "- For requests to change quality gates, prompts, or project knowledge, treat it as configuration work: update "
    "durable hooks in `agent-flow.config` after inspecting `.agent-flow/cli.sh agent config help`, validate with "
    "`.agent-flow/cli.sh agent validate config --intended <path>`, then run `.agent-flow/cli.sh sync`; do not edit "
    "generated prompts directly."
)
AGENTS_SNIPPET_MANAGED_NOTE = (
    "This section is managed by `agent-flow sync`; do not edit it directly. Add project-specific instructions outside "
    "the `agent-flow` markers."
)
AGENTS_SNIPPET_START = "<!-- agent-flow:start -->"
AGENTS_SNIPPET_END = "<!-- agent-flow:end -->"
_EMBEDDED_ARTIFACT_CACHE: Path | None = None
_EMBEDDED_ARTIFACT_CACHE_KEY: str | None = None
LOCAL_EXCLUDE_START = "# agent-flow local installation:start"
LOCAL_EXCLUDE_END = "# agent-flow local installation:end"


def init_project(
    root: Path,
    *,
    name: str | None = None,
    flavor: str = "python-lib",
    update_agents_md: bool = True,
    installation_mode: str = "shared",
) -> ProjectConfig:
    """Initialize agent-flow project files."""

    project_name = name or root.name
    data = default_config_dict(project_name, flavor)
    data["instructions"]["update_agents_md"] = update_agents_md
    if installation_mode == "local":
        data["installation"]["mode"] = "local"
        data["instructions"].update(
            {
                "update_agents_md": True,
                "agents_md_mode": "generated_override",
                "agents_md_source_path": "AGENTS.md",
                "agents_md_path": "AGENTS.override.md",
            }
        )
        data["integration"].update(
            {
                "update_pyproject": False,
                "manage_gitignore": False,
                "require_generated_files_ignored": True,
            }
        )
        data["git"]["enabled"] = False
    return sync_project(root, base_config=data)


def sync_project(
    root: Path,
    *,
    base_config: dict[str, Any] | None = None,
    git_adapter: GitRepositoryAdapter | None = None,
) -> ProjectConfig:
    """Refresh project-local agent-flow managed files and embedded CLI."""

    root = root.resolve()
    data = _sync_config_data(root, base_config)
    _validate_sync_installation_mode(data)
    _raise_for_prompt_config_validation(validate_prompt_config_data(root, data))

    preview_config = _project_config_from_data(root, data)
    local_git, tracked_state_before = _prepare_local_sync(preview_config, git_adapter)
    try:
        config = _refresh_project_files(root, data, _build_embedded_artifact())
        _finish_local_sync(config, local_git, tracked_state_before)
    except Exception:
        if local_git is not None:
            _write_local_sync_metadata(preview_config, False, preserve_previous=True)
        raise
    return config


def _refresh_project_files(root: Path, data: dict[str, Any], cached_artifact: Path) -> ProjectConfig:
    agent_flow_dir = root / ".agent-flow"
    _prune_default_template_copies(
        agent_flow_dir / "templates", previous_artifact=agent_flow_dir / EMBEDDED_ARTIFACT_NAME
    )
    if agent_flow_dir.exists():
        _reset_agent_flow_dir(agent_flow_dir)
    agent_flow_dir.mkdir(parents=True, exist_ok=True)

    write_config(root / "agent-flow.config", sparse_config_dict(data))
    config = load_config(root)
    for directory in (config.paths.briefs, config.paths.current, config.paths.done, config.paths.gate_dir):
        directory.mkdir(parents=True, exist_ok=True)
    _install_embedded_artifact(cached_artifact, config.paths.agent_flow_dir / EMBEDDED_ARTIFACT_NAME)
    _write_local_cli(config)
    if config.manage_gitignore:
        ensure_current_gitignored(config)
    render_prompts(config)
    if config.update_pyproject:
        update_pyproject_metadata(config)
    if config.update_agents_md:
        update_agents_md_instruction(config)
    return config


def _sync_config_data(root: Path, base_config: dict[str, Any] | None) -> dict[str, Any]:
    existing_data = _read_existing_config(root)
    seed = existing_data or base_config or default_config_dict(root.name, "python-lib")
    project = seed.get("project", {})
    defaults = default_config_dict(
        str(project.get("name", root.name)),
        str(project.get("flavor", "python-lib")),
    )
    if base_config:
        defaults = merge_default_config(defaults, base_config)
    data = merge_default_config(defaults, existing_data) if existing_data else defaults
    if base_config and base_config.get("installation", {}).get("mode") == "local":
        for section in ("installation", "instructions", "integration", "git"):
            data[section] = merge_default_config(data.get(section, {}), base_config.get(section, {}))
    return data


def _validate_sync_installation_mode(data: dict[str, Any]) -> None:
    installation = data.get("installation", {})
    if not isinstance(installation, dict) or installation.get("mode", "shared") not in {"shared", "local"}:
        raise RuntimeError("installation.mode must be one of local, shared")


def _prepare_local_sync(
    config: ProjectConfig,
    git_adapter: GitRepositoryAdapter | None,
) -> tuple[GitRepositoryAdapter | None, GitTrackedState | None]:
    if config.installation_mode != "local":
        return None, None
    _validate_local_installation_config(config)
    git = git_adapter or SubprocessGitAdapter(config.paths.root)
    git.ensure_worktree()
    tracked_state = git.tracked_state()
    _assert_local_targets_untracked(config, git)
    _reconcile_local_exclude(config, git)
    _assert_local_targets_ignored(config, git)
    return git, tracked_state


def _finish_local_sync(
    config: ProjectConfig,
    git: GitRepositoryAdapter | None,
    tracked_state_before: GitTrackedState | None,
) -> None:
    if git is None or tracked_state_before is None:
        return
    _assert_local_targets_untracked(config, git)
    _assert_local_targets_ignored(config, git)
    tracked_state_unchanged = git.tracked_state() == tracked_state_before
    _write_local_sync_metadata(config, tracked_state_unchanged)
    if not tracked_state_unchanged:
        raise RuntimeError(
            "local sync changed tracked working-tree or index state; restore the tracked changes and retry"
        )


def _read_existing_config(root: Path) -> dict[str, Any]:
    config_path = root / "agent-flow.config"
    legacy_config_path = root / ".agent-flow" / "config.toml"
    if not config_path.exists():
        if not legacy_config_path.exists():
            return {}
        config_path = legacy_config_path
    import tomllib

    return tomllib.loads(config_path.read_text())


def render_prompts(config: ProjectConfig) -> list[Path]:
    """Render project-local prompt files from package templates and local overrides."""

    _raise_for_prompt_config_validation(validate_prompt_config(config))
    config.paths.prompts.mkdir(parents=True, exist_ok=True)
    rendered: list[Path] = []
    for name in PROMPT_NAMES:
        template_name = f"prompts/{name}.md.j2"
        destination = config.paths.prompts / f"agent-flow-{name}.md"
        _write_text_if_changed(
            destination, render_template(config.paths.templates, template_name, _prompt_context(config, mode=name))
        )
        rendered.append(destination)
    return rendered


def template_sources(config: ProjectConfig) -> dict[str, Any]:
    """Return machine-readable prompt and template source information."""

    local_names = set(local_template_names(config.paths.templates))
    package_names = set(package_template_names())
    template_names = sorted(package_names | local_names)
    prompt_destinations = {
        f"prompts/{name}.md.j2": str(config.paths.prompts / f"agent-flow-{name}.md") for name in PROMPT_NAMES
    }
    return {
        "default_source": PACKAGE_TEMPLATE_SOURCE,
        "override_dir": str(config.paths.templates),
        "override_dir_exists": config.paths.templates.exists(),
        "templates": [
            {
                "name": name,
                "source": "override" if name in local_names else "package",
                "override": name in local_names,
                "rendered_path": prompt_destinations.get(name),
            }
            for name in template_names
        ],
    }


def status(config: ProjectConfig) -> dict[str, Any]:
    """Return mechanical project status."""

    local_config_valid = True
    if config.installation_mode == "local":
        try:
            _validate_local_installation_config(config)
        except RuntimeError:
            local_config_valid = False
    current_change = current(config) if local_config_valid else None
    briefs = (
        sorted(str(path.relative_to(config.paths.root)) for path in config.paths.briefs.glob("*.md"))
        if local_config_valid
        else []
    )
    git = SubprocessGitAdapter(config.paths.root)

    def unavailable_gate(gate: str) -> dict[str, Any]:
        return {
            "gate": gate,
            "state": GateState.REQUIRED.value,
            "record": None,
        }

    return {
        "project": {"name": config.name, "flavor": config.flavor},
        "paths": paths_dict(config),
        "briefs": briefs,
        "current": current_change,
        "installation_mode": config.installation_mode,
        "agents_override": (
            _agents_override_status(config, git) if local_config_valid else _unavailable_agents_override_status(config)
        ),
        "repository_clean": _repository_clean(git),
        "last_sync_tracked_state_unchanged": _last_sync_tracked_state_unchanged(config),
        "pyproject_integration": config.update_pyproject,
        "gitignore_management": config.manage_gitignore,
        "checks": {
            "config_exists": config.paths.config.exists(),
            "prompts_exist": local_config_valid
            and all((config.paths.prompts / f"agent-flow-{name}.md").exists() for name in PROMPT_NAMES),
            "current_gitignored": local_config_valid and current_is_gitignored(config),
            "brief_review_gate": (
                gate_status(config, GateName.BRIEF_REVIEW.value, None)
                if local_config_valid
                else unavailable_gate(GateName.BRIEF_REVIEW.value)
            ),
            "implementation_review_gate": (
                gate_status(config, GateName.IMPLEMENTATION_REVIEW.value, None)
                if local_config_valid
                else unavailable_gate(GateName.IMPLEMENTATION_REVIEW.value)
            ),
        },
    }


def paths_dict(config: ProjectConfig) -> dict[str, str]:
    """Return configured paths as strings."""

    paths = config.paths
    return {
        "root": str(paths.root),
        "config": str(paths.config),
        "templates": str(paths.templates),
        "prompts": str(paths.prompts),
        "briefs": str(paths.briefs),
        "current": str(paths.current),
        "done": str(paths.done),
        "agents_md": str(paths.agents_md),
        "gates": str(paths.gate_dir),
        "artifacts_registry": str(paths.artifacts_registry),
    }


def current(config: ProjectConfig) -> dict[str, Any] | None:
    """Return the current managed change, if present."""

    brief_path = config.paths.current / "CHANGE.md"
    if not brief_path.exists():
        return None
    brief = read_brief(brief_path)
    archive = config.paths.done / brief.id if brief.id else None
    return {
        "id": brief.id,
        "sequence": brief.sequence,
        "slug": brief.slug,
        "brief_path": str(brief.path),
        "workbook_path": str(config.paths.current / "WORKBOOK.md"),
        "done_archive_target": str(archive) if archive else None,
        "branch": brief.frontmatter.get("branch", ""),
    }


def new_change(config: ProjectConfig, slug: str) -> Path:
    """Create a new durable todo brief."""

    return create_brief(config, slug).path


def start_change(config: ProjectConfig, brief_or_id: str, git_adapter: GitAdapter | None = None) -> dict[str, Any]:
    """Prepare ``changes/current`` for a reviewed brief."""

    if (config.paths.current / "CHANGE.md").exists():
        raise RuntimeError("a current change already exists")

    source = resolve_brief_path(config, brief_or_id)
    validation = validate_brief(config, source)
    if not validation.ok:
        raise RuntimeError(f"brief validation failed: {json.dumps(validation.to_dict())}")

    gate = gate_status(config, GateName.BRIEF_REVIEW.value, source)
    if gate["state"] != GateState.FRESH.value:
        raise RuntimeError("fresh ready brief quality gate is required before start")

    brief = read_brief(source)
    branch = _start_branch_name(config, brief.frontmatter)
    branch_mutation = _ensure_start_branch(config, branch, git_adapter)

    brief.frontmatter["started_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    brief.frontmatter["branch"] = branch
    write_brief(brief)

    config.paths.current.mkdir(parents=True, exist_ok=True)
    current_brief = config.paths.current / "CHANGE.md"
    current_brief.write_text(format_current_brief(brief.frontmatter, brief.body))
    if config.workbook_required_for_managed_changes:
        _ensure_workbook(config)

    return {
        "current": current(config),
        "source_brief": str(source),
        "branch_action": branch_mutation.action,
        "git": branch_mutation.to_dict(),
        "agent_launch": launch_plan(config, "implement", current_brief),
    }


def _start_branch_name(config: ProjectConfig, frontmatter: dict[str, Any]) -> str:
    if not config.git_enabled:
        return ""
    return str(frontmatter.get("branch") or f"{config.branch_prefix}{frontmatter['id']}")


def _ensure_start_branch(
    config: ProjectConfig, branch: str, git_adapter: GitAdapter | None = None
) -> GitBranchMutation:
    if not config.git_enabled:
        return GitBranchMutation("not_mutated", branch, message="git integration disabled")
    if not config.create_branch_on_start:
        return GitBranchMutation("not_mutated", branch, message="branch creation on start disabled")
    if not branch:
        return GitBranchMutation("not_mutated", branch, message="no branch configured")
    adapter = git_adapter or SubprocessGitAdapter(config.paths.root)
    return adapter.ensure_branch(branch)


def format_current_brief(frontmatter: dict[str, Any], body: str) -> str:
    """Format the copied current brief."""

    from agent_flow.brief import format_brief

    return format_brief(frontmatter, body)


def finish_change(config: ProjectConfig) -> dict[str, Any]:
    """Archive the single current managed change and clear current."""

    current_brief_path = config.paths.current / "CHANGE.md"
    if not current_brief_path.exists():
        raise RuntimeError("no current change exists")

    brief = read_brief(current_brief_path)
    archive_dir = config.paths.done / brief.id
    if archive_dir.exists():
        raise FileExistsError(f"archive already exists: {archive_dir}")
    archive_dir.mkdir(parents=True, exist_ok=False)

    brief.frontmatter["status"] = "done"
    brief.frontmatter["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    (archive_dir / "CHANGE.md").write_text(format_current_brief(brief.frontmatter, brief.body))
    _write_summary(config, archive_dir, brief)
    _archive_optional_files(config, archive_dir)

    source_brief = config.paths.briefs / f"{brief.id}.md"
    if source_brief.exists():
        source_brief.unlink()

    shutil.rmtree(config.paths.current)
    config.paths.current.mkdir(parents=True, exist_ok=True)
    return {"archive": str(archive_dir), "removed_source_brief": str(source_brief), "git_action": "not_mutated"}


def install_codex(config: ProjectConfig) -> Path:
    """Install a repo-local Codex skill for agent-flow."""

    if config.installation_mode == "local":
        raise RuntimeError("Codex skill installation is not part of local installation mode")
    skill_dir = config.paths.root / config.codex_skill_dir
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_path = skill_dir / "SKILL.md"
    skill_path.write_text(
        "\n".join(
            [
                "# agent-flow",
                "",
                "Use this skill when working in a repository initialized with `agent-flow`.",
                "",
                "Before implementation, PR review work, or PR check fixes, read `prompts/agent-flow-implement.md`.",
                "Use `agent-flow agent status`, `agent-flow agent paths`, and `agent-flow agent current` for mechanical state.",
                "Use `agent-flow agent validate brief <path>` and the configured quality gates before changing workflow state.",
                "",
            ]
        )
    )
    update_agents_md_instruction(config)
    return skill_path


def validate_all(config: ProjectConfig) -> ValidationResult:
    """Validate all durable todo briefs."""

    errors: list[ValidationMessage] = []
    warnings: list[ValidationMessage] = []
    seen_sequences: dict[int, Path] = {}
    for path in sorted(config.paths.briefs.glob("*.md")):
        brief = read_brief(path)
        result = validate_brief(config, path)
        errors.extend(result.errors)
        warnings.extend(result.warnings)
        if brief.sequence in seen_sequences:
            errors.append(
                ValidationMessage(
                    "sequence_duplicate",
                    f"sequence {brief.sequence} appears in {seen_sequences[brief.sequence]} and {path}",
                    str(path),
                )
            )
        seen_sequences[brief.sequence] = path
    return ValidationResult(ok=not errors, errors=errors, warnings=warnings)


def gate_status(config: ProjectConfig, gate_name: str, target: Path | None) -> dict[str, Any]:
    """Return quality-gate freshness for a target."""

    record_path = _gate_record_path(config, gate_name)
    if not record_path.exists():
        return {"gate": gate_name, "state": GateState.REQUIRED.value, "record": None}
    record = json.loads(record_path.read_text())
    if target and record.get("target_hash") != hash_file(target):
        return {"gate": gate_name, "state": GateState.REQUIRED.value, "record": record}
    if record.get("readiness") != "ready":
        return {"gate": gate_name, "state": GateState.REQUIRED.value, "record": record}
    return {"gate": gate_name, "state": GateState.FRESH.value, "record": record}


def mark_gate_clean(
    config: ProjectConfig, gate_name: str, target: Path, review_agent_id: str, readiness: str = "ready"
) -> Path:
    """Record a clean quality gate for a target file."""

    config.paths.gate_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "gate": gate_name,
        "target": str(target),
        "target_hash": hash_file(target),
        "review_agent_id": review_agent_id,
        "readiness": readiness,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    path = _gate_record_path(config, gate_name)
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return path


def invalidate_gate(config: ProjectConfig, gate_name: str, reason: str) -> Path:
    """Invalidate a quality gate."""

    config.paths.gate_dir.mkdir(parents=True, exist_ok=True)
    path = _gate_record_path(config, gate_name)
    record = {
        "gate": gate_name,
        "readiness": "invalidated",
        "reason": reason,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return path


def workbook_append(config: ProjectConfig, kind: str, title: str, body: str = "") -> Path:
    """Append a summarized workbook entry."""

    workbook = _ensure_workbook(config)
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    entry = f"\n### {timestamp} - {kind}: {title}\n\n{body.rstrip()}\n"
    with workbook.open("a") as file:
        file.write(entry)
    return workbook


def validate_workbook(config: ProjectConfig) -> ValidationResult:
    """Validate workbook presence for current managed work."""

    current_change = current(config)
    if not current_change:
        return ValidationResult(ok=True)
    workbook = Path(str(current_change["workbook_path"]))
    if config.workbook_required_for_managed_changes and not workbook.exists():
        return ValidationResult(
            ok=False,
            errors=[
                ValidationMessage(
                    "workbook_missing", "WORKBOOK.md is required for the current managed change", str(workbook)
                )
            ],
        )
    return ValidationResult(ok=True)


def artifacts_list(config: ProjectConfig) -> list[dict[str, Any]]:
    """Return registered artifacts."""

    if not config.paths.artifacts_registry.exists():
        return []
    return json.loads(config.paths.artifacts_registry.read_text())


def artifacts_add(config: ProjectConfig, path: Path, kind: str, name: str) -> Path:
    """Register an artifact path."""

    if not path.exists():
        raise FileNotFoundError(path)
    entries = artifacts_list(config)
    entries.append({"path": str(path), "kind": kind, "name": name})
    config.paths.artifacts_registry.parent.mkdir(parents=True, exist_ok=True)
    config.paths.artifacts_registry.write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n")
    return config.paths.artifacts_registry


def artifacts_validate(config: ProjectConfig) -> ValidationResult:
    """Validate registered artifact paths and names."""

    errors: list[ValidationMessage] = []
    for entry in artifacts_list(config):
        path = Path(str(entry.get("path", "")))
        name = str(entry.get("name", ""))
        if not path.exists():
            errors.append(ValidationMessage("artifact_missing", f"artifact does not exist: {path}", str(path)))
        if "/" in name or "\\" in name or not name.strip():
            errors.append(
                ValidationMessage("artifact_name_invalid", f"artifact name is not filesystem-safe: {name}", str(path))
            )
    return ValidationResult(ok=not errors, errors=errors)


def doctor(config: ProjectConfig) -> ValidationResult:
    """Run project setup diagnostics."""

    errors: list[ValidationMessage] = []
    warnings: list[ValidationMessage] = []
    if not config.paths.config.exists():
        errors.append(ValidationMessage("config_missing", "missing agent-flow.config", str(config.paths.config)))
    if config.installation_mode == "local":
        try:
            _validate_local_installation_config(config)
        except RuntimeError as exc:
            errors.append(ValidationMessage("local_config_invalid", str(exc), str(config.paths.config)))
            _diagnose_embedded_cli(config, errors)
            if _last_sync_tracked_state_unchanged(config) is not True:
                errors.append(
                    ValidationMessage(
                        "local_sync_verification_missing",
                        "no successful local sync tracked-state verification is available; run .agent-flow/cli.sh sync",
                        str(config.paths.agent_flow_dir / LOCAL_SYNC_METADATA_NAME),
                    )
                )
            return ValidationResult(ok=False, errors=errors, warnings=warnings)
    for name in PROMPT_NAMES:
        path = config.paths.prompts / f"agent-flow-{name}.md"
        if not path.exists():
            errors.append(ValidationMessage("prompt_missing", f"missing rendered prompt: {path}", str(path)))
    if config.installation_mode == "local":
        _diagnose_local_installation(config, errors)
    elif not current_is_gitignored(config):
        warnings.append(
            ValidationMessage(
                "current_not_gitignored", "changes/current is not ignored by .gitignore", str(config.paths.current)
            )
        )
    return ValidationResult(ok=not errors, errors=errors, warnings=warnings)


def _diagnose_local_installation(config: ProjectConfig, errors: list[ValidationMessage]) -> None:
    git = SubprocessGitAdapter(config.paths.root)
    try:
        _validate_local_installation_config(config)
    except RuntimeError as exc:
        errors.append(ValidationMessage("local_config_invalid", str(exc), str(config.paths.config)))
    try:
        git.ensure_worktree()
        _assert_local_targets_untracked(config, git)
        _assert_local_targets_ignored(config, git)
    except RuntimeError as exc:
        errors.append(ValidationMessage("local_git_safety_failed", str(exc), str(config.paths.root)))
    override = _agents_override_status(config, git)
    if not override["fresh"]:
        errors.append(
            ValidationMessage(
                "agents_override_stale",
                f"generated instruction override is missing or stale: {override['output']}",
                str(override["output"]),
            )
        )
    _diagnose_embedded_cli(config, errors)
    if _last_sync_tracked_state_unchanged(config) is not True:
        errors.append(
            ValidationMessage(
                "local_sync_verification_missing",
                "no successful local sync tracked-state verification is available; run .agent-flow/cli.sh sync",
                str(config.paths.agent_flow_dir / LOCAL_SYNC_METADATA_NAME),
            )
        )


def _diagnose_embedded_cli(config: ProjectConfig, errors: list[ValidationMessage]) -> None:
    artifact = config.paths.agent_flow_dir / EMBEDDED_ARTIFACT_NAME
    wrapper = config.paths.agent_flow_dir / LOCAL_CLI_NAME
    if not artifact.is_file() or not zipfile.is_zipfile(artifact):
        errors.append(
            ValidationMessage(
                "embedded_cli_invalid",
                f"embedded CLI artifact is missing or invalid: {artifact}",
                str(artifact),
            )
        )
    if not wrapper.is_file() or not os.access(wrapper, os.X_OK):
        errors.append(
            ValidationMessage(
                "embedded_wrapper_invalid",
                f"embedded CLI wrapper is missing or unusable: {wrapper}",
                str(wrapper),
            )
        )


def update_pyproject_metadata(config: ProjectConfig) -> Path | None:
    """Point Python projects at the embedded local CLI without adding entry points."""

    if config.flavor not in {"python-backend", "python-lib"}:
        return None
    pyproject = config.paths.root / "pyproject.toml"
    if not pyproject.exists():
        return None
    text = pyproject.read_text()
    updated = _upsert_agent_flow_pyproject_table(
        text,
        {
            "mode": "embedded",
            "local_cli": ".agent-flow/cli.sh",
        },
    )
    if updated != text:
        pyproject.write_text(updated)
    return pyproject


def launch_plan(config: ProjectConfig, mode: str, brief_path: Path | None = None) -> dict[str, Any]:
    """Return the configured adapter invocation without running it."""

    if not config.codex_enabled:
        return {"enabled": False}
    args = list(config.codex_args)
    if config.codex_mode == "exec":
        args = ["exec", *args]
    prompt_path = config.paths.prompts / f"agent-flow-{mode}.md"
    return {
        "enabled": config.start_launches_agent,
        "adapter": "codex",
        "command": config.codex_command,
        "args": args,
        "mode": config.codex_mode,
        "prompt_path": str(prompt_path),
        "brief_path": str(brief_path) if brief_path else None,
        "executed": False,
    }


def gate_review_plan(config: ProjectConfig, gate_name: str, agent: str | None = None) -> dict[str, Any]:
    """Return the configured isolated reviewer invocation for a quality gate."""

    try:
        gate = GateName(gate_name)
    except ValueError as exc:
        known_gates = ", ".join(item.value for item in GateName)
        raise ValueError(f"unknown quality gate {gate_name!r}; expected one of: {known_gates}") from exc
    effective_config = merge_default_config(default_config_dict(config.name, config.flavor), config.raw)
    quality_gate = effective_config["quality_gate"]
    validation = validate_review_config_data(effective_config, agent)
    if not validation.ok:
        raise RuntimeError("; ".join(error.message for error in validation.errors))
    provider = agent if agent is not None else quality_gate.get("review_agent", "codex")
    if provider not in ("codex", "claude"):
        raise ValueError(f"unknown review agent: {provider!r}; expected codex or claude")
    settings = quality_gate.get("providers", {}).get(provider, {})
    if provider == "codex":
        if not config.codex_enabled:
            raise RuntimeError("configured Codex adapter is disabled")
        model = settings.get("model", quality_gate["review_agent_model"]).strip()
        reasoning_effort = settings.get("reasoning_effort", quality_gate["review_agent_reasoning_effort"]).strip()
        command = config.codex_command
        args = codex_review_args(config.codex_args, model, reasoning_effort)
    else:
        adapter = effective_config["adapters"]["claude"]
        if not adapter["enabled"]:
            raise RuntimeError("configured Claude adapter is disabled")
        model = settings.get("model")
        if not model:
            raise RuntimeError("quality_gate.providers.claude.model is required when Claude is selected")
        reasoning_effort = settings.get("reasoning_effort")
        command = adapter["command"]
        args = claude_review_args(adapter["args"], model, reasoning_effort)

    configured_prompt = (
        effective_config["brief_review"]["prompt_path"]
        if gate is GateName.BRIEF_REVIEW
        else effective_config["review"]["diff"]["prompt_path"]
    )
    prompt_path = (config.paths.root / str(configured_prompt)).resolve()
    try:
        prompt_path.relative_to(config.paths.root.resolve())
    except ValueError as exc:
        raise RuntimeError(f"configured review prompt is outside the project: {configured_prompt}") from exc
    if not prompt_path.is_file():
        raise RuntimeError(f"configured review prompt does not exist: {configured_prompt}")

    return {
        "adapter": provider,
        "command": command,
        "args": args,
        "gate": gate.value,
        "model": model,
        "prompt_path": str(prompt_path),
        "reasoning_effort": reasoning_effort,
    }


def _upsert_agent_flow_pyproject_table(text: str, values: dict[str, str]) -> str:
    lines = text.splitlines()
    header = "[tool.agent-flow]"
    start = next((index for index, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        block = [header, *[f'{key} = "{value}"' for key, value in values.items()]]
        return text.rstrip() + "\n\n" + "\n".join(block) + "\n" if text.strip() else "\n".join(block) + "\n"

    end = len(lines)
    for index in range(start + 1, len(lines)):
        stripped = lines[index].strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            end = index
            break

    block = lines[start:end]
    seen: set[str] = set()
    updated_block: list[str] = []
    for line in block:
        stripped = line.strip()
        key = stripped.split("=", 1)[0].strip() if "=" in stripped else ""
        if key in values:
            updated_block.append(f'{key} = "{values[key]}"')
            seen.add(key)
        else:
            updated_block.append(line)
    for key, value in values.items():
        if key not in seen:
            updated_block.append(f'{key} = "{value}"')

    trailing_newline = "\n" if text.endswith("\n") else ""
    return "\n".join([*lines[:start], *updated_block, *lines[end:]]) + trailing_newline


def _write_local_cli(config: ProjectConfig) -> Path:
    path = config.paths.agent_flow_dir / LOCAL_CLI_NAME
    _write_text_if_changed(
        path,
        "\n".join(
            [
                "#!/usr/bin/env sh",
                "set -eu",
                'SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)',
                "",
                'if [ "${PYTHON:-}" ]; then',
                '  PYTHON_BIN="$PYTHON"',
                "else",
                "  PYTHON_BIN=",
                "  for candidate in python3.13 python3.12 python3.11 python3; do",
                '    if command -v "$candidate" >/dev/null 2>&1; then',
                '      PYTHON_BIN="$candidate"',
                "      break",
                "    fi",
                "  done",
                "fi",
                "",
                'if [ -z "$PYTHON_BIN" ]; then',
                '  echo "agent-flow requires Python 3.11 or newer, but no Python interpreter was found." >&2',
                "  exit 1",
                "fi",
                "",
                "if ! \"$PYTHON_BIN\" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'",
                "then",
                '  PYTHON_VERSION=$("$PYTHON_BIN" -c \'import sys; print(".".join(map(str, sys.version_info[:3])))\')',
                '  echo "agent-flow requires Python 3.11 or newer; $PYTHON_BIN is Python $PYTHON_VERSION." >&2',
                "  exit 1",
                "fi",
                "",
                'exec "$PYTHON_BIN" "$SCRIPT_DIR/agent-flow.pyz" "$@"',
                "",
            ]
        ),
    )
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _reset_agent_flow_dir(agent_flow_dir: Path) -> None:
    for child in agent_flow_dir.iterdir():
        if child.is_file() and child.name in {EMBEDDED_ARTIFACT_NAME, LOCAL_CLI_NAME, LOCAL_SYNC_METADATA_NAME}:
            continue
        if child.is_dir() and child.name == "templates":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def _install_embedded_artifact(source: Path, destination: Path) -> None:
    running_artifact = _running_embedded_artifact()
    if running_artifact and destination.resolve() == running_artifact.resolve():
        return
    if destination.exists() and source.resolve() == destination.resolve():
        return
    if destination.exists():
        source_metadata = _read_embedded_artifact_metadata(source)
        if source_metadata and _embedded_artifact_matches_identity(destination, source_metadata):
            return
        if hash_file(source) == hash_file(destination):
            return
        try:
            if source.samefile(destination):
                return
        except FileNotFoundError:
            pass
    shutil.copy2(source, destination)


def _build_embedded_artifact() -> Path:
    global _EMBEDDED_ARTIFACT_CACHE, _EMBEDDED_ARTIFACT_CACHE_KEY
    running_artifact = _running_embedded_artifact()
    if running_artifact:
        artifact_hash = hash_file(running_artifact)[:12]
        cache_key = f"running:{artifact_hash}"
        if _EMBEDDED_ARTIFACT_CACHE_KEY == cache_key and _EMBEDDED_ARTIFACT_CACHE and _EMBEDDED_ARTIFACT_CACHE.exists():
            return _EMBEDDED_ARTIFACT_CACHE
        cache_dir = Path(tempfile.gettempdir()) / f"agent-flow-{__version__}-{artifact_hash}"
        cache_dir.mkdir(parents=True, exist_ok=True)
        target = cache_dir / EMBEDDED_ARTIFACT_NAME
        if target.exists() and hash_file(target) == hash_file(running_artifact):
            _EMBEDDED_ARTIFACT_CACHE = target
            _EMBEDDED_ARTIFACT_CACHE_KEY = cache_key
            return target
        shutil.copy2(running_artifact, target)
        _EMBEDDED_ARTIFACT_CACHE = target
        _EMBEDDED_ARTIFACT_CACHE_KEY = cache_key
        return target

    identity = _embedded_artifact_identity()
    identity_hash = _identity_hash(identity)[:12]
    cache_key = f"source:{identity_hash}"
    if _EMBEDDED_ARTIFACT_CACHE_KEY == cache_key and _EMBEDDED_ARTIFACT_CACHE and _EMBEDDED_ARTIFACT_CACHE.exists():
        return _EMBEDDED_ARTIFACT_CACHE
    cache_dir = Path(tempfile.gettempdir()) / f"agent-flow-{__version__}-{identity_hash}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / EMBEDDED_ARTIFACT_NAME
    if target.exists() and _embedded_artifact_matches_identity(target, identity):
        _EMBEDDED_ARTIFACT_CACHE = target
        _EMBEDDED_ARTIFACT_CACHE_KEY = cache_key
        return target
    with tempfile.TemporaryDirectory(prefix="agent-flow-zipapp-") as tmp:
        staging = Path(tmp) / "app"
        staging.mkdir()
        _copy_import_package("agent_flow", staging)
        metadata_path = staging / EMBEDDED_METADATA_NAME
        metadata_path.write_text(json.dumps(identity, indent=2, sort_keys=True) + "\n")
        for package in EMBEDDED_DEPENDENCY_PACKAGES:
            _copy_import_package(package, staging)
        (staging / "__main__.py").write_text(EMBEDDED_MAIN)
        built = Path(tmp) / EMBEDDED_ARTIFACT_NAME
        zipapp.create_archive(staging, built, interpreter="/usr/bin/env python3")
        shutil.copy2(built, target)
    _EMBEDDED_ARTIFACT_CACHE = target
    _EMBEDDED_ARTIFACT_CACHE_KEY = cache_key
    return target


def _running_embedded_artifact() -> Path | None:
    file_path = str(Path(__file__))
    marker = f"{EMBEDDED_ARTIFACT_NAME}/"
    if marker not in file_path:
        return None
    archive = Path(file_path.split(marker, 1)[0] + EMBEDDED_ARTIFACT_NAME)
    return archive if archive.exists() else None


def _embedded_source_hash() -> str:
    package_root = Path(__file__).parent
    digest = hashlib.sha256()
    for path in sorted(path for pattern in ("*.py", "*.j2") for path in package_root.rglob(pattern)):
        digest.update(str(path.relative_to(package_root)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def _embedded_artifact_identity() -> dict[str, Any]:
    source_hash = _embedded_source_hash()
    dependency_hash = _embedded_dependency_hash()
    payload_hash = _embedded_payload_hash()
    identity = {
        "schema": 1,
        "package": "agent-flow",
        "version": __version__,
        "source_hash": source_hash,
        "bundled_dependency_hash": dependency_hash,
        "artifact_payload_hash": payload_hash,
        "git_commit": _git_commit_identity(Path(__file__).parent),
    }
    identity["embedded_input_hash"] = _identity_hash(
        {
            "source_hash": source_hash,
            "bundled_dependency_hash": dependency_hash,
        }
    )
    return identity


def _embedded_payload_hash() -> str:
    digest = hashlib.sha256()
    digest.update(b"__main__.py")
    digest.update(EMBEDDED_MAIN.encode())
    for package in ("agent_flow", *EMBEDDED_DEPENDENCY_PACKAGES):
        _update_import_package_payload_hash(package, digest)
    return digest.hexdigest()[:12]


def _embedded_dependency_hash() -> str:
    digest = hashlib.sha256()
    for package in EMBEDDED_DEPENDENCY_PACKAGES:
        _update_import_package_hash(package, digest)
    return digest.hexdigest()[:12]


def _update_import_package_hash(package: str, digest: Any) -> None:
    spec = importlib.util.find_spec(package)
    if spec is None:
        raise RuntimeError(f"cannot build embedded CLI: required package is unavailable: {package}")
    digest.update(package.encode())
    if spec.submodule_search_locations:
        source = Path(next(iter(spec.submodule_search_locations)))
        for path in sorted(source.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            digest.update(str(Path(package) / path.relative_to(source)).encode())
            digest.update(path.read_bytes())
        return
    if not spec.origin:
        raise RuntimeError(f"cannot build embedded CLI: cannot locate package: {package}")
    source_file = Path(spec.origin)
    digest.update(str(Path(package) / source_file.name).encode())
    digest.update(source_file.read_bytes())


def _update_import_package_payload_hash(package: str, digest: Any) -> None:
    spec = importlib.util.find_spec(package)
    if spec is None:
        raise RuntimeError(f"cannot build embedded CLI: required package is unavailable: {package}")
    if spec.submodule_search_locations:
        source = Path(next(iter(spec.submodule_search_locations)))
        for path in sorted(source.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            digest.update(str(Path(package) / path.relative_to(source)).encode())
            digest.update(path.read_bytes())
        return
    if not spec.origin:
        raise RuntimeError(f"cannot build embedded CLI: cannot locate package: {package}")
    source_file = Path(spec.origin)
    digest.update(source_file.name.encode())
    digest.update(source_file.read_bytes())


def _identity_hash(identity: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _read_embedded_artifact_metadata(artifact: Path) -> dict[str, Any] | None:
    try:
        with zipfile.ZipFile(artifact) as archive:
            data = json.loads(archive.read(EMBEDDED_METADATA_NAME).decode())
    except (OSError, KeyError, json.JSONDecodeError, zipfile.BadZipFile):
        return None
    return data if isinstance(data, dict) else None


def _embedded_artifact_matches_identity(artifact: Path, identity: dict[str, Any]) -> bool:
    if _read_embedded_artifact_metadata(artifact) != identity:
        return False
    payload_hash = identity.get("artifact_payload_hash")
    return isinstance(payload_hash, str) and _zipapp_payload_hash(artifact) == payload_hash


def _zipapp_payload_hash(artifact: Path) -> str | None:
    try:
        with zipfile.ZipFile(artifact) as archive:
            names = sorted(
                name for name in archive.namelist() if not name.endswith("/") and name != EMBEDDED_METADATA_NAME
            )
            digest = hashlib.sha256()
            for name in names:
                digest.update(name.encode())
                digest.update(archive.read(name))
    except (OSError, zipfile.BadZipFile, KeyError):
        return None
    return digest.hexdigest()[:12]


def _git_commit_identity(package_root: Path) -> str | None:
    package_root = package_root.resolve()
    for candidate in (package_root, *package_root.parents):
        if not (candidate / ".git").exists():
            continue
        if not _is_agent_flow_source_checkout(candidate, package_root):
            continue
        try:
            result = subprocess.run(
                ["git", "-C", str(candidate), "rev-parse", "HEAD"],
                capture_output=True,
                check=False,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            break
        commit = result.stdout.strip()
        if result.returncode == 0 and commit:
            return commit
        break
    return _direct_url_commit_identity("agent-flow")


def _is_agent_flow_source_checkout(candidate: Path, package_root: Path) -> bool:
    try:
        return (candidate / "agent_flow").resolve() == package_root
    except OSError:
        return False


def _direct_url_commit_identity(distribution_name: str) -> str | None:
    try:
        distribution = importlib.metadata.distribution(distribution_name)
        text = distribution.read_text("direct_url.json")
    except (importlib.metadata.PackageNotFoundError, OSError):
        return None
    if not text:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    vcs_info = data.get("vcs_info")
    if not isinstance(vcs_info, dict) or vcs_info.get("vcs") != "git":
        return None
    commit = vcs_info.get("commit_id")
    return commit if isinstance(commit, str) and commit else None


def _copy_import_package(package: str, destination_root: Path) -> None:
    spec = importlib.util.find_spec(package)
    if spec is None:
        raise RuntimeError(f"cannot build embedded CLI: required package is unavailable: {package}")
    if spec.submodule_search_locations:
        source = Path(next(iter(spec.submodule_search_locations)))
        destination = destination_root / package
        shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        return
    if not spec.origin:
        raise RuntimeError(f"cannot build embedded CLI: cannot locate package: {package}")
    shutil.copy2(spec.origin, destination_root / Path(spec.origin).name)


def ensure_current_gitignored(config: ProjectConfig) -> None:
    """Ensure the current workspace is ignored by Git."""

    gitignore = config.paths.root / ".gitignore"
    ignore_value = str(config.paths.current.relative_to(config.paths.root)).rstrip("/") + "/"
    if gitignore.exists():
        lines = gitignore.read_text().splitlines()
    else:
        lines = []
    if ignore_value not in lines:
        lines.append(ignore_value)
        gitignore.write_text("\n".join(lines).rstrip() + "\n")


def current_is_gitignored(config: ProjectConfig) -> bool:
    """Check whether the current workspace is listed in .gitignore."""

    gitignore = config.paths.root / ".gitignore"
    if not gitignore.exists():
        return False
    ignore_value = str(config.paths.current.relative_to(config.paths.root)).rstrip("/") + "/"
    return ignore_value in gitignore.read_text().splitlines()


def uninstall_local(config: ProjectConfig, *, git_adapter: GitRepositoryAdapter | None = None) -> dict[str, Any]:
    """Remove regenerable local-mode assets while preserving workflow data and template overrides."""

    if config.installation_mode != "local":
        raise RuntimeError("uninstall is only supported for installations recorded with installation.mode = local")
    _validate_local_installation_config(config)
    git = git_adapter or SubprocessGitAdapter(config.paths.root)
    git.ensure_worktree()
    tracked_state_before = git.tracked_state()
    _assert_local_targets_untracked(config, git)
    exclude_path = git.exclude_path()
    exclude_text = exclude_path.read_text() if exclude_path.exists() else ""
    updated_exclude = _updated_local_exclude_text(exclude_text, (), remove=True)

    removed: list[str] = []
    generated_files = [
        config.paths.agent_flow_dir / EMBEDDED_ARTIFACT_NAME,
        config.paths.agent_flow_dir / LOCAL_CLI_NAME,
        config.paths.agent_flow_dir / LOCAL_SYNC_METADATA_NAME,
        config.paths.config,
    ]
    generated_files.extend(_verified_local_generated_files_for_removal(config, git))
    for path in generated_files:
        if path.is_file():
            path.unlink()
            removed.append(_relative_path(config, path))

    for directory in (
        config.paths.prompts,
        config.paths.agent_flow_dir,
    ):
        _remove_empty_parents(directory, stop=config.paths.root)
    _write_text_atomically_if_changed(exclude_path, updated_exclude)

    if git.tracked_state() != tracked_state_before:
        raise RuntimeError("local uninstall changed tracked working-tree or index state")
    return {
        "installation_mode": "local",
        "removed": removed,
        "preserved": [
            _relative_path(config, config.paths.briefs.parent),
            _relative_path(config, config.paths.templates),
        ],
        "tracked_state_unchanged": True,
    }


def _validate_local_installation_config(config: ProjectConfig) -> None:
    raw_instructions = config.raw.get("instructions", {})
    raw_integration = config.raw.get("integration", {})
    raw_git = config.raw.get("git", {})
    raw_workflow = config.raw.get("workflow", {})
    raw_templates = config.raw.get("templates", {})
    if not all(
        isinstance(table, dict) for table in (raw_instructions, raw_integration, raw_git, raw_workflow, raw_templates)
    ):
        raise RuntimeError(
            "local installation instructions, integration, git, workflow, and templates values must be TOML tables"
        )
    for key in ("agents_md_source_path", "agents_md_path", "implementation_prompt_path"):
        value = raw_instructions.get(key)
        if value is not None and not isinstance(value, str):
            raise RuntimeError(f"instructions.{key} must be a project-relative path string")
    local_path_values = {
        "workflow.briefs_dir": raw_workflow.get("briefs_dir", "changes/briefs"),
        "workflow.current_dir": raw_workflow.get("current_dir", "changes/current"),
        "workflow.done_dir": raw_workflow.get("done_dir", "changes/done"),
        "templates.rendered_prompts_dir": raw_templates.get("rendered_prompts_dir", "prompts"),
        "instructions.agents_md_source_path": raw_instructions.get("agents_md_source_path", "AGENTS.md"),
        "instructions.agents_md_path": raw_instructions.get("agents_md_path", "AGENTS.md"),
        "instructions.implementation_prompt_path": raw_instructions.get(
            "implementation_prompt_path", "prompts/agent-flow-implement.md"
        ),
    }
    for dotted_path, value in local_path_values.items():
        if not isinstance(value, str) or not value.strip() or Path(value).is_absolute() or ".." in Path(value).parts:
            raise RuntimeError(f"{dotted_path} must be a non-empty project-relative path that does not contain '..'")
    requirements = {
        "instructions.update_agents_md = true": raw_instructions.get("update_agents_md", True) is True,
        "instructions.agents_md_mode = generated_override": raw_instructions.get("agents_md_mode", "managed_block")
        == "generated_override",
        "integration.update_pyproject = false": raw_integration.get("update_pyproject", True) is False,
        "integration.manage_gitignore = false": raw_integration.get("manage_gitignore", True) is False,
        "integration.require_generated_files_ignored = true": raw_integration.get(
            "require_generated_files_ignored", False
        )
        is True,
        "git.enabled = false": raw_git.get("enabled", True) is False,
    }
    invalid = [requirement for requirement, valid in requirements.items() if not valid]
    if invalid:
        raise RuntimeError(f"invalid local installation configuration: {', '.join(invalid)}")

    root = config.paths.root.resolve()
    paths = [
        config.paths.agent_flow_dir,
        config.paths.config,
        config.paths.templates,
        config.paths.prompts,
        config.paths.briefs,
        config.paths.current,
        config.paths.done,
        config.paths.agents_md,
        root / config.agents_md_source_path,
    ]
    for path in paths:
        try:
            path.resolve().relative_to(root)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"local installation path escapes the worktree: {path}") from exc
    if (root / config.agents_md_source_path).resolve() == config.paths.agents_md.resolve():
        raise RuntimeError("instruction source and generated output paths must differ")


def _local_directory_scopes(config: ProjectConfig) -> tuple[str, ...]:
    paths = (
        config.paths.agent_flow_dir,
        config.paths.briefs,
        config.paths.current,
        config.paths.done,
    )
    return tuple(dict.fromkeys(_relative_path(config, path).rstrip("/") for path in paths))


def _local_exact_targets(config: ProjectConfig) -> tuple[str, ...]:
    paths = (
        config.paths.config,
        config.paths.agents_md,
        *[config.paths.prompts / f"agent-flow-{name}.md" for name in PROMPT_NAMES],
    )
    return tuple(dict.fromkeys(_relative_path(config, path) for path in paths))


def _assert_local_targets_untracked(config: ProjectConfig, git: GitRepositoryAdapter) -> None:
    tracked = git.tracked_paths()
    exact = set(_local_exact_targets(config))
    directories = _local_directory_scopes(config)
    conflicts = sorted(
        path
        for path in tracked
        if path in exact or any(path == directory or path.startswith(f"{directory}/") for directory in directories)
    )
    if conflicts:
        joined = ", ".join(conflicts)
        raise RuntimeError(
            f"local generated targets are tracked: {joined}; back up local workflow data and remove these paths "
            "from tracking in a separate cleanup commit before retrying"
        )


def _local_ignore_probe_paths(config: ProjectConfig) -> tuple[str, ...]:
    paths = [
        *_local_exact_targets(config),
        *[f"{directory}/.agent-flow-ignore-probe" for directory in _local_directory_scopes(config)],
    ]
    return tuple(dict.fromkeys(paths))


def _assert_local_targets_ignored(config: ProjectConfig, git: GitRepositoryAdapter) -> None:
    if not config.require_generated_files_ignored:
        return
    missing = [path for path in _local_ignore_probe_paths(config) if not git.is_ignored(path)]
    if missing:
        raise RuntimeError(
            "local generated targets are not effectively ignored: "
            + ", ".join(missing)
            + "; add effective per-clone exclude rules and retry"
        )


def _local_exclude_patterns(config: ProjectConfig) -> tuple[str, ...]:
    patterns = [
        "/.agent-flow/",
        "/agent-flow.config",
        f"/{_relative_path(config, config.paths.prompts).rstrip('/')}/agent-flow-*.md",
    ]
    workflow_paths = {
        _relative_path(config, config.paths.briefs).rstrip("/"),
        _relative_path(config, config.paths.current).rstrip("/"),
        _relative_path(config, config.paths.done).rstrip("/"),
    }
    if workflow_paths == {"changes/briefs", "changes/current", "changes/done"}:
        patterns.append("/changes/")
    else:
        patterns.extend(f"/{path}/" for path in sorted(workflow_paths))
    patterns.extend(
        [
            f"/{_relative_path(config, config.paths.agents_md)}",
        ]
    )
    return tuple(dict.fromkeys(patterns))


def _reconcile_local_exclude(config: ProjectConfig, git: GitRepositoryAdapter) -> None:
    exclude_path = git.exclude_path()
    text = exclude_path.read_text() if exclude_path.exists() else ""
    updated = _updated_local_exclude_text(text, _local_exclude_patterns(config))
    _remove_obsolete_local_generated_files(config, git)
    _write_text_atomically_if_changed(exclude_path, updated)


def _updated_local_exclude_text(text: str, patterns: tuple[str, ...], *, remove: bool = False) -> str:
    start_count = text.count(LOCAL_EXCLUDE_START)
    end_count = text.count(LOCAL_EXCLUDE_END)
    if start_count != end_count or start_count > 1:
        raise RuntimeError("Git exclude file contains malformed or duplicate agent-flow ownership markers")
    block = "\n".join((LOCAL_EXCLUDE_START, *patterns, LOCAL_EXCLUDE_END))
    if start_count:
        before, rest = text.split(LOCAL_EXCLUDE_START, 1)
        _, after = rest.split(LOCAL_EXCLUDE_END, 1)
        pieces = [piece.rstrip() for piece in (before, after) if piece.strip()]
        if remove:
            return ("\n\n".join(pieces).rstrip() + "\n") if pieces else ""
        prefix = f"{before.rstrip()}\n\n" if before.strip() else ""
        suffix = f"\n\n{after.lstrip()}" if after.strip() else "\n"
        return f"{prefix}{block}{suffix}"
    if remove:
        return text
    prefix = f"{text.rstrip()}\n\n" if text.strip() else ""
    return f"{prefix}{block}\n"


def _write_local_sync_metadata(
    config: ProjectConfig,
    tracked_state_unchanged: bool,
    *,
    preserve_previous: bool = False,
) -> None:
    path = config.paths.agent_flow_dir / LOCAL_SYNC_METADATA_NAME
    generated_files = _read_local_generated_file_records(config) if preserve_previous else {}
    generated_files.update(_current_local_generated_file_records(config))
    data = {
        "generated_files": [
            {"path": relative, "sha256": digest} for relative, digest in sorted(generated_files.items())
        ],
        "installation_mode": "local",
        "tracked_state_unchanged": tracked_state_unchanged,
    }
    _write_text_atomically_if_changed(path, json.dumps(data, indent=2, sort_keys=True) + "\n")


def _current_local_generated_files(config: ProjectConfig) -> tuple[Path, ...]:
    return (
        *[config.paths.prompts / f"agent-flow-{name}.md" for name in PROMPT_NAMES],
        config.paths.agents_md,
    )


def _current_local_generated_file_records(config: ProjectConfig) -> dict[str, str]:
    return {
        _relative_path(config, path): hash_file(path)
        for path in _current_local_generated_files(config)
        if path.is_file()
    }


def _read_local_generated_file_records(config: ProjectConfig) -> dict[str, str]:
    metadata_path = config.paths.agent_flow_dir / LOCAL_SYNC_METADATA_NAME
    if not metadata_path.exists():
        return {}
    try:
        data = json.loads(metadata_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"local generated-file ownership metadata is invalid: {metadata_path}") from exc
    raw_records = data.get("generated_files", []) if isinstance(data, dict) else []
    if not isinstance(raw_records, list):
        raise RuntimeError(f"local generated-file ownership metadata is invalid: {metadata_path}")

    records: dict[str, str] = {}
    root = config.paths.root.resolve()
    for record in raw_records:
        if not isinstance(record, dict):
            raise RuntimeError(f"local generated-file ownership metadata is invalid: {metadata_path}")
        relative = record.get("path")
        digest = record.get("sha256")
        if (
            not isinstance(relative, str)
            or not relative
            or Path(relative).is_absolute()
            or ".." in Path(relative).parts
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise RuntimeError(f"local generated-file ownership metadata is invalid: {metadata_path}")
        try:
            (root / relative).resolve().relative_to(root)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"local generated-file ownership metadata is invalid: {metadata_path}") from exc
        if relative in records and records[relative] != digest:
            raise RuntimeError(f"local generated-file ownership metadata is ambiguous for {relative}")
        records[relative] = digest
    return records


def _verified_recorded_generated_files(
    config: ProjectConfig,
    git: GitRepositoryAdapter,
    records: dict[str, str],
) -> list[Path]:
    tracked = set(git.tracked_paths())
    conflicts = sorted(relative for relative in records if relative in tracked)
    if conflicts:
        raise RuntimeError(
            "local generated targets are tracked: "
            + ", ".join(conflicts)
            + "; back up local workflow data and remove these paths from tracking in a separate cleanup commit "
            "before retrying"
        )

    verified: list[Path] = []
    for relative, expected_digest in records.items():
        path = config.paths.root / relative
        if not path.exists():
            continue
        if not path.is_file() or hash_file(path) != expected_digest:
            raise RuntimeError(
                f"local generated-file ownership is ambiguous for {relative}; preserve or remove it manually "
                "before retrying"
            )
        verified.append(path)
    return verified


def _remove_obsolete_local_generated_files(config: ProjectConfig, git: GitRepositoryAdapter) -> None:
    current = {_relative_path(config, path) for path in _current_local_generated_files(config)}
    previous = _read_local_generated_file_records(config)
    obsolete = {relative: digest for relative, digest in previous.items() if relative not in current}
    for path in _verified_recorded_generated_files(config, git, obsolete):
        path.unlink()


def _verified_local_generated_files_for_removal(
    config: ProjectConfig,
    git: GitRepositoryAdapter,
) -> list[Path]:
    records = _read_local_generated_file_records(config)
    current = {_relative_path(config, path) for path in _current_local_generated_files(config)}
    unrecorded = sorted(
        relative for relative in current if (config.paths.root / relative).exists() and relative not in records
    )
    if unrecorded:
        raise RuntimeError(
            "local generated-file ownership is ambiguous for "
            + ", ".join(unrecorded)
            + "; run sync or preserve/remove these files manually before retrying"
        )
    return _verified_recorded_generated_files(config, git, records)


def _last_sync_tracked_state_unchanged(config: ProjectConfig) -> bool | None:
    path = config.paths.agent_flow_dir / LOCAL_SYNC_METADATA_NAME
    if config.installation_mode != "local" or not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    value = data.get("tracked_state_unchanged") if isinstance(data, dict) else None
    return value if isinstance(value, bool) else None


def _agents_override_status(config: ProjectConfig, git: GitRepositoryAdapter) -> dict[str, Any]:
    source = config.paths.root / config.agents_md_source_path
    output = config.paths.agents_md
    try:
        relative_source = _relative_path(config, source)
        relative_output = _relative_path(config, output)
    except (OSError, ValueError):
        return _unavailable_agents_override_status(config)
    fresh = False
    if output.exists():
        try:
            if config.agents_md_mode == "generated_override":
                fresh = output.read_text() == _expected_agents_override(config)
            else:
                fresh = _agents_md_managed_block(config) in output.read_text()
        except (OSError, RuntimeError):
            fresh = False
    try:
        tracked = relative_output in git.tracked_paths()
    except RuntimeError:
        tracked = False
    try:
        ignored = git.is_ignored(relative_output)
    except RuntimeError:
        ignored = False
    return {
        "source": relative_source,
        "output": relative_output,
        "source_exists": source.exists(),
        "fresh": fresh,
        "ignored": ignored,
        "tracked": tracked,
    }


def _unavailable_agents_override_status(config: ProjectConfig) -> dict[str, Any]:
    instructions = config.raw.get("instructions", {})
    configured_output = (
        instructions.get("agents_md_path", "AGENTS.md")
        if isinstance(instructions, dict)
        else str(config.paths.agents_md)
    )
    return {
        "source": config.agents_md_source_path,
        "output": str(configured_output),
        "source_exists": False,
        "fresh": False,
        "ignored": False,
        "tracked": False,
    }


def _repository_clean(git: GitRepositoryAdapter) -> bool:
    try:
        return git.repository_clean()
    except RuntimeError:
        return False


def _relative_path(config: ProjectConfig, path: Path) -> str:
    return path.resolve().relative_to(config.paths.root.resolve()).as_posix()


def _remove_empty_parents(path: Path, *, stop: Path) -> None:
    current_path = path
    while current_path != stop:
        try:
            current_path.rmdir()
        except OSError:
            return
        current_path = current_path.parent


def update_agents_md_instruction(config: ProjectConfig) -> None:
    """Idempotently add or update the AGENTS.md workflow nudge."""

    if config.agents_md_mode == "generated_override":
        _write_generated_agents_override(config)
        return
    path = config.paths.agents_md
    text = path.read_text().rstrip() if path.exists() else ""
    block = _agents_md_managed_block(config)
    if AGENTS_SNIPPET_START in text and AGENTS_SNIPPET_END in text:
        _write_text_if_changed(path, _replace_marked_agents_block(text, block))
        return

    if AGENTS_SNIPPET_HEADING not in text:
        prefix = f"{text.rstrip()}\n\n" if text.strip() else ""
        _write_text_if_changed(path, f"{prefix}{block}\n")
        return

    _write_text_if_changed(path, _replace_legacy_agents_section(text, block))


def _agents_md_managed_block(config: ProjectConfig) -> str:
    implementation_bullet = (
        "- Before making implementation changes, checking PR state, addressing PR comments, or running PR checks, "
        f"read and follow `{config.implementation_prompt_path}`."
    )
    return "\n".join(
        [
            AGENTS_SNIPPET_START,
            AGENTS_SNIPPET_HEADING,
            "",
            AGENTS_SNIPPET_MANAGED_NOTE,
            "",
            implementation_bullet,
            AGENTS_SNIPPET_CONFIG_BULLET,
            AGENTS_SNIPPET_END,
        ]
    )


def _write_generated_agents_override(config: ProjectConfig) -> None:
    expected = _expected_agents_override(config)
    _write_text_atomically_if_changed(config.paths.agents_md, expected)


def _expected_agents_override(config: ProjectConfig) -> str:
    source = config.paths.root / config.agents_md_source_path
    if source.resolve() == config.paths.agents_md.resolve():
        raise RuntimeError("instruction source and generated output paths must differ")
    try:
        source_text = source.read_text() if source.exists() else ""
    except OSError as exc:
        raise RuntimeError(f"cannot read instruction source {source}: {exc}") from exc
    cleaned = _remove_agents_managed_block(source_text)
    prefix = f"{cleaned.rstrip()}\n\n" if cleaned.strip() else ""
    return f"{prefix}{_agents_md_managed_block(config)}\n"


def _remove_agents_managed_block(text: str) -> str:
    start_count = text.count(AGENTS_SNIPPET_START)
    end_count = text.count(AGENTS_SNIPPET_END)
    if start_count != end_count or start_count > 1:
        raise RuntimeError("instruction source contains malformed or duplicate agent-flow markers")
    if start_count == 0:
        return text
    before, rest = text.split(AGENTS_SNIPPET_START, 1)
    _, after = rest.split(AGENTS_SNIPPET_END, 1)
    parts = [part for part in (before.rstrip(), after.lstrip()) if part.strip()]
    return "\n\n".join(parts)


def _replace_marked_agents_block(text: str, block: str) -> str:
    before, rest = text.split(AGENTS_SNIPPET_START, 1)
    _, after = rest.split(AGENTS_SNIPPET_END, 1)
    prefix = f"{before.rstrip()}\n\n" if before.strip() else ""
    return f"{prefix}{block}{after.rstrip()}\n"


def _replace_legacy_agents_section(text: str, block: str) -> str:
    lines = text.rstrip().splitlines()
    output: list[str] = []
    in_section = False
    for line in lines:
        if line.startswith("## ") and line == AGENTS_SNIPPET_HEADING:
            in_section = True
            output.extend(block.splitlines())
            continue
        if in_section and line.startswith("## "):
            in_section = False
        if in_section:
            continue
        output.append(line)
    return "\n".join(output).rstrip() + "\n"


def hash_file(path: Path) -> str:
    """Hash file contents for freshness checks."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prune_default_template_copies(template_dir: Path, *, previous_artifact: Path | None = None) -> None:
    if not template_dir.exists():
        return
    for path in template_dir.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(template_dir)
        data = path.read_bytes()
        if (
            package_template_bytes(str(relative)) == data
            or _embedded_template_bytes(previous_artifact, relative) == data
        ):
            path.unlink()
    for path in sorted((path for path in template_dir.rglob("*") if path.is_dir()), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass
    try:
        template_dir.rmdir()
    except OSError:
        pass


def _embedded_template_bytes(artifact: Path | None, relative: Path) -> bytes | None:
    if artifact is None or not artifact.exists():
        return None
    archive_name = str(Path("agent_flow/assets/templates") / relative)
    try:
        with zipfile.ZipFile(artifact) as archive:
            return archive.read(archive_name)
    except (KeyError, FileNotFoundError, zipfile.BadZipFile):
        return None


def _write_text_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() == text:
        return False
    path.write_text(text)
    return True


def _write_text_atomically_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() == text:
        return False
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(text)
        os.replace(temporary_path, path)
    finally:
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass
    return True


def _write_bytes_if_changed(path: Path, data: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == data:
        return False
    path.write_bytes(data)
    return True


def _prompt_context(config: ProjectConfig, mode: str) -> dict[str, Any]:
    effective_config = merge_default_config(default_config_dict(config.name, config.flavor), config.raw)
    return {
        "project_name": config.name,
        "project_flavor": config.flavor,
        "mode": mode,
        "paths": paths_dict(config),
        "surfaces": surface_rows(config.enabled_surfaces),
        "brief_review": effective_config.get("brief_review", {}),
        "canonical_docs": effective_config.get("canonical_docs", {}),
        "test_review": effective_config.get("test_review", {}),
        "review": effective_config.get("review", {}),
        "quality_gate": effective_config.get("quality_gate", {}),
        "workflow": effective_config.get("workflow", {}),
        "config": config,
    }


def _raise_for_prompt_config_validation(result: ValidationResult) -> None:
    if result.ok:
        return
    raise RuntimeError(f"prompt config validation failed: {json.dumps(result.to_dict())}")


def _ensure_workbook(config: ProjectConfig) -> Path:
    workbook = config.paths.current / "WORKBOOK.md"
    if workbook.exists():
        return workbook
    text = render_optional_template(
        config.paths.templates,
        "briefs/workbook.md.j2",
        {"config": config, "agent_flow_cli_version": __version__},
    )
    if text is None:
        text = (
            f'---\nagent_flow_cli_version: "{__version__}"\n---\n'
            "# Workbook\n\n## Current understanding\n\n## Decisions\n\n## Files and areas inspected\n\n"
            "## Implementation log\n\n## Verification\n\n## Follow-ups\n\n## Workflow learnings\n"
        )
    config.paths.current.mkdir(parents=True, exist_ok=True)
    workbook.write_text(text)
    return workbook


def _write_summary(config: ProjectConfig, archive_dir: Path, brief: Any) -> None:
    text = render_optional_template(config.paths.templates, "briefs/summary.md.j2", {"config": config, "brief": brief})
    if text is None:
        text = f"# Summary\n\nArchived change `{brief.id}`.\n"
    (archive_dir / "SUMMARY.md").write_text(text)


def _archive_optional_files(config: ProjectConfig, archive_dir: Path) -> None:
    for pattern in config.archive_include_if_exists:
        source = config.paths.current / pattern
        if source.exists() and source.is_file():
            shutil.copy2(source, archive_dir / source.name)

    if config.paths.artifacts_registry.exists():
        shutil.copy2(config.paths.artifacts_registry, archive_dir / config.paths.artifacts_registry.name)

    artifacts_dir = config.paths.current / "artifacts"
    if artifacts_dir.exists():
        shutil.copytree(artifacts_dir, archive_dir / "artifacts")

    if config.paths.gate_dir.exists():
        shutil.copytree(config.paths.gate_dir, archive_dir / "gates")


def _gate_record_path(config: ProjectConfig, gate_name: str) -> Path:
    safe_name = gate_name.replace("/", "-")
    return config.paths.gate_dir / f"{safe_name}.json"


def _matches_any(path: Path, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(str(path), pattern) for pattern in patterns)
