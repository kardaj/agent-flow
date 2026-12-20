"""Composite practice assessment; process and provider controls remain in the shared runner."""

from __future__ import annotations

from typing import Any

from agent_flow.components import canonical_groups, checklists, component_rows, instruction_paths
from agent_flow.documentation import authorities
from agent_flow.models import ProjectConfig
from agent_flow.practice_review import (
    PracticeKind,
    disabled_items,
    enforcement_schema,
    human_enforcement,
    recommendation_context,
    registered_documents,
    validate_disabled_references,
    validate_documentation,
    validate_enforcement,
)
from agent_flow.review_schema import (
    TEXT,
    TEXTS,
    ReportViolations,
    array_schema,
    enum_schema,
    object_schema,
    validate_report_schema,
)
from agent_flow.templates import Renderer, render_template

OUTCOMES = ("satisfied", "needs work", "incomplete")


def report_schema(kind: PracticeKind) -> dict[str, Any]:
    reference = object_schema(source=TEXT, item=TEXT)
    fields: dict[str, Any] = {
        "status": enum_schema(*OUTCOMES),
        "summary": TEXT,
        "coverage": object_schema(status=enum_schema("reviewed", "not applicable", "unverified"), evidence=TEXTS),
        "standards": array_schema(object_schema(id=TEXT, version={"type": "integer"})),
        "areas": array_schema(
            object_schema(
                area=TEXT,
                **{kind.area_field: TEXTS},
                dependencies=TEXTS,
                checklist=array_schema(
                    object_schema(
                        source=TEXT,
                        item=TEXT,
                        status=enum_schema("satisfied", "needs work", "not applicable", "unverified"),
                        evidence=TEXT,
                    )
                ),
                preserve=TEXTS,
                limitations=TEXTS,
            )
        ),
        "findings": array_schema(
            object_schema(
                id=TEXT,
                kind=enum_schema("gap", "guidance conflict", "suggestion"),
                severity=enum_schema("high", "medium", "low"),
                area=TEXT,
                checklist_items=array_schema(reference),
                title=TEXT,
                locations=TEXTS,
                evidence=TEXT,
                correction=TEXT,
                preserve=TEXTS,
                verification=TEXT,
            )
        ),
        "documentation": array_schema(object_schema(path=TEXT, purpose=TEXT, changes=TEXTS)),
    }
    if kind.enforcement:
        fields["enforcement"] = enforcement_schema(reference)
    fields["limitations"] = TEXTS
    assessment = object_schema(**fields)
    return object_schema(
        schema_version={"type": "integer", "enum": [2]},
        status=enum_schema(*OUTCOMES),
        summary=TEXT,
        shared=assessment,
        components=array_schema(
            object_schema(id=TEXT, path=TEXT, flavor=TEXT, shared_areas=TEXTS, assessment=assessment)
        ),
        limitations=TEXTS,
    )


def source_rules(
    kind: PracticeKind, config: ProjectConfig, identifier: str | None
) -> dict[str, tuple[str, ...] | None]:
    """Available sources; shared document candidates are further limited per area."""
    if identifier is None:
        groups = canonical_groups(config) if kind.test_checklists else _document_groups(config)
        documents = [path for paths in groups.values() for path in paths]
        documents.extend(path for key in config.components for path in instruction_paths(config, key))
        flavors = [component.flavor for component in config.components.values()]
    else:
        component = config.components[identifier]
        documents = [
            path for paths in (*config.canonical_docs.values(), *component.canonical_docs.values()) for path in paths
        ]
        documents.extend(instruction_paths(config, identifier))
        if kind.test_checklists:
            documents.extend(
                settings.checklist_path
                for scope, settings in checklists(config).items()
                if scope in {"repository", f"component:{identifier}"}
            )
        flavors = [component.flavor]
    rules: dict[str, tuple[str, ...] | None] = {f"document:{path}": None for path in documents}
    for flavor in flavors:
        if flavor in kind.standards:
            standard = kind.standards[flavor]
            rules[f"standard:{standard['id']}@{standard['version']}"] = kind.items(flavor)
    return rules


def _document_groups(config: ProjectConfig) -> dict[str, tuple[str, ...]]:
    """Canonical documents without testing checklists, which only inform testing reviews."""
    groups = dict(config.canonical_docs)
    for identifier, component in config.components.items():
        groups.update({f"{identifier}/{key}": paths for key, paths in component.canonical_docs.items()})
    return groups


def repository_document_sources(kind: PracticeKind, config: ProjectConfig) -> set[str]:
    paths = [path for documents in config.canonical_docs.values() for path in documents]
    paths.extend(instruction_paths(config))
    if kind.test_checklists and config.test_review:
        paths.append(config.test_review.checklist_path)
    return {f"document:{path}" for path in paths}


