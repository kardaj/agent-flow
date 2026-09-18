"""Configuration loading and writing."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from agent_flow.flavors import FLAVOR_SURFACES, SURFACE_CATALOG, default_surfaces_for_flavor
from agent_flow.models import ProjectConfig, ProjectPaths, ValidationMessage, ValidationResult

_MISSING = object()

_ALWAYS_PERSISTED_CONFIG_PATHS = (
    ("project", "name"),
    ("project", "flavor"),
    ("surfaces", "enabled"),
)

_PERSISTED_CONFIG_PATHS = (
    *_ALWAYS_PERSISTED_CONFIG_PATHS,
    ("installation", "mode"),
    ("workflow", "briefs_dir"),
    ("workflow", "current_dir"),
    ("workflow", "done_dir"),
    ("workflow", "sequence_digits"),
    ("workflow", "start_launches_agent"),
    ("workflow", "workbook_required_for_managed_changes"),
    ("workflow", "workbook_required_for_ad_hoc_tasks"),
    ("archive", "include"),
    ("archive", "include_if_exists"),
    ("archive", "exclude"),
    ("brief_review", "prompt_path"),
    ("review", "diff", "base_branch"),
    ("review", "diff", "prompt_path"),
    ("quality_gate", "review_agent_model"),
    ("quality_gate", "review_agent_reasoning_effort"),
    ("quality_gate", "review_agent"),
    ("quality_gate", "providers", "codex", "model"),
    ("quality_gate", "providers", "codex", "reasoning_effort"),
    ("quality_gate", "providers", "claude", "model"),
    ("quality_gate", "providers", "claude", "reasoning_effort"),
    ("quality_gate", "mode"),
    ("quality_gate", "on_unavailable"),
    ("templates", "rendered_prompts_dir"),
    ("instructions", "update_agents_md"),
    ("instructions", "agents_md_mode"),
    ("instructions", "agents_md_source_path"),
    ("instructions", "agents_md_path"),
    ("instructions", "implementation_prompt_path"),
    ("integration", "update_pyproject"),
    ("integration", "manage_gitignore"),
    ("integration", "require_generated_files_ignored"),
    ("adapters", "codex", "enabled"),
    ("adapters", "codex", "command"),
    ("adapters", "codex", "args"),
    ("adapters", "codex", "mode"),
    ("adapters", "codex", "skill_dir"),
    ("adapters", "claude", "enabled"),
    ("adapters", "claude", "command"),
    ("adapters", "claude", "args"),
    ("git", "enabled"),
    ("git", "trunk_branch"),
    ("git", "branch_prefix"),
    ("git", "create_branch_on_start"),
    ("git", "merge_on_finish"),
)
_ALWAYS_PERSISTED_CONFIG_PATH_SET = set(_ALWAYS_PERSISTED_CONFIG_PATHS)
_ADAPTER_MODES = {"interactive", "exec"}
_PATH_FIELDS = (
    ("workflow", "briefs_dir"),
    ("workflow", "current_dir"),
    ("workflow", "done_dir"),
    ("brief_review", "prompt_path"),
    ("review", "diff", "prompt_path"),
    ("templates", "rendered_prompts_dir"),
    ("instructions", "agents_md_path"),
    ("instructions", "agents_md_source_path"),
    ("instructions", "implementation_prompt_path"),
    ("adapters", "codex", "skill_dir"),
)
_ATX_HEADING_PATTERN = re.compile(r"^\s{0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
_SETEXT_HEADING_PATTERN = re.compile(r"^\s{0,3}(=+|-+)\s*$")


def default_config_dict(project_name: str, flavor: str) -> dict[str, Any]:
    """Return default project config as nested dictionaries."""

    enabled_surfaces = default_surfaces_for_flavor(flavor)
    return {
        "project": {"name": project_name, "flavor": flavor},
        "installation": {"mode": "shared"},
        "workflow": {
            "single_current_change": True,
            "briefs_dir": "changes/briefs",
            "current_dir": "changes/current",
            "done_dir": "changes/done",
            "sequence_digits": 4,
            "start_launches_agent": True,
            "workbook_required_for_managed_changes": True,
            "workbook_required_for_ad_hoc_tasks": False,
        },
        "archive": {
            "include": ["CHANGE.md", "SUMMARY.md", "artifacts/**"],
            "include_if_exists": ["WORKBOOK.md"],
            "exclude": ["notes/tmp/**", "logs/raw/**", "*.scratch.md"],
        },
        "brief_review": {"prompt_path": "prompts/agent-flow-review-brief.md"},
        "review": {"diff": {"base_branch": "develop", "prompt_path": "prompts/agent-flow-review.md"}},
        "quality_gate": {
            "review_agent": "codex",
            "review_agent_model": "gpt-5.5",
            "review_agent_reasoning_effort": "high",
            "mode": "diff-review",
            "on_unavailable": "block",
        },
        "surfaces": {"enabled": enabled_surfaces, "catalog": _surface_catalog_config()},
        "templates": {
            "engine": "jinja",
            "prompt_profile": "behavior-first",
            "rendered_prompts_dir": "prompts",
            "prompt_prefix": "agent-flow-",
        },
        "instructions": {
            "update_agents_md": True,
            "agents_md_mode": "managed_block",
            "agents_md_source_path": "AGENTS.md",
            "agents_md_path": "AGENTS.md",
            "implementation_prompt_path": "prompts/agent-flow-implement.md",
        },
        "integration": {
            "update_pyproject": True,
            "manage_gitignore": True,
            "require_generated_files_ignored": False,
        },
        "adapters": {
            "codex": {
                "enabled": True,
                "command": "codex",
                "args": [],
                "mode": "interactive",
                "start_mode": "implement",
                "skill_dir": ".agents/skills/agent-flow",
                "install_global_prompts": False,
                "global_prompts_dir": "~/.codex/prompts",
            },
            "claude": {"enabled": False, "command": "claude", "args": [], "commands_dir": ".claude/commands"},
        },
        "git": {
            "enabled": True,
            "trunk_branch": "develop",
            "branch_prefix": "change/",
            "create_branch_on_start": True,
            "merge_on_finish": True,
        },
        "canonical_docs": {
            "architecture": {
                "paths": ["ARCHITECTURE.md"],
            },
            "behaviors": {
                "paths": ["docs/behaviors.md"],
            },
            "testing": {
                "paths": ["docs/testing.md"],
            },
        },
    }


def merge_default_config(defaults: dict[str, Any], existing: dict[str, Any]) -> dict[str, Any]:
    """Return defaults recursively overlaid with existing project values."""

    merged: dict[str, Any] = {}
    for key, value in defaults.items():
        if isinstance(value, dict):
            existing_value = existing.get(key, {})
            if isinstance(existing_value, dict):
                merged[key] = merge_default_config(value, existing_value)
            else:
                merged[key] = value
        else:
            merged[key] = value
    for key, value in existing.items():
        if key not in merged:
            merged[key] = value
        elif isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = merge_default_config(merged[key], value)
        else:
            merged[key] = value
    return merged


def sparse_config_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Return the durable project config without generated defaults."""

    project = data.get("project", {})
    project_name = str(project.get("name", ""))
    flavor = str(project.get("flavor", "python-lib"))
    defaults = default_config_dict(project_name, flavor)
    sparse: dict[str, Any] = {}
    for path in _PERSISTED_CONFIG_PATHS:
        value = _get_nested(data, path)
        if value is _MISSING:
            if path not in _ALWAYS_PERSISTED_CONFIG_PATH_SET:
                continue
            value = _get_nested(defaults, path)
        default = _get_nested(defaults, path)
        if path in _ALWAYS_PERSISTED_CONFIG_PATH_SET or value != default:
            _set_nested(sparse, path, value)

    known_roots = set(defaults)
    for key, value in data.items():
        if key not in known_roots and key not in sparse:
            sparse[key] = value
    _preserve_canonical_docs_when_changed(sparse, data, defaults)
    if data.get("installation", {}).get("mode") == "local":
        for path in (
            ("installation", "mode"),
            ("instructions", "update_agents_md"),
            ("instructions", "agents_md_mode"),
            ("instructions", "agents_md_source_path"),
            ("instructions", "agents_md_path"),
            ("integration", "update_pyproject"),
            ("integration", "manage_gitignore"),
            ("integration", "require_generated_files_ignored"),
            ("git", "enabled"),
        ):
            _set_nested(sparse, path, _get_nested(data, path))
    return sparse


