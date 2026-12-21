"""Checkout-local execution bindings and portable work records for stealth mode."""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from agent_flow.brief import read_brief, resolve_brief_path, validate_brief, write_brief
from agent_flow.models import ProjectConfig
from agent_flow.storage import check_write_paths, read_json, workflow_lock, write_json


class BriefReviewRequiredError(ValueError):
    """Activation needs a fresh independent brief review."""


def hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def timestamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def require_stealth(config: ProjectConfig) -> None:
    if not config.paths.external:
        raise ValueError("execution commands require stealth mode; embedded mode retains its current change workflow")


def execution_record(config: ProjectConfig) -> dict | None:
    if not config.paths.execution_id:
        return None
    return read_json(config.paths.current / "execution.json")


def require_execution_branch(config: ProjectConfig) -> None:
    """Explicit selection permits inspection and rebind, not work on another branch."""
    record = execution_record(config)
    if record is not None and (not config.paths.branch or record.get("branch") != config.paths.branch):
        raise ValueError("execution belongs to a different branch; rebind it before continuing work")


def brief_changed(config: ProjectConfig) -> bool:
    record = execution_record(config)
    if record is None:
        return False
    source = config.paths.briefs / record["brief_file"]
    snapshot = config.paths.current / "CHANGE.md"
    return any(not path.is_file() or hash_file(path) != record["brief_hash"] for path in (source, snapshot))


def checked_source(config: ProjectConfig, target: str) -> Path:
    from agent_flow.workflow import gate_status

    source = resolve_brief_path(config, target)
    if source.parent != config.paths.briefs:
        raise ValueError("implementation requires a canonical brief from this project's brief store")
    if read_brief(source).status != "todo":
        raise ValueError("only a todo brief can be activated")
    validation = validate_brief(config, source)
    if not validation.ok:
        raise ValueError(f"brief validation failed: {validation.to_dict()}")
    if gate_status(config, "brief-review", source)["state"] != "QUALITY_GATE_FRESH":
        raise BriefReviewRequiredError("fresh ready brief quality gate is required before implementation")
    return source


def require_implementation_execution(config: ProjectConfig) -> None:
    """Keep implementation on the owned, active, reviewed execution."""
    require_execution_branch(config)
    record = execution_record(config)
    if record and (record["status"] != "active" or brief_changed(config)):
        raise ValueError("execution is paused or its brief changed; resume or review and adopt before implementation")


def start_execution(config: ProjectConfig, target: str) -> dict:
    from agent_flow.workflow import _ensure_workbook, _gate_record_path, current, launch_plan

    paths = config.paths
    require_stealth(config)
    if not paths.branch:
        raise ValueError(
            "starting an execution requires a named branch; detached HEAD can select an existing execution explicitly"
        )
    assert paths.local_state and paths.project_store and paths.binding
    with workflow_lock(config, "execution"):
        if paths.binding.exists():
            raise ValueError("this checkout and branch already have an execution; finish or abandon it first")
        source = checked_source(config, target)
        execution_id = uuid4().hex
        directory = paths.project_store / "executions" / execution_id
        local = paths.local_state / "executions" / execution_id
        next_paths = replace(
            paths,
            execution_id=execution_id,
            current=directory,
            gate_dir=local / "gates",
            artifacts_registry=directory / "artifacts.json",
        )
        active = replace(config, paths=next_paths)
        try:
            directory.mkdir(parents=True, exist_ok=False)
            shutil.copyfile(source, directory / "CHANGE.md")
            write_json(
                directory / "execution.json",
                {
                    "schema_version": 1,
                    "id": execution_id,
                    "brief_id": read_brief(source).id,
                    "brief_file": source.name,
                    "brief_hash": hash_file(source),
                    "status": "active",
                    "branch": paths.branch,
                    "started_at": timestamp(),
                },
            )
            if config.workflow.workbook_required_for_managed_changes:
                _ensure_workbook(active)
            write_json(
                local / "owner.json",
                {"checkout_id": paths.checkout_id, "root": str(paths.root), "branch": paths.branch},
            )
            next_paths.gate_dir.mkdir(parents=True, exist_ok=True)
            from agent_flow import review_scope

            review_scope.activate(active)
            shutil.copyfile(
                _gate_record_path(config, "brief-review", source), next_paths.gate_dir / "brief-review.json"
            )
            result = {
                "current": current(active),
                "source_brief": str(source),
                "git_action": "not_mutated",
                "agent_launch": launch_plan(active, directory / "CHANGE.md"),
            }
            write_json(paths.binding, {"execution_id": execution_id})
            return result
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            shutil.rmtree(local, ignore_errors=True)
            raise


