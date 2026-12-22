"""Plan scoped independent reviews and reconcile their results on one workspace snapshot."""

from __future__ import annotations

import json
import os
import re
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import AbstractContextManager, contextmanager
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import Any

from jinja2 import TemplateError

from agent_flow import completion_review, review_scope
from agent_flow import documentation as docs
from agent_flow.adapters.agent_cli import AgentCliCommandNotFoundError, AgentCliInvocation, ReviewCancellation
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.models import ProjectConfig, ProjectPaths
from agent_flow.review_schema import object_schema, validate_report_schema
from agent_flow.storage import agent_command, write_json
from agent_flow.templates import render_template
from agent_flow.workflow import _hash_workspace_path, _workspace_fingerprint, documentation_plan
from agent_flow.workspace_context import MemberContext, load_workspace_config, template_members
from agent_flow.workspace_coverage import SCHEMA, Requirements

Row = dict[str, Any]
WriteTranscript = Callable[[str, bytes], None]


def _standing_standard(row: Row) -> bool:
    # A legacy registration has standing but no reliable role. Require
    # full review of applicable legacy guidance unless it is a bounded contract.
    return (
        row["role"] == "standard"
        or row["label"] == "canonical"
        or (
            row["role"] is None
            and row["status"] == "mapped"
            and Path(row["path"]).suffix.lower() not in {".yaml", ".yml", ".json"}
        )
    )


def _contract_coverage(
    member: MemberContext, row: Row, objective: str, changes: set[str], selected: set[tuple[str, str]]
) -> tuple[str, str]:
    path = Path(row["path"])
    modules = {Path(p).stem for p in changes if not docs.packaging_file(p)}
    if (row["scope"], row["path"]) in selected and docs._document_impact(member.root, row, changes, modules):
        return "sections", "affected module or documented dependency"
    if docs._mentions(objective, path.stem.replace("-", " ")) or docs._mentions(objective, path.stem):
        return "sections", "objective names this contract"
    return "context", "no direct impact established, follow applicable links and shared rules as needed"


def _consumer_terms(member: MemberContext, siblings: set[str]) -> dict[str, str]:
    """Find positive leads in sibling consumers. Absence is not an exclusion."""
    terms: dict[str, str] = {}
    for name in sorted(docs.files(member.root)):
        path = member.root / name
        if member.owns_workflow_path(name) or path.suffix.lower() not in {
            ".py",
            ".js",
            ".ts",
            ".tsx",
            ".jsx",
            ".swift",
            ".go",
            ".rb",
            ".rs",
            ".java",
            ".kt",
            ".sh",
        }:
            continue
        if not path.is_file() or not path.resolve().is_relative_to(member.root.resolve()):
            continue
        source = path.read_text(errors="replace")
        if any(docs._mentions(source, sibling) for sibling in siblings):
            for term in _contract_terms(source):
                terms.setdefault(term, name)
    return terms


def _reference_coverage(
    member: MemberContext, row: Row, objective: str, consumers: dict[str, str]
) -> tuple[str, str] | None:
    path = Path(row["path"])
    if docs._mentions(objective, path.stem.replace("-", " ")) or docs._mentions(objective, path.stem):
        return "sections", "objective names this consumer contract"
    source = member.root / path
    if source.is_file() and source.resolve().is_relative_to(member.root.resolve()):
        # Match identifiers, code references and specific phrases, even if the
        # brief never names the file. A match requires a disposition, not a full read.
        terms = _contract_terms(source.read_text(errors="replace"))
        if used := terms.intersection(consumers):
            term = min(used)
            return "sections", f"sibling consumer {consumers[term]} uses {term!r}"
        shared = terms.intersection(_contract_terms(objective))
        if shared:
            return "context", f"consumer assumption shares {min(shared)!r} with the objective"
    if row["role"] == "standard" or row["label"] == "canonical" or (row["role"] is None and row["status"] == "mapped"):
        return "context", "assess standing guidance against the actual consumer dependency"
    return None


