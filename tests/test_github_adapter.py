"""GhGitHubAdapter request and response contract through its runner seam; no credentials or network."""

from __future__ import annotations

import json
import subprocess

import pytest
from fakes import github_aggregate_response, invalid_github_aggregate_response

from agent_flow.adapters.github import GhGitHubAdapter, GitHubError, PullRequest

OPEN_HEAD = "a" * 40
MERGED_HEAD = "b" * 40
CLOSED_HEAD = "c" * 40
REPO = "upstream/library"


class RecordingGh:
    """Stands in for the `gh` executable: records each command and replays canned stdout."""

    def __init__(self, stdout: str) -> None:
        self.stdout = stdout
        self.calls: list[tuple[list[str], str | None]] = []

    def __call__(self, command: list[str], repository: str | None) -> subprocess.CompletedProcess[str]:
        self.calls.append((command, repository))
        return subprocess.CompletedProcess(command, 0, self.stdout, "")


def pull_request_line(number: int, state: str, head: str, merged_at: str | None) -> str:
    return json.dumps(
        {
            "number": number,
            "html_url": f"https://github.com/upstream/library/pull/{number}",
            "state": state,
            "head": {"sha": head},
            "updated_at": "2026-11-30T12:00:00Z",
            "merged_at": merged_at,
        }
    )


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"merge_commit_sha": "d" * 40}, "d" * 40),
        ({}, None),
        ({"merge_commit_sha": None}, None),
        ({"merge_commit_sha": "invalid"}, None),
    ],
)
def test_merged_request_distinguishes_merge_commit_from_topic_head(fields, expected):
    raw = json.loads(pull_request_line(5, "closed", MERGED_HEAD, "2026-11-01T09:00:00Z"))
    gh = RecordingGh(json.dumps({**raw, **fields}))
    (request,) = GhGitHubAdapter(runner=gh).pull_requests(REPO, "fork-owner", "feature/work")
    assert request.state == "merged" and request.head == MERGED_HEAD
    assert request.merge_commit == expected


def test_pull_request_lookup_requests_every_state_across_all_pages_of_the_routed_repository() -> None:
    # `gh api --paginate --jq '.[]'` concatenates one JSON object per line from every page;
    # the first page holds the open request, a later page the merged and closed ones.
    gh = RecordingGh(
        "\n".join(
            [
                pull_request_line(7, "open", OPEN_HEAD, None),
                pull_request_line(5, "closed", MERGED_HEAD, "2026-11-01T09:00:00Z"),
                pull_request_line(3, "closed", CLOSED_HEAD, None),
            ]
        )
        + "\n"
    )

    found = GhGitHubAdapter(runner=gh).pull_requests("upstream/library", "fork-owner", "feature/work")

    assert len(gh.calls) == 1
    command, repository = gh.calls[0]
    assert repository == "upstream/library"
    assert command[:2] == ["gh", "api"]
    assert "--paginate" in command
    assert command[command.index("--jq") + 1] == ".[]"
    path, _, query = command[-1].partition("?")
    assert path == "repos/upstream/library/pulls"
    assert sorted(query.split("&")) == ["head=fork-owner%3Afeature%2Fwork", "per_page=100", "state=all"]
    assert found == [
        PullRequest(
            7,
            "https://github.com/upstream/library/pull/7",
            "open",
            "upstream/library",
            OPEN_HEAD,
            "2026-11-30T12:00:00Z",
        ),
        PullRequest(
            5,
            "https://github.com/upstream/library/pull/5",
            "merged",
            "upstream/library",
            MERGED_HEAD,
            "2026-11-30T12:00:00Z",
        ),
        PullRequest(
            3,
            "https://github.com/upstream/library/pull/3",
            "closed",
            "upstream/library",
            CLOSED_HEAD,
            "2026-11-30T12:00:00Z",
        ),
    ]


@pytest.mark.parametrize(
    ("source", "state", "overall_state"),
    [("runs", state, "PENDING") for state in ("QUEUED", "PENDING", "IN_PROGRESS", "WAITING")]
    + [
        ("runs", state, "FAILURE")
        for state in ("FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STALE", "STARTUP_FAILURE")
    ]
    + [("runs", state, "SUCCESS") for state in ("SUCCESS", "NEUTRAL", "SKIPPED", "COMPLETED")]
    + [("statuses", state, "PENDING") for state in ("PENDING", "EXPECTED")]
    + [("statuses", state, "FAILURE") for state in ("FAILURE", "ERROR")]
    + [("statuses", "SUCCESS", "SUCCESS")],
)
def test_aggregate_preserves_and_classifies_provider_states(source: str, state: str, overall_state: str) -> None:
    runs = {state: 2} if source == "runs" else {}
    statuses = {state: 2} if source == "statuses" else {}
    response = github_aggregate_response(OPEN_HEAD, runs=runs, statuses=statuses, state=overall_state)
    gh = RecordingGh(json.dumps(response))

    snapshot = GhGitHubAdapter(runner=gh).check_snapshot(REPO, OPEN_HEAD)

    assert snapshot.state == overall_state
    assert (snapshot.check_runs, snapshot.commit_statuses) == (runs, statuses)
    assert snapshot.total == 2
    assert snapshot.pending == (2 if overall_state == "PENDING" else 0)
    assert snapshot.failed == (2 if overall_state == "FAILURE" else 0)


@pytest.mark.parametrize(
    ("condition", "diagnostic"),
    [
        ("missing_commit", None),
        ("missing_repository", None),
        ("errors", "GraphQL errors"),
        ("wrong_commit", "missing or mismatched commit"),
        ("total", "inconsistent totalCount"),
        ("negative", "invalid or duplicate state count"),
        ("boolean", "inconsistent totalCount"),
        ("unknown_state", "invalid or duplicate state count"),
        ("duplicate", "invalid or duplicate state count"),
        ("null_counts", "missing state counts"),
        ("rollup_state", "unknown rollup state"),
    ],
)
def test_invalid_aggregate_is_rejected(condition: str, diagnostic: str | None) -> None:
    gh = RecordingGh(json.dumps(invalid_github_aggregate_response(OPEN_HEAD, condition)))

    with pytest.raises(GitHubError, match=f"invalid/incomplete GitHub check summary for {REPO}@{OPEN_HEAD}") as error:
        GhGitHubAdapter(runner=gh).check_snapshot(REPO, OPEN_HEAD)

    if diagnostic is not None:
        assert diagnostic in str(error.value)
