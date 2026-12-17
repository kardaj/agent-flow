"""Evidence requirements for one independent workspace assignment."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent_flow.review_schema import TEXT, array_schema, enum_schema, object_schema
from agent_flow.templates import render_template

Row = dict[str, Any]
SPEC_EVIDENCE = object_schema(pointers=array_schema(TEXT), finding=TEXT, not_applicable_reason=TEXT)
SCHEMA = object_schema(
    readiness=enum_schema("ready", "needs work", "blocked"),
    inspection=enum_schema("complete", "incomplete"),
    report=TEXT,
    coverage=array_schema(
        object_schema(
            obligation=TEXT,
            citations=array_schema(object_schema(path=TEXT, line={"type": "integer"})),
            evidence=TEXT,
            status=enum_schema("verified", "gap"),
        )
    ),
    openapi=array_schema(
        object_schema(
            obligation=TEXT,
            method=enum_schema("cli", "fallback"),
            operations=SPEC_EVIDENCE,
            security=SPEC_EVIDENCE,
            components=SPEC_EVIDENCE,
            references=SPEC_EVIDENCE,
            unresolved_required_references=array_schema(TEXT),
            fallback_reason=TEXT,
            limitations=TEXT,
        )
    ),
)


def _document_key(member: str, row: Row) -> str:
    return f"{member}/{row['path']} ({row.get('scope', 'repository')})"


@dataclass
class Requirements:
    obligations: list[str]
    specifications: list[str] = field(default_factory=list)
    expansions: dict[str, bool] = field(default_factory=dict)

    def allow_expansions(self, member: str, rows: list[Row]) -> None:
        for row in rows:
            if row["status"] == "mapped":
                self.expansions[_document_key(member, row)] = row.get("format") == "openapi"

    def documents(self, member: str, rows: list[Row]) -> None:
        for row in rows:
            if row["coverage"] not in {"sections", "full"} and not row.get("disposition_required"):
                continue
            key = _document_key(member, row)
            self.obligations.append(key)
            if row.get("format") == "openapi":
                self.specifications.append(key)

    def member_instructions(self, member: Row) -> None:
        for path in member["instructions"]:
            relative = Path(path).relative_to(member["path"]).as_posix()
            self.obligations.append(f"instruction:{member['name']}/{relative}")

    def instructions(self) -> str:
        return "\n" + render_template("partials/workspace-coverage.md.j2", {"requirements": self})

    def gaps(self, report: Row) -> list[str]:
        gaps = []
        seen: set[str] = set()
        specifications = set(self.specifications)
        for row in report["coverage"]:
            key = row["obligation"]
            known = key in self.obligations or key in self.expansions
            if key in seen or not known or not _verified(row):
                gaps.append(f"Invalid or incomplete evidence for {key}")
            if self.expansions.get(key):
                specifications.add(key)
            seen.add(key)
        gaps.extend(f"Missing evidence for {key}" for key in self.obligations if key not in seen)
        inspected: set[str] = set()
        for spec in report["openapi"]:
            key = spec["obligation"]
            if key in inspected or key not in specifications or not _complete_spec(spec):
                gaps.append(f"Invalid or incomplete OpenAPI inspection for {key}")
            inspected.add(key)
        gaps.extend(f"Missing OpenAPI inspection for {key}" for key in sorted(specifications - inspected))
        return gaps


def _verified(row: Row) -> bool:
    citations = row["citations"]
    return (
        row["status"] == "verified"
        and len(row["evidence"].split()) > 1
        and bool(citations)
        and all(_valid_citation(item) for item in citations)
    )


def _valid_citation(item: Row) -> bool:
    path = Path(item["path"].strip())
    return item["line"] > 0 and len(path.parts) >= 2 and bool(path.name) and ".." not in path.parts


def _specific_evidence(evidence: Row) -> bool:
    if not isinstance(evidence, dict):
        return False
    pointers = evidence["pointers"]
    finding = evidence["finding"].strip()
    reason = evidence["not_applicable_reason"].strip()
    return (
        bool(pointers)
        and all(pointer.startswith("#/") and pointer[2:].strip() for pointer in pointers)
        and bool(finding) != bool(reason)
        and len((finding or reason).split()) > 1
    )


def _complete_spec(spec: Row) -> bool:
    return (
        all(_specific_evidence(spec[key]) for key in ("operations", "security", "components", "references"))
        and not spec["unresolved_required_references"]
        and not spec["limitations"].strip()
        and (spec["method"] != "fallback" or bool(spec["fallback_reason"].strip()))
    )
