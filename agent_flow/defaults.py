"""Shared model and reasoning policy shipped to repositories by ``sync``.

Choose each workflow's preset here. Repository model/effort settings are
materialized copies of this policy and are overwritten on every sync.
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
