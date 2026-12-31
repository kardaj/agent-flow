"""Collect execution-local history for the managed implementation review."""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.adapters.github import PullRequest
from agent_flow.gate_records import gate_record_lock
from agent_flow.models import CURRENT_DIR, ProjectConfig, ProjectPaths
from agent_flow.storage import check_write_paths, read_json, write_json
from agent_flow.templates import render_template

Row = dict[str, Any]


def record(paths: ProjectPaths) -> Path:
    return paths.gate_dir.parent / "review-scope.json"


def _save(paths: ProjectPaths, state: Row) -> None:
    path = record(paths)
    check_write_paths(paths, path)
    write_json(path, state)


def activate(config: ProjectConfig) -> None:
    roots = (
        [m.root for m in config.workspace.members if m.member.role == "changed"]
        if config.workspace
        else [config.paths.root]
    )
    state: Row = {}
    for root in roots:
        git = SubprocessGitAdapter(root)
        state[str(root.resolve())] = {"activation": git.ref("HEAD") if git.checkout_info() else None}
    _save(config.paths, state)


def _tip(git: SubprocessGitAdapter, pr: Row) -> str | None:
    remote = pr.get("remote")
    tip = pr.get("tip")
    if remote:
        current = git.ref(f"refs/remotes/{remote}/{pr['target']}^{{commit}}")
        if current and (not tip or current != pr.get("tracking")):
            return current
    return git.ref(f"{tip}^{{commit}}") if tip else None


