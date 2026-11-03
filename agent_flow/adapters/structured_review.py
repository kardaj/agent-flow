"""Provider event streams behind a dedicated final-review-result boundary."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, BinaryIO, Callable, Protocol

from agent_flow.adapters.agent_cli import (
    AgentCliCommandNotFoundError,
    AgentCliInvocation,
    _feed_review_prompt,
    _open_review_log,
    resolve_executable,
)
from agent_flow.user_settings import provider_environment


@dataclass(frozen=True)
class StructuredReviewResult:
    returncode: int
    report: Any = None
    session_id: str | None = None
    error: str | None = None
    log_error: str | None = None


TranscriptOpener = Callable[[Path, bool], BinaryIO]


class StructuredReviewAdapter(Protocol):
    def review(
        self, invocation: AgentCliInvocation, schema: dict[str, Any], *, verbose: bool = False, append: bool = False
    ) -> StructuredReviewResult:
        """Run a reviewer and return only its final structured result; `append` extends an existing transcript."""


class ReviewEvents:
    """Safe shared interpretation of provider events, independent of transport."""

    def __init__(self, provider: str) -> None:
        self.provider = provider
        self.session_id: str | None = None
        self.report: Any = None
        self.last_message: str | None = None
        self.completed = False
        self.error: str | None = None

    def accept(self, line: bytes) -> None:
        try:
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError("event must be an object")
            if self.provider == "codex":
                self._codex(event)
            else:
                self._claude(event)
        except (ValueError, TypeError, KeyError) as exc:
            self.error = f"invalid {self.provider} review event: {exc}"

    def _codex(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "thread.started":
            self.session_id = event.get("thread_id")
        elif kind == "item.completed":
            item = event.get("item", {})
            if isinstance(item, dict) and item.get("type") == "agent_message":
                self.last_message = item.get("text")
        elif kind == "turn.completed":
            self.completed = True
            self.report = json.loads(self.last_message or "")
        elif kind == "turn.failed":
            self.error = "Codex review turn failed"

    def _claude(self, event: dict[str, Any]) -> None:
        if event.get("session_id"):
            self.session_id = event["session_id"]
        if event.get("type") == "result":
            self.completed = True
            if event.get("is_error") or event.get("subtype") != "success":
                self.error = "Claude review result failed"
            else:
                self.report = event.get("structured_output")

    def result(self, returncode: int, log_error: str | None) -> StructuredReviewResult:
        error = self.error
        if returncode:
            error = f"configured reviewer exited with status {returncode}"
        elif not self.completed or self.report is None:
            error = error or "reviewer did not return a final structured report"
        return StructuredReviewResult(returncode, self.report, self.session_id, error, log_error)


def structured_output_args(adapter: str, schema: dict[str, Any], directory: Path) -> list[str]:
    """Return the provider flags that request output matching `schema`; Codex reads it from a file in `directory`."""

    if adapter == "codex":
        path = directory / "schema.json"
        path.write_text(json.dumps(schema))
        return ["--json", "--output-schema", str(path)]
    return ["--json-schema", json.dumps(schema)]


class SubprocessStructuredReviewAdapter:
    """Drain both streams without exposing exploration output by default."""

    def __init__(self, log_opener: TranscriptOpener | None = None) -> None:
        self._log_opener = log_opener or _open_review_log

    def review(
        self, invocation: AgentCliInvocation, schema: dict[str, Any], *, verbose: bool = False, append: bool = False
    ) -> StructuredReviewResult:
        if resolve_executable(invocation.command, invocation.cwd) is None:
            raise AgentCliCommandNotFoundError(invocation.command)
        environment = provider_environment(invocation.adapter)
        with tempfile.TemporaryDirectory(prefix="agent-flow-review-") as directory:
            args = [*invocation.args, *structured_output_args(invocation.adapter, schema, Path(directory))]
            invocation = replace(invocation, args=args)
            log = self._log_opener(invocation.output_path, append) if invocation.output_path is not None else None
            sink = _Transcript(log, verbose)
            try:
                return self._run(invocation, sink, environment)
            finally:
                sink.close()

    def _run(self, invocation: AgentCliInvocation, sink: _Transcript, env: dict[str, str]) -> StructuredReviewResult:
        events = ReviewEvents(invocation.adapter)
        try:
            with subprocess.Popen(
                invocation.command_line(),
                cwd=invocation.cwd,
                env=env,
                stdin=subprocess.PIPE if invocation.prompt_via_stdin else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            ) as process:
                assert process.stdout is not None and process.stderr is not None

                def drain_stderr() -> None:
                    assert process.stderr is not None
                    while chunk := os.read(process.stderr.fileno(), 65536):
                        sink.write(chunk)

                stderr_thread = threading.Thread(target=drain_stderr)
                stderr_thread.start()
                feeder = None
                if invocation.prompt_via_stdin:
                    assert process.stdin is not None
                    feeder = threading.Thread(target=_feed_review_prompt, args=(process.stdin, invocation.prompt))
                    feeder.start()
                for line in process.stdout:
                    sink.write(line)
                    if line.strip():
                        events.accept(line)
                if feeder is not None:
                    feeder.join()
                stderr_thread.join()
                returncode = process.wait()
        except FileNotFoundError as exc:
            raise AgentCliCommandNotFoundError(invocation.command) from exc
        sink.close()
        return events.result(returncode, sink.error)


class _Transcript:
    def __init__(self, log: BinaryIO | None, verbose: bool) -> None:
        self.log = log
        self.verbose = verbose
        self.error: str | None = None
        self.lock = threading.Lock()

    def write(self, chunk: bytes) -> None:
        with self.lock:
            if self.verbose:
                sys.stderr.buffer.write(chunk)
                sys.stderr.buffer.flush()
            if self.log is not None and self.error is None:
                try:
                    if self.log.write(chunk) != len(chunk):
                        raise OSError("incomplete review transcript write")
                    self.log.flush()
                except OSError as exc:
                    self.error = str(exc)

    def close(self) -> None:
        with self.lock:
            if self.log is not None:
                try:
                    self.log.close()
                except OSError as exc:
                    self.error = self.error or str(exc)
                self.log = None
