"""Corroborate the independent reviewer's delivery evidence for each writable repository."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from agent_flow.adapters.clock import Clock
from agent_flow.adapters.git import DeliveryGit, SubprocessGitAdapter
from agent_flow.adapters.github import GitHubAdapter, PullRequest
from agent_flow.completion_review import workbook_text
from agent_flow.models import ProjectConfig
from agent_flow.watch import POLL_SECONDS, SETTLE, read_target, saved_terminal_result


def _settled(github: GitHubAdapter, clock: Clock, row: dict[str, Any], reviewed: str, *, recheck: bool) -> bool:
    """Without a saved checks_finished event, require the watch quiet window for the exact revision."""
    repository, head = row["repository"], row["head"]
    first = github.check_snapshot(repository, head)
    if first.pending:
        return False
    started = clock.now()
    while not recheck and clock.now() - started < SETTLE:
        clock.sleep(POLL_SECONDS)
        if github.check_snapshot(repository, head) != first:
            # Newly registered results may need triage. Return to the owner rather than silently accepting them.
            return False
    details = github.checks(repository, head)
    if github.check_snapshot(repository, head) != first:
        return False
    # CheckSnapshot includes the repository and delivered commit, even for an empty rollup.
    evidence = {
        "aggregate": asdict(first),
        "details_available": details.available,
        "checks": [asdict(check) for check in sorted(details.checks, key=lambda check: (check.kind, check.key))],
    }
    key = "Reviewed checks " + hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    if recheck and row.get("triage_key") != key:
        raise ValueError("Check results changed during finish. Retry finish --check")
    row.update(evidence, triage_key=key)
    if key not in reviewed.splitlines():
        raise ValueError(
            "Record triage with the exact triage_key on its own workbook line and repeat independent review"
        )
    return True


def _merged(github: GitHubAdapter, row: dict[str, Any]) -> PullRequest | None:
    repository, head, branch, number = (row[k] for k in ("repository", "head", "branch", "pr"))
    parent = github.repository(repository).parent
    owner = repository.split("/")[0]
    matches = [
        pr
        for base in [repository, *([parent] if parent else [])]
        for pr in github.pull_requests(base, owner, branch)
        if pr.number == number
        and pr.head == head
        and pr.repository == base
        and pr.head_repository in (None, repository)
        and pr.head_branch in (None, branch)
    ]
    return matches[0] if len(matches) == 1 and matches[0].state == "merged" else None


def _feedback(github: GitHubAdapter, request: PullRequest, row: dict[str, Any], reviewed: str) -> bool:
    comments = sorted(github.comments(request, None), key=lambda item: (item.created_at, item.url))
    if not comments:
        return True
    # Bind reviewed dispositions to content as well as URLs, which survive comment edits.
    row["comments"] = [asdict(item) for item in comments]
    evidence = [request.repository, request.number, request.head, row["comments"]]
    key = "Reviewed comments " + hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    row["triage_key"] = key
    entries = re.split(r"(?m)^### ", reviewed)[1:]
    dispositions = "\n".join(entry for entry in entries if " - pr-comment: " in entry.partition("\n")[0])
    if key not in dispositions.splitlines() or any(
        not item.url or not re.search(re.escape(item.url) + r"(?![\w-])", dispositions) for item in comments
    ):
        raise ValueError(
            "Record each feedback URL and disposition in pr-comment entries, include the exact triage_key "
            "on its own line in one such entry and repeat independent review"
        )
    return True


def _confirmed(
    github: GitHubAdapter, clock: Clock, git: DeliveryGit, row: dict[str, Any], config: ProjectConfig, *, recheck: bool
) -> bool:
    book = (config.paths.current / "WORKBOOK.md").read_text()
    repository, head, branch, number = (row[k] for k in ("repository", "head", "branch", "pr"))
    if not re.fullmatch("(?:[0-9a-f]{40}|[0-9a-f]{64})", head) or not branch or type(number) is not int or number < 0:
        return False
    current = git.head()
    request = None
    if current != head:
        # Recovery may run from a later default branch, including after a squash merge.
        request = _merged(github, row) if number else None
        destination = request.repository if request else repository
        default = github.repository(destination).default_branch
        published = github.branch_head(destination, default)
        if not published or not git.contains_commit(published, current):
            raise ValueError(
                f"unpublished or unverified checkout {current}, review from the delivered revision or published default branch"
            )
        # A squash or rebase can leave the original PR head outside default-branch history.
        delivered = request.merge_commit if request and request.merge_commit else head
        if not git.contains_commit(current, delivered):
            raise ValueError(
                f"checkout {current} does not contain delivery {delivered}, review a revision containing it"
            )
    event = f"merged, head {head} PR #{number}." if number else f"checks_finished, head {head}."
    expected = f"{repository} {branch}: {event}"
    for line in re.findall(r"(?m)^### [^\n]+ - activity: watch \([0-9a-f]{12}\)\n\n([^\n]+)", book):
        if expected in line.split(" | ") and saved_terminal_result(config, repository, branch, head, number):
            return True

    # Historical work may predate activity logging. A PR merge is terminal even during CI.
    if number:
        if current == head:
            request = _merged(github, row)
        return request is not None and _feedback(github, request, row, workbook_text(config))
    return (
        github.repository(repository).default_branch == branch
        and (tip := github.branch_head(repository, branch)) is not None
        and git.contains_commit(tip, head)
        and _settled(github, clock, row, workbook_text(config), recheck=recheck)
        and github.branch_head(repository, branch) == tip
    )


def verify_delivery(
    config: ProjectConfig,
    github: GitHubAdapter,
    clock: Clock,
    rows: list[dict[str, Any]],
    *,
    git_factory: Callable[[Path], DeliveryGit] = SubprocessGitAdapter,
    recheck: bool = False,
) -> list[str]:
    if config.workspace:
        repositories: list[tuple[str, DeliveryGit, Path | None]] = [
            (item.member.repository, git_factory(item.root), item.workflow_directory)
            for item in config.workspace.members
            if item.member.role == "changed"
        ]
    else:
        git = git_factory(config.paths.root)
        repositories = [(read_target(git).repository, git, None if config.paths.external else config.paths.current)]
    reasons = []
    for repository, git, excluded in repositories:
        matches = [row for row in rows if row["repository"] == repository]
        if len(matches) != 1:
            reasons.append(f"{repository}: missing or ambiguous independent delivery evidence")
            continue
        try:
            if git.has_changes(exclude=excluded):
                raise ValueError("uncommitted changes outside workflow state, verify and publish the reviewed work")
            if not _confirmed(github, clock, git, matches[0], config, recheck=recheck):
                reasons.append(
                    f"{repository}: no matching merged PR or settled default branch delivery for {matches[0]['head']}"
                )
        except (RuntimeError, ValueError, OSError) as exc:
            reasons.append(f"{repository}: cannot verify delivery: {exc}")
    if not repositories:
        reasons.append("No writable repositories to verify")
    return reasons