def _contract_terms(text: str) -> set[str]:
    words = re.findall(r"[\w-]+", text.casefold())
    identifiers = {word for word in words if re.search(r"[a-z0-9][_-][a-z0-9]", word)}
    return identifiers | {f"{a} {b}" for a, b in pairwise(words) if len(a) >= 4 and len(b) >= 4}


def _coverage(member: MemberContext, objective: str, data: Row, siblings: set[str]) -> list[Row]:
    assert member.config
    changes = set(data.get("changes", []))
    selected = {(r.get("scope"), r["path"]) for r in data.get("entries", [])}
    components = {
        f"component:{name}"
        for name, component in member.config.components.items()
        if docs._mentions(objective, name) or docs._mentions(objective, component.path)
    }
    result = []
    rows = [r for r in docs.registrations(member.config) if not member.owns_workflow_path(r["path"])]
    consumers = _consumer_terms(member, siblings) if rows and member.member.role == "reference" else {}
    for row in rows:
        disposition = False
        path, scope = row["path"], row["scope"]
        if row["status"] == "excluded" and not row["jobs"]:
            level, reason = "excluded", "explicit map exclusion"
        elif (
            _standing_standard(row)
            and (scope == "repository" or scope in components or (scope, path) in selected)
            and member.member.role == "changed"
        ):
            level, reason = "full", "standing standard for affected scope"
        elif data.get("limitations") and (scope, path) in selected:
            level, reason = "sections", "limited comparison requires direct inspection"
        elif path in changes:
            level, reason = "sections", "all changed passages and affected guidance"
        elif path in objective or row["jobs"]:
            level, reason = "sections", "named objective or explicit job"
        elif member.member.role == "reference":
            assignment = _reference_coverage(member, row, objective, consumers)
            level, reason = assignment or (
                "context",
                "trace dependencies against the member map before ruling out supporting material",
            )
            disposition = assignment is not None and level == "context"
        elif (
            scope != "repository"
            and (scope, path) not in selected
            and scope not in components
            and not data.get("limitations")
        ):
            level, reason = "excluded", "outside affected components and shared dependencies, expand if linked"
        else:
            level, reason = _contract_coverage(member, row, objective, changes, selected)
        result.append(
            dict(
                row,
                coverage=level,
                selection_reasons=[reason],
                disposition_required=disposition,
            )
        )
    return result


def plan(config: ProjectConfig, target: Path | None) -> tuple[list[Row], Row]:
    assert config.workspace
    objective = target.read_text(errors="replace") if target else ""
    members = template_members(config.workspace)
    managed = bool(config.paths.execution_id and target == config.paths.current / "CHANGE.md")
    siblings = {m["name"] for m in members if m["role"] == "changed"}
    evidence: Row = {}
    for member, item in zip(config.workspace.members, members, strict=True):
        local = member.config or ProjectConfig(
            name=member.member.name, flavor="", paths=ProjectPaths.from_root(member.root)
        )
        scope = review_scope.inventory(config, member.root) if managed and item["role"] == "changed" else {}
        data = docs.affected(
            local,
            scope=scope or None,
            unconfigured_member=member.config is None,
            workflow_path=review_scope.exclusions(config, member.root) if managed else member.owns_workflow_path,
            retain_changes=True,
        )
        rows = _coverage(member, objective, data, siblings) if member.config else []
        item["coverage"] = {
            "changes": data.get("changes", []),
            "documents": rows,
            "surfaces": list(local.surfaces),
            "documentation_map": str(local.paths.config) if member.config else None,
            "limitations": data.get("limitations", []),
        }
        item["coverage"]["components"] = {key: component.path for key, component in local.components.items()}
        if scope:
            item["coverage"]["inventory"] = scope
        if docs._implementation_evidence(local, data):
            levels = {(r["scope"], r["path"]): r["coverage"] for r in rows}
            for entry in data["entries"]:
                entry["coverage"] = levels.get((entry.get("scope"), entry["path"]), "sections")
            data["entries"] = [entry for entry in data["entries"] if entry["coverage"] in {"full", "sections"}]
            evidence[str(member.root)] = data
    return members, evidence


