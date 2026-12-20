"""Shared reviews setup for disposable test projects."""

from __future__ import annotations


def alignment_report() -> dict[str, object]:
    return {
        "schema_version": 1,
        "status": "blocked",
        "summary": "One configured document is missing.",
        "findings": [],
        "coverage": [
            {
                "document": "docs/policy.md",
                "status": "reviewed",
                "areas": ["CLI"],
                "evidence": "Inspected CLI errors.",
                "limitations": [],
            },
            {
                "document": "docs/unavailable.md",
                "status": "unavailable",
                "areas": [],
                "evidence": "Missing file.",
                "limitations": ["Missing document."],
            },
        ],
        "documentation_coherence": {
            "reviewer": "docs-reviewer",
            "status": "incomplete",
            "documents": ["docs/policy.md", "docs/unavailable.md"],
            "comparisons": ["CLI rules"],
            "limitations": ["Missing document."],
        },
        "test_checklist": {"path": None, "section": None, "areas": [], "limitations": []},
        "limitations": ["Tests were not run."],
    }
