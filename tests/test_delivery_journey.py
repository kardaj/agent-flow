"""One external history through publication, watch, recovery and guarded completion."""

import json
import os
from pathlib import Path

import pytest
from fakes import FakeClock, FakeGitHub, StructuredReviewProvider, complete_workbook_entry, watch_with_clock
from support_workspaces import flow, git, local_transport, mark_ready, remote_branches, write_catalog
from support_workspaces import operator as operator_fixture
from support_workspaces import repo as repo_fixture

operator = operator_fixture
repo = repo_fixture
LIB = "example/library"


def test_seed_copies_isolate_checkouts_indexes_and_remotes(operator):
    from support_workspaces import create_origin

    base = operator.parent
    left = create_origin(base, "left")
    right = create_origin(base, "right")
    a, b = base / "seed-left", base / "seed-right"
    original = remote_branches(right)
    assert remote_branches(left) == original
    (a / "tracked").write_text("only left")
    git(a, "add", "tracked")
    assert git(b, "show", ":tracked") == "initial"
    git(a, "commit", "-m", "Advance left")
    git(a, "push")
    assert remote_branches(left) != original
    assert remote_branches(right) == original
    assert git(b, "rev-parse", "HEAD") == original["main"]
    assert (b / "tracked").read_text() == "initial\n" and not git(b, "status", "--porcelain")


@pytest.fixture
def prepared_project(repo, operator, monkeypatch):
    root = repo.parent
    remote = root / "library.git"
    git(root, "config", "--global", "--unset-all", f"url.{remote}.insteadOf")
    local_transport(root, monkeypatch)
    write_catalog(operator)
    git(repo, "switch", "-c", "feature")
    flow(repo, "init", "--no-agent", "--flavor", "python-lib")
    brief = Path(flow(repo, "new", "delivery").stdout.strip())
    mark_ready(repo, "brief-review", brief)
    flow(repo, "agent", "implement", "0001")
    book = Path(json.loads(flow(repo, "agent", "current").stdout)["workbook_path"])
    flow(repo, "agent", "workbook", "append", "--kind", "implementation", "--title", "Scenarios")
    complete_workbook_entry(book, "Updated library", "Covered scenario", "Local tests", "None", "One delivery", "None")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Update library")
    host = FakeGitHub(root / "host")
    host.repository(LIB, remote=remote)
    monkeypatch.setenv("PATH", str(host.directory) + os.pathsep + os.environ["PATH"])
    for key, value in host.env.items():
        monkeypatch.setenv(key, value)
    return repo, book, host


def approve(repo, book, delivery):
    provider = StructuredReviewProvider(repo.parent / f"review-{len(delivery)}-{book.stat().st_size}")
    provider.complete({"readiness": "ready", "report": "Verified", "workbook": "approved", "delivery": delivery})
    provider.complete_documentation()
    target = book.with_name("CHANGE.md")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
        flow(repo, "agent", "review", "implementation", "--target", str(target))
    flow(
        repo,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )


def test_lost_creation_reply_through_merged_delivery(prepared_project, monkeypatch):
    repo, book, host = prepared_project
    approve(repo, book, [])
    with monkeypatch.context() as lost:
        lost.setenv("TEST_PR_FAILURE", "connection reset")
        assert "existing PR #1" in flow(repo, "agent", "commit-and-publish").stdout
    assert "existing PR #1" in flow(repo, "agent", "commit-and-publish").stdout
    assert (repo.parent / "transport-events").read_text().count("git-receive-pack") == 1
    head = git(repo, "rev-parse", "HEAD")
    assert remote_branches(repo.parent / "library.git")["feature"] == head
    [pr] = host.pull_requests(LIB)
    assert pr["head"]["sha"] == head
    host.check_run(LIB, head, 7, "tests", conclusion="success")
    clock = FakeClock()
    checked = watch_with_clock(repo, clock)
    assert (checked["status"], checked["head"]) == ("checks_finished", head)
    assert checked["pull_request"]["number"] == 1 and checked["pull_request"]["state"] == "open"
    [summary] = checked["check_summary"]
    assert summary["repository"] == LIB and summary["check_runs"] == {"SUCCESS": 1}
    [check] = checked["checks"]
    assert (check["name"], check["conclusion"]) == ("tests", "success")
    url = host.comment(LIB, 1, "comment", "alice", clock.stamp(3), "Verify coverage")
    host.close_pull_request(LIB, 1, merged=True)
    report = json.loads(flow(repo, "agent", "watch").stdout)
    assert report["status"] == "merged" and report["head"] == head
    assert report["pull_request"]["number"] == 1 and report["comments"][0]["url"] == url
    flow(repo, "agent", "workbook", "append", "--kind", "pr-comment", "--title", "Feedback")
    complete_workbook_entry(book, f"{url} Covered by scenario", "None", "Verified")
    approve(repo, book, [{"repository": LIB, "branch": "feature", "head": head, "pr": 1}])
    assert json.loads(flow(repo, "agent", "finish", "0001").stdout)["closed"]
