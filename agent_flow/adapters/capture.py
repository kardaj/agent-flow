"""The repository's screenshot capture command behind a dedicated boundary."""

from __future__ import annotations

import os
import subprocess
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from agent_flow.adapters.agent_cli import _open_review_log, resolve_executable
from agent_flow.adapters.structured_review import _Transcript

TAIL_LINES = 20


@dataclass(frozen=True)
class CaptureResult:
    returncode: int
    tail: tuple[str, ...] = ()
    log_error: str | None = None


class CaptureCommandNotFoundError(RuntimeError):
    """The configured capture executable cannot be resolved."""

    def __init__(self, command: str) -> None:
        super().__init__(f"design review capture command not found: {command}")
        self.command = command


class CaptureAdapter(Protocol):
    def capture(
        self,
        command: Sequence[str],
        cwd: Path,
        environment: Mapping[str, str],
        *,
        verbose: bool = False,
        output_path: Path | None = None,
    ) -> CaptureResult:
        """Run the capture command once and return its status with the final output lines."""


class CaptureOutput:
    """Shared sink: stream to stderr when verbose, save to the transcript, keep the final lines for diagnostics."""

    def __init__(self, output_path: Path | None, verbose: bool) -> None:
        self.transcript = _Transcript(_open_review_log(output_path) if output_path is not None else None, verbose)
        self.lines: deque[str] = deque(maxlen=TAIL_LINES)

    def write(self, chunk: bytes) -> None:
        self.transcript.write(chunk)
        self.lines.extend(chunk.decode(errors="replace").splitlines())

    def result(self, returncode: int) -> CaptureResult:
        self.transcript.close()
        return CaptureResult(returncode, tuple(self.lines), self.transcript.error)


class SubprocessCaptureAdapter:
    """Run argv without a shell from the source root and wait for it, without a timeout."""

    def capture(
        self,
        command: Sequence[str],
        cwd: Path,
        environment: Mapping[str, str],
        *,
        verbose: bool = False,
        output_path: Path | None = None,
    ) -> CaptureResult:
        if resolve_executable(command[0], cwd) is None:
            raise CaptureCommandNotFoundError(command[0])
        output = CaptureOutput(output_path, verbose)
        try:
            with subprocess.Popen(
                list(command),
                cwd=cwd,
                env={**os.environ, **environment},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            ) as process:
                assert process.stdout is not None
                for line in process.stdout:
                    output.write(line)
                returncode = process.wait()
        except FileNotFoundError as exc:
            output.result(127)
            raise CaptureCommandNotFoundError(command[0]) from exc
        return output.result(returncode)
