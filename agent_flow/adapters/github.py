"""GitHub access backed by the installed ``gh`` CLI."""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import quote


@dataclass(frozen=True)
class Repository:
    parent: str | None
    """The parent `owner/name` when the repository is a fork."""
    default_branch: str


@dataclass(frozen=True)
class PullRequest:
    number: int
    url: str
    state: str
    """`open`, `merged` or `closed`."""
    repository: str
    """`owner/name` of the repository the pull request belongs to."""
    head: str
    updated_at: str
    head_repository: str | None = None
    head_branch: str | None = None
    base_branch: str | None = None
    merge_commit: str | None = None


@dataclass(frozen=True)
class Check:
    key: str
    """Stable identity across polls, such as the check run id or status context."""
    name: str
    kind: str
    """`check_run` or `status`."""
    finished: bool
    conclusion: str | None
    url: str | None


CHECK_PENDING = frozenset({"QUEUED", "PENDING", "IN_PROGRESS", "WAITING"})
CHECK_FAILED = frozenset({"FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STALE", "STARTUP_FAILURE"})
CHECK_STATES = CHECK_PENDING | CHECK_FAILED | {"SUCCESS", "NEUTRAL", "SKIPPED", "COMPLETED"}
STATUS_PENDING = frozenset({"PENDING", "EXPECTED"})
STATUS_FAILED = frozenset({"FAILURE", "ERROR"})
STATUS_STATES = STATUS_PENDING | STATUS_FAILED | {"SUCCESS"}

_ROLLUP_QUERY = """query($owner: String!, $name: String!, $commit: GitObjectID!) {
  repository(owner: $owner, name: $name) {
    object(oid: $commit) { ... on Commit {
      oid
      statusCheckRollup {
        state
        contexts {
          totalCount checkRunCount statusContextCount
          checkRunCountsByState { state count }
          statusContextCountsByState { state count }
        }
      }
    } }
  }
}"""


@dataclass(frozen=True)
class CheckSnapshot:
    """Validated aggregate counts for one repository and exact commit; no individual access required."""

    repository: str
    commit: str
    state: str | None
    check_runs: dict[str, int]
    commit_statuses: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.check_runs.values()) + sum(self.commit_statuses.values())

    @property
    def pending(self) -> int:
        return _sum_states(self.check_runs, CHECK_PENDING) + _sum_states(self.commit_statuses, STATUS_PENDING)

    @property
    def failed(self) -> int:
        return _sum_states(self.check_runs, CHECK_FAILED) + _sum_states(self.commit_statuses, STATUS_FAILED)


@dataclass(frozen=True)
class CheckDetails:
    checks: list[Check]
    available: bool
    """Complete latest-only retrieval, without asserting equality to broader aggregate counts."""


@dataclass(frozen=True)
class Comment:
    kind: str
    """`comment`, `review` or `review_comment`."""
    author: str
    created_at: str
    url: str
    body: str
    path: str | None = None
    line: int | None = None


class GitHubError(RuntimeError):
    """GitHub rejected or could not serve a request, or `gh` is unavailable."""


class TransientGitHubError(GitHubError):
    """A transport, server or rate-limit failure eligible for another poll."""


class GitHubAdapter(Protocol):
    def repository(self, repository: str) -> Repository:
        """Return the repository's fork parent and default branch."""

    def branch_head(self, repository: str, branch: str) -> str | None:
        """Return the branch's head commit, or None when the branch does not exist."""

    def pull_requests(self, repository: str, head_owner: str, branch: str) -> list[PullRequest]:
        """Return every pull request in `repository` whose head is `head_owner:branch`, in any state."""

    def create_pull_request(self, repository: str, branch: str, base: str, title: str, body: str) -> PullRequest:
        """Open a non-draft pull request within the published repository."""

    def check_snapshot(self, repository: str, commit: str) -> CheckSnapshot:
        """Return validated aggregate counts for an exact commit."""

    def checks(self, repository: str, commit: str) -> CheckDetails:
        """Return latest details; only a positively identified permission denial makes them unavailable."""

    def comments(self, pull_request: PullRequest, since: str | None) -> list[Comment]:
        """Return conversation comments, submitted reviews and inline review comments; `since` is only a hint."""


GhRunner = Callable[[list[str], str | None], subprocess.CompletedProcess[str]]


