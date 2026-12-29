"""Generate and independently verify library references and consumer guides."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from agent_flow.adapters import codex_review_args
from agent_flow.adapters.agent_cli import AgentCliInvocation
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.defaults import LUNA, SOL
from agent_flow.doc_refs import registered_document_paths, validate_topic_index
from agent_flow.models import ProjectPaths
from agent_flow.review_schema import TEXT, array_schema, enum_schema, object_schema, validate_report_schema
from agent_flow.storage import check_write_paths, local_lock, write_json
from agent_flow.templates import render_template
from agent_flow.workspace_records import select_workspace
from agent_flow.workspaces import require_member_checkout

Report = dict[str, Any]
FEATURES = object_schema(search=TEXT, features=array_schema(object_schema(contract=TEXT, evidence=TEXT)))
DISCOVERY = object_schema(
    search=TEXT,
    scenarios=array_schema(object_schema(task=TEXT, origin=enum_schema("downstream", "library"), evidence=TEXT)),
)
AUTHOR = object_schema(summary=TEXT)
FINDINGS = array_schema(object_schema(passage=TEXT, evidence=TEXT, fix=TEXT))
REVIEW = object_schema(checks=TEXT, findings=FINDINGS)
DECISION = object_schema(verdict=enum_schema("gap", "documented_limit"), guide=TEXT, source=TEXT, reason=TEXT)
CONSUMER = object_schema(
    answers=array_schema(object_schema(number={"type": "integer"}, answer=TEXT)), findings=FINDINGS
)
MAX_REPAIRS = 3


def _check_evidence(value: Any) -> None:
    if isinstance(value, str) and not value.strip():
        raise ValueError("Blank library documentation evidence")
    if isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            _check_evidence(item)


def _turn(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, lens: str, schema: Report, **context: Any
) -> Report:
    model = SOL if lens == "discovery" else LUNA
    flags = ["--skip-git-repo-check"] if lens == "consumer" else []
    invocation = replace(
        author,
        mode=f"{author.mode}-{lens}",
        args=author.args if lens in {"writer", "consolidate"} else codex_review_args(flags, model.model, model.effort),
        prompt=render_template("prompts/library-docs.md.j2", {"lens": lens, "topic": author.mode, **context}),
    )
    result = adapter.review(invocation, schema)
    if result.returncode or result.error or result.log_error:
        raise RuntimeError(f"Library {lens} failed: {result.error or result.log_error or result.returncode}")
    validate_report_schema(result.report, schema, label=f"library {lens}")
    assert result.report is not None
    _check_evidence(result.report)
    return {**result.report, "session": result.session_id, "usage": result.usage}


def _consumer_review(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, pages: list[Path], tasks: list[str]
) -> Report:
    # Exclude the request, discovery evidence, feature pages, prior feedback and author session.
    with TemporaryDirectory(prefix="agent-flow-consumer-") as directory:
        assert author.cwd is not None
        guides = {str(page.relative_to(author.cwd)): page.read_text() for page in pages}
        report = _turn(replace(author, cwd=Path(directory)), adapter, "consumer", CONSUMER, tasks=tasks, guides=guides)
    if sorted(row["number"] for row in report["answers"]) != list(range(1, len(tasks) + 1)):
        raise ValueError("Expected one consumer answer per scenario")
    return report


def _pages(root: Path, index: str) -> list[Path]:
    folder = (root / index).parent
    pages = sorted(folder.rglob("*.md"))
    for path in [folder, *pages]:
        if path.resolve() != root.resolve() / path.relative_to(root):
            raise ValueError(f"Refusing a linked documentation path: {path}")
    return pages


def _workspace_siblings(root: Path) -> tuple[Path, ...]:
    """Only direct members of a registered workspace share discovery scope."""
    workspace = select_workspace(root)
    if not workspace or root not in {workspace.member_path(member) for member in workspace.members}:
        return ()
    return tuple(
        require_member_checkout(workspace, member).root
        for member in workspace.members
        if workspace.member_path(member) != root
    )


def _tasks(inventory: Report, integration: bool, progress: Callable[[str], None]) -> list[str]:
    tasks = [row["task"] for row in inventory.get("scenarios", [])]
    if integration:
        if not tasks or len(set(tasks)) != len(tasks):
            raise ValueError("Expected distinct consumer scenarios")
        if not any(row["origin"] == "downstream" for row in inventory["scenarios"]):
            progress("No downstream calls found. Using library examples or tests.")
    elif not inventory["features"]:
        raise ValueError("No library features identified")
    return tasks


def _review(
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    pages: list[Path],
    tasks: list[str],
    current: Report,
    context: Report,
    progress: Callable[[str], None],
) -> Report:
    feedback: Report = {}
    answers = []
    findings: Report = {}
    if tasks:
        progress("Testing scenarios with an independent consumer")
        consumer = _consumer_review(author, adapter, pages, tasks)
        current["consumer"] = consumer
        answers = consumer["answers"]
        findings = {f"finding_{i}": item for i, item in enumerate(consumer["findings"], 1)}
    progress("Checking coverage and accuracy against source and tests")
    schema = REVIEW
    if findings:
        schema = object_schema(
            checks=TEXT, findings=FINDINGS, decisions=object_schema(**dict.fromkeys(findings, DECISION))
        )
    review = _turn(
        author,
        adapter,
        "accuracy",
        schema,
        answers=answers,
        consumer_findings=findings,
        **context,
    )
    current["accuracy"] = review
    if pending := [item for key, item in findings.items() if review["decisions"][key]["verdict"] == "gap"]:
        feedback["consumer"] = pending
    if review["findings"]:
        feedback["accuracy"] = review["findings"]
    return feedback


def _review_phase(
    paths: ProjectPaths,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    run: Report,
    record: Path,
    tasks: list[str],
    progress: Callable[[str], None],
    *,
    draft_findings: Report | None = None,
) -> Report:
    topic = author.mode
    index = f"docs/{topic}/README.md"
    consolidate = draft_findings is not None
    feedback = dict(draft_findings or {})
    existing = not consolidate and (paths.root / index).is_file()
    for attempt in range(-1 if existing else 0, MAX_REPAIRS + 1):
        current: Report = {"phase": "final" if consolidate else "draft"}
        run["rounds"].append(current)
        context = {
            "request": run["request"],
            "inventory": run["inventory"],
            "registered": registered_document_paths(paths),
        }
        if attempt < 0:
            progress(f"Checking existing {topic} before editing")
        else:
            lens = "consolidate" if consolidate and not attempt else "writer"
            if attempt:
                progress(f"Repairing {topic} ({attempt}/{MAX_REPAIRS})")
            elif consolidate:
                progress("Consolidating reviewed integration guides")
            else:
                progress(f"Writing {topic}")
            current["author"] = _turn(author, adapter, lens, AUTHOR, feedback=feedback, **context)
            progress(current["author"]["summary"])
        pages = _pages(paths.root, index)
        current["lines"] = {str(page.relative_to(paths.root)): len(page.read_text().splitlines()) for page in pages}
        issues = validate_topic_index(paths, index)
        if not any(page != paths.root / index for page in pages):
            issues.append(f"Add focused topic pages linked from {index}")
        current["validation"] = issues
        if issues:
            feedback["validation"] = issues
        else:
            feedback = _review(author, adapter, pages, tasks, current, context, progress)
        write_json(record, run)
        # A reviewed integration draft can go straight to the editor. Only final reviews grant approval.
        if not feedback or (tasks and not consolidate and attempt >= 0 and not issues):
            return feedback
    raise ValueError(f"Library documentation repairs exhausted. Inspect {record}")


def run_library_docs(
    paths: ProjectPaths,
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    request: str | None,
    progress: Callable[[str], None],
    consumers: tuple[Path, ...],
) -> None:
    topic = author.mode
    index = f"docs/{topic}/README.md"
    integration = topic == "integration-guidelines"
    directory = (paths.binding.parent if paths.binding is not None else paths.current) / "library-reviews"
    record = directory / f"{uuid4().hex}.json"
    lock = directory / "run.lock"
    check_write_paths(paths, record, lock)
    with local_lock(lock):
        progress(f"Library documentation record: {record}")
        run: Report = {"topic": topic, "request": request, "rounds": [], "state": "discovering"}
        write_json(record, run)
        try:
            _pages(paths.root, index)
            if integration and not consumers:
                consumers = _workspace_siblings(paths.root)
                if consumers:
                    progress(f"Checking {len(consumers)} workspace siblings for downstream usage")
            progress("Discovering downstream consumers" if integration else "Discovering library features")
            inventory = _turn(
                author,
                adapter,
                "discovery",
                DISCOVERY if integration else FEATURES,
                request=request,
                consumers=[str(path) for path in consumers],
            )
            run["inventory"] = inventory
            tasks = _tasks(inventory, integration, progress)
            run["state"] = "working"
            write_json(record, run)
            findings = _review_phase(paths, author, adapter, run, record, tasks, progress)
            if "author" not in run["rounds"][-1]:
                progress("No documentation edits needed")
            elif integration:
                _review_phase(paths, author, adapter, run, record, tasks, progress, draft_findings=findings)
            run["state"] = "ready"
            write_json(record, run)
        except (ValueError, RuntimeError, OSError) as exc:
            run.update(state="incomplete", error=str(exc))
            write_json(record, run)
            raise
