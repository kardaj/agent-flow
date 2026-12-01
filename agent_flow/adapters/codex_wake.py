"""Deliver a message to an existing Codex session as its next turn."""

from __future__ import annotations

import subprocess
from typing import Protocol

from agent_flow.user_settings import provider_environment

THREAD_VARIABLE = "CODEX_THREAD_ID"


class CodexWakeError(RuntimeError):
    """The Codex session could not be woken."""


class CodexWake(Protocol):
    def queue(self, thread: str, message: str) -> None:
        """Queue `message` to `thread`, resuming the session; raise CodexWakeError on failure."""


class SubprocessCodexWake:
    def queue(self, thread: str, message: str) -> None:
        command = ["codex", "queue", "--thread", thread, "--message", message, "--resume"]
        try:
            environment = provider_environment("codex")
        except (OSError, ValueError) as exc:
            raise CodexWakeError(f"could not read Codex provider settings: {exc}") from exc
        try:
            result = subprocess.run(
                command, text=True, capture_output=True, check=False, stdin=subprocess.DEVNULL, env=environment
            )
        except FileNotFoundError as exc:
            raise CodexWakeError("codex is not installed") from exc
        except OSError as exc:
            raise CodexWakeError(f"could not start codex: {exc}") from exc
        if result.returncode:
            detail = (result.stderr or result.stdout).strip() or "no output"
            raise CodexWakeError(f"codex queue exited with status {result.returncode}: {detail}")