class GhGitHubAdapter:
    """GitHub REST and GraphQL through `gh api`, which owns authentication."""

    def __init__(self, runner: GhRunner | None = None) -> None:
        self._runner = runner or _run_gh

    def repository(self, repository: str) -> Repository:
        endpoint = f"repos/{repository}"
        raw = self._object(endpoint)
        parent, default_branch = raw.get("parent"), raw.get("default_branch")
        if not isinstance(default_branch, str) or not default_branch:
            raise GitHubError(f"unexpected GitHub response for {endpoint}: no default branch")
        if parent is not None and (not isinstance(parent, dict) or not isinstance(parent.get("full_name"), str)):
            raise GitHubError(f"unexpected GitHub response for {endpoint}: invalid fork parent")
        return Repository(parent["full_name"] if parent is not None else None, default_branch)

    def branch_head(self, repository: str, branch: str) -> str | None:
        endpoint = f"repos/{repository}/git/ref/heads/{quote(branch, safe='/')}"
        try:
            ref = self._object(endpoint)
        except _NotFoundError:
            return None
        obj = ref.get("object")
        sha = obj.get("sha") if isinstance(obj, dict) else None
        if not _valid_sha(sha):
            raise GitHubError(f"unexpected GitHub response for {endpoint}: invalid branch head")
        assert isinstance(sha, str)
        return sha

    def pull_requests(self, repository: str, head_owner: str, branch: str) -> list[PullRequest]:
        head = quote(f"{head_owner}:{branch}", safe="")
        endpoint = f"repos/{repository}/pulls?state=all&head={head}&per_page=100"
        return [_pull_request(raw, repository, endpoint) for raw in self._items(endpoint, ".[]")]

    def create_pull_request(self, repository: str, branch: str, base: str, title: str, body: str) -> PullRequest:
        endpoint = f"repos/{repository}/pulls"
        args = ["--method", "POST"]
        for key, value in (("head", branch), ("base", base), ("title", title), ("body", body)):
            args.extend(["-f", f"{key}={value}"])
        raw = self._json(self._api([*args, endpoint]), endpoint)
        return _pull_request(raw, repository, endpoint)

    def check_snapshot(self, repository: str, commit: str) -> CheckSnapshot:
        owner, name = repository.split("/", 1)
        raw = self._json(
            self._api(
                [
                    "graphql",
                    "-f",
                    f"query={_ROLLUP_QUERY}",
                    "-f",
                    f"owner={owner}",
                    "-f",
                    f"name={name}",
                    "-f",
                    f"commit={commit}",
                ],
                repository=repository,
            ),
            "graphql",
        )
        try:
            errors = raw.get("errors")
            if (
                isinstance(errors, list)
                and errors
                and all(
                    isinstance(error, dict)
                    and (error.get("type") == "RATE_LIMITED" or _transient(str(error.get("message", ""))))
                    for error in errors
                )
            ):
                raise TransientGitHubError(f"GitHub could not serve check summary for {repository}@{commit}: {errors}")
            if errors:
                raise ValueError("GraphQL errors")
            resolved = raw["data"]["repository"]["object"]
            if resolved["oid"] != commit:
                raise ValueError("missing or mismatched commit")
            rollup = resolved["statusCheckRollup"]
            if rollup is None:
                return CheckSnapshot(repository, commit, None, {}, {})
            state, contexts = rollup["state"], rollup["contexts"]
            if state not in STATUS_STATES:
                raise ValueError("unknown rollup state")
            runs = _state_counts(contexts["checkRunCountsByState"], CHECK_STATES)
            statuses = _state_counts(contexts["statusContextCountsByState"], STATUS_STATES)
            for field, expected in (
                ("checkRunCount", sum(runs.values())),
                ("statusContextCount", sum(statuses.values())),
                ("totalCount", sum(runs.values()) + sum(statuses.values())),
            ):
                if not _count(contexts[field]) or contexts[field] != expected:
                    raise ValueError(f"inconsistent {field}")
            return CheckSnapshot(repository, commit, state, runs, statuses)
        except (KeyError, TypeError, ValueError) as exc:
            raise GitHubError(f"invalid/incomplete GitHub check summary for {repository}@{commit}: {exc}") from exc

    def checks(self, repository: str, commit: str) -> CheckDetails:
        available = True
        try:
            runs = self._check_runs(repository, commit)
        except _PermissionError:
            runs, available = [], False
        try:
            statuses = self._statuses(repository, commit)
        except _PermissionError:
            statuses, available = [], False
        return CheckDetails(runs + statuses, available)

    def _check_runs(self, repository: str, commit: str) -> list[Check]:
        runs = [
            Check(
                key=f"check_run:{raw['id']}",
                name=str(raw["name"]),
                kind="check_run",
                finished=raw["status"] == "completed",
                conclusion=raw.get("conclusion"),
                url=raw.get("details_url") or raw.get("html_url"),
            )
            for raw in self._items(
                f"repos/{repository}/commits/{commit}/check-runs?filter=latest&per_page=100", ".check_runs[]"
            )
            if _valid_run(raw)
        ]
        return runs

    def _statuses(self, repository: str, commit: str) -> list[Check]:
        statuses = [
            Check(
                key=f"status:{raw['context']}",
                name=str(raw["context"]),
                kind="status",
                finished=raw["state"] != "pending",
                conclusion=None if raw["state"] == "pending" else str(raw["state"]),
                url=raw.get("target_url"),
            )
            for raw in self._items(f"repos/{repository}/commits/{commit}/status?per_page=100", ".statuses[]")
            if _valid_status(raw)
        ]
        return statuses

    def comments(self, pull_request: PullRequest, since: str | None) -> list[Comment]:
        base = f"repos/{pull_request.repository}"
        number = pull_request.number
        hint = f"&since={quote(since, safe='')}" if since else ""
        conversation = [
            _comment(raw, "comment")
            for raw in self._items(f"{base}/issues/{number}/comments?per_page=100{hint}", ".[]")
        ]
        reviews = [
            _comment(raw, "review")
            for raw in self._items(f"{base}/pulls/{number}/reviews?per_page=100", ".[]")
            if raw.get("submitted_at")
        ]
        inline = [
            _comment(raw, "review_comment")
            for raw in self._items(f"{base}/pulls/{number}/comments?per_page=100{hint}", ".[]")
        ]
        return conversation + reviews + inline

    def _object(self, endpoint: str) -> dict[str, Any]:
        return self._json(self._api([endpoint]), endpoint)

    def _items(self, endpoint: str, selector: str) -> Iterator[dict[str, Any]]:
        for line in self._api(["--paginate", "--jq", selector, endpoint]).splitlines():
            if line.strip():
                yield self._json(line, endpoint)

    @staticmethod
    def _json(text: str, endpoint: str) -> dict[str, Any]:
        try:
            value = json.loads(text)
        except ValueError as exc:
            raise GitHubError(f"unexpected GitHub response for {endpoint}: invalid JSON") from exc
        if not isinstance(value, dict):
            raise GitHubError(f"unexpected GitHub response for {endpoint}")
        return value

    def _api(self, args: list[str], *, repository: str | None = None) -> str:
        endpoint = "graphql" if args[0] == "graphql" else args[-1]
        if repository is None and endpoint.startswith("repos/"):
            repository = "/".join(endpoint.split("/")[1:3])
        command = ["gh", "api", "-H", "Accept: application/vnd.github+json", *args]
        try:
            result = self._runner(command, repository)
        except subprocess.TimeoutExpired as exc:
            raise TransientGitHubError(f"gh api {endpoint} timed out") from exc
        except FileNotFoundError as exc:
            raise GitHubError("gh is not installed; install the GitHub CLI and authenticate it") from exc
        if result.returncode:
            detail = (result.stderr or result.stdout).strip() or f"gh exited with status {result.returncode}"
            message = f"gh api {endpoint} failed: {detail}"
            if _transient(detail):
                raise TransientGitHubError(message)
            if (
                "HTTP 403" in detail
                and any(
                    phrase in detail.lower()
                    for phrase in (
                        "resource not accessible by personal access token",
                        "resource not accessible by integration",
                    )
                )
                and "rate limit" not in detail.lower()
            ):
                raise _PermissionError(message)
            raise _NotFoundError(message) if "HTTP 404" in detail else GitHubError(message)
        return result.stdout


