"""Shared architecture review setup for disposable test projects."""

from __future__ import annotations

from typing import Any

SIZES = {"python-lib": 16, "python-backend": 21, "swift-app": 19, "web-app": 20, "typescript-backend": 17}


def standard(flavor: str) -> dict[str, Any]:
    return {"id": f"{flavor}-architecture", "version": {"web-app": 4, "typescript-backend": 3}.get(flavor, 2)}


def enforcement(items: list[Any]) -> dict[str, Any]:
    return {
        "id": "E1",
        "tool": "import-linter contract",
        "rule": "Domain modules must not import adapters or frameworks.",
        "checklist_items": items,
        "targets": ["src/package/domain"],
        "verification_path": "The default test command in CI.",
    }


def assessment(flavor: str = "python-lib", items: int | None = None) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "flavor": flavor,
        "standard": standard(flavor),
        "status": "satisfied",
        "summary": "The domain is framework-free and adapters sit behind capability ports.",
        "areas": [
            {
                "area": "domain",
                "responsibilities": ["Entry values, policies and errors."],
                "dependencies": ["Standard library only."],
                "checklist": [
                    {"item": str(number), "status": "satisfied", "evidence": f"src/domain: item {number} inspected."}
                    for number in range(1, (items or SIZES[flavor]) + 1)
                ],
                "preserve": ["Domain errors stay transport-free."],
                "limitations": [],
            }
        ],
        "findings": [],
        "documentation": [
            {
                "path": "ARCHITECTURE.md",
                "purpose": "Record the layer map and boundary checks.",
                "changes": ["Add the dependency rule.", "Register ARCHITECTURE.md under canonical_docs."],
            }
        ],
        "enforcement": [enforcement(["1", "12"])],
        "limitations": [],
    }
