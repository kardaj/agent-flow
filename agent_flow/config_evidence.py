"""Local review evidence for registered projects, including workspace members."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from agent_flow.models import ProjectConfig, ProjectPaths
from agent_flow.overlays import Layers, Values, checked, expand, fingerprint, runtime_values
from agent_flow.storage import read_json
from agent_flow.workspace_records import workspace_records


def evidence(config: ProjectConfig) -> list[dict]:
    items = [(m.member.repository, m.config) for m in config.workspace.members] if config.workspace else [("", config)]
    return [
        {**Layers(c.paths).identity, "member": member, "root": str(c.paths.root), "hash": fingerprint(c.effective_data)}
        for member, c in items
        if c and c.effective_data is not None
    ]


def context_record(config: ProjectConfig) -> dict:
    contexts = evidence(config)
    return {"configuration_contexts": contexts} if contexts else {}


def hashes(items: list[dict]) -> list[str]:
    if not isinstance(items, list) or not all(
        isinstance(item, dict) and isinstance(item.get("hash"), str) for item in items
    ):
        return ["invalid"]
    return [item["hash"] for item in items]


def project_remotes(paths: ProjectPaths) -> set[str]:
    assert paths.project_store
    record = paths.project_store / "project.json"
    return set(read_json(record)["remotes"]) if record.exists() else {paths.remote}


def _input_digest(path: Path) -> str:
    try:
        return fingerprint(path.read_bytes().hex())
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unavailable"


def _context_impact(item: dict, paths: ProjectPaths, replacements: dict[Path, Values], inputs: dict) -> str:
    try:
        context = replace(
            paths,
            root=Path(item["root"]),
            branch=item["branch"],
            checkout_id=item["checkout"],
            execution_id=item["execution"],
            workspace_id=item["workspace"],
        )
        if not context.root.is_dir():
            return "unavailable"
        layers = Layers(context)
        inputs.update({str(f): _input_digest(f) for f in layers.files.values()})
        updates = {scope: replacements[path] for scope, path in layers.files.items() if path in replacements}
        values, sources = layers.resolve(updates)
        try:
            config = checked(context.root, expand(values), sources)
            if fingerprint(expand(runtime_values(config, values))) != item["hash"]:
                return "stale"
        except ValueError:
            return "stale"
        return "unaffected"
    except (KeyError, TypeError, ValueError, OSError, RuntimeError):
        return "unavailable"


CONTEXT_FIELDS = ("project", "workspace", "member", "checkout", "root", "branch", "execution")


def _gate_contexts(file: Path, paths: ProjectPaths, replacements: dict[Path, Values], inputs: dict) -> list[dict]:
    try:
        contexts = read_json(file).get("configuration_contexts", [])
        return [
            {
                **{key: item.get(key) if isinstance(item.get(key), str) else None for key in CONTEXT_FIELDS},
                "gate": str(file),
                "status": _context_impact(item, paths, replacements, inputs),
            }
            for item in contexts
            if item["project"] == paths.project_id
        ]
    except (KeyError, TypeError, ValueError, OSError):
        return []


def _gate_impact(rows: list[dict]) -> str:
    outcomes = {row["status"] for row in rows}
    if "stale" in outcomes:
        return "stale"
    return "unaffected" if outcomes == {"unaffected"} else "unavailable"


def impact(paths: ProjectPaths, replacements: dict[Path, Values]) -> dict:
    assert paths.work_home and paths.local_state
    remotes = project_remotes(paths)
    workspaces = [
        w for w in workspace_records(paths.work_home) if any("github.com/" + m.repository in remotes for m in w.members)
    ]
    inputs = {str(w.record): _input_digest(w.record) for w in workspaces}
    gates = {}
    contexts = []
    for state in [paths.local_state, *[w.state for w in workspaces]]:
        for pattern in ("brief-gates/*.json", "executions/*/gates/*.json", "checkouts/*/*/gates/*.json"):
            for file in sorted(state.glob(pattern)):
                inputs[str(file)] = _input_digest(file)
                rows = _gate_contexts(file, paths, replacements, inputs)
                contexts.extend(rows)
                gates[str(file)] = _gate_impact(rows)
    return {
        "workspaces": [w.id for w in workspaces],
        "gates": gates,
        "contexts": contexts,
        "input_hash": fingerprint(inputs),
        "other_machines": "Gates on other machines are rechecked when used.",
    }
