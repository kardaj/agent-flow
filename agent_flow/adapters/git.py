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


_GITHUB_REMOTE = re.compile(
    r"^(?:https://(?:[^@/]+@)?github\.com/|ssh://git@github\.com(?::22)?/|git@github\.com:|git://github\.com/)"
    r"(?P<owner>[A-Za-z0-9-]+)/(?P<name>[A-Za-z0-9._-]+?)(?:\.git)?/?$"
)


def github_repository(url: str) -> str | None:
    """Return `owner/name` for a GitHub remote URL, or None for another host."""
    match = _GITHUB_REMOTE.match(url.strip())
    return f"{match['owner']}/{match['name']}" if match else None


class GitWorkspaceError(RuntimeError):
    """Git cannot inspect the state needed for a workspace fingerprint."""


GitRunner = Callable[[list[str], Path], GitCommandResult]


@dataclass(frozen=True)
class CheckoutInfo:
    root: Path
    git_dir: Path
    branch: str
    remotes: dict[str, str]


class TargetGit(Protocol):
    def checkout_info(self) -> CheckoutInfo | None: ...
    def upstream(self, branch: str) -> tuple[str, str] | None: ...


class DeliveryGit(TargetGit, Protocol):
    def head(self) -> str: ...
    def has_changes(self, *, exclude: Path | None = None) -> bool: ...
    def contains_commit(self, tip: str, commit: str) -> bool: ...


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
        names = self._workspace_result(["remote"]).stdout.splitlines()
        remotes = {name: self._workspace_result(["remote", "get-url", name]).stdout.strip() for name in names}
        return CheckoutInfo(root.resolve(), Path(git_dir).resolve(), self.current_branch(), remotes)

    def current_branch(self) -> str:
        """Return the literal branch name, even if a tag has the same short name."""
        branch = self._run(["symbolic-ref", "--quiet", "HEAD"])
        if branch.returncode == 1:
            return ""
        if branch.returncode or not branch.stdout.startswith("refs/heads/"):
            raise GitWorkspaceError(f"{self.root}: cannot inspect current branch")
        return branch.stdout.removeprefix("refs/heads/").removesuffix("\n")

    def upstream(self, branch: str) -> tuple[str, str] | None:
        """Return the branch's configured upstream remote and remote branch name, or None when it has none."""
        remote = self.branch_remote(branch)
        merge = self._config_value(f"branch.{branch}.merge")
        return (remote, merge.removeprefix("refs/heads/")) if remote is not None and merge is not None else None

    def branch_remote(self, branch: str) -> str | None:
        return self._config_value(f"branch.{branch}.remote")

    def remote_url(self, remote: str) -> str | None:
        """Return the stored fetch URL before Git applies URL rewrites."""
        return self._config_value(f"remote.{remote}.url")

    def fetch_url(self, remote: str) -> str:
        """Return the effective fetch URL used for remote-tracking refs."""
        return self._workspace_result(["remote", "get-url", "--", remote]).stdout.strip()

    def push_urls(self, remote: str) -> list[str]:
        result = self._run(["remote", "get-url", "--push", "--all", "--", remote])
        if result.returncode:
            raise GitWorkspaceError(f"cannot resolve push destination for {remote!r}")
        return result.stdout.splitlines()

    def _config_value(self, key: str) -> str | None:
        result = self._run(["config", "--get", key])
        if result.returncode == 1:
            return None
        if result.returncode:
            raise GitWorkspaceError(result.stderr.strip() or f"cannot read Git configuration {key}")
        return result.stdout.removesuffix("\n")

    def ref(self, name: str) -> str | None:
        result = self._run(["rev-parse", "--verify", "--quiet", "--end-of-options", name])
        if result.returncode == 1:
            return None
        if result.returncode:
            raise GitWorkspaceError(f"{self.root}: {result.stderr.strip() or f'cannot inspect {name}'}")
        commit = result.stdout.removesuffix("\n")
        _validate_object_id(commit, name)
        return commit

    def contains_commit(self, tip: str, commit: str) -> bool:
        """Check exact provider object IDs, without fetching or relying on tracking refs."""
        _validate_object_id(tip, "remote tip")
        _validate_object_id(commit, "delivery")
        if tip == commit:
            return True
        result = self._run(["--no-replace-objects", "merge-base", "--is-ancestor", commit, tip])
        if result.returncode not in {0, 1}:
            raise GitWorkspaceError(f"Cannot establish delivery ancestry at {tip} from available history")
        return result.returncode == 0

    def staged_diff(self, *options: str) -> str:
        return self._workspace_result(["diff", "--cached", "--no-ext-diff", "--no-textconv", *options]).stdout

    def remote_revision(self, url: str, branch: str) -> str:
        ref = f"refs/heads/{branch}"
        result = self._run(["ls-remote", "--exit-code", "--heads", "--", url, ref])
        fields = result.stdout.split()
        if result.returncode or len(fields) != 2 or fields[1] != ref:
            raise GitWorkspaceError(f"Cannot resolve remote trunk {branch}. Check catalog and Git access.")
        _validate_object_id(fields[0], ref)
        return fields[0]

    def remote_branch_exists(self, remote: str, branch: str) -> bool:
        """Check a remote without fetching or updating tracking refs."""
        result = self._run(["ls-remote", "--exit-code", "--heads", "--", remote, f"refs/heads/{branch}"])
        if result.returncode not in {0, 2}:
            raise GitWorkspaceError(f"{self.root}: {result.stderr.strip() or 'cannot inspect remote branch'}")
        return result.returncode == 0

    def branch_tip(self, branch: str) -> str | None:
        return self.ref(f"refs/heads/{branch}")

    def beyond_trunk(self, branch: str, trunk: str) -> bool:
        tip = self.branch_tip(branch)
        base = self.ref(f"refs/remotes/origin/{trunk}")
        if tip is None or base is None:
            raise GitWorkspaceError(f"{self.root}: cannot compare branch {branch!r} with remote trunk {trunk!r}")
        return bool(self._workspace_result(["rev-list", "--max-count=1", f"{base}..{tip}"]).stdout)

    def has_unpushed(self, branch: str, remote: str) -> bool:
        """Compare a branch tip to this clone's last known destination."""
        tip = self.branch_tip(branch)
        if tip is None:
            return False
        destination = self.ref(f"refs/remotes/{remote}/{branch}")
        if destination is None:
            # A fresh workspace branch at the remote trunk has nothing to publish.
            return bool(
                self._workspace_result(["rev-list", "--max-count=1", tip, "--not", f"--remotes={remote}"]).stdout
            )
        return bool(self._workspace_result(["rev-list", "--max-count=1", f"{destination}..{tip}"]).stdout)

    def local_work(self, prefix: str = "") -> tuple[list[str], bool]:
        """Include private refs and stashes invisible to the parent checkout's status."""
        findings, ignored = self._checkout_work()
        if prefix:
            findings = [f"{prefix}: {finding}" for finding in findings]
        root = self.root.resolve()
        for relative in self.workspace_gitlinks():
            path = root / relative
            label = f"{prefix}/{relative}" if prefix else relative
            if path.resolve() != path or not (path / ".git").exists():
                findings.append(f"{label}: cannot verify submodule checkout")
                continue
            nested = SubprocessGitAdapter(path, self._runner)
            checkout = nested.checkout_info()
            if checkout is None or checkout.root != path:
                findings.append(f"{label}: cannot verify submodule checkout")
                continue
            child_findings, child_ignored = nested.local_work(label)
            findings.extend(child_findings)
            ignored = ignored or child_ignored
        return findings, ignored

    def _checkout_work(self) -> tuple[list[str], bool]:
        findings = []
        if self.has_changes():
            findings.append("uncommitted or untracked changes")
        if self.ref("refs/stash") is not None:
            findings.append("stash")
        branches = self._workspace_result(["for-each-ref", "--format=%(refname)", "refs/heads"]).stdout.splitlines()
        if (
            not self.current_branch()
            and self.ref("HEAD") is not None
            and self._workspace_result(["rev-list", "--max-count=1", "HEAD", "--not", "--remotes"]).stdout
        ):
            findings.append("HEAD has commits absent from remote-tracking branches")
        for ref in branches:
            if self._workspace_result(["rev-list", "--max-count=1", ref, "--not", "--remotes"]).stdout:
                findings.append(
                    f"local branch {ref.removeprefix('refs/heads/')} has commits absent from remote-tracking branches"
                )
        # A clone cannot tell its own tags from fetched ones offline, so any tag-only commit counts as local work.
        if self._workspace_result(["rev-list", "--max-count=1", "--tags", "--not", "--remotes"]).stdout:
            findings.append("a tag has commits absent from remote-tracking branches")
        ignored = self._workspace_result(
            ["ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z"]
        ).stdout
        return findings, bool(ignored)

    def review_base(self, head: str, tip: str) -> str | None:
        _validate_object_id(head, "HEAD")
        _validate_object_id(tip, "target")
        result = self._run(["merge-base", head, tip])
        if result.returncode == 1:
            return None
        commit = result.stdout.strip()
        _validate_object_id(commit, "merge base")
        return commit

    def review_paths(self, base: str | None) -> dict[str, list[str]]:
        def paths(*args: str) -> list[str]:
            if args[0] == "ls-files":
                return list(self._workspace_entries([*args, "-z"]))
            return list(self._workspace_entries([*args[:3], "-z", *args[3:], "--"]))

        diff = ("diff", "--name-only", "--no-renames")
        return {
            "committed": paths(*diff, base, "HEAD") if base else [],
            "staged": paths(*diff, "--cached"),
            "unstaged": paths(*diff),
            "untracked": paths("ls-files", "--others", "--exclude-standard"),
        }

    def changed_paths(self, base: str) -> list[str]:
        tracked = self._workspace_entries(["diff", "--name-only", "--no-renames", "-z", base, "--"])
        new = self._workspace_entries(["ls-files", "--others", "--exclude-standard", "-z"])
        return sorted(set(tracked + new))

    def latest_commit_time(self) -> float:
        return float(self._workspace_result(["log", "-1", "--all", "--format=%ct"]).stdout or 0)

    def workspace_files(self) -> tuple[str, ...]:
        """Ask Git for tracked paths and untracked paths it does not ignore."""

        entries = self._workspace_entries(["ls-files", "--cached", "--others", "--exclude-standard", "-z"])
        for path in entries:
            _validate_workspace_path(path)
        return entries

    def tree_files(self, commit: str) -> dict[str, str]:
        """Map snapshot paths to regular-file blob IDs; keep links and submodules opaque."""
        files = {}
        for entry in self._workspace_entries(["ls-tree", "-rz", commit]):
            metadata, path = entry.split("\t", 1)
            mode, _, oid = metadata.split()
            _validate_workspace_path(path)
            files[path] = oid if mode in {"100644", "100755"} else ""
        return files

    def blob_text(self, oid: str) -> str:
        return self._workspace_result(["cat-file", "blob", oid]).stdout

    def blob_bytes(self, oid: str) -> bytes:
        result = subprocess.run(["git", "cat-file", "blob", oid], cwd=self.root, capture_output=True)
        if result.returncode:
            raise GitWorkspaceError(
                f"{self.root}: {result.stderr.decode(errors='replace').strip() or 'cannot read Git blob'}"
            )
        return result.stdout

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

    def path_has_changes(self, path: Path) -> bool:
        relative = path.relative_to(self.root)
        return bool(
            self._workspace_result(
                [
                    "--no-optional-locks",
                    "status",
                    "--porcelain",
                    "-z",
                    "--untracked-files=normal",
                    "--",
                    f":(top,literal){relative}",
                ]
            ).stdout
        )

    def has_changes(self, *, exclude: Path | None = None) -> bool:
        """Whether tracked or non-ignored untracked files have changes in scope."""
        args = ["--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=normal"]
        if exclude is not None and exclude.is_relative_to(self.root):
            args.extend(["--", ".", f":(top,exclude,literal){exclude.relative_to(self.root)}"])
        return bool(self._workspace_result(args).stdout)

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