class _NotFoundError(GitHubError):
    pass


def _transient(detail: str) -> bool:
    message = detail.lower()
    if status := re.search(r"\bhttp ([1-5]\d\d)\b", message):
        code = int(status[1])
        return code >= 500 or code == 429 or (code == 403 and "rate limit" in message)
    if re.search(r'(?im)^(?:gh: )?(?:get|head|post|put|patch|delete) "https?://[^"\r\n]+": \S', detail):
        # gh uses Go's HTTP client, which reports transport errors as method, URL, and cause.
        return True
    return any(
        phrase in message
        for phrase in (
            "rate limit",
            "connection reset",
            "connection refused",
            "connection timed out",
            "i/o timeout",
            "tls handshake timeout",
            "network is unreachable",
            "no such host",
            "could not resolve host",
            "temporary failure in name resolution",
            "unexpected eof",
        )
    )


def _pull_request(raw: dict[str, Any], repository: str, endpoint: str) -> PullRequest:
    number, url, state = raw.get("number"), raw.get("html_url"), raw.get("state")
    head, updated = raw.get("head"), raw.get("updated_at")
    sha = head.get("sha") if isinstance(head, dict) else None
    if (
        type(number) is not int
        or number < 1
        or not isinstance(url, str)
        or not url.startswith("https://")
        or state not in ("open", "closed")
        or not isinstance(sha, str)
        or not _valid_sha(sha)
        or not isinstance(updated, str)
        or not _valid_timestamp(updated)
    ):
        raise GitHubError(f"unexpected GitHub response for {endpoint}: invalid pull request")
    merged_at = raw.get("merged_at")
    if "merged_at" not in raw or (merged_at is not None and (state != "closed" or not _valid_timestamp(merged_at))):
        raise GitHubError(f"unexpected GitHub response for {endpoint}: invalid pull request merge state")
    head_repo = head.get("repo") if isinstance(head, dict) else None
    base = raw.get("base")
    return PullRequest(
        number,
        url,
        "merged" if merged_at is not None else state,
        repository,
        sha,
        updated,
        head_repo.get("full_name") if isinstance(head_repo, dict) else None,
        head.get("ref") if isinstance(head, dict) else None,
        base.get("ref") if isinstance(base, dict) else None,
        raw.get("merge_commit_sha") if _valid_sha(raw.get("merge_commit_sha")) else None,
    )