def _prompt(
    config: ProjectConfig,
    target: Path | None,
    members: list[Row],
    assignment: str,
    assessments: Row | None = None,
    *,
    managed: bool = False,
) -> str:
    assert config.workspace
    selected = []
    for member in members:
        rows = [
            row
            for row in member["coverage"]["documents"]
            if row["coverage"] in {"full", "sections"} or row["disposition_required"]
        ]
        selected.append({**member, "coverage": {**member["coverage"], "documents": rows}})
    return render_template(
        "prompts/workspace-review.md.j2",
        {
            "assignment": assignment,
            "managed_delivery": target == config.paths.current / "CHANGE.md",
            "target": target,
            "agent_cli": agent_command(config.paths),
            "workspace": {
                **config.workspace.row(),
                "edges": config.workspace.edges(),
                "execution": str(config.paths.current),
            },
            "members": selected,
            "coordinator": assessments is not None,
            "assessments": assessments,
            "managed": managed,
        },
    )


def snapshot(config: ProjectConfig, target: Path | None) -> tuple[str, str | None]:
    fingerprint = _workspace_fingerprint(config)[0]
    # The fingerprint reads live bytes. Check that the parsed guidance we
    # will actually send still represents those inputs, including role-only rows.
    if config.workspace and config.workspace != load_workspace_config(config.paths).workspace:
        raise ValueError("Stale snapshot. Workspace configuration changed during review.")
    return fingerprint, _hash_workspace_path(target, str(target)) if target else None


def _requirements(name: str, members: list[Row], evidence: Row) -> Requirements:
    required = Requirements([])
    for member in members:
        if name in {"Coordinator", "Documentation", f"member {member['name']}"}:
            required.allow_expansions(member["name"], member["coverage"]["documents"])
    if name == "Documentation":
        for root, data in evidence.items():
            member_name = Path(root).name
            required.obligations.append(f"documentation:{member_name}")
            required.documents(member_name, data["entries"])
        return required
    if name == "Coordinator":
        required.obligations.extend(["integration", "acceptance", "workbook and artifacts"])
        for member in members:
            if member["role"] == "reference":
                required.obligations.append(f"reference:{member['name']}")
                required.member_instructions(member)
                required.documents(member["name"], member["coverage"]["documents"])
        return required
    required.obligations.extend(["implementation", "tests", "contracts"])
    member = next(m for m in members if name == f"member {m['name']}")
    required.member_instructions(member)
    required.documents(member["name"], member["coverage"]["documents"])
    required.checklists(member["name"], member["checklists"])
    return required


def assess(
    adapter: StructuredReviewAdapter,
    write: WriteTranscript,
    name: str,
    job: AgentCliInvocation,
    required: Requirements,
    *,
    managed: bool = False,
) -> Row:
    fields = dict(SCHEMA["properties"])
    if job.mode == "documentation-review":
        fields.update(docs.IMPLEMENTATION_FIELDS)
    if managed:
        fields.update(completion_review.REVIEW_FIELDS)
    schema = object_schema(**fields)
    try:
        result = adapter.review(
            replace(
                job,
                output_path=None,
                on_output=lambda chunk: write(name, chunk),
            ),
            schema,
            verbose=False,
            prefix=f"[{name}] ",
        )
        if result.error or result.log_error or result.returncode:
            raise ValueError(result.error or result.log_error or f"provider exited {result.returncode}")
        validate_report_schema(result.report, schema, label=name)
        if job.mode == "documentation-review":
            docs.validate_implementation_assessment(result.report)
        if (
            not isinstance(result.session_id, str)
            or not result.session_id.strip()
            or not result.report["report"].strip()
        ):
            raise ValueError("Missing reviewer identity or report")
        report = dict(result.report, reviewer=result.session_id)
        if gaps := required.gaps(report):
            report["report"] += "\n" + "\n".join(gaps)
            report["inspection"] = "incomplete"
        if report["inspection"] != "complete":
            report["readiness"] = "blocked"
        return report
    except (AgentCliCommandNotFoundError, ValueError, OSError, RuntimeError, TemplateError) as exc:
        raise ValueError(f"{name} failed: {exc}") from exc