def _check_shared_sources(kind: PracticeKind, report: dict[str, Any], config: ProjectConfig, errors: list[str]) -> None:
    """Package authority follows the existing component-to-shared-area evidence link."""
    repository_sources = repository_document_sources(kind, config)
    for area in report["shared"]["areas"]:
        allowed = set(repository_sources)
        for row in report["components"]:
            if row["id"] in config.components and area["area"] in row["shared_areas"]:
                allowed.update(source_rules(kind, config, row["id"]))
        for item in area["checklist"]:
            source = item["source"]
            if source.startswith("document:") and source not in allowed:
                errors.append(
                    f"{source!r} is not in scope for shared area {area['area']!r}: "
                    "a package-only source requires a reference from that component"
                )


def render_prompt(kind: PracticeKind, config: ProjectConfig, *, render: Renderer = render_template) -> str:
    flavors = list(
        dict.fromkeys(
            component.flavor for component in config.components.values() if component.flavor in kind.standards
        )
    )
    recommendations = recommendation_context(kind, config, flavors)
    return render(
        f"prompts/monorepo-{kind.command}.md.j2",
        {
            "root": str(config.paths.root),
            "components": component_rows(config),
            "shared_sources": source_rules(kind, config, None),
            "repository_sources": sorted(repository_document_sources(kind, config)),
            "component_sources": {key: source_rules(kind, config, key) for key in config.components},
            "checklists": checklists(config),
            "testing_sources": authorities(config) if kind.test_checklists else [],
            "registered": {
                "shared": registered_documents(config),
                **{key: registered_documents(component) for key, component in config.components.items()},
            },
            "standards": [
                {
                    **kind.standards[flavor],
                    "flavor": flavor,
                    "checklist": render(f"standards/{kind.standards[flavor]['id']}.md.j2", recommendations),
                }
                for flavor in flavors
            ],
            **recommendations,
        },
    )


def _outcome(actionable: bool, incomplete: bool) -> str:
    return "needs work" if actionable else "incomplete" if incomplete else "satisfied"


def _area_state(area: dict[str, Any], findings: list[dict[str, Any]]) -> tuple[bool, bool]:
    return (
        any(finding["area"] == area["area"] and finding["kind"] != "suggestion" for finding in findings),
        bool(area["limitations"]) or any(item["status"] == "unverified" for item in area["checklist"]),
    )


def _require_standard_items(
    areas: list[dict[str, Any]],
    standards: list[dict[str, Any]],
    rules: dict[str, tuple[str, ...] | None],
    label: str,
    errors: list[str],
) -> None:
    for area in areas:
        for standard in standards:
            source = f"standard:{standard['id']}@{standard['version']}"
            expected = rules.get(source)
            if expected is not None:
                items = [item["item"] for item in area["checklist"] if item["source"] == source]
                if sorted(items) != sorted(expected):
                    errors.append(f"{label}, area {area['area']!r}: account for every {source} item exactly once")


def _check_standards(
    kind: PracticeKind,
    assessment: dict[str, Any],
    config: ProjectConfig,
    identifier: str | None,
    rules: dict[str, tuple[str, ...] | None],
    label: str,
    errors: list[str],
) -> None:
    standards = assessment["standards"]
    standard_ids = [f"standard:{entry['id']}@{entry['version']}" for entry in standards]
    if len(standard_ids) != len(set(standard_ids)) or any(source not in rules for source in standard_ids):
        errors.append(f"{label}: standard inventory must contain unique applicable bundled standards")
    if identifier is not None:
        flavor = config.components[identifier].flavor
        expected = [kind.standards[flavor]] if flavor in kind.standards else []
        if standards != expected:
            errors.append(f"{label}: standard inventory does not match configured flavor")
        if not expected and not any("standard" in text.lower() and text.strip() for text in assessment["limitations"]):
            errors.append(f"{label}: disclose the missing bundled standard in limitations")


def _check_area(
    area: dict[str, Any],
    assessment: dict[str, Any],
    rules: dict[str, tuple[str, ...] | None],
    label: str,
    errors: list[str],
) -> None:
    standard_ids = {f"standard:{entry['id']}@{entry['version']}" for entry in assessment["standards"]}
    pairs = [(item["source"], item["item"]) for item in area["checklist"]]
    if len(pairs) != len(set(pairs)):
        errors.append(f"{label}, area {area['area']!r}: checklist references must be unique")
    for item in area["checklist"]:
        source = item["source"]
        if (
            source not in rules
            or not item["item"].strip()
            or (rules.get(source) is not None and item["item"] not in (rules[source] or ()))
        ):
            errors.append(f"{label}, area {area['area']!r}: invalid rule source or item {source!r}/{item['item']!r}")
        if source.startswith("standard:") and source not in standard_ids:
            errors.append(f"{label}: checklist standard must appear in the scoped standard inventory")
        if not item["evidence"].strip():
            errors.append(f"{label}, area {area['area']!r}: checklist outcomes require evidence")
        if item["status"] == "needs work" and not any(
            finding["area"] == area["area"]
            and finding["kind"] != "suggestion"
            and {"source": item["source"], "item": item["item"]} in finding["checklist_items"]
            for finding in assessment["findings"]
        ):
            errors.append(f"{label}, area {area['area']!r}: failing checklist item needs an actionable finding")


