"""Package-owned Codex review policy and complete task environment selections."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelDefaults:
    """A model version and its reasoning effort, updated together."""

    model: str
    effort: str
    tier: str | None = None


LUNA = ModelDefaults(model="gpt-6-luna", effort="xhigh")
SOL = ModelDefaults(model="gpt-6.2-sol", effort="high")
BEHAVIORS_AUTHOR = ModelDefaults(model="gpt-6.2-sol", effort="high")

REVIEW = LUNA
COMMIT_SUBJECT = ModelDefaults(model=LUNA.model, effort="low")
ALIGNMENT_REVIEW = SOL
ALIGNMENT_REVIEW_ROLES = {
    "documentation": SOL,
    "repository": SOL,
    "checklist": ModelDefaults(model=LUNA.model, effort="high"),
}
TESTING_REVIEW = SOL
ARCHITECTURE_REVIEW = SOL
DESIGN_REVIEW = SOL

CODEX_TASK_DEFAULTS = {
    "review-brief": ("AGENT_FLOW_CODEX_BRIEF_REVIEW", REVIEW),
    "review": ("AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW", REVIEW),
    "testing-review": ("AGENT_FLOW_CODEX_TESTING_REVIEW", TESTING_REVIEW),
    "architecture-review": ("AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW", ARCHITECTURE_REVIEW),
    "design-review": ("AGENT_FLOW_CODEX_DESIGN_REVIEW", DESIGN_REVIEW),
}
# Codex's documented levels; model support remains the provider's responsibility.
CODEX_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent")


def codex_task_selection(task: str, environ: Mapping[str, str]) -> ModelDefaults:
    """Resolve only this task, without persisting or inheriting partial selections."""

    if task == "alignment-review":
        return ALIGNMENT_REVIEW
    variable, default = CODEX_TASK_DEFAULTS[task]
    if variable not in environ:
        return default
    fields = [field.strip() for field in environ[variable].split(":")]
    if len(fields) not in (2, 3) or not all(fields) or fields[1] not in CODEX_EFFORTS:
        raise ValueError(
            f"{variable}: expected model:effort[:tier] with non-empty fields; "
            f"effort must be one of {', '.join(CODEX_EFFORTS)}"
        )
    return ModelDefaults(fields[0], fields[1], fields[2] if len(fields) == 3 else None)
