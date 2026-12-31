"""Wait for external review feedback on the current branch: its GitHub pull request, or the default branch's checks."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from agent_flow.adapters.clock import Clock
from agent_flow.adapters.git import GitWorkspaceError, SubprocessGitAdapter, TargetGit, github_repository
from agent_flow.adapters.github import (
    Check,
    CheckSnapshot,
    Comment,
    GitHubAdapter,
    GitHubError,
    PullRequest,
    TransientGitHubError,
)
from agent_flow.models import ProjectConfig, ProjectPaths
from agent_flow.storage import digest, local_lock, normalize_remote, read_json, write_json

if TYPE_CHECKING:
    from agent_flow.workspace_context import WorkspaceContext


@dataclass(frozen=True)
class WaitingForPush:
    target: Target
    head: str

    def __str__(self) -> str:
        return f"Waiting for a push: local work is not in {self.head}"


SCHEMA_VERSION = 2
WORKSPACE_SCHEMA_VERSION = 3
ERROR_CODE = "watch_failed"
POLL_SECONDS = 60
SETTLE = timedelta(minutes=2)
TIMEOUT = timedelta(hours=6)


class WatchError(RuntimeError):
    """The watch cannot continue; reported as `watch_failed`."""


@dataclass(frozen=True)
class Target:
    branch: str
    remote: str
    remote_branch: str
    repository: str


@dataclass
class _Tracking:
    """What this watch has observed for one branch since it started following it."""

    target: Target
    previous: dict[str, Any]
    repositories: list[str]
    default_branch: bool = False
    baseline: str | None = None
    """With no previous report, a remote head that does not hold the local work; only a different head is new."""
    head: str | None = None
    head_found_at: datetime | None = None
    pull_request_found_at: datetime | None = None
    snapshots: list[CheckSnapshot] | None = None
    last_check_change_at: datetime | None = None
    counts_reported: dict[str, tuple[int, int]] = field(default_factory=dict)
    details_unavailable: set[str] = field(default_factory=set)
    comments_seen: set[str] = field(default_factory=set)
    last_new_comment_at: datetime | None = None
    waiting_for: str = ""
    pull_request: PullRequest | None = None
    pending_head: bool = False


@dataclass(frozen=True)
class _Outcome:
    summary: dict[str, Any]
    evidence: dict[str, Any]


@dataclass
class _Retry:
    progress: Callable[[str], None]
    label: str
    failures: int = 0

    def failed(self, exc: TransientGitHubError) -> None:
        self.failures += 1
        if self.failures == 5:
            raise WatchError(f"{self.label}: five consecutive transient GitHub failures: {exc}") from exc
        self.progress(f"{self.label}: transient GitHub failure ({self.failures}/5): {exc}")


def read_target(git: TargetGit) -> Target:
    """Read the current branch and its GitHub remote from local Git."""
    try:
        checkout = git.checkout_info()
        if checkout is None:
            raise WatchError("not inside a Git checkout")
        if not checkout.branch:
            raise WatchError("HEAD is detached; check out the branch to watch")
        upstream = git.upstream(checkout.branch)
    except GitWorkspaceError as exc:
        raise WatchError(str(exc)) from exc
    if upstream is not None:
        if upstream[0] not in checkout.remotes:
            raise WatchError(
                f"branch {checkout.branch} tracks remote {upstream[0]}, which is not configured; "
                "fix the branch upstream to choose the remote"
            )
        remote, remote_branch = upstream
    elif len(checkout.remotes) == 1:
        remote, remote_branch = next(iter(checkout.remotes)), checkout.branch
    elif not checkout.remotes:
        raise WatchError("the checkout has no remote to watch")
    else:
        names = ", ".join(sorted(checkout.remotes))
        raise WatchError(
            f"branch {checkout.branch} has no upstream and the checkout has several remotes ({names}); "
            "set the branch upstream to choose one"
        )
    repository = github_repository(checkout.remotes[remote])
    if repository is None:
        try:
            identity = f": {normalize_remote(checkout.remotes[remote])}"
        except ValueError:
            identity = ""
        raise WatchError(f"remote {remote} is not a GitHub repository{identity}")
    return Target(checkout.branch, remote, remote_branch, repository)


def state_file(paths: ProjectPaths, branch: str) -> Path:
    """The branch's previous report: embedded current work, or machine-local state in stealth mode."""
    if paths.external:
        assert paths.local_state is not None
        return paths.local_state / "watch" / paths.checkout_id / f"{digest(branch)}.json"
    return paths.current / "watch" / f"{digest(branch)}.json"


