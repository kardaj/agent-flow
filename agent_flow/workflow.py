"""Workflow operations for agent-flow."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_flow import __version__
from agent_flow.adapters import PROVIDERS, codex_review_args, resolve_provider
from agent_flow.adapters.agent_cli import reject_review_arguments, resolve_executable
from agent_flow.adapters.git import GitWorkspaceError, SubprocessGitAdapter
from agent_flow.brief import (
    create_brief,
    format_brief,
    parse_visual_moments,
    read_brief,
    resolve_brief_path,
    validate_brief,
    write_brief,
)
from agent_flow.components import canonical_groups, checklist_area_prefix, checklists, component_rows
from agent_flow.config import (
    CONFIG_FILE_NAME,
    initial_config_text,
    load_config,
    retired_setting_warnings,
    sync_model_defaults,
    validate_test_review,
)
from agent_flow.defaults import ALIGNMENT_REVIEW, ALIGNMENT_REVIEW_ROLES, codex_task_selection
from agent_flow.executions import (
    brief_changed,
    checked_source,
    execution_record,
    require_execution_branch,
    require_implementation_execution,
    start_execution,
    update_execution,
)
from agent_flow.flavors import RETIRED_SURFACE_IDS, surface_rows
from agent_flow.gate_records import (
    LocalGateFiles,
    MigrationReport,
    gate_record_lock,
    migrate_gate_records,
    normalized_files,
    parse_gate_record,
    warn_partial_migration,
    write_gate_record,
)
from agent_flow.models import (
    GateName,
    GateState,
    ProjectConfig,
    ValidationMessage,
    ValidationResult,
)
from agent_flow.storage import agent_command, check_write_paths, cli_command, explain
from agent_flow.templates import (
    Renderer,
    render_optional_template,
    render_template,
)

PROMPT_NAMES = (
    "clarify",
    "review-brief",
    "implement",
    "judgement",
    "review",
    "alignment-review",
    "testing-review",
    "architecture-review",
    "design-review",
    "review-docs",
    "behaviors",
    "review-behaviors",
    "configure",
    "init-config",
)
WORKBOOK_SECTIONS: dict[str, tuple[str, ...]] = {
    "implementation": (
        "What Changed",
        "Canonical And Brief Alignment",
        "Tests And Verification",
        "Surprises And Struggles",
        "Workflow Learnings",
        "Follow-Ups",
    ),
    "review": ("Review", "Findings", "Scope Notes"),
    "review-resolution": ("Dispositions", "Changes", "Verification"),
    "pr-comment": ("Comments And Dispositions", "Changes", "Verification"),
}
STRUCTURED_WORKBOOK_MARKER = "<!-- agent-flow:structured-entry -->"
AGENTS_SNIPPET_START = "<!-- agent-flow:start -->"
AGENTS_SNIPPET_END = "<!-- agent-flow:end -->"


def init_project(
    root: Path,
    *,
    name: str | None = None,
    flavor: str = "python-lib",
    update_agents_md: bool = True,
) -> ProjectConfig:
    """Write config and workflow directories; legacy update_agents_md is ignored."""

    root = root.resolve()
    config_path = root / CONFIG_FILE_NAME
    if config_path.exists():
        raise FileExistsError(f"{CONFIG_FILE_NAME} already exists: {config_path}")
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(initial_config_text(name or root.name, flavor))
    config = _sync_project_config(root)
    _refresh_workflow_directories(config)
    return config


@dataclass
class SyncReport:
    """Prospective or applied maintenance, separate from the configuration return API."""

    changes: list[str] = field(default_factory=list)
    gates: MigrationReport | None = None


def sync_project(root: Path, *, dry_run: bool = False, report: SyncReport | None = None) -> ProjectConfig:
    """Refresh defaults and workflow directories, removing retired installation files."""

    supplied_report = report is not None
    report = report if report is not None else SyncReport()
    config = _sync_project_config(root, dry_run=dry_run, changes=report.changes)
    report.gates = migrate_gate_records(config.paths, dry_run=dry_run)
    if config.paths.mode != "stealth":
        _remove_retired_installation(config, dry_run=dry_run, changes=report.changes)
        _refresh_workflow_directories(config, dry_run=dry_run, changes=report.changes)
    if not supplied_report:
        warn_partial_migration(report.gates)
    return config


def _sync_project_config(root: Path, *, dry_run: bool = False, changes: list[str] | None = None) -> ProjectConfig:
    root = root.resolve()
    config = load_config(root)
    if config.workspace:
        raise ValueError("workspace configuration comes from each member; select a member's config with --mode")
    config_path = config.paths.config
    if not config_path.exists():
        raise FileNotFoundError(f"missing {CONFIG_FILE_NAME}: {config_path}; run `agent-flow init` first")
    from agent_flow.config import validate_settings

    _raise_for_config_validation(validate_settings(config, config.flavor))
    if sync_model_defaults(config_path, dry_run=dry_run) and changes is not None:
        changes.append(f"Normalize configuration: {config_path}")
    return load_config(root)


def _refresh_workflow_directories(
    config: ProjectConfig, *, dry_run: bool = False, changes: list[str] | None = None
) -> None:
    for directory in (config.paths.briefs, config.paths.current, config.paths.done, config.paths.gate_dir):
        if not directory.exists() and not directory.is_symlink():
            if changes is not None:
                changes.append(f"Create directory: {directory}")
            if not dry_run:
                directory.mkdir(parents=True, exist_ok=True)
    _migrate_queued_brief_gate(config, dry_run=dry_run, changes=changes)
    if config.integration.manage_gitignore:
        ensure_current_gitignored(config, dry_run=dry_run, changes=changes)


def _remove_retired_installation(
    config: ProjectConfig, *, dry_run: bool = False, changes: list[str] | None = None
) -> None:
    root = config.paths.root
    _remove_retired_assets(config, dry_run=dry_run, changes=changes)
    _remove_retired_skill(config, dry_run=dry_run, changes=changes)
    for path, cleanup in (
        (config.paths.agents_md, _remove_agents_md_instruction),
        (root / "pyproject.toml", _remove_pyproject_metadata),
    ):
        if path.resolve().is_relative_to(root):
            if cleanup(path, dry_run=dry_run) and changes is not None:
                changes.append(f"Remove retired metadata: {path}")


def _remove_retired_assets(config: ProjectConfig, *, dry_run: bool, changes: list[str] | None) -> None:
    root = config.paths.root
    actions = changes if changes is not None else []
    directory = config.paths.agent_flow_dir
    if not directory.is_symlink() and directory.resolve().is_relative_to(root):
        removed = set()
        for name in ("cli.sh", "agent-flow.pyz", "templates"):
            path = directory / name
            if path.is_symlink() or path.is_file():
                removed.add(path)
                if not dry_run:
                    path.unlink()
            elif path.is_dir():
                removed.add(path)
                if not dry_run:
                    shutil.rmtree(path)
            if path in removed:
                actions.append(f"Remove retired installation: {path}")
        if directory.is_dir() and not any(path not in removed for path in directory.iterdir()):
            actions.append(f"Remove empty installation directory: {directory}")
            if not dry_run:
                directory.rmdir()


def _remove_retired_skill(config: ProjectConfig, *, dry_run: bool, changes: list[str] | None) -> None:
    root = config.paths.root
    skill_dir = root / config.adapters.codex.skill_dir
    skill = skill_dir / "SKILL.md"
    if (
        not skill_dir.is_symlink()
        and skill_dir.resolve().is_relative_to(root)
        and (skill.is_file() or skill.is_symlink())
    ):
        if changes is not None:
            changes.append(f"Remove retired skill: {skill}")
        if not dry_run:
            skill.unlink()
        if not any(path != skill for path in skill_dir.iterdir()):
            if changes is not None:
                changes.append(f"Remove empty skill directory: {skill_dir}")
            if not dry_run:
                skill_dir.rmdir()


def _document_context(config: ProjectConfig, mode: str, context: dict[str, Any], objective: str) -> None:
    from agent_flow.documentation import authorities

    if config.workspace and mode == "review":
        context["selected_members"] = {m.member.name for m in config.workspace.members if m.member.role == "changed"}
        return
    if mode in {"alignment-review", "review-docs", "implement"}:
        if config.workspace:
            context["documentation_entries"] = {
                m.member.name: [
                    r
                    for r in authorities(m.config, include_jobs=mode != "review-docs")
                    if not m.owns_workflow_path(r["path"])
                ]
                for m in config.workspace.members
                if m.config
            }
        elif entries := authorities(config, include_jobs=mode != "review-docs"):
            context["documentation_entries"] = entries
        return
    if config.workspace and mode in {"review-brief", "clarify"} and objective:
        from agent_flow.documentation import workspace_objective_entries

        candidates = workspace_objective_entries(config, objective)
        context["documentation_entries"] = candidates
        context["selected_members"] = set(candidates)
        return
    if (
        mode in {"review", "review-brief", "clarify"}
        and not config.workspace
        and (
            config.documentation
            or config.canonical_docs
            or any(component.documentation or component.canonical_docs for component in config.components.values())
        )
    ):
        from agent_flow.documentation import affected, objective_entries

        data = affected(config) if mode == "review" else {}
        if data and len(data["changes"]) > 1:
            context["documentation_paths"] = {key: data[key] for key in ("changes", "change_sets")}
        entries = data.get("entries", []) if data else objective_entries(config, objective)
        context["documentation_entries"] = entries
        if data or objective:
            selected = {(entry["scope"], entry["path"]) for entry in entries if "scope" in entry}
            groups = canonical_groups(config, selected=selected)
            context["canonical_docs"] = {key: {"paths": list(paths)} for key, paths in groups.items() if paths}


_RESET_PENDING = "workspace review receipt reset pending"


def restart_workspace_review(config: ProjectConfig) -> None:
    """Block both the gate and reuse of its receipt before the fallible reset."""
    from agent_flow.storage import write_json

    gate = GateName.IMPLEMENTATION_REVIEW.value
    invalidate_gate(config, gate, _RESET_PENDING)
    receipt = config.paths.gate_dir.parent / "documentation-pass.json"
    check_write_paths(config.paths, receipt)
    write_json(receipt, {"required": True})
    invalidate_gate(config, gate, "workspace review restarted")


def _check_documentation_pass(
    config: ProjectConfig, fingerprint: str, target_hash: str, review_agent_id: str, target: Path
) -> None:
    if config.workspace:
        gate = _gate_record_path(config, GateName.IMPLEMENTATION_REVIEW.value)
        if gate.exists() and parse_gate_record(gate.read_bytes()).get("reason") == _RESET_PENDING:
            raise ValueError("Workspace review receipt reset failed. Retry workspace review.")
    receipt = config.paths.gate_dir.parent / "documentation-pass.json"
    evidence = json.loads(receipt.read_text()) if receipt.exists() else {}
    if config.workspace and (not evidence.get("coordinated") or evidence.get("path") != str(target.resolve())):
        raise ValueError(
            "Missing or stale coordinated implementation and documentation review. Retry workspace review."
        )
    if not evidence.get("required"):
        from agent_flow import completion_review
        from agent_flow.documentation import review_context

        if (
            target.resolve() == (config.paths.current / "CHANGE.md").resolve()
            and completion_review.receipt_path(config).is_file()
        ):
            approved = completion_review.read_receipt(config)
            if approved["reviewer"] != review_agent_id or approved["inputs"] != completion_review.snapshot(
                config, fingerprint, review_agent_id
            ):
                raise ValueError("Missing or stale managed implementation approval. Retry implementation review.")
            return
        if review_context(config):
            raise ValueError("Missing documentation pass. Retry implementation review.")
    else:
        if (
            evidence.get("fingerprint") != fingerprint
            or evidence.get("target") != target_hash
            or evidence.get("reviewer") != review_agent_id
        ):
            raise ValueError("Missing or stale combined verdict. Retry implementation and documentation review.")


def _validate_prompt_mode(config: ProjectConfig, mode: str) -> None:
    if mode not in PROMPT_NAMES:
        raise ValueError(f"unknown prompt {mode!r}; expected one of: {', '.join(PROMPT_NAMES)}")
    if config.workspace and mode in {"behaviors", "review-behaviors", "init-config"}:
        raise ValueError(f"{mode} is repository-scoped; enter a member and select --mode embedded or --mode stealth")


def _judgement_prompt(render: Renderer) -> str:
    guidance = render_optional_template("prompts/judgement.md.j2", {}, render=render)
    if not guidance or "# Engineering Principles" not in guidance:
        raise ValueError("Judgement guidance unavailable. Escalate the question to the operator.")
    return guidance


def render_prompt(
    config: ProjectConfig,
    mode: str,
    *,
    review_provider: str | None = None,
    ad_hoc: bool = False,
    objective: str = "",
    configure_selection: tuple[str, str | None] | None = None,
    managed_author: bool = False,
    feasibility: bool = False,
    verification: bool = False,
    inventory_dir: Path | None = None,
    render: Renderer = render_template,
) -> str:
    """Render one workflow prompt in memory from package templates.

    `ad_hoc` marks an explicit ad hoc objective, which never inherits the active brief's surfaces.
    """

    _validate_prompt_mode(config, mode)
    if mode == "judgement":
        return _judgement_prompt(render)
    if mode == "review-behaviors":
        from agent_flow.behaviors import reviewer_prompts

        return "\n\n".join(reviewer_prompts(render=render).values())
    if mode == "behaviors":
        from agent_flow.behaviors import MAX_FOLLOW_UPS, record_directory
        from agent_flow.defaults import SOL
        from agent_flow.documentation import objective_entries

        return render(
            "prompts/behaviors.md.j2",
            {
                "agent_cli": agent_command(config.paths),
                "paths": config.paths,
                "record_directory": record_directory(config.paths),
                "managed_author": managed_author,
                "investigator": SOL,
                "max_follow_ups": MAX_FOLLOW_UPS,
                "behavior_sources": objective_entries(config, objective, behavior_only=True),
            },
        )
    if mode in {"testing-review", "architecture-review"}:
        from agent_flow.practice_review import KINDS, render_review_prompt

        return render_review_prompt(KINDS[mode], config, render=render)
    if mode == "design-review":
        from agent_flow.design_review import render_prompt as render_design_review_prompt
        from agent_flow.design_review import select_scope

        return render_design_review_prompt(select_scope(config, None))
    _raise_for_config_validation(validate_test_review(config))
    context = _prompt_context(config, mode=mode)
    context["verification"] = verification
    context["ad_hoc"] = ad_hoc
    context["managed_delivery"] = not ad_hoc and (config.paths.current / "CHANGE.md").is_file()
    scope, member = configure_selection or ("local", None)
    context.update(
        configure_scope=scope, member_option=f" --member {member or 'OWNER/NAME'}" if config.workspace else ""
    )
    if mode == "alignment-review":
        from agent_flow.alignment import workspace_alignment_limitations

        context["alignment_selection"] = ALIGNMENT_REVIEW
        context["alignment_roles"] = ALIGNMENT_REVIEW_ROLES
        context["workspace_alignment_limitations"] = workspace_alignment_limitations(config)
        context["documentation_review_contract"] = render_prompt(config, "review-docs", render=render)
    _document_context(config, mode, context, objective)
    template = "review-feasibility" if feasibility else mode
    prompt = render(f"prompts/{template}.md.j2", context)
    if "documentation_entries" in context:
        if mode != "review-docs":
            prompt += "\n" + render("partials/authority.md.j2", {})
        from agent_flow.documentation import inspection_guidance

        rows = context["documentation_entries"]
        prompt += inspection_guidance([r for group in rows.values() for r in group] if isinstance(rows, dict) else rows)
        if mode == "review":
            from agent_flow.documentation import inventory_text

            payload = dict(context["documentation_paths"], entries=rows) if "documentation_paths" in context else rows
            prompt += "\n" + inventory_text(payload, inventory_dir, len(rows))
        else:
            prompt += "\n" + json.dumps(rows)
    return prompt + _prompt_scope(config, mode, context, render)


def _prompt_scope(config: ProjectConfig, mode: str, context: dict[str, Any], render: Renderer) -> str:
    prompt = ""
    if config.workspace:
        from agent_flow.workspace_context import template_members, validate_member_authorities

        validate_member_authorities(config.workspace, alignment=mode in {"alignment-review", "review-docs"})
        members = template_members(config.workspace)
        if "selected_members" in context:
            for member in members:
                if member["name"] not in context["selected_members"]:
                    member["documents"] = []
                    member["checklists"] = {}
        context.update(
            workspace=config.workspace.row(),
            workspace_members=members,
            workspace_edges=config.workspace.edges(),
        )
        prompt += "\n\n" + render("partials/workspace.md.j2", context)
        prompt += (
            f"\nWorkspace briefs: `{config.paths.briefs}`. "
            f"Execution: `{config.paths.current}`. Local gates: `{config.paths.gate_dir}`.\n"
        )
    elif config.components:
        prompt += "\n\n" + render("partials/components.md.j2", context)
    if config.workspace is None and mode in {"clarify", "implement"}:
        prompt += "\n\n" + render("partials/workspace-conversation.md.j2", context)
    if config.paths.mode == "stealth":
        prompt += (
            "\n\nStealth storage contract:\n"
            + "\n".join(
                [
                    f"- Source checkout: `{config.paths.root}`. Run source commands here.",
                    f"- Configuration: `{config.paths.config}`; canonical briefs: `{config.paths.briefs}`.",
                    f"- Execution workspace: `{config.paths.current}`; local gates: `{config.paths.gate_dir}`.",
                    "- Keep all workflow files outside the source checkout, including temporary config, logs, and artifacts. Do not install repository instructions or modify Git configuration, hooks, or ignore files.",
                    "- Starting an execution preserves its canonical brief. Finish completes the attempt; close explicitly completes the brief.",
                    f"- If the canonical brief changes, review it and use `{agent_command(config.paths)} execution update adopt` before continuing. A paused execution must be resumed before implementation.",
                ]
            )
            + "\n"
        )
    return prompt


def status(config: ProjectConfig) -> dict[str, Any]:
    """Return mechanical project status."""

    return {
        "project": {"name": config.name, "flavor": config.flavor if config.workspace is None else None},
        **({"workspace": config.workspace.row()} if config.workspace else {}),
        **({"components": component_rows(config)} if config.components else {}),
        "storage": explain(config.paths),
        "paths": paths_dict(config),
        "briefs": sorted(config.paths.display(path) for path in config.paths.briefs.glob("*.md")),
        "current": current(config),
        "pyproject_integration": False,
        "gitignore_management": config.integration.manage_gitignore,
        "checks": {
            "config_exists": config.paths.config.exists(),
            "current_gitignored": current_is_gitignored(config),
            "brief_review_gate": gate_status(config, GateName.BRIEF_REVIEW.value, None),
            "implementation_review_gate": gate_status(config, GateName.IMPLEMENTATION_REVIEW.value, None),
        },
    }


def paths_dict(config: ProjectConfig) -> dict[str, str]:
    """Return configured paths as strings."""

    paths = config.paths
    return {
        "root": str(paths.root),
        "config": str(paths.config),
        "briefs": str(paths.briefs),
        "current": str(paths.current),
        "done": str(paths.done),
        "agents_md": str(paths.agents_md),
        "gates": str(paths.gate_dir),
        "artifacts_registry": str(paths.artifacts_registry),
        **(
            {f"member:{item.member.name}": str(item.root) for item in config.workspace.members}
            if config.workspace
            else {}
        ),
        **{
            f"component:{identifier}": str(paths.root / component.path)
            for identifier, component in config.components.items()
        },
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
        "branch": config.paths.branch if config.workspace else brief.frontmatter.get("branch", ""),
        **(
            {"execution": execution_record(config), "brief_changed": brief_changed(config)}
            if config.paths.external
            else {}
        ),
    }


def new_change(config: ProjectConfig, slug: str) -> Path:
    """Create a new durable todo brief."""

    from agent_flow.storage import workflow_lock

    with workflow_lock(config, "briefs"):
        return create_brief(config, slug).path


class ActiveChangeExistsError(RuntimeError):
    """Replacing active work requires an explicit archive choice."""


def activate_change(config: ProjectConfig, brief_or_id: str, *, archive_current: bool = False) -> dict[str, Any]:
    """Activate a reviewed brief, or reuse the selected change without resetting it."""

    if config.paths.external:
        return _activate_change(config, brief_or_id, archive_current)
    with gate_record_lock(config.paths.current):
        return _activate_change(config, brief_or_id, archive_current)


def _activate_change(config: ProjectConfig, brief_or_id: str, archive_current: bool) -> dict[str, Any]:
    source = resolve_brief_path(config, brief_or_id)
    active = current(config)
    if active:
        canonical = (
            config.paths.briefs / active["execution"]["brief_file"]
            if config.paths.external
            else config.paths.briefs / f"{active['id']}.md"
        )
        if source not in {config.paths.current / "CHANGE.md", canonical}:
            # Resolve prerequisite failures before offering to archive any current work.
            checked_source(config, brief_or_id)
            if not archive_current:
                raise ActiveChangeExistsError(
                    "another change is active; use --archive-current to preserve it unfinished before implementing this brief"
                )
            archive_unfinished_change(config)
            config = load_config(config.paths.root)
        else:
            if config.paths.external:
                require_implementation_execution(config)
            gate = gate_status(config, "brief-review", None)
            if gate["state"] != "QUALITY_GATE_FRESH":
                raise ValueError(
                    f"Active work preserved. Run {agent_command(config.paths)} review brief --target {active['brief_path']} and record the combined ID with gate mark-clean before resuming ({gate['reason']})."
                )
            return {"current": active, "source_brief": str(source), "git_action": "not_mutated"}
    if config.paths.external:
        return start_execution(config, brief_or_id)
    return _activate_embedded_change(config, brief_or_id)


def archive_unfinished_change(config: ProjectConfig) -> None:
    """Preserve the entire attempt and leave its canonical brief available to retry."""

    if config.paths.external:
        from agent_flow.storage import OPTIONS

        if OPTIONS.get().execution:
            raise ValueError(
                "archive the selected execution with execution update abandon, then retry without --execution"
            )
        update_execution(config, "abandon")
        return
    brief = read_brief(config.paths.current / "CHANGE.md")
    archive = config.paths.done.parent / "archived" / brief.id / uuid4().hex
    archive.parent.mkdir(parents=True, exist_ok=True)
    config.paths.current.rename(archive)
    config.paths.current.mkdir(parents=True, exist_ok=True)


def _activate_embedded_change(config: ProjectConfig, brief_or_id: str) -> dict[str, Any]:
    if (config.paths.current / "CHANGE.md").exists():
        raise RuntimeError("a current change already exists")

    source = checked_source(config, brief_or_id)
    current_gate = _gate_record_path(config, GateName.BRIEF_REVIEW.value)
    if current_gate.exists():
        raise FileExistsError(f"brief review record already exists: {current_gate}")

    brief = read_brief(source)
    source_before = source.read_bytes()
    checkout = SubprocessGitAdapter(config.paths.root).checkout_info()
    branch = checkout.branch if checkout is not None else ""

    config.paths.current.mkdir(parents=True, exist_ok=True)
    current_brief = config.paths.current / "CHANGE.md"
    queued_gate = _gate_record_path(config, GateName.BRIEF_REVIEW.value, source)
    workbook = config.paths.current / "WORKBOOK.md"
    workbook_existed = workbook.exists()
    gate_dir_existed = current_gate.parent.exists()
    try:
        brief.frontmatter["started_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        brief.frontmatter["branch"] = branch
        write_brief(brief)
        current_brief.write_text(format_brief(brief.frontmatter, brief.body))
        if config.workflow.workbook_required_for_managed_changes:
            _ensure_workbook(config)
        result = {
            "current": current(config),
            "source_brief": str(source),
            "git_action": "not_mutated",
            "agent_launch": launch_plan(config, current_brief),
        }
        current_gate.parent.mkdir(parents=True, exist_ok=True)
        from agent_flow import review_scope

        review_scope.activate(config)
        queued_gate.replace(current_gate)
    except Exception:
        current_brief.unlink(missing_ok=True)
        if not workbook_existed:
            workbook.unlink(missing_ok=True)
        if not gate_dir_existed:
            try:
                current_gate.parent.rmdir()
            except OSError:
                pass
        source.write_bytes(source_before)
        raise
    return result


def finish_change(config: ProjectConfig) -> dict[str, Any]:
    """Archive the single current managed change and clear current."""

    if config.paths.external:
        return update_execution(config, "finish")
    with gate_record_lock(config.paths.current):
        return _finish_embedded(config)


def _finish_embedded(config: ProjectConfig) -> dict[str, Any]:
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
    (archive_dir / "CHANGE.md").write_text(format_brief(brief.frontmatter, brief.body))
    _write_summary(config, archive_dir, brief)
    _archive_optional_files(config, archive_dir)

    source_brief = config.paths.briefs / f"{brief.id}.md"
    if source_brief.exists():
        source_brief.unlink()

    shutil.rmtree(config.paths.current)
    config.paths.current.mkdir(parents=True, exist_ok=True)
    return {"archive": str(archive_dir), "removed_source_brief": str(source_brief), "git_action": "not_mutated"}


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

    if (
        config.paths.external
        and config.paths.execution_id
        and brief_changed(config)
        and not (
            gate_name == "brief-review"
            and target is not None
            and (config.paths.root / target).parent == config.paths.briefs
        )
    ):
        return _stored_gate_status(config, gate_name, target, blocked_reason="brief_revision_changed")
    return _stored_gate_status(config, gate_name, target)


def _stored_gate_status(
    config: ProjectConfig, gate_name: str, target: Path | None, *, blocked_reason: str | None = None
) -> dict[str, Any]:
    try:
        record_path = _gate_record_path(config, gate_name, target)
    except ValueError:
        if gate_name != GateName.BRIEF_REVIEW.value:
            raise
        record_path = _gate_record_path(config, gate_name)
    try:
        record = parse_gate_record(record_path.read_bytes())
        recorded_files = normalized_files(record, stealth=config.paths.external)
    except FileNotFoundError:
        return _gate_result(gate_name, None, blocked_reason or "no_record")
    except (OSError, ValueError, UnicodeError) as exc:
        reason = getattr(exc, "reason", "record_invalid")
        return _gate_result(gate_name, None, reason, detail=f"{record_path}: {exc}")
    if blocked_reason:
        return _gate_result(gate_name, None, blocked_reason)
    return _validated_gate_status(config, gate_name, record, recorded_files, target)


def _validated_gate_status(
    config: ProjectConfig, gate_name: str, record: dict[str, Any], recorded_files: dict[str, str], target: Path | None
) -> dict[str, Any]:
    if record.get("readiness") != "ready":
        return _gate_result(gate_name, record, "not_ready")
    if gate_name == GateName.BRIEF_REVIEW.value:
        return _brief_record_status(config, gate_name, record, target)
    if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
        result = _implementation_record_status(config, gate_name, record, recorded_files)
        if result is not None:
            return result
    return _gate_target_status(config, gate_name, record, target)


def _brief_record_status(
    config: ProjectConfig, gate_name: str, record: dict[str, Any], target: Path | None
) -> dict[str, Any]:
    from agent_flow.brief_review import approved_pair

    if "target_hash" not in record:
        return _gate_result(gate_name, record, "record_outdated")
    if not approved_pair(record):
        return _gate_result(
            gate_name,
            record,
            "combined_review_required",
            detail="Run agent review brief --target <brief> and record the combined review ID with gate mark-clean.",
        )
    if not config.paths.external and record.get("brief_config") != hash_file(config.paths.config):
        return _gate_result(gate_name, record, "configuration_changed")
    from agent_flow.config_evidence import evidence, hashes

    if hashes(record.get("configuration_contexts", [])) != hashes(evidence(config)):
        return _gate_result(gate_name, record, "configuration_changed")
    if config.workspace and record.get("workspace_members_hash") != _workspace_members_hash(config):
        return _gate_result(gate_name, record, "workspace_changed")
    active = config.paths.current / "CHANGE.md"
    selected = config.paths.root / target if target else active
    result = _gate_target_status(config, gate_name, record, selected)
    if result["reason"] != "target_changed" or config.paths.external or selected != active:
        return result
    if _matches_queued_review(config, active, record):
        return _gate_result(gate_name, record, None)
    return result


def _matches_queued_review(config: ProjectConfig, active: Path, record: dict[str, Any]) -> bool:
    # Embedded activation moves the queued gate unchanged and supplies lifecycle metadata.
    if (config.paths.root / record.get("target", "")).parent != config.paths.briefs:
        return False
    try:
        brief = read_brief(active)
        if active.read_bytes() != format_brief(brief.frontmatter, brief.body).encode():
            return False
    except (OSError, ValueError):
        return False
    brief.frontmatter.update(started_at="", branch="")
    original = format_brief(brief.frontmatter, brief.body).encode()
    return hashlib.sha256(original).hexdigest() == record["target_hash"]


def _implementation_record_status(
    config: ProjectConfig, gate_name: str, record: dict[str, Any], recorded_files: dict[str, str]
) -> dict[str, Any] | None:
    if any(key not in record for key in ("workspace_fingerprint", "workspace_files", "active_brief_hash")):
        return _gate_result(gate_name, record, "record_outdated")
    try:
        fingerprint, files = _workspace_fingerprint(config)
        active_brief_hash = _active_brief_hash(config)
    except (GitWorkspaceError, OSError, ValueError) as exc:
        return _gate_result(gate_name, record, "workspace_unfingerprintable", detail=str(exc))
    if fingerprint != record["workspace_fingerprint"]:
        changes = {
            "added": sorted(files.keys() - recorded_files.keys()),
            "changed": sorted(
                path for path in files.keys() & recorded_files.keys() if files[path] != recorded_files[path]
            ),
            "removed": sorted(recorded_files.keys() - files.keys()),
        }
        return _gate_result(gate_name, record, "workspace_changed", changes=changes)
    if active_brief_hash != record["active_brief_hash"]:
        return _gate_result(gate_name, record, "target_changed")
    return None


def _brief_digest(config: ProjectConfig, target: Path) -> str:
    from agent_flow.config_evidence import evidence, hashes
    from agent_flow.overlays import fingerprint

    digest = hash_file(target)
    settings = hashes(evidence(config))
    # File-only readers must reject reviews that depend on layered settings.
    return fingerprint(["scoped-brief", digest, settings]) if settings else digest


def _gate_target_status(
    config: ProjectConfig, gate_name: str, record: dict[str, Any], target: Path | None
) -> dict[str, Any]:
    if "target_hash" not in record:
        return _gate_result(gate_name, record, "record_outdated")
    recorded_target = (
        Path(record["target"]) if gate_name == GateName.IMPLEMENTATION_REVIEW.value and record.get("target") else None
    )
    checked_target = target or recorded_target
    if checked_target is not None and not checked_target.is_absolute():
        checked_target = config.paths.root / checked_target
    if checked_target:
        if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
            try:
                target_hash = _hash_workspace_path(checked_target, str(checked_target))
            except OSError as exc:
                return _gate_result(gate_name, record, "workspace_unfingerprintable", detail=str(exc))
        else:
            target_hash = _brief_digest(config, checked_target) if checked_target.is_file() else None
        if target_hash is None or record.get("target_hash") != target_hash:
            return _gate_result(gate_name, record, "target_changed")
    return _gate_result(gate_name, record, None)


def _gate_result(
    gate_name: str,
    record: dict[str, Any] | None,
    reason: str | None,
    *,
    changes: dict[str, list[str]] | None = None,
    detail: str | None = None,
) -> dict[str, Any]:
    result = {
        "gate": gate_name,
        "state": GateState.REQUIRED.value if reason else GateState.FRESH.value,
        "record": record,
        "reason": reason,
        "workspace_changes": changes,
    }
    if detail is not None:
        result["detail"] = detail
    return result


def _workspace_fingerprint(config: ProjectConfig) -> tuple[str, dict[str, str]]:
    if config.workspace:
        return _multi_repository_fingerprint(config)
    root = config.paths.root
    hashes: dict[str, str] = {}
    if config.paths.external:
        git = SubprocessGitAdapter(root)
        hashes["@execution"] = hashlib.sha256(json.dumps(explain(config.paths), sort_keys=True).encode()).hexdigest()
        hashes["@head"] = git.workspace_head()
        hashes["@workflow"] = hashlib.sha256(
            (render_prompt(config, "implement") + render_prompt(config, "review")).encode()
        ).hexdigest()
    extra = (config.paths.config,) if config.paths.external else ()
    if config.effective_data is not None:
        from agent_flow.overlays import fingerprint

        hashes["@configuration"] = fingerprint(config.effective_data)
        extra = ()
    from agent_flow import review_scope

    hashes.update(review_scope.fingerprint(config, root))
    hashes.update(_checkout_hashes(root, extra, review_scope.exclusions(config, root)))
    return _aggregate_hash(hashes), hashes


def _checkout_hashes(root: Path, extra: tuple[Path, ...], excluded: Callable[[str], bool]) -> dict[str, str]:
    git = SubprocessGitAdapter(root)
    gitlinks = git.workspace_gitlinks()
    files = set(git.workspace_files()) | gitlinks.keys() | {str(path) for path in extra}
    hashes = {}
    for relative in sorted(files):
        path = root / relative
        if excluded(relative):
            continue
        digest = (
            _hash_gitlink(root, relative, gitlinks[relative])
            if relative in gitlinks
            else _hash_workspace_path(path, relative)
        )
        if digest is not None:
            hashes[relative] = digest
    return hashes


def _aggregate_hash(hashes: dict[str, str]) -> str:
    aggregate = hashlib.sha256()
    for relative, digest in hashes.items():
        aggregate.update(relative.encode("utf-8", "surrogateescape") + b"\0" + digest.encode() + b"\n")
    return aggregate.hexdigest()


def _workspace_members_hash(config: ProjectConfig) -> str:
    assert config.workspace
    return hashlib.sha256(json.dumps(config.workspace.record.to_record(), sort_keys=True).encode()).hexdigest()


def _multi_repository_fingerprint(config: ProjectConfig) -> tuple[str, dict[str, str]]:
    from agent_flow.components import authority_paths

    context = config.workspace
    assert context is not None
    hashes = {
        "@execution": hashlib.sha256(json.dumps(explain(config.paths), sort_keys=True).encode()).hexdigest(),
        "@catalog": hashlib.sha256(json.dumps(context.catalog_evidence(), sort_keys=True).encode()).hexdigest(),
        "@workflow": hashlib.sha256(
            (render_prompt(config, "implement") + render_prompt(config, "review")).encode()
        ).hexdigest(),
    }
    from agent_flow import review_scope

    for item in context.members:
        name, root = item.member.name, item.root
        if item.member.role == "changed":
            hashes.update(review_scope.fingerprint(config, root, name))
        git = SubprocessGitAdapter(root)
        checkout = git.checkout_info()
        if checkout is None or checkout.root != root:
            raise GitWorkspaceError(f"{root}: workspace member checkout is unavailable")
        hashes[f"{name}/@head"] = hashlib.sha256(f"{checkout.branch}\0{git.workspace_head()}".encode()).hexdigest()
        extra = tuple(Path(path) for path in item.instructions())
        if item.config:
            from agent_flow.overlays import fingerprint

            hashes[f"{name}/@configuration"] = (
                fingerprint(item.config.effective_data)
                if item.config.effective_data is not None
                else hash_file(item.config.paths.config)
            )
            extra += tuple(authority_paths(item.config))
        hashes.update(
            {
                f"{name}/{path}": value
                for path, value in _checkout_hashes(root, extra, review_scope.exclusions(config, root)).items()
            }
        )
    return _aggregate_hash(hashes), hashes


def _hash_gitlink(root: Path, relative: str, commit: str) -> str:
    """Hash indexed identity and recursively inspect the checkout without Git mutations."""

    aggregate = hashlib.sha256(b"gitlink\0" + commit.encode() + b"\0")
    path = root
    for part in relative.split("/"):
        path = path / part
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            aggregate.update(b"uninitialized:absent")
            return aggregate.hexdigest()
        if not stat.S_ISDIR(mode):
            raise OSError(f"{relative}: gitlink path is not a directory")
    try:
        (path / ".git").lstat()
    except FileNotFoundError:
        if any(path.iterdir()):
            raise OSError(f"{relative}: uninitialized gitlink contains files")
        aggregate.update(b"uninitialized:empty")
        return aggregate.hexdigest()
    git = SubprocessGitAdapter(path)
    aggregate.update(b"initialized\0" + git.workspace_head().encode() + b"\0")
    gitlinks = git.workspace_gitlinks()
    for child in sorted(set(git.workspace_files()) | gitlinks.keys()):
        digest = (
            _hash_gitlink(path, child, gitlinks[child])
            if child in gitlinks
            else _hash_workspace_path(path / child, f"{relative}/{child}")
        )
        if digest is not None:
            aggregate.update(child.encode("utf-8", "surrogateescape") + b"\0" + digest.encode() + b"\n")
    return aggregate.hexdigest()


def _raise_walk_error(exc: OSError) -> None:
    raise OSError(f"{exc.filename}: {exc}") from exc


def _hash_workspace_path(path: Path, relative: str) -> str | None:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    try:
        if stat.S_ISLNK(mode):
            content = os.readlink(path).encode("utf-8", "surrogateescape")
        elif stat.S_ISREG(mode):
            content = path.read_bytes()
        else:
            raise OSError("unsupported fingerprinted file type")
    except OSError as exc:
        raise OSError(f"{relative}: {exc}") from exc
    executable = b"1" if mode & stat.S_IXUSR else b"0"
    return hashlib.sha256(executable + b"\0" + content).hexdigest()


def _active_brief_hash(config: ProjectConfig) -> str | None:
    path = config.paths.current / "CHANGE.md"
    return _hash_workspace_path(path, config.paths.display(path))


def mark_gate_clean(
    config: ProjectConfig,
    gate_name: str,
    target: Path,
    review_agent_id: str,
    readiness: str = "ready",
    *,
    before_write: Callable[[], None] = lambda: None,
) -> Path:
    """Record a clean quality gate for a target file."""

    if (
        config.paths.external
        and config.paths.execution_id
        and brief_changed(config)
        and gate_name == GateName.IMPLEMENTATION_REVIEW.value
    ):
        raise ValueError("brief changed; review and adopt the current revision first")
    path = _gate_record_path(config, gate_name, target)
    check_write_paths(config.paths, path)
    recorded_target = str(target)
    if not target.is_absolute():
        target = config.paths.root / target
    if config.workspace:
        config.workspace.require_workspace_target(target)
    if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
        try:
            target_hash = _hash_workspace_path(target, str(target))
            if target_hash is None:
                raise OSError(f"{target}: file missing")
        except OSError as exc:
            raise RuntimeError(f"workspace_unfingerprintable: {exc}") from exc
    else:
        target_hash = _brief_digest(config, target)
    record: dict[str, Any] = {
        "gate": gate_name,
        "target": recorded_target,
        "target_hash": target_hash,
        "review_agent_id": review_agent_id,
        "readiness": readiness,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if gate_name == GateName.BRIEF_REVIEW.value:
        from agent_flow.brief_review import mark

        return mark(config, target, path, record)
    from agent_flow.config_evidence import context_record

    record.update(context_record(config))
    if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
        try:
            fingerprint, files = _workspace_fingerprint(config)
            active_brief_hash = _active_brief_hash(config)
        except (GitWorkspaceError, OSError) as exc:
            raise RuntimeError(f"workspace_unfingerprintable: {exc}") from exc
        _check_documentation_pass(config, fingerprint, target_hash, review_agent_id, target)
        record["workspace_fingerprint"] = fingerprint
        record["workspace_files"] = files
        record["active_brief_hash"] = active_brief_hash
    path.parent.mkdir(parents=True, exist_ok=True)
    before_write()
    write_gate_record(path, record, stealth=config.paths.external)
    return path


def invalidate_gate(config: ProjectConfig, gate_name: str, reason: str, target: Path | None = None) -> Path:
    """Invalidate a quality gate."""

    path = _gate_record_path(config, gate_name, target)
    check_write_paths(config.paths, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "gate": gate_name,
        "readiness": "invalidated",
        "reason": reason,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    write_gate_record(path, record, stealth=config.paths.external)
    return path


def workbook_append(config: ProjectConfig, kind: str, title: str, body: str = "") -> Path:
    """Append a summarized workbook entry."""

    if config.paths.external:
        require_execution_branch(config)
    workbook = _ensure_workbook(config)
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    sections = WORKBOOK_SECTIONS.get(kind, ())
    section_text = (
        ""
        if kind == "review" and title == "Ready sign-off" and body
        else "".join(f"#### {heading}\n\n" for heading in sections)
    )
    marker = f"{STRUCTURED_WORKBOOK_MARKER}\n\n" if sections else ""
    entry = f"\n### {timestamp} - {kind}: {title}\n\n{marker}{body.rstrip()}\n\n{section_text}"
    with workbook.open("a") as file:
        file.write(entry)
    return workbook


def validate_workbook(config: ProjectConfig) -> ValidationResult:
    """Validate workbook presence for current managed work."""

    current_change = current(config)
    if not current_change:
        return ValidationResult(ok=True)
    workbook = Path(str(current_change["workbook_path"]))
    if config.workflow.workbook_required_for_managed_changes and not workbook.exists():
        return ValidationResult(
            ok=False,
            errors=[
                ValidationMessage(
                    "workbook_missing", "WORKBOOK.md is required for the current managed change", str(workbook)
                )
            ],
        )
    if not workbook.exists():
        return ValidationResult(ok=True)
    text = workbook.read_text()
    entries = list(re.finditer(r"^### (?P<title>.+?) - (?P<kind>[\w-]+): (?P<name>.+)$", text, re.MULTILINE))
    while entries and entries[-1]["kind"] == "activity":
        text = text[: entries.pop().start()]
    if not entries:
        return ValidationResult(ok=True)
    entry = entries[-1]
    kind = entry.group("kind")
    required = WORKBOOK_SECTIONS.get(kind)
    if required is None:
        return ValidationResult(ok=True)
    body = text[entry.end() :]
    if STRUCTURED_WORKBOOK_MARKER not in body:
        return ValidationResult(ok=True)
    headings = list(re.finditer(r"^#### (?P<heading>.+)$", body, re.MULTILINE))
    sections = {
        match.group("heading"): body[
            match.end() : headings[index + 1].start() if index + 1 < len(headings) else len(body)
        ].strip()
        for index, match in enumerate(headings)
    }
    errors = [
        ValidationMessage(
            "workbook_entry_incomplete",
            f"{entry.group('name')} ({kind}) is missing or has an empty section: {heading}",
            str(workbook),
        )
        for heading in required
        if not sections.get(heading)
    ]
    return ValidationResult(ok=not errors, errors=errors)


def artifacts_list(config: ProjectConfig) -> list[dict[str, Any]]:
    """Return registered artifacts."""

    if not config.paths.artifacts_registry.exists():
        return []
    return json.loads(config.paths.artifacts_registry.read_text())


def artifacts_add(config: ProjectConfig, path: Path, kind: str, name: str) -> Path:
    """Register an artifact path."""

    if config.paths.external:
        require_execution_branch(config)
    check_write_paths(config.paths, config.paths.artifacts_registry)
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
    entries = artifacts_list(config)
    for entry in entries:
        path = Path(str(entry.get("path", "")))
        name = str(entry.get("name", ""))
        if not path.exists():
            errors.append(ValidationMessage("artifact_missing", f"artifact does not exist: {path}", str(path)))
        if "/" in name or "\\" in name or not name.strip():
            errors.append(
                ValidationMessage("artifact_name_invalid", f"artifact name is not filesystem-safe: {name}", str(path))
            )
    active_brief = config.paths.current / "CHANGE.md"
    if config.visual_moments_instruction and config.visual_moments_instruction.strip() and active_brief.exists():
        moments, moment_errors = parse_visual_moments(read_brief(active_brief).body, active_brief)
        errors.extend(moment_errors)
        registered = {str(entry.get("name")) for entry in entries if entry.get("kind") == "visual-moment"}
        for slug in moments:
            if slug not in registered:
                errors.append(
                    ValidationMessage(
                        "visual_moment_missing",
                        f"no screenshot registered for visual moment: {slug}",
                        str(active_brief),
                    )
                )
    return ValidationResult(ok=not errors, errors=errors)


def doctor(config: ProjectConfig) -> ValidationResult:
    """Run project setup diagnostics."""

    errors: list[ValidationMessage] = []
    warnings = [*_doctor_retired_surface_warnings(config), *retired_setting_warnings(config)]
    if not config.paths.config.exists():
        errors.append(ValidationMessage("config_missing", "missing agent-flow.config", str(config.paths.config)))
    legacy_prompts = config.paths.root / "prompts"
    for legacy_prompt in sorted(legacy_prompts.glob("agent-flow-*.md")):
        if not legacy_prompt.is_file():
            continue
        relative_path = legacy_prompt.relative_to(config.paths.root).as_posix()
        warnings.append(
            ValidationMessage(
                "deprecated_prompt_file",
                "deprecated generated prompt file is unused and should be deleted in a separate explicit cleanup "
                f"change: {relative_path}",
                str(legacy_prompt),
            )
        )
    for doc_id, paths in canonical_groups(config).items():
        for relative_path in paths:
            canonical_doc = config.paths.root / relative_path
            if not canonical_doc.is_file():
                warnings.append(
                    ValidationMessage(
                        "canonical_doc_missing",
                        f"canonical document {doc_id!r} does not exist: {relative_path}",
                        str(canonical_doc),
                    )
                )
    if not current_is_gitignored(config):
        warnings.append(
            ValidationMessage(
                "current_not_gitignored", "changes/current is not ignored by .gitignore", str(config.paths.current)
            )
        )
    warnings.extend(_doctor_brief_gate_warnings(config))
    return ValidationResult(ok=not errors, errors=errors, warnings=warnings)


def _doctor_brief_gate_warnings(config: ProjectConfig) -> list[ValidationMessage]:
    if config.paths.external:
        return []
    warnings: list[ValidationMessage] = []
    brief_gate_dir = config.paths.briefs / ".gates"
    if not _gitignore_lists(config, brief_gate_dir):
        warnings.append(
            ValidationMessage(
                "brief_gates_not_gitignored",
                "changes/briefs/.gates is not ignored by .gitignore",
                str(brief_gate_dir),
            )
        )
    for record in sorted(brief_gate_dir.glob("*.json")):
        if not (config.paths.briefs / f"{record.stem}.md").is_file():
            warnings.append(
                ValidationMessage(
                    "brief_review_record_orphaned", f"brief review record has no queued brief: {record}", str(record)
                )
            )
    return warnings


def _doctor_retired_surface_warnings(config: ProjectConfig) -> list[ValidationMessage]:
    configured_surfaces = config.configured_surfaces if config.configured_surfaces is not None else config.surfaces
    return [
        ValidationMessage(
            "surface_retired",
            f"{surface} is retired; configure will remove it, or you can delete it from surfaces.enabled",
            "surfaces.enabled",
        )
        for surface in configured_surfaces
        if surface in RETIRED_SURFACE_IDS
    ]


def _remove_pyproject_metadata(path: Path, *, dry_run: bool = False) -> bool:
    """Remove the owned table while preserving the rest of the TOML document."""

    if not path.exists():
        return False
    import tomlkit

    text = path.read_text()
    document = tomlkit.parse(text)
    tool = document.get("tool")
    if isinstance(tool, dict) and "agent-flow" in tool:
        del tool["agent-flow"]
        updated = tomlkit.dumps(document)
        if updated != text:
            if not dry_run:
                path.write_text(updated)
            return True
    return False


def adapter_settings(config: ProjectConfig, provider: str) -> tuple[str, list[str], str]:
    """Return the configured command, extra arguments, and launch mode for one provider."""

    settings = config.adapters.claude if provider == "claude" else config.adapters.codex
    return settings.command, list(settings.args), settings.mode


def add_dir_args(directories: Iterable[Path | None]) -> list[str]:
    """Return provider arguments that grant an owner launch access to directories outside the checkout."""

    return [arg for directory in directories for arg in ("--add-dir", str(directory))]


def launch_plan(
    config: ProjectConfig,
    brief_path: Path | None = None,
    provider: str | None = None,
    *,
    member_dirs: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """Return the configured adapter invocation without running it."""

    name = resolve_provider(provider, os.environ, config)
    command, extra_args, adapter_mode = adapter_settings(config, name)
    if config.paths.external:
        extra_args.extend(
            add_dir_args(
                dict.fromkeys(
                    (config.paths.project_store, config.paths.local_state, config.paths.config.parent, *member_dirs)
                )
            )
        )
    return {
        "enabled": config.workflow.start_launches_agent and resolve_executable(command, config.paths.root) is not None,
        "adapter": name,
        "command": command,
        "args": PROVIDERS[name].launch_args(adapter_mode, extra_args),
        "mode": adapter_mode,
        "brief_path": str(brief_path) if brief_path else None,
        "executed": False,
    }


def gate_review_plan(
    config: ProjectConfig,
    gate_name: str,
    agent: str | None = None,
    *,
    objective: str = "",
    target: Path | None = None,
    inventory_dir: Path | None = None,
) -> dict[str, Any]:
    """Return the configured isolated reviewer invocation for a quality gate."""

    try:
        gate = GateName(gate_name)
    except ValueError as exc:
        known_gates = ", ".join(item.value for item in GateName)
        raise ValueError(f"unknown quality gate {gate_name!r}; expected one of: {known_gates}") from exc
    plan = _review_plan(
        config,
        "review-brief" if gate is GateName.BRIEF_REVIEW else "review",
        agent,
        objective=objective,
        ad_hoc=target is not None and target != config.paths.current / "CHANGE.md",
        render=gate is GateName.IMPLEMENTATION_REVIEW and not config.workspace,
        inventory_dir=inventory_dir,
    )
    return {**plan, "gate": gate.value}


def documentation_plan(config: ProjectConfig, agent: str | None) -> dict[str, Any]:
    return _review_plan(config, "documentation-review", agent, render=False)


def alignment_review_plan(config: ProjectConfig, agent: str | None = None) -> dict[str, Any]:
    """Return a standalone repository review against configured canonical docs."""

    if (
        not config.workspace
        and not any(config.canonical_docs.values())
        and not any(paths for component in config.components.values() for paths in component.canonical_docs.values())
    ):
        raise ValueError(
            "alignment-review requires canonical guidance. Add a label to a document under [documentation] "
            'or [components.<name>.documentation], for example label = "architecture".'
        )
    return _review_plan(config, "alignment-review", agent)


def practice_review_plan(config: ProjectConfig, prompt_mode: str, agent: str | None = None) -> dict[str, Any]:
    """Assess testing or architecture practices with the bundled standard and that review's Codex policy."""
    return _review_plan(config, prompt_mode, agent or "codex")


