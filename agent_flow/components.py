"""Scoped source authorities and package context for a repository workflow."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from agent_flow.models import ProjectConfig, TestReviewSettings


def canonical_groups(
    config: ProjectConfig, *, selected: set[tuple[str, str]] | None = None
) -> dict[str, tuple[str, ...]]:
    """Keep document IDs scoped, including when authors reuse local IDs."""

    def scoped(scope: str, paths: tuple[str, ...]) -> tuple[str, ...]:
        return paths if selected is None else tuple(path for path in paths if (scope, path) in selected)

    if config.workspace:
        groups = {}
        for item in config.workspace.members:
            if item.config is None:
                continue
            for key, paths in canonical_groups(item.config).items():
                groups[json.dumps(["member", item.member.name, key])] = tuple(
                    (Path(item.member.name) / path).as_posix() for path in paths
                )
        groups.update(
            {
                json.dumps(["checklist", scope]): (settings.checklist_path,)
                for scope, settings in checklists(config).items()
            }
        )
        return groups
    if not config.components:
        return {key: scoped("repository", paths) for key, paths in config.canonical_docs.items()}
    groups = {
        json.dumps(["repository", key]): scoped("repository", paths) for key, paths in config.canonical_docs.items()
    }
    for identifier, component in config.components.items():
        groups.update(
            {
                json.dumps(["component", identifier, key]): scoped(f"component:{identifier}", paths)
                for key, paths in component.canonical_docs.items()
            }
        )
    groups.update(
        {
            json.dumps(["checklist", scope]): scoped(scope, (settings.checklist_path,))
            for scope, settings in checklists(config).items()
        }
    )
    return groups


def checklist_area_prefix(scope: str) -> str:
    """A reversible, collision-free scope prefix within the existing area field."""
    return json.dumps(scope) + ": "


def checklists(config: ProjectConfig) -> dict[str, TestReviewSettings]:
    """Return all configured checklists with unambiguous scope identities."""
    if config.workspace:
        return {
            f"member:{item.member.name}:{scope}": replace(
                settings, checklist_path=(Path(item.member.name) / settings.checklist_path).as_posix()
            )
            for item in config.workspace.members
            if item.config is not None
            for scope, settings in checklists(item.config).items()
        }
    result = {"repository": config.test_review} if config.test_review else {}
    result.update(
        {
            f"component:{key}": component.test_review
            for key, component in config.components.items()
            if component.test_review
        }
    )
    return result


def component_rows(config: ProjectConfig) -> list[dict[str, Any]]:
    return [{"id": key, **asdict(component)} for key, component in config.components.items()]


def instruction_paths(config: ProjectConfig, component: str | None = None) -> list[str]:
    """Discover instruction candidates while retaining package and directory scope."""
    root = config.paths.root.resolve()
    # `paths.agents_md` is the legacy cleanup target; operational instructions are the checkout's own.
    paths = [root / "AGENTS.md"]
    if component is not None:
        directory = (root / config.components[component].path).resolve()
        for ancestor in reversed((directory, *directory.parents)):
            if ancestor.is_relative_to(root):
                paths.append(ancestor / "AGENTS.md")
        paths.extend(_nested_instructions(config, directory))
    return list(
        dict.fromkeys(
            path.resolve().relative_to(root).as_posix()
            for path in paths
            if path.resolve().is_relative_to(root) and path.is_file()
        )
    )


def _instruction_error(error: OSError) -> None:
    raise error


def _nested_instructions(config: ProjectConfig, directory: Path) -> list[Path]:
    other_roots = {
        (config.paths.root / component.path).resolve()
        for component in config.components.values()
        if (config.paths.root / component.path).resolve() != directory
    }
    generated = {".git", ".venv", "node_modules", ".build", "__pycache__"}
    paths = []
    for parent, directories, files in os.walk(directory, onerror=_instruction_error, followlinks=False):
        directories[:] = sorted(
            name for name in directories if name not in generated and (Path(parent) / name).resolve() not in other_roots
        )
        if "AGENTS.md" in files:
            paths.append(Path(parent) / "AGENTS.md")
    return paths


def authority_paths(config: ProjectConfig) -> list[Path]:
    return list(
        dict.fromkeys(
            config.paths.root / path
            for path in (
                *(path for paths in canonical_groups(config).values() for path in paths),
                *(settings.checklist_path for settings in checklists(config).values()),
            )
        )
    )
