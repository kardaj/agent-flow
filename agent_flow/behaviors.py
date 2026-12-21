"""Independent reviews of an in-place behavior reference."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from agent_flow.adapters.agent_cli import AgentCliCommandNotFoundError, AgentCliInvocation, resolve_executable
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.behavior_audits import inventory_documents, verify_reference
from agent_flow.behavior_discovery import DECISIONS, check_decisions, discover, plan_discovery
from agent_flow.doc_refs import Snapshot, validate_docs
from agent_flow.models import ProjectPaths
from agent_flow.review_schema import TEXT, TEXTS, array_schema, enum_schema, object_schema, validate_report_schema
from agent_flow.storage import check_write_paths, local_lock, read_json, write_json
from agent_flow.templates import Renderer, render_template

MAX_FOLLOW_UPS = 4
MAX_AUDIT_REPAIRS = 5
MAX_STALLED_REPAIRS = 2
LENSES = {"domain": "D", "behavior": "B"}


def reviewer_prompts(*, render: Renderer = render_template) -> dict[str, str]:
    return {
        lens: render("prompts/review-behaviors.md.j2", {"lens": lens, "prefix": prefix})
        for lens, prefix in LENSES.items()
    }


INDEX = "docs/behaviors/README.md"
MODEL_SCHEMA = array_schema(
    object_schema(domain=TEXT, kind=TEXT, rule=TEXT, scenario=TEXT, change=TEXT, evidence=TEXT, home=TEXT)
)


def _review_schema(prior_findings: list[dict[str, str]]) -> dict[str, Any]:
    recheck_id = enum_schema(*(row["id"] for row in prior_findings)) if prior_findings else TEXT
    return object_schema(
        verdict=enum_schema("PASS", "REVISE", "NEEDS DECISION"),
        coverage=array_schema(object_schema(path=TEXT, question=TEXT, assessment=TEXT)),
        reader_priorities=TEXT,
        findings=array_schema(
            object_schema(
                id=TEXT, paths=TEXTS, situation=TEXT, prediction=TEXT, consequence=TEXT, evidence=TEXT, fix=TEXT
            )
        ),
        recheck=array_schema(object_schema(id=recheck_id, status=enum_schema("resolved", "open"), reason=TEXT)),
    )


def record_directory(paths: ProjectPaths) -> Path:
    directory = (paths.binding.parent if paths.binding is not None else paths.current) / "behavior-reviews"
    check_write_paths(paths, directory)
    return directory


def _read_draft(root: Path) -> dict[str, str]:
    index = root / INDEX
    topics = index.parent
    for path in (index, topics):
        if not path.resolve().is_relative_to(root):
            raise ValueError(f"behavior reference path is outside the checkout: {path}")
    documents = {}
    for path in [index, *sorted(p for p in topics.rglob("*.md") if p != index)]:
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
    result = _reference_check(paths, base or record.get("reference_base"))
    record = dict(record)
    record["state"] = "ready" if result["ok"] else "references_blocked"
    if result["findings"]:
        record["reference_check"] = result
    else:
        record.pop("reference_check", None)
    return record


def _reference_check(paths: ProjectPaths, base: str | None) -> dict[str, Any]:
    result = validate_docs(paths, base)
    for finding in result["findings"]:
        source = finding["source"]
        if not finding["introduced"] and not source.startswith("docs/behaviors/"):
            finding["blocking"] = False
    result["ok"] = not any(row["blocking"] for row in result["findings"])
    return result


def review_status(paths: ProjectPaths, base: str | None = None) -> dict[str, Any]:
    latest = record_directory(paths) / "latest.json"
    if not latest.is_file():
        return {"state": "unreviewed", "record_directory": str(latest.parent)}
    record = read_json(latest)
    if _current_fingerprint(paths.root) != record["fingerprint"] or set(record.get("reviews", {})) != set(LENSES):
        record["state"] = "stale"
    return _check_references(paths, record, base)


def _validated_id(review_id: str) -> str:
    if re.fullmatch(r"[0-9a-f]{32}", review_id) is None:
        raise ValueError("expected a behavior review ID from this checkout")
    return review_id


def _previous_review(directory: Path, review_id: str) -> dict[str, Any]:
    return read_json(directory / f"{_validated_id(review_id)}.json")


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


def _validate_models(section: str, documents: dict[str, str]) -> None:
    block = re.fullmatch(r"```json[ \t]*\n(.*?)\n```", section.strip(), re.S)
    if not block:
        raise ValueError("expected a fenced JSON array under ## Behavior models")
    try:
        models = json.loads(block[1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid Behavior models JSON: {exc}") from exc
    validate_report_schema(models, MODEL_SCHEMA, label="Behavior models")
    if not models:
        raise ValueError("Behavior models must include at least one model")
    draft = Snapshot(documents, documents.__getitem__, "agent-flow.config")
    for i, model in enumerate(models, 1):
        for field, value in model.items():
            if not value.strip():
                raise ValueError(f"behavior model {i}: {field} must be nonblank")
        page, _, heading = model["home"].partition("#")
        if page not in documents or not heading or heading not in draft.page(page).anchors:
            raise ValueError(f"behavior model {i}: expected a reference page and heading, got {model['home']}")


def _source_report(path: Path, documents: dict[str, str], *, follow_up: bool) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    header, _, body = text.lstrip().partition("\n")
    if header.strip() != "# Source check: VERIFIED":
        raise ValueError("expected a verified author report")
    sections = re.split(r"^##[ \t]+(.+?)[ \t]*$", body, flags=re.M)
    content = dict(zip(sections[1::2], sections[2::2], strict=True))
    for heading in (
        "Domain model",
        "Source coverage",
        "Domain audits",
        "Documentation migration",
        "Migration verification",
    ):
        if not content.get(heading, "").strip():
            raise ValueError(f"expected a nonempty {heading} section in the author report")
    _validate_models(content.get("Behavior models", ""), documents)
    response = content.get("Reader-facing response", "").strip()
    if follow_up and (not response or sections.index("Reader-facing response") > sections.index("Source coverage")):
        raise ValueError("a follow-up requires a Reader-facing response before Source coverage")
    return text, response


def _validate_assessments(report: dict[str, Any]) -> None:
    for row in report["coverage"]:
        for field in ("question", "assessment"):
            if not row[field].strip():
                raise ValueError(f"{row['path']}: behavior review {field} must be nonblank")
    if not report["reader_priorities"].strip():
        raise ValueError("behavior review reader_priorities must be nonblank")
    if any(not row["reason"].strip() for row in report["recheck"]):
        raise ValueError("each behavior recheck reason must be nonblank")


def _validate_report(report: Any, documents: dict[str, str], prior_findings: list[dict[str, str]]) -> None:
    validate_report_schema(report, _review_schema(prior_findings), label="behavior review")
    if sorted(row["path"] for row in report["coverage"]) != sorted(documents):
        raise ValueError("the behavior review must cover every supplied page exactly once")
    _validate_assessments(report)
    findings = report["findings"]
    ids = [row["id"] for row in findings]
    if any(not row["paths"] or not set(row["paths"]).issubset(documents) for row in findings):
        raise ValueError("each behavior finding must identify the affected supplied pages")
    if len(ids) != len(set(ids)) or any(
        not value.strip() for row in findings for key, value in row.items() if key != "paths"
    ):
        raise ValueError("behavior findings must have distinct IDs and complete evidence")
    recheck = report["recheck"]
    if sorted(row["id"] for row in recheck) != sorted(row["id"] for row in prior_findings):
        raise ValueError(
            f"expected one recheck per open finding {[row['id'] for row in prior_findings]}, got {[row['id'] for row in recheck]}"
        )
    if any((row["status"] == "open") != (row["id"] in ids) for row in recheck):
        raise ValueError("current findings must match the recheck's open findings")
    can_pass = not findings
    if can_pass != (report["verdict"] == "PASS"):
        raise ValueError("only a behavior review without blocking findings can pass")


def _follow_up_pages(
    documents: dict[str, str], hashes: dict[str, str], prior: dict[str, Any], findings: list[dict[str, Any]]
) -> dict[str, str]:
    """Recheck changed and implicated domains. Structural changes need a complete read."""
    previous = prior.get("page_hashes", {})
    if (
        previous.keys() != hashes.keys()
        or previous.get(INDEX) != hashes[INDEX]
        or any(not f.get("paths") for f in findings)
    ):
        return documents
    affected = {path for finding in findings for path in finding["paths"]}
    affected.update(path for path in hashes if hashes[path] != previous[path])
    return {path: text for path, text in documents.items() if path == INDEX or path in affected}


def _review_lens(
    lens: str,
    invocation: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    documents: dict[str, str],
    hashes: dict[str, str],
    prior: dict[str, Any],
    answers: dict[str, str],
    blind: bool,
) -> dict[str, Any]:
    previous = prior.get("reviews", {}).get(lens)
    findings = previous["report"]["findings"] if previous else []
    inputs: dict[str, Any] = {}
    if previous:
        if (blind and not previous["needs_confirmation"]) or (
            not blind and not findings and prior["page_hashes"] == hashes
        ):
            return {**previous, "carried_from": prior["id"]}
        if not blind:
            documents = _follow_up_pages(documents, hashes, prior, findings)
            if findings:
                inputs["follow_up"] = {
                    "previous_review": {"findings": findings},
                    "author_response": "\n".join(answers[row["id"]] for row in findings),
                }
            else:
                inputs["regression_only"] = True
    inputs["documents"] = documents
    with TemporaryDirectory(prefix=f"agent-flow-behavior-{lens}-") as workspace:
        result = adapter.review(
            replace(invocation, cwd=Path(workspace), prompt=invocation.prompt + "\n\n" + json.dumps(inputs)),
            _review_schema(findings),
        )
    if result.returncode or result.error or result.log_error:
        raise RuntimeError(result.error or result.log_error or f"reviewer exited with status {result.returncode}")
    report = result.report
    _validate_report(report, documents, findings)
    if any(not re.fullmatch(LENSES[lens] + r"[0-9]+", row["id"]) for row in report["findings"]):
        raise ValueError(f"{lens} finding IDs must start with {LENSES[lens]}")
    return {
        "report": report,
        "reviewed_paths": list(documents),
        "reviewer_session": result.session_id,
        "usage": result.usage,
        "needs_confirmation": not blind
        and not prior.get("blind_done")
        and bool((previous and previous["needs_confirmation"]) or report["findings"]),
    }


def _review_answers(prior: dict[str, Any], response: str) -> dict[str, str]:
    answers = {
        line.partition(":")[0].strip(): line.strip() for line in response.splitlines() if line.partition(":")[2].strip()
    }
    missing = [row["id"] for row in prior.get("report", {}).get("findings", []) if row["id"] not in answers]
    if missing:
        raise ValueError(f"expected a reader-facing response line for each of {missing}")
    return answers


def _parallel_reviews(
    root: Path,
    invocations: dict[str, AgentCliInvocation],
    adapter: StructuredReviewAdapter,
    documents: dict[str, str],
    hashes: dict[str, str],
    prior: dict[str, Any],
    response: str,
    blind: bool,
) -> dict[str, dict[str, Any]]:
    if prior and set(prior.get("reviews", {})) != set(LENSES):
        raise ValueError("single-reviewer record requires a new initial review")
    answers = _review_answers(prior, response)
    with ThreadPoolExecutor(max_workers=len(LENSES)) as pool:
        runs = {}
        for lens in LENSES:
            invocation = invocations[lens]
            command = resolve_executable(invocation.command, root)
            if command is None:
                raise AgentCliCommandNotFoundError(invocation.command)
            runs[lens] = pool.submit(
                _review_lens,
                lens,
                replace(invocation, command=command),
                adapter,
                documents,
                hashes,
                prior,
                answers,
                blind,
            )
        return {lens: run.result() for lens, run in runs.items()}


def _reader_verdict(report: dict[str, Any]) -> str:
    if report["verdict"] == "NEEDS DECISION" and not any(row["status"] == "open" for row in report["recheck"]):
        return "REVISE"
    return str(report["verdict"])


def _unconfirmed_question(record: dict[str, Any]) -> bool:
    """Return older reader-only stops to the author without rewriting the review."""
    return (
        record.get("state") == "needs_decision"
        and record.get("kind") in {"initial", "blind"}
        and record.get("follow_ups", 0) < MAX_FOLLOW_UPS
        and bool(record["report"]["findings"])
    )


def review_behaviors(
    paths: ProjectPaths,
    invocations: dict[str, AgentCliInvocation],
    adapter: StructuredReviewAdapter,
    *,
    author_report: Path | None,
    follow_up: str | None,
    blind_after: str | None,
    base: str | None = None,
    run_step: str | None = None,
) -> dict[str, Any]:
    directory = record_directory(paths)
    latest = directory / "latest.json"
    lock = directory / "review.lock"
    check_write_paths(paths, latest, lock)
    with local_lock(lock):
        if run_step:
            step_path = directory / f"{_validated_id(run_step)}.json"
            if step_path.exists():
                recovered = read_json(step_path)
                write_json(latest, recovered)
                return review_status(paths, base)
        documents = _read_draft(paths.root)
        fingerprint = _fingerprint(documents)
        hashes = {path: hashlib.sha256(text.encode()).hexdigest() for path, text in documents.items()}
        prior: dict[str, Any] = {}
        response = ""
        follow_ups = 0
        blind_done = False
        if blind_after:
            prior = _previous_review(directory, blind_after)
            if prior["state"] != "needs_blind_review" or prior["fingerprint"] != fingerprint:
                raise ValueError("blind confirmation requires a passing follow-up for the current draft")
            if saved := _saved_blind_review(latest, blind_after):
                return _check_references(paths, saved, base)
            base = base or prior.get("reference_base")
            source_report = prior["source_report"]
            follow_ups = prior.get("follow_ups", 1)
            blind_done = True
        else:
            if author_report is None:
                raise ValueError("supply --author-report for an initial or follow-up review")
            source_report, response = _source_report(author_report, documents, follow_up=follow_up is not None)
            if follow_up:
                prior = _previous_review(directory, follow_up)
                base = base or prior.get("reference_base")
                if prior["state"] != "revise" and not _unconfirmed_question(prior):
                    raise ValueError("follow-up requires a review with blocking findings")
                follow_ups = prior.get("follow_ups", 0) + 1
                blind_done = prior.get("blind_done", prior["kind"] == "blind")
        reviews = _parallel_reviews(
            paths.root, invocations, adapter, documents, hashes, prior, response, bool(blind_after)
        )
        reports = [review["report"] for review in reviews.values()]
        verdicts = {_reader_verdict(item) for item in reports}
        verdict = next(v for v in ("NEEDS DECISION", "REVISE", "PASS") if v in verdicts)
        report = {
            "verdict": verdict,
            "findings": [row for item in reports for row in item["findings"]],
        }
        states = {
            "PASS": "needs_blind_review" if follow_up and not blind_done else "ready",
            "REVISE": "review_limit" if follow_ups >= MAX_FOLLOW_UPS else "revise",
            "NEEDS DECISION": "needs_decision",
        }
        state = states[verdict]
        if _current_fingerprint(paths.root) != fingerprint:
            state = "stale"
        review_id = run_step or uuid4().hex
        record_path = directory / f"{review_id}.json"
        record: dict[str, Any] = {
            "schema_version": 3,
            "id": review_id,
            "state": state,
            "kind": "follow-up" if follow_up else "blind" if blind_after else "initial",
            "previous": follow_up or blind_after,
            "fingerprint": fingerprint,
            "paths": list(documents),
            "reviewed_paths": sorted(
                {
                    path
                    for review in reviews.values()
                    if "carried_from" not in review
                    for path in review["reviewed_paths"]
                }
            ),
            "page_hashes": hashes,
            "follow_ups": follow_ups,
            "blind_done": blind_done,
            "reviews": reviews,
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


AUTHOR_SCHEMA = object_schema(state=enum_schema("submitted", "needs_decision", "blocked"), summary=TEXT)


def _author_step(
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    previous: dict[str, Any],
    feedback: str,
    report_path: Path | None,
    *,
    consolidating: bool,
) -> dict[str, Any]:
    prompt = author.prompt
    if report_path:
        prompt += f"\nReport path: {report_path}\n"
    if previous:
        prompt += f"Read the previous review and source_report from {previous['record_path']}.\n"
    if feedback:
        prompt += f"Repair the previous submission in place. Validation feedback follows.\n{feedback}\n"
    schema = object_schema(**AUTHOR_SCHEMA["properties"], decisions=DECISIONS) if consolidating else AUTHOR_SCHEMA
    result = adapter.review(replace(author, prompt=prompt), schema)
    if result.returncode or result.error or result.log_error:
        raise RuntimeError(f"Author failed: {result.error or result.log_error or result.returncode}")
    validate_report_schema(result.report, schema, label="behavior author")
    return {**result.report, "usage": result.usage, "session": result.session_id}


def _partition_turn(
    paths: ProjectPaths,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    run: dict[str, Any],
    checkpoint: Path,
    progress: Callable[[str], None],
) -> dict[str, Any] | None:
    audit = run["discovery"]
    index = len(audit["completed"])
    part = audit["partitions"][index]
    rules = {key: audit["rules"][key] for key in part["ids"]}
    if "baseline" not in part:
        if _current_fingerprint(paths.root) != run["fingerprint"]:
            raise ValueError("behavior draft changed between consolidation batches; start a new run")
        part["baseline"] = run["fingerprint"]
        write_json(checkpoint, run)
    else:
        progress(f"Resuming consolidation batch {index + 1}")
    prompt = render_template(
        "prompts/consolidate-behaviors.md.j2",
        {
            "batch": index + 1,
            "rules": rules,
            "domain": part["domain"],
            "request": run["request"],
        },
    )
    progress(f"Consolidating {part['domain']} batch {index + 1}/{len(audit['partitions'])} ({len(rules)} scenarios)")
    for attempt in range(2):
        result = _author_step(
            replace(author, prompt=prompt), adapter, {}, part.get("feedback", ""), None, consolidating=True
        )
        if result["state"] != "submitted":
            progress(result["summary"])
            return {**run, "state": result["state"], "record": {}}
        try:
            docs = _read_draft(paths.root)
            fingerprint = _fingerprint(docs)
            check_decisions({"rules": rules, "fingerprint": part["baseline"]}, result["decisions"], docs, fingerprint)
            break
        except (FileNotFoundError, ValueError) as exc:
            part["feedback"] = str(exc)
            write_json(checkpoint, run)
            if attempt:
                raise
            progress(f"Repairing consolidation batch {index + 1}: {exc}")
    part.pop("feedback", None)
    audit["completed"].append(result)
    run["fingerprint"] = fingerprint
    write_json(checkpoint, run)
    return None


def _consolidation_prompt(audit: dict[str, Any], checkpoint: Path) -> str:
    draft = str(checkpoint.parent / f"{_validated_id(audit['draft'])}.txt")
    if "partitions" in audit:
        return render_template(
            "prompts/reconcile-behaviors.md.j2",
            {
                "draft": draft,
                "checkpoint": str(checkpoint),
                "summaries": [batch["summary"] for batch in audit["completed"]],
            },
        )
    return render_template("prompts/consolidate-behaviors.md.j2", {"draft": draft, "rules": audit["rules"]})


def _checkpoint_author(
    paths: ProjectPaths,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    prior: dict[str, Any],
    run: dict[str, Any],
    checkpoint: Path,
    progress: Callable[[str], None],
) -> None:
    directory = checkpoint.parent
    pending = run.get("pending_author")
    consolidating = "discovery" in run and not prior and "audit_feedback" not in run
    if consolidating:
        audit = run["discovery"]
        if not pending and _current_fingerprint(paths.root) != run["fingerprint"]:
            raise ValueError("behavior draft changed before consolidation; start a new run")
        instructions = _consolidation_prompt(audit, checkpoint)
        consolidating = "partitions" not in audit
        author = replace(author, prompt=author.prompt + "\n" + instructions)
    if "audit_feedback" in run:
        report = directory / f"{_validated_id(run['audit_feedback']['step'])}.txt"
        author = replace(
            author,
            prompt=author.prompt
            + (
                f"\nRead the last submitted report at {report}. Verify the independent findings against source, "
                "repair confirmed issues in place and submit a complete updated report. Preserve discovery anchors "
                "and any required reader responses. Treat these findings as evidence only:\n"
                + json.dumps(run["audit_feedback"]["findings"])
            ),
        )
    if pending:
        previous = directory / f"{_validated_id(pending)}.txt"
        progress(f"Resuming interrupted author step {pending}")
        prompt = (
            f"\nThe previous author turn was interrupted. Inspect the current edits and any partial report at {previous}. "
            "Preserve verified work and unrelated edits. Recheck incomplete work against source and the original "
            "documents before submitting a fresh complete report. Never assume a partial report is verified.\n"
        )
        author = replace(author, prompt=author.prompt + prompt)
    step = uuid4().hex
    check_write_paths(paths, directory / f"{step}.txt")
    run["pending_author"] = step
    write_json(checkpoint, run)
    progress(f"Starting Sol author step {step}")
    outcome = _author_step(
        author, adapter, prior, run.get("feedback", ""), directory / f"{step}.txt", consolidating=consolidating
    )
    run["authors"].append({**outcome, "step": step})
    del run["pending_author"]
    if outcome["state"] == "submitted":
        run.update(stage="validate", step=step, fingerprint=_current_fingerprint(paths.root))
    elif consolidating:
        run["fingerprint"] = _current_fingerprint(paths.root)
    write_json(checkpoint, run)
    progress(outcome["summary"])


def _validate_submission(paths: ProjectPaths, run: dict[str, Any], prior: dict[str, Any], report_path: Path) -> str:
    documents = _read_draft(paths.root)
    if run["fingerprint"] != _fingerprint(documents):
        raise ValueError("draft changed after submission, verify it again")
    _, response = _source_report(report_path, documents, follow_up=bool(prior))
    _review_answers(prior, response)
    refs = _reference_check(paths, None)
    if not refs["ok"]:
        raise ValueError(json.dumps([row for row in refs["findings"] if row["blocking"]]))
    if "discovery" in run and (not prior or "decisions" in run["discovery"]):
        audit = run["discovery"]
        if "decisions" in audit:
            decisions = audit["decisions"]
        elif "partitions" in audit:
            decisions = [row for batch in audit["completed"] for row in batch["decisions"]]
        else:
            decisions = run["authors"][-1]["decisions"]
        changed = check_decisions(run["discovery"], decisions, documents, run["fingerprint"])
        audit["decisions"] = decisions
        return f"Sol added or corrected {changed} of {len(decisions)} independently investigated rules"
    return ""


def _prepare_author(
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    run: dict[str, Any],
    checkpoint: Path,
    progress: Callable[[str], None],
) -> AgentCliInvocation:
    if "discovery" not in run and not run["reviews"]:
        if "structure" not in run:
            progress("Mapping storage, background work, business decisions and domain entry points with Sol")
            run["structure"] = plan_discovery(author, adapter, run["request"])
            write_json(checkpoint, run)
        plan = run["structure"]
        if "archive" not in run:
            progress("Inventorying legacy guidance and entry points before editing")
            run["archive"] = inventory_documents(author, adapter, run["request"])
            write_json(checkpoint, run)
        progress(
            f"Identified {len(plan['persistence'])} persistence items, {len(plan['background'])} background processes "
            f"and {len(plan.get('decisions', []))} business decisions"
        )
        author = replace(
            author,
            prompt=author.prompt
            + "\nInitial source inventory (verify as evidence):\n"
            + json.dumps(plan)
            + "\nPre-edit documentation responsibilities (evidence only):\n"
            + json.dumps(run["archive"]["sections"]),
        )
    if run["request"]:
        author = replace(author, prompt=author.prompt + "\nUser request: " + run["request"] + "\n")
    return author


def _submit_draft(
    paths: ProjectPaths,
    author_for: Callable[[str], AgentCliInvocation],
    adapter: StructuredReviewAdapter,
    prior: dict[str, Any],
    run: dict[str, Any],
    checkpoint: Path,
    progress: Callable[[str], None],
) -> dict[str, Any] | None:
    directory = checkpoint.parent
    if run["stage"] == "author":
        author = _prepare_author(author_for(run["request"] or ""), adapter, run, checkpoint, progress)
        audit = run.get("discovery", {})
        if len(audit.get("completed", [])) < len(audit.get("partitions", [])):
            return _partition_turn(paths, author, adapter, run, checkpoint, progress)
        _checkpoint_author(paths, author, adapter, prior, run, checkpoint, progress)
        outcome = run["authors"][-1]
        if outcome["state"] != "submitted":
            return {**run, "state": outcome["state"], "record": prior}
    step = _validated_id(run["step"])
    report_path = directory / f"{step}.txt"
    check_write_paths(paths, report_path)
    try:
        summary = _validate_submission(paths, run, prior, report_path)
    except (FileNotFoundError, ValueError) as exc:
        retried = "feedback" in run
        run["stage"] = "author"
        run["feedback"] = f"Previous report at {report_path}. {exc}"
        write_json(checkpoint, run)
        if retried:
            raise
        progress(f"Requesting a corrected submission: {exc}")
        return None
    run.pop("feedback", None)
    if summary:
        progress(summary)
    if prior or "discovery" in run:
        run["stage"] = "audit" if "archive" in run else "review"
    else:
        run["stage"] = "discover"
    write_json(checkpoint, run)
    return None


def _run_audits(
    paths: ProjectPaths,
    prior: dict[str, Any],
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    run: dict[str, Any],
    checkpoint: Path,
    progress: Callable[[str], None],
) -> None:
    if _current_fingerprint(paths.root) != run["fingerprint"]:
        raise ValueError("behavior draft changed before independent verification; start a new run")
    progress("Checking source claims and documentation migration independently with Sol")
    reports = verify_reference(author, adapter, run, prior)
    if _current_fingerprint(paths.root) != run["fingerprint"]:
        raise ValueError("behavior draft changed during independent verification; start a new run")
    run.setdefault("audits", {})[run["step"]] = reports
    for lens, report in reports.items():
        for advisory in report["advisories"]:
            progress(f"Audit advisory ({lens}): {advisory}")
    findings = [item for report in reports.values() for item in report["findings"]]
    if findings:
        count = len(findings)
        progress(f"Independent verification found {count} {'issue' if count == 1 else 'issues'}")
        previous = run.get("audit_feedback", {})
        repairs = previous.get("repairs", 0)
        best = previous.get("best", len(previous.get("findings", [])))
        stalled = previous.get("stalled", 0) + 1 if previous and count >= best else 0
        feedback = {"step": run["step"], "findings": findings}
        run["audit_feedback"] = feedback
        run["stage"] = "author"
        if repairs >= MAX_AUDIT_REPAIRS or stalled >= MAX_STALLED_REPAIRS:
            reason = f"{repairs} repairs" if repairs >= MAX_AUDIT_REPAIRS else f"{stalled} repairs without a new low"
            feedback["stop_reason"] = reason
            write_json(checkpoint, run)
            raise ValueError(f"Independent verification still blocked after {reason}: {json.dumps(findings)}")
        feedback.update(repairs=repairs + 1, best=best if stalled else count, stalled=stalled)
        progress(f"Starting audit repair {repairs + 1}/{MAX_AUDIT_REPAIRS} ({stalled} stalled)")
    else:
        run.pop("audit_feedback", None)
        run["stage"] = "review"
    write_json(checkpoint, run)


def _run_readers(
    paths: ProjectPaths,
    readers: dict[str, AgentCliInvocation],
    adapter: StructuredReviewAdapter,
    prior: dict[str, Any],
    run: dict[str, Any],
    checkpoint: Path,
    progress: Callable[[str], None],
) -> None:
    directory = checkpoint.parent
    if _current_fingerprint(paths.root) != run["fingerprint"]:
        raise ValueError("behavior draft changed after verification; start a new run")
    blind = run["stage"] == "blind"
    progress("Confirming with a blind review" if blind else "Reviewing the reference with Luna")
    for attempt in range(2):
        try:
            record = review_behaviors(
                paths,
                readers,
                adapter,
                author_report=None if blind else directory / f"{run['step']}.txt",
                follow_up=None if blind else prior.get("id"),
                blind_after=prior["id"] if blind else None,
                run_step=run["step"],
            )
            break
        except (RuntimeError, ValueError) as exc:
            if attempt or isinstance(exc, AgentCliCommandNotFoundError):
                raise
            progress(f"Retrying the same review once: {exc}")
    run["reviews"].append(record["id"])
    progress(f"Review {record['id']} • {record['state']}")
    if record["state"] == "revise":
        run.update(stage="author")
    elif record["state"] == "needs_blind_review":
        run.update(stage="blind", step=uuid4().hex)
    else:
        run.update(stage="finished")
    write_json(checkpoint, run)


def _run_discovery(
    paths: ProjectPaths,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    run: dict[str, Any],
    checkpoint: Path,
    progress: Callable[[str], None],
) -> None:
    if _current_fingerprint(paths.root) != run["fingerprint"]:
        raise ValueError("behavior draft changed before discovery; start a new run")
    progress("Investigating behavior independently from code and tests with Sol")
    discover(author, adapter, run, checkpoint)
    run["stage"] = "author"
    write_json(checkpoint, run)
    progress(f"Consolidating {len(run['discovery']['rules'])} source scenarios with Sol")


def _resume_run(paths: ProjectPaths, checkpoint: Path, request: str | None) -> dict[str, Any]:
    if not checkpoint.is_file():
        raise ValueError("no behavior run to resume")
    if request is not None:
        raise ValueError("--resume uses the original request")
    run = read_json(checkpoint)
    if run["stage"] == "finished":
        prior = _previous_review(checkpoint.parent, run["reviews"][-1])
        if _unconfirmed_question(prior) and _current_fingerprint(paths.root) == prior["fingerprint"]:
            run["stage"] = "author"
    return run


def run_behaviors(
    paths: ProjectPaths,
    author_for: Callable[[str], AgentCliInvocation],
    readers: dict[str, AgentCliInvocation],
    adapter: StructuredReviewAdapter,
    request: str | None,
    *,
    resume: bool,
    progress: Callable[[str], None],
) -> dict[str, Any]:
    """Checkpoint completed author turns and give each review step a stable record ID."""
    directory = record_directory(paths)
    checkpoint = directory / "run.json"
    lock = directory / "run.lock"
    check_write_paths(paths, checkpoint, lock)
    with local_lock(lock):
        run: dict[str, Any]
        if resume:
            run = _resume_run(paths, checkpoint, request)
        else:
            run = {"stage": "author", "request": request, "authors": [], "reviews": []}
            write_json(checkpoint, run)
        while True:
            prior = _previous_review(directory, run["reviews"][-1]) if run["reviews"] else {}
            stage = run["stage"]
            if stage == "finished":
                prior = _check_references(paths, prior, None)
                if _current_fingerprint(paths.root) != prior["fingerprint"]:
                    prior["state"] = "stale"
                return {**run, "state": prior["state"], "record": prior}
            if stage in {"author", "validate"}:
                stopped = _submit_draft(paths, author_for, adapter, prior, run, checkpoint, progress)
                if stopped:
                    return stopped
            elif stage == "discover":
                _run_discovery(paths, author_for(run["request"] or ""), adapter, run, checkpoint, progress)
            elif stage == "audit":
                _run_audits(paths, prior, author_for(run["request"] or ""), adapter, run, checkpoint, progress)
            else:
                _run_readers(paths, readers, adapter, prior, run, checkpoint, progress)