def design_review_plan(config: ProjectConfig, agent: str | None = None) -> dict[str, Any]:
    """Resolve the design reviewer before capture; the prompt is rendered once the screenshots exist."""
    return _review_plan(config, "design-review", agent or "codex", render=False)


def _review_plan(
    config: ProjectConfig,
    prompt_mode: str,
    agent: str | None,
    *,
    render: bool = True,
    objective: str = "",
    ad_hoc: bool = False,
    inventory_dir: Path | None = None,
) -> dict[str, Any]:
    """Resolve the shared read-only provider invocation and canned review prompt."""

    provider = agent if agent is not None else config.review.provider
    if provider not in PROVIDERS:
        raise ValueError(f"unknown review agent: {provider!r}; expected codex or claude")
    is_codex_alignment = prompt_mode == "alignment-review" and provider == "codex"
    from agent_flow.defaults import LUNA

    selection = None
    if provider == "codex":
        selection = LUNA if prompt_mode == "documentation-review" else codex_task_selection(prompt_mode, os.environ)
    settings = selection if selection is not None else getattr(config.review, provider)
    model = (settings.model or "").strip()
    if not model:
        raise RuntimeError(f"review.{provider}.model is required when {provider.capitalize()} is selected")
    effort = settings.effort.strip() if settings.effort is not None else None
    command, extra_args, _ = adapter_settings(config, provider)
    if prompt_mode == "review-brief" and provider == "codex":
        reject_review_arguments(extra_args, provider, {"resume", "--resume", "--session-id", "--last"}, set())
    if config.workspace and provider == "codex":
        extra_args.append("--skip-git-repo-check")
    if (
        prompt_mode
        in {"alignment-review", "testing-review", "architecture-review", "design-review", "documentation-review"}
        or prompt_mode == "review-brief"
        or (config.workspace and prompt_mode == "review")
    ) and provider == "claude":
        reject_review_arguments(extra_args, provider, {"--json-schema"})
    # Coordinated assignments resolve the command in the structured adapter
    # so a missing executable is reported inside the scoped transcript.
    coordinated = prompt_mode == "review-brief" or (
        config.workspace and prompt_mode in {"review", "documentation-review"}
    )
    managed_review = prompt_mode == "review" and not ad_hoc and (config.paths.current / "CHANGE.md").is_file()
    if (coordinated or managed_review) and provider == "claude":
        reject_review_arguments(
            extra_args,
            provider,
            {
                "--continue",
                "-c",
                "--resume",
                "-r",
                "--from-pr",
                "--fork-session",
                "--session-id",
                "--teleport",
                "--cloud",
            },
        )
    if not coordinated and resolve_executable(command, config.paths.root) is None:
        raise RuntimeError(f"configured {provider} command not found: {command}")

    return {
        "adapter": provider,
        "command": command,
        "args": (
            codex_review_args(extra_args, model, effort, delegation=is_codex_alignment, tier=selection.tier)
            if selection is not None
            else PROVIDERS[provider].review_args(extra_args, model, effort)
        ),
        "model": model,
        "prompt": render_prompt(
            config,
            prompt_mode,
            review_provider=provider,
            objective=objective,
            ad_hoc=ad_hoc,
            inventory_dir=inventory_dir,
        )
        if render
        else "",
        "reasoning_effort": effort,
    }