def _check_findings(kind: PracticeKind, assessment: dict[str, Any], label: str, errors: list[str]) -> None:
    areas = assessment["areas"]
    finding_ids = [finding["id"] for finding in assessment["findings"]]
    if len(finding_ids) != len(set(finding_ids)) or any(not value.strip() for value in finding_ids):
        errors.append(f"{label}: findings require unique nonempty IDs")
    for finding in assessment["findings"]:
        area = next((area for area in areas if area["area"] == finding["area"]), None)
        actual = {(item["source"], item["item"]) for item in area["checklist"]} if area else set()
        if not finding["checklist_items"] or any(
            (item["source"], item["item"]) not in actual for item in finding["checklist_items"]
        ):
            errors.append(f"{label}, finding {finding['id']!r}: reference inventoried areas and rule items")
        if not finding["locations"] or any(
            not finding[field].strip() for field in ("title", "evidence", "correction", "verification")
        ):
            errors.append(
                f"{label}, finding {finding['id']!r}: provide locations, evidence, correction and verification"
            )
    validate_documentation(assessment["documentation"], errors)
    if kind.enforcement:
        inventoried = {(item["source"], item["item"]) for area in areas for item in area["checklist"]}
        validate_enforcement(
            assessment["enforcement"],
            lambda reference: (reference["source"], reference["item"]) in inventoried,
            f"{label}, ",
            errors,
        )


def _check_disabled(
    kind: PracticeKind,
    assessment: dict[str, Any],
    config: ProjectConfig,
    rules: dict[str, tuple[str, ...] | None],
    label: str,
    errors: list[str],
) -> None:
    for flavor, item in disabled_items(kind, config).items():
        source = "standard:{id}@{version}".format(**kind.standards[flavor])
        if source not in rules:
            continue
        reference = {"source": source, "item": item}
        validate_disabled_references(
            [
                (f"finding {finding['id']!r}", item)
                for finding in assessment["findings"]
                if reference in finding["checklist_items"]
            ]
            + [
                (f"enforcement proposal {proposal['id']!r}", item)
                for proposal in assessment.get("enforcement", [])
                if reference in proposal["checklist_items"]
            ],
            [
                (area["area"], f"{source}/{item}", entry["status"])
                for area in assessment["areas"]
                for entry in area["checklist"]
                if (entry["source"], entry["item"]) == (source, item)
            ],
            assessment["documentation"],
            f"{label}, ",
            errors,
        )


def _assess_scope(
    kind: PracticeKind,
    assessment: dict[str, Any],
    config: ProjectConfig,
    identifier: str | None,
    *,
    references: bool,
    errors: list[str],
) -> tuple[bool, bool]:
    label = f"component {identifier!r}" if identifier is not None else "shared"
    rules = source_rules(kind, config, identifier)
    _check_standards(kind, assessment, config, identifier, rules, label, errors)
    coverage = assessment["coverage"]
    if not assessment["summary"].strip() or (
        coverage["status"] != "unverified"
        and (not coverage["evidence"] or any(not value.strip() for value in coverage["evidence"]))
    ):
        errors.append(f"{label}: completed coverage requires a summary and evidence or a non-applicability reason")
    areas = assessment["areas"]
    names = [area["area"] for area in areas]
    if len(names) != len(set(names)) or any(not name.strip() for name in names):
        errors.append(f"{label}: area names must be unique and nonempty")
    if coverage["status"] == "not applicable" and (areas or assessment["findings"]):
        errors.append(f"{label}: non-applicability cannot replace an assessment with areas or findings")
    for area in areas:
        _check_area(area, assessment, rules, label, errors)
    _require_standard_items(areas, assessment["standards"], rules, label, errors)
    _check_findings(kind, assessment, label, errors)
    _check_disabled(kind, assessment, config, rules, label, errors)
    actionable = any(finding["kind"] != "suggestion" for finding in assessment["findings"])
    incomplete = (
        bool(assessment["limitations"])
        or coverage["status"] == "unverified"
        or any(_area_state(area, assessment["findings"])[1] for area in areas)
    )
    incomplete |= not areas and not references and coverage["status"] != "not applicable"
    incomplete |= identifier is not None and config.components[identifier].flavor not in kind.standards
    return actionable, incomplete


