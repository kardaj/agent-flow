"""Git mutations available only to explicitly authorized CLI commands."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from agent_flow.adapters.git import _run_git


class GitWriter(Protocol):
    def stage_all(self, root: Path) -> None: ...

    def commit(self, root: Path, subject: str) -> None: ...

    def push(self, root: Path, branch: str, remote: str | None) -> None: ...

    def clone(self, root: Path, url: str, trunk: str, destination: Path) -> None: ...

    def create_branch(self, root: Path, branch: str, start: str) -> None: ...

    def undo_promotion(self, root: Path, branch: str, trunk: str) -> None: ...


class SubprocessGitWriter:
    def clone(self, root: Path, url: str, trunk: str, destination: Path) -> None:
        self._write(root, "clone", "--origin", "origin", "--branch", trunk, "--", url, str(destination))

    def create_branch(self, root: Path, branch: str, start: str) -> None:
        self._write(root, "switch", "--no-track", "-c", branch, start)

    def undo_promotion(self, root: Path, branch: str, trunk: str) -> None:
        self._write(root, "switch", "--no-guess", "--", trunk)
        self._write(root, "branch", "-d", "--", branch)

    def stage_all(self, root: Path) -> None:
        self._write(root, "add", ".")

    def commit(self, root: Path, subject: str) -> None:
        self._write(root, "commit", "-m", subject)

    def push(self, root: Path, branch: str, remote: str | None) -> None:
        if remote is None:
            self._write(root, "-c", "push.autoSetupRemote=true", "push")
            return
        ref = f"refs/heads/{branch}"
        self._write(
            root,
            "push",
            "--no-force",
            "--no-follow-tags",
            "--recurse-submodules=no",
            "--set-upstream",
            "--",
            remote,
            f"{ref}:{ref}",
        )

    @staticmethod
    def _write(root: Path, *args: str) -> None:
        result = _run_git(["git", *args], root)
        if result.returncode:
            raise RuntimeError(f"{root}: {result.stderr.strip() or result.stdout.strip() or 'Git command failed'}")
