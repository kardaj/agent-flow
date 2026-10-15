"""Shared model and reasoning policy for review workflows.

Quality-gate and alignment settings are materialized by sync. Testing review
uses its dedicated policy directly, including in uninitialized repositories.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelDefaults:
    """A model version and its reasoning effort, updated together."""

    model: str
    effort: str


LUNA = ModelDefaults(model="gpt-6-luna", effort="xhigh")
SOL = ModelDefaults(model="gpt-6.1-sol", effort="xhigh")

REVIEW = LUNA
ALIGNMENT_REVIEW = LUNA
TESTING_REVIEW = ModelDefaults(model=SOL.model, effort="high")
