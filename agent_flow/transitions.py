"""Maintain deployment and architecture transitions with independent reviews."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from posixpath import normpath
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from agent_flow.adapters import codex_review_args
from agent_flow.adapters.agent_cli import AgentCliInvocation
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.defaults import LUNA, SOL
from agent_flow.doc_refs import Snapshot, registered_document_paths, validate_docs
from agent_flow.models import ProjectPaths
from agent_flow.review_schema import TEXT, TEXTS, array_schema, enum_schema, object_schema, validate_report_schema
from agent_flow.storage import agent_command, check_write_paths, local_lock, write_json
from agent_flow.templates import render_template

INDEX = "docs/transitions/README.md"
LENSES = ("transition", "preservation")
MAX_REPAIRS = 3
DISCOVERY = object_schema(search=TEXT, candidates=array_schema(object_schema(name=TEXT, sources=TEXTS, rationale=TEXT)))
ASSESSMENT = object_schema(
    basis=enum_schema("committed", "proposal", "standing", "historical", "unknown"),
    dependency=TEXT,
    gaps=TEXTS,
    status=enum_schema("active", "completed", "obsolete", "historical", "uncertain", "permanent", "ordinary"),
    evidence=TEXT,
    outstanding=TEXTS,
    durable=TEXTS,
)
AUTHOR = object_schema(
    summary=TEXT,
    decisions=array_schema(object_schema(name=TEXT, destination=TEXT, reason=TEXT)),
    disputes=array_schema(object_schema(id=TEXT, evidence=TEXT)),
)
ANCHOR = object_schema(source=TEXT, line={"type": "integer"}, target=TEXT)
REVIEW = object_schema(
    checks=TEXT,
    findings=array_schema(object_schema(passage=TEXT, evidence=TEXT, fix=TEXT, anchors=array_schema(ANCHOR))),
)
RULINGS = object_schema(
    rulings=array_schema(object_schema(id=TEXT, verdict=enum_schema("dismiss", "uphold", "uncertain"), evidence=TEXT))
)


def _turn(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, lens: str, schema: dict[str, Any], **context: Any
) -> dict[str, Any]:
    model = LUNA if lens in (*LENSES, "adjudicate") else SOL
    invocation = replace(
        author,
        prompt=render_template("prompts/transitions.md.j2", {"lens": lens, **context}),
        args=author.args if lens == "writer" else codex_review_args([], model.model, model.effort),
        mode=f"transitions-{lens}",
    )
    result = adapter.review(invocation, schema)
    if result.returncode or result.error or result.log_error:
        raise RuntimeError(f"Transition {lens} failed: {result.error or result.log_error or result.returncode}")
    validate_report_schema(result.report, schema, label=f"transition {lens}")
    report = result.report
    if not report or any(isinstance(v, str) and not v.strip() for v in report.values()):
        raise ValueError(f"Missing evidence in transition {lens} report")
    return {**report, "session": result.session_id, "usage": result.usage}


def _validate(paths: ProjectPaths) -> list[str]:
    root = paths.root
    index = root / INDEX
    if not index.is_file() or not index.read_text().strip():
        return [f"Missing or empty {INDEX}"]
    pages = {str(p.relative_to(root)) for p in index.parent.rglob("*.md") if p != index}
    snapshot = Snapshot(pages | {INDEX}, lambda name: (root / name).read_text(), "")
    links = {
        normpath(str(Path(INDEX).parent / ref.target.split("#")[0])).lstrip("/")
        for ref in snapshot.page(INDEX).references
        if ref.kind == "explicit"
    }
    issues = [f"Link {page} from {INDEX}" for page in sorted(pages) if page not in links]
    for item in validate_docs(paths)["findings"]:
        if item["blocking"] and (item["introduced"] or item["source"] in pages | {INDEX}):
            issues.append(f"{item['source']}:{item['line']} {item['reason']} {item['target']}")
    return issues


def _verified_anchor(root: Path, anchor: dict[str, Any]) -> bool:
    """Only settle a precise local Markdown target on an unambiguous source line."""
    source, target = anchor["source"], anchor["target"]
    try:
        url = urlsplit(target)
        if url.scheme or url.netloc or url.query or not url.fragment:
            return False
        path = url.path
        destination = (
            normpath(path.lstrip("/") if path.startswith("/") else str(Path(source).parent / path)) if path else source
        )
        names = {source, destination}
        for name in names:
            file = root / name
            if not name.startswith("docs/") or file.suffix != ".md" or not file.is_file() or file.resolve() != file:
                return False
        snapshot = Snapshot(names, lambda name: (root / name).read_text(encoding="utf-8"), "")
        refs = [
            ref for ref in snapshot.page(source).references if ref.kind == "explicit" and ref.line == anchor["line"]
        ]
        return len(refs) == 1 and refs[0].target == target and snapshot.issue(source, refs[0]) is None
    except (OSError, ValueError, RuntimeError):
        return False


def _screen_links(root: Path, lens: str, report: dict[str, Any]) -> dict[str, Any]:
    pending = []
    verified = []
    for i, finding in enumerate(report["findings"], 1):
        anchors = finding["anchors"]
        if len(anchors) == 1 and _verified_anchor(root, anchors[0]):
            verified.append({**anchors[0], "finding": finding})
        else:
            pending.append({**finding, "id": f"{lens}-{i}"})
    return {**report, "findings": pending, "verified_links": verified}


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
        report = _turn(
            author, adapter, lens, REVIEW, request=request, inventory=candidates, prior=prior, registered=registered
        )
        assert author.cwd is not None
        return _screen_links(author.cwd, lens, report)

    return dict(zip(LENSES, pool.map(review, LENSES), strict=True))


def _discover(
    pool: ThreadPoolExecutor, author: AgentCliInvocation, adapter: StructuredReviewAdapter, request: str | None
) -> dict[str, Any]:
    def scan(lens: str) -> dict[str, Any]:
        return _turn(author, adapter, lens, DISCOVERY, request=request)

    deployment, architecture = pool.map(scan, ("inventory", "architecture"))
    candidates: dict[str, dict[str, Any]] = {}
    for kind, report in (("deployment", deployment), ("architecture", architecture)):
        for item in report["candidates"]:
            key = " ".join(item["name"].casefold().split())
            if not key or not item["sources"] or not all(path.strip() for path in item["sources"]):
                raise ValueError("Expected named transition candidates with sources")
            if key not in candidates:
                candidates[key] = {**item, "kinds": [kind]}
                continue
            existing = candidates[key]
            if kind in existing["kinds"]:
                raise ValueError("Expected distinct transition candidates within each inventory")
            existing["kinds"].append(kind)
            existing["sources"] = list(dict.fromkeys(existing["sources"] + item["sources"]))
            existing["rationale"] += "\n" + item["rationale"]
    return {**deployment, "architecture": architecture, "candidates": list(candidates.values())}


def _assess(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, request: str | None, item: dict[str, Any]
) -> dict[str, Any]:
    assessment = _turn(author, adapter, "investigate", ASSESSMENT, request=request, candidate=item)
    status = assessment["status"]
    remaining = any(step.strip() for step in assessment["outstanding"])
    unsupported = status == "active" and (assessment["basis"] != "committed" or not remaining)
    if unsupported or (status in {"completed", "obsolete", "historical"} and remaining):
        assessment["conflicting_status"] = status
        assessment["status"] = "uncertain"
    return {**item, **assessment}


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
        return _assess(author, adapter, request, item)

    progress(f"Investigating {len(candidates)} candidate transitions")
    cases: list[dict[str, Any]] = run["cases"]
    leads = []
    for case in pool.map(investigate, candidates):
        cases.append(case)
        lead = {key: case[key] for key in ("name", "sources", "rationale", "durable", "kinds", "dependency")}
        if "architecture" in case["kinds"]:
            lead["slice_checks"] = case["outstanding"]
        if "conflicting_status" in case:
            progress(f"Preserving unresolved obligations for {case['name']}")
            lead["unresolved"] = case["outstanding"]
        leads.append(lead)
        write_json(record, run)
    return leads


Review = Callable[[dict[str, Any]], dict[str, Any]]


def _adjudicate(
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    feedback: dict[str, Any],
    current: dict[str, Any],
    request: str | None,
) -> dict[str, Any]:
    pending = {item["id"]: item for lens in LENSES for item in feedback.get(lens, [])}
    disputes = {}
    for dispute in current["author"]["disputes"]:
        key = dispute["id"]
        if key not in pending or key in disputes or not dispute["evidence"].strip():
            raise ValueError("Expected distinct current finding IDs and evidence for disputes")
        disputes[key] = {"finding": pending[key], "response": dispute["evidence"]}
    report = _turn(author, adapter, "adjudicate", RULINGS, request=request, disputes=disputes)
    current["adjudication"] = report
    rows = report["rulings"]
    if sorted(row["id"] for row in rows) != sorted(disputes) or any(not row["evidence"].strip() for row in rows):
        raise ValueError("Expected one evidenced ruling per disputed finding")
    return {row["id"]: row for row in rows if row["verdict"] != "dismiss"}


def _check_existing(paths: ProjectPaths, run: dict[str, Any], review: Review) -> dict[str, Any]:
    """Review existing pages before allowing an editing turn."""
    issues = _validate(paths)
    gaps = {case["name"]: case["gaps"] for case in run["cases"] if case["gaps"]}
    reports = review({})
    run["initial_review"] = {"validation": issues, "gaps": gaps, "blind": reports}
    feedback = {lens: report["findings"] for lens, report in reports.items() if report["findings"]}
    if gaps:
        feedback["gaps"] = gaps
    if issues:
        feedback["validation"] = issues
    return feedback


def _resolve_disputes(
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    feedback: dict[str, Any],
    current: dict[str, Any],
    request: str | None,
) -> tuple[dict[str, Any], bool]:
    if not current["author"]["disputes"]:
        return feedback, False
    rulings = _adjudicate(author, adapter, feedback, current, request)
    disputed = {row["id"] for row in current["author"]["disputes"]}
    remaining = {}
    for lens in LENSES:
        items = []
        for item in feedback.get(lens, []):
            key = item["id"]
            if key in rulings:
                items.append({**item, "ruling": rulings[key]})
            elif key not in disputed:
                items.append(item)
        if items:
            remaining[lens] = items
    return remaining, bool(rulings)


def run_transitions(
    paths: ProjectPaths,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    request: str | None,
    progress: Callable[[str], None],
) -> None:
    directory = (paths.binding.parent if paths.binding is not None else paths.current) / "transition-reviews"
    record = directory / f"{uuid4().hex}.json"
    lock = directory / "run.lock"
    check_write_paths(paths, record, lock)
    with local_lock(lock), ThreadPoolExecutor(max_workers=3) as pool:
        progress(f"Transition record: {record}")
        progress("Discovering deployment and architecture migrations in parallel with Sol")
        inventory = _discover(pool, author, adapter, request)
        run: dict[str, Any] = {
            "request": request,
            "inventory": inventory,
            "cases": [],
            "rounds": [],
            "state": "investigating",
        }
        write_json(record, run)
        leads = _investigate(pool, author, adapter, run, record, progress)

        def review(prior: dict[str, Any]) -> dict[str, Any]:
            return _reviews(pool, author, adapter, request, leads, prior, registered_document_paths(paths))

        run["state"] = "working"
        write_json(record, run)
        feedback: dict[str, Any] = {}
        if (paths.root / INDEX).is_file():
            progress("Checking existing transitions before editing")
            feedback = _check_existing(paths, run, review)
            if not feedback:
                progress("No documentation edits needed")
                run["state"] = "ready"
                write_json(record, run)
                return
            write_json(record, run)
        names = [case["name"] for case in run["cases"]]
        history: list[dict[str, Any]] = []
        for attempt in range(MAX_REPAIRS + 1):
            progress(
                "Consolidating transitions with Sol"
                if not attempt
                else f"Repairing transitions ({attempt}/{MAX_REPAIRS})"
            )
            draft = _turn(
                author,
                adapter,
                "writer",
                AUTHOR,
                request=request,
                cases=run["cases"],
                feedback=feedback,
                history=history,
                registered=registered_document_paths(paths),
                agent_cli=agent_command(paths),
                paths=paths,
            )
            progress(draft["summary"])
            if sorted(row["name"] for row in draft["decisions"]) != sorted(names):
                raise ValueError("Expected a disposition for each transition candidate")
            current: dict[str, Any] = {"author": draft, "validation": _validate(paths)}
            history.append({"findings": feedback.copy(), "decisions": draft["decisions"]})
            run["rounds"].append(current)
            write_json(record, run)
            if current["validation"]:
                feedback["validation"] = current["validation"]
                continue
            feedback, blocked = _resolve_disputes(author, adapter, feedback, current, request)
            write_json(record, run)
            if blocked:
                progress("Independent review left disputed findings open")
                continue
            feedback = _review_changes(review, feedback, run, record, progress)
            if not feedback:
                run["state"] = "ready"
                write_json(record, run)
                return
        run["state"] = "incomplete"
        write_json(record, run)
        raise ValueError(f"Transition repairs exhausted. Inspect {record} for unresolved findings")


def _review_changes(
    review: Review, feedback: dict[str, Any], run: dict[str, Any], record: Path, progress: Callable[[str], None]
) -> dict[str, Any]:
    for phase in ["focused", "blind"] if feedback.keys() & set(LENSES) else ["blind"]:
        progress(f"Running {phase} transition and preservation reviews with Luna")
        reports = review(feedback if phase == "focused" else {})
        run["rounds"][-1][phase] = reports
        write_json(record, run)
        findings = {lens: r["findings"] for lens, r in reports.items() if r["findings"]}
        if findings:
            return findings
    return {}
