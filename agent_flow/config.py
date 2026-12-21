"""Typed project configuration loaded from ``agent-flow.config``."""

from __future__ import annotations

import re
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any, NoReturn

import tomlkit

from agent_flow.defaults import ALIGNMENT_REVIEW, ALIGNMENT_REVIEW_ROLES, CODEX_EFFORTS, CODEX_TASK_DEFAULTS, REVIEW
from agent_flow.flavors import FLAVOR_SURFACES, RETIRED_SURFACE_IDS, SURFACE_CATALOG, default_surfaces_for_flavor
from agent_flow.models import (
    DEFAULT_THEMES,
    DEFAULT_VIEWPORTS,
    AdapterSettings,
    ComponentConfig,
    DesignReviewSettings,
    GitSettings,
    InstructionSettings,
    IntegrationSettings,
    ProjectConfig,
    ProjectPaths,
    ProviderSettings,
    ReviewerSettings,
    ReviewSettings,
    TestReviewSettings,
    ValidationMessage,
    ValidationResult,
    Viewport,
    WorkflowSettings,
)

CONFIG_FILE_NAME = "agent-flow.config"
RETIRED_ONLY_SURFACES_MESSAGE = "tests is retired; choose other contact surfaces, for example by running configure"

_ADAPTER_PROVIDERS = ("codex", "claude")
_ADAPTER_MODES = ("exec", "interactive")
_CLAUDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")

_ROOT_TABLES = (
    "project",
    "surfaces",
    "workflow",
    "adapters",
    "review",
    "alignment_review",
    "instructions",
    "integration",
    "git",
    "canonical_docs",
    "documentation",
    "test_review",
    "visual_moments",
    "components",
    "design_review",
    "architecture_review",
)

_TABLE_KEYS: dict[str, tuple[str, ...]] = {
    "": _ROOT_TABLES,
    "project": ("name", "flavor"),
    "surfaces": ("enabled",),
    "workflow": (
        "briefs_dir",
        "current_dir",
        "done_dir",
        "sequence_digits",
        "start_launches_agent",
        "workbook_required_for_managed_changes",
    ),
    "adapters": ("default", "codex", "claude"),
    "adapters.codex": ("command", "args", "mode", "skill_dir"),
    "adapters.claude": ("command", "args", "mode"),
    "review": ("provider", "codex", "claude"),
    "review.codex": ("model", "effort"),
    "review.claude": ("model", "effort"),
    "alignment_review": ("model", "effort"),
    "instructions": ("update_agents_md", "agents_md_path"),
    "integration": ("update_pyproject", "manage_gitignore"),
    "git": ("enabled", "branch_prefix", "create_branch_on_start"),
    "test_review": ("checklist_path", "checklist_section"),
    "visual_moments": ("instruction",),
    "design_review": ("capture", "docs", "themes", "viewports", "taste", "alignment"),
    "design_review.taste": ("docs",),
    "design_review.alignment": ("docs",),
    "architecture_review": ("design_review",),
}

RETIRED_CONFIG_KEYS: dict[str, str] = {
    "quality_gate": "review",
    "quality_gate.review_agent": "review.provider",
    "quality_gate.review_agent_model": "review.codex.model",
    "quality_gate.review_agent_reasoning_effort": "review.codex.effort",
    "quality_gate.mode": "(removed)",
    "quality_gate.on_unavailable": "(removed)",
    "quality_gate.providers": "review.<provider>",
    "quality_gate.providers.codex.model": "review.codex.model",
    "quality_gate.providers.codex.reasoning_effort": "review.codex.effort",
    "quality_gate.providers.claude.model": "review.claude.model",
    "quality_gate.providers.claude.reasoning_effort": "review.claude.effort",
    "review.diff": "(removed)",
    "archive": "(removed; finish always archives WORKBOOK.md, artifacts.json, artifacts/ and gates/)",
    "templates": "(removed)",
    "brief_review": "(removed)",
    "installation": "(removed)",
    "workflow.single_current_change": "(removed)",
    "workflow.workbook_required_for_ad_hoc_tasks": "(removed)",
    "surfaces.catalog": "(removed)",
    "adapters.codex.enabled": "(removed; enablement is PATH-based)",
    "adapters.claude.enabled": "(removed; enablement is PATH-based)",
    "adapters.codex.start_mode": "(removed)",
    "adapters.codex.install_global_prompts": "(removed)",
    "adapters.codex.global_prompts_dir": "(removed)",
    "git.trunk_branch": "(removed)",
    "git.merge_on_finish": "(removed)",
    "instructions.update_claude_md": "(removed; agent-flow writes AGENTS.md only)",
    "instructions.claude_md_path": "(removed; agent-flow writes AGENTS.md only)",
    "adapters.claude.commands_dir": "(removed; agent-flow writes AGENTS.md only)",
}

