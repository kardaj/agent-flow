"""Independent reviews of an in-place behavior reference."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from agent_flow.adapters.agent_cli import AgentCliCommandNotFoundError, AgentCliInvocation, resolve_executable
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.doc_refs import validate_docs
from agent_flow.models import ProjectPaths
from agent_flow.review_schema import TEXT, array_schema, enum_schema, object_schema, validate_report_schema
from agent_flow.storage import check_write_paths, local_lock, read_json, write_json

REVIEW_SCHEMA = object_schema(
    verdict=enum_schema("PASS", "REVISE", "NEEDS DECISION"),
    coverage=array_schema(object_schema(path=TEXT, question=TEXT, assessment=TEXT)),
    reader_priorities=TEXT,
    repetition=TEXT,
    findings=array_schema(
        object_schema(id=TEXT, situation=TEXT, prediction=TEXT, consequence=TEXT, evidence=TEXT, fix=TEXT)
    ),
    recheck=array_schema(object_schema(id=TEXT, status=enum_schema("resolved", "open"), reason=TEXT)),
)


def record_directory(paths: ProjectPaths) -> Path:
    directory = (paths.binding.parent if paths.binding is not None else paths.current) / "behavior-reviews"
    check_write_paths(paths, directory)
    return directory


def _read_draft(root: Path) -> dict[str, str]:
    index = root / "docs/behaviors.md"
    topics = root / "docs/behaviors"
    for path in (index, topics):
        if not path.resolve().is_relative_to(root):
            raise ValueError(f"behavior reference path is outside the checkout: {path}")
    documents = {}
    for path in [index, *sorted(topics.rglob("*.md"))]:
        if not path.resolve().is_relative_to(root) or (path.exists() and not path.is_file()):
            raise ValueError(f"invalid behavior reference file: {path}")
        documents[path.relative_to(root).as_posix()] = path.read_bytes().decode("utf-8")
    return documents


def _fingerprint(documents: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(documents, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _current_fingerprint(root: Path) -> str | None:
    try:
        return _fingerprint(_read_draft(root))
    except FileNotFoundError:
        return None


def _check_references(paths: ProjectPaths, record: dict[str, Any], base: str | None) -> dict[str, Any]:
    if record["state"] not in {"ready", "references_blocked"}:
        return record
    result = validate_docs(paths, base or record.get("reference_base"))
    record = dict(record)
    if result["ok"]:
        record["state"] = "ready"
        record.pop("reference_check", None)
    else:
        record.update(state="references_blocked", reference_check=result)
    return record


def review_status(paths: ProjectPaths, base: str | None = None) -> dict[str, Any]:
    latest = record_directory(paths) / "latest.json"
    if not latest.is_file():
        return {"state": "unreviewed", "record_directory": str(latest.parent)}
    record = read_json(latest)
    if _current_fingerprint(paths.root) != record["fingerprint"]:
        record["state"] = "stale"
    return _check_references(paths, record, base)


def _previous_review(directory: Path, review_id: str) -> dict[str, Any]:
    if re.fullmatch(r"[0-9a-f]{32}", review_id) is None:
        raise ValueError("expected a behavior review ID from this checkout")
    return read_json(directory / f"{review_id}.json")


def _saved_blind_review(latest: Path, parent_id: str) -> dict[str, Any] | None:
    current = read_json(latest) if latest.exists() else {}
    if current.get("kind") == "blind" and current.get("previous") == parent_id:
        return current
    for path in sorted(latest.parent.glob("*.json")):
        if not re.fullmatch(r"[0-9a-f]{32}", path.stem):
            continue
        record = read_json(path)
        if record.get("kind") == "blind" and record.get("previous") == parent_id:
            # Recover a result saved just before the latest-record write was interrupted.
            if current.get("id") == parent_id or not current:
                write_json(latest, record)
            return record
    return None


def _source_report(path: Path, *, follow_up: bool) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    header, _, body = text.lstrip().partition("\n")
    coverage = re.search(r"^## Source coverage[ \t]*$", body, re.M)
    if header.strip() != "# Source check: VERIFIED" or coverage is None or not body[coverage.end() :].strip():
        raise ValueError("expected a verified author report with a nonempty Source coverage section")
    reader_text = re.search(r"^## Reader-facing response[ \t]*\n([\s\S]+)", body[: coverage.start()], re.M)
    response = reader_text[1].strip() if reader_text else ""
    if follow_up and not response:
        raise ValueError("a follow-up requires a Reader-facing response before Source coverage")
    return text, response


def _validate_assessments(report: dict[str, Any]) -> None:
    for row in report["coverage"]:
        for field in ("question", "assessment"):
            if not row[field].strip():
                raise ValueError(f"{row['path']}: behavior review {field} must be nonblank")
    for field in ("reader_priorities", "repetition"):
        if not report[field].strip():
            raise ValueError(f"behavior review {field} must be nonblank")
    if any(not row["reason"].strip() for row in report["recheck"]):
        raise ValueError("each behavior recheck reason must be nonblank")


def _validate_report(report: Any, documents: dict[str, str], prior_findings: list[dict[str, str]]) -> None:
    validate_report_schema(report, REVIEW_SCHEMA, label="behavior review")
    if sorted(row["path"] for row in report["coverage"]) != sorted(documents):
        raise ValueError("the behavior review must cover every supplied page exactly once")
    _validate_assessments(report)
    findings = report["findings"]
    ids = [row["id"] for row in findings]
    if len(ids) != len(set(ids)) or any(not all(field.strip() for field in row.values()) for row in findings):
        raise ValueError("behavior findings must have distinct IDs and complete evidence")
    recheck = report["recheck"]
    if sorted(row["id"] for row in recheck) != sorted(row["id"] for row in prior_findings):
        raise ValueError("the behavior follow-up must recheck each prior finding exactly once")
    if any((row["status"] == "open") != (row["id"] in ids) for row in recheck):
        raise ValueError("current findings must match the recheck's open findings")
    can_pass = not findings
    if can_pass != (report["verdict"] == "PASS"):
        raise ValueError("only a behavior review without blocking findings can pass")


def review_behaviors(
    paths: ProjectPaths,
    invocation: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    *,
    author_report: Path | None,
    follow_up: str | None,
    blind_after: str | None,
    base: str | None = None,
) -> dict[str, Any]:
    directory = record_directory(paths)
    latest = directory / "latest.json"
    lock = directory / "review.lock"
    check_write_paths(paths, latest, lock)
    with local_lock(lock):
        documents = _read_draft(paths.root)
        fingerprint = _fingerprint(documents)
        inputs: dict[str, Any] = {"documents": documents}
        prior_findings = []
        if blind_after:
            prior = _previous_review(directory, blind_after)
            if prior["state"] != "needs_blind_review" or prior["fingerprint"] != fingerprint:
                raise ValueError("blind confirmation requires a passing follow-up for the current draft")
            if saved := _saved_blind_review(latest, blind_after):
                return _check_references(paths, saved, base)
            base = base or prior.get("reference_base")
            source_report = prior["source_report"]
        else:
            if author_report is None:
                raise ValueError("supply --author-report for an initial or follow-up review")
            source_report, response = _source_report(author_report, follow_up=follow_up is not None)
            if follow_up:
                prior = _previous_review(directory, follow_up)
                base = base or prior.get("reference_base")
                if prior["state"] != "revise":
                    raise ValueError("follow-up requires a review with blocking findings")
                inputs["follow_up"] = {"previous_review": prior["report"], "author_response": response}
                prior_findings = prior["report"]["findings"]

        command = resolve_executable(invocation.command, paths.root)
        if command is None:
            raise AgentCliCommandNotFoundError(invocation.command)
        with TemporaryDirectory(prefix="agent-flow-behavior-review-") as workspace:
            result = adapter.review(
                replace(
                    invocation,
                    command=command,
                    cwd=Path(workspace),
                    prompt=invocation.prompt + "\n\n" + json.dumps(inputs),
                ),
                REVIEW_SCHEMA,
            )
        if result.returncode or result.error or result.log_error:
            raise RuntimeError(result.error or result.log_error or f"reviewer exited with status {result.returncode}")
        report = result.report
        _validate_report(report, documents, prior_findings)
        states = {
            "PASS": "needs_blind_review" if follow_up else "ready",
            "REVISE": "revise",
            "NEEDS DECISION": "needs_decision",
        }
        state = states[report["verdict"]]
        if _current_fingerprint(paths.root) != fingerprint:
            state = "stale"
        review_id = uuid4().hex
        record_path = directory / f"{review_id}.json"
        record: dict[str, Any] = {
            "schema_version": 1,
            "id": review_id,
            "state": state,
            "kind": "follow-up" if follow_up else "blind" if blind_after else "initial",
            "previous": follow_up or blind_after,
            "fingerprint": fingerprint,
            "paths": list(documents),
            "reviewer_session": result.session_id,
            "source_report": source_report,
            "report": report,
            "record_path": str(record_path),
            "reference_base": base,
        }
        record = _check_references(paths, record, base)
        check_write_paths(paths, record_path)
        write_json(record_path, record)
        write_json(latest, record)
        return record