def observe(
    paths: ProjectPaths, root: Path, request: PullRequest, *, remote: str | None = None, tip: str | None = None
) -> None:
    if not request.head_branch or not paths.current.parent.is_dir():
        return
    # Embedded activation exposes CHANGE.md before it saves the baseline.
    # External executions publish their binding only after the baseline is saved.
    with nullcontext() if paths.external else gate_record_lock(paths.current):
        if not (paths.current / "CHANGE.md").is_file():
            return
        path = record(paths)
        check_write_paths(paths, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with gate_record_lock(path):
            _observe(paths, root, request, remote, tip)


def _observe(paths: ProjectPaths, root: Path, request: PullRequest, remote: str | None, tip: str | None) -> None:
    path = record(paths)
    state = read_json(path) if path.exists() else {}
    git = SubprocessGitAdapter(root)
    if git.current_branch() != request.head_branch:
        return
    entry = state.setdefault(str(root.resolve()), {"activation": None})
    old = entry.get("pr", {})
    if request.updated_at < old.get("updated_at", ""):
        return
    identity = {"repo": request.repository, "number": request.number, "branch": request.head_branch}
    same = all(old.get(k) == v for k, v in identity.items())
    if request.state in {"merged", "closed"}:
        retain = same and (not request.base_branch or request.base_branch == old.get("target"))
        entry["pr"] = dict(old if retain else dict(identity, target=request.base_branch), closed=True)
    elif request.base_branch:
        target = request.base_branch
        previous = old if same and old.get("target") == target else {}
        pr = dict(previous, **identity, target=target, closed=False)
        if remote:
            pr.update(remote=remote)
        if tip:
            pr.update(tip=tip, tracking=git.ref(f"refs/remotes/{remote}/{target}") if remote else None)
        head = git.head()
        base_tip = _tip(git, pr)
        if base_tip and (resolved := git.review_base(head, base_tip)):
            pr["last"] = resolved
        entry["pr"] = pr
    else:
        return
    entry["pr"]["updated_at"] = request.updated_at
    if entry["pr"] != old:
        _save(paths, state)


def baseline(config: ProjectConfig, root: Path) -> Row:
    path = record(config.paths)
    state = read_json(path).get(str(root.resolve()), {}) if path.exists() else {}
    git = SubprocessGitAdapter(root)
    details: Row = {"activation": state.get("activation"), "base": None, "source": "local evidence", "limitations": []}
    if not git.checkout_info():
        details["limitations"].append("No local checkout. Inspect the objective and repository directly.")
        return details
    head = details["head"] = git.ref("HEAD^{commit}")
    pr = state.get("pr", {})
    start = state.get("activation")
    base = None
    if head and pr and pr["branch"] == git.current_branch():
        details["pr"] = pr
        if pr.get("closed"):
            if pr.get("last"):
                base = git.ref(pr["last"] + "^{commit}")
            else:
                details["limitations"].append(
                    "No pre-closure PR baseline was recorded. The current target may already include the change."
                )
            details["source"] = "frozen PR merge base"
        else:
            tip = _tip(git, pr)
            base = git.review_base(head, tip) if tip else None
            details["source"] = "PR merge base"
        if not base:
            details["limitations"].append("PR merge base unavailable locally.")
    if not base and start and head and git.ref(start + "^{commit}") and git.contains_commit(head, start):
        base = start
        details["source"] = "activation"
    if not base:
        details["source"] = "local evidence"
        details["limitations"].append(
            "No reliable baseline. Reconstruct coverage from local history, workbook and current sources."
        )
    details["base"] = base
    return details


def fingerprint(config: ProjectConfig, root: Path, member: str = "") -> dict[str, str]:
    """Bind the gate and completion receipt to the effective comparison, including ref-only changes."""
    if not record(config.paths).exists() or not (config.paths.current / "CHANGE.md").is_file():
        return {}
    import hashlib

    scope = baseline(config, root)
    base = scope["base"]
    pr = scope.get("pr", {})
    if base is None and not pr:
        return {}
    comparison = json.dumps([base, pr.get("repo"), pr.get("number"), pr.get("branch"), pr.get("target")])
    return {f"@review-base/{member}": hashlib.sha256(comparison.encode()).hexdigest()}


def unchanged(config: ProjectConfig, root: Path, scope: Row) -> bool:
    current = baseline(config, root)
    return all(scope.get(key) == value for key, value in current.items())


def workflow_path(name: str) -> bool:
    return name.startswith((f"{CURRENT_DIR.as_posix()}/", "changes/briefs/.gates/", ".agent-flow/"))


def exclusions(config: ProjectConfig, root: Path) -> Callable[[str], bool]:
    member = next((m for m in config.workspace.members if m.root == root), None) if config.workspace else None
    if member is None:
        return workflow_path if not config.paths.external else lambda name: name.startswith(".agent-flow/")
    return lambda name: name.startswith(".agent-flow/") or member.owns_workflow_path(name)


def inventory(config: ProjectConfig, root: Path) -> Row:
    details = baseline(config, root)
    if "head" not in details:
        return details
    git = SubprocessGitAdapter(root)
    base = details["base"]
    pr = details.get("pr")
    if pr and base and details["source"] == "PR merge base" and base != pr.get("last"):
        path = record(config.paths)
        with gate_record_lock(path):
            state = read_json(path)
            entry = state.get(str(root.resolve()), {})
            if entry.get("pr") != pr:
                raise ValueError("PR target changed during discovery. Retry implementation review.")
            entry["pr"]["last"] = pr["last"] = base
            _save(config.paths, state)
    excluded = exclusions(config, root)
    details.update({key: [p for p in paths if not excluded(p)] for key, paths in git.review_paths(base).items()})
    return details


ROLES = {
    "Correctness": "Trace intended behavior through production paths and observable outcomes. Challenge concurrent writers, negative paths, cancellation and ordering. Would the regression tests expose a failure?",
    "Architecture": "Trace ownership, lifetime, dependencies and actual costs end to end. Investigate equivalent callers for the same problem, redundant reads and simpler existing alternatives. Explain concrete consequences.",
    "Verification": "Check every commitment against behavior, tests, applicable checklists, guidance, workbook and required artifacts. Identify unsupported claims, omissions and missing failure-path coverage.",
}


def assignment(member: str, role: str) -> str:
    return member if role == "Correctness" else f"{member} {role}"


DESIGN_CHECKS = {
    "Architecture": "Trace sources of truth and recovery costs across owners. For redundant state or other simplification findings, show a concrete consequence and a credible simpler approach that preserves approved behavior. Keep preference alone advisory.",
    "Correctness": "Test the invariant against relevant repeated, concurrent, interrupted or reordered operations and observable partial results. Identify a plausible failing sequence and the regression test that would catch it.",
}


def guidance(role: str, scope: Row) -> str:
    duties = ROLES[role]
    if role in DESIGN_CHECKS:
        principles = render_template("partials/design-principles.md.j2", {})
        duties += f"\n\n{principles}\n\n{DESIGN_CHECKS[role]}"
    return f"""
Managed review role: {role}
{duties}
Independently assess the whole active brief against the current repository. The cumulative inventory is a discovery aid. Follow unchanged consumers and dependencies, relevant pre-activation code and requirements without edits. Distinguish unrelated branch work. Recheck earlier findings and dispositions in the workbook without narrowing review to the latest fix. Consult local history for incremental changes. Explain limitations and block if material coverage remains uncertain.
Local inventory: {json.dumps(scope, sort_keys=True)}
"""