def saved_terminal_result(config: ProjectConfig, repository: str, branch: str, head: str, number: int) -> bool:
    """Corroborate the activity journal with the watch cursor for this checkout or member."""
    try:
        if config.workspace:
            path = config.workspace.record.state / "watch" / "workspace.json"
            member = next(item.member for item in config.workspace.members if item.member.repository == repository)
            report = read_json(path).get(member.name)
        else:
            report = read_json(state_file(config.paths, branch))
    except (OSError, ValueError, RuntimeError):
        return False
    return (
        isinstance(report, dict)
        and report.get("schema_version") == 1
        and report.get("repository") == repository
        and report.get("branch") == branch
        and report.get("head") == head
        and report.get("status") == ("merged" if number else "checks_finished")
        and type(report.get("pr")) is int
        and report["pr"] == number
    )


def _load_previous(path: Path, branch: str) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise WatchError(f"cannot read the previous watch report {path}: {exc}") from exc
    if not isinstance(value, dict) or value.get("branch") != branch:
        raise WatchError(f"invalid previous watch report: {path}")
    return value


def _save_previous(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    os.replace(temporary, path)


def select_pull_request(candidates: list[PullRequest]) -> PullRequest | None:
    """An open pull request wins; several open ones are ambiguous; otherwise the most recently updated."""
    open_requests = [request for request in candidates if request.state == "open"]
    if len(open_requests) > 1:
        urls = ", ".join(sorted(request.url for request in open_requests))
        raise WatchError(f"several open pull requests use this branch: {urls}")
    if open_requests:
        return open_requests[0]
    return max(candidates, key=lambda request: request.updated_at, default=None)


def find_pull_request(
    github: GitHubAdapter,
    repository: str,
    branch: str,
    candidates: list[str],
) -> PullRequest | None:
    owner = repository.split("/")[0]
    return select_pull_request(
        [request for candidate in candidates for request in github.pull_requests(candidate, owner, branch)]
    )


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def comments_since(comments: list[Comment], since: str | None) -> list[Comment]:
    """Keep comments created at or after the cursor, oldest first."""
    cursor = _parse(since) if since else None
    kept = [comment for comment in comments if cursor is None or _parse(comment.created_at) >= cursor]
    return sorted(kept, key=lambda comment: (_parse(comment.created_at), comment.url))


def _comment_row(comment: Comment) -> dict[str, Any]:
    row: dict[str, Any] = {
        "kind": comment.kind,
        "author": comment.author,
        "created_at": comment.created_at,
        "url": comment.url,
        "body": comment.body,
    }
    if comment.kind == "review_comment":
        row["path"] = comment.path
        row["line"] = comment.line
    return row


def _check_row(check: Check) -> dict[str, Any]:
    return {"name": check.name, "kind": check.kind, "conclusion": check.conclusion, "url": check.url}


def _snapshot_row(snapshot: CheckSnapshot, details_available: bool) -> dict[str, Any]:
    return {
        "repository": snapshot.repository,
        "state": snapshot.state,
        "total": snapshot.total,
        "pending": snapshot.pending,
        "failed": snapshot.failed,
        "check_runs": snapshot.check_runs,
        "commit_statuses": snapshot.commit_statuses,
        "details_available": details_available,
        "url": f"https://github.com/{snapshot.repository}/commit/{snapshot.commit}/checks",
    }


class Watch:
    """One blocking watch: poll the current branch until something is worth an agent's attention."""

    def __init__(
        self,
        paths: ProjectPaths,
        git: SubprocessGitAdapter,
        github: GitHubAdapter,
        clock: Clock,
        progress: Callable[[str | WaitingForPush], None],
        journal: Path | None = None,
    ) -> None:
        self.paths = paths
        self.git = git
        self.journal = journal
        self.github = github
        self.clock = clock
        self.progress = progress

    def run(self) -> dict[str, Any]:
        started = self.clock.now()
        tracking: _Tracking | None = None
        self.starting_target: Target | None = None
        self.current_target: Target | None = None
        retry = _Retry(self.progress, "")
        while True:
            now = self.clock.now()
            target = read_target(self.git)
            if self.starting_target is None:
                self.starting_target = target
            switched = self.current_target is not None and self.current_target != target
            if self.current_target != target:
                tracking = None
                retry = _Retry(self.progress, target.repository)
                self.current_target = target
            if now - started >= TIMEOUT:
                tracking = tracking or _Tracking(
                    target, _load_previous(state_file(self.paths, target.branch), target.branch), []
                )
                return self._summary(
                    "timed_out", tracking, started, tracking.previous.get("head"), tracking.pull_request
                )
            try:
                if tracking is None:
                    prior = _load_previous(state_file(self.paths, target.branch), target.branch)
                    tracking = self._follow(target, prior, switched=switched)
                outcome = self._poll(tracking, now, started)
            except TransientGitHubError as exc:
                retry.failed(exc)
            else:
                retry.failures = 0
                if outcome is not None:
                    _save_previous(state_file(self.paths, target.branch), outcome.evidence)
                    return outcome.summary
            self.clock.sleep(POLL_SECONDS)

    def _follow(
        self, target: Target, previous: dict[str, Any], *, switched: bool = False, workspace: bool = False
    ) -> _Tracking:
        verb = "Switched to" if switched else "Watching"
        try:
            repository = self.github.repository(target.repository)
            default_branch = target.remote_branch == repository.default_branch
            note = "; default branch, no pull request needed" if default_branch else ""
            self.progress(f"{verb} {target.repository} branch {target.remote_branch} (remote {target.remote}){note}")
            tracking = _Tracking(
                target,
                previous,
                [target.repository, *([repository.parent] if repository.parent else [])],
                default_branch,
            )
            if "head" not in previous:
                tracking.baseline = self._baseline(target, workspace=workspace)
        except TransientGitHubError:
            raise
        except GitHubError as exc:
            raise WatchError(str(exc)) from exc
        return tracking

    def _baseline(self, target: Target, *, workspace: bool = False) -> str | None:
        """The current remote head when it does not hold the local work: local HEAD differs or the tree is dirty."""
        remote = self.github.branch_head(target.repository, target.remote_branch)
        if remote is None:
            return None
        try:
            local = self.git.branch_tip(target.branch) if workspace else self.git.head()
            adopted = local == remote and not self.git.has_changes(exclude=self.journal)
        except GitWorkspaceError as exc:
            raise WatchError(str(exc)) from exc
        if adopted:
            return None
        self.progress(WaitingForPush(target, remote))
        return remote

    def _poll(
        self,
        tracking: _Tracking,
        now: datetime,
        started: datetime,
        *,
        workspace: bool = False,
    ) -> _Outcome | None:
        target = tracking.target
        tracking.pending_head = False
        try:
            request = tracking.pull_request = find_pull_request(
                self.github,
                target.repository,
                target.remote_branch,
                tracking.repositories,
            )
            if request is not None:
                from agent_flow.review_scope import observe

                observe(
                    self.paths,
                    self.git.root,
                    request,
                    remote=target.remote if request.repository.lower() == target.repository.lower() else None,
                )
            if request is not None and request.state != "open":
                return self._closed(tracking, started, request, workspace=workspace)
            if request is None:
                tracking.pull_request_found_at = None
            elif tracking.pull_request_found_at is None:
                tracking.pull_request_found_at = now
                self.progress(f"Found pull request {request.url}")
            head = self.github.branch_head(target.repository, target.remote_branch)
            if head is None:
                self._waiting(tracking, f"Waiting for branch {target.remote_branch} on {target.repository}")
                return None
            if head != tracking.previous.get("head", tracking.baseline):
                tracking.pending_head = True
                return self._new_head(tracking, now, started, head, request)
            if request is not None and tracking.previous.get("cursor"):
                return self._new_comments(tracking, now, started, head, request)
            return None
        except TransientGitHubError:
            raise
        except GitHubError as exc:
            raise WatchError(str(exc)) from exc

    def _new_head(
        self, tracking: _Tracking, now: datetime, started: datetime, head: str, request: PullRequest | None
    ) -> _Outcome | None:
        if head != tracking.head:
            tracking.head, tracking.head_found_at = head, now
            tracking.snapshots, tracking.last_check_change_at, tracking.counts_reported = None, None, {}
            self.progress(f"Found new head {head}")
        if request is None and not tracking.default_branch:
            self._waiting(tracking, f"Waiting for a pull request for {tracking.target.remote_branch}")
            return None
        snapshots = self._snapshots(tracking, request, head)
        self._observe_checks(tracking, snapshots, now)
        assert tracking.head_found_at is not None
        settle_start = max(tracking.head_found_at, tracking.pull_request_found_at or tracking.head_found_at)
        assert tracking.last_check_change_at is not None
        quiet = now - tracking.last_check_change_at >= SETTLE
        if any(snapshot.pending for snapshot in snapshots) or now - settle_start < SETTLE or not quiet:
            return None
        since = tracking.previous.get("cursor")
        cursor = self.clock.now()
        comments = [] if request is None else comments_since(self.github.comments(request, since), since)
        checks: list[Check] = []
        summary: list[dict[str, Any]] = []
        for snapshot in snapshots:
            details = self.github.checks(snapshot.repository, head)
            checks.extend(details.checks)
            summary.append(_snapshot_row(snapshot, details.available))
            if not details.available and snapshot.repository not in tracking.details_unavailable:
                tracking.details_unavailable.add(snapshot.repository)
                self.progress(
                    f"Named check details unavailable for {snapshot.repository}: permission denied; using aggregates"
                )
        final = self._snapshots(tracking, request, head)
        if self._observe_checks(tracking, final, self.clock.now()):
            return None
        if self.github.branch_head(tracking.target.repository, tracking.target.remote_branch) != head:
            return None
        return self._finish("checks_finished", tracking, started, head, request, checks, comments, cursor, summary)

    def _snapshots(self, tracking: _Tracking, request: PullRequest | None, head: str) -> list[CheckSnapshot]:
        """Aggregate checks in the branch's repository and, for a fork PR, in the parent."""
        repositories = dict.fromkeys([tracking.target.repository, *([request.repository] if request else [])])
        return [self.github.check_snapshot(repository, head) for repository in repositories]

    def _observe_checks(self, tracking: _Tracking, snapshots: list[CheckSnapshot], now: datetime) -> bool:
        changed = snapshots != tracking.snapshots
        if changed:
            tracking.snapshots, tracking.last_check_change_at = snapshots, now
        for snapshot in snapshots:
            counts = snapshot.total, snapshot.pending
            if tracking.counts_reported.get(snapshot.repository) != counts:
                tracking.counts_reported[snapshot.repository] = counts
                self.progress(
                    f"Checks on {snapshot.commit[:12]}: {snapshot.total} known, {snapshot.pending} pending ({snapshot.repository})"
                )
        return changed

    def _new_comments(
        self, tracking: _Tracking, now: datetime, started: datetime, head: str, request: PullRequest
    ) -> _Outcome | None:
        cursor = self.clock.now()
        comments = comments_since(
            self.github.comments(request, tracking.previous["cursor"]), tracking.previous["cursor"]
        )
        urls = {comment.url for comment in comments}
        if urls - tracking.comments_seen:
            tracking.comments_seen |= urls
            tracking.last_new_comment_at = now
            self.progress(f"Found {len(comments)} new comment(s); waiting for two quiet minutes")
        if not comments or tracking.last_new_comment_at is None or now - tracking.last_new_comment_at < SETTLE:
            return None
        return self._finish("comments", tracking, started, head, request, [], comments, cursor)

    def _closed(
        self,
        tracking: _Tracking,
        started: datetime,
        request: PullRequest,
        *,
        workspace: bool,
    ) -> _Outcome | None:
        since = tracking.previous.get("cursor")
        cursor = self.clock.now()
        comments = comments_since(self.github.comments(request, since), since)
        if (
            workspace
            and not comments
            and request.head == tracking.previous.get("head")
            and request.state == tracking.previous.get("status")
        ):
            return None
        return self._finish(request.state, tracking, started, request.head, request, [], comments, cursor)

    def _finish(
        self,
        status: str,
        tracking: _Tracking,
        started: datetime,
        head: str,
        request: PullRequest | None,
        checks: list[Check],
        comments: list[Comment],
        cursor: datetime,
        check_summary: list[dict[str, Any]] | None = None,
    ) -> _Outcome:
        summary = self._summary(status, tracking, started, head, request)
        summary["checks"] = [_check_row(check) for check in checks]
        summary["check_summary"] = check_summary
        summary["comments"] = [_comment_row(comment) for comment in comments]
        return _Outcome(
            summary,
            {
                "schema_version": 1,
                "repository": tracking.target.repository,
                "pr": request.number if request else 0,
                "branch": tracking.target.branch,
                "head": head,
                "cursor": _iso(cursor),
                "status": status,
                "reported_at": summary["finished_at"],
            },
        )

    def _summary(
        self, status: str, tracking: _Tracking, started: datetime, head: str | None, request: PullRequest | None
    ) -> dict[str, Any]:
        target = tracking.target
        return {
            "schema_version": SCHEMA_VERSION,
            "status": status,
            "repository": target.repository,
            "remote": target.remote,
            "branch": target.branch,
            "head": head,
            "pull_request": None
            if request is None
            else {"number": request.number, "url": request.url, "state": request.state},
            "checks": [],
            "check_summary": None,
            "comments": [],
            "since": tracking.previous.get("cursor"),
            "started_at": _iso(started),
            "finished_at": _iso(self.clock.now()),
        }

    def _waiting(self, tracking: _Tracking, message: str) -> None:
        if tracking.waiting_for != message:
            tracking.waiting_for = message
            self.progress(message)


@dataclass
class _FollowedMember:
    name: str
    repository: str
    target: Target
    watch: Watch
    retry: _Retry
    tracking: _Tracking | None = None

    def poll(self, previous: dict[str, Any], now: datetime, started: datetime) -> _Outcome | None:
        if not isinstance(previous, dict) or (previous and previous.get("branch") != self.target.branch):
            raise WatchError("invalid previous workspace watch evidence")
        if self.tracking is None:
            self.tracking = self.watch._follow(self.target, previous, workspace=True)
        return self.watch._poll(self.tracking, now, started, workspace=True)


class WorkspaceWatch:
    """Poll every followed branch and commit cursor updates as one report."""

    def __init__(
        self,
        paths: ProjectPaths,
        workspace: WorkspaceContext,
        github: GitHubAdapter,
        clock: Clock,
        progress: Callable[[str | WaitingForPush], None],
    ) -> None:
        self.paths = paths
        self.workspace = workspace
        self.github = github
        self.clock = clock
        self.progress = progress
        self.state = workspace.record.state / "watch" / "workspace.json"

    def run(self) -> dict[str, Any]:
        record = self.workspace.record
        lock = record.lock.with_name(record.id + ".watch.lock")
        with local_lock(lock):
            return self._run()

    def _run(self) -> dict[str, Any]:
        started = self.clock.now()
        members = self._members()
        prior = read_json(self.state) if self.state.is_file() else {}
        while (now := self.clock.now()) - started < TIMEOUT:
            outcomes = self._poll(members, prior, now, started)
            if outcomes:
                # Deletion can proceed during polling. Do not recreate state after a delete.
                with local_lock(self.workspace.record.lock):
                    if not self.workspace.record.binding.is_file():
                        raise WatchError(
                            f"{self.workspace.record.id}: workspace clone binding disappeared during watch"
                        )
                    write_json(self.state, {**prior, **{name: result.evidence for name, result in outcomes.items()}})
                return self._summary(members, outcomes, timed_out=False)
            self.clock.sleep(POLL_SECONDS)
        return self._summary(members, {}, timed_out=True)

    def _members(self) -> list[_FollowedMember]:
        branch = self.workspace.record.branch
        members = []
        for item in self.workspace.members:
            if item.member.role != "changed":
                continue
            name, repository = item.member.name, item.member.repository
            git = SubprocessGitAdapter(item.root)
            try:
                if item.trunk is None:
                    raise WatchError("catalog trunk is unknown")
                if not git.beyond_trunk(branch, item.trunk):
                    continue
                target = _workspace_target(git, branch)
            except (OSError, ValueError, RuntimeError) as exc:
                raise WatchError(f"{name} ({repository}): {exc}") from exc
            watch = Watch(self.paths, git, self.github, self.clock, self.progress)
            members.append(_FollowedMember(name, repository, target, watch, _Retry(self.progress, name)))
        if not members:
            raise WatchError(f"{self.workspace.record.id}: no changed member has work to watch")
        return members

    def _poll(
        self,
        members: list[_FollowedMember],
        prior: dict[str, Any],
        now: datetime,
        started: datetime,
    ) -> dict[str, _Outcome]:
        outcomes = {}
        failed = pending = terminal = False
        for member in members:
            try:
                outcome = member.poll(prior.get(member.name, {}), now, started)
            except TransientGitHubError as exc:
                member.retry.failed(exc)
                failed = True
                continue
            except (OSError, ValueError, RuntimeError) as exc:
                raise WatchError(f"{member.name} ({member.target.repository}): {exc}") from exc
            member.retry.failures = 0
            if outcome:
                outcomes[member.name] = outcome
                terminal |= outcome.summary["status"] in {"merged", "closed"}
            elif member.tracking:
                pending |= member.tracking.pending_head
        return outcomes if not failed and (terminal or not pending) else {}

    def _summary(
        self,
        members: list[_FollowedMember],
        outcomes: dict[str, _Outcome],
        *,
        timed_out: bool,
    ) -> dict[str, Any]:
        return {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "workspace": {"id": self.workspace.record.id, "branch": self.workspace.record.branch},
            "timed_out": timed_out,
            "members": [
                {
                    "member": member.name,
                    "repository": member.repository,
                    "summary": outcomes[member.name].summary if member.name in outcomes else None,
                }
                for member in members
            ],
        }


def _workspace_target(git: SubprocessGitAdapter, branch: str) -> Target:
    checkout = git.checkout_info()
    if checkout is None or checkout.root != git.root:
        raise WatchError("workspace member clone is missing")
    remote = git.branch_remote(branch)
    if remote is None and len(checkout.remotes) == 1:
        remote = next(iter(checkout.remotes))
    if remote is None or remote not in checkout.remotes:
        raise WatchError(f"workspace branch {branch!r} has no usable configured remote or sole remote")
    identity = github_repository(checkout.remotes[remote]) or github_repository(git.remote_url(remote) or "")
    if identity is None:
        raise WatchError(f"remote {remote} is not a GitHub repository")
    return Target(branch, remote, branch, identity)