def _preserve_known_root_when_changed(
    sparse: dict[str, Any], data: dict[str, Any], defaults: dict[str, Any], key: str
) -> None:
    value = data.get(key, _MISSING)
    if value is not _MISSING and value != defaults.get(key):
        sparse[key] = value


def _preserve_canonical_docs_when_changed(
    sparse: dict[str, Any], data: dict[str, Any], defaults: dict[str, Any]
) -> None:
    value = data.get("canonical_docs", _MISSING)
    if value is _MISSING:
        return
    if _strip_legacy_canonical_doc_fields(value) != defaults.get("canonical_docs"):
        sparse["canonical_docs"] = value


def _strip_legacy_canonical_doc_fields(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    stripped: dict[str, Any] = {}
    for doc_id, doc in value.items():
        if not isinstance(doc, dict):
            stripped[doc_id] = doc
            continue
        stripped[doc_id] = {key: doc_value for key, doc_value in doc.items() if key not in {"inject_into", "optional"}}
    return stripped


def _get_nested(data: dict[str, Any], path: tuple[str, ...]) -> Any:
    current: Any = data
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return _MISSING
        current = current[key]
    return current


def _set_nested(data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    current = data
    for key in path[:-1]:
        child = current.setdefault(key, {})
        if not isinstance(child, dict):
            child = {}
            current[key] = child
        current = child
    current[path[-1]] = value


def _surface_catalog_config() -> dict[str, dict[str, object]]:
    return {
        surface_id: {"label": surface.label, "aliases": list(surface.aliases)}
        for surface_id, surface in SURFACE_CATALOG.items()
    }


def load_config(root: Path) -> ProjectConfig:
    """Load project config from ``root/agent-flow.config``."""

    config_path = root / "agent-flow.config"
    legacy_config_path = root / ".agent-flow" / "config.toml"
    if not config_path.exists():
        if legacy_config_path.exists():
            data = tomllib.loads(legacy_config_path.read_text())
        else:
            data = default_config_dict(root.name, "python-lib")
    else:
        data = tomllib.loads(config_path.read_text())

    return _project_config_from_data(root, data)


def _project_config_from_data(root: Path, data: dict[str, Any]) -> ProjectConfig:
    project = data.get("project", {})
    workflow = data.get("workflow", {})
    templates = data.get("templates", {})
    instructions = data.get("instructions", {})
    archive = data.get("archive", {})
    surfaces = data.get("surfaces", {})
    installation = data.get("installation", {})
    integration = data.get("integration", {})
    git = data.get("git", {})
    codex = data.get("adapters", {}).get("codex", {})

    flavor = str(project.get("flavor", "python-lib"))
    paths = ProjectPaths.from_root(
        root,
        briefs_dir=str(workflow.get("briefs_dir", "changes/briefs")),
        current_dir=str(workflow.get("current_dir", "changes/current")),
        done_dir=str(workflow.get("done_dir", "changes/done")),
        prompts_dir=str(templates.get("rendered_prompts_dir", "prompts")),
        agents_md_path=str(instructions.get("agents_md_path", "AGENTS.md")),
    )

    return ProjectConfig(
        name=str(project.get("name", root.name)),
        flavor=flavor,
        paths=paths,
        sequence_digits=int(workflow.get("sequence_digits", 4)),
        start_launches_agent=bool(workflow.get("start_launches_agent", True)),
        workbook_required_for_managed_changes=bool(workflow.get("workbook_required_for_managed_changes", True)),
        workbook_required_for_ad_hoc_tasks=bool(workflow.get("workbook_required_for_ad_hoc_tasks", False)),
        archive_include=list(archive.get("include", ["CHANGE.md", "SUMMARY.md", "artifacts/**"])),
        archive_include_if_exists=list(archive.get("include_if_exists", ["WORKBOOK.md"])),
        archive_exclude=list(archive.get("exclude", ["notes/tmp/**", "logs/raw/**", "*.scratch.md"])),
        enabled_surfaces=list(surfaces.get("enabled", default_surfaces_for_flavor(flavor))),
        installation_mode=str(installation.get("mode", "shared")),
        update_agents_md=bool(instructions.get("update_agents_md", True)),
        agents_md_mode=str(instructions.get("agents_md_mode", "managed_block")),
        agents_md_source_path=str(instructions.get("agents_md_source_path", "AGENTS.md")),
        implementation_prompt_path=str(
            instructions.get("implementation_prompt_path", "prompts/agent-flow-implement.md")
        ),
        update_pyproject=bool(integration.get("update_pyproject", True)),
        manage_gitignore=bool(integration.get("manage_gitignore", True)),
        require_generated_files_ignored=bool(integration.get("require_generated_files_ignored", False)),
        git_enabled=bool(git.get("enabled", True)),
        trunk_branch=str(git.get("trunk_branch", "develop")),
        branch_prefix=str(git.get("branch_prefix", "change/")),
        create_branch_on_start=bool(git.get("create_branch_on_start", True)),
        merge_on_finish=bool(git.get("merge_on_finish", True)),
        codex_enabled=bool(codex.get("enabled", True)),
        codex_command=str(codex.get("command", "codex")),
        codex_args=list(codex.get("args", [])),
        codex_mode=str(codex.get("mode", "interactive")),
        codex_skill_dir=str(codex.get("skill_dir", ".agents/skills/agent-flow")),
        raw=data,
    )


def validate_config(
    current_config: ProjectConfig,
    intended_path: Path,
    *,
    allow_initial_flavor_change: bool = False,
    review_agent: str | None = None,
) -> ValidationResult:
    """Validate an intended config file without modifying the current config."""

    errors: list[ValidationMessage] = []
    try:
        intended_text = intended_path.read_text()
    except FileNotFoundError:
        return ValidationResult(
            ok=False,
            errors=[
                ValidationMessage(
                    "config_intended_missing", f"intended config does not exist: {intended_path}", str(intended_path)
                )
            ],
        )
    try:
        intended = tomllib.loads(intended_text)
    except tomllib.TOMLDecodeError as exc:
        return ValidationResult(
            ok=False,
            errors=[
                ValidationMessage(
                    "config_toml_invalid", f"intended config is not valid TOML: {exc}", str(intended_path)
                )
            ],
        )

    project = _table(intended, "project", errors, intended_path)
    flavor = project.get("flavor", "python-lib") if isinstance(project, dict) else "python-lib"
    if not isinstance(flavor, str) or flavor not in FLAVOR_SURFACES:
        errors.append(
            ValidationMessage(
                "project_flavor_invalid",
                f"project.flavor must be one of {', '.join(sorted(FLAVOR_SURFACES))}",
                "project.flavor",
            )
        )
    elif not allow_initial_flavor_change and flavor != current_config.flavor:
        errors.append(
            ValidationMessage(
                "project_flavor_change",
                "project.flavor changes are not valid configure edits for an initialized project",
                "project.flavor",
            )
        )

    name = project.get("name", "") if isinstance(project, dict) else ""
    if "name" in project and (not isinstance(name, str) or not name.strip()):
        errors.append(
            ValidationMessage("project_name_invalid", "project.name must be a non-empty string", "project.name")
        )

    _validate_surfaces(intended, errors)
    _validate_workflow(intended, errors)
    _validate_archive(intended, errors)
    _validate_installation(intended, errors)
    _validate_instructions_and_integration(intended, errors)
    _validate_adapters(intended, errors)
    _validate_reviewers(intended, errors, review_agent)
    _validate_canonical_docs(intended, errors)
    errors.extend(validate_prompt_config_data(current_config.paths.root, intended).errors)
    _validate_git(intended, errors)
    _validate_paths(intended, errors)

    if not errors:
        try:
            _project_config_from_data(current_config.paths.root, intended)
        except (TypeError, ValueError) as exc:
            errors.append(
                ValidationMessage("config_load_invalid", f"intended config cannot be loaded: {exc}", str(intended_path))
            )
    return ValidationResult(ok=not errors, errors=errors)


def _table(data: dict[str, Any], key: str, errors: list[ValidationMessage], path: Path) -> dict[str, Any]:
    value = data.get(key, {})
    if isinstance(value, dict):
        return value
    errors.append(ValidationMessage("config_table_invalid", f"{key} must be a TOML table", str(path)))
    return {}


def _validate_surfaces(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    surfaces = data.get("surfaces", {})
    if not isinstance(surfaces, dict):
        errors.append(ValidationMessage("config_table_invalid", "surfaces must be a TOML table", "surfaces"))
        return
    enabled = surfaces.get("enabled")
    if enabled is None:
        return
    if not isinstance(enabled, list) or not all(isinstance(surface, str) for surface in enabled):
        errors.append(
            ValidationMessage(
                "surfaces_enabled_invalid", "surfaces.enabled must be a list of surface ids", "surfaces.enabled"
            )
        )
        return
    invalid = sorted(surface for surface in enabled if surface not in SURFACE_CATALOG)
    if invalid:
        errors.append(
            ValidationMessage(
                "surface_id_invalid",
                f"surfaces.enabled contains unknown surface ids: {', '.join(invalid)}",
                "surfaces.enabled",
            )
        )


def _validate_workflow(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    workflow = data.get("workflow", {})
    if not isinstance(workflow, dict):
        errors.append(ValidationMessage("config_table_invalid", "workflow must be a TOML table", "workflow"))
        return
    sequence_digits = workflow.get("sequence_digits")
    if sequence_digits is not None and (
        isinstance(sequence_digits, bool) or not isinstance(sequence_digits, int) or sequence_digits <= 0
    ):
        errors.append(
            ValidationMessage(
                "sequence_digits_invalid",
                "workflow.sequence_digits must be a positive integer",
                "workflow.sequence_digits",
            )
        )
    for key in (
        "start_launches_agent",
        "workbook_required_for_managed_changes",
        "workbook_required_for_ad_hoc_tasks",
    ):
        if key in workflow and not isinstance(workflow[key], bool):
            errors.append(ValidationMessage("boolean_invalid", f"workflow.{key} must be a boolean", f"workflow.{key}"))


def _validate_archive(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    archive = data.get("archive", {})
    if not isinstance(archive, dict):
        errors.append(ValidationMessage("config_table_invalid", "archive must be a TOML table", "archive"))
        return
    for key in ("include", "include_if_exists", "exclude"):
        value = archive.get(key)
        if value is not None and (not isinstance(value, list) or not all(isinstance(item, str) for item in value)):
            errors.append(
                ValidationMessage("string_list_invalid", f"archive.{key} must be a list of strings", f"archive.{key}")
            )


def _validate_installation(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    installation = data.get("installation", {})
    if not isinstance(installation, dict):
        errors.append(ValidationMessage("config_table_invalid", "installation must be a TOML table", "installation"))
        return
    mode = installation.get("mode", "shared")
    if mode not in {"shared", "local"}:
        errors.append(
            ValidationMessage(
                "installation_mode_invalid",
                "installation.mode must be one of local, shared",
                "installation.mode",
            )
        )


def _validate_instructions_and_integration(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    instructions = data.get("instructions", {})
    integration = data.get("integration", {})
    if not isinstance(instructions, dict):
        errors.append(ValidationMessage("config_table_invalid", "instructions must be a TOML table", "instructions"))
        return
    if not isinstance(integration, dict):
        errors.append(ValidationMessage("config_table_invalid", "integration must be a TOML table", "integration"))
        return
    _validate_instructions(instructions, errors)
    _validate_integration(integration, errors)
    _validate_local_config_contract(data, instructions, integration, errors)


def _validate_instructions(instructions: dict[str, Any], errors: list[ValidationMessage]) -> None:
    if "update_agents_md" in instructions and not isinstance(instructions["update_agents_md"], bool):
        errors.append(
            ValidationMessage(
                "boolean_invalid",
                "instructions.update_agents_md must be a boolean",
                "instructions.update_agents_md",
            )
        )
    agents_md_mode = instructions.get("agents_md_mode", "managed_block")
    if agents_md_mode not in {"managed_block", "generated_override"}:
        errors.append(
            ValidationMessage(
                "agents_md_mode_invalid",
                "instructions.agents_md_mode must be one of generated_override, managed_block",
                "instructions.agents_md_mode",
            )
        )


def _validate_integration(integration: dict[str, Any], errors: list[ValidationMessage]) -> None:
    for key in ("update_pyproject", "manage_gitignore", "require_generated_files_ignored"):
        if key in integration and not isinstance(integration[key], bool):
            errors.append(
                ValidationMessage("boolean_invalid", f"integration.{key} must be a boolean", f"integration.{key}")
            )


def _validate_local_config_contract(
    data: dict[str, Any],
    instructions: dict[str, Any],
    integration: dict[str, Any],
    errors: list[ValidationMessage],
) -> None:
    installation = data.get("installation", {})
    if not isinstance(installation, dict) or installation.get("mode", "shared") != "local":
        return
    git = data.get("git", {})
    local_requirements = {
        "instructions.update_agents_md": instructions.get("update_agents_md", True) is True,
        "instructions.agents_md_mode": instructions.get("agents_md_mode", "managed_block") == "generated_override",
        "integration.update_pyproject": integration.get("update_pyproject", True) is False,
        "integration.manage_gitignore": integration.get("manage_gitignore", True) is False,
        "integration.require_generated_files_ignored": integration.get("require_generated_files_ignored", False)
        is True,
        "git.enabled": isinstance(git, dict) and git.get("enabled", True) is False,
    }
    for path, valid in local_requirements.items():
        if not valid:
            errors.append(
                ValidationMessage(
                    "local_installation_contract_invalid",
                    f"{path} is incompatible with installation.mode = local",
                    path,
                )
            )
    source = instructions.get("agents_md_source_path", "AGENTS.md")
    output = instructions.get("agents_md_path", "AGENTS.md")
    if isinstance(source, str) and isinstance(output, str) and Path(source) == Path(output):
        errors.append(
            ValidationMessage(
                "agents_md_paths_equal",
                "instructions.agents_md_source_path and instructions.agents_md_path must differ in local mode",
                "instructions.agents_md_path",
            )
        )


def _validate_adapters(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    adapters = data.get("adapters", {})
    if not isinstance(adapters, dict):
        errors.append(ValidationMessage("config_table_invalid", "adapters must be a TOML table", "adapters"))
        return
    for provider in ("codex", "claude"):
        _validate_adapter(adapters.get(provider, {}), provider, errors)


def _validate_adapter(codex: Any, provider: str, errors: list[ValidationMessage]) -> None:
    path = f"adapters.{provider}"
    if not isinstance(codex, dict):
        errors.append(ValidationMessage("config_table_invalid", f"{path} must be a TOML table", path))
        return
    mode = codex.get("mode")
    if provider == "codex" and mode is not None and (not isinstance(mode, str) or mode not in _ADAPTER_MODES):
        errors.append(
            ValidationMessage(
                "adapter_mode_invalid",
                f"{path}.mode must be one of {', '.join(sorted(_ADAPTER_MODES))}",
                f"{path}.mode",
            )
        )
    if "enabled" in codex and not isinstance(codex["enabled"], bool):
        errors.append(ValidationMessage("boolean_invalid", f"{path}.enabled must be a boolean", f"{path}.enabled"))
    if "command" in codex and (not isinstance(codex["command"], str) or not codex["command"].strip()):
        errors.append(
            ValidationMessage(
                "adapter_command_invalid", f"{path}.command must be a non-empty string", f"{path}.command"
            )
        )
    args = codex.get("args")
    if args is not None and (not isinstance(args, list) or not all(isinstance(arg, str) for arg in args)):
        errors.append(
            ValidationMessage("adapter_args_invalid", f"{path}.args must be a list of strings", f"{path}.args")
        )


def _validate_reviewers(data: dict[str, Any], errors: list[ValidationMessage], review_agent: str | None = None) -> None:
    quality_gate = data.get("quality_gate", {})
    if not isinstance(quality_gate, dict):
        errors.append(ValidationMessage("config_table_invalid", "quality_gate must be a TOML table", "quality_gate"))
        return
    selected = quality_gate.get("review_agent", "codex")
    if selected not in ("codex", "claude"):
        errors.append(
            ValidationMessage(
                "review_agent_invalid", "quality_gate.review_agent must be codex or claude", "quality_gate.review_agent"
            )
        )
    for key in ("review_agent_model", "review_agent_reasoning_effort"):
        if key in quality_gate and (not isinstance(quality_gate[key], str) or not quality_gate[key].strip()):
            errors.append(
                ValidationMessage(
                    "string_invalid", f"quality_gate.{key} must be a non-empty string", f"quality_gate.{key}"
                )
            )
    providers = quality_gate.get("providers", {})
    if not isinstance(providers, dict):
        errors.append(
            ValidationMessage(
                "config_table_invalid", "quality_gate.providers must be a TOML table", "quality_gate.providers"
            )
        )
        return
    for provider in ("codex", "claude"):
        _validate_provider_settings(
            providers.get(provider, {}), provider, review_agent if review_agent is not None else selected, errors
        )


def _validate_provider_settings(settings: Any, provider: str, selected: Any, errors: list[ValidationMessage]) -> None:
    path = f"quality_gate.providers.{provider}"
    if not isinstance(settings, dict):
        errors.append(ValidationMessage("config_table_invalid", f"{path} must be a TOML table", path))
        return
    for key in ("model", "reasoning_effort"):
        if key in settings and (not isinstance(settings[key], str) or not settings[key].strip()):
            errors.append(
                ValidationMessage("string_invalid", f"{path}.{key} must be a non-empty string", f"{path}.{key}")
            )
    effort = settings.get("reasoning_effort")
    if provider == "claude" and effort is not None and effort not in ("low", "medium", "high", "xhigh", "max"):
        errors.append(
            ValidationMessage(
                "review_effort_invalid",
                f"{path}.reasoning_effort must be low, medium, high, xhigh or max",
                f"{path}.reasoning_effort",
            )
        )
    if provider == "claude" and selected == "claude" and not settings.get("model"):
        errors.append(
            ValidationMessage(
                "review_model_missing", f"{path}.model is required when Claude is selected", f"{path}.model"
            )
        )


def validate_review_config_data(data: dict[str, Any], review_agent: str | None = None) -> ValidationResult:
    """Validate review settings and adapter configuration before launching."""

    errors: list[ValidationMessage] = []
    _validate_adapters(data, errors)
    _validate_reviewers(data, errors, review_agent)
    return ValidationResult(ok=not errors, errors=errors)


def _validate_canonical_docs(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    canonical_docs = data.get("canonical_docs", {})
    if not isinstance(canonical_docs, dict):
        errors.append(
            ValidationMessage("config_table_invalid", "canonical_docs must be a TOML table", "canonical_docs")
        )
        return
    for doc_id, doc in canonical_docs.items():
        if not isinstance(doc, dict):
            errors.append(
                ValidationMessage(
                    "config_table_invalid", f"canonical_docs.{doc_id} must be a TOML table", f"canonical_docs.{doc_id}"
                )
            )
            continue
        path = f"canonical_docs.{doc_id}"
        _validate_canonical_doc_paths(path, doc.get("paths"), errors)


def _validate_canonical_doc_paths(path: str, paths: Any, errors: list[ValidationMessage]) -> None:
    if paths is None:
        return
    if not isinstance(paths, list) or not all(isinstance(item, str) for item in paths):
        errors.append(
            ValidationMessage("string_list_invalid", f"{path}.paths must be a list of strings", f"{path}.paths")
        )
        return
    invalid_paths = [item for item in paths if not _is_safe_relative_config_path(item)]
    if invalid_paths:
        errors.append(
            ValidationMessage(
                "path_value_invalid",
                f"{path}.paths contains invalid relative paths: {', '.join(invalid_paths)}",
                f"{path}.paths",
            )
        )


def _validate_test_review(root: Path, data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    test_review = data.get("test_review")
    if test_review is None:
        return
    if not isinstance(test_review, dict):
        errors.append(ValidationMessage("config_table_invalid", "test_review must be a TOML table", "test_review"))
        return

    checklist_path = test_review.get("checklist_path")
    if checklist_path is None:
        errors.append(
            ValidationMessage(
                "test_review_checklist_path_missing",
                "test_review.checklist_path is required when test_review is configured",
                "test_review.checklist_path",
            )
        )
        return
    if not isinstance(checklist_path, str) or not _is_safe_relative_config_path(checklist_path):
        errors.append(
            ValidationMessage(
                "test_review_checklist_path_invalid",
                "test_review.checklist_path must be a non-empty project-relative path that does not contain '..'",
                "test_review.checklist_path",
            )
        )
        return

    resolved_checklist = root / checklist_path
    if not resolved_checklist.is_file():
        errors.append(
            ValidationMessage(
                "test_review_checklist_missing",
                f"test_review.checklist_path does not point to an existing file: {checklist_path}",
                "test_review.checklist_path",
            )
        )
        return

    checklist_section = test_review.get("checklist_section")
    if checklist_section is None:
        return
    if not isinstance(checklist_section, str) or not checklist_section.strip():
        errors.append(
            ValidationMessage(
                "test_review_checklist_section_invalid",
                "test_review.checklist_section must be a non-empty string",
                "test_review.checklist_section",
            )
        )
        return
    if checklist_section.strip() not in _markdown_headings(resolved_checklist.read_text()):
        errors.append(
            ValidationMessage(
                "test_review_checklist_section_missing",
                f"test_review.checklist_section {checklist_section!r} was not found as a Markdown heading in {checklist_path}",
                "test_review.checklist_section",
            )
        )


def _markdown_headings(text: str) -> set[str]:
    headings: set[str] = set()
    previous_line = ""
    for line in text.splitlines():
        atx_heading = _ATX_HEADING_PATTERN.match(line)
        if atx_heading:
            headings.add(atx_heading.group(1).strip())
        elif previous_line.strip() and _SETEXT_HEADING_PATTERN.match(line):
            headings.add(previous_line.strip())
        previous_line = line
    return headings


def validate_prompt_config_data(root: Path, data: dict[str, Any]) -> ValidationResult:
    """Validate config fields consumed while rendering generated prompts."""

    errors: list[ValidationMessage] = []
    _validate_test_review(root, data, errors)
    return ValidationResult(ok=not errors, errors=errors)


def validate_prompt_config(config: ProjectConfig) -> ValidationResult:
    """Validate prompt-consumed fields from a loaded project config."""

    return validate_prompt_config_data(config.paths.root, config.raw)


def _validate_git(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    git = data.get("git", {})
    if not isinstance(git, dict):
        errors.append(ValidationMessage("config_table_invalid", "git must be a TOML table", "git"))
        return
    for key in ("enabled", "create_branch_on_start", "merge_on_finish"):
        if key in git and not isinstance(git[key], bool):
            errors.append(ValidationMessage("boolean_invalid", f"git.{key} must be a boolean", f"git.{key}"))
    for key in ("trunk_branch", "branch_prefix"):
        if key in git and not isinstance(git[key], str):
            errors.append(ValidationMessage("string_invalid", f"git.{key} must be a string", f"git.{key}"))


def _validate_paths(data: dict[str, Any], errors: list[ValidationMessage]) -> None:
    for path in _PATH_FIELDS:
        value = _get_nested(data, path)
        if value is _MISSING:
            continue
        dotted = ".".join(path)
        if not isinstance(value, str) or not _is_safe_relative_config_path(value):
            errors.append(
                ValidationMessage(
                    "path_value_invalid",
                    f"{dotted} must be a non-empty relative path that does not contain '..'",
                    dotted,
                )
            )


def _is_safe_relative_config_path(value: str) -> bool:
    if not value.strip():
        return False
    path = Path(value)
    return not path.is_absolute() and ".." not in path.parts


def config_help() -> dict[str, Any]:
    """Return machine-readable guidance for safe config edits."""

    return {
        "purpose": "Use durable agent-flow.config changes for workflow policy, quality gates, prompt inputs, and project knowledge. Generated prompts and .agent-flow assets are refreshed by sync.",
        "safe_update_flow": [
            "Read agent-flow.config and this help.",
            "Write the intended config to a temporary file.",
            "Run .agent-flow/cli.sh agent validate config --intended <path>.",
            "Replace agent-flow.config only when validation returns ok: true.",
            "Run .agent-flow/cli.sh sync.",
        ],
        "local_mode_transition": [
            "Set installation.mode to local together with the required instructions, integration, and git fields.",
            "An existing tracked installation requires a separate manual cleanup commit before local sync can succeed.",
            "Configuration and launch commands do not migrate tracking state or run sync automatically.",
        ],
        "do_not_edit_directly": [
            "prompts/agent-flow-*.md",
            ".agent-flow/agent-flow.pyz",
            ".agent-flow/templates unless intentionally creating local template overrides",
        ],
        "template_sources": {
            "default_source": "package:agent_flow.assets.templates",
            "inspect_command": ".agent-flow/cli.sh agent templates",
            "local_override_dir": ".agent-flow/templates",
        },
        "extension_points": [
            {
                "table": "installation",
                "use": "Select shared repository integration or opt-in clone-local installation.",
                "fields": {"mode": ["shared", "local"]},
            },
            {
                "table": "instructions",
                "use": "Configure managed repository instructions or a complete generated local override.",
                "fields": {
                    "update_agents_md": "boolean; must be true in local mode",
                    "agents_md_mode": ["managed_block", "generated_override"],
                    "agents_md_source_path": "project-relative source path; missing is accepted in local mode",
                    "agents_md_path": "project-relative output path; must differ from source in local mode",
                    "implementation_prompt_path": "project-relative implementation prompt path",
                },
            },
            {
                "table": "integration",
                "use": "Control tracked repository integrations independently of workflow branch mutation.",
                "fields": {
                    "update_pyproject": "boolean; must be false in local mode",
                    "manage_gitignore": "boolean; must be false in local mode",
                    "require_generated_files_ignored": "boolean; must be true in local mode",
                },
            },
            {
                "table": "canonical_docs.<id>",
                "use": "Declare project documentation paths that agents should inspect when relevant to the workflow prompt they are following.",
                "fields": {
                    "paths": "list of project-relative documentation paths",
                },
            },
            {
                "table": "quality_gate",
                "use": "Tune read-only implementation review behavior.",
                "fields": {
                    "review_agent": ["codex", "claude"],
                    "review_agent_model": "model identifier string",
                    "review_agent_reasoning_effort": "reasoning effort string",
                    "mode": "quality gate mode string",
                    "on_unavailable": "policy string for unavailable review agents",
                },
            },
            {
                "table": "quality_gate.providers.codex",
                "use": "Override Codex reviewer settings; omitted fields fall back to legacy review_agent_model/review_agent_reasoning_effort and package defaults. Owner launches are unchanged.",
                "fields": {
                    "model": "optional model identifier string",
                    "reasoning_effort": "optional reasoning effort string",
                },
            },
            {
                "table": "quality_gate.providers.claude",
                "use": "Configure Claude reviews; model is required when selected and omitted effort uses the provider default.",
                "fields": {
                    "model": "required Claude model identifier string when selected",
                    "reasoning_effort": ["low", "medium", "high", "xhigh", "max"],
                },
            },
            {
                "table": "test_review",
                "use": "Configure a checklist that implementation review applies to every new or edited test scenario.",
                "fields": {
                    "checklist_path": "required project-relative Markdown checklist file path",
                    "checklist_section": "optional Markdown heading text inside checklist_path",
                },
            },
            {
                "table": "review.diff",
                "use": "Configure implementation diff review inputs.",
                "fields": {
                    "base_branch": "branch name used as diff base",
                    "prompt_path": "project-relative rendered review prompt path",
                },
            },
            {
                "table": "brief_review",
                "use": "Configure Change Brief review prompt location.",
                "fields": {"prompt_path": "project-relative rendered brief-review prompt path"},
            },
            {
                "table": "surfaces",
                "use": "Select contact surfaces the workflow should emphasize.",
                "fields": {"enabled": sorted(SURFACE_CATALOG)},
            },
            {
                "table": "workflow",
                "use": "Configure durable workflow paths and launch/workbook behavior.",
                "fields": {
                    "briefs_dir": "project-relative path",
                    "current_dir": "project-relative path",
                    "done_dir": "project-relative path",
                    "sequence_digits": "positive integer",
                    "start_launches_agent": "boolean",
                    "workbook_required_for_managed_changes": "boolean",
                    "workbook_required_for_ad_hoc_tasks": "boolean",
                },
            },
            {
                "table": "adapters.codex",
                "use": "Configure the supported Codex launch adapter.",
                "fields": {
                    "enabled": "boolean",
                    "command": "executable name or path",
                    "args": "list of string arguments",
                    "mode": sorted(_ADAPTER_MODES),
                    "skill_dir": "project-relative path",
                },
            },
            {
                "table": "adapters.claude",
                "use": "Configure the Claude reviewer executable; enabled defaults to false. Extra arguments conflicting with review-owned options are rejected only for reviews.",
                "fields": {
                    "enabled": "boolean; default false",
                    "command": "executable name or path",
                    "args": "list of string arguments",
                },
            },
        ],
    }


def write_config(path: Path, data: dict[str, Any]) -> None:
    """Write a small TOML document without depending on a TOML writer."""

    path.parent.mkdir(parents=True, exist_ok=True)
    text = _dumps_toml(data)
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def _dumps_toml(data: dict[str, Any]) -> str:
    lines: list[str] = []
    _write_table(lines, (), data)
    return "\n".join(lines).rstrip() + "\n"


def _write_table(lines: list[str], prefix: tuple[str, ...], table: dict[str, Any]) -> None:
    scalars = {key: value for key, value in table.items() if not isinstance(value, dict)}
    nested = {key: value for key, value in table.items() if isinstance(value, dict)}

    if prefix:
        lines.append(f"[{'.'.join(prefix)}]")
    for key, value in scalars.items():
        lines.append(f"{key} = {_toml_value(value)}")
    if scalars:
        lines.append("")

    for key, value in nested.items():
        _write_table(lines, (*prefix, key), value)


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'
