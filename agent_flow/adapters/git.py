"""Read-only Git inspection boundary."""

from __future__ import annotations

import re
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


class GitAdapter(Protocol):
    """Small interface for read-only workspace inspection."""

    def workspace_files(self) -> tuple[str, ...]:
        """List tracked and untracked, non-ignored paths without changing Git state."""

    def workspace_gitlinks(self) -> dict[str, str]:
        """Map submodule paths to their stage-zero indexed commits."""

    def workspace_head(self) -> str:
        """Inspect HEAD, requiring the adapter root to be the checkout root."""


class GitWorkspaceError(RuntimeError):
    """Git cannot inspect the state needed for a workspace fingerprint."""


GitRunner = Callable[[list[str], Path], GitCommandResult]


@dataclass(frozen=True)
class CheckoutInfo:
    root: Path
    git_dir: Path
    branch: str
    remotes: dict[str, str]


class SubprocessGitAdapter:
    """Git adapter backed by the local ``git`` executable."""

    def __init__(self, root: Path, runner: GitRunner | None = None) -> None:
        self.root = root
        self._runner = runner or _run_git

    def checkout_info(self) -> CheckoutInfo | None:
        """Inspect checkout identity and fetch remotes without network or mutations."""
        if not self.root.is_dir():
            return None
        top = self._run(["rev-parse", "--show-toplevel"])
        if top.returncode:
            if top.returncode == 128 and "not a git repository" in top.stderr.lower():
                return None
            if top.returncode == 1 and not top.stderr:
                return None
            raise GitWorkspaceError(top.stderr.strip() or "cannot discover Git checkout")
        root = Path(top.stdout.strip())
        if not root.is_absolute():
            raise GitWorkspaceError("invalid Git checkout root")
        git_dir = self._workspace_result(["rev-parse", "--absolute-git-dir"]).stdout.strip()
        if not Path(git_dir).is_absolute():
            raise GitWorkspaceError("invalid Git directory")
        branch = self._run(["symbolic-ref", "--quiet", "--short", "HEAD"])
        if branch.returncode not in {0, 1}:
            raise GitWorkspaceError("cannot inspect current branch")
        names = self._workspace_result(["remote"]).stdout.splitlines()
        remotes = {name: self._workspace_result(["remote", "get-url", name]).stdout.strip() for name in names}
        return CheckoutInfo(root.resolve(), Path(git_dir).resolve(), branch.stdout.strip(), remotes)

    def upstream(self, branch: str) -> tuple[str, str] | None:
        """Return the branch's configured upstream remote and remote branch name, or None when it has none."""
        values = []
        for key in ("remote", "merge"):
            result = self._run(["config", "--get", f"branch.{branch}.{key}"])
            if result.returncode == 1:
                return None
            if result.returncode:
                raise GitWorkspaceError(result.stderr.strip() or f"cannot read the upstream of {branch}")
            values.append(result.stdout.strip())
        remote, merge = values
        return remote, merge.removeprefix("refs/heads/")

    def workspace_files(self) -> tuple[str, ...]:
        """Ask Git for tracked paths and untracked paths it does not ignore."""

        entries = self._workspace_entries(["ls-files", "--cached", "--others", "--exclude-standard", "-z"])
        for path in entries:
            _validate_workspace_path(path)
        return entries

    def workspace_gitlinks(self) -> dict[str, str]:
        """Inspect gitlinks separately from regular files, rejecting conflicts."""

        gitlinks: dict[str, str] = {}
        for entry in self._workspace_entries(["ls-files", "--stage", "-z"]):
            try:
                metadata, path = entry.split("\t", 1)
                mode, commit, stage = metadata.split()
            except ValueError as exc:
                raise GitWorkspaceError(f"{self.root}: malformed Git index entry") from exc
            _validate_workspace_path(path)
            if mode not in {"100644", "100755", "120000", "160000"} or stage not in {"0", "1", "2", "3"}:
                raise GitWorkspaceError(f"{path}: malformed Git index metadata")
            _validate_object_id(commit, path)
            if mode == "160000":
                if stage != "0":
                    raise GitWorkspaceError(f"{path}: unmerged gitlink")
                if path in gitlinks or not commit.strip("0"):
                    raise GitWorkspaceError(f"{path}: invalid gitlink index entry")
                gitlinks[path] = commit
        return gitlinks

    def head(self) -> str:
        """Return the commit checked out at HEAD."""

        commit = self._workspace_result(["rev-parse", "--verify", "HEAD"]).stdout.removesuffix("\n")
        _validate_object_id(commit, str(self.root))
        return commit

    def has_changes(self) -> bool:
        """Whether tracked files differ from HEAD or untracked files Git does not ignore exist."""

        return bool(
            self._workspace_result(
                ["--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=normal"]
            ).stdout
        )

    def workspace_head(self) -> str:
        """Require a real checkout rooted here before inspecting its HEAD."""

        top = self._workspace_result(["rev-parse", "--show-toplevel"]).stdout.removesuffix("\n")
        if not top or not Path(top).is_absolute() or Path(top).resolve() != self.root.resolve():
            raise GitWorkspaceError(f"{self.root}: gitlink is not its own checkout root")
        return self.head()

    def _workspace_entries(self, args: list[str]) -> tuple[str, ...]:
        output = self._workspace_result(args).stdout
        if not output:
            return ()
        if not output.endswith("\0"):
            raise GitWorkspaceError(f"{self.root}: malformed Git file listing")
        return tuple(output[:-1].split("\0"))

    def _workspace_result(self, args: list[str]) -> GitCommandResult:
        result = self._run(args)
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "git workspace inspection failed"
            raise GitWorkspaceError(f"{self.root}: {detail}")
        return result

    def _run(self, args: list[str]) -> GitCommandResult:
        try:
            return self._runner(["git", *args], self.root)
        except FileNotFoundError:
            return GitCommandResult(returncode=127, stderr="git command not found")


def _run_git(command: list[str], cwd: Path) -> GitCommandResult:
    completed = subprocess.run(command, cwd=cwd, text=True, errors="surrogateescape", capture_output=True, check=False)
    return GitCommandResult(completed.returncode, completed.stdout, completed.stderr)


def _validate_workspace_path(path: str) -> None:
    if Path(path).anchor or any(
        part in {"", ".", ".."} or part.casefold() == ".git" for part in (*path.split("/"), *Path(path).parts)
    ):
        raise GitWorkspaceError(f"{path!r}: invalid Git workspace path")


def _validate_object_id(commit: str, path: str) -> None:
    if re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit) is None:
        raise GitWorkspaceError(f"{path}: invalid Git object identity")
