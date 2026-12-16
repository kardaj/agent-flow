"""Guarded agent completion. Operator finish remains an independent manual operation."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_flow.adapters.clock import Clock
from agent_flow.adapters.github import GitHubAdapter
from agent_flow.brief import format_brief, read_brief, resolve_brief_path, section_text_by_heading, validate_brief
from agent_flow.completion_review import read_receipt, receipt_path, snapshot, workbook_text
from agent_flow.delivery import verify_delivery
from agent_flow.executions import execution_record, require_implementation_execution, timestamp
from agent_flow.gate_records import gate_record_lock
from agent_flow.models import ProjectConfig
from agent_flow.storage import (
    agent_command,
    check_write_paths,
    read_json,
    workflow_lock,
    write_bytes_atomic,
    write_json,
)
from agent_flow.workflow import (
    _archive_optional_files,
    _write_summary,
    artifacts_validate,
    gate_status,
    validate_workbook,
)


def _require_bound_execution(config: ProjectConfig, source: Path) -> None:
    paths = config.paths
    record = execution_record(config) or {}
    for field in ("id", "status", "branch", "brief_file", "brief_hash"):
        if not isinstance(record.get(field), str) or not record[field]:
            raise ValueError(
                f"Invalid execution field {field}. Inspect {paths.current / 'execution.json'} before retrying"
            )
    if (
        record["id"] != paths.execution_id
        or record["brief_file"] != source.name
        or not paths.binding
        or read_json(paths.binding).get("execution_id") != paths.execution_id
    ):
        raise ValueError("Execution binding changed. Recheck the selected checkout and branch")
    require_implementation_execution(config)


def _source(config: ProjectConfig) -> Path:
    paths = config.paths
    active = paths.current / "CHANGE.md"
    brief = read_brief(active)
    if not re.fullmatch(r"[0-9]+-[a-z0-9-]+", brief.id):
        raise ValueError("Invalid active brief identity")
    source = paths.briefs / f"{brief.id}.md"
    if paths.external:
        _require_bound_execution(config, source)
    elif (paths.done / brief.id).exists():
        raise ValueError(f"Archive already exists for {brief.id}. Inspect it before retrying")
    if active.is_symlink() or source.is_symlink() or not source.is_file() or source.read_bytes() != active.read_bytes():
        raise ValueError("Missing or divergent canonical brief. Reconcile scope before finishing")
    return source


def _brief_ready(config: ProjectConfig, source: Path) -> bool:
    target = config.paths.current / "CHANGE.md"
    brief = read_brief(target)
    questions = section_text_by_heading(brief.body).get("open questions", "").lower().strip(" -.\n")
    if (
        brief.status != "todo"
        or questions not in {"", "none", "n/a", "no open questions"}
        or not validate_brief(config, source).ok
    ):
        return False
    status = gate_status(config, "brief-review", target)
    record = status["record"] or {}
    if not record.get("review_agent_id") or record.get("gate") != "brief-review":
        return False
    if status["state"] == "QUALITY_GATE_FRESH":
        return True
    if config.paths.external or status["reason"] != "target_changed":
        return False
    # Embedded activation moves the byte-exact queued gate, then supplies lifecycle metadata.
    brief.frontmatter.update(started_at="", branch="")
    original = format_brief(brief.frontmatter, brief.body).encode()
    return hashlib.sha256(original).hexdigest() == record.get("target_hash")


def _signoff(config: ProjectConfig) -> dict[str, Any]:
    target = config.paths.current / "CHANGE.md"
    status = gate_status(config, "implementation-review", target)
    gate = status["record"] or {}
    if (
        status["state"] != "QUALITY_GATE_FRESH"
        or gate.get("gate") != "implementation-review"
        or (config.paths.root / (gate.get("target") or "")).resolve() != target.resolve()
    ):
        raise ValueError(f"Fresh implementation gate required for {target} ({status['reason'] or 'wrong target'})")
    path = receipt_path(config)
    if not path.is_file():
        raise ValueError("Independent implementation receipt missing")
    receipt = read_receipt(config)
    reviewer = receipt.get("reviewer")
    if (
        not reviewer
        or reviewer != gate.get("review_agent_id")
        or receipt.get("workbook") != "approved"
        or receipt.get("inputs") != snapshot(config, gate["workspace_fingerprint"], reviewer)
    ):
        raise ValueError("Independent review or workbook sign-off missing, superseded or stale")
    if (
        not re.search(r"(?m)^### .+ - implementation: .+", workbook_text(config))
        or not validate_workbook(config).ok
        or not artifacts_validate(config).ok
    ):
        raise ValueError("Complete the implementation workbook and verify registered artifacts")
    return receipt


def assess(config: ProjectConfig, github: GitHubAdapter, clock: Clock, local_only: bool) -> dict[str, Any]:
    paths = config.paths
    command = agent_command(paths)
    target = paths.current / "CHANGE.md"
    result: dict[str, Any] = {
        "brief": None,
        "eligible": False,
        "reasons": [],
        "next_actions": [],
        "basis": "local" if local_only else "delivery",
        "delivery": [],
    }

    def block(reason: str, action: str) -> None:
        result["reasons"].append(reason)
        result["next_actions"].append(action)

    if not target.is_file():
        block("No active managed brief", f"{command} implement <brief>")
        return result
    try:
        result["brief"] = read_brief(target).id or None
        source = _source(config)
        if not _brief_ready(config, source):
            block("Invalid brief, open questions or stale brief review", f"{command} clarify {source.stem}")
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        block(str(exc), f"Inspect {command} current and reconcile the canonical revision and binding")
        return result

    try:
        receipt = _signoff(config)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        scope = "work" if local_only else "work and delivery"
        block(
            str(exc),
            f"Verify {scope}, then run {command} review implementation --target {paths.display(target)} and record the ready gate",
        )
        return result
    result["review_attempt"] = receipt["attempt"]
    if not local_only:
        result["delivery"] = receipt["delivery"]
        try:
            reasons = verify_delivery(config, github, clock, result["delivery"])
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
            reasons = [f"Delivery unavailable: {exc}"]
        for reason in reasons:
            block(
                reason,
                "Confirm publication or merge, triage existing feedback and refresh delivery evidence in independent review",
            )
    result["eligible"] = not result["reasons"]
    return result


def finish(
    config: ProjectConfig, github: GitHubAdapter, clock: Clock, local_only: bool, reference: str
) -> dict[str, Any]:
    paths = config.paths
    if not (paths.current / "CHANGE.md").is_file():
        raise ValueError("No current managed change. Run finish --check")
    source = _source(config)
    if not reference or resolve_brief_path(config, reference).absolute() != source.absolute():
        raise ValueError(f"Expected active brief {source.stem}. Run finish --check")
    # Keep the watch settlement window outside the mutation locks.
    result = assess(config, github, clock, local_only)
    if not result["eligible"]:
        raise ValueError(". ".join(result["reasons"] + result["next_actions"]))
    # Lock a stable parent even when current/ moves. Serialize against review receipt and gate writers too.
    with (
        workflow_lock(config, "execution"),
        gate_record_lock(paths.current),
        gate_record_lock(receipt_path(config)),
        gate_record_lock(paths.gate_dir / "implementation-review.json"),
    ):
        # Refresh the provider evidence without repeating the quiet window. Check local
        # sign-off last so edits during either provider read also invalidate closure.
        if not local_only:
            reasons = verify_delivery(config, github, clock, result["delivery"], recheck=True)
            if reasons:
                raise ValueError(". ".join([*reasons, "Retry finish --check"]))
        if (
            _source(config) != source
            or resolve_brief_path(config, reference).absolute() != source.absolute()
            or not _brief_ready(config, source)
        ):
            raise ValueError("Brief changed during finish. Retry finish --check")
        if _signoff(config)["attempt"] != result["review_attempt"]:
            raise ValueError("Review changed during finish. Retry finish --check")
        brief = read_brief(source)
        brief.frontmatter.update(status="done", finished_at=timestamp())
        content = format_brief(brief.frontmatter, brief.body).encode()
        if paths.external:
            _close_external(config, source, content)
            result.update(execution=str(paths.current), canonical=str(source), remaining_changes=[])
        else:
            archive = paths.done / brief.id
            _archive(config, source, archive, content)
            result.update(archive=str(archive), remaining_changes=[str(archive), str(source)])
        return {**result, "closed": True, "git_action": "not_mutated"}


def _close_external(config: ProjectConfig, source: Path, content: bytes) -> None:
    paths = config.paths
    assert paths.binding
    execution = paths.current / "execution.json"
    check_write_paths(paths, source, execution, paths.binding)
    original, attempt = source.read_bytes(), execution.read_bytes()
    record = read_json(execution)
    now = timestamp()
    record.update(status="completed", finished_at=now, updated_at=now)
    try:
        write_json(execution, record)
        write_bytes_atomic(source, content)
        paths.binding.unlink()
    except OSError as exc:
        try:
            if source.read_bytes() == content:
                write_bytes_atomic(source, original)
            if read_json(execution) == record:
                write_bytes_atomic(execution, attempt)
        except OSError as rollback:
            raise RuntimeError(
                f"Partial closure of {source} and {execution}. Inspect binding before retry: {rollback}"
            ) from exc
        raise RuntimeError(f"Closure rolled back. Correct error and retry finish: {exc}") from exc


def _archive(config: ProjectConfig, source: Path, archive: Path, content: bytes) -> None:
    paths = config.paths
    backup = paths.current.with_name(f".finishing-{uuid4().hex}")
    archive.mkdir(parents=True, exist_ok=False)
    try:
        target = archive / "CHANGE.md"
        target.write_bytes(content)
        _write_summary(config, archive, read_brief(target))
        shutil.copy2(receipt_path(config), archive / "completion.json")
        documentation = paths.current / "documentation-pass.json"
        if documentation.is_file():
            shutil.copy2(documentation, archive / documentation.name)
        _archive_optional_files(config, archive)
        paths.current.rename(backup)
        paths.current.mkdir()
        source.unlink()
    except OSError as exc:
        if backup.exists():
            if paths.current.exists():
                paths.current.rmdir()
            backup.rename(paths.current)
        if (archive / "WORKBOOK.md").exists():
            (archive / "WORKBOOK.md").rename(paths.current / "WORKBOOK.md")
        shutil.rmtree(archive)
        raise RuntimeError(f"Archive rolled back. Correct error and retry finish: {exc}") from exc
    try:
        shutil.rmtree(backup)
    except OSError as exc:
        raise RuntimeError(f"Closed at {archive}. Inspect leftover {backup} before proceeding: {exc}") from exc