_ATX_HEADING_PATTERN = re.compile(r"^\s{0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
_SETEXT_HEADING_PATTERN = re.compile(r"^\s{0,3}(=+|-+)\s*$")
_VARIANT_IDENTIFIER = re.compile(r"[a-z][a-z0-9-]*")
_DIRECTORY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class ConfigError(ValueError):
    """One rejected key in an agent-flow config document."""

    def __init__(self, key: str, message: str) -> None:
        super().__init__(message)
        self.key = key


def load_config(root: Path) -> ProjectConfig:
    """Load the typed project config from ``root/agent-flow.config``."""

    from dataclasses import replace

    from agent_flow.storage import resolve_paths

    paths = resolve_paths(root)
    if paths.workspace_id:
        from agent_flow.workspace_context import load_workspace_config

        return load_workspace_config(paths)
    config_path = paths.config
    if paths.layered:
        from agent_flow.overlays import Layers

        config = Layers(paths).load()
    else:
        data = tomllib.loads(config_path.read_text()) if config_path.exists() else {}
        config = config_from_data(paths.root, data)
    if paths.mode == "embedded":
        paths = replace(paths, agents_md=config.paths.agents_md)
    else:
        if not config_path.is_file():
            raise FileNotFoundError(f"missing configuration: {config_path}")
        if not paths.layered:
            config = stealth_settings(config)
    return replace(config, paths=paths)


def stealth_settings(config: ProjectConfig) -> ProjectConfig:
    return replace(
        config,
        instructions=replace(config.instructions, update_agents_md=False),
        integration=replace(config.integration, update_pyproject=False, manage_gitignore=False),
        git=replace(config.git, create_branch_on_start=False),
    )


def default_config(root: Path, *, name: str | None = None, flavor: str = "python-lib") -> ProjectConfig:
    """Return the default typed config for a root, used when the config file cannot be loaded."""

    return replace(
        config_from_data(root, {"project": {"name": name or root.name, "flavor": flavor}}), configured_flavor=None
    )


def config_from_data(root: Path, data: dict[str, Any]) -> ProjectConfig:
    """Build the typed project config from parsed TOML, rejecting unknown or retired keys."""

    _reject_unknown_keys("", data)
    project = _table(data, "project")
    surfaces = _table(data, "surfaces")
    workflow_data = _table(data, "workflow")
    adapters_data = _table(data, "adapters")
    review_data = _table(data, "review")
    _table(data, "alignment_review")
    _table(review_data, "codex", "review.codex")
    instructions_data = _table(data, "instructions")
    integration_data = _table(data, "integration")
    git_data = _table(data, "git")

    flavor = _string(project, "flavor", "project.flavor", "python-lib")
    from agent_flow.documentation import groups, resolve

    entries = resolve(root, data, "")
    components = _components(root, data)
    workflow = WorkflowSettings(
        sequence_digits=_integer(workflow_data, "sequence_digits", "workflow.sequence_digits", 4),
        start_launches_agent=_boolean(workflow_data, "start_launches_agent", "workflow.start_launches_agent", True),
        workbook_required_for_managed_changes=_boolean(
            workflow_data,
            "workbook_required_for_managed_changes",
            "workflow.workbook_required_for_managed_changes",
            True,
        ),
    )
    instructions = InstructionSettings(
        update_agents_md=_boolean(instructions_data, "update_agents_md", "instructions.update_agents_md", True),
        agents_md_path=_string(instructions_data, "agents_md_path", "instructions.agents_md_path", "AGENTS.md"),
    )
    adapters = AdapterSettings(
        default=_string(adapters_data, "default", "adapters.default", "codex"),
        codex=_provider_settings(adapters_data, "codex", "codex", skill_dir=".agents/skills/agent-flow"),
        claude=_provider_settings(adapters_data, "claude", "claude"),
    )
    review = ReviewSettings(
        provider=_string(review_data, "provider", "review.provider", adapters.default),
        codex=ReviewerSettings(model=REVIEW.model, effort=REVIEW.effort),
        claude=_reviewer_settings(review_data, "claude", model=None, effort=None),
    )
    alignment_review = ReviewerSettings(
        model=ALIGNMENT_REVIEW.model,
        effort=ALIGNMENT_REVIEW.effort,
    )
    defaults = (
        list(
            dict.fromkeys(
                surface
                for component in components.values()
                for surface in default_surfaces_for_flavor(component.flavor)
            )
        )
        if components
        else default_surfaces_for_flavor(flavor)
    )
    configured_surfaces = _string_tuple(surfaces, "enabled", "surfaces.enabled", tuple(defaults))

    config = ProjectConfig(
        name=_string(project, "name", "project.name", root.name),
        flavor=flavor,
        paths=ProjectPaths.from_root(root, agents_md_path=instructions.agents_md_path),
        surfaces=tuple(surface for surface in configured_surfaces if surface not in RETIRED_SURFACE_IDS),
        configured_surfaces=configured_surfaces if "enabled" in surfaces else None,
        configured_flavor=flavor if "flavor" in project else None,
        retired_settings={
            f"workflow.{key}": workflow_data[key]
            for key in ("briefs_dir", "current_dir", "done_dir")
            if key in workflow_data
        },
        visual_moments_instruction=_optional_string(
            _table(data, "visual_moments"), "instruction", "visual_moments.instruction", None
        ),
        workflow=workflow,
        adapters=adapters,
        review=review,
        alignment_review=alignment_review,
        instructions=instructions,
        integration=IntegrationSettings(
            update_pyproject=_boolean(integration_data, "update_pyproject", "integration.update_pyproject", True),
            manage_gitignore=_boolean(integration_data, "manage_gitignore", "integration.manage_gitignore", True),
        ),
        git=GitSettings(
            enabled=_boolean(git_data, "enabled", "git.enabled", True),
            branch_prefix=_string(git_data, "branch_prefix", "git.branch_prefix", "change/"),
            create_branch_on_start=_boolean(git_data, "create_branch_on_start", "git.create_branch_on_start", False),
        ),
        documentation=entries,
        canonical_docs=groups(entries) if entries else _canonical_docs(data),
        test_review=_test_review_settings(data),
        components=components,
        design_review=_design_review_settings(root, data),
        architecture_design_review=_boolean(
            _table(data, "architecture_review"), "design_review", "architecture_review.design_review", True
        ),
    )
    if components:
        for doc_id, paths in ({} if entries else config.canonical_docs).items():
            for path in paths:
                _source_path(root, path, f"canonical_docs.{doc_id}.paths", directory=False)
        result = validate_test_review(config)
        if result.errors:
            error = result.errors[0]
            raise ConfigError(error.path or "test_review", error.message)
    return config


def validate_source_containment(root: Path, value: str, key: str) -> Path:
    """Check that a configured project-relative path stays within the checkout."""
    selected = root / value
    if not _is_safe_relative_config_path(value) or not selected.resolve().is_relative_to(root.resolve()):
        raise ConfigError(key, f"{key} must resolve inside the source checkout: {value!r}")
    return selected


def _source_path(root: Path, value: str, key: str, *, directory: bool) -> None:
    selected = validate_source_containment(root, value, key)
    if not (selected.is_dir() if directory else selected.is_file()):
        raise ConfigError(key, f"{key} does not name an existing {'directory' if directory else 'file'}: {value!r}")


def _components(root: Path, data: dict[str, Any]) -> dict[str, ComponentConfig]:
    result = {}
    for identifier, value in _table(data, "components").items():
        key = f"components.{identifier}"
        if not identifier.strip() or not isinstance(value, dict):
            raise ConfigError(key, f"{key} must be a named component table")
        for field in value:
            if field not in {"path", "flavor", "canonical_docs", "test_review", "design_review", "documentation"}:
                _reject_key(f"{key}.{field}", value[field])
        for field in ("path", "flavor"):
            if field not in value:
                raise ConfigError(f"{key}.{field}", f"{key}.{field} is required")
        path = _string(value, "path", f"{key}.path", "")
        flavor = _string(value, "flavor", f"{key}.flavor", "")
        _source_path(root, path, f"{key}.path", directory=True)
        if flavor not in FLAVOR_SURFACES:
            raise ConfigError(f"{key}.flavor", f"{key}.flavor must be one of {', '.join(FLAVOR_SURFACES)}")
        from agent_flow.documentation import groups, resolve

        entries = resolve(root, value, key + ".")
        docs = _canonical_docs(value, prefix=key + ".")
        for doc_id, paths in docs.items():
            for document in paths:
                _source_path(root, document, f"{key}.canonical_docs.{doc_id}.paths", directory=False)
        design_review = _component_design_review(root, identifier, value, flavor)
        result[identifier] = ComponentConfig(
            path,
            flavor,
            groups(entries) if entries else docs,
            _test_review_settings(value, prefix=key + "."),
            design_review,
            entries,
        )
    return result


def _component_design_review(
    root: Path, identifier: str, value: dict[str, Any], flavor: str
) -> DesignReviewSettings | None:
    key = f"components.{identifier}"
    design_review = _design_review_settings(root, value, prefix=key + ".")
    if design_review is None:
        return None
    if flavor != "web-app":
        raise ConfigError(
            f"{key}.design_review",
            f"{key}.design_review is available only for web-app components; {key}.flavor is {flavor}",
        )
    if not _DIRECTORY_NAME.fullmatch(identifier):
        raise ConfigError(
            f"{key}.design_review",
            f"component {identifier!r} names its design review screenshots directory, so a component with "
            "design_review needs an id matching [A-Za-z0-9][A-Za-z0-9._-]*",
        )
    return design_review


def _design_review_settings(root: Path, data: dict[str, Any], *, prefix: str = "") -> DesignReviewSettings | None:
    if "design_review" not in data:
        return None
    name = f"{prefix}design_review"
    table = _table(data, "design_review", name)
    for key in table:
        if key not in _TABLE_KEYS["design_review"]:
            _reject_key(f"{name}.{key}", table[key])
    capture = _string_tuple(table, "capture", f"{name}.capture", ())
    if not capture or not all(argument.strip() for argument in capture):
        raise ConfigError(
            f"{name}.capture",
            f"{name}.capture is required: a non-empty list of non-empty strings run as argv from the source root",
        )
    docs = _design_documents(root, table, name)
    taste_docs = _design_lens_documents(root, table, name, "taste")
    alignment_docs = _design_lens_documents(root, table, name, "alignment")
    if "alignment" in table and not alignment_docs:
        raise ConfigError(
            f"{name}.alignment.docs",
            f"{name}.alignment.docs must list the design-system documents that enable the alignment lens",
        )
    themes = _string_tuple(table, "themes", f"{name}.themes", DEFAULT_THEMES)
    _variant_identifiers(themes, f"{name}.themes")
    viewports = _viewports(table, f"{name}.viewports")
    directories = [f"{viewport.id}-{theme}" for viewport in viewports for theme in themes]
    collisions = sorted({directory for directory in directories if directories.count(directory) > 1})
    if collisions:
        raise ConfigError(
            f"{name}.viewports",
            f"{name} variants map to the same <viewport>-<theme> directory: {', '.join(collisions)}",
        )
    return DesignReviewSettings(
        capture=capture,
        docs=docs,
        themes=themes,
        viewports=viewports,
        taste_docs=taste_docs,
        alignment_docs=alignment_docs,
    )


def _design_documents(root: Path, table: dict[str, Any], name: str) -> tuple[str, ...]:
    docs = _string_tuple(table, "docs", f"{name}.docs", ())
    for document in docs:
        if not _is_safe_relative_config_path(document) or not (root / document).resolve().is_relative_to(
            root.resolve()
        ):
            raise ConfigError(f"{name}.docs", f"{name}.docs entries must be paths inside the source root: {document!r}")
    if not all(document.lower().endswith((".md", ".markdown")) for document in docs):
        raise ConfigError(f"{name}.docs", f"{name}.docs entries must be Markdown (.md) paths")
    if len(set(docs)) != len(docs):
        raise ConfigError(f"{name}.docs", f"{name}.docs entries must be unique")
    return docs


def _design_lens_documents(root: Path, table: dict[str, Any], name: str, lens: str) -> tuple[str, ...]:
    """A lens subtable accepts only `docs`, validated like the shared documents."""
    if lens not in table:
        return ()
    dotted = f"{name}.{lens}"
    subtable = _table(table, lens, dotted)
    for key in subtable:
        if key != "docs":
            _reject_key(f"{dotted}.{key}", subtable[key])
    return _design_documents(root, subtable, dotted)


def _viewports(table: dict[str, Any], key: str) -> tuple[Viewport, ...]:
    if "viewports" not in table:
        return DEFAULT_VIEWPORTS
    value = table["viewports"]
    if not isinstance(value, list):
        raise ConfigError(key, f"{key} must be a list of tables with id, width and height")
    viewports = tuple(_viewport(entry, f"{key}[{index}]") for index, entry in enumerate(value))
    _variant_identifiers([viewport.id for viewport in viewports], key)
    return viewports


def _viewport(entry: Any, dotted: str) -> Viewport:
    if not isinstance(entry, dict):
        raise ConfigError(dotted, f"{dotted} must be a table with id, width and height")
    for field in entry:
        if field not in {"id", "width", "height"}:
            raise ConfigError(f"{dotted}.{field}", f"unknown config key: {dotted}.{field}")
    for field in ("id", "width", "height"):
        if field not in entry:
            raise ConfigError(f"{dotted}.{field}", f"{dotted}.{field} is required")
    sizes = [_integer(entry, field, f"{dotted}.{field}", 0) for field in ("width", "height")]
    for field, size in zip(("width", "height"), sizes, strict=True):
        if size <= 0:
            raise ConfigError(f"{dotted}.{field}", f"{dotted}.{field} must be a positive integer")
    return Viewport(_string(entry, "id", f"{dotted}.id", ""), *sizes)


def _variant_identifiers(values: list[str] | tuple[str, ...], key: str) -> None:
    if not values:
        raise ConfigError(key, f"{key} must not be empty")
    for value in values:
        if not _VARIANT_IDENTIFIER.fullmatch(value):
            raise ConfigError(key, f"{key} identifiers must match [a-z][a-z0-9-]*: {value!r}")
    if len(set(values)) != len(values):
        raise ConfigError(key, f"{key} identifiers must be unique")


def _provider_settings(adapters: dict[str, Any], provider: str, command: str, **extra: str) -> ProviderSettings:
    dotted = f"adapters.{provider}"
    table = _table(adapters, provider, dotted)
    return ProviderSettings(
        command=_string(table, "command", f"{dotted}.command", command),
        args=_string_tuple(table, "args", f"{dotted}.args", ()),
        mode=_string(table, "mode", f"{dotted}.mode", "interactive"),
        skill_dir=_string(table, "skill_dir", f"{dotted}.skill_dir", extra.get("skill_dir", "")),
    )


def _reviewer_settings(
    review: dict[str, Any], provider: str, *, model: str | None, effort: str | None
) -> ReviewerSettings:
    dotted = f"review.{provider}"
    table = _table(review, provider, dotted)
    return ReviewerSettings(
        model=_optional_string(table, "model", f"{dotted}.model", model),
        effort=_optional_string(table, "effort", f"{dotted}.effort", effort),
    )


def _canonical_docs(data: dict[str, Any], *, prefix: str = "") -> dict[str, tuple[str, ...]]:
    canonical_docs = _table(data, "canonical_docs")
    documents: dict[str, tuple[str, ...]] = {}
    for doc_id, doc in canonical_docs.items():
        dotted = f"{prefix}canonical_docs.{doc_id}"
        if not isinstance(doc, dict):
            raise ConfigError(dotted, f"{dotted} must be a TOML table")
        for key in doc:
            if key != "paths":
                _reject_key(f"{dotted}.{key}", doc[key])
        documents[doc_id] = _string_tuple(doc, "paths", f"{dotted}.paths", ())
    return documents


def _test_review_settings(data: dict[str, Any], *, prefix: str = "") -> TestReviewSettings | None:
    if "test_review" not in data:
        return None
    table = _table(data, "test_review", f"{prefix}test_review")
    for key in table:
        if key not in {"checklist_path", "checklist_section"}:
            _reject_key(f"{prefix}test_review.{key}", table[key])
    if "checklist_path" not in table:
        raise ConfigError(
            f"{prefix}test_review.checklist_path",
            f"{prefix}test_review.checklist_path is required when test_review is configured",
        )
    return TestReviewSettings(
        checklist_path=_string(table, "checklist_path", f"{prefix}test_review.checklist_path", ""),
        checklist_section=_optional_string(table, "checklist_section", f"{prefix}test_review.checklist_section", None),
    )


def _table(parent: dict[str, Any], key: str, dotted: str | None = None) -> dict[str, Any]:
    dotted = dotted or key
    value = parent.get(key, {})
    if not isinstance(value, dict):
        raise ConfigError(dotted, f"{dotted} must be a TOML table")
    _reject_unknown_keys(dotted, value)
    return value


def _reject_unknown_keys(dotted: str, table: dict[str, Any]) -> None:
    allowed = _TABLE_KEYS.get(dotted)
    if allowed is None:
        return
    for key, value in table.items():
        if key not in allowed:
            _reject_key(f"{dotted}.{key}" if dotted else key, value)


def _reject_key(dotted: str, value: Any) -> NoReturn:
    retired = _most_specific_retired(dotted, value)
    if retired is not None:
        raise ConfigError(
            retired,
            f"{retired} is no longer supported: {retired} -> {RETIRED_CONFIG_KEYS[retired]}",
        )
    raise ConfigError(dotted, f"unknown config key: {dotted}")


def _most_specific_retired(dotted: str, value: Any) -> str | None:
    if isinstance(value, dict):
        for key in sorted(value):
            deeper = _most_specific_retired(f"{dotted}.{key}", value[key])
            if deeper is not None:
                return deeper
    return dotted if dotted in RETIRED_CONFIG_KEYS else None


def _string(table: dict[str, Any], key: str, dotted: str, default: str) -> str:
    if key not in table:
        return default
    value = table[key]
    if not isinstance(value, str):
        raise ConfigError(dotted, f"{dotted} must be a string")
    return value


def _optional_string(table: dict[str, Any], key: str, dotted: str, default: str | None) -> str | None:
    if key not in table:
        return default
    value = table[key]
    if not isinstance(value, str):
        raise ConfigError(dotted, f"{dotted} must be a string")
    return value


def _boolean(table: dict[str, Any], key: str, dotted: str, default: bool) -> bool:
    if key not in table:
        return default
    value = table[key]
    if not isinstance(value, bool):
        raise ConfigError(dotted, f"{dotted} must be a boolean")
    return value


def _integer(table: dict[str, Any], key: str, dotted: str, default: int) -> int:
    if key not in table:
        return default
    value = table[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(dotted, f"{dotted} must be an integer")
    return value


def _string_tuple(table: dict[str, Any], key: str, dotted: str, default: tuple[str, ...]) -> tuple[str, ...]:
    if key not in table:
        return default
    value = table[key]
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(dotted, f"{dotted} must be a list of strings")
    return tuple(value)


def validate_config(
    root: Path,
    intended_path: Path,
    *,
    current_flavor: str | None = None,
    allow_initial_flavor_change: bool = False,
    review_provider: str | None = None,
) -> ValidationResult:
    """Validate an intended config file without modifying the current config.

    ``current_flavor`` is the flavor of the currently loaded config, or ``None`` when no
    trusted current config exists; flavor changes are then unconstrained.
    """

    try:
        intended_text = intended_path.read_text()
    except FileNotFoundError:
        return _single_error(
            "config_intended_missing", f"intended config does not exist: {intended_path}", str(intended_path)
        )
    try:
        data = tomllib.loads(intended_text)
    except tomllib.TOMLDecodeError as exc:
        return _single_error("config_toml_invalid", f"intended config is not valid TOML: {exc}", str(intended_path))

    try:
        intended = config_from_data(root, data)
    except ConfigError as exc:
        return _single_error("config_invalid", str(exc), exc.key)

    return validate_settings(intended, current_flavor, allow_initial_flavor_change, review_provider)


def validate_settings(
    intended: ProjectConfig,
    current_flavor: str | None = None,
    allow_initial_flavor_change: bool = False,
    review_provider: str | None = None,
) -> ValidationResult:
    errors: list[ValidationMessage] = []
    _validate_project(current_flavor, intended, allow_initial_flavor_change, errors)
    _validate_surfaces(intended, errors)
    _validate_workflow(intended, errors)
    _validate_adapters(intended, errors)
    _validate_review(intended, review_provider, errors)
    _validate_alignment_review(intended, errors)
    _validate_relative_paths(intended, errors)
    errors.extend(validate_test_review(intended).errors)
    warnings = retired_setting_warnings(intended)
    return ValidationResult(ok=not errors, errors=errors, warnings=warnings)


def retired_setting_warnings(config: ProjectConfig) -> list[ValidationMessage]:
    """Describe old path settings that are accepted but no longer used."""

    return [
        ValidationMessage(
            "setting_retired",
            f"{key} is retired and ignored; agent-flow uses changes/ paths, not {value!r}; configure will remove it",
            key,
        )
        for key, value in config.retired_settings.items()
    ]


def validate_test_review(config: ProjectConfig) -> ValidationResult:
    """Validate shared and component checklists without losing their scope."""
    errors = list(_validate_test_review(config).errors)
    for identifier, component in config.components.items():
        result = _validate_test_review(replace(config, test_review=component.test_review))
        for error in result.errors:
            errors.append(
                ValidationMessage(
                    error.code,
                    error.message.replace("test_review.", f"components.{identifier}.test_review."),
                    (error.path or "test_review").replace("test_review", f"components.{identifier}.test_review", 1),
                )
            )
        if component.test_review:
            try:
                _source_path(
                    config.paths.root,
                    component.test_review.checklist_path,
                    f"components.{identifier}.test_review.checklist_path",
                    directory=False,
                )
            except ConfigError as exc:
                errors.append(ValidationMessage("path_value_invalid", str(exc), exc.key))
    if config.components and config.test_review:
        try:
            _source_path(
                config.paths.root, config.test_review.checklist_path, "test_review.checklist_path", directory=False
            )
        except ConfigError as exc:
            errors.append(ValidationMessage("path_value_invalid", str(exc), exc.key))
    return ValidationResult(ok=not errors, errors=errors)


def _validate_test_review(config: ProjectConfig) -> ValidationResult:
    """Validate the configured test-review checklist file and section."""

    test_review = config.test_review
    if test_review is None:
        return ValidationResult(ok=True)

    if not _is_safe_relative_config_path(test_review.checklist_path):
        return _single_error(
            "test_review_checklist_path_invalid",
            "test_review.checklist_path must be a non-empty project-relative path that does not contain '..'",
            "test_review.checklist_path",
        )
    checklist = config.paths.root / test_review.checklist_path
    if not checklist.is_file():
        return _single_error(
            "test_review_checklist_missing",
            f"test_review.checklist_path does not point to an existing file: {test_review.checklist_path}",
            "test_review.checklist_path",
        )

    section = test_review.checklist_section
    if section is None:
        return ValidationResult(ok=True)
    if not section.strip():
        return _single_error(
            "test_review_checklist_section_invalid",
            "test_review.checklist_section must be a non-empty string",
            "test_review.checklist_section",
        )
    if section.strip() not in _markdown_headings(checklist.read_text()):
        return _single_error(
            "test_review_checklist_section_missing",
            f"test_review.checklist_section {section!r} was not found as a Markdown heading "
            f"in {test_review.checklist_path}",
            "test_review.checklist_section",
        )
    return ValidationResult(ok=True)


def _single_error(code: str, message: str, path: str | None) -> ValidationResult:
    return ValidationResult(ok=False, errors=[ValidationMessage(code, message, path)])


def _validate_project(
    current_flavor: str | None,
    intended: ProjectConfig,
    allow_initial_flavor_change: bool,
    errors: list[ValidationMessage],
) -> None:
    if intended.flavor not in FLAVOR_SURFACES:
        errors.append(
            ValidationMessage(
                "project_flavor_invalid",
                f"project.flavor must be one of {', '.join(sorted(FLAVOR_SURFACES))}",
                "project.flavor",
            )
        )
    elif current_flavor is not None and not allow_initial_flavor_change and intended.flavor != current_flavor:
        errors.append(
            ValidationMessage(
                "project_flavor_change",
                "changing an explicit project.flavor requires --allow-flavor-change, or --initial during first-run tailoring",
                "project.flavor",
            )
        )
    if not intended.name.strip():
        errors.append(
            ValidationMessage("project_name_invalid", "project.name must be a non-empty string", "project.name")
        )


def _validate_surfaces(intended: ProjectConfig, errors: list[ValidationMessage]) -> None:
    if has_only_retired_surfaces(intended):
        errors.append(
            ValidationMessage(
                "surfaces_retired_only",
                RETIRED_ONLY_SURFACES_MESSAGE,
                "surfaces.enabled",
            )
        )
    invalid = sorted(surface for surface in intended.surfaces if surface not in SURFACE_CATALOG)
    if invalid:
        errors.append(
            ValidationMessage(
                "surface_id_invalid",
                f"surfaces.enabled contains unknown surface ids: {', '.join(invalid)}",
                "surfaces.enabled",
            )
        )


def has_only_retired_surfaces(config: ProjectConfig) -> bool:
    """Return whether configured preferences have no remaining supported surface."""

    configured = config.configured_surfaces if config.configured_surfaces is not None else config.surfaces
    return bool(configured) and all(surface in RETIRED_SURFACE_IDS for surface in configured)


def _validate_workflow(intended: ProjectConfig, errors: list[ValidationMessage]) -> None:
    if intended.workflow.sequence_digits <= 0:
        errors.append(
            ValidationMessage(
                "sequence_digits_invalid",
                "workflow.sequence_digits must be a positive integer",
                "workflow.sequence_digits",
            )
        )


def _validate_adapters(intended: ProjectConfig, errors: list[ValidationMessage]) -> None:
    if intended.adapters.default not in _ADAPTER_PROVIDERS:
        errors.append(
            ValidationMessage(
                "adapter_default_invalid",
                f"adapters.default must be one of {', '.join(sorted(_ADAPTER_PROVIDERS))}",
                "adapters.default",
            )
        )
    for provider in _ADAPTER_PROVIDERS:
        settings: ProviderSettings = getattr(intended.adapters, provider)
        dotted = f"adapters.{provider}"
        if settings.mode not in _ADAPTER_MODES:
            errors.append(
                ValidationMessage(
                    "adapter_mode_invalid",
                    f"{dotted}.mode must be one of {', '.join(sorted(_ADAPTER_MODES))}",
                    f"{dotted}.mode",
                )
            )
        if not settings.command.strip():
            errors.append(
                ValidationMessage(
                    "adapter_command_invalid", f"{dotted}.command must be a non-empty string", f"{dotted}.command"
                )
            )


def _validate_review(intended: ProjectConfig, review_provider: str | None, errors: list[ValidationMessage]) -> None:
    selected = review_provider if review_provider is not None else intended.review.provider
    if intended.review.provider not in _ADAPTER_PROVIDERS:
        errors.append(
            ValidationMessage("review_provider_invalid", "review.provider must be codex or claude", "review.provider")
        )
    for provider in _ADAPTER_PROVIDERS:
        reviewer: ReviewerSettings = getattr(intended.review, provider)
        if reviewer.model is not None and not reviewer.model.strip():
            errors.append(
                ValidationMessage(
                    "review_model_invalid",
                    f"review.{provider}.model must be a non-empty string",
                    f"review.{provider}.model",
                )
            )
        if reviewer.effort is not None and not reviewer.effort.strip():
            errors.append(
                ValidationMessage(
                    "review_effort_invalid",
                    f"review.{provider}.effort must be a non-empty string",
                    f"review.{provider}.effort",
                )
            )
    claude_effort = intended.review.claude.effort
    if claude_effort is not None and claude_effort.strip() and claude_effort not in _CLAUDE_EFFORTS:
        errors.append(
            ValidationMessage(
                "review_effort_invalid",
                f"review.claude.effort must be {', '.join(_CLAUDE_EFFORTS[:-1])} or {_CLAUDE_EFFORTS[-1]}",
                "review.claude.effort",
            )
        )
    if selected not in _ADAPTER_PROVIDERS:
        return
    model: str | None = getattr(intended.review, selected).model
    if model is None:
        errors.append(
            ValidationMessage(
                "review_model_missing",
                f"review.{selected}.model is required when {selected.capitalize()} is selected",
                f"review.{selected}.model",
            )
        )


def _validate_alignment_review(intended: ProjectConfig, errors: list[ValidationMessage]) -> None:
    for key, value in (
        ("model", intended.alignment_review.model),
        ("effort", intended.alignment_review.effort),
    ):
        if value is not None and not value.strip():
            dotted = f"alignment_review.{key}"
            errors.append(
                ValidationMessage(
                    f"alignment_review_{key}_invalid",
                    f"{dotted} must be a non-empty string",
                    dotted,
                )
            )


def _validate_relative_paths(intended: ProjectConfig, errors: list[ValidationMessage]) -> None:
    fields = (
        ("instructions.agents_md_path", intended.instructions.agents_md_path),
        ("adapters.codex.skill_dir", intended.adapters.codex.skill_dir),
        *(
            (f"canonical_docs.{doc_id}.paths", path)
            for doc_id, paths in intended.canonical_docs.items()
            for path in paths
        ),
    )
    for dotted, value in fields:
        if not _is_safe_relative_config_path(value):
            errors.append(
                ValidationMessage(
                    "path_value_invalid",
                    f"{dotted} must be a non-empty relative path that does not contain '..': {value!r}",
                    dotted,
                )
            )


def _is_safe_relative_config_path(value: str) -> bool:
    if not value.strip():
        return False
    path = Path(value)
    return not path.is_absolute() and ".." not in path.parts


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


def sync_model_defaults(config_path: Path, *, dry_run: bool = False) -> bool:
    """Remove legacy Codex policy, preserving other TOML and comments.

    The caller validates the existing config before allowing this write.
    """

    before = config_path.read_bytes().decode("utf-8")
    document = tomlkit.parse(before)

    for path in (("review", "codex"), ("alignment_review",)):
        removed = False
        for key in ("model", "effort"):
            # Dotted assignments can produce a transient OutOfOrderTableProxy;
            # obtain a fresh view after each deletion changes its backing tables.
            table = _toml_table_at(document, path)
            if table is not None and key in table:
                del table[key]
                removed = True
        if removed:
            _prune_empty_policy_tables(document, path)
    after = tomlkit.dumps(document)
    if after != before and not dry_run:
        config_path.write_bytes(after.encode("utf-8"))
    return after != before


def _toml_table_at(document: Any, path: tuple[str, ...]) -> Any:
    table = document
    for key in path:
        if key not in table:
            return None
        table = table[key]
    return table


def _prune_empty_policy_tables(document: Any, path: tuple[str, ...]) -> None:
    for depth in range(len(path), 0, -1):
        table = _toml_table_at(document, path[:depth])
        if table is not None and not table:
            comment = getattr(getattr(table, "trivia", None), "comment", "")
            if comment:
                document.append(None, tomlkit.items.Comment(tomlkit.items.Trivia(comment=comment)))
            # Standalone comments still belong to the operator, even when
            # their surrounding legacy table has become empty.
            for _, item in getattr(getattr(table, "value", None), "body", ()):
                if isinstance(item, tomlkit.items.Comment):
                    document.append(None, item)
            del _toml_table_at(document, path[: depth - 1])[path[depth - 1]]


def initial_config_text(
    project_name: str, flavor: str, *, update_agents_md: bool = True, implicit_surfaces: bool = False
) -> str:
    """Return the init config; the legacy update_agents_md argument is ignored."""

    surfaces = ", ".join(f'"{surface}"' for surface in default_surfaces_for_flavor(flavor))
    lines = [
        "[project]",
        f'name = "{project_name}"',
        f'flavor = "{flavor}"',
        "",
    ]
    if not implicit_surfaces:
        lines.extend(["[surfaces]", f"enabled = [{surfaces}]", ""])
    return "\n".join(lines)


def config_help() -> dict[str, Any]:
    """Return machine-readable guidance for safe config edits."""

    return {
        "purpose": "Use durable agent-flow.config changes for workflow policy, reviews, prompt inputs, and project knowledge. Prompts are rendered on demand by agent-flow agent prompt <mode>.",
        "codex_review_policy": {
            "managed_implementation": "AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW selects correctness, architecture, verification including documentation, and workspace coordination. Standalone review policies are independent.",
            "ownership": "Package-owned defaults apply immediately; legacy project model/effort values are ignored and removed on sync in embedded and stealth storage. Init writes none.",
            "alignment": {
                "coordinator": f"{ALIGNMENT_REVIEW.model}:{ALIGNMENT_REVIEW.effort}",
                "roles": {
                    role: f"{selection.model}:{selection.effort}" for role, selection in ALIGNMENT_REVIEW_ROLES.items()
                },
                "policy": "Fixed package-owned roles with no model/effort environment override. The former AGENT_FLOW_CODEX_ALIGNMENT_REVIEW variable is ignored, including empty or malformed values. Documentation and repository-alignment children run independently; configured checklists use Luna/high workers. The coordinator verifies findings and reconciles coverage.",
            },
            "tasks": {
                task: {"variable": variable, "default": f"{selection.model}:{selection.effort}"}
                for task, (variable, selection) in CODEX_TASK_DEFAULTS.items()
            },
            "override": "model:effort[:tier]; exactly two or three non-empty colon-separated fields, with surrounding whitespace ignored. Each task replaces its complete selection; unset restores its default. Empty or malformed values fail before launch. No shared presets or partial field overrides; selections are never persisted.",
            "efforts": list(CODEX_EFFORTS),
            "tier": "Omitting tier retains Codex's preference; explicit fast or another tier is passed to Codex. Provider support is authoritative; no fallback.",
            "scope": "Codex reviews only; owner launches and Claude selection are unchanged. Routine human-facing output omits model/effort announcements; existing machine metadata and native transcripts retain their contracts.",
        },
        "safe_update_flow": [
            "Read agent-flow.config and this help.",
            "Write the intended config to a temporary file.",
            "Run agent-flow agent validate config --intended <path>.",
            "Replace agent-flow.config only when validation returns ok: true.",
            "Run agent-flow agent sync.",
        ],
        "do_not_edit_directly": [],
        "extension_points": [
            {
                "table": "components.<id>",
                "use": "Declare package context within one repository-wide workflow. Optional scoped authorities supplement shared guidance; paths resolve against the source checkout, including in stealth mode.",
                "fields": {
                    "path": "required existing source-relative package directory; '.' is valid",
                    "flavor": sorted(FLAVOR_SURFACES),
                    "canonical_docs.<doc_id>.paths": "legacy source-relative documentation paths",
                    "documentation": "scoped path and glob rules with roles, optional label and optional openapi format or an exclusion",
                    "test_review.checklist_path": "required source-relative Markdown path when a component checklist is configured",
                    "test_review.checklist_section": "optional checklist heading",
                },
            },
            {
                "table": "project",
                "use": "Infer missing or bootstrap flavors from repository evidence. Preserve a saved explicit flavor during repairs; use validate config --allow-flavor-change only when the user requests a flavor change. --initial remains available for first-run tailoring.",
                "fields": {
                    "name": "project display name",
                    "flavor": sorted(FLAVOR_SURFACES),
                },
            },
            {
                "table": "surfaces",
                "use": (
                    "Select contact surfaces the workflow should emphasize. A saved explicit enabled list is user-owned "
                    "and config migrations preserve its valid values and ordering unless the user explicitly changes "
                    "it; invalid IDs or non-string entries require an explicit repair decision instead of default "
                    "replacement. Missing lists and first-run bootstrap values are defaults to tailor from repository "
                    "evidence and existing workflow prompts, not established user preferences."
                ),
                "fields": {"enabled": sorted(SURFACE_CATALOG)},
            },
            {
                "table": "workflow",
                "use": "Configure numbering and launch/workbook behavior; change folders always live under changes/.",
                "fields": {
                    "sequence_digits": "positive integer",
                    "start_launches_agent": "boolean",
                    "workbook_required_for_managed_changes": "boolean",
                },
            },
            {
                "table": "visual_moments",
                "use": "Opt in to screenshot evidence for named visual moments in app briefs.",
                "fields": {"instruction": "optional project-specific screenshot capture instruction string"},
            },
            {
                "table": "design_review",
                "use": "Configure the whole-UI design review: agent-flow empties its own screenshots directory, runs the repository's capture command once, requires images for every theme and viewport variant, then has independent read-only reviewers judge every screenshot in parallel: a taste lens against a canned visual rubric, and, when alignment docs are configured, a design-system alignment lens against the design system those docs describe and link. The report is satisfied only when every lens is. It is a standalone loop, not part of the implementation workflow. A web-app component may declare its own components.<id>.design_review table with the same fields, selected with --component <id>; its id must match [A-Za-z0-9][A-Za-z0-9._-]*.",
                "fields": {
                    "capture": "required non-empty argv list run from the source root without a shell, also for component tables, so a component command names its directory; it must write each variant's images to the directory named in AGENT_FLOW_DESIGN_VARIANTS (JSON objects with id, theme, viewport, width, height and absolute directory) under AGENT_FLOW_SCREENSHOTS_DIR. There is no screenshots setting: the directory is changes/current/design-review/screenshots when embedded and design-review/screenshots under machine-local state in stealth, with component scopes under design-review/components/<id>/screenshots.",
                    "docs": "optional list of source-relative Markdown paths, such as design and behavior documents, shared by both lenses as authorities; lens inputs are independent of documentation labels, and missing files fail when the review runs",
                    "taste": "optional table with only docs: source-relative Markdown paths of local taste rules given only to the taste lens",
                    "alignment": "optional table with only a non-empty docs list: source-relative Markdown paths describing the design system (links such as a Figma library, which themes it covers directly and how others translate, component families, local components and deliberate deviations), given only to the alignment lens and enabling it; reviewers open linked sources with their own tools, and a needed but inaccessible source makes that lens incomplete",
                    "themes": 'optional non-empty list of unique ids matching [a-z][a-z0-9-]*; default ["light", "dark"]',
                    "viewports": "optional non-empty list of {id, width, height} tables with unique ids matching [a-z][a-z0-9-]* and positive integer sizes; default desktop 1440x900 and mobile 390x844",
                },
            },
            {
                "table": "architecture_review",
                "use": "Control the web-app architecture standard's design review recommendation for the root and every web-app component; --no-design-review disables it for one invocation.",
                "fields": {"design_review": "optional boolean, default true; false reports the item not applicable"},
            },
            {
                "table": "adapters",
                "use": "Select the default launch provider; an explicit --provider flag and a detected Claude Code host take precedence.",
                "fields": {"default": list(_ADAPTER_PROVIDERS)},
            },
            {
                "table": "adapters.codex",
                "use": "Configure the Codex launch adapter. Availability is inferred from the command on PATH.",
                "fields": {
                    "command": "executable name or path",
                    "args": "list of string arguments",
                    "mode": sorted(_ADAPTER_MODES),
                    "skill_dir": "legacy cleanup path; project-relative path",
                },
            },
            {
                "table": "adapters.claude",
                "use": "Configure the Claude launch adapter. Availability is inferred from the command on PATH. Extra arguments conflicting with review-owned options are rejected only for reviews.",
                "fields": {
                    "command": "executable name or path",
                    "args": "list of string arguments",
                    "mode": sorted(_ADAPTER_MODES),
                },
            },
            {
                "table": "review",
                "use": "Select the independent read-only review provider; omitted, it follows adapters.default. An explicit --agent flag overrides it for one call.",
                "fields": {"provider": list(_ADAPTER_PROVIDERS)},
            },
            {
                "table": "review.codex",
                "use": "Legacy Codex review policy; ignored immediately and removed on sync. See codex_review_policy for task environment controls.",
                "fields": {
                    "model": "legacy; ignored and removed on sync",
                    "effort": "legacy; ignored and removed on sync",
                },
            },
            {
                "table": "review.claude",
                "use": "Configure Claude reviews; model is required when Claude is selected and omitted effort uses the provider default.",
                "fields": {
                    "model": "model identifier string; required when Claude is selected",
                    "effort": list(_CLAUDE_EFFORTS),
                },
            },
            {
                "table": "alignment_review",
                "use": "Legacy Codex alignment policy; ignored and removed on sync. Alignment uses review.provider; Claude uses review.claude.",
                "fields": {
                    "model": "legacy; ignored and removed on sync",
                    "effort": "legacy; ignored and removed on sync",
                },
            },
            {
                "table": "instructions",
                "use": "Legacy instruction settings; sync uses the path only to remove the managed block.",
                "fields": {
                    "update_agents_md": "legacy boolean; accepted and ignored",
                    "agents_md_path": "legacy project-relative path; sync uses it only to remove the managed block",
                },
            },
            {
                "table": "integration",
                "use": "Control tracked repository integrations; Git inspection is read-only.",
                "fields": {
                    "update_pyproject": "legacy boolean; accepted and ignored",
                    "manage_gitignore": "boolean; keep changes/current/ and changes/briefs/.gates/ listed in .gitignore",
                },
            },
            {
                "table": "git",
                "use": "Legacy preferences accepted for compatibility; agent-flow never creates or switches branches.",
                "fields": {
                    "enabled": "legacy boolean; accepted for compatibility, Git inspection remains read-only",
                    "branch_prefix": "legacy string; accepted for compatibility, has no effect",
                    "create_branch_on_start": "legacy boolean; accepted for compatibility, never creates or switches branches",
                },
            },
            {
                "table": "documentation",
                "fields": {
                    "<quoted checkout-relative path or glob>": '{ role = "reference", label = "architecture" } or { exclude = true }'
                },
                "use": 'Root or components.<id>.documentation. Exact entries replace globs. Optional format = "openapi" selects specialized inspection. Choose one primary label (canonical, architecture, testing, design, behavior) for standing authority. Omit it for context. Roles: guide, reference, usage-example, standard, record, index, plan.',
            },
            {
                "table": "canonical_docs.<id>",
                "use": "Legacy input. Configure reviews each path in scope and preserves obligations and jobs. Resolve ambiguous authority before replacement.",
                "fields": {
                    "paths": "list of project-relative documentation paths",
                },
            },
            {
                "table": "test_review",
                "use": "Select per-scenario rules from a whole file or a heading and its subsections. PR and implementation reviews apply each applicable item to every new or edited test scenario. Alignment review applies it to all existing tests in scope. Use the testing label for general guidance.",
                "fields": {
                    "checklist_path": "required project-relative Markdown checklist file path",
                    "checklist_section": "optional Markdown heading text inside checklist_path",
                },
            },
        ],
    }