def _component_result(
    kind: PracticeKind, row: dict[str, Any], shared: dict[str, Any], config: ProjectConfig, errors: list[str]
) -> tuple[bool, bool]:
    identifier = row["id"]
    component = config.components[identifier]
    if (row["path"], row["flavor"]) != (component.path, component.flavor):
        errors.append(f"component {identifier!r}: path and flavor must match configuration")
    shared_areas = {area["area"]: area for area in shared["areas"]}
    references = row["shared_areas"]
    if len(references) != len(set(references)) or any(name not in shared_areas for name in references):
        errors.append(f"component {identifier!r}: shared_areas must resolve uniquely to shared area names")
    linked = [shared_areas[name] for name in references if name in shared_areas]
    action, incomplete = _assess_scope(
        kind, row["assessment"], config, identifier, references=bool(linked), errors=errors
    )
    _require_standard_items(
        linked,
        row["assessment"]["standards"],
        source_rules(kind, config, identifier),
        f"component {identifier!r}, shared coverage",
        errors,
    )
    for area in linked:
        shared_action, shared_incomplete = _area_state(area, shared["findings"])
        action |= shared_action
        incomplete |= shared_incomplete or shared["coverage"]["status"] == "unverified"
    expected = _outcome(action, incomplete)
    if row["assessment"]["status"] != expected:
        errors.append(f"component {identifier!r}: findings and local/shared coverage require status {expected!r}")
    return action, incomplete


def validate_report(kind: PracticeKind, report: Any, config: ProjectConfig) -> dict[str, Any]:
    label = f"monorepo {kind.label}"
    validate_report_schema(report, report_schema(kind), label=label)
    errors: list[str] = []
    ids = [component["id"] for component in report["components"]]
    if ids != list(config.components):
        errors.append(
            f"component inventory must match configured declaration order: expected {list(config.components)}, got {ids}"
        )
    if not report["summary"].strip():
        errors.append("repository assessment requires a summary")
    shared = report["shared"]
    _check_shared_sources(kind, report, config, errors)
    action, incomplete = _assess_scope(kind, shared, config, None, references=False, errors=errors)
    if shared["status"] != _outcome(action, incomplete):
        errors.append(f"shared status must be {_outcome(action, incomplete)!r}")
    for row in report["components"]:
        if row["id"] not in config.components:
            continue
        local_action, local_incomplete = _component_result(kind, row, shared, config, errors)
        action |= local_action
        incomplete |= local_incomplete
    expected = _outcome(action, incomplete or bool(report["limitations"]))
    if report["status"] != expected:
        errors.append(f"repository findings and coverage require status {expected!r}")
    if errors:
        raise ReportViolations(label, errors)
    return report


def human_report(kind: PracticeKind, report: dict[str, Any]) -> str:
    lines = [f"{kind.title}: {report['status']}", report["summary"]]
    scopes = [("Shared", report["shared"], [])] + [
        (f"Component {row['id']} ({row['path']}; {row['flavor']})", row["assessment"], row["shared_areas"])
        for row in report["components"]
    ]
    for label, assessment, references in scopes:
        lines.extend(["", f"{label}: {assessment['status']}", assessment["summary"]])
        for standard in assessment["standards"]:
            lines.append(f"Standard: {standard['id']} v{standard['version']}")
        if references:
            lines.append(f"Shared areas: {', '.join(references)}")
        for finding in assessment["findings"]:
            lines.extend(
                [
                    f"- [{finding['severity']}] {finding['id']}: {finding['title']} ({finding['kind']})",
                    f"  Evidence: {finding['evidence']} ({', '.join(finding['locations'])})",
                    f"  Correction: {finding['correction']}",
                    f"  Verify: {finding['verification']}",
                ]
            )
        for proposal in assessment["documentation"]:
            lines.append(f"Proposed documentation: {proposal['path']}: {proposal['purpose']}")
            lines.extend(f"  {change}" for change in proposal["changes"])
        if kind.enforcement and assessment["enforcement"]:
            lines.extend(["Proposed enforcement:", *human_enforcement(assessment["enforcement"])])
        lines.append(
            f"Coverage: {assessment['coverage']['status']}; {len(assessment['areas'])} local {kind.area_noun}."
        )
        lines.extend(f"Evidence: {value}" for value in assessment["coverage"]["evidence"])
        limits = [
            *assessment["limitations"],
            *(value for area in assessment["areas"] for value in area["limitations"]),
            *(
                f"{area['area']}, {item['source']}/{item['item']}: {item['evidence']}"
                for area in assessment["areas"]
                for item in area["checklist"]
                if item["status"] == "unverified"
            ),
        ]
        lines.extend(f"Limitation: {value}" for value in dict.fromkeys(limits))
    lines.extend(f"Limitation: {value}" for value in report["limitations"])
    return "\n".join(lines)
