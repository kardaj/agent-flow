"""Agent CLI adapter boundary for external agent processes."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import IO, BinaryIO, Protocol

from agent_flow.user_settings import provider_environment


class ReviewCancellation:
    """Share cancellation between the review owner and active provider calls."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancelled = False
        self._active: set[Callable[[], None]] = set()

    @contextmanager
    def track(self, stop: Callable[[], None]) -> Iterator[None]:
        with self._lock:
            if self._cancelled:
                stop()
            else:
                self._active.add(stop)
        try:
            yield
        finally:
            with self._lock:
                self._active.discard(stop)

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            for stop in self._active:
                stop()


@dataclass(frozen=True)
class ReviewView:
    checkout: Path
    redirects: tuple[tuple[Path, Path], ...]

    def redirect(self, text: str) -> str:
        for original, frozen in self.redirects:
            text = text.replace(str(original), str(frozen))
        return text


@dataclass(frozen=True)
class AgentCliInvocation:
    """Invocation for an external agent CLI."""

    adapter: str
    command: str
    args: list[str]
    prompt: str
    mode: str
    prompt_via_stdin: bool = False
    cwd: Path | None = None
    output_path: Path | None = None
    on_output: Callable[[bytes], None] | None = None
    timeout_seconds: float | None = None
    cancellation: ReviewCancellation | None = None
    before_launch: Callable[[], None] | None = None
    review_view: ReviewView | None = None
    inventory_dir: Path | None = None

    def check_prompt_size(self) -> None:
        if self.adapter != "codex":
            return
        prompt = self.review_view.redirect(self.prompt) if self.review_view and self.cwd else self.prompt
        limit = 1_048_576
        if len(prompt) > limit:
            raise ValueError(
                f"{self.mode} prompt exceeds Codex input limit ({len(prompt)} characters, maximum {limit})"
            )

    def prepared(self) -> AgentCliInvocation:
        if self.before_launch:
            self.before_launch()
        if self.review_view is None or self.cwd is None:
            return self
        view = self.review_view
        return replace(
            self,
            command=resolve_executable(self.command, self.cwd) or self.command,
            cwd=view.checkout,
            prompt=view.redirect(self.prompt),
            args=[view.redirect(arg) for arg in self.args],
        )

    def command_line(self) -> list[str]:
        """Build the command line shared by real adapters and fakes."""

        prompt_argument = "-" if self.prompt_via_stdin else self.prompt
        return [self.command, *self.args, prompt_argument]

    def stdin_text(self) -> str | None:
        """Return prompt input when the invocation reads instructions from stdin."""

        return self.prompt if self.prompt_via_stdin else None


@dataclass(frozen=True)
class AgentCliResult:
    """Result from launching an external agent CLI."""

    returncode: int
    log_error: str | None = None


def resolve_executable(command: str, root: Path | None = None) -> str | None:
    """Return the resolved executable path for a configured adapter command, if it exists."""

    executable = command
    if root is not None and os.path.dirname(executable):
        executable = str(root / executable)
    return shutil.which(executable)


class AgentCliCommandNotFoundError(RuntimeError):
    """Raised when an external agent CLI executable is missing."""

    def __init__(self, command: str) -> None:
        super().__init__(f"adapter command not found: {command}")
        self.command = command


class AgentCliAdapter(Protocol):
    """Small interface for launching external agent CLIs."""

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        """Launch an agent process."""


AgentCliRunner = Callable[[list[str], str | None, Path | None, dict[str, str]], AgentCliResult]
LogOpener = Callable[[Path], BinaryIO]


class SubprocessAgentCliAdapter:
    """Agent CLI adapter backed by subprocess."""

    def __init__(self, runner: AgentCliRunner | None = None, log_opener: LogOpener | None = None) -> None:
        self._runner = runner or _run_agent_cli
        self._log_opener = log_opener or _open_review_log

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        """Launch the requested agent CLI."""

        environment = provider_environment(invocation.adapter)
        if invocation.output_path is not None:
            return _run_logged_agent_cli(invocation, self._log_opener, environment)
        try:
            invocation = invocation.prepared()
            return self._runner(invocation.command_line(), invocation.stdin_text(), invocation.cwd, environment)
        except FileNotFoundError as exc:
            raise AgentCliCommandNotFoundError(invocation.command) from exc


