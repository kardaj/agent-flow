"""Public project facade."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from agent_flow.brief import resolve_brief_path, validate_brief
from agent_flow.config import load_config
from agent_flow.models import ProjectConfig, ValidationResult
from agent_flow.paths import discover_root
from agent_flow.workflow import (
    activate_change,
    finish_change,
    init_project,
    new_change,
    status,
    sync_project,
)


class Project:
    """Importable API for agent-flow projects."""

    def __init__(self, root: Path, config: ProjectConfig) -> None:
        self.root = root
        self.config = config

    @classmethod
    def discover(cls, start: Path | None = None) -> "Project":
        """Discover and load a project from a starting path."""

        root = discover_root(start)
        config = load_config(root)
        return cls(root=config.paths.root, config=config)

    @classmethod
    def init(
        cls,
        root: Path | None = None,
        *,
        name: str | None = None,
        flavor: str = "python-lib",
        update_agents_md: bool = True,
        mode: str = "embedded",
    ) -> "Project":
        """Initialize a project; the legacy update_agents_md argument is ignored."""

        project_root = (root or Path.cwd()).resolve()
        if mode == "stealth":
            from agent_flow.storage import OPTIONS, register_project

            token = OPTIONS.set(replace(OPTIONS.get(), mode="stealth"))
            try:
                paths = register_project(project_root, name=name, flavor=flavor)
                return cls(root=paths.root, config=load_config(paths.root))
            finally:
                OPTIONS.reset(token)
        if mode != "embedded":
            raise ValueError("mode must be embedded or stealth")
        from agent_flow.storage import resolve_paths

        if resolve_paths(project_root).workspace_id:
            raise ValueError("init is repository-scoped; enter a member and select --mode embedded or --mode stealth")
        config = init_project(project_root, name=name, flavor=flavor, update_agents_md=update_agents_md)
        return cls(root=project_root, config=config)

    def new_change(self, slug: str, flavor: str | None = None) -> Any:
        """Create a new managed Change Brief."""

        if flavor and flavor != self.config.flavor:
            self.config = replace(self.config, flavor=flavor)
        path = new_change(self.config, slug)
        from agent_flow.brief import read_brief

        return read_brief(path)

    def implement(self, brief_or_id: str) -> dict[str, Any]:
        """Activate a reviewed managed change without launching a provider or changing Git."""

        result = activate_change(self.config, brief_or_id)
        if self.config.paths.external:
            self._reload_external()
        return result

    def finish(self) -> dict[str, Any]:
        """Finish and archive the current managed change."""

        result = finish_change(self.config)
        if self.config.paths.external:
            self._reload_external()
        return result

    def status(self) -> dict[str, Any]:
        """Return mechanical status."""

        return status(self.config)

    def sync(self) -> "Project":
        """Refresh configuration defaults and workflow setup."""

        if self.config.paths.external:
            self._reload_external(sync=True)
        else:
            self.config = sync_project(self.root)
        return self

    def _reload_external(self, *, sync: bool = False) -> None:
        from agent_flow.storage import OPTIONS, StorageOptions

        paths = self.config.paths
        options = (
            StorageOptions(home=paths.work_home, workspace=paths.workspace_id)
            if paths.workspace_id
            else StorageOptions(home=paths.work_home, config=None if paths.layered else paths.config, mode="stealth")
        )
        token = OPTIONS.set(options)
        try:
            self.config = sync_project(self.root) if sync else load_config(self.root)
        finally:
            OPTIONS.reset(token)

    def validate_brief(self, brief_or_id: str) -> ValidationResult:
        """Validate one brief."""

        return validate_brief(self.config, resolve_brief_path(self.config, brief_or_id))
