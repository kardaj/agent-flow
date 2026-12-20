"""Provider event streams behind a dedicated final-review-result boundary."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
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
    usage: dict[str, int] | None = None


TranscriptOpener = Callable[[Path, bool], BinaryIO]


class StructuredReviewAdapter(Protocol):
    def review(
        self,
        invocation: AgentCliInvocation,
        schema: dict[str, Any],
        *,
        verbose: bool = False,
        append: bool = False,
        prefix: str | None = None,
    ) -> StructuredReviewResult:
        """Run a reviewer and return only its final structured result; `append` extends an existing transcript and
        `prefix` labels each verbose stderr line, so concurrent reviewers stay distinguishable."""


class ReviewEvents:
    """Safe shared interpretation of provider events, independent of transport."""

    def __init__(self, provider: str) -> None:
        self.provider = provider
        self.session_id: str | None = None
        self.report: Any = None
        self.last_message: str | None = None
        self.completed = False
        self.usage: dict[str, int] | None = None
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
            usage = event.get("usage")
            if isinstance(usage, dict):
                self.usage = {key: value for key, value in usage.items() if isinstance(value, int)}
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
        return StructuredReviewResult(returncode, self.report, self.session_id, error, log_error, self.usage)


def structured_output_args(adapter: str, schema: dict[str, Any], directory: Path) -> list[str]:
    """Return the provider flags that request output matching `schema`; Codex reads it from a file in `directory`."""

    if adapter == "codex":
        path = directory / "schema.json"
        path.write_text(json.dumps(schema))
        return ["--json", "--output-schema", str(path)]
    return ["--json-schema", json.dumps(schema)]


TimerFactory = Callable[[float, Callable[[], None]], threading.Timer]


@contextmanager
def _deadline(
    process: subprocess.Popen[bytes], invocation: AgentCliInvocation, timer_factory: TimerFactory
) -> Iterator[None]:
    """Keep the deadline active while the caller drains pipes and reaps the child."""
    seconds = invocation.timeout_seconds
    if seconds is None:
        yield
        return
    expired = threading.Event()

    def stop() -> None:
        try:
            # Descendants can hold the output pipes open after the provider exits.
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except ProcessLookupError:
            pass

    def expire() -> None:
        expired.set()
        stop()

    timer = timer_factory(seconds, expire)
    timer.start()
    try:
        if invocation.cancellation:
            with invocation.cancellation.track(stop):
                yield
        else:
            yield
    except KeyboardInterrupt:
        stop()
        raise
    finally:
        timer.cancel()
        timer.join()
    if expired.is_set():
        raise TimeoutError(f"provider timed out after {seconds} seconds")


class SubprocessStructuredReviewAdapter:
    """Drain both streams without exposing exploration output by default."""

    def __init__(
        self, log_opener: TranscriptOpener | None = None, *, timer_factory: TimerFactory = threading.Timer
    ) -> None:
        self._log_opener = log_opener or _open_review_log
        self._timer_factory = timer_factory

    def review(
        self,
        invocation: AgentCliInvocation,
        schema: dict[str, Any],
        *,
        verbose: bool = False,
        append: bool = False,
        prefix: str | None = None,
    ) -> StructuredReviewResult:
        if resolve_executable(invocation.command, invocation.cwd) is None:
            raise AgentCliCommandNotFoundError(invocation.command)
        environment = provider_environment(invocation.adapter)
        with tempfile.TemporaryDirectory(prefix="agent-flow-review-") as directory:
            args = [*invocation.args, *structured_output_args(invocation.adapter, schema, Path(directory))]
            invocation = replace(invocation, args=args)
            log = self._log_opener(invocation.output_path, append) if invocation.output_path is not None else None
            sink = _Transcript(log, verbose, prefix, invocation.on_output)
            try:
                return self._run(invocation, sink, environment)
            finally:
                sink.close()

    def _run(self, invocation: AgentCliInvocation, sink: _Transcript, env: dict[str, str]) -> StructuredReviewResult:
        events = ReviewEvents(invocation.adapter)
        invocation = invocation.prepared()
        try:
            with (
                subprocess.Popen(
                    invocation.command_line(),
                    cwd=invocation.cwd,
                    env=env,
                    stdin=subprocess.PIPE if invocation.prompt_via_stdin else None,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=invocation.timeout_seconds is not None and os.name == "posix",
                ) as process,
                _deadline(process, invocation, self._timer_factory),
            ):
                assert process.stdout is not None and process.stderr is not None

                def drain_stderr() -> None:
                    assert process.stderr is not None
                    while chunk := os.read(process.stderr.fileno(), 65536):
                        sink.write(chunk, stream="stderr")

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
            error = AgentCliCommandNotFoundError(invocation.command)
            sink.write(f"{error}: {exc}\n".encode(), stream="stderr")
            raise error from exc
        sink.close()
        return events.result(returncode, sink.error)


class _Transcript:
    """The complete transcript goes to the log unchanged; verbose output goes to stderr, line by line with a prefix
    when one is given."""

    def __init__(
        self,
        log: BinaryIO | None,
        verbose: bool,
        prefix: str | None = None,
        on_output: Callable[[bytes], None] | None = None,
    ) -> None:
        self.on_output = on_output
        self.log = log
        self.verbose = verbose
        self.prefix = prefix.encode() if prefix else b""
        self.pending: dict[str, bytes] = {}
        self.error: str | None = None
        self.lock = threading.Lock()

    def _echo(self, chunk: bytes, stream: str) -> None:
        if not self.prefix:
            sys.stderr.buffer.write(chunk)
        else:
            *lines, rest = (self.pending.get(stream, b"") + chunk).split(b"\n")
            self.pending[stream] = rest
            if lines:
                sys.stderr.buffer.write(b"".join(self.prefix + line + b"\n" for line in lines))
        sys.stderr.buffer.flush()

    def write(self, chunk: bytes, stream: str = "stdout") -> None:
        with self.lock:
            if self.on_output:
                self.on_output(chunk)
            if self.verbose:
                self._echo(chunk, stream)
            if self.log is not None and self.error is None:
                try:
                    if self.log.write(chunk) != len(chunk):
                        raise OSError("incomplete review transcript write")
                    self.log.flush()
                except OSError as exc:
                    self.error = str(exc)

    def close(self) -> None:
        with self.lock:
            if self.verbose and self.prefix:
                for stream in sorted(self.pending):
                    if self.pending[stream]:
                        sys.stderr.buffer.write(self.prefix + self.pending[stream] + b"\n")
                sys.stderr.buffer.flush()
                self.pending.clear()
            if self.log is not None:
                try:
                    self.log.close()
                except OSError as exc:
                    self.error = self.error or str(exc)
                self.log = None
