"""Git adapter boundary for workflow mutations."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class GitCommandResult:
    """Result from one git command."""

    returncode: int
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class GitBranchMutation:
    """Outcome of ensuring a workflow branch exists and is current."""

    action: str
    branch: str
    previous_branch: str | None = None
    message: str = ""

    def to_dict(self) -> dict[str, str | None]:
        """Return a JSON-friendly representation."""

        return {
            "action": self.action,
            "branch": self.branch,
            "previous_branch": self.previous_branch,
            "message": self.message,
        }


class GitAdapter(Protocol):
    """Small interface for workflow branch mutations."""

    def ensure_branch(self, branch: str) -> GitBranchMutation:
        """Create or switch to ``branch``."""

    def workspace_files(self) -> tuple[str, ...]:
        """List tracked and untracked, non-ignored paths without changing Git state."""


class GitWorkspaceError(RuntimeError):
    """Git cannot list the project files needed for a workspace fingerprint."""


GitRunner = Callable[[list[str], Path], GitCommandResult]


class SubprocessGitAdapter:
    """Git adapter backed by the local ``git`` executable."""

    def __init__(self, root: Path, runner: GitRunner | None = None) -> None:
        self.root = root
        self._runner = runner or _run_git

    def ensure_branch(self, branch: str) -> GitBranchMutation:
        """Create ``branch`` if needed, then make it current."""

        current = self._current_branch()
        if current is None:
            return GitBranchMutation("unavailable", branch, message="git repository unavailable")
        if current == branch:
            return GitBranchMutation("already_current", branch, previous_branch=current)
        if self._branch_exists(branch):
            self._checked_run(["switch", branch])
            return GitBranchMutation("switched", branch, previous_branch=current)
        self._checked_run(["switch", "-c", branch])
        return GitBranchMutation("created", branch, previous_branch=current)

    def workspace_files(self) -> tuple[str, ...]:
        """Ask Git for tracked paths and untracked paths it does not ignore."""

        result = self._run(["ls-files", "--cached", "--others", "--exclude-standard", "-z"])
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "git ls-files failed"
            raise GitWorkspaceError(detail)
        return tuple(path for path in result.stdout.split("\0") if path)

    def _current_branch(self) -> str | None:
        result = self._run(["branch", "--show-current"])
        if result.returncode != 0:
            return None
        return result.stdout.strip() or None

    def _branch_exists(self, branch: str) -> bool:
        result = self._run(["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"])
        return result.returncode == 0

    def _checked_run(self, args: list[str]) -> None:
        self._checked_result(args)

    def _checked_result(self, args: list[str]) -> GitCommandResult:
        result = self._run(args)
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "git command failed"
            raise RuntimeError(detail)
        return result

    def _run(self, args: list[str]) -> GitCommandResult:
        try:
            return self._runner(["git", *args], self.root)
        except FileNotFoundError:
            return GitCommandResult(returncode=127, stderr="git command not found")


def _run_git(command: list[str], cwd: Path) -> GitCommandResult:
    completed = subprocess.run(command, cwd=cwd, text=True, errors="surrogateescape", capture_output=True, check=False)
    return GitCommandResult(completed.returncode, completed.stdout, completed.stderr)
