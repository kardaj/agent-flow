"""One read-only provider proposal per clone, with coordinator-owned choice protection."""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

from agent_flow.adapters import PROVIDERS, claude_review_args, reject_review_arguments, resolve_provider
from agent_flow.adapters.agent_cli import AgentCliInvocation
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.catalog_runs import diagnostic
from agent_flow.config import config_from_data, config_help
from agent_flow.documentation import resolve
from agent_flow.overlays import expand, flatten
from agent_flow.review_schema import TEXT, TEXTS, object_schema, validate_report_schema
from agent_flow.templates import render_template
from agent_flow.trunk import Snapshot
from agent_flow.workflow import adapter_settings, documentation_plan

SCHEMA = object_schema(configuration=TEXT, decisions=TEXTS)


def decision_diagnostics(decisions: list[str]) -> list[dict]:
    # Only repeat known schema names, never provider prose or source excerpts.
    keys = {
        f"{table['table']}.{field}" for table in config_help()["extension_points"] for field in table.get("fields", {})
    }
    keys.update(table["table"] for table in config_help()["extension_points"])
    messages = []
    for number, decision in enumerate(decisions, 1):
        field = decision if decision in keys else "project settings"
        messages.append(
            diagnostic(
                "unresolved_decision",
                "provider",
                f"Decision {number}: confirm {field} in the shared configuration before retrying.",
            )
        )
    return messages


def propose(
    snapshot: Snapshot, saved: dict, provider: str | None, adapter: StructuredReviewAdapter, row: dict
) -> dict | None:
    config = config_from_data(snapshot.root, {k: saved[k] for k in ("adapters", "review") if k in saved})
    name = resolve_provider(provider, os.environ, config)
    if name == "claude":
        # A proposal can bootstrap a project before it has any reviewer settings.
        command, extra, _ = adapter_settings(config, name)
        reject_review_arguments(extra, name, {"--json-schema"})
        settings = config.review.claude
        args = claude_review_args(extra, settings.model, settings.effort)
    else:
        plan = documentation_plan(config, name)
        command, args = plan["command"], plan["args"]
    prompt = render_template(
        "prompts/configure-proposal.md.j2",
        {
            "repository": snapshot.repository.key,
            "trunk": snapshot.repository.trunk,
            "revision": snapshot.revision,
            "saved": json.dumps({k: v for k, v in saved.items() if k not in ("adapters", "review")}, default=str),
            "help": json.dumps(config_help()["extension_points"], default=str),
            "agent_cli": "agent-flow agent",
        },
    )
    invocation = AgentCliInvocation(
        name,
        command,
        args,
        prompt,
        "configure",
        prompt_via_stdin=PROVIDERS[name].prompt_via_stdin,
        cwd=snapshot.root,
        timeout_seconds=1800,
    )
    result = adapter.review(invocation, SCHEMA)
    if result.error or result.returncode:
        raise RuntimeError("Provider failed or returned malformed output. Check provider access and retry.")
    try:
        validate_report_schema(result.report, SCHEMA, label="Configuration proposal")
    except ValueError as exc:
        raise ValueError("Malformed proposal. Expected configuration and decisions.") from exc
    if result.report["decisions"]:
        row["errors"].extend(decision_diagnostics(result.report["decisions"]))
        return None
    try:
        data = tomllib.loads(result.report["configuration"])
    except tomllib.TOMLDecodeError as exc:
        raise ValueError("Malformed TOML proposal. Retry configuration.") from exc
    if not isinstance(data.get("project"), dict) or not all(data["project"].get(k) for k in ("name", "flavor")):
        raise ValueError("Incomplete proposal. Supply project name and flavor.")
    return data


def conflicts(saved: dict, embedded: dict, row: dict) -> None:
    other = flatten(embedded)
    for key, value in flatten(saved).items():
        if key in other and other[key] != value:
            row["findings"].append(
                diagnostic(
                    "embedded_conflict", "inspect", f"Preserving saved {'.'.join(key)} despite embedded disagreement."
                )
            )


def preserve(saved: dict, proposal: dict, root: Path) -> dict:
    # A proposal cannot install an executable or change how the next provider is launched.
    values = flatten({k: v for k, v in proposal.items() if k not in ("adapters", "review", "alignment_review")})
    for key, value in flatten(saved).items():
        if key[0] != "canonical_docs" and key[2:3] != ("canonical_docs",):
            values[key] = value
    merged = expand(values)
    for scope in [merged, *merged.get("components", {}).values()]:
        if "canonical_docs" in scope:
            raise ValueError("Proposal must migrate legacy documentation.")
    verify_legacy(saved, merged, root)
    for name, component in saved.get("components", {}).items():
        verify_legacy(component, merged["components"][name], root)
    return merged


def verify_legacy(saved: dict, merged: dict, root: Path) -> None:
    groups = saved.get("canonical_docs", {})
    if not groups:
        return
    entries = resolve(root, merged, "")
    paths = {path for group in groups.values() for path in group["paths"]}
    missing = sorted(path for path in paths if not entries.get(path, {}).get("label"))
    if missing:
        raise ValueError(f"Resolve missing standing authority for legacy paths {missing} before retrying.")
    if (
        groups.get("testing", {}).get("paths")
        and not merged.get("test_review")
        and not any(entry.get("label") == "testing" for entry in entries.values())
    ):
        raise ValueError("Preserve active test-design review when migrating legacy guidance.")


def redacted_diff(before: dict, after: dict) -> str:
    old, new = flatten(before), flatten(after)
    return "\n".join(
        f"{prefix} {'.'.join(key)} = [redacted]"
        for key in sorted(old.keys() | new.keys())
        if old.get(key) != new.get(key)
        for prefix, source in (("-", old), ("+", new))
        if key in source
    )