def _valid_sha(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", value) is not None


def _valid_timestamp(value: object) -> bool:
    try:
        return isinstance(value, str) and datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def _comment(raw: dict[str, Any], kind: str) -> Comment:
    timestamp = raw.get("submitted_at" if kind == "review" else "created_at")
    url, body = raw.get("html_url"), raw.get("body")
    path = raw.get("path") if kind == "review_comment" else None
    line = raw.get("line") if raw.get("line") is not None else raw.get("original_line")
    if (
        not isinstance(timestamp, str)
        or not _valid_timestamp(timestamp)
        or not isinstance(url, str)
        or not url
        or (body is not None and not isinstance(body, str))
        or (path is not None and not isinstance(path, str))
        or (line is not None and type(line) is not int)
    ):
        raise GitHubError(f"invalid GitHub {kind} response")
    return Comment(kind, _login(raw), timestamp, url, body or "", path, line if kind == "review_comment" else None)


class _PermissionError(GitHubError):
    pass


def _count(value: Any) -> bool:
    return type(value) is int and value >= 0


def _state_counts(raw: Any, states: frozenset[str]) -> dict[str, int]:
    if not isinstance(raw, list):
        raise ValueError("missing state counts")
    counts: dict[str, int] = {}
    seen: set[str] = set()
    for item in raw:
        state, count = item["state"], item["count"]
        if state not in states or state in seen or not _count(count):
            raise ValueError("invalid or duplicate state count")
        seen.add(state)
        if count:
            counts[state] = count
    return counts


def _sum_states(counts: dict[str, int], states: frozenset[str]) -> int:
    return sum(count for state, count in counts.items() if state in states)


def _valid_run(raw: dict[str, Any]) -> bool:
    if (
        not _count(raw.get("id"))
        or not isinstance(raw.get("name"), str)
        or not raw["name"]
        or not isinstance(raw.get("status"), str)
        or raw.get("status") not in {"queued", "in_progress", "completed", "waiting", "requested", "pending"}
        or (raw.get("conclusion") is not None and not isinstance(raw["conclusion"], str))
        or any(raw.get(field) is not None and not isinstance(raw[field], str) for field in ("details_url", "html_url"))
    ):
        raise GitHubError("invalid GitHub check-run details")
    return True


def _valid_status(raw: dict[str, Any]) -> bool:
    if (
        not isinstance(raw.get("context"), str)
        or not raw["context"]
        or not isinstance(raw.get("state"), str)
        or raw.get("state") not in {"pending", "success", "failure", "error"}
        or (raw.get("target_url") is not None and not isinstance(raw["target_url"], str))
    ):
        raise GitHubError("invalid GitHub commit-status details")
    return True


def _login(raw: dict[str, Any]) -> str:
    user = raw.get("user")
    return str(user.get("login", "")) if isinstance(user, dict) else ""


def _run_gh(command: list[str], repository: str | None) -> subprocess.CompletedProcess[str]:
    environment = {**os.environ, "GH_REPO": repository} if repository else None
    return subprocess.run(
        command,
        text=True,
        capture_output=True,
        check=False,
        stdin=subprocess.DEVNULL,
        env=environment,
        timeout=60,
    )
