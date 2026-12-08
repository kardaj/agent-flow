"""Reconcile validated inline findings while preserving the original review bundles."""

import json
from pathlib import Path

from agent_flow.templates import render_template

DECISION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["groups"],
    "properties": {
        "groups": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["ids", "keep", "body"],
                "properties": {
                    "ids": {"type": "array", "items": {"type": "integer"}},
                    "keep": {"type": "boolean"},
                    "body": {"type": "string"},
                },
            },
        }
    },
}


def prepare(work: Path, keys: list[str]) -> list[dict]:
    candidates: list[dict] = []
    for key in keys:
        bundle = work / key / "bundle"
        findings = json.loads((bundle / "review.json").read_text())["findings"]
        for index, finding in enumerate(findings):
            candidates.append({"id": len(candidates), "pass": key, "index": index, "finding": finding})
    if candidates:
        root = work / "finalizer"
        inputs = root / "input"
        inputs.mkdir(parents=True)
        (root / "bundle").mkdir()
        diff = (work / keys[0] / "bundle/inputs/review.diff").read_text()
        prompt = render_template(
            "partials/pr-review-finalize.md.j2", {"candidates": json.dumps(candidates), "diff": diff}
        )
        (inputs / "prompt.md").write_text(prompt)
        (inputs / "review-output.schema.json").write_text(json.dumps(DECISION_SCHEMA))
    return candidates


def parse_group(group: dict) -> tuple[list[int], bool, str]:
    if not isinstance(group, dict) or set(group) != {"ids", "keep", "body"}:
        raise ValueError("Invalid finalizer decision")
    ids, keep, body = group["ids"], group["keep"], group["body"]
    if not isinstance(ids, list) or not ids or type(keep) is not bool or not isinstance(body, str):
        raise ValueError("Invalid finalizer group")
    if (not keep and len(ids) != 1) or (body and (len(ids) == 1 or not body.strip() or len(body) > 3000)):
        raise ValueError("Invalid finalizer merge")
    return ids, keep, body


def save_decisions(work: Path, keys: list[str], candidates: list[dict], result: dict) -> None:
    selected: dict[str, dict[int, str]] = {key: {} for key in keys}
    seen: set[int] = set()
    if not isinstance(result, dict) or not isinstance(result.get("groups"), list):
        raise ValueError("Invalid finalizer result")
    for group in result["groups"]:
        ids, keep, body = parse_group(group)
        for identifier in ids:
            if type(identifier) is not int or not 0 <= identifier < len(candidates) or identifier in seen:
                raise ValueError("Unknown or repeated finalizer candidate")
            seen.add(identifier)
        if keep:
            lead = candidates[ids[0]]
            selected[lead["pass"]][lead["index"]] = body
    if len(seen) != len(candidates):
        raise ValueError("Finalizer did not account for every candidate")
    for key, findings in selected.items():
        (work / key / "bundle/selected-findings.json").write_text(json.dumps(findings))
