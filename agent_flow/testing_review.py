"""Repository testing assessment against bundled, versioned per-flavor standards."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from agent_flow.config import default_config, load_config
from agent_flow.models import ProjectConfig
from agent_flow.review_schema import (
    TEXT,
    TEXTS,
    ReportViolations,
    array_schema,
    enum_schema,
    object_schema,
    validate_report_schema,
)
from agent_flow.storage import OPTIONS, resolve_paths
from agent_flow.templates import render_template

STANDARDS: dict[str, dict[str, Any]] = {
    "python-lib": {"id": "python-lib-testing", "version": 2},
    "python-backend": {"id": "python-backend-testing", "version": 1},
    "swift-app": {"id": "swift-app-testing", "version": 1},
    "web-app": {"id": "web-app-testing", "version": 1},
    "typescript-backend": {"id": "typescript-backend-testing", "version": 1},
}
CHECKLIST_SIZES = {"python-lib": 11, "python-backend": 14, "swift-app": 16, "web-app": 16, "typescript-backend": 14}
TESTING_FLAVORS = tuple(STANDARDS)


def checklist_items(flavor: str) -> tuple[str, ...]:
    return tuple(str(number) for number in range(1, CHECKLIST_SIZES[flavor] + 1))


def testing_review_schema(flavor: str | ProjectConfig) -> dict[str, Any]:
    if isinstance(flavor, ProjectConfig):
        if flavor.components:
            from agent_flow.monorepo_review import report_schema

            return report_schema()
        flavor = flavor.flavor
    standard = STANDARDS[flavor]
    items = checklist_items(flavor)
    return object_schema(
        schema_version={"type": "integer", "enum": [1]},
        flavor=enum_schema(flavor),
        standard=object_schema(
            id=enum_schema(standard["id"]), version={"type": "integer", "enum": [standard["version"]]}
        ),
        status=enum_schema("satisfied", "needs work", "incomplete"),
        summary=TEXT,
        areas=array_schema(
            object_schema(
                area=TEXT,
                public_entry_points=TEXTS,
                dependencies=TEXTS,
                checklist=array_schema(
                    object_schema(
                        item=enum_schema(*items),
                        status=enum_schema("satisfied", "needs work", "not applicable", "unverified"),
                        evidence=TEXT,
                    )
                ),
                preserve=TEXTS,
                limitations=TEXTS,
            )
        ),
        findings=array_schema(
            object_schema(
                id=TEXT,
                kind=enum_schema("gap", "guidance conflict", "suggestion"),
                severity=enum_schema("high", "medium", "low"),
                area=TEXT,
                checklist_items=array_schema(enum_schema(*items)),
                title=TEXT,
                locations=TEXTS,
                evidence=TEXT,
                correction=TEXT,
                preserve=TEXTS,
                verification=TEXT,
            )
        ),
        documentation=array_schema(object_schema(path=TEXT, purpose=TEXT, changes=TEXTS)),
        limitations=TEXTS,
    )


def testing_review_config(root: Path, flavor: str | None = None) -> ProjectConfig:
    """Resolve review settings without initializing or repairing the repository."""
    paths = resolve_paths(root)
    if paths.config.exists():
        config = load_config(root)
    elif paths.mode == "stealth" or OPTIONS.get().config is not None:
        raise ValueError(f"missing configuration: {paths.config}")
    else:
        if flavor is None:
            raise ValueError("testing-review requires --flavor for a repository without agent-flow configuration")
        config = default_config(root, flavor=flavor)
    if config.components:
        if flavor is not None:
            raise ValueError(
                "monorepo testing-review selects guidance from all component declarations; --flavor cannot override it"
            )
        return config
    selected = flavor if flavor is not None else config.flavor
    if selected not in TESTING_FLAVORS:
        raise ValueError(
            f"testing-review does not yet support flavor {selected!r}; supported: {', '.join(TESTING_FLAVORS)}"
        )
    return replace(config, flavor=selected)


def render_testing_review_prompt(config: ProjectConfig) -> str:
    if config.components:
        from agent_flow.monorepo_review import render_prompt

        return render_prompt(config)
    if config.flavor not in TESTING_FLAVORS:
        raise ValueError(f"testing-review does not yet support flavor {config.flavor!r}")
    guidance = list(
        dict.fromkeys(
            [
                config.paths.display(config.paths.agents_md),
                *(path for paths in config.canonical_docs.values() for path in paths),
                *([config.test_review.checklist_path] if config.test_review else []),
            ]
        )
    )
    return render_template(
        "prompts/testing-review.md.j2",
        {
            "root": config.paths.root,
            "flavor": config.flavor,
            "standard": STANDARDS[config.flavor],
            "item_count": CHECKLIST_SIZES[config.flavor],
            "guidance": guidance,
            "checklist": render_template(f"standards/{STANDARDS[config.flavor]['id']}.md.j2", {}),
        },
    )


def validate_testing_review_report(report: Any, config: ProjectConfig) -> dict[str, Any]:
    if config.components:
        from agent_flow.monorepo_review import validate_report

        return validate_report(report, config)
    validate_report_schema(report, testing_review_schema(config.flavor), label="testing report")
    violations: list[str] = []
    if report["flavor"] != config.flavor or report["standard"] != STANDARDS[config.flavor]:
        violations.append("testing report flavor and standard must match the selected review")
    failures, incomplete = _validate_areas(report["areas"], checklist_items(config.flavor), violations)
    actionable = _validate_findings(report["findings"], {area["area"] for area in report["areas"]}, violations)
    for area, item in failures:
        if not any(finding["area"] == area and item in finding["checklist_items"] for finding in actionable):
            violations.append(
                f"area {area!r}, item {item}: needs work without a gap or guidance-conflict finding for that area and item"
            )
    _validate_documentation(report["documentation"], violations)
    incomplete |= bool(report["limitations"])
    expected = "needs work" if actionable else "incomplete" if incomplete else "satisfied"
    if report["status"] != expected:
        violations.append(f"status is {report['status']!r} but its findings and coverage require {expected!r}")
    if violations:
        raise ReportViolations("testing report", violations)
    return report


def _validate_areas(
    areas: list[dict[str, Any]], expected: tuple[str, ...], violations: list[str]
) -> tuple[list[tuple[str, str]], bool]:
    names = [entry["area"] for entry in areas]
    if len(set(names)) != len(names) or any(not name.strip() for name in names):
        violations.append(f"areas must have unique nonempty names: {names}")
    incomplete = not areas
    failures = []
    for area in areas:
        items = [entry["item"] for entry in area["checklist"]]
        if set(items) != set(expected) or len(items) != len(expected):
            missing = [item for item in expected if item not in items]
            repeated = [item for item in expected if items.count(item) > 1]
            violations.append(
                f"area {area['area']!r} must account for all {len(expected)} checklist items exactly once"
                f" (missing: {', '.join(missing) or 'none'}; repeated: {', '.join(repeated) or 'none'})"
            )
        for entry in area["checklist"]:
            if not entry["evidence"].strip():
                violations.append(f"area {area['area']!r}, item {entry['item']}: outcome requires evidence or a reason")
            incomplete |= entry["status"] == "unverified"
            if entry["status"] == "needs work":
                failures.append((area["area"], entry["item"]))
        incomplete |= bool(area["limitations"])
    return failures, incomplete


def _validate_findings(findings: list[dict[str, Any]], areas: set[str], violations: list[str]) -> list[dict[str, Any]]:
    identifiers = [finding["id"] for finding in findings]
    if len(set(identifiers)) != len(identifiers) or any(not identifier.strip() for identifier in identifiers):
        violations.append(f"findings require unique nonempty IDs: {identifiers}")
    for finding in findings:
        if finding["area"] not in areas:
            violations.append(f"finding {finding['id']!r}: area {finding['area']!r} is not an inventoried area")
        if not finding["checklist_items"]:
            violations.append(f"finding {finding['id']!r} must reference checklist items")
        if not finding["locations"] or any(
            not finding[field].strip() for field in ("title", "evidence", "correction", "verification")
        ):
            violations.append(
                f"finding {finding['id']!r} requires locations, a title, evidence, a correction and verification"
            )
    return [finding for finding in findings if finding["kind"] != "suggestion"]


def _validate_documentation(proposals: list[dict[str, Any]], violations: list[str]) -> None:
    for proposal in proposals:
        path = Path(proposal["path"])
        if not proposal["path"].strip() or path.is_absolute() or ".." in path.parts or path.suffix != ".md":
            violations.append(
                f"documentation proposal {proposal['path']!r} requires a repository-relative Markdown path"
            )
        if not proposal["purpose"].strip() or not proposal["changes"]:
            violations.append(f"documentation proposal {proposal['path']!r} requires a purpose and concrete changes")


def human_testing_review_report(report: dict[str, Any]) -> str:
    if report["schema_version"] == 2:
        from agent_flow.monorepo_review import human_report

        return human_report(report)
    standard = report["standard"]
    lines = [
        f"Testing: {report['status']}",
        report["summary"],
        f"Standard: {standard['id']} v{standard['version']} ({report['flavor']})",
    ]
    if report["findings"]:
        lines.extend(["", "Findings:"])
    for finding in report["findings"]:
        lines.append(f"- [{finding['severity']}] {finding['id']}: {finding['title']} ({finding['kind']})")
        lines.append(f"  Evidence: {finding['evidence']} ({', '.join(finding['locations'])})")
        lines.append(f"  Correction: {finding['correction']}")
        lines.append(f"  Verify: {finding['verification']}")
    if report["documentation"]:
        lines.extend(["", "Proposed documentation:"])
    for proposal in report["documentation"]:
        lines.append(f"- {proposal['path']}: {proposal['purpose']}")
        lines.extend(f"  {change}" for change in proposal["changes"])
    lines.extend(["", f"Coverage: {len(report['areas'])} test areas."])
    limitations = [*report["limitations"], *(value for area in report["areas"] for value in area["limitations"])]
    limitations.extend(
        f"{area['area']}, item {entry['item']}: {entry['evidence']}"
        for area in report["areas"]
        for entry in area["checklist"]
        if entry["status"] == "unverified"
    )
    if limitations:
        lines.extend(["", "Limitations:", *(f"- {value}" for value in dict.fromkeys(limitations))])
    return "\n".join(lines)
