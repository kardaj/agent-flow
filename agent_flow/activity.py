"""Short factual entries for agent publication and watch commands."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ContextManager, TextIO
from uuid import uuid4

from agent_flow.executions import require_execution_branch
from agent_flow.models import ProjectConfig
from agent_flow.storage import check_write_paths
from agent_flow.workflow import _ensure_workbook

ActivityOpener = Callable[[Path], ContextManager[TextIO]]


def open_activity(path: Path) -> TextIO:
    return path.open("a", encoding="utf-8")


def activity_destination(config: ProjectConfig, target: Path | None) -> Path | None:
    directory = config.paths.current
    brief = directory / "CHANGE.md"
    if target is not None and target.resolve() != brief.resolve():
        target = target.resolve(strict=True)
        if not target.is_file() or not target.is_relative_to(directory.resolve()):
            raise ValueError("the ad hoc activity target must be a file in the resolved workflow workspace")
        destination = target.with_name(target.name + ".activity.md")
    elif brief.is_file():
        require_execution_branch(config)
        destination = directory / "WORKBOOK.md"
    elif target is None:
        return None
    else:
        raise ValueError("managed activity target is missing")

    check_write_paths(config.paths, destination)
    if destination.is_symlink():
        raise ValueError("activity destination cannot be a symbolic link")
    return destination


@dataclass(frozen=True)
class ActivityLog:
    path: Path | None
    record: Callable[[str], None]

    def __call__(self, message: str) -> None:
        self.record(message)


@contextmanager
def activity(
    config: ProjectConfig, command: str, destination: Path | None, opener: ActivityOpener, warn: Callable[[str], None]
) -> Iterator[ActivityLog]:
    """Keep the original file open so a background watch cannot append to a replacement brief."""
    if destination is None:
        yield ActivityLog(None, lambda _: None)
        return
    run = uuid4().hex[:12]
    stack = ExitStack()
    try:
        try:
            if destination == config.paths.current / "WORKBOOK.md":
                _ensure_workbook(config)
            file = stack.enter_context(opener(destination))
        except OSError as exc:
            warn(f"Could not open {command} activity: {exc}")
            file = None

        def record(message: str) -> None:
            if file is None:
                return
            stamp = datetime.now().astimezone().isoformat(timespec="seconds")
            try:
                file.write(f"\n### {stamp} - activity: {command} ({run})\n\n{' '.join(message.splitlines())}\n")
                file.flush()
            except OSError as exc:
                warn(f"Could not record {command} activity: {exc}")

        record("Started.")
        try:
            yield ActivityLog(destination, record)
        except Exception as exc:
            # External program diagnostics can contain authenticated remote URLs.
            record(str(exc) if isinstance(exc, ValueError) else f"Failed ({type(exc).__name__}); see command output.")
            raise
    finally:
        try:
            stack.close()
        except OSError as exc:
            warn(f"Could not close {command} activity: {exc}")


def watch_result(report: dict[str, Any]) -> str:
    if "members" in report:
        return " | ".join(
            watch_result(row["summary"]) if row["summary"] else f"{row['repository']}: pending"
            for row in report["members"]
        ) + (" (watch timed out)" if report["timed_out"] else "")
    request = report.get("pull_request")
    pr = f" PR #{request['number']}" if request else ""
    feedback = (
        " | feedback received " + " ".join(row["url"] for row in report["comments"]) if report.get("comments") else ""
    )
    return f"{report['repository']} {report['branch']}: {report['status']}, head {report['head'] or 'unknown'}{pr}.{feedback}"
