"""Git mutations available only to explicitly authorized CLI commands."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from agent_flow.adapters.git import GitCommandResult, SubprocessGitAdapter, _run_git


class PushFailed(RuntimeError):
    """Keep the original command diagnostic separate from the durable activity reason."""

    def __init__(self, root: Path, result: GitCommandResult, *, protected: bool):
        details = (result.stdout + "\n" + result.stderr).lower()
        reasons = (
            ("protected branch", "branch protection rejected the update"),
            ("repository rule", "repository rules rejected the update"),
            ("pre-receive hook declined", "pre-receive hook declined"),
            ("hook declined", "remote hook declined"),
            ("authentication failed", "authentication failed"),
            ("permission denied", "permission denied"),
            ("403", "remote access denied"),
            ("could not resolve", "remote address lookup failed"),
            ("could not read from remote", "remote repository could not be reached"),
            ("[remote rejected]", "remote rejected the update"),
        )
        self.reason = next(
            (reason for marker, reason in reasons if marker in details),
            f"Git push exited with status {result.returncode}",
        )
        if protected:
            super().__init__(f"Push failed ({self.reason}). Check remote state and retry publication.")
        else:
            diagnostic = result.stderr.strip() or result.stdout.strip() or "Git push failed"
            super().__init__(f"{root}: {diagnostic}")


@dataclass(frozen=True)
class PushDestination:
    url: str
    # None means unprotected, an empty tip requires a missing branch.
    tip: str | None
    delivered: bool = False


@dataclass(frozen=True)
class PushGuard:
    head: str
    destinations: tuple[PushDestination, ...]
    report: Callable[[str], None]


class GitWriter(Protocol):
    def stage_all(self, root: Path, exclude: Path | None = None) -> None: ...

    def commit(self, root: Path, subject: str) -> None: ...

    def push(self, root: Path, branch: str, remote: str | None, guard: PushGuard | None = None) -> None: ...

    def clone(self, root: Path, url: str, trunk: str, destination: Path) -> None: ...

    def create_branch(self, root: Path, branch: str, start: str) -> None: ...

    def undo_promotion(self, root: Path, branch: str, trunk: str) -> None: ...


class SubprocessGitWriter:
    def clone(self, root: Path, url: str, trunk: str, destination: Path) -> None:
        self._write(
            root, "clone", "--recurse-submodules", "--origin", "origin", "--branch", trunk, "--", url, str(destination)
        )

    def create_branch(self, root: Path, branch: str, start: str) -> None:
        self._write(root, "switch", "--no-track", "-c", branch, start)

    def undo_promotion(self, root: Path, branch: str, trunk: str) -> None:
        self._write(root, "switch", "--no-guess", "--", trunk)
        self._write(root, "branch", "-d", "--", branch)

    def stage_all(self, root: Path, exclude: Path | None = None) -> None:
        if exclude is None or not exclude.is_relative_to(root):
            self._write(root, "add", ".")
            return
        # A negative add pathspec under an ignored directory can itself cause
        # Git to reject staging. Select eligible files and pass literal names.
        excluded = os.fsencode(exclude.relative_to(root))
        try:
            changed = subprocess.run(
                ["git", "ls-files", "-z", "--modified", "--others", "--exclude-standard"],
                cwd=root,
                capture_output=True,
                check=True,
            ).stdout
            names = [name for name in changed.split(b"\0") if name and name != excluded]
            if names:
                subprocess.run(
                    ["git", "--literal-pathspecs", "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul"],
                    cwd=root,
                    input=b"\0".join(names) + b"\0",
                    capture_output=True,
                    check=True,
                )
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"{root}: {os.fsdecode(exc.stderr).strip() or 'Git staging failed'}") from exc

    def commit(self, root: Path, subject: str) -> None:
        self._write(root, "commit", "-m", subject)

    def push(self, root: Path, branch: str, remote: str | None, guard: PushGuard | None = None) -> None:
        if guard is None:
            if remote is None:
                self._write(root, "-c", "push.autoSetupRemote=true", "push")
            else:
                self._push_ref(root, branch, remote)
            return
        git = SubprocessGitAdapter(root)
        if not remote or git.current_branch() != branch or git.ref("HEAD") != guard.head:
            raise ValueError("Push source changed after compliance approval. Retry.")
        if git.push_urls(remote) != [destination.url for destination in guard.destinations]:
            raise ValueError("Push destination changed after compliance approval. Retry.")
        self._push_destinations(root, branch, remote, guard)
        # Git cannot infer a local tracking branch from an object ID.
        if git.upstream(branch) is None:
            if len(guard.destinations) > 1:
                # Direct URL pushes do not create a remote-tracking ref.
                self._write(root, "config", f"branch.{branch}.remote", remote)
                self._write(root, "config", f"branch.{branch}.merge", f"refs/heads/{branch}")
            else:
                self._write(root, "branch", f"--set-upstream-to=refs/remotes/{remote}/{branch}", "--", branch)

    def _push_destinations(self, root: Path, branch: str, remote: str, guard: PushGuard) -> None:
        count = len(guard.destinations)
        # Separate writes give each URL its own lease and durable outcome.
        for index, destination in enumerate(guard.destinations, 1):
            label = f"{remote}/{branch} destination {index}/{count}"
            if destination.delivered:
                guard.report(f"{label}: confirmed {guard.head} already present")
                continue
            guard.report(f"{label}: starting push of {guard.head}")
            try:
                self._push_ref(root, branch, remote if count == 1 else destination.url, guard.head, destination.tip)
            except (OSError, RuntimeError, ValueError) as exc:
                reason = exc.reason if isinstance(exc, PushFailed) else "push failed"
                remaining = sum(not item.delivered for item in guard.destinations[index:])
                guard.report(
                    f"{label}: unconfirmed ({reason}). {remaining} remaining unattempted. Recheck before retrying."
                )
                if isinstance(exc, (RemoteAdvanced, PushFailed)):
                    raise
                raise RuntimeError(f"{label}: {reason}") from None
            guard.report(f"{label}: confirmed {guard.head}")

    @staticmethod
    def _push_ref(root: Path, branch: str, remote: str, head: str | None = None, tip: str | None = None) -> None:
        ref = f"refs/heads/{branch}"
        # Preflight proves ancestry before using this exact-tip condition.
        args = [
            "push",
            "--porcelain",
            "--no-force",
            "--no-follow-tags",
            "--recurse-submodules=no",
            *([] if head else ["--set-upstream"]),
            *([f"--force-with-lease={ref}:{tip}"] if tip is not None else []),
            "--",
            remote,
            f"{head or ref}:{ref}",
        ]
        result = _run_git(["git", *args], root)
        if result.returncode:
            for line in result.stdout.splitlines():
                fields = line.split("\t")
                if (
                    len(fields) == 3
                    and fields[0] == "!"
                    and fields[2] in ("[rejected] (fetch first)", "[rejected] (non-fast-forward)")
                ):
                    raise RemoteAdvanced(f"{root}: remote branch {branch} advanced")
            raise PushFailed(root, result, protected=head is not None)

    @staticmethod
    def _write(root: Path, *args: str) -> None:
        result = _run_git(["git", *args], root)
        if result.returncode:
            raise RuntimeError(f"{root}: {result.stderr.strip() or result.stdout.strip() or 'Git command failed'}")


class RemoteAdvanced(RuntimeError):
    """Git rejected an ordinary push because the remote feature branch advanced."""
