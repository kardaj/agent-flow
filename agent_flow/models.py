"""Data models for agent-flow."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from agent_flow.defaults import ALIGNMENT_REVIEW, REVIEW

if TYPE_CHECKING:
    from agent_flow.workspace_context import WorkspaceContext

BRIEFS_DIR = Path("changes/briefs")
CURRENT_DIR = Path("changes/current")
DONE_DIR = Path("changes/done")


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
    briefs: Path
    current: Path
    done: Path
    agents_md: Path
    gate_dir: Path
    artifacts_registry: Path
    mode: str = "embedded"
    project_id: str = ""
    remote: str = ""
    branch: str = ""
    checkout_id: str = ""
    execution_id: str = ""
    work_home: Path | None = None
    project_store: Path | None = None
    local_state: Path | None = None
    binding: Path | None = None
    workspace_id: str = ""
    layered: bool = False

    @property
    def external(self) -> bool:
        return self.mode in {"stealth", "workspace"}

    def display(self, path: Path) -> str:
        """Use relative source paths and absolute external workflow paths."""
        return str(path.relative_to(self.root)) if path.is_relative_to(self.root) else str(path)

    @classmethod
    def from_root(
        cls,
        root: Path,
        *,
        agents_md_path: str = "AGENTS.md",
    ) -> "ProjectPaths":
        agent_flow_dir = root / ".agent-flow"
        return cls(
            root=root,
            agent_flow_dir=agent_flow_dir,
            config=root / "agent-flow.config",
            briefs=root / BRIEFS_DIR,
            current=root / CURRENT_DIR,
            done=root / DONE_DIR,
            agents_md=root / agents_md_path,
            gate_dir=root / CURRENT_DIR / "gates",
            artifacts_registry=root / CURRENT_DIR / "artifacts.json",
        )


@dataclass(frozen=True)
class WorkflowSettings:
    """Durable workflow numbering and launch behavior."""

    sequence_digits: int = 4
    start_launches_agent: bool = True
    workbook_required_for_managed_changes: bool = True


@dataclass(frozen=True)
class ProviderSettings:
    """Launch adapter settings for one agent provider."""

    command: str = ""
    args: tuple[str, ...] = ()
    mode: str = "interactive"
    skill_dir: str = ""


@dataclass(frozen=True)
class AdapterSettings:
    """Launch adapter selection and per-provider settings."""

    default: str = "codex"
    codex: ProviderSettings = ProviderSettings(command="codex", skill_dir=".agents/skills/agent-flow")
    claude: ProviderSettings = ProviderSettings(command="claude")


@dataclass(frozen=True)
class ReviewerSettings:
    """Read-only reviewer settings for one provider."""

    model: str | None = None
    effort: str | None = None


@dataclass(frozen=True)
class ReviewSettings:
    """Independent read-only review configuration."""

    provider: str = "codex"
    codex: ReviewerSettings = ReviewerSettings(model=REVIEW.model, effort=REVIEW.effort)
    claude: ReviewerSettings = ReviewerSettings()


@dataclass(frozen=True)
class InstructionSettings:
    """Legacy instruction settings, with a path retained for migration cleanup."""

    update_agents_md: bool = True
    agents_md_path: str = "AGENTS.md"


@dataclass(frozen=True)
class IntegrationSettings:
    """Tracked repository integrations."""

    update_pyproject: bool = True
    manage_gitignore: bool = True


@dataclass(frozen=True)
class GitSettings:
    """Legacy Git preferences retained for configuration compatibility; never mutate Git."""

    enabled: bool = True
    branch_prefix: str = "change/"
    create_branch_on_start: bool = False


@dataclass(frozen=True)
class TestReviewSettings:
    """Test checklist for changed scenarios or a repository-wide alignment review."""

    checklist_path: str
    checklist_section: str | None = None


@dataclass(frozen=True)
class Viewport:
    """One design review viewport size in CSS pixels."""

    id: str
    width: int
    height: int


DEFAULT_THEMES = ("light", "dark")
DEFAULT_VIEWPORTS = (Viewport("desktop", 1440, 900), Viewport("mobile", 390, 844))


@dataclass(frozen=True)
class DesignReviewSettings:
    """A repository capture hook, its theme-by-viewport variant matrix and the documents each lens applies.

    `docs` are shared by both lenses; `taste_docs` add local taste rules; non-empty `alignment_docs` describe the
    design system and enable the alignment lens.
    """

    capture: tuple[str, ...]
    docs: tuple[str, ...] = ()
    themes: tuple[str, ...] = DEFAULT_THEMES
    viewports: tuple[Viewport, ...] = DEFAULT_VIEWPORTS
    taste_docs: tuple[str, ...] = ()
    alignment_docs: tuple[str, ...] = ()

    @property
    def lenses(self) -> tuple[str, ...]:
        return ("taste", "alignment") if self.alignment_docs else ("taste",)

    def lens_docs(self, lens: str) -> tuple[str, ...]:
        """Shared documents followed by the lens's own, each path once."""
        bucket = self.taste_docs if lens == "taste" else self.alignment_docs
        return tuple(dict.fromkeys((*self.docs, *bucket)))

    @property
    def all_docs(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*self.docs, *self.taste_docs, *self.alignment_docs)))


@dataclass(frozen=True)
class ComponentConfig:
    """Package context inside one repository workflow, without file ownership."""

    path: str
    flavor: str
    canonical_docs: dict[str, tuple[str, ...]] = field(default_factory=dict)
    test_review: TestReviewSettings | None = None
    design_review: DesignReviewSettings | None = None
    documentation: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class ProjectConfig:
    """Project configuration used by CLI and library workflows."""

    name: str
    flavor: str
    paths: ProjectPaths
    surfaces: tuple[str, ...] = ()
    workflow: WorkflowSettings = WorkflowSettings()
    adapters: AdapterSettings = AdapterSettings()
    review: ReviewSettings = ReviewSettings()
    instructions: InstructionSettings = InstructionSettings()
    integration: IntegrationSettings = IntegrationSettings()
    git: GitSettings = GitSettings()
    canonical_docs: dict[str, tuple[str, ...]] = field(default_factory=dict)
    test_review: TestReviewSettings | None = None
    configured_surfaces: tuple[str, ...] | None = None
    retired_settings: dict[str, Any] = field(default_factory=dict)
    visual_moments_instruction: str | None = None
    alignment_review: ReviewerSettings = ReviewerSettings(model=ALIGNMENT_REVIEW.model, effort=ALIGNMENT_REVIEW.effort)
    components: dict[str, ComponentConfig] = field(default_factory=dict)
    configured_flavor: str | None = None
    design_review: DesignReviewSettings | None = None
    documentation: dict[str, dict[str, Any]] = field(default_factory=dict)
    architecture_design_review: bool = True
    workspace: WorkspaceContext | None = None
    effective_data: dict[str, Any] | None = None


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
