"""Workflow operations for agent-flow."""

from __future__ import annotations

import fnmatch
import hashlib
import importlib.metadata
import importlib.util
import json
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
from agent_flow.adapters.git import GitAdapter, GitBranchMutation, SubprocessGitAdapter
from agent_flow.brief import create_brief, read_brief, resolve_brief_path, validate_brief, write_brief
from agent_flow.config import (
    default_config_dict,
    load_config,
    merge_default_config,
    sparse_config_dict,
    validate_prompt_config,
    validate_prompt_config_data,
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
AGENTS_SNIPPET_BULLET = (
    "- Before making implementation changes, checking PR state, addressing PR comments, or running PR checks, "
    "read and follow `prompts/agent-flow-implement.md`."
)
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


def init_project(
    root: Path, *, name: str | None = None, flavor: str = "python-lib", update_agents_md: bool = True
) -> ProjectConfig:
    """Initialize agent-flow project files."""

    project_name = name or root.name
    data = default_config_dict(project_name, flavor)
    data["instructions"]["update_agents_md"] = update_agents_md
    return sync_project(root, base_config=data)


def sync_project(root: Path, *, base_config: dict[str, Any] | None = None) -> ProjectConfig:
    """Refresh project-local agent-flow managed files and embedded CLI."""

    root = root.resolve()
    existing_data = _read_existing_config(root)
    seed = existing_data or base_config or default_config_dict(root.name, "python-lib")
    project = seed.get("project", {})
    project_name = str(project.get("name", root.name))
    flavor = str(project.get("flavor", "python-lib"))
    defaults = default_config_dict(project_name, flavor)
    if base_config:
        defaults = merge_default_config(defaults, base_config)
    data = merge_default_config(defaults, existing_data) if existing_data else defaults
    _raise_for_prompt_config_validation(validate_prompt_config_data(root, data))

    cached_artifact = _build_embedded_artifact()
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
    ensure_current_gitignored(config)
    render_prompts(config)
    update_pyproject_metadata(config)
    if config.update_agents_md:
        update_agents_md_instruction(config)
    return config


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

    current_change = current(config)
    briefs = sorted(str(path.relative_to(config.paths.root)) for path in config.paths.briefs.glob("*.md"))
    return {
        "project": {"name": config.name, "flavor": config.flavor},
        "paths": paths_dict(config),
        "briefs": briefs,
        "current": current_change,
        "checks": {
            "config_exists": config.paths.config.exists(),
            "prompts_exist": all((config.paths.prompts / f"agent-flow-{name}.md").exists() for name in PROMPT_NAMES),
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
    for name in PROMPT_NAMES:
        path = config.paths.prompts / f"agent-flow-{name}.md"
        if not path.exists():
            errors.append(ValidationMessage("prompt_missing", f"missing rendered prompt: {path}", str(path)))
    if not current_is_gitignored(config):
        warnings.append(
            ValidationMessage(
                "current_not_gitignored", "changes/current is not ignored by .gitignore", str(config.paths.current)
            )
        )
    return ValidationResult(ok=not errors, errors=errors, warnings=warnings)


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
        if child.is_file() and child.name in {EMBEDDED_ARTIFACT_NAME, LOCAL_CLI_NAME}:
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


def update_agents_md_instruction(config: ProjectConfig) -> None:
    """Idempotently add or update the AGENTS.md workflow nudge."""

    path = config.paths.agents_md
    text = path.read_text().rstrip() if path.exists() else ""
    block = _agents_md_managed_block()
    if AGENTS_SNIPPET_START in text and AGENTS_SNIPPET_END in text:
        _write_text_if_changed(path, _replace_marked_agents_block(text, block))
        return

    if AGENTS_SNIPPET_HEADING not in text:
        prefix = f"{text.rstrip()}\n\n" if text.strip() else ""
        _write_text_if_changed(path, f"{prefix}{block}\n")
        return

    _write_text_if_changed(path, _replace_legacy_agents_section(text, block))


def _agents_md_managed_block() -> str:
    return "\n".join(
        [
            AGENTS_SNIPPET_START,
            AGENTS_SNIPPET_HEADING,
            "",
            AGENTS_SNIPPET_MANAGED_NOTE,
            "",
            AGENTS_SNIPPET_BULLET,
            AGENTS_SNIPPET_CONFIG_BULLET,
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