def _collect_assessments(tasks: dict[str, Future[Row]]) -> Row:
    reports: Row = {}
    failures = []
    for name, task in tasks.items():
        try:
            reports[name] = task.result()
        except ValueError as exc:
            # assess already qualified the provider or validation failure.
            failures.append(str(exc))
        except Exception as exc:
            failures.append(f"{name} failed: {exc}")
    if failures:
        for name, result in reports.items():
            assessment = result.get("assessment", result)
            failures.append(f"{name} completed ({assessment['readiness']}): {assessment['report']}")
            failures.extend(json.dumps(finding) for finding in assessment.get("findings", []))
        raise ValueError("\n".join(failures))
    return reports


def _check_docs(config: ProjectConfig, evidence: Row, reports: Row, diagnostics: list[str]) -> None:
    if evidence:
        for root, data in evidence.items():
            diagnostics.extend(f"Documentation limitation for {root}: {reason}" for reason in data["limitations"])
        if gaps := docs.inspection_gaps(config, evidence):
            reports["Documentation"].update(inspection="incomplete", readiness="blocked")
            diagnostics.extend(gaps)
            reports["Documentation"]["report"] += "\n" + "\n".join(gaps)


def _verdict(
    config: ProjectConfig,
    reports: Row,
    diagnostics: list[str],
    receipt: Path,
    target: Path | None,
    before: tuple[str, str | None],
    attempt: str | None,
    inputs: Row,
) -> str:
    coordinator = reports["Coordinator"]
    states = {r["readiness"] for r in reports.values()}
    status = "blocked" if "blocked" in states else "needs work" if "needs work" in states else "ready"
    reviewer = coordinator["reviewer"]
    output = [coordinator["report"]]
    if target is None:
        status = "blocked"
        output.append(
            "Inferred review only. Save the objective as Markdown and rerun with --target <path> for signoff."
        )
    elif status == "ready":
        documentation = {"session_id": reports["Documentation"]["reviewer"]} if "Documentation" in reports else None
        if attempt:
            completion_review.complete(
                config,
                attempt,
                inputs,
                coordinator,
                reviewer,
                documentation,
                assignments={key: r["reviewer"] for key, r in reports.items() if key != "Documentation"},
            )
        write_json(
            receipt,
            {
                "required": True,
                "coordinated": True,
                "path": str(target.resolve()),
                "fingerprint": before[0],
                "target": before[1],
                "reviewer": reviewer,
                "documentation_required": documentation is not None,
                "documentation": documentation,
            },
        )
    if "Documentation" in reports:
        documentation_report = reports["Documentation"]
        output.extend(["## Documentation", documentation_report["readiness"], *diagnostics])
        for finding in documentation_report["findings"]:
            if not all(detail in coordinator["report"] for detail in finding.values()):
                output.append(
                    f"- {finding['location']}: {finding['problem']}\n"
                    f"  Evidence: {finding['evidence']}\n  Correction: {finding['correction']}"
                )
    for name, r in reports.items():
        if name != "Coordinator" and r["readiness"] != "ready" and r["report"] not in coordinator["report"]:
            output.append(f"{name}: {r['report']}")
    return "\n".join([*output, f"Review agent ID: {reviewer}", "## Readiness", status])


def _assignment_timeout() -> int:
    key = "AGENT_FLOW_WORKSPACE_REVIEW_TIMEOUT_SECONDS"
    try:
        seconds = int(os.environ.get(key, "3600"))
        if 0 < seconds <= threading.TIMEOUT_MAX:
            return seconds
    except ValueError:
        pass
    raise ValueError(f"{key} must be a positive whole number of seconds within the platform timeout limit")


