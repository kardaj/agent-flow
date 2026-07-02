"""Configuration loading and writing."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from agent_flow.flavors import SURFACE_CATALOG, default_surfaces_for_flavor
from agent_flow.models import ProjectConfig, ProjectPaths

_MISSING = object()

_ALWAYS_PERSISTED_CONFIG_PATHS = (
    ("project", "name"),
    ("project", "flavor"),
    ("surfaces", "enabled"),
)

_PERSISTED_CONFIG_PATHS = (
    *_ALWAYS_PERSISTED_CONFIG_PATHS,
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
    ("templates", "rendered_prompts_dir"),
    ("instructions", "update_agents_md"),
    ("instructions", "agents_md_path"),
    ("instructions", "implementation_prompt_path"),
    ("adapters", "codex", "enabled"),
    ("adapters", "codex", "command"),
    ("adapters", "codex", "args"),
    ("adapters", "codex", "mode"),
    ("adapters", "codex", "skill_dir"),
    ("git", "enabled"),
    ("git", "trunk_branch"),
    ("git", "branch_prefix"),
    ("git", "create_branch_on_start"),
    ("git", "merge_on_finish"),
)
_ALWAYS_PERSISTED_CONFIG_PATH_SET = set(_ALWAYS_PERSISTED_CONFIG_PATHS)


def default_config_dict(project_name: str, flavor: str) -> dict[str, Any]:
    """Return default project config as nested dictionaries."""

    enabled_surfaces = default_surfaces_for_flavor(flavor)
    return {
        "project": {"name": project_name, "flavor": flavor},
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
            "agents_md_path": "AGENTS.md",
            "implementation_prompt_path": "prompts/agent-flow-implement.md",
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
                "inject_into": ["clarify", "implement", "review"],
                "optional": True,
            },
            "behaviors": {
                "paths": ["docs/behaviors.md"],
                "inject_into": ["clarify", "implement", "review"],
                "optional": True,
            },
            "testing": {
                "paths": ["docs/testing.md"],
                "inject_into": ["clarify", "implement", "review"],
                "optional": True,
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
    return sparse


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

    project = data.get("project", {})
    workflow = data.get("workflow", {})
    templates = data.get("templates", {})
    instructions = data.get("instructions", {})
    archive = data.get("archive", {})
    surfaces = data.get("surfaces", {})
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
        update_agents_md=bool(instructions.get("update_agents_md", True)),
        implementation_prompt_path=str(
            instructions.get("implementation_prompt_path", "prompts/agent-flow-implement.md")
        ),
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


def write_config(path: Path, data: dict[str, Any]) -> None:
    """Write a small TOML document without depending on a TOML writer."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_dumps_toml(data))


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
