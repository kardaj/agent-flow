"""The versioned alignment report contract and its human presentation."""

from __future__ import annotations

from typing import Any

from agent_flow.models import ProjectConfig


def _object(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def _array(item: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": item}


def _enum(*values: str) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


TEXT = {"type": "string"}
NULLABLE_TEXT = {"type": ["string", "null"]}
TEXTS = _array(TEXT)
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


def validate_alignment_report(report: Any, config: ProjectConfig) -> dict[str, Any]:
    """Validate our schema subset and reject contradictory completion claims."""

    _validate(report, ALIGNMENT_SCHEMA, "report")
    documents = {path for paths in config.canonical_docs.values() for path in paths}
    coverage = [entry["document"] for entry in report["coverage"]]
    if set(coverage) != documents or len(coverage) != len(documents):
        raise ValueError("alignment report must account for every configured document exactly once")
    coherence = report["documentation_coherence"]
    if set(coherence["documents"]) != documents:
        raise ValueError("documentation coherence coverage must include every configured document")
    checklist = report["test_checklist"]
    expected_path = config.test_review.checklist_path if config.test_review else None
    expected_section = config.test_review.checklist_section if config.test_review else None
    if (checklist["path"], checklist["section"]) != (expected_path, expected_section):
        raise ValueError("alignment report test checklist does not match configured path and section")
    if report["status"] == "needs work" and not report["findings"]:
        raise ValueError("needs work requires at least one finding")
    if report["status"] == "blocked" and report["findings"]:
        raise ValueError("a report with findings must conclude needs work")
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
    if report["status"] == "blocked" and not incomplete:
        raise ValueError("blocked requires incomplete verification")
    if report["status"] == "aligned":
        missing = [path for path in sorted(documents) if not (config.paths.root / path).is_file()]
        if missing:
            raise ValueError(f"missing canonical document prevents aligned: {', '.join(missing)}")
    if report["status"] == "aligned" and (report["findings"] or incomplete):
        raise ValueError("aligned requires no findings and complete independent documentation and checklist coverage")
    return report


def _validate(value: Any, schema: dict[str, Any], location: str) -> None:
    kind = schema["type"]
    valid = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "null": value is None,
    }
    kinds = kind if isinstance(kind, list) else [kind]
    if not any(valid[item] for item in kinds) or ("enum" in schema and value not in schema["enum"]):
        raise ValueError(f"invalid alignment report field: {location}")
    if kind == "object":
        if set(value) != set(schema["properties"]):
            raise ValueError(f"missing or unexpected alignment report fields: {location}")
        for name, field in schema["properties"].items():
            _validate(value[name], field, f"{location}.{name}")
    elif kind == "array":
        for index, item in enumerate(value):
            _validate(item, schema["items"], f"{location}[{index}]")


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