def _run_agent_cli(command: list[str], stdin_text: str | None, cwd: Path | None, env: dict[str, str]) -> AgentCliResult:
    completed = subprocess.run(command, check=False, cwd=cwd, input=stdin_text, text=True, env=env)
    return AgentCliResult(completed.returncode)


def _open_review_log(path: Path, append: bool = False) -> BinaryIO:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.open("ab" if append else "wb", buffering=0)


def _run_logged_agent_cli(invocation: AgentCliInvocation, log_opener: LogOpener, env: dict[str, str]) -> AgentCliResult:
    # Open before launching; merge the child streams without interpreting its native format.
    if resolve_executable(invocation.command, invocation.cwd) is None:
        raise AgentCliCommandNotFoundError(invocation.command)
    assert invocation.output_path is not None
    log = log_opener(invocation.output_path)
    log_error: str | None = None
    try:
        invocation = invocation.prepared()
        with subprocess.Popen(
            invocation.command_line(),
            cwd=invocation.cwd,
            env=env,
            stdin=subprocess.PIPE if invocation.prompt_via_stdin else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        ) as process:
            feeder = None
            if invocation.prompt_via_stdin:
                assert process.stdin is not None
                feeder = threading.Thread(target=_feed_review_prompt, args=(process.stdin, invocation.prompt))
                feeder.start()
            assert process.stdout is not None
            log_error = _drain_review_output(process.stdout, log)
            if feeder is not None:
                feeder.join()
            returncode = process.wait()
    finally:
        try:
            log.close()
        except OSError as exc:
            if log_error is None:
                log_error = str(exc)
                print(f"Error closing review log: {exc}", file=sys.stderr, flush=True)
    return AgentCliResult(returncode, log_error)


def _feed_review_prompt(stdin: BinaryIO, prompt: str) -> None:
    try:
        stdin.write(prompt.encode())
    except BrokenPipeError:
        pass
    finally:
        try:
            stdin.close()
        except BrokenPipeError:
            pass


def _drain_review_output(stdout: IO[bytes], log: BinaryIO) -> str | None:
    log_error = None
    while chunk := os.read(stdout.fileno(), 65536):
        sys.stdout.buffer.write(chunk)
        sys.stdout.buffer.flush()
        if log_error is None:
            try:
                written = log.write(chunk)
                if written != len(chunk):
                    raise OSError(f"incomplete review log write: saved {written} of {len(chunk)} bytes")
                log.flush()
            except OSError as exc:
                log_error = str(exc)
                print(f"Error writing review log: {exc}", file=sys.stderr, flush=True)
    return log_error


def reject_review_arguments(
    args: list[str],
    provider: str,
    protected: Collection[str],
    config_keys: Collection[str] | None = None,
    *,
    settings_table: str | None = None,
) -> None:
    """Reject extra options owned by the review invocation, including attached short values."""

    def reject(argument: str) -> None:
        guidance = (
            "use the AGENT_FLOW_CODEX_* task environment selection or remove the protected argument"
            if provider == "codex"
            else f"use the dedicated {settings_table or f'review.{provider}'} model/effort settings or remove the protected argument"
        )
        raise ValueError(f"{provider} review argument {argument!r} conflicts with the review invocation; {guidance}")

    arguments = iter(args)
    for argument in arguments:
        flag = argument.split("=", 1)[0]
        if flag in protected:
            reject(argument)
        assignment = None
        if config_keys is not None and flag == "--config":
            assignment = argument.split("=", 1)[1] if "=" in argument else next(arguments, "")
        elif argument.startswith("-") and not argument.startswith("--"):
            assignment = _short_review_argument(argument, arguments, provider, protected, reject)
        if assignment is not None and config_keys is not None:
            key = assignment.split("=", 1)[0].strip().strip("\"'")
            if key in config_keys:
                reject(f"{argument} {assignment}")


def _short_review_argument(
    argument: str,
    arguments: Iterator[str],
    provider: str,
    protected: Collection[str],
    reject: Callable[[str], None],
) -> str | None:
    value_flags = {"-c", "-p", "-a"} if provider == "codex" else {"-r"}
    for offset, letter in enumerate(argument[1:], 2):
        flag = "-" + letter
        if flag in protected:
            reject(argument)
        if flag in value_flags:
            value = argument[offset:].lstrip("=") or next(arguments, "")
            return value if flag == "-c" else None
    return None