def ensure_current_gitignored(
    config: ProjectConfig, *, dry_run: bool = False, changes: list[str] | None = None
) -> None:
    """Ensure local change state is ignored by Git."""

    gitignore = config.paths.root / ".gitignore"
    if gitignore.exists():
        lines = gitignore.read_text().splitlines()
    else:
        lines = []
    expected = (
        _gitignore_entry(config, config.paths.current),
        _gitignore_entry(config, config.paths.briefs / ".gates"),
    )
    if any(entry not in lines for entry in expected):
        for entry in expected:
            if entry not in lines:
                lines.append(entry)
        if changes is not None:
            changes.append(f"Update workflow ignore entries: {gitignore}")
        if not dry_run:
            gitignore.write_text("\n".join(lines).rstrip() + "\n")


def current_is_gitignored(config: ProjectConfig) -> bool:
    """Check whether the current workspace is listed in .gitignore."""

    return config.paths.external or _gitignore_lists(config, config.paths.current)


def _gitignore_entry(config: ProjectConfig, path: Path) -> str:
    return path.relative_to(config.paths.root).as_posix().rstrip("/") + "/"


def _gitignore_lists(config: ProjectConfig, path: Path) -> bool:
    gitignore = config.paths.root / ".gitignore"
    if not gitignore.exists():
        return False
    return _gitignore_entry(config, path) in gitignore.read_text().splitlines()


