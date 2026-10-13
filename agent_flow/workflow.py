"""Workflow operations for agent-flow."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

import agent_flow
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
from agent_flow.config import (
    CONFIG_FILE_NAME,
    initial_config_text,
    load_config,
    retired_setting_warnings,
    sync_model_defaults,
    validate_config,
    validate_test_review,
)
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
from agent_flow.models import (
    CURRENT_DIR,
    GateName,
    GateState,
    ProjectConfig,
    ReviewerSettings,
    ValidationMessage,
    ValidationResult,
)
from agent_flow.storage import agent_command, check_write_paths, cli_command, explain, local_lock
from agent_flow.templates import (
    PACKAGE_TEMPLATE_SOURCE,
    local_template_names,
    package_template_bytes,
    package_template_names,
    render_optional_template,
    render_template,
)

PROMPT_NAMES = (
    "clarify",
    "review-brief",
    "implement",
    "review",
    "alignment-review",
    "review-docs",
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
EMBEDDED_ARTIFACT_NAME = "agent-flow.pyz"
EMBEDDED_DEPENDENCY_PACKAGES = ("click", "harness_manifest", "jinja2", "markupsafe", "pydbml", "pyparsing", "tomlkit")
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
LOCAL_CLI_PATH = ".agent-flow/cli.sh"
AGENTS_SNIPPET_HEADING = "## Agent Workflow"
AGENTS_SNIPPET_IMPLEMENT_BULLET = (
    "- Before making implementation changes, checking PR state, addressing PR comments, or running PR checks, run "
    f"`{LOCAL_CLI_PATH} agent prompt implement` and follow its output."
)
AGENTS_SNIPPET_CLARIFY_BULLET = (
    "- Before drafting or editing a Change Brief (`changes/briefs/*.md` or `changes/current/CHANGE.md`), run "
    f"`{LOCAL_CLI_PATH} agent prompt clarify` and follow its output."
)
AGENTS_SNIPPET_MANAGED_NOTE = (
    "This section is managed by `agent-flow sync`; do not edit it directly. Add project-specific instructions outside "
    "the `agent-flow` markers."
)
AGENTS_SNIPPET_START = "<!-- agent-flow:start -->"
AGENTS_SNIPPET_END = "<!-- agent-flow:end -->"
_EMBEDDED_ARTIFACT_CACHE: Path | None = None


def init_project(
    root: Path,
    *,
    name: str | None = None,
    flavor: str = "python-lib",
    update_agents_md: bool = True,
) -> ProjectConfig:
    """Write the durable project config and install project-local agent-flow files."""

    root = root.resolve()
    config_path = root / CONFIG_FILE_NAME
    if config_path.exists():
        raise FileExistsError(f"{CONFIG_FILE_NAME} already exists: {config_path}")
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(initial_config_text(name or root.name, flavor, update_agents_md=update_agents_md))
    return sync_project(root)


ToolRunner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


def _run_tool_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def sync_project(
    root: Path, *, tool_runner: ToolRunner = _run_tool_command, package_source: Path | None = None
) -> ProjectConfig:
    """Refresh shared model policy, project-local managed files, and embedded CLI."""

    root = root.resolve()
    config = load_config(root)
    config_path = config.paths.config
    if not config_path.exists():
        raise FileNotFoundError(f"missing {CONFIG_FILE_NAME}: {config_path}; run `agent-flow init` first")
    _raise_for_config_validation(validate_config(root, config_path, current_flavor=config.flavor))
    sync_model_defaults(config_path)
    config = load_config(root)
    if config.paths.mode == "stealth":
        return config
    if _refresh_project_files(config, _build_embedded_artifact()):
        source = package_source if package_source is not None else Path(agent_flow.__file__)
        notice = _refresh_global_tool(config, tool_runner, source)
        if notice:
            print(notice, file=sys.stderr)
    return config


def _refresh_global_tool(config: ProjectConfig, runner: ToolRunner, package_source: Path) -> str | None:
    """Reinstall the global `uv tool` copy of agent-flow after a sync run from its own source checkout."""

    root = config.paths.root
    if not _running_from_source_checkout(package_source, root, config.paths.agent_flow_dir):
        return None
    if not _global_tool_installed(root):
        return None
    command = ["uv", "tool", "install", "--force", "--reinstall", str(root)]
    try:
        completed = runner(command)
    except OSError as exc:
        return f"Warning: could not refresh global agent-flow tool: {exc}"
    if completed.returncode != 0:
        lines = (completed.stderr or "").strip().splitlines()
        detail = lines[-1].strip() if lines else f"exit status {completed.returncode}"
        return f"Warning: could not refresh global agent-flow tool: {detail}"
    return f"Refreshed global agent-flow tool from {root}"


def _running_from_source_checkout(source: Path, root: Path, agent_flow_dir: Path) -> bool:
    """Return whether the package source file is a source file under this project root."""

    if not source.is_file():
        return False
    source = source.resolve()
    return source.is_relative_to(root.resolve()) and not source.is_relative_to(agent_flow_dir.resolve())


def _global_tool_installed(root: Path) -> bool:
    """Return whether an `agent-flow` executable outside this project root is on PATH."""

    for entry in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(entry) / "agent-flow"
        if not entry or not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        if not candidate.resolve().is_relative_to(root.resolve()):
            return True
    return False


def _refresh_project_files(config: ProjectConfig, cached_artifact: Path) -> bool:
    """Rewrite managed project files; return whether the embedded artifact changed."""

    agent_flow_dir = config.paths.agent_flow_dir
    artifact_path = agent_flow_dir / EMBEDDED_ARTIFACT_NAME
    previous_artifact = hash_file(artifact_path) if artifact_path.exists() else None
    _prune_default_template_copies(agent_flow_dir / "templates")
    if agent_flow_dir.exists():
        _reset_agent_flow_dir(agent_flow_dir)
    agent_flow_dir.mkdir(parents=True, exist_ok=True)

    for directory in (config.paths.briefs, config.paths.current, config.paths.done, config.paths.gate_dir):
        directory.mkdir(parents=True, exist_ok=True)
    _migrate_queued_brief_gate(config)
    _install_embedded_artifact(cached_artifact, artifact_path)
    _write_local_cli(config)
    if config.integration.manage_gitignore:
        ensure_current_gitignored(config)
    if config.integration.update_pyproject:
        update_pyproject_metadata(config)
    if config.instructions.update_agents_md:
        update_agents_md_instruction(config)
    return hash_file(artifact_path) != previous_artifact


def render_prompt(config: ProjectConfig, mode: str) -> str:
    """Render one workflow prompt in memory from package templates and local overrides."""

    if mode not in PROMPT_NAMES:
        raise ValueError(f"unknown prompt {mode!r}; expected one of: {', '.join(PROMPT_NAMES)}")
    _raise_for_config_validation(validate_test_review(config))
    prompt = render_template(config.paths.templates, f"prompts/{mode}.md.j2", _prompt_context(config, mode=mode))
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


def template_sources(config: ProjectConfig) -> dict[str, Any]:
    """Return machine-readable prompt and template source information."""

    local_names = set(local_template_names(config.paths.templates))
    package_names = set(package_template_names())
    template_names = sorted(package_names | local_names)
    return {
        "default_source": PACKAGE_TEMPLATE_SOURCE,
        "override_dir": str(config.paths.templates),
        "override_dir_exists": config.paths.templates.exists(),
        "templates": [
            {
                "name": name,
                "source": "override" if name in local_names else "package",
                "override": name in local_names,
            }
            for name in template_names
        ],
    }


def status(config: ProjectConfig) -> dict[str, Any]:
    """Return mechanical project status."""

    return {
        "project": {"name": config.name, "flavor": config.flavor},
        "storage": explain(config.paths),
        "paths": paths_dict(config),
        "briefs": sorted(config.paths.display(path) for path in config.paths.briefs.glob("*.md")),
        "current": current(config),
        "pyproject_integration": config.integration.update_pyproject,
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
        "templates": str(paths.templates),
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
        **(
            {"execution": execution_record(config), "brief_changed": brief_changed(config)}
            if config.paths.mode == "stealth"
            else {}
        ),
    }


def new_change(config: ProjectConfig, slug: str) -> Path:
    """Create a new durable todo brief."""

    if config.paths.mode == "stealth":
        assert config.paths.local_state is not None
        with local_lock(config.paths.local_state / "briefs.lock"):
            return create_brief(config, slug).path
    return create_brief(config, slug).path


def activate_change(config: ProjectConfig, brief_or_id: str) -> dict[str, Any]:
    """Activate a reviewed brief, or reuse the selected change without resetting it."""

    source = resolve_brief_path(config, brief_or_id)
    active = current(config)
    if active:
        if config.paths.mode == "stealth":
            require_implementation_execution(config)
        canonical = (
            config.paths.briefs / active["execution"]["brief_file"]
            if config.paths.mode == "stealth"
            else config.paths.briefs / f"{active['id']}.md"
        )
        if source not in {config.paths.current / "CHANGE.md", canonical}:
            raise RuntimeError("another change is active; finish or abandon it before implementing this brief")
        return {"current": active, "source_brief": str(source), "git_action": "not_mutated"}
    if config.paths.mode == "stealth":
        return start_execution(config, brief_or_id)
    return _activate_embedded_change(config, brief_or_id)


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

    if config.paths.mode == "stealth":
        return update_execution(config, "finish")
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


def install_codex(config: ProjectConfig) -> Path:
    """Install a repo-local Codex skill for agent-flow."""

    if config.paths.mode == "stealth":
        raise ValueError(
            "stealth mode does not install repository instructions; use user-level instructions or agent-flow implement"
        )
    skill_dir = config.paths.root / config.adapters.codex.skill_dir
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_path = skill_dir / "SKILL.md"
    skill_path.write_text(
        "\n".join(
            [
                "# agent-flow",
                "",
                "Use this skill when working in a repository initialized with `agent-flow`.",
                "",
                f"Before implementation, PR review work, or PR check fixes, run `{LOCAL_CLI_PATH} agent prompt "
                "implement` and follow its output.",
                f"For clarification work, run `{LOCAL_CLI_PATH} agent prompt clarify` and follow its output.",
                f"Use `{LOCAL_CLI_PATH} agent status`, `{LOCAL_CLI_PATH} agent paths`, and `{LOCAL_CLI_PATH} agent "
                "current` for mechanical state.",
                f"Use `{LOCAL_CLI_PATH} agent validate brief <path>` and the configured quality gates before changing "
                "workflow state.",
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

    if (
        config.paths.mode == "stealth"
        and config.paths.execution_id
        and brief_changed(config)
        and not (
            gate_name == "brief-review"
            and target is not None
            and (config.paths.root / target).parent == config.paths.briefs
        )
    ):
        return _gate_result(gate_name, None, "brief_revision_changed")
    return _stored_gate_status(config, gate_name, target)


def _stored_gate_status(config: ProjectConfig, gate_name: str, target: Path | None) -> dict[str, Any]:
    try:
        record_path = _gate_record_path(config, gate_name, target)
    except ValueError:
        if gate_name != GateName.BRIEF_REVIEW.value:
            raise
        record_path = _gate_record_path(config, gate_name)
    if not record_path.exists():
        return _gate_result(gate_name, None, "no_record")
    record = json.loads(record_path.read_text())
    if record.get("readiness") != "ready":
        return _gate_result(gate_name, record, "not_ready")
    if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
        if any(key not in record for key in ("workspace_fingerprint", "workspace_files", "active_brief_hash")):
            return _gate_result(gate_name, record, "record_outdated")
        try:
            fingerprint, files = _workspace_fingerprint(config)
            active_brief_hash = _active_brief_hash(config)
        except (GitWorkspaceError, OSError) as exc:
            return _gate_result(gate_name, record, "workspace_unfingerprintable", detail=str(exc))
        recorded_files = record["workspace_files"]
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
    return _gate_target_status(config, gate_name, record, target)


def _gate_target_status(
    config: ProjectConfig, gate_name: str, record: dict[str, Any], target: Path | None
) -> dict[str, Any]:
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
            target_hash = hash_file(checked_target) if checked_target.is_file() else None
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
    root = config.paths.root
    git = SubprocessGitAdapter(root)
    gitlinks = git.workspace_gitlinks()
    files = set(git.workspace_files()) | gitlinks.keys()
    files.update(_template_fingerprint_paths(config))
    if config.paths.mode == "stealth":
        files.add(str(config.paths.config))
    hashes: dict[str, str] = {}
    if config.paths.mode == "stealth":
        hashes["@execution"] = hashlib.sha256(json.dumps(explain(config.paths), sort_keys=True).encode()).hexdigest()
        hashes["@head"] = git.workspace_head()
        hashes["@workflow"] = hashlib.sha256(
            (render_prompt(config, "implement") + render_prompt(config, "review")).encode()
        ).hexdigest()
    for relative in sorted(files):
        if (
            relative.startswith(f"{CURRENT_DIR.as_posix()}/")
            or relative.startswith("changes/briefs/.gates/")
            or (relative.startswith(".agent-flow/") and not relative.startswith(".agent-flow/templates/"))
        ):
            continue
        path = root / relative
        digest = (
            _hash_gitlink(root, relative, gitlinks[relative])
            if relative in gitlinks
            else _hash_workspace_path(path, relative)
        )
        if digest is not None:
            hashes[relative] = digest
    aggregate = hashlib.sha256()
    for relative, digest in hashes.items():
        aggregate.update(relative.encode("utf-8", "surrogateescape") + b"\0" + digest.encode() + b"\n")
    return aggregate.hexdigest(), hashes


def _template_fingerprint_paths(config: ProjectConfig) -> set[str]:
    files: set[str] = set()
    if config.paths.templates.exists():
        for directory, child_dirs, child_files in os.walk(
            config.paths.templates, followlinks=False, onerror=_raise_walk_error
        ):
            for name in (*child_dirs, *child_files):
                path = Path(directory) / name
                if path.is_file() or path.is_symlink():
                    files.add(
                        str(path) if config.paths.mode == "stealth" else path.relative_to(config.paths.root).as_posix()
                    )
    return files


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
    config: ProjectConfig, gate_name: str, target: Path, review_agent_id: str, readiness: str = "ready"
) -> Path:
    """Record a clean quality gate for a target file."""

    if (
        config.paths.mode == "stealth"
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
    if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
        try:
            target_hash = _hash_workspace_path(target, str(target))
            if target_hash is None:
                raise OSError(f"{target}: file missing")
        except OSError as exc:
            raise RuntimeError(f"workspace_unfingerprintable: {exc}") from exc
    else:
        target_hash = hash_file(target)
    record: dict[str, Any] = {
        "gate": gate_name,
        "target": recorded_target,
        "target_hash": target_hash,
        "review_agent_id": review_agent_id,
        "readiness": readiness,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
        try:
            fingerprint, files = _workspace_fingerprint(config)
            active_brief_hash = _active_brief_hash(config)
        except (GitWorkspaceError, OSError) as exc:
            raise RuntimeError(f"workspace_unfingerprintable: {exc}") from exc
        record["workspace_fingerprint"] = fingerprint
        record["workspace_files"] = files
        record["active_brief_hash"] = active_brief_hash
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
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
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return path


def workbook_append(config: ProjectConfig, kind: str, title: str, body: str = "") -> Path:
    """Append a summarized workbook entry."""

    if config.paths.mode == "stealth":
        require_execution_branch(config)
    workbook = _ensure_workbook(config)
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    sections = WORKBOOK_SECTIONS.get(kind, ())
    section_text = "".join(f"#### {heading}\n\n" for heading in sections)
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

    if config.paths.mode == "stealth":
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
    artifact = config.paths.agent_flow_dir / EMBEDDED_ARTIFACT_NAME
    if config.paths.mode == "embedded" and (not artifact.is_file() or not zipfile.is_zipfile(artifact)):
        errors.append(
            ValidationMessage(
                "embedded_cli_invalid", f"embedded CLI artifact is missing or invalid: {artifact}", str(artifact)
            )
        )
    wrapper = config.paths.agent_flow_dir / LOCAL_CLI_NAME
    if config.paths.mode == "embedded" and (not wrapper.is_file() or not os.access(wrapper, os.X_OK)):
        errors.append(
            ValidationMessage(
                "embedded_wrapper_invalid", f"embedded CLI wrapper is missing or unusable: {wrapper}", str(wrapper)
            )
        )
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
    for doc_id, paths in config.canonical_docs.items():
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
    if config.paths.mode == "stealth":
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


def adapter_settings(config: ProjectConfig, provider: str) -> tuple[str, list[str], str]:
    """Return the configured command, extra arguments, and launch mode for one provider."""

    settings = config.adapters.claude if provider == "claude" else config.adapters.codex
    return settings.command, list(settings.args), settings.mode


def add_dir_args(directories: Iterable[Path | None]) -> list[str]:
    """Return provider arguments that grant an owner launch access to directories outside the checkout."""

    return [arg for directory in directories for arg in ("--add-dir", str(directory))]


def launch_plan(config: ProjectConfig, brief_path: Path | None = None, provider: str | None = None) -> dict[str, Any]:
    """Return the configured adapter invocation without running it."""

    name = resolve_provider(provider, os.environ, config)
    command, extra_args, adapter_mode = adapter_settings(config, name)
    if config.paths.mode == "stealth":
        extra_args.extend(
            add_dir_args(
                dict.fromkeys((config.paths.project_store, config.paths.local_state, config.paths.config.parent))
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


def gate_review_plan(config: ProjectConfig, gate_name: str, agent: str | None = None) -> dict[str, Any]:
    """Return the configured isolated reviewer invocation for a quality gate."""

    try:
        gate = GateName(gate_name)
    except ValueError as exc:
        known_gates = ", ".join(item.value for item in GateName)
        raise ValueError(f"unknown quality gate {gate_name!r}; expected one of: {known_gates}") from exc
    plan = _review_plan(config, "review-brief" if gate is GateName.BRIEF_REVIEW else "review", agent)
    return {**plan, "gate": gate.value}


def alignment_review_plan(config: ProjectConfig, agent: str | None = None) -> dict[str, Any]:
    """Return a standalone repository review against configured canonical docs."""

    if not any(config.canonical_docs.values()):
        raise ValueError("alignment-review requires documentation paths configured under canonical_docs.<id>.paths")
    return _review_plan(config, "alignment-review", agent)


def _review_plan(config: ProjectConfig, prompt_mode: str, agent: str | None) -> dict[str, Any]:
    """Resolve the shared read-only provider invocation and canned review prompt."""

    provider = agent if agent is not None else config.review.provider
    if provider not in PROVIDERS:
        raise ValueError(f"unknown review agent: {provider!r}; expected codex or claude")
    is_codex_alignment = prompt_mode == "alignment-review" and provider == "codex"
    settings: ReviewerSettings = config.alignment_review if is_codex_alignment else getattr(config.review, provider)
    model = (settings.model or "").strip()
    if not model:
        raise RuntimeError(f"review.{provider}.model is required when {provider.capitalize()} is selected")
    effort = settings.effort.strip() if settings.effort is not None else None
    command, extra_args, _ = adapter_settings(config, provider)
    if prompt_mode == "alignment-review" and provider == "claude":
        reject_review_arguments(extra_args, provider, {"--json-schema"})
    if resolve_executable(command, config.paths.root) is None:
        raise RuntimeError(f"configured {provider} command not found: {command}")

    return {
        "adapter": provider,
        "command": command,
        "args": (
            codex_review_args(extra_args, model, effort, delegation=True)
            if is_codex_alignment
            else PROVIDERS[provider].review_args(extra_args, model, effort)
        ),
        "model": model,
        "prompt": render_prompt(config, prompt_mode),
        "reasoning_effort": effort,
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
                "  for candidate in python3.13 python3.12 python3; do",
                '    if command -v "$candidate" >/dev/null 2>&1; then',
                '      PYTHON_BIN="$candidate"',
                "      break",
                "    fi",
                "  done",
                "fi",
                "",
                'if [ -z "$PYTHON_BIN" ]; then',
                '  echo "agent-flow requires Python 3.12 or newer, but no Python interpreter was found." >&2',
                "  exit 1",
                "fi",
                "",
                "if ! \"$PYTHON_BIN\" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)'",
                "then",
                '  PYTHON_VERSION=$("$PYTHON_BIN" -c \'import sys; print(".".join(map(str, sys.version_info[:3])))\')',
                '  echo "agent-flow requires Python 3.12 or newer; $PYTHON_BIN is Python $PYTHON_VERSION." >&2',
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
        if child.is_file() and child.name in {EMBEDDED_ARTIFACT_NAME, LOCAL_CLI_NAME}:
            continue
        if child.is_dir() and child.name == "templates":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def _install_embedded_artifact(source: Path, destination: Path) -> None:
    if destination.exists() and (
        source.resolve() == destination.resolve() or hash_file(source) == hash_file(destination)
    ):
        return
    shutil.copy2(source, destination)


def _build_embedded_artifact() -> Path:
    """Build the embedded zipapp once per process, or reuse the running one."""

    global _EMBEDDED_ARTIFACT_CACHE
    running_artifact = _running_embedded_artifact()
    if running_artifact:
        return running_artifact
    if _EMBEDDED_ARTIFACT_CACHE and _EMBEDDED_ARTIFACT_CACHE.exists():
        return _EMBEDDED_ARTIFACT_CACHE
    with tempfile.TemporaryDirectory(prefix="agent-flow-zipapp-") as tmp:
        staging = Path(tmp) / "app"
        staging.mkdir()
        for package in ("agent_flow", *EMBEDDED_DEPENDENCY_PACKAGES):
            _copy_import_package(package, staging)
        from agent_flow.harness import manifest_source

        (staging / "agent_flow" / "assets" / "tool-manifest.toml").write_bytes(manifest_source().read_bytes())
        (staging / "__main__.py").write_text(EMBEDDED_MAIN)
        descriptor, name = tempfile.mkstemp(prefix=f"agent-flow-{__version__}-", suffix=f"-{EMBEDDED_ARTIFACT_NAME}")
        os.close(descriptor)
        target = Path(name)
        _write_zipapp(staging, target)
    _EMBEDDED_ARTIFACT_CACHE = target
    return target


def _write_zipapp(staging: Path, target: Path) -> None:
    """Write a reproducible executable zipapp: fixed entry timestamps and sorted entry names."""

    with target.open("wb") as stream:
        stream.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(path for path in staging.rglob("*") if path.is_file()):
                info = zipfile.ZipInfo(path.relative_to(staging).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, path.read_bytes())
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _running_embedded_artifact() -> Path | None:
    file_path = str(Path(__file__))
    marker = f"{EMBEDDED_ARTIFACT_NAME}/"
    if marker not in file_path:
        return None
    archive = Path(file_path.split(marker, 1)[0] + EMBEDDED_ARTIFACT_NAME)
    return archive if archive.exists() else None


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
        gitignore.write_text("\n".join(lines).rstrip() + "\n")


def current_is_gitignored(config: ProjectConfig) -> bool:
    """Check whether the current workspace is listed in .gitignore."""

    return config.paths.mode == "stealth" or _gitignore_lists(config, config.paths.current)


def _gitignore_entry(config: ProjectConfig, path: Path) -> str:
    return path.relative_to(config.paths.root).as_posix().rstrip("/") + "/"


def _gitignore_lists(config: ProjectConfig, path: Path) -> bool:
    gitignore = config.paths.root / ".gitignore"
    if not gitignore.exists():
        return False
    return _gitignore_entry(config, path) in gitignore.read_text().splitlines()


def update_agents_md_instruction(config: ProjectConfig) -> None:
    """Idempotently add or update the AGENTS.md workflow nudge."""

    path = config.paths.agents_md
    block = _agents_md_managed_block(config)
    text = path.read_text().rstrip() if path.exists() else ""
    if AGENTS_SNIPPET_START in text and AGENTS_SNIPPET_END in text:
        _write_text_if_changed(path, _replace_marked_agents_block(text, block))
        return

    if AGENTS_SNIPPET_HEADING not in text:
        prefix = f"{text.rstrip()}\n\n" if text.strip() else ""
        _write_text_if_changed(path, f"{prefix}{block}\n")
        return

    _write_text_if_changed(path, _replace_legacy_agents_section(text, block))


def _agents_md_managed_block(config: ProjectConfig) -> str:
    return "\n".join(
        [
            AGENTS_SNIPPET_START,
            AGENTS_SNIPPET_HEADING,
            "",
            AGENTS_SNIPPET_MANAGED_NOTE,
            "",
            AGENTS_SNIPPET_IMPLEMENT_BULLET,
            AGENTS_SNIPPET_CLARIFY_BULLET,
            AGENTS_SNIPPET_END,
        ]
    )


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


def _prune_default_template_copies(template_dir: Path) -> None:
    if not template_dir.exists():
        return
    for path in template_dir.rglob("*"):
        if not path.is_file():
            continue
        if package_template_bytes(str(path.relative_to(template_dir))) == path.read_bytes():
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


def _write_text_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() == text:
        return False
    path.write_text(text)
    return True


def _prompt_context(config: ProjectConfig, mode: str) -> dict[str, Any]:
    configured_surfaces = config.configured_surfaces if config.configured_surfaces is not None else config.surfaces
    return {
        "project_name": config.name,
        "project_flavor": config.flavor,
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
        "canonical_docs": {doc_id: {"paths": list(paths)} for doc_id, paths in config.canonical_docs.items()},
        "test_review": config.test_review,
        "config": config,
    }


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
    workbook = config.paths.current / "WORKBOOK.md"
    if workbook.is_file():
        shutil.copy2(workbook, archive_dir / workbook.name)

    if config.paths.artifacts_registry.exists():
        shutil.copy2(config.paths.artifacts_registry, archive_dir / config.paths.artifacts_registry.name)

    artifacts_dir = config.paths.current / "artifacts"
    if artifacts_dir.exists():
        shutil.copytree(artifacts_dir, archive_dir / "artifacts")

    if config.paths.gate_dir.exists():
        shutil.copytree(config.paths.gate_dir, archive_dir / "gates")


def _gate_record_path(config: ProjectConfig, gate_name: str, target: Path | None = None) -> Path:
    if gate_name == GateName.BRIEF_REVIEW.value and target is not None:
        selected = Path(os.path.abspath(config.paths.root / target))
        if selected == config.paths.current / "CHANGE.md" and selected.is_file():
            return config.paths.gate_dir / "brief-review.json"
        if selected.parent == config.paths.briefs and selected.suffix == ".md" and selected.is_file():
            if config.paths.mode == "stealth":
                assert config.paths.local_state is not None
                return config.paths.local_state / "brief-gates" / f"{selected.stem}.json"
            return config.paths.briefs / ".gates" / f"{selected.stem}.json"
        raise ValueError(f"brief_review_target_invalid: {target}")
    safe_name = gate_name.replace("/", "-")
    return config.paths.gate_dir / f"{safe_name}.json"


def _migrate_queued_brief_gate(config: ProjectConfig) -> None:
    """Move a legacy queued brief review record without replacing a newer per-brief record."""

    if (config.paths.current / "CHANGE.md").exists():
        return
    legacy = config.paths.gate_dir / "brief-review.json"
    if not legacy.is_file():
        return
    try:
        record = json.loads(legacy.read_text())
        target = Path(record["target"])
        destination = _gate_record_path(config, GateName.BRIEF_REVIEW.value, target)
    except (OSError, ValueError, KeyError, TypeError):
        return
    if destination != legacy and not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        legacy.replace(destination)
