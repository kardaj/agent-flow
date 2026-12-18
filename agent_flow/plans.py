"""Converge temporary deployment plans with independent transition and preservation reviews."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_flow.adapters import codex_review_args
from agent_flow.adapters.agent_cli import AgentCliInvocation
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.defaults import LUNA, SOL
from agent_flow.doc_refs import Snapshot, registered_document_paths, validate_docs
from agent_flow.models import ProjectPaths
from agent_flow.review_schema import TEXT, TEXTS, array_schema, enum_schema, object_schema, validate_report_schema
from agent_flow.storage import check_write_paths, local_lock, write_json
from agent_flow.templates import render_template

INDEX = "docs/plans.md"
LENSES = ("transition", "preservation")
MAX_REPAIRS = 3
DISCOVERY = object_schema(search=TEXT, candidates=array_schema(object_schema(name=TEXT, sources=TEXTS, rationale=TEXT)))
ASSESSMENT = object_schema(
    status=enum_schema("active", "completed", "obsolete", "historical", "uncertain", "permanent", "ordinary"),
    evidence=TEXT,
    outstanding=TEXTS,
    durable=TEXTS,
)
AUTHOR = object_schema(summary=TEXT, decisions=array_schema(object_schema(name=TEXT, destination=TEXT, reason=TEXT)))
REVIEW = object_schema(checks=TEXT, findings=array_schema(object_schema(passage=TEXT, evidence=TEXT, fix=TEXT)))


def _turn(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, lens: str, schema: dict[str, Any], **context: Any
) -> dict[str, Any]:
    model = LUNA if lens in LENSES else SOL
    invocation = replace(
        author,
        prompt=render_template("prompts/plans.md.j2", {"lens": lens, **context}),
        args=author.args if lens == "writer" else codex_review_args([], model.model, model.effort),
        mode=f"plans-{lens}",
    )
    result = adapter.review(invocation, schema)
    if result.returncode or result.error or result.log_error:
        raise RuntimeError(f"Plan {lens} failed: {result.error or result.log_error or result.returncode}")
    validate_report_schema(result.report, schema, label=f"plan {lens}")
    report = result.report
    if not report or any(isinstance(v, str) and not v.strip() for v in report.values()):
        raise ValueError(f"Missing evidence in plan {lens} report")
    return {**report, "session": result.session_id, "usage": result.usage}


def _validate(paths: ProjectPaths) -> list[str]:
    root = paths.root
    index = root / INDEX
    if not index.is_file() or not index.read_text().strip():
        return [f"Missing or empty {INDEX}"]
    pages = {str(p.relative_to(root)) for p in (root / "docs/plans").rglob("*.md")}
    snapshot = Snapshot(pages | {INDEX}, lambda name: (root / name).read_text(), "")
    links = {
        ref.target.split("#")[0].removeprefix("./") for ref in snapshot.page(INDEX).references if ref.kind == "explicit"
    }
    issues = [
        f"Link {page} from {INDEX}" for page in sorted(pages) if page[5:] not in links and "/" + page not in links
    ]
    for item in validate_docs(paths)["findings"]:
        if item["blocking"] and (item["introduced"] or item["source"] in pages | {INDEX}):
            issues.append(f"{item['source']}:{item['line']} {item['reason']} {item['target']}")
    return issues


def _reviews(
    pool: ThreadPoolExecutor,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    request: str | None,
    candidates: list[dict[str, Any]],
    prior: dict[str, Any],
    registered: list[str],
) -> dict[str, Any]:
    def review(lens: str) -> dict[str, Any]:
        return _turn(
            author, adapter, lens, REVIEW, request=request, inventory=candidates, prior=prior, registered=registered
        )

    return dict(zip(LENSES, pool.map(review, LENSES), strict=True))


def _investigate(
    pool: ThreadPoolExecutor,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    run: dict[str, Any],
    record: Path,
    progress: Callable[[str], None],
) -> list[dict[str, Any]]:
    request = run["request"]
    candidates = run["inventory"]["candidates"]

    def investigate(item: dict[str, Any]) -> dict[str, Any]:
        assessment = _turn(author, adapter, "investigate", ASSESSMENT, request=request, candidate=item)
        if assessment["status"] in {"completed", "obsolete", "historical"} and assessment["outstanding"]:
            assessment["conflicting_status"] = assessment["status"]
            assessment["status"] = "uncertain"
        return {**item, **assessment}

    progress(f"Investigating {len(candidates)} candidate transitions")
    cases: list[dict[str, Any]] = run["cases"]
    leads = []
    for case in pool.map(investigate, candidates):
        cases.append(case)
        lead = {key: case[key] for key in ("name", "sources", "rationale", "durable")}
        if "conflicting_status" in case:
            progress(f"Preserving unresolved obligations for {case['name']}")
            lead["unresolved"] = case["outstanding"]
        leads.append(lead)
        write_json(record, run)
    return leads


def run_plans(
    paths: ProjectPaths,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    request: str | None,
    progress: Callable[[str], None],
) -> None:
    directory = (paths.binding.parent if paths.binding is not None else paths.current) / "plan-reviews"
    record = directory / f"{uuid4().hex}.json"
    lock = directory / "run.lock"
    check_write_paths(paths, record, lock)
    with local_lock(lock), ThreadPoolExecutor(max_workers=3) as pool:
        progress(f"Plan record: {record}")
        registered = registered_document_paths(paths)
        progress("Discovering multi-deployment changes with Sol")
        inventory = _turn(author, adapter, "inventory", DISCOVERY, request=request)
        run: dict[str, Any] = {
            "request": request,
            "inventory": inventory,
            "cases": [],
            "rounds": [],
            "state": "investigating",
        }
        write_json(record, run)
        candidates = inventory["candidates"]
        names = [item["name"] for item in candidates]
        if len(set(names)) != len(names) or any(not item["name"].strip() or not item["sources"] for item in candidates):
            raise ValueError("Expected distinct plan candidates with sources")

        leads = _investigate(pool, author, adapter, run, record, progress)
        run["state"] = "working"
        write_json(record, run)
        feedback: dict[str, Any] = {}
        history: list[dict[str, Any]] = []
        for attempt in range(MAX_REPAIRS + 1):
            progress("Consolidating plans with Sol" if not attempt else f"Repairing plans ({attempt}/{MAX_REPAIRS})")
            draft = _turn(
                author,
                adapter,
                "writer",
                AUTHOR,
                request=request,
                cases=run["cases"],
                feedback=feedback,
                history=history,
                registered=registered,
            )
            progress(draft["summary"])
            if sorted(row["name"] for row in draft["decisions"]) != sorted(names):
                raise ValueError("Expected a disposition for each plan candidate")
            current: dict[str, Any] = {"author": draft, "validation": _validate(paths)}
            history.append({"findings": feedback.copy(), "decisions": draft["decisions"]})
            run["rounds"].append(current)
            write_json(record, run)
            if current["validation"]:
                feedback["validation"] = current["validation"]
                continue
            for phase in ["focused", "blind"] if feedback.keys() & set(LENSES) else ["blind"]:
                progress(f"Running {phase} transition and preservation reviews with Luna")
                reports = _reviews(
                    pool, author, adapter, request, leads, feedback if phase == "focused" else {}, registered
                )
                current[phase] = reports
                write_json(record, run)
                feedback = {lens: r["findings"] for lens, r in reports.items() if r["findings"]}
                if feedback:
                    break
            if not feedback:
                run["state"] = "ready"
                write_json(record, run)
                return
        run["state"] = "incomplete"
        write_json(record, run)
        raise ValueError(f"Plan repairs exhausted. Inspect {record} for unresolved findings")
