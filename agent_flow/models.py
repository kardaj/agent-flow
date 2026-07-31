"""Data models for agent-flow."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class BriefStatus(StrEnum):
    """Durable status values for managed change briefs."""

    TODO = "todo"
    DONE = "done"


class GateName(StrEnum):
    """Known quality gate names."""

    BRIEF_REVIEW = "brief-review"
    IMPLEMENTATION_REVIEW = "implementation-review"


class GateState(StrEnum):
    """Mechanical quality-gate freshness states."""

    REQUIRED = "QUALITY_GATE_REQUIRED"
    FRESH = "QUALITY_GATE_FRESH"
    NOT_REQUIRED = "QUALITY_GATE_NOT_REQUIRED"
    BLOCKED = "QUALITY_GATE_BLOCKED"


@dataclass(frozen=True)
class ProjectPaths:
    """Resolved project paths."""

    root: Path
    agent_flow_dir: Path
    config: Path
    templates: Path
    prompts: Path
    briefs: Path
    current: Path
    done: Path
    agents_md: Path
    gate_dir: Path
    artifacts_registry: Path

    @classmethod
    def from_root(
        cls,
        root: Path,
        *,
        briefs_dir: str = "changes/briefs",
        current_dir: str = "changes/current",
        done_dir: str = "changes/done",
        prompts_dir: str = "prompts",
        agents_md_path: str = "AGENTS.md",
    ) -> "ProjectPaths":
        agent_flow_dir = root / ".agent-flow"
        return cls(
            root=root,
            agent_flow_dir=agent_flow_dir,
            config=root / "agent-flow.config",
            templates=agent_flow_dir / "templates",
            prompts=root / prompts_dir,
            briefs=root / briefs_dir,
            current=root / current_dir,
            done=root / done_dir,
            agents_md=root / agents_md_path,
            gate_dir=root / current_dir / "gates",
            artifacts_registry=root / current_dir / "artifacts.json",
        )


@dataclass
class ProjectConfig:
    """Project configuration used by CLI and library workflows."""

    name: str
    flavor: str
    paths: ProjectPaths
    sequence_digits: int = 4
    start_launches_agent: bool = True
    workbook_required_for_managed_changes: bool = True
    workbook_required_for_ad_hoc_tasks: bool = False
    archive_include: list[str] = field(default_factory=lambda: ["CHANGE.md", "SUMMARY.md", "artifacts/**"])
    archive_include_if_exists: list[str] = field(default_factory=lambda: ["WORKBOOK.md"])
    archive_exclude: list[str] = field(default_factory=lambda: ["notes/tmp/**", "logs/raw/**", "*.scratch.md"])
    enabled_surfaces: list[str] = field(default_factory=list)
    installation_mode: str = "shared"
    update_agents_md: bool = True
    agents_md_mode: str = "managed_block"
    agents_md_source_path: str = "AGENTS.md"
    implementation_prompt_path: str = "prompts/agent-flow-implement.md"
    update_pyproject: bool = True
    manage_gitignore: bool = True
    require_generated_files_ignored: bool = False
    git_enabled: bool = True
    trunk_branch: str = "develop"
    branch_prefix: str = "change/"
    create_branch_on_start: bool = True
    merge_on_finish: bool = True
    codex_enabled: bool = True
    codex_command: str = "codex"
    codex_args: list[str] = field(default_factory=list)
    codex_mode: str = "interactive"
    codex_skill_dir: str = ".agents/skills/agent-flow"
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChangeBrief:
    """A parsed Change Brief."""

    path: Path
    frontmatter: dict[str, Any]
    body: str

    @property
    def id(self) -> str:
        return str(self.frontmatter.get("id", ""))

    @property
    def sequence(self) -> int:
        return int(self.frontmatter.get("sequence", 0))

    @property
    def slug(self) -> str:
        return str(self.frontmatter.get("slug", ""))

    @property
    def status(self) -> BriefStatus | str:
        value = str(self.frontmatter.get("status", BriefStatus.TODO.value))
        try:
            return BriefStatus(value)
        except ValueError:
            return value


@dataclass
class ValidationMessage:
    """One validation message."""

    code: str
    message: str
    path: str | None = None


@dataclass
class ValidationResult:
    """Validation result with machine-readable messages."""

    ok: bool
    errors: list[ValidationMessage] = field(default_factory=list)
    warnings: list[ValidationMessage] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "errors": [message.__dict__ for message in self.errors],
            "warnings": [message.__dict__ for message in self.warnings],
        }
