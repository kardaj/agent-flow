"""The versioned alignment report contract and its human presentation."""

from __future__ import annotations

from typing import Any

from agent_flow.components import canonical_groups, checklist_area_prefix, checklists
from agent_flow.models import ProjectConfig
from agent_flow.review_schema import TEXT, TEXTS, ReportViolations, validate_report_schema
from agent_flow.review_schema import array_schema as _array
from agent_flow.review_schema import enum_schema as _enum
from agent_flow.review_schema import object_schema as _object

NULLABLE_TEXT = {"type": ["string", "null"]}
ALIGNMENT_SCHEMA = _object(
    schema_version={"type": "integer", "enum": [1]},
    status=_enum("aligned", "needs work", "blocked"),
    summary=TEXT,
    findings=_array(
        _object(
            category=_enum("alignment", "documentation", "test_checklist"),
            severity=_enum("high", "medium", "low"),
            title=TEXT,
            rule=TEXT,
            document_locations=TEXTS,
            repository_locations=TEXTS,
            expected=TEXT,
            observed=TEXT,
            evidence=TEXT,
            correction=TEXT,
        )
    ),
    coverage=_array(
        _object(
            document=TEXT,
            status=_enum("reviewed", "partial", "unavailable"),
            areas=TEXTS,
            evidence=TEXT,
            limitations=TEXTS,
        )
    ),
    documentation_coherence=_object(
        reviewer=NULLABLE_TEXT,
        status=_enum("coherent", "needs clarification", "incomplete"),
        documents=TEXTS,
        comparisons=TEXTS,
        limitations=TEXTS,
    ),
    test_checklist=_object(
        path=NULLABLE_TEXT,
        section=NULLABLE_TEXT,
        areas=_array(_object(area=TEXT, checked_items=TEXTS, evidence=TEXT, not_applicable=TEXTS, unverified=TEXTS)),
        limitations=TEXTS,
    ),
    limitations=TEXTS,
)


def workspace_alignment_limitations(config: ProjectConfig) -> list[str]:
    if config.workspace is None:
        return []
    limitations = [
        f"{item.member.repository}: member has no agent-flow configuration."
        for item in config.workspace.members
        if item.config is None
    ]
    if not any(canonical_groups(config).values()):
        limitations.append("Workspace has no configured canonical documents.")
    return limitations


def validate_alignment_report(report: Any, config: ProjectConfig) -> dict[str, Any]:
    """Validate our schema subset and reject contradictory completion claims."""

    validate_report_schema(report, ALIGNMENT_SCHEMA, label="alignment report")
    documents = {path for paths in canonical_groups(config).values() for path in paths}
    violations = _coverage_violations(report, config, documents)
    violations.extend(
        f"alignment report must disclose this limitation: {limitation}"
        for limitation in workspace_alignment_limitations(config)
        if limitation not in report["limitations"]
    )
    coherence = report["documentation_coherence"]
    checklist = report["test_checklist"]
    if report["status"] == "needs work" and not report["findings"]:
        violations.append("needs work requires at least one finding")
    if report["status"] == "blocked" and report["findings"]:
        violations.append("a report with findings must conclude needs work")
    incomplete = (
        report["limitations"]
        or coherence["status"] != "coherent"
        or not (coherence["reviewer"] or "").strip()
        or coherence["limitations"]
        or not coherence["comparisons"]
        or any(not comparison.strip() for comparison in coherence["comparisons"])
        or any(
            entry["status"] != "reviewed" or entry["limitations"] or not entry["evidence"].strip()
            for entry in report["coverage"]
        )
        or checklist["limitations"]
        or any(area["unverified"] for area in checklist["areas"])
        or (
            config.test_review is not None
            and (
                not checklist["areas"]
                or any(
                    not area["evidence"].strip()
                    or not (area["checked_items"] or area["not_applicable"])
                    or any(not item.strip() for item in area["checked_items"] + area["not_applicable"])
                    for area in checklist["areas"]
                )
            )
        )
    )
    if config.components or config.workspace:
        incomplete = bool(incomplete)
        for scope in checklists(config):
            areas = [area for area in checklist["areas"] if area["area"].startswith(checklist_area_prefix(scope))]
            incomplete |= not areas or any(
                not area["evidence"].strip()
                or not (area["checked_items"] or area["not_applicable"])
                or any(not item.strip() for item in area["checked_items"] + area["not_applicable"])
                for area in areas
            )
    if report["status"] == "blocked" and not incomplete:
        violations.append("blocked requires incomplete verification")
    if report["status"] == "aligned":
        missing = [path for path in sorted(documents) if not (config.paths.root / path).is_file()]
        if missing:
            violations.append(f"missing canonical document prevents aligned: {', '.join(missing)}")
    if report["status"] == "aligned" and (report["findings"] or incomplete):
        violations.append("aligned requires no findings and complete independent documentation and checklist coverage")
    if violations:
        raise ReportViolations("alignment report", violations)
    return report


