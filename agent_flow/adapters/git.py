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


@dataclass(frozen=True)
class GitTrackedState:
    """Tracked working-tree and index state captured around a local operation."""

    index: str
    staged_diff: str
    working_tree_diff: str


class GitAdapter(Protocol):
    """Small interface for workflow branch mutations."""

    def ensure_branch(self, branch: str) -> GitBranchMutation:
        """Create or switch to ``branch``."""


class GitRepositoryAdapter(Protocol):
    """Read-only Git state plus per-clone exclude-file operations."""

    def ensure_worktree(self) -> None:
        """Raise when the configured root is not a usable Git worktree."""

    def exclude_path(self) -> Path:
        """Return the active worktree's resolved per-clone exclude path."""

    def tracked_paths(self) -> tuple[str, ...]:
        """Return tracked paths relative to the worktree root."""

    def is_ignored(self, path: str) -> bool:
        """Return whether Git effectively ignores a project-relative path."""

    def tracked_state(self) -> GitTrackedState:
        """Capture tracked working-tree and index state."""

    def repository_clean(self) -> bool:
        """Return whether Git reports no tracked or visible untracked changes."""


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

    def ensure_worktree(self) -> None:
        """Verify that ``root`` is the root of a usable Git worktree."""

        result = self._run(["rev-parse", "--show-toplevel"])
        if result.returncode != 0:
            detail = result.stderr.strip() or "Git worktree unavailable"
            raise RuntimeError(f"local installation requires a usable Git worktree: {detail}")
        try:
            discovered = Path(result.stdout.strip()).resolve()
        except OSError as exc:
            raise RuntimeError(f"cannot resolve Git worktree root: {exc}") from exc
        if discovered != self.root.resolve():
            raise RuntimeError(
                f"local installation must run at the Git worktree root: expected {discovered}, got {self.root.resolve()}"
            )

    def exclude_path(self) -> Path:
        """Resolve ``info/exclude`` through Git for ordinary and linked worktrees."""

        result = self._checked_result(["rev-parse", "--git-path", "info/exclude"])
        value = result.stdout.strip()
        if not value:
            raise RuntimeError("Git did not return a worktree exclude path")
        path = Path(value)
        return path.resolve() if path.is_absolute() else (self.root / path).resolve()

    def tracked_paths(self) -> tuple[str, ...]:
        """Return all paths known to the Git index."""

        result = self._checked_result(["ls-files", "-z"])
        return tuple(path for path in result.stdout.split("\0") if path)

    def is_ignored(self, path: str) -> bool:
        """Use Git's effective ignore rules, including global and per-clone rules."""

        result = self._run(["check-ignore", "--no-index", "-q", "--", path])
        if result.returncode == 0:
            return True
        if result.returncode == 1:
            return False
        detail = result.stderr.strip() or result.stdout.strip() or "git check-ignore failed"
        raise RuntimeError(detail)

    def tracked_state(self) -> GitTrackedState:
        """Capture index entries plus staged and unstaged tracked diffs."""

        return GitTrackedState(
            index=self._checked_result(["ls-files", "--stage", "-z"]).stdout,
            staged_diff=self._checked_result(["diff", "--cached", "--binary", "--no-ext-diff", "--"]).stdout,
            working_tree_diff=self._checked_result(["diff", "--binary", "--no-ext-diff", "--"]).stdout,
        )

    def repository_clean(self) -> bool:
        """Report actual Git cleanliness, including visible untracked files."""

        result = self._checked_result(["status", "--porcelain=v1", "-z", "--untracked-files=all"])
        return not result.stdout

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
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    return GitCommandResult(completed.returncode, completed.stdout, completed.stderr)
