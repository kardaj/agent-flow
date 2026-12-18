"""Independent checks of the consolidated reference before reader review."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from agent_flow.adapters.agent_cli import AgentCliInvocation
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.behavior_discovery import WORKERS, investigate_read_only
from agent_flow.review_schema import TEXT, TEXTS, array_schema, enum_schema, object_schema

ARCHIVE = object_schema(search=TEXT, sections=array_schema(object_schema(source=TEXT, responsibility=TEXT)))
FINDINGS = array_schema(object_schema(passage=TEXT, counterexample=TEXT, evidence=TEXT, correction=TEXT))
FACTS = object_schema(checks=TEXT, findings=FINDINGS, advisories=TEXTS)
RECHECK = object_schema(
    checks=TEXT,
    findings=FINDINGS,
    advisories=TEXTS,
    rechecks=array_schema(
        object_schema(id=TEXT, status=enum_schema("resolved", "refuted", "advisory", "open"), evidence=TEXT)
    ),
)
MIGRATION = object_schema(
    checks=TEXT,
    findings=FINDINGS,
    advisories=TEXTS,
    sections=array_schema(
        object_schema(
            id=TEXT,
            status=enum_schema("migrated", "retained", "redirected", "obsolete", "unresolved"),
            evidence=TEXT,
        )
    ),
)


def inventory_documents(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, request: str | None
) -> dict[str, Any]:
    report = investigate_read_only(author, adapter, request, "archive", None, ARCHIVE, template="audit-behaviors")
    sections = report["sections"]
    sources = {row["source"].strip() for row in sections}
    if (
        not report["search"].strip()
        or "" in sources
        or len(sources) != len(sections)
        or any(not row["responsibility"].strip() for row in sections)
    ):
        raise ValueError(
            "Explain the documentation search and give each legacy section a distinct source and responsibility"
        )
    report["sections"] = {f"L{i}": row for i, row in enumerate(sections, 1)}
    return report


def _recheck(
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    run: dict[str, Any],
    lens: str,
    prior: dict[str, Any],
    scope: str,
) -> dict[str, Any]:
    feedback = run.get("audit_feedback", {})
    step = feedback.get("step")
    previous = run["audits"][step][lens]["findings"] if step else []
    pending = {item.get("id", f"{lens}-{len(run['audits'])}-{i}"): item for i, item in enumerate(previous, 1)}
    assignment = {
        "scope": scope,
        "pending": pending,
        "repairs": feedback.get("findings", prior.get("report", {}).get("findings", [])),
    }
    report = investigate_read_only(
        author,
        adapter,
        run["request"],
        "recheck" + lens,
        assignment,
        RECHECK if pending else FACTS,
        template="recheck-behaviors",
    )
    rows = report.get("rechecks", [])
    if sorted(row["id"] for row in rows) != sorted(pending) or any(not row["evidence"].strip() for row in rows):
        raise ValueError(f"{lens} must recheck each open finding exactly once with evidence")
    for row in rows:
        if row["status"] == "open":
            report["findings"].append({**pending[row["id"]], "id": row["id"], "recheck": row["evidence"]})
        elif row["status"] == "advisory":
            report["advisories"].append(f"{row['id']}: {row['evidence']}")
    return report


def verify_reference(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, run: dict[str, Any], prior: dict[str, Any]
) -> dict[str, Any]:
    discovery = run["discovery"]
    assignments: dict[str, Any] = {"migration": run["archive"]["sections"]}
    for domain, scope in zip(WORKERS, discovery["plan"]["assignments"], strict=False):
        assignments[f"facts{domain}"] = {
            "scope": scope,
            "probes": [
                {"case": rule["scenario"], "source": rule["evidence"]}
                for rule in discovery["rules"].values()
                if rule["domain"] == domain
            ],
        }

    def review(lens: str) -> dict[str, Any]:
        migration = lens == "migration"
        follow_up = "audit_feedback" in run or bool(prior)
        if follow_up:
            scope = "migration and navigation" if migration else assignments[lens]["scope"]
            result = _recheck(author, adapter, run, lens, prior, scope)
        else:
            result = investigate_read_only(
                author,
                adapter,
                run["request"],
                lens,
                assignments[lens],
                MIGRATION if migration else FACTS,
                template="audit-behaviors",
            )
        if (
            not result["checks"].strip()
            or any(not item.strip() for item in result["advisories"])
            or any(not value.strip() for finding in result["findings"] for value in finding.values())
        ):
            raise ValueError(f"{lens} requires concrete checks and complete findings")
        if migration and not follow_up:
            rows = result["sections"]
            if sorted(row["id"] for row in rows) != sorted(assignments[lens]) or any(
                not row["evidence"].strip() for row in rows
            ):
                raise ValueError("Account for every legacy section exactly once with evidence")
            if any(row["status"] == "unresolved" for row in rows) and not result["findings"]:
                raise ValueError("Unresolved legacy sections require migration findings")
        return result

    with ThreadPoolExecutor(max_workers=len(WORKERS)) as pool:
        return dict(zip(assignments, pool.map(review, assignments), strict=True))
