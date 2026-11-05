"""Project flavors and canonical contact surfaces."""

from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Surface:
    """A canonical contact surface."""

    id: str
    label: str
    aliases: tuple[str, ...] = ()


SURFACE_CATALOG: dict[str, Surface] = {
    "ui": Surface("ui", "UI", ("screens", "views", "components")),
    "navigation": Surface("navigation", "Navigation", ("routing", "flow", "screen flow")),
    "persistence": Surface("persistence", "Persistence", ("database", "schema", "migrations", "storage")),
    "api": Surface("api", "API contracts", ("network calls", "api shape", "http endpoints")),
    "backend_integration": Surface(
        "backend_integration",
        "Backend integration",
        ("first-party backend", "application backend", "backend API consumption"),
    ),
    "background_jobs": Surface(
        "background_jobs",
        "Background jobs",
        ("background tasks", "celery", "task orchestration", "task-orchestration"),
    ),
    "notifications": Surface("notifications", "Notifications", ("push notifications", "local notifications")),
    "analytics": Surface("analytics", "Analytics", ("events", "metrics")),
    "auth": Surface("auth", "Auth", ("authentication", "authorization", "permissions")),
    "observability": Surface("observability", "Observability", ("logging", "metrics", "tracing", "alerts")),
    "configuration": Surface("configuration", "Configuration", ("settings", "environment", "feature flags")),
    "public_api": Surface("public_api", "Public API", ("library api", "exported api", "backward compatibility")),
    "packaging": Surface("packaging", "Packaging", ("distribution", "versioning", "dependencies")),
    "accessibility": Surface("accessibility", "Accessibility", ("a11y", "screen readers", "keyboard navigation")),
    "localization": Surface("localization", "Localization", ("i18n", "translations", "locale behavior")),
    "offline_behavior": Surface("offline_behavior", "Offline behavior", ("offline", "sync", "cache behavior")),
    "permissions": Surface("permissions", "Permissions", ("entitlements", "access control", "capabilities")),
    "state_ownership": Surface(
        "state_ownership", "State ownership", ("state flow", "view model state", "client state")
    ),
    "external_integrations": Surface(
        "external_integrations",
        "External integrations",
        ("third-party services", "webhooks", "external APIs"),
    ),
}

RETIRED_SURFACE_IDS = frozenset({"tests"})

FLAVOR_SURFACES: dict[str, tuple[str, ...]] = {
    "swift-app": (
        "ui",
        "navigation",
        "state_ownership",
        "persistence",
        "backend_integration",
        "offline_behavior",
        "permissions",
        "notifications",
        "accessibility",
        "localization",
        "analytics",
    ),
    "web-app": (
        "ui",
        "navigation",
        "state_ownership",
        "backend_integration",
        "auth",
        "persistence",
        "configuration",
        "analytics",
        "accessibility",
    ),
    "python-backend": (
        "api",
        "persistence",
        "background_jobs",
        "external_integrations",
        "auth",
        "observability",
        "configuration",
    ),
    "python-lib": (
        "public_api",
        "packaging",
        "configuration",
        "observability",
    ),
}

CANONICAL_SLOT_HEADINGS: dict[str, tuple[str, ...]] = {
    "request": ("Request", "Goal"),
    "current_behavior": ("Current Behavior",),
    "desired_behavior": ("Desired Behavior",),
    "copy": ("Copy",),
    "design_layout": ("Design And Layout", "Design and Layout"),
    "user_flows": ("User Flows",),
    "edge_cases": ("Edge Cases",),
    "context": ("Context",),
    "non_goals": ("Non-Goals", "Non-goals"),
    "contact_surfaces": ("Critical Contact Surfaces", "Critical contact surfaces"),
    "acceptance_criteria": ("Acceptance Criteria", "Acceptance criteria"),
    "behavioral_test_scenarios": ("Behavioral Test Scenarios",),
    "open_questions": ("Open Questions",),
    "accepted_assumptions": ("Accepted Assumptions / Risks", "Accepted assumptions / risks"),
    "implementation_notes": ("Implementation Notes", "High-Level Implementation Notes", "Implementation notes"),
    "review_checklist": ("Review Checklist", "Review checklist"),
}

REQUIRED_SLOTS_BY_FLAVOR: dict[str, tuple[str, ...]] = {
    "swift-app": (
        "request",
        "current_behavior",
        "desired_behavior",
        "contact_surfaces",
        "copy",
        "design_layout",
        "user_flows",
        "edge_cases",
        "behavioral_test_scenarios",
        "non_goals",
        "open_questions",
        "accepted_assumptions",
        "implementation_notes",
        "acceptance_criteria",
        "review_checklist",
    ),
    "web-app": (
        "request",
        "current_behavior",
        "desired_behavior",
        "contact_surfaces",
        "user_flows",
        "edge_cases",
        "behavioral_test_scenarios",
        "non_goals",
        "open_questions",
        "accepted_assumptions",
        "implementation_notes",
        "acceptance_criteria",
        "review_checklist",
    ),
    "python-backend": (
        "request",
        "desired_behavior",
        "contact_surfaces",
        "context",
        "edge_cases",
        "behavioral_test_scenarios",
        "non_goals",
        "open_questions",
        "accepted_assumptions",
        "implementation_notes",
        "acceptance_criteria",
        "review_checklist",
    ),
    "python-lib": (
        "request",
        "desired_behavior",
        "contact_surfaces",
        "context",
        "edge_cases",
        "behavioral_test_scenarios",
        "non_goals",
        "open_questions",
        "accepted_assumptions",
        "implementation_notes",
        "acceptance_criteria",
        "review_checklist",
    ),
}

FLAVOR_SURFACES.update(
    {
        "swift-lib": ("public_api", "packaging", "configuration", "observability"),
        "typescript-backend": FLAVOR_SURFACES["python-backend"],
        "python-cli": ("public_api", "configuration", "packaging", "observability", "external_integrations"),
    }
)
for _flavor in ("swift-lib", "typescript-backend", "python-cli"):
    REQUIRED_SLOTS_BY_FLAVOR[_flavor] = REQUIRED_SLOTS_BY_FLAVOR["python-lib"]


def surface_rows(surface_ids: list[str] | tuple[str, ...]) -> list[dict[str, object]]:
    """Return prompt-friendly surface metadata, flagging unknown configured ids."""

    rows: list[dict[str, object]] = []
    for surface_id in surface_ids:
        surface = SURFACE_CATALOG.get(surface_id)
        display_id = surface_id if surface is not None else json.dumps(surface_id).replace("`", r"\u0060")
        rows.append(
            {
                "id": surface_id,
                "display_id": display_id,
                "label": surface.label if surface is not None else "Unknown configured surface (requires repair)",
                "aliases": surface.aliases if surface is not None else (),
            }
        )
    return rows


def default_surfaces_for_flavor(flavor: str) -> list[str]:
    """Return enabled surfaces for a project flavor."""

    return list(FLAVOR_SURFACES.get(flavor, FLAVOR_SURFACES["python-lib"]))