def _coverage_violations(report: dict[str, Any], config: ProjectConfig, documents: set[str]) -> list[str]:
    violations = []
    coverage = [entry["document"] for entry in report["coverage"]]
    if set(coverage) != documents or len(coverage) != len(documents):
        violations.append(
            "alignment report must account for every configured document exactly once:"
            f" expected {sorted(documents)}, got {coverage}"
        )
    coherence = report["documentation_coherence"]["documents"]
    if set(coherence) != documents:
        violations.append(
            "documentation coherence coverage must include every configured document:"
            f" expected {sorted(documents)}, got {coherence}"
        )
    checklist = report["test_checklist"]
    if config.components or config.workspace:
        prefixes = [checklist_area_prefix(scope) for scope in checklists(config)]
        for area in checklist["areas"]:
            if not any(area["area"].startswith(prefix) for prefix in prefixes):
                violations.append(f"test checklist area has no configured scope: {area['area']!r}")
    expected_path = config.test_review.checklist_path if config.test_review else None
    expected_section = config.test_review.checklist_section if config.test_review else None
    if (checklist["path"], checklist["section"]) != (expected_path, expected_section):
        violations.append(
            "alignment report test checklist does not match configured path and section:"
            f" expected {expected_path!r}/{expected_section!r}, got {checklist['path']!r}/{checklist['section']!r}"
        )
    return violations


def human_alignment_report(report: dict[str, Any]) -> str:
    """Render a bounded, actionable terminal report from the same JSON result."""

    def brief(text: str, limit: int = 450) -> str:
        flattened = " ".join(text.split())
        return flattened if len(flattened) <= limit else flattened[: limit - 1] + "…"

    findings = report["findings"]
    lines = [f"Alignment: {report['status']} — {len(findings)} finding(s)", brief(report["summary"]), ""]
    coherence = report["documentation_coherence"]
    lines.append(f"Documentation coherence: {coherence['status']} ({len(coherence['documents'])} documents)")
    for index, finding in enumerate(findings, 1):
        lines.extend(["", f"{index}. [{finding['severity']}] {brief(finding['title'], 200)}"])
        lines.append(f"   {brief(finding['observed'])}")
        locations = finding["document_locations"] + finding["repository_locations"]
        lines.append(f"   Evidence: {brief('; '.join(locations))}")
        lines.append(f"   Next: {brief(finding['correction'])}")
    reviewed = sum(entry["status"] == "reviewed" for entry in report["coverage"])
    lines.extend(
        [
            "",
            f"Coverage: {reviewed}/{len(report['coverage'])} documents; "
            f"{len(report['test_checklist']['areas'])} test areas.",
        ]
    )
    limitations = list(report["limitations"]) + coherence["limitations"] + report["test_checklist"]["limitations"]
    for entry in report["coverage"]:
        limitations.extend(entry["limitations"])
        if entry["status"] != "reviewed":
            limitations.append(f"{entry['document']}: {entry['status']}")
    for area in report["test_checklist"]["areas"]:
        limitations.extend(f"{area['area']}: {item}" for item in area["unverified"])
    for limitation in dict.fromkeys(limitations):
        lines.append(f"Limitation: {brief(limitation)}")
    return "\n".join(lines)
