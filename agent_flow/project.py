"""Public project facade."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_flow.brief import resolve_brief_path, validate_brief
from agent_flow.config import load_config
from agent_flow.models import ProjectConfig, ValidationResult
from agent_flow.paths import discover_root
from agent_flow.workflow import (
    finish_change,
    init_project,
    new_change,
    render_prompts,
    start_change,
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
        return cls(root=root, config=load_config(root))

    @classmethod
    def init(
        cls,
        root: Path | None = None,
        *,
        name: str | None = None,
        flavor: str = "python-lib",
        update_agents_md: bool = True,
    ) -> "Project":
        """Initialize and return an agent-flow project."""

        project_root = (root or Path.cwd()).resolve()
        config = init_project(project_root, name=name, flavor=flavor, update_agents_md=update_agents_md)
        return cls(root=project_root, config=config)

    def new_change(self, slug: str, flavor: str | None = None) -> Any:
        """Create a new managed Change Brief."""

        if flavor and flavor != self.config.flavor:
            self.config.flavor = flavor
        path = new_change(self.config, slug)
        from agent_flow.brief import read_brief

        return read_brief(path)

    def clarify(self, brief_or_request: str) -> dict[str, Any]:
        """Return clarification handoff context.

        The actual clarification loop is owned by an agent using the rendered prompt.
        This method deliberately does not claim readiness without a quality-gate record.
        """

        try:
            brief_path = resolve_brief_path(self.config, brief_or_request)
        except FileNotFoundError:
            brief_path = new_change(self.config, brief_or_request)
        validation = validate_brief(self.config, brief_path)
        return {
            "brief_path": str(brief_path),
            "prompt_path": str(self.config.paths.prompts / "agent-flow-clarify.md"),
            "validation": validation.to_dict(),
        }

    def start(self, brief_or_id: str) -> dict[str, Any]:
        """Start a managed change."""

        return start_change(self.config, brief_or_id)

    def finish(self) -> dict[str, Any]:
        """Finish and archive the current managed change."""

        return finish_change(self.config)

    def status(self) -> dict[str, Any]:
        """Return mechanical status."""

        return status(self.config)

    def render_prompts(self) -> list[Path]:
        """Render project prompts."""

        return render_prompts(self.config)

    def sync(self) -> "Project":
        """Refresh the project-local embedded installation."""

        self.config = sync_project(self.root)
        return self

    def validate_brief(self, brief_or_id: str) -> ValidationResult:
        """Validate one brief."""

        return validate_brief(self.config, resolve_brief_path(self.config, brief_or_id))