def _remove_agents_md_instruction(path: Path, *, dry_run: bool = False) -> bool:
    """Remove only a marked managed block, keeping surrounding user instructions."""
    if not path.exists():
        return False
    text = path.read_text()
    if AGENTS_SNIPPET_START not in text:
        return False
    before, rest = text.split(AGENTS_SNIPPET_START, 1)
    if AGENTS_SNIPPET_END not in rest:
        return False
    _, after = rest.split(AGENTS_SNIPPET_END, 1)
    updated = "\n\n".join(part for part in (before.rstrip(), after.strip()) if part.strip())
    if dry_run:
        return True
    if updated:
        path.write_text(updated + "\n")
    else:
        path.unlink()
    return True


def hash_file(path: Path) -> str:
    """Hash file contents for freshness checks."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prompt_context(config: ProjectConfig, mode: str) -> dict[str, Any]:
    configured_surfaces = config.configured_surfaces if config.configured_surfaces is not None else config.surfaces
    configuration_source = (
        "bootstrap" if mode == "init-config" else "saved" if config.paths.config.is_file() else "missing"
    )
    return {
        "project_name": config.name,
        "project_flavor": None if config.workspace else config.flavor,
        "configuration_source": configuration_source,
        "flavor_source": (
            "bootstrap"
            if configuration_source == "bootstrap"
            else "explicit"
            if config.configured_flavor
            else "default"
        ),
        "surface_source": (
            "bootstrap"
            if configuration_source == "bootstrap"
            else "explicit"
            if config.configured_surfaces is not None
            else "default"
        ),
        "mode": mode,
        "cli": cli_command(config.paths),
        "agent_cli": agent_command(config.paths),
        "paths": paths_dict(config),
        "surfaces": surface_rows(config.surfaces),
        "enabled_surface_ids": set(config.surfaces),
        "retired_configured_surfaces": [surface for surface in configured_surfaces if surface in RETIRED_SURFACE_IDS],
        "has_only_retired_surfaces": bool(configured_surfaces)
        and all(surface in RETIRED_SURFACE_IDS for surface in configured_surfaces),
        "retired_settings": config.retired_settings,
        "visual_moments_instruction": config.visual_moments_instruction,
        "canonical_docs": {doc_id: {"paths": list(paths)} for doc_id, paths in canonical_groups(config).items()},
        "components": component_rows(config),
        "checklists": checklists(config),
        "checklist_area_prefix": checklist_area_prefix,
        "test_review": config.test_review,
        "config": config,
    }


def _active_brief_surfaces(config: ProjectConfig) -> list[str]:
    brief = config.paths.current / "CHANGE.md"
    try:
        surfaces = read_brief(brief).frontmatter.get("contact_surfaces", []) if brief.is_file() else []
    except (OSError, UnicodeError, ValueError):
        return []
    return [surface for surface in surfaces if isinstance(surface, str)] if isinstance(surfaces, list) else []


def _raise_for_config_validation(result: ValidationResult) -> None:
    if result.ok:
        return
    raise RuntimeError(f"config validation failed: {json.dumps(result.to_dict())}")


def _ensure_workbook(config: ProjectConfig) -> Path:
    workbook = config.paths.current / "WORKBOOK.md"
    check_write_paths(config.paths, workbook)
    if workbook.exists():
        return workbook
    text = render_optional_template(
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
    text = render_optional_template("briefs/summary.md.j2", {"config": config, "brief": brief})
    if text is None:
        text = f"# Summary\n\nArchived change `{brief.id}`.\n"
    (archive_dir / "SUMMARY.md").write_text(text)


def _archive_optional_files(config: ProjectConfig, archive_dir: Path) -> None:
    if config.paths.artifacts_registry.exists():
        shutil.copy2(config.paths.artifacts_registry, archive_dir / config.paths.artifacts_registry.name)

    artifacts_dir = config.paths.current / "artifacts"
    if artifacts_dir.exists():
        shutil.copytree(artifacts_dir, archive_dir / "artifacts")

    if config.paths.gate_dir.exists():
        shutil.copytree(config.paths.gate_dir, archive_dir / "gates")

    # Preserve open watch handles when the completed brief leaves current/.
    workbook = config.paths.current / "WORKBOOK.md"
    if workbook.is_file():
        workbook.rename(archive_dir / workbook.name)


def _gate_record_path(config: ProjectConfig, gate_name: str, target: Path | None = None) -> Path:
    if gate_name == GateName.BRIEF_REVIEW.value and target is not None:
        selected = Path(os.path.abspath(config.paths.root / target))
        if selected == config.paths.current / "CHANGE.md" and selected.is_file():
            return config.paths.gate_dir / "brief-review.json"
        if selected.parent == config.paths.briefs and selected.suffix == ".md" and selected.is_file():
            if config.paths.external:
                assert config.paths.local_state is not None
                return config.paths.local_state / "brief-gates" / f"{selected.stem}.json"
            return config.paths.briefs / ".gates" / f"{selected.stem}.json"
        raise ValueError(f"brief_review_target_invalid: {target}")
    safe_name = gate_name.replace("/", "-")
    return config.paths.gate_dir / f"{safe_name}.json"


def _migrate_queued_brief_gate(
    config: ProjectConfig, *, dry_run: bool = False, changes: list[str] | None = None
) -> None:
    """Move a legacy queued brief review record without replacing a newer per-brief record."""

    if (config.paths.current / "CHANGE.md").exists():
        return
    legacy = config.paths.gate_dir / "brief-review.json"
    if not legacy.is_file():
        return
    try:
        LocalGateFiles.checked(legacy, config.paths.root / "changes")
        record = parse_gate_record(legacy.read_bytes())
        normalized_files(record)
        target = Path(record["target"])
        destination = _gate_record_path(config, GateName.BRIEF_REVIEW.value, target)
        LocalGateFiles.checked(destination, config.paths.root / "changes")
    except (OSError, ValueError, KeyError, TypeError):
        return
    if destination != legacy and not destination.exists():
        if changes is not None:
            changes.append(f"Move queued brief gate: {legacy} -> {destination}")
        if not dry_run:
            destination.parent.mkdir(parents=True, exist_ok=True)
            legacy.replace(destination)
