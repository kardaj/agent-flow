"""Independent implementation evidence for agent completion, separate from ordinary gate records."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_flow.executions import hash_file
from agent_flow.gate_records import gate_record_lock
from agent_flow.models import ProjectConfig
from agent_flow.review_schema import TEXT, array_schema, enum_schema, object_schema
from agent_flow.storage import check_write_paths, read_json, write_json
from agent_flow.workflow import _active_brief_hash, _workspace_fingerprint, artifacts_list

REVIEW_FIELDS = {
    "workbook": enum_schema("approved", "incomplete"),
    "delivery": array_schema(object_schema(repository=TEXT, branch=TEXT, head=TEXT, pr={"type": "integer"})),
}


def receipt_path(config: ProjectConfig) -> Path:
    return config.paths.gate_dir.parent / "completion.json"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _artifacts(config: ProjectConfig) -> dict[str, str]:
    paths = config.paths
    files = set((paths.current / "artifacts").rglob("*"))
    if paths.artifacts_registry.exists():
        files.add(paths.artifacts_registry)
        for item in artifacts_list(config):
            path = paths.root / item["path"]
            if path.is_dir():
                files.update(path.rglob("*"))
            else:
                files.add(path)
    return {str(p): hash_file(p) if p.is_file() else "missing" for p in files if not p.is_dir()}


def workbook_text(config: ProjectConfig) -> str:
    path = config.paths.current / "WORKBOOK.md"
    if not path.is_file():
        return ""
    # ActivityLog writes one flattened line per event. Never swallow subsequent manual edits.
    return re.sub(
        r"(?m)^\n### [^\n]+ - activity: (?:watch|commit-and-publish|catch-up) \([0-9a-f]{12}\)\n\n(?![^\n]*(?:checks_finished, head|comments, head|feedback received))[^\n]*\n",
        "",
        path.read_text(),
    ).rstrip()


def ready_summary(reviewer: str) -> str:
    return (
        f"#### Review\n\nIndependent implementation review {reviewer} returned ready.\n\n"
        "#### Findings\n\nNo findings.\n\n#### Scope Notes\n\nActive brief and workbook verified."
    )


def snapshot(config: ProjectConfig, fingerprint: str | None = None, reviewer: str = "") -> dict[str, Any]:
    paths = config.paths
    target = paths.current / "CHANGE.md"
    book = workbook_text(config)
    if reviewer:
        # Only the exact CLI-generated acknowledgement may follow the reviewed workbook.
        book = re.sub(
            r"\n### [^\n]+ - review: Ready sign-off\n\n<!-- agent-flow:structured-entry -->\n\n"
            + re.escape(ready_summary(reviewer))
            + r"\Z",
            "",
            book,
        ).rstrip()
    return {
        "target": str(target.resolve()),
        "revision": hash_file(target),
        "execution": paths.execution_id,
        "checkout": str(paths.root),
        "fingerprint": fingerprint or _workspace_fingerprint(config)[0],
        "workbook": _hash(book),
        "artifacts": _artifacts(config),
    }


def _documentation_matches(config: ProjectConfig, receipt: dict[str, Any]) -> bool:
    path = receipt_path(config).with_name("documentation-pass.json")
    evidence = read_json(path) if path.exists() else {"required": False}
    coordinated = evidence.get("coordinated") is True
    inputs = receipt.get("inputs")
    if coordinated and (
        not isinstance(inputs, dict)
        or evidence.get("path") != inputs.get("target")
        or evidence.get("fingerprint") != inputs.get("fingerprint")
        or evidence.get("target") != _active_brief_hash(config)
        or evidence.get("reviewer") != receipt.get("reviewer")
    ):
        return False
    if config.workspace and not coordinated:
        return False
    required = evidence.get("documentation_required") if coordinated else evidence.get("required")
    if "documentation" not in receipt or receipt.get("documentation_required") is not required:
        return False
    metadata = receipt["documentation"]
    if required is False:
        return metadata is None and evidence.get("documentation") is None
    return (
        required is True
        and isinstance(metadata, dict)
        and isinstance(metadata.get("session_id"), str)
        and bool(metadata["session_id"].strip())
        and metadata == evidence.get("documentation")
        and isinstance(inputs, dict)
        and evidence.get("fingerprint") == inputs.get("fingerprint")
        and evidence.get("target") == _active_brief_hash(config)
        and evidence.get("reviewer") == receipt.get("reviewer")
    )


def _check_assignments(config: ProjectConfig, receipt: dict[str, Any]) -> None:
    from agent_flow import review_scope

    primary = "Correctness"
    expected = set(review_scope.ROLES)
    if config.workspace:
        primary = "Coordinator"
        expected = {
            review_scope.assignment(f"member {m.member.name}", role)
            for m in config.workspace.members
            if m.member.role == "changed"
            for role in review_scope.ROLES
        }
        expected.add(primary)
    ids = receipt.get("assignments")
    if (
        not isinstance(ids, dict)
        or set(ids) != expected
        or ids[primary] != receipt.get("reviewer")
        or any(not isinstance(value, str) or not value.strip() for value in ids.values())
    ):
        raise ValueError("Incomplete implementation receipt assignments. Repeat independent review")


def read_receipt(config: ProjectConfig) -> dict[str, Any]:
    """Validate persisted evidence before assessment or acknowledgement."""
    from agent_flow.review_schema import validate_report_schema

    receipt = read_json(receipt_path(config))
    if receipt.get("readiness") != "ready":
        raise ValueError("No ready implementation receipt. Repeat independent review")
    attempt = receipt.get("attempt")
    if not isinstance(attempt, str) or not re.fullmatch("[0-9a-f]{32}", attempt):
        raise ValueError("Invalid receipt attempt. Repeat independent review")
    _check_assignments(config, receipt)
    if not _documentation_matches(config, receipt):
        raise ValueError("Invalid documentation evidence in receipt. Repeat independent review")
    schema = object_schema(reviewer=TEXT, **REVIEW_FIELDS)
    validate_report_schema(
        {key: receipt.get(key) for key in schema["properties"]}, schema, label="implementation receipt"
    )
    return receipt


def begin(config: ProjectConfig) -> str:
    from agent_flow.workflow import invalidate_gate

    if not config.workspace and (config.paths.gate_dir / "implementation-review.json").exists():
        invalidate_gate(config, "implementation-review", "Managed implementation review restarted.")
    path = receipt_path(config)
    check_write_paths(config.paths, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    attempt = uuid4().hex
    with gate_record_lock(path):
        write_json(path, {"attempt": attempt, "readiness": "pending"})
    return attempt


def complete(
    config: ProjectConfig,
    attempt: str,
    before: dict[str, Any],
    primary: dict[str, Any],
    reviewer: str,
    documentation: dict[str, Any] | None,
    *,
    assignments: dict[str, str],
) -> None:
    path = receipt_path(config)
    with gate_record_lock(path):
        if read_json(path).get("attempt") != attempt:
            raise ValueError("A newer implementation review started. Use its result.")
        if snapshot(config) != before:
            raise ValueError("Stale snapshot. Retry implementation review with current evidence.")
        if not reviewer:
            raise ValueError("Missing independent implementation reviewer identity")
        write_json(
            path,
            {
                "attempt": attempt,
                "assignments": assignments,
                "reviewer": reviewer,
                "documentation": documentation,
                "documentation_required": documentation is not None,
                "readiness": "ready",
                "inputs": before,
                "workbook": primary["workbook"],
                "delivery": primary["delivery"],
            },
        )
