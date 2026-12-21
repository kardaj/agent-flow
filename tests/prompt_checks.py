"""Read structured prompt inputs independently of the application's serializers."""

import json
import re
from collections.abc import Iterator
from typing import Any

from jinja2 import ChoiceLoader, DictLoader, StrictUndefined

from agent_flow.flavors import SURFACE_CATALOG
from agent_flow.templates import template_environment

REVIEW_ROLES = {role: f"partials/{role}-review-role.md.j2" for role in ("general", "feasibility", "documentation")}


def assert_review_role(prompt: str, expected: str) -> None:
    """Check the complete role block in a captured provider invocation."""
    assert expected in REVIEW_ROLES
    for role, resource in REVIEW_ROLES.items():
        block = PromptProbe()(resource, {})
        assert block and prompt.count(block) == int(role == expected), resource


def assert_design_guidance(prompt: str, role: str | None = None) -> None:
    shared = PromptProbe()("partials/design-principles.md.j2", {}).strip()
    assert shared and prompt.count(shared) == int(role is not None)
    for phrase in (
        "facts are authoritative",
        "rule out invalid combinations",
        "history that cannot be reconstructed",
        "audit, ordering or recovery",
        "operation identity",
        "distinct intentional actions",
        "replay an uncertain write",
        "one transaction for related writes",
        "rollback cannot undo a remote call",
        "recovery even after commit",
    ):
        assert phrase in shared
    applications = {
        "clarify": ("required outcome from suggested mechanisms", "Preserve explicit constraints"),
        "feasibility": ("material risk or unnecessary obligation", "smallest safe contract change"),
        "implement": ("when fixing findings", "reconsider the underlying representation"),
        "judgement": (
            "failure states each alternative eliminates",
            "independent Judgement Agent for one engineering question",
        ),
        "Architecture": (
            "sources of truth and recovery costs",
            "concrete consequence and a credible simpler approach",
            "preference alone advisory",
        ),
        "Correctness": (
            "concurrent, interrupted or reordered",
            "observable partial results",
            "plausible failing sequence and the regression test",
        ),
    }
    for recipient, phrases in applications.items():
        for phrase in phrases:
            assert prompt.count(phrase) == int(recipient == role), phrase


def assert_delivery_guidance(prompt: str, *, planning: bool) -> None:
    """Check that the intended delivery phase reaches this recipient."""
    render = PromptProbe()
    for mode in ("review-brief", "implement"):
        block = render("partials/delivery-evidence.md.j2", {"mode": mode, "managed_delivery": True}).strip()
        assert block and prompt.count(block) == int((mode == "review-brief") == planning), mode


def configuration_sources(prompt: str) -> list[str]:
    """Read the three source values in configuration, flavor, surface order."""
    return re.findall(r"(?m)^[^:\n]+: (bootstrap|missing|saved|explicit|default)$", prompt)


def listed_surfaces(prompt: str) -> list[str]:
    """Distinguish catalog rows from later instructions mentioning the same IDs."""
    rows = re.findall(r"(?m)^- `([^`\n]+)`: (.+)$", prompt)
    return [
        key
        for key, label in rows
        if (key in SURFACE_CATALOG and label == SURFACE_CATALOG[key].label)
        or label == "Unknown configured surface (requires repair)"
    ]


class PromptProbe:
    def __init__(self, *resources):
        self.resources = resources
        self.env = template_environment().overlay(undefined=StrictUndefined)
        self.env.loader = ChoiceLoader([DictLoader({name: f"<<{name}>>" for name in resources}), self.env.loader])
        self.contexts = {}

    def __call__(self, name, context):
        self.contexts[name] = context
        return self.env.get_template(name).render(**context)

    def assert_blocks(self, output, *expected):
        for path in self.resources:
            assert output.count(f"<<{path}>>") == expected.count(path), path


def objects(prompt: str) -> Iterator[dict[str, Any]]:
    """Yield objects from JSON blocks in a Markdown prompt, including nested inventories."""

    def walk(value):
        if isinstance(value, dict):
            yield value
            for child in value.values():
                yield from walk(child)
        elif isinstance(value, list):
            for child in value:
                yield from walk(child)

    decoder = json.JSONDecoder()
    # Inventories may be standalone or follow a Markdown field label.
    end = 0
    for match in re.finditer(r"(?m)^(?:[^\n{}\[\]]+: )?[ \t]*(?=[\[{])", prompt):
        if match.end() < end:
            continue
        try:
            value, end = decoder.raw_decode(prompt, match.end())
        except json.JSONDecodeError:
            continue
        yield from walk(value)


def document_labels(prompt: str) -> set[str | None]:
    return {row["label"] for row in objects(prompt) if "label" in row and "path" in row}
