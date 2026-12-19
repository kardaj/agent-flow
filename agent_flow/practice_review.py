"""Repository practice assessments against bundled, versioned per-flavor standards.

A practice kind (testing or architecture) supplies its standards, report vocabulary and prompts; the selection,
schema, validation and human rendering below are shared. Composite monorepo reports live in `monorepo_review`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from agent_flow.config import default_config, load_config
from agent_flow.documentation import authorities
from agent_flow.models import ComponentConfig, ProjectConfig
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
from agent_flow.templates import Renderer, render_template


@dataclass(frozen=True)
class PracticeKind:
    """One practice review: its bundled standards and the report vocabulary that differs between kinds."""

    name: str
    standards: Mapping[str, Mapping[str, Any]]
    sizes: Mapping[str, int]
    area_field: str
    area_noun: str
    enforcement: bool = False
    test_checklists: bool = False
    design_review_items: Mapping[str, str] = field(default_factory=dict)

    @property
    def command(self) -> str:
        return f"{self.name}-review"

    @property
    def title(self) -> str:
        return self.name.capitalize()

    @property
    def label(self) -> str:
        return f"{self.name} report"

    @property
    def error_code(self) -> str:
        return f"{self.name}_review_failed"

    @property
    def flavors(self) -> tuple[str, ...]:
        return tuple(self.standards)

    def items(self, flavor: str) -> tuple[str, ...]:
        return tuple(str(number) for number in range(1, self.sizes[flavor] + 1))


TESTING = PracticeKind(
    name="testing",
    standards={
        "python-lib": {"id": "python-lib-testing", "version": 3},
        "python-backend": {"id": "python-backend-testing", "version": 2},
        "swift-app": {"id": "swift-app-testing", "version": 2},
        "web-app": {"id": "web-app-testing", "version": 3},
        "typescript-backend": {"id": "typescript-backend-testing", "version": 3},
    },
    sizes={"python-lib": 11, "python-backend": 14, "swift-app": 16, "web-app": 16, "typescript-backend": 14},
    area_field="public_entry_points",
    area_noun="test areas",
    test_checklists=True,
)
ARCHITECTURE = PracticeKind(
    name="architecture",
    standards={
        flavor: {
            "id": f"{flavor}-architecture",
            "version": {"web-app": 4, "typescript-backend": 3}.get(flavor, 2),
        }
        for flavor in ("python-lib", "python-backend", "swift-app", "web-app", "typescript-backend")
    },
    sizes={"python-lib": 16, "python-backend": 21, "swift-app": 19, "web-app": 20, "typescript-backend": 17},
    area_field="responsibilities",
    area_noun="architecture areas",
    enforcement=True,
    design_review_items={"web-app": "20"},
)
KINDS = {kind.command: kind for kind in (TESTING, ARCHITECTURE)}
DESIGN_REVIEW_TEXT = re.compile(r"design[ _-]review", re.IGNORECASE)


def disabled_items(kind: PracticeKind, config: ProjectConfig) -> dict[str, str]:
    """Design review recommendation items, by flavor, that the setting or flag turned off."""
    return {} if config.architecture_design_review else dict(kind.design_review_items)


def recommendation_context(kind: PracticeKind, config: ProjectConfig, flavors: list[str]) -> dict[str, Any]:
    """Select guidance from the declared component layout and review switches."""
    items = {flavor: item for flavor, item in kind.design_review_items.items() if flavor in flavors}
    return {
        "design_review_items": [
            {"flavor": flavor, "item": item, "source": "standard:{id}@{version}".format(**kind.standards[flavor])}
            for flavor, item in items.items()
        ],
        "design_review_enabled": config.architecture_design_review,
        "shared_server_world": {"web-app", "typescript-backend"}
        <= {component.flavor for component in config.components.values()},
    }


def validate_disabled_references(
    references: list[tuple[str, str]],
    entries: list[tuple[str, str, str]],
    documentation: list[dict[str, Any]],
    label: str,
    violations: list[str],
) -> None:
    """A disabled item is not applicable everywhere and nothing may reference or recommend it.

    `references` are (where, item) pairs from findings and enforcement; `entries` are (area, item, status) outcomes.
    """
    for area, item, status in entries:
        if status != "not applicable":
            violations.append(
                f"{label}area {area!r}, item {item}: the design review recommendation is disabled, so the item is not applicable"
            )
    for where, _item in references:
        violations.append(f"{label}{where} must not reference the disabled design review recommendation")
    for proposal in documentation:
        if any(DESIGN_REVIEW_TEXT.search(text) for text in [proposal["purpose"], *proposal["changes"]]):
            violations.append(
                f"{label}documentation proposal {proposal['path']!r} must not recommend the disabled design review"
            )


def enforcement_schema(reference: dict[str, Any]) -> dict[str, Any]:
    return array_schema(
        object_schema(
            id=TEXT,
            tool=TEXT,
            rule=TEXT,
            checklist_items=array_schema(reference),
            targets=TEXTS,
            verification_path=TEXT,
        )
    )


def review_schema(kind: PracticeKind, flavor: str | ProjectConfig) -> dict[str, Any]:
    if isinstance(flavor, ProjectConfig):
        if flavor.components:
            from agent_flow.monorepo_review import report_schema

            return report_schema(kind)
        flavor = flavor.flavor
    standard = kind.standards[flavor]
    items = kind.items(flavor)
    fields: dict[str, Any] = {
        "schema_version": {"type": "integer", "enum": [1]},
        "flavor": enum_schema(flavor),
        "standard": object_schema(
            id=enum_schema(standard["id"]), version={"type": "integer", "enum": [standard["version"]]}
        ),
        "status": enum_schema("satisfied", "needs work", "incomplete"),
        "summary": TEXT,
        "areas": array_schema(
            object_schema(
                area=TEXT,
                **{kind.area_field: TEXTS},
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
        "findings": array_schema(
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
        "documentation": array_schema(object_schema(path=TEXT, purpose=TEXT, changes=TEXTS)),
    }
    if kind.enforcement:
        fields["enforcement"] = enforcement_schema(enum_schema(*items))
    fields["limitations"] = TEXTS
    return object_schema(**fields)


def review_config(kind: PracticeKind, root: Path, flavor: str | None = None) -> ProjectConfig:
    """Resolve review settings without initializing or repairing the repository."""
    paths = resolve_paths(root)
    if paths.workspace_id:
        raise ValueError(
            f"{kind.command} is repository-scoped; enter a member and select --mode embedded or --mode stealth"
        )
    if paths.config.exists():
        config = load_config(root)
    elif paths.mode == "stealth" or OPTIONS.get().config is not None:
        raise ValueError(f"missing configuration: {paths.config}")
    else:
        if flavor is None:
            raise ValueError(f"{kind.command} requires --flavor for a repository without agent-flow configuration")
        config = default_config(root, flavor=flavor)
    if config.components:
        if flavor is not None:
            raise ValueError(
                f"monorepo {kind.command} selects guidance from all component declarations; --flavor cannot override it"
            )
        return config
    selected = flavor if flavor is not None else config.flavor
    if selected not in kind.flavors:
        raise ValueError(
            f"{kind.command} does not yet support flavor {selected!r}; supported: {', '.join(kind.flavors)}"
        )
    return replace(config, flavor=selected)


def registered_documents(owner: ProjectConfig | ComponentConfig) -> list[str]:
    """Keep map order independent of grouping, and legacy registration order intact."""
    if owner.documentation:
        return [path for path, entry in owner.documentation.items() if entry["label"]]
    return list(dict.fromkeys(path for paths in owner.canonical_docs.values() for path in paths))


def render_review_prompt(kind: PracticeKind, config: ProjectConfig, *, render: Renderer = render_template) -> str:
    if config.components:
        from agent_flow.monorepo_review import render_prompt

        return render_prompt(kind, config, render=render)
    if config.flavor not in kind.flavors:
        raise ValueError(f"{kind.command} does not yet support flavor {config.flavor!r}")
    registered = registered_documents(config)
    checklist = [config.test_review.checklist_path] if kind.test_checklists and config.test_review else []
    guidance = list(dict.fromkeys([config.paths.display(config.paths.root / "AGENTS.md"), *registered, *checklist]))
    recommendations = recommendation_context(kind, config, [config.flavor])
    return render(
        f"prompts/{kind.command}.md.j2",
        {
            "root": config.paths.root,
            "flavor": config.flavor,
            "standard": kind.standards[config.flavor],
            "item_count": kind.sizes[config.flavor],
            "guidance": guidance,
            "registered": registered,
            "testing_sources": authorities(config) if kind.test_checklists else [],
            "checklist": render(f"standards/{kind.standards[config.flavor]['id']}.md.j2", recommendations),
            **recommendations,
        },
    )


def validate_review_report(kind: PracticeKind, report: Any, config: ProjectConfig) -> dict[str, Any]:
    if config.components:
        from agent_flow.monorepo_review import validate_report

        return validate_report(kind, report, config)
    validate_report_schema(report, review_schema(kind, config.flavor), label=kind.label)
    violations: list[str] = []
    if report["flavor"] != config.flavor or report["standard"] != kind.standards[config.flavor]:
        violations.append(f"{kind.label} flavor and standard must match the selected review")
    failures, incomplete = _validate_areas(report["areas"], kind.items(config.flavor), violations)
    actionable = _validate_findings(report["findings"], {area["area"] for area in report["areas"]}, violations)
    for area, item in failures:
        if not any(finding["area"] == area and item in finding["checklist_items"] for finding in actionable):
            violations.append(
                f"area {area!r}, item {item}: needs work without a gap or guidance-conflict finding for that area and item"
            )
    validate_documentation(report["documentation"], violations)
    if kind.enforcement:
        validate_enforcement(report["enforcement"], lambda item: True, "", violations)
    disabled = disabled_items(kind, config).get(config.flavor)
    if disabled is not None:
        validate_disabled_references(
            [
                (f"finding {finding['id']!r}", disabled)
                for finding in report["findings"]
                if disabled in finding["checklist_items"]
            ]
            + [
                (f"enforcement proposal {proposal['id']!r}", disabled)
                for proposal in report.get("enforcement", [])
                if disabled in proposal["checklist_items"]
            ],
            [
                (area["area"], entry["item"], entry["status"])
                for area in report["areas"]
                for entry in area["checklist"]
                if entry["item"] == disabled
            ],
            report["documentation"],
            "",
            violations,
        )
    incomplete |= bool(report["limitations"])
    expected = "needs work" if actionable else "incomplete" if incomplete else "satisfied"
    if report["status"] != expected:
        violations.append(f"status is {report['status']!r} but its findings and coverage require {expected!r}")
    if violations:
        raise ReportViolations(kind.label, violations)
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


def _repository_relative(value: str) -> bool:
    path = Path(value)
    return bool(value.strip()) and not path.is_absolute() and ".." not in path.parts


def validate_documentation(proposals: list[dict[str, Any]], violations: list[str]) -> None:
    for proposal in proposals:
        if not _repository_relative(proposal["path"]) or Path(proposal["path"]).suffix != ".md":
            violations.append(
                f"documentation proposal {proposal['path']!r} requires a repository-relative Markdown path"
            )
        if not proposal["purpose"].strip() or not proposal["changes"]:
            violations.append(f"documentation proposal {proposal['path']!r} requires a purpose and concrete changes")


def validate_enforcement(
    proposals: list[dict[str, Any]], resolves: Callable[[Any], bool], prefix: str, violations: list[str]
) -> None:
    """Proposed checks need a tool, a rule, valid item references, repository targets and a verification path."""
    identifiers = [proposal["id"] for proposal in proposals]
    if len(set(identifiers)) != len(identifiers) or any(not identifier.strip() for identifier in identifiers):
        violations.append(f"{prefix}enforcement proposals require unique nonempty IDs: {identifiers}")
    for proposal in proposals:
        label = f"{prefix}enforcement proposal {proposal['id']!r}"
        if not proposal["checklist_items"] or not all(resolves(item) for item in proposal["checklist_items"]):
            violations.append(f"{label} must reference inventoried checklist items")
        if not proposal["targets"] or not all(_repository_relative(target) for target in proposal["targets"]):
            violations.append(f"{label} requires repository-relative targets")
        if any(not proposal[field].strip() for field in ("tool", "rule", "verification_path")):
            violations.append(f"{label} requires a tool, a rule and a verification path")


def human_enforcement(proposals: list[dict[str, Any]]) -> list[str]:
    lines = []
    for proposal in proposals:
        lines.append(f"- {proposal['id']}: {proposal['rule']} ({proposal['tool']})")
        lines.append(f"  Targets: {', '.join(proposal['targets'])}")
        lines.append(f"  Runs in: {proposal['verification_path']}")
    return lines


def human_review_report(kind: PracticeKind, report: dict[str, Any]) -> str:
    if report["schema_version"] == 2:
        from agent_flow.monorepo_review import human_report

        return human_report(kind, report)
    standard = report["standard"]
    lines = [
        f"{kind.title}: {report['status']}",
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
    if kind.enforcement and report["enforcement"]:
        lines.extend(["", "Proposed enforcement:", *human_enforcement(report["enforcement"])])
    lines.extend(["", f"Coverage: {len(report['areas'])} {kind.area_noun}."])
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
