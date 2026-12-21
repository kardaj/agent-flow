"""Shared testing review setup for disposable test projects."""

from __future__ import annotations

from typing import Any

STANDARDS = {
    "python-lib": ({"id": "python-lib-testing", "version": 3}, 11),
    "python-backend": ({"id": "python-backend-testing", "version": 2}, 14),
    "swift-app": ({"id": "swift-app-testing", "version": 2}, 16),
    "web-app": ({"id": "web-app-testing", "version": 3}, 16),
    "typescript-backend": ({"id": "typescript-backend-testing", "version": 3}, 14),
}


def assessment(flavor: str = "python-lib", items: int | None = None) -> dict[str, Any]:
    standard, size = STANDARDS[flavor]
    return {
        "schema_version": 1,
        "flavor": flavor,
        "standard": dict(standard),
        "status": "satisfied",
        "summary": "Test scenarios use focused public workflows and controlled dependencies.",
        "areas": [
            {
                "area": "public API",
                "public_entry_points": ["package.load"],
                "dependencies": [
                    "Recording storage fake; real parser and validation; adapter contract in test_storage.py."
                ],
                "checklist": [
                    {
                        "item": str(number),
                        "status": "satisfied",
                        "evidence": f"tests/test_api.py: item {number} inspected.",
                    }
                    for number in range(1, (items or size) + 1)
                ],
                "preserve": ["Invalid input is rejected before storage writes."],
                "limitations": [],
            }
        ],
        "findings": [],
        "documentation": [
            {
                "path": "docs/testing.md",
                "purpose": "Describe the adopted library checklist.",
                "changes": ["Cross-link the existing storage harness and verification commands."],
            }
        ],
        "limitations": [],
    }