def _prepare_jobs(
    config: ProjectConfig, invocation: AgentCliInvocation, target: Path | None, changed: dict[str, Row], evidence: Row
) -> dict[str, AgentCliInvocation]:
    jobs = {}
    try:
        for name, member in changed.items():
            jobs[name] = replace(invocation, prompt=_prompt(config, target, [member], name))
        if evidence:
            name = "Documentation"
            jobs["Documentation"] = replace(
                invocation,
                mode="documentation-review",
                args=documentation_plan(config, invocation.adapter)["args"],
                prompt=render_template(
                    "prompts/documentation-review.md.j2",
                    {
                        "standalone": False,
                        "evidence": docs.review_evidence(invocation, target, evidence),
                    },
                ),
            )
    except (TemplateError, OSError, RuntimeError, ValueError) as exc:
        raise ValueError(f"{name} failed preparing review: {exc}") from exc
    return jobs


@contextmanager
def _assignment_pool(cancellation: ReviewCancellation, workers: int = 2) -> Iterator[ThreadPoolExecutor]:
    with ThreadPoolExecutor(max_workers=workers) as pool:
        try:
            yield pool
        except KeyboardInterrupt:
            pool.shutdown(wait=False, cancel_futures=True)
            cancellation.cancel()
            raise


def _with_documents(
    job: AgentCliInvocation, required: Requirements, members: list[Row], pages: Row, target: Path | None
) -> AgentCliInvocation:
    extra = _requirements("Documentation", members, pages)
    required.obligations = list(dict.fromkeys(required.obligations + extra.obligations))
    required.specifications = list(dict.fromkeys(required.specifications + extra.specifications))
    prompt = (
        job.prompt
        + "\n"
        + render_template(
            "prompts/documentation-review.md.j2",
            {"standalone": False, "evidence": docs.review_evidence(job, target, pages)},
        )
    )
    return replace(job, mode="documentation-review", prompt=prompt)


def _managed_jobs(
    config: ProjectConfig, invocation: AgentCliInvocation, target: Path | None, changed: dict[str, Row], evidence: Row
) -> tuple[dict[str, AgentCliInvocation], dict[str, Requirements]]:
    jobs: dict[str, AgentCliInvocation] = {}
    requirements: dict[str, Requirements] = {}
    # Reference documentation stays read-only and is assigned once.
    roots = {str(m["path"]) for m in changed.values()}
    for index, (member_name, member) in enumerate(changed.items()):
        pages = {
            root: data
            for root, data in evidence.items()
            if root == str(member["path"]) or (index == 0 and root not in roots)
        }
        for role in review_scope.ROLES:
            name = review_scope.assignment(member_name, role)
            required = _requirements(member_name, [member], {})
            local = dict(member, coverage={k: v for k, v in member["coverage"].items() if k != "inventory"})
            prompt = _prompt(config, target, [local], name) + review_scope.guidance(
                role, member["coverage"]["inventory"]
            )
            job = replace(invocation, prompt=prompt)
            if role == "Verification" and pages:
                job = _with_documents(job, required, [member], pages, target)
            jobs[name] = job
            requirements[name] = required
    return jobs, requirements


def _combined_documents(reports: Row, jobs: dict[str, AgentCliInvocation]) -> Row:
    docs_by_member = {key: reports[key] for key, job in jobs.items() if job.mode == "documentation-review"}
    return {
        "reviewer": next(iter(docs_by_member.values()))["reviewer"],
        "report": "\n".join(f"{key}: {r['report']}" for key, r in docs_by_member.items()),
        "findings": [finding for r in docs_by_member.values() for finding in r["findings"]],
        "readiness": "ready" if all(r["readiness"] == "ready" for r in docs_by_member.values()) else "needs work",
    }


def _job_names(changed: dict[str, Row], managed: bool, evidence: Row) -> list[str]:
    if managed:
        return [review_scope.assignment(member, role) for member in changed for role in review_scope.ROLES] + [
            "Coordinator"
        ]
    return [*changed, *(["Documentation"] if evidence else []), "Coordinator"]


def _stale(config: ProjectConfig, target: Path | None, before: tuple[str, str | None], changed: dict[str, Row]) -> bool:
    return before != snapshot(config, target) or any(
        not review_scope.unchanged(config, Path(m["path"]), m["coverage"]["inventory"])
        for m in changed.values()
        if "inventory" in m["coverage"]
    )


