"""Read-only GitHub access behind a small boundary, backed by the installed ``gh`` CLI."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass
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


class GitHubAdapter(Protocol):
    def repository(self, repository: str) -> Repository:
        """Return the repository's fork parent and default branch."""

    def branch_head(self, repository: str, branch: str) -> str | None:
        """Return the branch's head commit, or None when the branch does not exist."""

    def pull_requests(self, repository: str, head_owner: str, branch: str) -> list[PullRequest]:
        """Return every pull request in `repository` whose head is `head_owner:branch`, in any state."""

    def checks(self, repository: str, commit: str) -> list[Check]:
        """Return the latest check runs and commit statuses on a commit."""

    def comments(self, pull_request: PullRequest, since: str | None) -> list[Comment]:
        """Return conversation comments, submitted reviews and inline review comments; `since` is only a hint."""


GhRunner = Callable[[list[str]], subprocess.CompletedProcess[str]]


class GhGitHubAdapter:
    """GitHub REST reads through `gh api`, which owns host selection and authentication."""

    def __init__(self, runner: GhRunner | None = None) -> None:
        self._runner = runner or _run_gh

    def repository(self, repository: str) -> Repository:
        endpoint = f"repos/{repository}"
        raw = self._object(endpoint)
        parent, default_branch = raw.get("parent"), raw.get("default_branch")
        if not isinstance(default_branch, str) or not default_branch:
            raise GitHubError(f"unexpected GitHub response for {endpoint}: no default branch")
        return Repository(str(parent["full_name"]) if isinstance(parent, dict) else None, default_branch)

    def branch_head(self, repository: str, branch: str) -> str | None:
        try:
            ref = self._object(f"repos/{repository}/git/ref/heads/{quote(branch, safe='/')}")
        except _NotFoundError:
            return None
        return str(ref["object"]["sha"])

    def pull_requests(self, repository: str, head_owner: str, branch: str) -> list[PullRequest]:
        head = quote(f"{head_owner}:{branch}", safe="")
        return [
            PullRequest(
                number=int(raw["number"]),
                url=str(raw["html_url"]),
                state="merged" if raw.get("merged_at") else str(raw["state"]),
                repository=repository,
                head=str(raw["head"]["sha"]),
                updated_at=str(raw["updated_at"]),
            )
            for raw in self._items(f"repos/{repository}/pulls?state=all&head={head}&per_page=100", ".[]")
        ]

    def checks(self, repository: str, commit: str) -> list[Check]:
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
        ]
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
        ]
        return runs + statuses

    def comments(self, pull_request: PullRequest, since: str | None) -> list[Comment]:
        base = f"repos/{pull_request.repository}"
        number = pull_request.number
        hint = f"&since={quote(since, safe='')}" if since else ""
        conversation = [
            Comment("comment", _login(raw), str(raw["created_at"]), str(raw["html_url"]), raw.get("body") or "")
            for raw in self._items(f"{base}/issues/{number}/comments?per_page=100{hint}", ".[]")
        ]
        reviews = [
            Comment("review", _login(raw), str(raw["submitted_at"]), str(raw["html_url"]), raw.get("body") or "")
            for raw in self._items(f"{base}/pulls/{number}/reviews?per_page=100", ".[]")
            if raw.get("submitted_at")
        ]
        inline = [
            Comment(
                "review_comment",
                _login(raw),
                str(raw["created_at"]),
                str(raw["html_url"]),
                raw.get("body") or "",
                path=raw.get("path"),
                line=raw.get("line") if raw.get("line") is not None else raw.get("original_line"),
            )
            for raw in self._items(f"{base}/pulls/{number}/comments?per_page=100{hint}", ".[]")
        ]
        return conversation + reviews + inline

    def _object(self, endpoint: str) -> dict[str, Any]:
        value = json.loads(self._api([endpoint]) or "null")
        if not isinstance(value, dict):
            raise GitHubError(f"unexpected GitHub response for {endpoint}")
        return value

    def _items(self, endpoint: str, selector: str) -> Iterator[dict[str, Any]]:
        for line in self._api(["--paginate", "--jq", selector, endpoint]).splitlines():
            if line.strip():
                item = json.loads(line)
                if not isinstance(item, dict):
                    raise GitHubError(f"unexpected GitHub response for {endpoint}")
                yield item

    def _api(self, args: list[str]) -> str:
        command = ["gh", "api", "-H", "Accept: application/vnd.github+json", *args]
        try:
            result = self._runner(command)
        except FileNotFoundError as exc:
            raise GitHubError("gh is not installed; install the GitHub CLI and authenticate it") from exc
        if result.returncode:
            detail = (result.stderr or result.stdout).strip() or f"gh exited with status {result.returncode}"
            message = f"gh api {args[-1]} failed: {detail}"
            raise _NotFoundError(message) if "HTTP 404" in detail else GitHubError(message)
        return result.stdout


class _NotFoundError(GitHubError):
    pass


def _login(raw: dict[str, Any]) -> str:
    user = raw.get("user")
    return str(user.get("login", "")) if isinstance(user, dict) else ""


def _run_gh(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, text=True, capture_output=True, check=False, stdin=subprocess.DEVNULL)
