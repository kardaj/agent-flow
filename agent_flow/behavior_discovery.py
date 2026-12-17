"""Independent source scenarios and the author's disposition of each one."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from itertools import batched
from pathlib import Path
from typing import Any

from agent_flow.adapters import codex_review_args
from agent_flow.adapters.agent_cli import AgentCliInvocation
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.defaults import BEHAVIORS_AUTHOR
from agent_flow.doc_refs import Snapshot
from agent_flow.review_schema import TEXT, TEXTS, array_schema, enum_schema, object_schema, validate_report_schema
from agent_flow.storage import write_json
from agent_flow.templates import render_template

INVENTORY = array_schema(object_schema(name=TEXT, evidence=TEXT))
PLAN = object_schema(
    assignments=TEXTS,
    persistence=INVENTORY,
    background=INVENTORY,
    scope_evidence=TEXT,
    decisions=array_schema(object_schema(name=TEXT, evidence=TEXT, kind=enum_schema("threshold", "alternatives"))),
)
PREDICTION = {"scenario": TEXT, "outcome": TEXT, "variation": TEXT, "evidence": TEXT}
SCENARIOS = object_schema(rules=array_schema(object_schema(**PREDICTION)))
STRUCTURAL = object_schema(rules=array_schema(object_schema(**PREDICTION, items=TEXTS, producer=TEXT, consumer=TEXT)))
BOUNDARIES = object_schema(
    rules=array_schema(
        object_schema(
            item=TEXT,
            scenario=TEXT,
            condition=TEXT,
            evidence=TEXT,
            cases=array_schema(
                object_schema(position=enum_schema("below", "at", "above", "alternative"), value=TEXT, outcome=TEXT)
            ),
        )
    )
)
DECISIONS = array_schema(
    object_schema(
        id=TEXT,
        status=enum_schema("added", "corrected", "covered", "merged", "dismissed"),
        home=TEXT,
        reason=TEXT,
        retained_id=TEXT,
    )
)
WORKERS = ("first", "second", "third")
SPECIALISTS = ("persistence", "background")
DECISION_BATCH_SIZE = 16


def _read_only(
    author: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    request: str | None,
    lens: str,
    assignment: Any,
    schema: dict[str, Any],
) -> dict[str, Any]:
    prompt = render_template(
        "prompts/discover-behaviors.md.j2",
        {"lens": lens, "assignment": assignment, "request": request, "limit": len(WORKERS)},
    )
    invocation = replace(
        author,
        args=codex_review_args([], BEHAVIORS_AUTHOR.model, BEHAVIORS_AUTHOR.effort),
        prompt=prompt,
        mode="discover-behaviors",
    )
    result = adapter.review(invocation, schema)
    if result.returncode or result.error or result.log_error:
        raise RuntimeError(f"Discovery {lens} failed: {result.error or result.log_error or result.returncode}")
    validate_report_schema(result.report, schema, label=f"discovery {lens}")
    return {**result.report, "session": result.session_id, "usage": result.usage}


def plan_discovery(author: AgentCliInvocation, adapter: StructuredReviewAdapter, request: str | None) -> dict[str, Any]:
    plan = _read_only(author, adapter, request, "scope", None, PLAN)
    groups = [s.strip() for s in plan["assignments"]]
    if not 1 <= len(groups) <= len(WORKERS) or not all(groups) or len(set(groups)) != len(groups):
        raise ValueError("Expected distinct nonempty discovery assignments within the worker limit")
    if not plan["scope_evidence"].strip():
        raise ValueError("Explain how the structural inventory was determined")
    for lens in (*SPECIALISTS, "decisions"):
        names = set()
        for item in plan[lens]:
            name = item["name"].strip()
            if not name or name in names or not item["evidence"].strip():
                raise ValueError(f"Expected distinct {lens} items with source evidence")
            names.add(name)
    return plan


def _assignments(plan: dict[str, Any]) -> dict[str, Any]:
    assignments: dict[str, Any] = dict(zip(WORKERS, plan["assignments"], strict=False))
    for lens in SPECIALISTS:
        if items := plan.get(lens):
            assignments[lens] = {f"{lens[0].upper()}{i}": item for i, item in enumerate(items, 1)}
    for index, batch in enumerate(batched(enumerate(plan.get("decisions", []), 1), DECISION_BATCH_SIZE), 1):
        assignments[f"decisions{index}"] = {f"D{i}": item for i, item in batch}
    return assignments


def _check_boundaries(assignment: dict[str, Any], rules: list[dict[str, Any]]) -> None:
    if sorted(row["item"] for row in rules) != sorted(assignment):
        raise ValueError(f"Cover each decision exactly once: {', '.join(assignment)}")
    for rule in rules:
        item = rule["item"]
        if not all(rule[key].strip() for key in ("scenario", "condition", "evidence")):
            raise ValueError(f"Missing decision condition, context or evidence for {item}")
        cases = rule["cases"]
        values = {case["value"].strip() for case in cases}
        outcomes = {case["outcome"].strip() for case in cases}
        if "" in values or "" in outcomes or len(values) != len(cases) or len(outcomes) < 2:
            raise ValueError(f"Supply distinct inputs and contrasting outcomes for {item}")
        positions = [case["position"] for case in cases]
        if assignment[item]["kind"] == "threshold":
            if sorted(positions) != ["above", "at", "below"]:
                raise ValueError(f"Check below, at and above the threshold for {item}")
        elif set(positions) != {"alternative"}:
            raise ValueError(f"Expected alternatives for {item}")


def _check_rules(lens: str, assignment: Any, rules: list[dict[str, Any]]) -> None:
    if not rules or any(not v.strip() for rule in rules for k, v in rule.items() if k != "items"):
        raise ValueError(f"Missing scenario or evidence in discovery {lens}")
    if lens in SPECIALISTS:
        covered = {item for rule in rules for item in rule["items"]}
        if any(not rule["items"] for rule in rules) or covered != set(assignment):
            raise ValueError(
                f"{lens} inventory mismatch. Missing {sorted(set(assignment) - covered)}, unknown {sorted(covered - set(assignment))}"
            )


def _named_rule(rule: dict[str, Any], assignment: Any) -> dict[str, Any]:
    if "item" in rule:
        return {**rule, "decision": assignment[rule["item"]]["name"]}
    if "items" in rule:
        return {**rule, "items": [assignment[item]["name"] for item in rule["items"]]}
    return rule


def discover(
    author: AgentCliInvocation, adapter: StructuredReviewAdapter, run: dict[str, Any], checkpoint: Path
) -> None:
    """Keep successful batches across failures. Only the coordinator writes the checkpoint."""
    audit = run.setdefault("discovery", {"batches": {}, "draft": run["step"], "fingerprint": run["fingerprint"]})

    def investigate(lens: str, assignment: Any) -> dict[str, Any]:
        if lens.startswith("decisions"):
            report = _read_only(author, adapter, run["request"], lens, assignment, BOUNDARIES)
            _check_boundaries(assignment, report["rules"])
            return report
        schema = STRUCTURAL if lens in SPECIALISTS else SCENARIOS
        report = _read_only(author, adapter, run["request"], lens, assignment, schema)
        _check_rules(lens, assignment, report["rules"])
        return report

    if "plan" not in audit:
        audit["plan"] = run.pop("structure") if "structure" in run else plan_discovery(author, adapter, run["request"])
        write_json(checkpoint, run)
    batches = audit["batches"]
    assignments = _assignments(audit["plan"])
    with ThreadPoolExecutor(max_workers=len(WORKERS)) as pool:
        futures = {
            pool.submit(investigate, name, group): name for name, group in assignments.items() if name not in batches
        }
        for future in as_completed(futures):
            if not future.exception():
                batches[futures[future]] = future.result()
                write_json(checkpoint, run)
        for future in futures:
            future.result()
    audit["rules"] = {
        f"S{i}.{j}": _named_rule(rule, assignments[name])
        for i, name in enumerate(assignments, 1)
        for j, rule in enumerate(batches[name]["rules"], 1)
    }


def _check_destination(
    row: dict[str, str], by_id: dict[str, dict[str, str]], draft: Snapshot, documents: dict[str, str]
) -> None:
    if row["status"] == "merged":
        retained = by_id.get(row["retained_id"])
        if (
            not retained
            or retained["status"] not in {"added", "covered", "corrected"}
            or retained["home"] != row["home"]
        ):
            raise ValueError(f"{row['id']} needs a retained scenario at the same section")
    elif row.get("retained_id"):
        raise ValueError(f"Only merged scenarios may name a retained ID ({row['id']})")
    if row["status"] != "dismissed":
        page, _, heading = row["home"].partition("#")
        if page not in documents or not heading or heading not in draft.page(page).anchors:
            raise ValueError(f"Missing behavior section for {row['id']}: {row['home']}")


def check_decisions(
    audit: dict[str, Any], decisions: list[dict[str, str]], documents: dict[str, str], fingerprint: str
) -> int:
    if sorted(row["id"] for row in decisions) != sorted(audit["rules"]):
        raise ValueError("Account for every discovery ID exactly once")
    changed = 0
    by_id = {row["id"]: row for row in decisions}
    draft = Snapshot(documents, documents.__getitem__, "agent-flow.config")
    for row in decisions:
        if not row["reason"].strip():
            raise ValueError(f"Explain the evidence for {row['id']}")
        _check_destination(row, by_id, draft, documents)
        changed += row["status"] in {"added", "corrected"}
    if changed and fingerprint == audit["fingerprint"]:
        raise ValueError("Discovery claims changes but the reference is unchanged")
    return changed