def _coordinate(
    config: ProjectConfig,
    invocation: AgentCliInvocation,
    target: Path | None,
    members: list[Row],
    reports: Row,
    evidence: Row,
    managed: bool,
    adapter: StructuredReviewAdapter,
    write: WriteTranscript,
    diagnostics: list[str],
) -> None:
    refs = [m for m in members if m["role"] == "reference"]
    reference_only = managed and not reports and bool(evidence)
    if not reference_only:
        _check_docs(config, evidence, reports, diagnostics)
    job = replace(invocation, prompt=_prompt(config, target, refs, "coordinator", reports, managed=managed))
    required = _requirements("Coordinator", members, evidence)
    if reference_only:
        job = _with_documents(job, required, refs, evidence, target)
    job = _prepared_assignment(job, required)
    reports["Coordinator"] = assess(adapter, write, "Coordinator", job, required, managed=managed)
    if reference_only:
        reports["Documentation"] = reports["Coordinator"]
        _check_docs(config, evidence, reports, diagnostics)


def _prepared_assignment(job: AgentCliInvocation, required: Requirements) -> AgentCliInvocation:
    job = replace(job, prompt=job.prompt + required.instructions())
    job.check_prompt_size()
    return job


def run(
    config: ProjectConfig,
    invocation: AgentCliInvocation,
    target: Path | None,
    receipt: Path,
    before: tuple[str, str | None],
    members: list[Row],
    evidence: Row,
    adapter: StructuredReviewAdapter,
    present_log: Callable[[Path | None, list[Row], list[str]], AbstractContextManager[WriteTranscript]],
    *,
    attempt: str | None = None,
    approve: Callable[[], None] = lambda: None,
) -> str:
    changed = {f"member {m['name']}": m for m in members if m["role"] == "changed"}

    assignments = _job_names(changed, bool(attempt), evidence)
    diagnostics: list[str] = []
    with present_log(invocation.output_path, members, assignments) as write:
        try:
            inputs = completion_review.snapshot(config, before[0]) if attempt else {}
            cancellation = invocation.cancellation or ReviewCancellation()
            invocation = replace(invocation, timeout_seconds=_assignment_timeout(), cancellation=cancellation)
            if attempt:
                jobs, requirements = _managed_jobs(config, invocation, target, changed, evidence)
            else:
                jobs = _prepare_jobs(config, invocation, target, changed, evidence)
                requirements = {name: _requirements(name, members, evidence) for name in jobs}
            jobs = {name: _prepared_assignment(job, requirements[name]) for name, job in jobs.items()}
            with _assignment_pool(cancellation) as pool:
                tasks = {
                    name: pool.submit(assess, adapter, write, name, job, requirements[name])
                    for name, job in jobs.items()
                }
                reports = _collect_assessments(tasks)
            if attempt and evidence and jobs:
                reports["Documentation"] = _combined_documents(reports, jobs)
            if _stale(config, target, before, changed):
                raise ValueError("Stale snapshot. Retry workspace review.")
            _coordinate(
                config, invocation, target, members, reports, evidence, bool(attempt), adapter, write, diagnostics
            )
            if _stale(config, target, before, changed):
                raise ValueError("Stale snapshot. Retry workspace review.")
        except KeyboardInterrupt:
            diagnostics.append("Workspace review interrupted. No approval issued.")
            raise
        except TemplateError as exc:
            message = f"Coordinator failed preparing review: {exc}"
            diagnostics.append(message)
            raise ValueError(message) from exc
        except Exception as exc:
            diagnostics.append(str(exc))
            raise
        finally:
            for message in diagnostics:
                write("Diagnostics", (message + "\n").encode())
    approve()
    summary = _verdict(config, reports, diagnostics, receipt, target, before, attempt, inputs)
    if attempt:
        scopes = [f"{name}: {json.dumps(m['coverage']['inventory'])}" for name, m in changed.items()]
        summary = "\n".join([*scopes, *(f"{key}: {reports[key]['readiness']}" for key in jobs), summary])
    return summary
