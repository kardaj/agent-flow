"""GhGitHubAdapter request and response contract through its runner seam; no credentials or network."""

from __future__ import annotations

import json
import subprocess

from agent_flow.adapters.github import GhGitHubAdapter, PullRequest

OPEN_HEAD = "a" * 40
MERGED_HEAD = "b" * 40
CLOSED_HEAD = "c" * 40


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
