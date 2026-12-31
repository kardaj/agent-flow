"""Independent assessments and the per-brief evidence consumed by mark-clean."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from subprocess import CalledProcessError
from typing import Any
from uuid import uuid4

from jinja2 import TemplateError

from agent_flow.adapters.agent_cli import AgentCliInvocation, ReviewCancellation
from agent_flow.adapters.structured_review import StructuredReviewAdapter, StructuredReviewResult
from agent_flow.config_evidence import context_record
from agent_flow.gate_records import gate_record_lock, parse_gate_record, versioned_record, write_gate_record
from agent_flow.models import ProjectConfig
from agent_flow.review_schema import TEXT, enum_schema, object_schema, validate_report_schema
from agent_flow.storage import check_write_paths
from agent_flow.workflow import _brief_digest, _gate_record_path, _workspace_members_hash, render_prompt
from agent_flow.workspace_review import _assignment_pool

Row = dict[str, Any]
ROLES = ("General", "Feasibility")
VERDICTS = ("ready", "needs clarification", "conflicted")
SCHEMA = object_schema(readiness=enum_schema(*VERDICTS), report=TEXT)


def snapshot(config: ProjectConfig, target: Path) -> Row:
    data = {"target_hash": _brief_digest(config, target), **context_record(config)}
    if config.workspace:
        data["workspace_members_hash"] = _workspace_members_hash(config)
    if not config.paths.external:
        from agent_flow.workflow import hash_file

        data["brief_config"] = hash_file(config.paths.config)
    return data


def approved_pair(record: Row) -> bool:
    if not isinstance(record, dict) or record.get("gate") != "brief-review" or not record.get("attempt"):
        return False
    pair = record.get("assessments")
    if not isinstance(pair, dict) or set(pair) != set(ROLES):
        return False
    ids = set()
    for role in ROLES:
        item = pair[role]
        if not isinstance(item, dict) or item.get("readiness") != "ready":
            return False
        reviewer = item.get("session_id")
        if not isinstance(reviewer, str) or not reviewer.strip():
            return False
        ids.add(reviewer)
    approval = record.get("review_agent_id")
    return len(ids) == 2 and isinstance(approval, str) and bool(approval.strip()) and approval not in ids


def record_path(config: ProjectConfig, target: Path) -> Path | None:
    # Ordinary Markdown targets can be inspected but have no managed gate.
    if target.parent != config.paths.briefs and target != config.paths.current / "CHANGE.md":
        return None
    path = _gate_record_path(config, "brief-review", target)
    check_write_paths(config.paths, path)
    return path


def advance(config: ProjectConfig, path: Path, attempt: str, expected: str, update: Row) -> None:
    with gate_record_lock(path):
        current = parse_gate_record(path.read_bytes())
        if current.get("attempt") != attempt or current.get("readiness") != expected:
            raise ValueError("Brief review superseded. Repeat review brief.")
        payload = versioned_record({**current, **update}, stealth=config.paths.external)
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def mark(config: ProjectConfig, target: Path, path: Path, record: Row) -> Path:
    error = "Run agent review brief --target <brief> and use the combined ready review ID."
    if not path.is_file():
        raise ValueError(error)
    pending = parse_gate_record(path.read_bytes())
    if (
        not approved_pair(pending)
        or pending.get("readiness") != "awaiting_mark"
        or record["readiness"] != "ready"
        or pending.get("review_agent_id") != record["review_agent_id"]
        or pending.get("target") != str(target.resolve())
        or pending.get("inputs") != snapshot(config, target)
    ):
        raise ValueError(error)
    advance(config, path, pending["attempt"], "awaiting_mark", {**record, **pending["inputs"]})
    return path


def _assessment(job: AgentCliInvocation, result: StructuredReviewResult) -> Row:
    if result.returncode:
        raise CalledProcessError(result.returncode, job.command)
    if result.error or result.log_error:
        raise ValueError(result.error or result.log_error)
    validate_report_schema(result.report, SCHEMA, label=job.mode)
    if not isinstance(result.session_id, str) or not result.session_id.strip() or not result.report["report"].strip():
        raise ValueError("Missing reviewer identity or report")
    return dict(result.report, session_id=result.session_id.strip())


def _collect(
    job: Callable[[str, str], AgentCliInvocation],
    adapter: StructuredReviewAdapter,
    write: Callable[[str, bytes], None],
    emit: Callable[[str], None],
    prompts: tuple[str, str],
    cancellation: ReviewCancellation,
) -> dict[str, Row]:
    reports: dict[str, Row] = {}
    errors = []
    failure = None
    with _assignment_pool(cancellation) as pool:
        jobs = {role: job(role, prompt) for role, prompt in zip(ROLES, prompts, strict=True)}
        tasks = {role: pool.submit(adapter.review, invocation, SCHEMA) for role, invocation in jobs.items()}
        for role, task in tasks.items():
            result = None
            try:
                result = task.result()
                reports[role] = row = _assessment(jobs[role], result)
                message = f"## {role} ({row['session_id']}) — {row['readiness']}\n{row['report']}"
            except Exception as exc:
                if isinstance(exc, CalledProcessError):
                    failure = failure or exc
                message = f"{role} review failed: {exc}"
                errors.append(message)
                if result and isinstance(result.report, dict):
                    findings = result.report.get("report")
                    if isinstance(findings, str) and findings.strip():
                        message += f"\nAvailable findings from failed assessment:\n{findings}"
            write(role, ("\n" + message + "\n").encode())
            emit(message)
    if failure:
        raise failure
    if errors:
        raise ValueError("\n".join(errors))
    if len({r["session_id"] for r in reports.values()}) != len(ROLES):
        raise ValueError("General and Feasibility reviews require distinct sessions")
    return reports


def _prompts(
    managed: bool,
    config: ProjectConfig,
    target: Path,
    invocation: AgentCliInvocation,
    write: Callable[[str, bytes], None],
) -> tuple[str, str]:
    objective = target.read_text()

    def render(role: str) -> str:
        try:
            return (
                render_prompt(
                    config,
                    "review-brief",
                    review_provider=invocation.adapter,
                    objective=objective,
                    feasibility=role == "Feasibility",
                    ad_hoc=not managed,
                ).rstrip()
                + invocation.prompt
            )
        except (TemplateError, OSError, RuntimeError, ValueError) as exc:
            message = f"{role} review prompt unavailable: {exc}"
            write(role, message.encode())
            raise ValueError(message) from exc

    return render("General"), render("Feasibility")


def run(
    config: ProjectConfig,
    target: Path,
    invocation: AgentCliInvocation,
    path: Path | None,
    adapter: StructuredReviewAdapter,
    transcript: Callable[..., Any],
    reload: Callable[[], ProjectConfig],
    emit: Callable[[str], None],
) -> None:
    before = snapshot(config, target)
    attempt = uuid4().hex
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_gate_record(
            path,
            {
                "gate": "brief-review",
                "attempt": attempt,
                "target": str(target.resolve()),
                "inputs": before,
                "readiness": "pending",
            },
            stealth=config.paths.external,
        )
    cancellation = ReviewCancellation()

    with transcript(invocation.output_path, [], list(ROLES)) as write:

        def job(role: str, prompt: str) -> AgentCliInvocation:
            return replace(
                invocation,
                mode=role,
                output_path=None,
                timeout_seconds=3600,
                cancellation=cancellation,
                on_output=lambda chunk: write(role, chunk),
                prompt=prompt
                + "\nReturn only the structured assessment. Put findings, reasons and necessary clarification questions in report. Supply readiness separately.",
            )

        reports = _collect(
            job, adapter, write, emit, _prompts(path is not None, config, target, invocation, write), cancellation
        )
        verdict = max((r["readiness"] for r in reports.values()), key=VERDICTS.index)
        if snapshot(reload(), target) != before:
            write("Combined", b"Stale brief review inputs. Repeat review brief.\n")
            raise ValueError("Stale brief review inputs. Repeat review brief.")
        write("Combined", f"Readiness: {verdict}\n".encode())
    if verdict == "ready" and path:
        approval = uuid4().hex
        pair = {role: {"session_id": r["session_id"], "readiness": r["readiness"]} for role, r in reports.items()}
        advance(
            config,
            path,
            attempt,
            "pending",
            {"assessments": pair, "review_agent_id": approval, "readiness": "awaiting_mark"},
        )
        emit(f"Review agent ID: {approval}")
    emit(f"## Readiness\n{verdict}")