def update_execution(config: ProjectConfig, action: str) -> dict:
    require_stealth(config)
    if action != "rebind":
        require_execution_branch(config)
    paths = config.paths
    assert paths.local_state and paths.binding
    with workflow_lock(config, "execution"):
        record = execution_record(config)
        if record is None:
            raise ValueError("no execution selected")
        if action == "adopt":
            from agent_flow.workflow import _gate_record_path

            source = checked_source(config, record["brief_file"])
            shutil.copyfile(source, paths.current / "CHANGE.md")
            record["brief_hash"] = hash_file(source)
            shutil.copyfile(_gate_record_path(config, "brief-review", source), paths.gate_dir / "brief-review.json")
        elif action == "rebind":
            _rebind(config, record)
        else:
            _transition(config, record, action)
        record["updated_at"] = timestamp()
        write_json(paths.current / "execution.json", record)
        return record


def _unbind(config: ProjectConfig) -> None:
    paths = config.paths
    assert paths.local_state
    for binding in (paths.local_state / "checkouts" / paths.checkout_id).glob("*/binding.json"):
        if read_json(binding).get("execution_id") == paths.execution_id:
            check_write_paths(paths, binding)
            binding.unlink()


def _rebind(config: ProjectConfig, record: dict) -> None:
    paths = config.paths
    assert paths.binding
    if not paths.branch:
        raise ValueError("rebind requires a named branch")
    if paths.binding.exists() and read_json(paths.binding).get("execution_id") != paths.execution_id:
        raise ValueError("this branch already has a different execution")
    _unbind(config)
    record["branch"] = paths.branch
    write_json(paths.binding, {"execution_id": paths.execution_id})


def _transition(config: ProjectConfig, record: dict, action: str) -> None:
    from agent_flow.workflow import gate_status

    states = {"pause": "paused", "resume": "active", "abandon": "abandoned", "finish": "completed"}
    if action not in states:
        raise ValueError(f"unknown execution action: {action}")
    if action == "finish":
        if brief_changed(config):
            raise ValueError("brief changed; review and adopt its current revision before finishing")
        adopted = config.paths.current / "CHANGE.md"
        status = gate_status(config, "implementation-review", adopted)
        reviewed = Path((status["record"] or {}).get("target") or "")
        if not reviewed.is_absolute():
            reviewed = config.paths.root / reviewed
        # An ad hoc objective records its own target in the same gate; it never completes the adopted brief.
        if status["state"] != "QUALITY_GATE_FRESH" or reviewed.resolve() != adopted.resolve():
            raise ValueError("a fresh implementation review of the adopted brief is required before finishing")
    record["status"] = states[action]
    if action in {"finish", "abandon"}:
        record["finished_at"] = timestamp()
        _unbind(config)


def close_brief(config: ProjectConfig, target: str) -> dict:
    require_stealth(config)
    paths = config.paths
    assert paths.project_store and paths.local_state
    with workflow_lock(config, "execution"):
        source = resolve_brief_path(config, target)
        check_write_paths(paths, source)
        if source.parent != paths.briefs:
            raise ValueError("close requires a canonical brief")
        brief = read_brief(source)
        attempts = [read_json(path) for path in (paths.project_store / "executions").glob("*/execution.json")]
        if not any(
            record.get("brief_file") == source.name
            and record.get("status") == "completed"
            and record.get("brief_hash") == hash_file(source)
            for record in attempts
        ):
            raise ValueError("closing requires a completed execution of the current brief revision")
        brief.frontmatter["status"] = "done"
        brief.frontmatter["finished_at"] = timestamp()
        write_brief(brief)
        return {"brief": str(source), "status": "done"}
