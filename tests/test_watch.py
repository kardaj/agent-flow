"""External review watch: the current branch on GitHub seen through fake `gh`, `git` and `codex` processes.

Waiting behavior runs in-process with a simulated clock injected through `CliAdapters`; immediate outcomes and
failures also run through the installed CLI.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result
from fakes import FailingActivityFile, FakeClock, FakeCodex, FakeGitHub, WorkflowWorkspace

from agent_flow.adapters.git import github_repository
from agent_flow.cli import CliAdapters, cli

REPO = "example/project"
H1, H2, H3 = "1" * 40, "2" * 40, "3" * 40


class WatchWorld:
    """An initialized throwaway checkout on branch `feature` tracking `origin/feature` on GitHub."""

    def __init__(self, tmp_path: Path, mode: str = "embedded") -> None:
        self.world = WorkflowWorkspace(tmp_path)
        self.source = self.world.source
        self.github = FakeGitHub(tmp_path / "github")
        self.codex = FakeCodex(tmp_path / "codex tools")
        self.world.env.update(
            {
                "PATH": f"{self.github.directory}{os.pathsep}{self.codex.directory}{os.pathsep}{self.world.env['PATH']}",
                **self.github.env,
                **self.codex.env,
            }
        )
        self.world.run("init", "--mode", mode, "--no-agent")
        self.paths = self.world.json("agent", "paths")
        self.checkout_branch("feature")
        self.github.repository(REPO)

    @property
    def checkout(self) -> dict[str, Any]:
        return self.world.checkouts[str(self.source)]

    def checkout_branch(self, branch: str, *, upstream: str | None = "origin") -> None:
        """Switch the local checkout, tracking the same branch name on `upstream` when given."""
        self.world.switch_branch(
            branch,
            config=(
                {f"branch.{branch}.remote": upstream, f"branch.{branch}.merge": f"refs/heads/{branch}"}
                if upstream
                else {}
            ),
        )

    def push(self, repository: str, branch: str, head: str) -> None:
        """The user pushes their local work: the remote branch and local `HEAD` are both `head`."""
        self.github.push(repository, branch, head)
        self.world.set_head(head)

    def pushed_pull_request(self, head: str = H1, number: int = 7, branch: str = "feature") -> str:
        """The branch is on GitHub with an open pull request."""
        self.push(REPO, branch, head)
        return self.github.open_pull_request(REPO, number, f"example:{branch}", head=head)

    def watch(self, clock: FakeClock, *, target=None, activity_file=None, **environment: str) -> Result:
        """Run `agent watch` in-process with simulated time; every other outside system is a real subprocess."""
        previous = Path.cwd()
        os.chdir(self.source)
        try:
            return CliRunner().invoke(
                cli,
                ["agent", "watch", *(["--target", str(target)] if target else [])],
                obj=CliAdapters(clock=clock, activity_opener=activity_file.open)
                if activity_file
                else CliAdapters(clock=clock),
                env={**self.world.env, **environment},
            )
        finally:
            os.chdir(previous)

    def report(self, clock: FakeClock, **environment: str) -> dict[str, Any]:
        result = self.watch(clock, **environment)
        assert result.exit_code == 0, result.stderr + result.stdout
        return json.loads(result.stdout)

    def run(self, *args: str, ok: bool = True, path: str | None = None, **environment: str):
        """Run the installed CLI, optionally with a replacement PATH."""
        saved = dict(self.world.env)
        self.world.env.update(environment)
        if path is not None:
            self.world.env["PATH"] = path
        try:
            return self.world.run(*args, ok=ok)
        finally:
            self.world.env.clear()
            self.world.env.update(saved)

    def path_without(self, *tools: str) -> str:
        """A PATH holding the fake git and agent-flow, plus only the fake tools not named.

        System directories stay out: a CI runner may install a real `gh` there.
        """
        only_git = self.world.base / "only-git"
        only_git.mkdir(exist_ok=True)
        if not (only_git / "git").exists():
            (only_git / "git").symlink_to(self.world.base / "bin" / "git")
        directories = [str(only_git), str(Path(sys.executable).parent)]
        if "gh" not in tools:
            directories.insert(0, str(self.github.directory))
        if "codex" not in tools:
            directories.insert(0, str(self.codex.directory))
        return os.pathsep.join(directories)

    def source_files(self) -> set[str]:
        return {str(path.relative_to(self.source)) for path in self.source.rglob("*") if path.is_file()}


@pytest.fixture
def world(tmp_path: Path) -> WatchWorld:
    return WatchWorld(tmp_path)


def test_finished_checks_report_the_head_pull_request_every_check_and_every_comment_kind(world: WatchWorld) -> None:
    directory = Path(world.paths["current"])
    world.run("agent", "implement", str(world.world.reviewed_brief()))
    world.run("agent", "workbook", "append", "--kind", "implementation", "--title", "Incomplete work")
    url = world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    world.github.status(REPO, H1, "lint", "pending")
    clock = FakeClock()
    world.github.comment(REPO, 7, "comment", "alice", clock.stamp(0), "Please rename this.")
    world.github.comment(REPO, 7, "review", "ci-bot[bot]", clock.stamp(0.5), "Automated review summary.")
    world.github.comment(REPO, 7, "review_comment", "bob", clock.stamp(0.2), "Off by one.", path="src/app.py", line=12)

    def finish_checks() -> None:
        world.github.check_run(REPO, H1, 1, "tests", conclusion="failure")
        world.github.status(REPO, H1, "lint", "success")

    clock.at(3, finish_checks)

    result = world.watch(clock)

    assert result.exit_code == 0, result.stderr
    workbook = (directory / "WORKBOOK.md").read_text()
    assert "activity: watch" in workbook and "Started." in workbook
    assert f"{REPO} feature: checks_finished, head {H1} PR #7" in workbook
    validation = world.world.json("agent", "workbook", "validate")
    assert not validation["ok"]
    assert "workbook_entry_incomplete" in {error["code"] for error in validation["errors"]}
    assert any("Follow-Ups" in error["message"] for error in validation["errors"])
    assert any("Follow-Ups" in error["message"] for error in validation["errors"])
    assert json.loads(result.stdout) == {
        "schema_version": 2,
        "status": "checks_finished",
        "repository": REPO,
        "remote": "origin",
        "branch": "feature",
        "head": H1,
        "pull_request": {"number": 7, "url": url, "state": "open"},
        "checks": [
            {"name": "tests", "kind": "check_run", "conclusion": "failure", "url": "https://ci.example/1"},
            {"name": "lint", "kind": "status", "conclusion": "success", "url": "https://status.example/lint"},
        ],
        "check_summary": [
            {
                "repository": REPO,
                "state": "FAILURE",
                "total": 2,
                "pending": 0,
                "failed": 1,
                "check_runs": {"FAILURE": 1},
                "commit_statuses": {"SUCCESS": 1},
                "details_available": True,
                "url": f"https://github.com/{REPO}/commit/{H1}/checks",
            }
        ],
        "comments": [
            {
                "kind": "comment",
                "author": "alice",
                "created_at": clock.stamp(0),
                "url": f"{url}#comment-1",
                "body": "Please rename this.",
            },
            {
                "kind": "review_comment",
                "author": "bob",
                "created_at": clock.stamp(0.2),
                "url": f"{url}#review_comment-1",
                "body": "Off by one.",
                "path": "src/app.py",
                "line": 12,
            },
            {
                "kind": "review",
                "author": "ci-bot[bot]",
                "created_at": clock.stamp(0.5),
                "url": f"{url}#review-1",
                "body": "Automated review summary.",
            },
        ],
        "since": None,
        "started_at": clock.stamp(0),
        "finished_at": clock.stamp(5),
    }
    assert "Watching example/project branch feature (remote origin)" in result.stderr
    assert f"Found pull request {url}" in result.stderr
    assert f"Found new head {H1}" in result.stderr
    assert "2 known, 2 pending" in result.stderr


def test_a_reported_head_is_not_reported_again_and_the_next_head_carries_only_later_comments(
    world: WatchWorld,
) -> None:
    url = world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    first_clock = FakeClock()
    world.github.comment(REPO, 7, "comment", "alice", first_clock.stamp(0), "Before the first report.")
    first = world.report(first_clock)
    assert first["head"] == H1 and first["finished_at"] == first_clock.stamp(2)

    second_clock = FakeClock(start="2026-01-01T01:00:00+00:00")
    world.github.comment(REPO, 7, "comment", "bob", second_clock.stamp(-10), "After the first report.")
    world.push(REPO, "feature", H2)
    world.github.check_run(REPO, H2, 2, "tests", conclusion="success")
    second = world.report(second_clock)

    assert second["status"] == "checks_finished"
    assert second["head"] == H2
    assert second["since"] == first_clock.stamp(2)
    assert [comment["url"] for comment in second["comments"]] == [f"{url}#comment-2"]
    assert second["finished_at"] == second_clock.stamp(2)


def test_comments_without_a_push_are_batched_until_two_quiet_minutes(world: WatchWorld) -> None:
    url = world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    world.report(FakeClock())
    clock = FakeClock(start="2026-01-01T01:00:00+00:00")
    clock.at(10, lambda: world.github.comment(REPO, 7, "review", "alice", clock.stamp(10), "Needs work."))
    clock.at(
        11,
        lambda: world.github.comment(REPO, 7, "review_comment", "alice", clock.stamp(11), "Here.", path="a.py", line=1),
    )

    report = world.report(clock)

    assert report["status"] == "comments"
    assert report["head"] == H1
    assert report["checks"] == []
    assert report["since"] == "2026-01-01T00:02:00Z"
    assert [comment["url"] for comment in report["comments"]] == [f"{url}#review-1", f"{url}#review_comment-1"]
    assert report["finished_at"] == clock.stamp(13)


def test_a_comment_collected_at_the_cursor_is_delivered_again_by_the_next_watch(world: WatchWorld) -> None:
    url = world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    clock = FakeClock()
    clock.at(2, lambda: world.github.comment(REPO, 7, "comment", "alice", clock.stamp(2), "Racing the report."))
    first = world.report(clock)
    assert [comment["url"] for comment in first["comments"]] == [f"{url}#comment-1"]

    second = world.report(FakeClock(start="2026-01-01T01:00:00+00:00"))

    assert second["status"] == "comments"
    assert second["since"] == first["finished_at"]
    assert [comment["url"] for comment in second["comments"]] == [f"{url}#comment-1"]


def test_branch_switch_follows_the_new_branch_and_its_own_previous_report(world: WatchWorld) -> None:
    world.push(REPO, "feature", H1)
    world.pushed_pull_request(head=H2, number=8, branch="other")
    world.github.check_run(REPO, H2, 2, "build", conclusion="success")
    clock = FakeClock()
    clock.at(2, lambda: world.checkout_branch("other"))

    result = world.watch(clock)

    report = json.loads(result.stdout)
    assert (report["status"], report["branch"], report["head"]) == ("checks_finished", "other", H2)
    assert report["pull_request"]["number"] == 8
    assert "Switched to example/project branch other (remote origin)" in result.stderr


def test_switching_back_to_a_reported_branch_resumes_from_its_own_previous_report(world: WatchWorld) -> None:
    other = world.pushed_pull_request(head=H2, number=8, branch="other")
    world.github.check_run(REPO, H2, 2, "build", conclusion="success")
    world.checkout_branch("other")
    first = world.report(FakeClock())
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    world.checkout_branch("feature")
    clock = FakeClock(start="2026-01-01T01:00:00+00:00")
    clock.at(2, lambda: world.github.comment(REPO, 8, "comment", "alice", clock.stamp(2), "Looks good."))
    clock.at(2, lambda: world.checkout_branch("other"))

    report = world.report(clock)

    assert (report["status"], report["branch"], report["head"]) == ("comments", "other", H2)
    assert report["since"] == first["finished_at"]
    assert [comment["url"] for comment in report["comments"]] == [f"{other}#comment-1"]


def test_a_branch_never_pushed_is_waited_for_until_it_appears(world: WatchWorld) -> None:
    clock = FakeClock()
    clock.at(3, lambda: world.pushed_pull_request())

    report = world.report(clock)

    assert (report["status"], report["head"], report["since"]) == ("checks_finished", H1, None)
    assert report["finished_at"] == clock.stamp(5)


def test_a_late_pull_request_restarts_the_settle_window_and_its_checks_are_waited_for(world: WatchWorld) -> None:
    world.push(REPO, "feature", H1)
    clock = FakeClock()
    clock.at(10, lambda: world.github.open_pull_request(REPO, 7, "example:feature", head=H1))
    clock.at(11, lambda: world.github.check_run(REPO, H1, 1, "pr-ci"))
    clock.at(12, lambda: world.github.check_run(REPO, H1, 1, "pr-ci", conclusion="success"))

    report = world.report(clock)

    assert [check["name"] for check in report["checks"]] == ["pr-ci"]
    assert report["finished_at"] == clock.stamp(14)


def test_a_head_without_checks_reports_an_empty_list_two_minutes_after_head_and_pull_request(
    world: WatchWorld,
) -> None:
    world.push(REPO, "feature", H1)
    clock = FakeClock()
    clock.at(10, lambda: world.github.open_pull_request(REPO, 7, "example:feature", head=H1))

    report = world.report(clock)

    assert (report["status"], report["checks"], report["finished_at"]) == ("checks_finished", [], clock.stamp(12))


def test_a_check_registering_after_another_finished_is_waited_for(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "fast", conclusion="success")
    clock = FakeClock()
    clock.at(2, lambda: world.github.check_run(REPO, H1, 2, "slow"))
    clock.at(3, lambda: world.github.check_run(REPO, H1, 2, "slow", conclusion="failure"))

    report = world.report(clock)

    assert [(check["name"], check["conclusion"]) for check in report["checks"]] == [
        ("fast", "success"),
        ("slow", "failure"),
    ]
    assert report["finished_at"] == clock.stamp(5)


def test_a_second_push_while_checks_are_pending_reports_only_the_newest_head(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()

    def push_again() -> None:
        world.push(REPO, "feature", H2)
        world.github.check_run(REPO, H2, 2, "tests", conclusion="success")

    clock.at(1, push_again)

    report = world.report(clock)

    assert report["head"] == H2
    assert report["checks"] == [
        {"name": "tests", "kind": "check_run", "conclusion": "success", "url": "https://ci.example/2"}
    ]
    assert report["finished_at"] == clock.stamp(3)


def test_a_check_registering_while_the_report_is_collected_is_waited_for(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "fast", conclusion="success")
    clock = FakeClock()
    clock.at(2, lambda: world.github.check_run_during("/issues/", REPO, H1, 2, "late"))
    clock.at(4, lambda: world.github.check_run(REPO, H1, 2, "late", conclusion="failure"))

    report = world.report(clock)

    assert [(check["name"], check["conclusion"]) for check in report["checks"]] == [
        ("fast", "success"),
        ("late", "failure"),
    ]
    assert report["finished_at"] == clock.stamp(6)


def test_a_rerun_replaces_the_earlier_run_of_its_check_and_is_waited_for(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="failure")
    clock = FakeClock()
    clock.at(1, lambda: world.github.check_run(REPO, H1, 2, "tests"))
    clock.at(6, lambda: world.github.check_run(REPO, H1, 2, "tests", conclusion="success"))

    report = world.report(clock)

    assert [(check["name"], check["conclusion"], check["url"]) for check in report["checks"]] == [
        ("tests", "success", "https://ci.example/2")
    ]
    assert report["finished_at"] == clock.stamp(8)


def test_a_push_while_the_report_is_collected_is_not_reported_as_the_superseded_head(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    clock = FakeClock()
    clock.at(2, lambda: world.github.push_during("/issues/", REPO, "feature", H2))

    report = world.report(clock)

    assert (report["head"], report["checks"], report["finished_at"]) == (H2, [], clock.stamp(5))


def test_a_push_while_the_final_checks_are_read_is_not_reported_as_the_superseded_head(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    clock = FakeClock()
    clock.at(2, lambda: world.github.push_during("graphql", REPO, "feature", H2, skip=1))

    report = world.report(clock)

    assert (report["head"], report["checks"], report["finished_at"]) == (H2, [], clock.stamp(5))


@pytest.mark.parametrize(("merged", "status"), [(True, "merged"), (False, "closed")])
def test_merge_or_close_while_checks_are_pending_is_reported_immediately(
    world: WatchWorld, merged: bool, status: str
) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()
    clock.at(1, lambda: world.github.close_pull_request(7, merged=merged))

    report = world.report(clock)

    assert (report["status"], report["head"], report["checks"]) == (status, H1, [])
    assert report["pull_request"]["state"] == status
    assert report["finished_at"] == clock.stamp(1)


def test_a_merge_after_a_clean_report_is_noticed_while_waiting_for_comments(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    world.report(FakeClock())
    clock = FakeClock(start="2026-01-01T02:00:00+00:00")
    clock.at(5, lambda: world.github.close_pull_request(7, merged=True))

    report = world.report(clock)

    assert (report["status"], report["finished_at"]) == ("merged", clock.stamp(5))


def test_a_comment_arriving_just_before_a_merge_is_carried_by_the_merge_summary(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    world.report(FakeClock())
    clock = FakeClock(start="2026-01-01T02:00:00+00:00")
    clock.at(1, lambda: world.github.comment(REPO, 7, "comment", "alice", clock.stamp(1), "One last nit."))
    clock.at(2, lambda: world.github.close_pull_request(7, merged=True))

    report = world.report(clock)

    assert report["status"] == "merged"
    assert [comment["body"] for comment in report["comments"]] == ["One last nit."]


def test_a_feature_branch_without_a_pull_request_waits_for_one_until_timeout_and_records_nothing(
    world: WatchWorld,
) -> None:
    world.push(REPO, "feature", H1)
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    clock = FakeClock(oversleep_minutes=29)

    result = world.watch(clock)

    report = json.loads(result.stdout)
    assert (report["status"], report["head"], report["pull_request"]) == ("timed_out", None, None)
    assert report["finished_at"] == clock.stamp(360)
    assert "Waiting for a pull request for feature" in result.stderr
    assert "default branch" not in result.stderr
    world.github.open_pull_request(REPO, 7, "example:feature", head=H1)
    later = world.report(FakeClock(start="2026-01-01T08:00:00+00:00"))
    assert (later["status"], later["head"], later["since"]) == ("checks_finished", H1, None)


def test_a_fork_pull_request_against_the_parent_is_found_and_preferred_over_a_closed_one(
    world: WatchWorld,
) -> None:
    world.world.set_remotes({"origin": "https://github.com/me/project.git"})
    world.github.repository("me/project", parent=REPO)
    world.push("me/project", "feature", H1)
    world.github.open_pull_request("me/project", 3, "me:feature", head=H1, updated_at="2026-06-01T00:00:00Z")
    world.github.close_pull_request(3, merged=False)
    url = world.github.open_pull_request(REPO, 9, "me:feature", head=H1)
    world.github.check_run(REPO, H1, 1, "upstream-ci", conclusion="success")

    report = world.report(FakeClock())

    assert report["repository"] == "me/project"
    assert report["pull_request"] == {"number": 9, "url": url, "state": "open"}
    assert [check["name"] for check in report["checks"]] == ["upstream-ci"]


def test_checks_running_in_the_fork_are_waited_for_beside_those_of_the_parent(world: WatchWorld) -> None:
    world.world.set_remotes({"origin": "https://github.com/me/project.git"})
    world.github.repository("me/project", parent=REPO)
    world.push("me/project", "feature", H1)
    world.github.open_pull_request(REPO, 9, "me:feature", head=H1)
    world.github.check_run(REPO, H1, 1, "upstream-ci", conclusion="success")
    world.github.check_run("me/project", H1, 1, "fork-ci")
    clock = FakeClock()
    clock.at(10, lambda: world.github.check_run("me/project", H1, 1, "fork-ci", conclusion="failure"))

    report = world.report(clock)

    assert [(check["name"], check["conclusion"]) for check in report["checks"]] == [
        ("fork-ci", "failure"),
        ("upstream-ci", "success"),
    ]
    assert report["finished_at"] == clock.stamp(12)


def test_a_default_branch_head_reports_its_settled_checks_without_a_pull_request(world: WatchWorld) -> None:
    world.checkout_branch("main")
    world.push(REPO, "main", H1)
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()
    clock.at(3, lambda: world.github.check_run(REPO, H1, 1, "tests", conclusion="failure"))

    result = world.watch(clock)

    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout) == {
        "schema_version": 2,
        "status": "checks_finished",
        "repository": REPO,
        "remote": "origin",
        "branch": "main",
        "head": H1,
        "pull_request": None,
        "checks": [{"name": "tests", "kind": "check_run", "conclusion": "failure", "url": "https://ci.example/1"}],
        "check_summary": [
            {
                "repository": REPO,
                "state": "FAILURE",
                "total": 1,
                "pending": 0,
                "failed": 1,
                "check_runs": {"FAILURE": 1},
                "commit_statuses": {},
                "details_available": True,
                "url": f"https://github.com/{REPO}/commit/{H1}/checks",
            }
        ],
        "comments": [],
        "since": None,
        "started_at": clock.stamp(0),
        "finished_at": clock.stamp(5),
    }
    assert "Watching example/project branch main (remote origin); default branch, no pull request needed" in (
        result.stderr
    )
    assert f"Checks on {H1[:12]}: 1 known, 1 pending" in result.stderr
    assert "Waiting for a pull request" not in result.stderr
    [saved] = (world.source / "changes" / "current" / "watch").glob("*.json")
    assert json.loads(saved.read_text()) == {
        "schema_version": 1,
        "repository": REPO,
        "pr": 0,
        "branch": "main",
        "head": H1,
        "cursor": clock.stamp(5),
        "status": "checks_finished",
        "reported_at": clock.stamp(5),
    }

    later = FakeClock(start="2026-01-01T01:00:00+00:00")

    def push_fix() -> None:
        world.push(REPO, "main", H2)
        world.github.check_run(REPO, H2, 2, "tests", conclusion="success")

    later.at(5, push_fix)
    second = world.watch(later)

    report = json.loads(second.stdout)
    assert (report["status"], report["head"], report["pull_request"]) == ("checks_finished", H2, None)
    assert (report["since"], report["finished_at"]) == (clock.stamp(5), later.stamp(7))
    assert f"Found new head {H1}" not in second.stderr


def test_a_default_branch_head_without_checks_reports_an_empty_list_after_two_quiet_minutes(
    world: WatchWorld,
) -> None:
    world.checkout_branch("main")
    world.push(REPO, "main", H1)
    clock = FakeClock()

    report = world.report(clock)

    assert (report["status"], report["head"], report["pull_request"]) == ("checks_finished", H1, None)
    assert (report["checks"], report["comments"], report["finished_at"]) == ([], [], clock.stamp(2))


def test_a_default_branch_renamed_during_the_watch_keeps_the_value_read_when_following_the_branch(
    world: WatchWorld,
) -> None:
    world.checkout_branch("main")
    world.push(REPO, "main", H1)
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()
    clock.at(1, lambda: world.github.set_default_branch(REPO, "trunk"))
    clock.at(3, lambda: world.github.check_run(REPO, H1, 1, "tests", conclusion="success"))

    report = world.report(clock)

    assert (report["status"], report["head"], report["pull_request"]) == ("checks_finished", H1, None)
    assert report["finished_at"] == clock.stamp(5)
    assert [call[-1] for call in world.github.calls()].count(f"repos/{REPO}") == 1


def test_a_default_branch_reports_only_the_newest_head_and_waits_for_its_late_check(world: WatchWorld) -> None:
    world.checkout_branch("main")
    world.push(REPO, "main", H1)
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()

    def push_again() -> None:
        world.push(REPO, "main", H2)
        world.github.check_run(REPO, H2, 2, "fast", conclusion="success")

    clock.at(1, push_again)
    clock.at(2, lambda: world.github.check_run(REPO, H2, 3, "slow"))
    clock.at(4, lambda: world.github.check_run(REPO, H2, 3, "slow", conclusion="failure"))

    report = world.report(clock)

    assert (report["head"], report["pull_request"]) == (H2, None)
    assert [(check["name"], check["conclusion"]) for check in report["checks"]] == [
        ("fast", "success"),
        ("slow", "failure"),
    ]
    assert report["finished_at"] == clock.stamp(6)


@pytest.mark.parametrize(("merged", "status"), [(True, "merged"), (False, "closed")])
def test_a_default_branch_proposed_by_a_fork_behaves_as_a_pull_request_branch(
    world: WatchWorld, merged: bool, status: str
) -> None:
    world.world.set_remotes({"origin": "https://github.com/me/project.git"})
    world.checkout_branch("main")
    world.github.repository("me/project", parent=REPO)
    world.push("me/project", "main", H1)
    url = world.github.open_pull_request(REPO, 9, "me:main", head=H1)
    world.github.check_run(REPO, H1, 1, "upstream-ci", conclusion="success")
    world.github.comment(REPO, 9, "comment", "alice", FakeClock().stamp(0), "Thanks.")

    first = world.report(FakeClock())
    world.github.close_pull_request(9, merged=merged)
    second = world.report(FakeClock(start="2026-01-01T01:00:00+00:00"))

    assert (first["status"], first["pull_request"]) == ("checks_finished", {"number": 9, "url": url, "state": "open"})
    assert [check["name"] for check in first["checks"]] == ["upstream-ci"]
    assert [comment["url"] for comment in first["comments"]] == [f"{url}#comment-1"]
    assert (second["status"], second["pull_request"]["state"]) == (status, status)


@pytest.mark.parametrize(
    "local",
    [
        {"status": [" M source.txt"]},
        {"status": ["A  staged.txt"]},
        {"status": ["?? notes.txt"]},
        {"head": "a" * 40},
    ],
    ids=["unstaged", "staged", "untracked", "local-head"],
)
def test_a_first_watch_waits_for_a_push_when_the_remote_head_lacks_the_local_work(
    world: WatchWorld, local: dict[str, Any]
) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    world.checkout.update(local)
    world.world.save()
    clock = FakeClock()

    def clean_without_pushing() -> None:
        world.checkout.update(head=H1, status=[])
        world.world.save()

    def push() -> None:
        world.push(REPO, "feature", H2)
        world.github.check_run(REPO, H2, 2, "tests", conclusion="success")

    clock.at(1, clean_without_pushing)
    clock.at(3, push)

    result = world.watch(clock)

    report = json.loads(result.stdout)
    assert (report["status"], report["head"], report["finished_at"]) == ("checks_finished", H2, clock.stamp(5))
    assert result.stderr.count(f"Waiting for a push: local work is not in {H1}") == 1
    assert f"Found new head {H1}" not in result.stderr


def test_watch_waits_for_push_after_activity_append_failure(world):
    world.run("agent", "implement", str(world.world.reviewed_brief()))
    world.pushed_pull_request()
    world.checkout["status"] = [" M source.txt"]
    world.world.save()
    clock = FakeClock()
    clock.at(1, lambda: world.push(REPO, "feature", H2))
    result = world.watch(clock, activity_file=FailingActivityFile("append"))
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout)["head"] == H2
    assert "test log write failed" in result.stderr
    workbook = (Path(world.paths["current"]) / "WORKBOOK.md").read_text()
    assert f"checks_finished, head {H2}" in workbook


def test_watch_logs_to_original_workbook_after_brief_is_archived(world):
    previous = world.world.reviewed_brief("previous")
    world.run("agent", "implement", str(previous))
    replacement = world.world.reviewed_brief("replacement")
    current = Path(world.paths["current"]) / "WORKBOOK.md"
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()
    new_contents = []

    def replace_brief():
        world.run("agent", "implement", str(replacement), "--archive-current")
        new_contents.append(current.read_bytes() if current.exists() else None)

    clock.at(1, replace_brief)
    clock.at(2, lambda: world.github.check_run(REPO, H1, 1, "tests", conclusion="success"))
    assert world.report(clock)["head"] == H1
    assert [current.read_bytes() if current.exists() else None] == new_contents
    (archived,) = (Path(world.paths["done"]).parent / "archived" / previous.stem).glob("*/WORKBOOK.md")
    assert "Started." in archived.read_text()
    assert f"checks_finished, head {H1}" in archived.read_text()


@pytest.mark.parametrize("workbook_state", ["clean", "staged", "unstaged"])
def test_first_watch_accounts_for_workbook_state_before_activity(world, isolated_git_config, workbook_state):
    world.run("agent", "implement", str(world.world.reviewed_brief()))
    real_git = shutil.which("git")
    tools = world.world.base / "real-git"
    tools.mkdir()
    (tools / "git").symlink_to(real_git)
    world.world.env["PATH"] = str(tools) + os.pathsep + world.world.env["PATH"]

    def git(*args):
        return subprocess.check_output([real_git, *args], cwd=world.source).decode().strip()

    git("init", "-q", "-b", "feature")
    git("remote", "add", "origin", f"https://github.com/{REPO}.git")
    git("add", ".")
    workbook = Path(world.paths["current"]) / "WORKBOOK.md"
    git("add", "-f", str(workbook))
    git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "Published work")
    head = git("rev-parse", "HEAD")
    world.pushed_pull_request(head)
    world.github.check_run(REPO, head, 1, "tests", conclusion="success")
    assert not git("status", "--porcelain")
    clock = FakeClock(limit_hours=0.2)
    if workbook_state != "clean":
        with workbook.open("a") as stream:
            stream.write("Pending execution evidence.\n")
        if workbook_state == "staged":
            git("add", "-u")

        def publish_edits():
            git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qam", "Publish evidence")
            pushed = git("rev-parse", "HEAD")
            world.push(REPO, "feature", pushed)
            world.github.check_run(REPO, pushed, 2, "tests", conclusion="success")

        clock.at(5, publish_edits)
    report = world.report(clock)
    assert (report["status"], report["head"]) == ("checks_finished", git("rev-parse", "HEAD"))
    if workbook_state != "clean":
        assert report["head"] != head
    assert "Started." in workbook.read_text()


def test_watch_logs_completion_to_finished_brief(world):
    brief = world.world.reviewed_brief("finish-while-watching")
    world.run("agent", "implement", str(brief))
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()
    clock.at(1, lambda: world.run("finish"))
    clock.at(2, lambda: world.github.check_run(REPO, H1, 1, "tests", conclusion="success"))
    assert world.report(clock)["head"] == H1
    workbook = (Path(world.paths["done"]) / brief.stem / "WORKBOOK.md").read_text()
    assert "Started." in workbook and f"checks_finished, head {H1}" in workbook


def test_a_switch_applies_the_first_head_rule_to_a_branch_without_a_previous_report(world: WatchWorld) -> None:
    world.run("agent", "implement", str(world.world.reviewed_brief()))
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    world.github.push(REPO, "other", H2)
    world.github.open_pull_request(REPO, 8, "example:other", head=H2)
    world.github.check_run(REPO, H2, 2, "build", conclusion="success")
    clock = FakeClock()

    def push_other() -> None:
        world.push(REPO, "other", H3)
        world.github.check_run(REPO, H3, 3, "build", conclusion="success")

    clock.at(1, lambda: world.checkout_branch("other"))
    clock.at(4, push_other)

    result = world.watch(clock)

    report = json.loads(result.stdout)
    assert (report["branch"], report["head"], report["finished_at"]) == ("other", H3, clock.stamp(6))
    switched = result.stderr.index("Switched to example/project branch other (remote origin)")
    assert result.stderr.index(f"Waiting for a push: local work is not in {H2}") > switched
    assert "Waiting for a push" not in result.stderr[:switched]
    workbook = (Path(world.paths["current"]) / "WORKBOOK.md").read_text()
    assert "Started." in workbook
    assert H2 not in workbook and H3 not in workbook


def test_installed_cli_reports_a_merge_and_queues_it_to_the_starting_codex_session(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.close_pull_request(7, merged=True)

    result = world.run("agent", "watch", CODEX_THREAD_ID="thread-1")

    report = json.loads(result.stdout)
    assert report["status"] == "merged"
    assert world.codex.calls() == [
        ["queue", "--thread", "thread-1", "--message", result.stdout.removesuffix("\n"), "--resume"]
    ]
    assert "Queued the summary to Codex session thread-1" in result.stderr


def test_codex_wake_up_receives_personal_provider_environment_defaults(world: WatchWorld) -> None:
    """The fake fails only when the default from personal settings reaches the `codex queue` process."""
    world.pushed_pull_request()
    world.github.close_pull_request(7, merged=True)
    settings = Path(world.world.env["AGENT_FLOW_USER_CONFIG"])
    settings.write_text('[adapters.codex.env]\nFAKE_CODEX_FAIL = "1"\n')

    result = world.run("agent", "watch", CODEX_THREAD_ID="thread-1")

    assert json.loads(result.stdout)["status"] == "merged"
    assert "codex queue exited with status 3" in result.stderr


@pytest.mark.parametrize(
    ("status", "failing", "progress"),
    [
        ([], "graphql", f"Found new head {H1}"),
        (["?? notes.txt"], f"repos/{REPO}/pulls", f"Waiting for a push: local work is not in {H1}"),
    ],
    ids=["adopted-checks-read-without-a-pull-request", "dirty-tree-waits-for-a-push"],
)
def test_installed_cli_applies_the_first_head_rule_on_the_default_branch(
    world: WatchWorld, status: list[str], failing: str, progress: str
) -> None:
    """The first poll ends the run with a failure on one endpoint, so no real time passes."""
    world.checkout_branch("main")
    world.push(REPO, "main", H1)
    world.checkout["status"] = status
    world.world.save()
    world.github.fail("HTTP 401: Bad credentials", endpoint=failing)

    result = world.run("agent", "watch", ok=False)

    assert json.loads(result.stdout)["error"]["code"] == "watch_failed"
    assert "Watching example/project branch main (remote origin); default branch, no pull request needed" in (
        result.stderr
    )
    assert progress in result.stderr
    assert "Waiting for a pull request" not in result.stderr


def test_codex_is_not_called_without_a_codex_session(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.close_pull_request(7, merged=False)

    result = world.run("agent", "watch")

    assert json.loads(result.stdout)["status"] == "closed"
    assert world.codex.calls() == []


@pytest.mark.parametrize("failure", ["failing", "missing", "unlaunchable"])
def test_a_failed_codex_wake_up_is_reported_without_losing_the_summary(world: WatchWorld, failure: str) -> None:
    world.pushed_pull_request()
    world.github.close_pull_request(7, merged=True)
    environment = {"CODEX_THREAD_ID": "thread-1"}
    if failure == "failing":
        environment["FAKE_CODEX_FAIL"] = "1"
    if failure == "unlaunchable":
        world.codex.make_unlaunchable()
    path = {"failing": None, "missing": world.path_without("codex"), "unlaunchable": world.path_without()}[failure]

    result = world.run("agent", "watch", path=path, **environment)

    assert json.loads(result.stdout)["status"] == "merged"
    expected = {
        "failing": "codex queue exited with status 3: codex daemon unavailable",
        "missing": "codex is not installed",
        "unlaunchable": "could not start codex: [Errno 13] Permission denied",
    }[failure]
    assert f"Codex wake-up failed: {expected}" in result.stderr


@pytest.mark.parametrize(
    ("setup", "message"),
    [
        (lambda world: world.checkout.update(branch=""), "HEAD is detached"),
        (
            lambda world: (
                world.checkout.update(
                    remotes={"origin": "git@github.com:example/project.git", "fork": "git@github.com:me/project.git"}
                ),
                world.checkout_branch("feature", upstream=None),
            ),
            "several remotes (fork, origin)",
        ),
        (
            lambda world: world.checkout.update(remotes={"backup": "git@github.com:example/project.git"}),
            "branch feature tracks remote origin, which is not configured",
        ),
        (
            lambda world: world.checkout.update(remotes={"origin": "git@gitlab.com:example/project.git"}),
            "remote origin is not a GitHub repository",
        ),
        (lambda world: world.github.fail("HTTP 401: Bad credentials"), "Bad credentials"),
        (
            lambda world: world.github.set_default_branch(REPO, None),
            f"unexpected GitHub response for repos/{REPO}: no default branch",
        ),
        (
            lambda world: (
                world.pushed_pull_request(),
                world.checkout.update(fail={"rev-parse --verify HEAD": "fatal: bad object HEAD"}),
            ),
            "fatal: bad object HEAD",
        ),
        (
            lambda world: (
                world.pushed_pull_request(),
                world.checkout.update(
                    fail={"--no-optional-locks status --porcelain -z --untracked-files=normal": "fatal: index corrupt"}
                ),
            ),
            "fatal: index corrupt",
        ),
        (
            lambda world: (
                world.pushed_pull_request(),
                world.github.open_pull_request(REPO, 8, "example:feature", head=H1),
            ),
            "several open pull requests use this branch",
        ),
    ],
)
def test_watch_failures_exit_nonzero_with_watch_failed(world: WatchWorld, setup: Any, message: str) -> None:
    setup(world)
    world.world.save()

    result = world.run("agent", "watch", ok=False)

    error = json.loads(result.stdout)["error"]
    assert error["code"] == "watch_failed"
    assert message in error["message"]


def test_a_non_github_remote_error_does_not_reveal_remote_credentials(world: WatchWorld) -> None:
    world.world.set_remotes({"origin": "https://deploy:s3cr3t-token@gitlab.com/example/project.git"})

    result = world.run("agent", "watch", ok=False, CODEX_THREAD_ID="thread-1")

    assert json.loads(result.stdout)["error"]["message"] == (
        "remote origin is not a GitHub repository: gitlab.com/example/project"
    )
    assert "s3cr3t-token" not in result.stdout + result.stderr
    assert "s3cr3t-token" not in json.dumps(world.codex.calls())


def test_a_missing_gh_fails_the_watch_but_not_other_commands(world: WatchWorld) -> None:
    result = world.run("agent", "watch", ok=False, path=world.path_without("gh"))

    assert json.loads(result.stdout)["error"] == {
        "code": "watch_failed",
        "message": "gh is not installed; install the GitHub CLI and authenticate it",
    }
    assert world.run("agent", "status", path=world.path_without("gh")).returncode == 0


def test_failure_to_journal_a_watch_error_preserves_its_diagnostic(world):
    world.run("agent", "implement", str(world.world.reviewed_brief()))
    world.github.fail("HTTP 401: Bad credentials")
    result = world.watch(FakeClock(), activity_file=FailingActivityFile("append"))
    assert result.exit_code == 1
    assert "Bad credentials" in json.loads(result.stdout)["error"]["message"]
    assert "test log write failed" in result.stderr


def test_a_failed_watch_still_wakes_the_codex_session(world: WatchWorld) -> None:
    world.github.fail("HTTP 401: Bad credentials")

    result = world.run("agent", "watch", ok=False, CODEX_THREAD_ID="thread-1")

    [call] = world.codex.calls()
    assert call[4] == result.stdout.removesuffix("\n")
    assert json.loads(call[4])["error"]["code"] == "watch_failed"


@pytest.mark.parametrize("polls", [1, 4])
def test_watch_retries_transient_errors_and_resets_after_a_success(world: WatchWorld, polls: int) -> None:
    world.pushed_pull_request()
    endpoint = f"repos/{REPO}"
    world.github.fail("HTTP 502: Bad gateway", endpoint=endpoint)
    clock = FakeClock()
    clock.at(polls, lambda: world.github.fail(""))
    clock.at(polls + 1, lambda: world.github.fail("HTTP 403: API rate limit exceeded", endpoint=f"repos/{REPO}/pulls"))
    clock.at(polls + 5, lambda: world.github.fail(""))
    result = world.watch(clock)
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "checks_finished"
    assert result.stderr.count("transient GitHub failure (1/5)") == 2
    assert "API rate limit exceeded" in result.stderr


def test_watch_stops_after_five_consecutive_transient_errors(world: WatchWorld) -> None:
    world.github.fail("connection reset by peer")
    clock = FakeClock()
    result = world.watch(clock)
    assert result.exit_code == 1
    assert clock.elapsed_minutes() == 4
    assert json.loads(result.stdout)["schema_version"] == 2
    assert "five consecutive transient GitHub failures" in result.stderr
    assert "connection reset by peer" in result.stderr
    assert not (Path(world.paths["current"]) / "watch").exists()


def test_watch_retries_a_go_http_transport_error(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.fail(f'Get "https://api.github.com/repos/{REPO}": EOF', endpoint=f"repos/{REPO}")
    clock = FakeClock()
    clock.at(1, lambda: world.github.fail(""))

    result = world.watch(clock)

    assert result.exit_code == 0, result.stderr
    assert "transient GitHub failure (1/5)" in result.stderr and "EOF" in result.stderr
    assert json.loads(result.stdout)["status"] == "checks_finished"


def test_stealth_watch_keeps_its_state_outside_the_source_checkout(tmp_path: Path) -> None:
    world = WatchWorld(tmp_path, mode="stealth")
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    before = world.source_files()

    first = world.report(FakeClock())
    world.github.close_pull_request(7, merged=True)
    second = world.report(FakeClock(start="2026-01-01T01:00:00+00:00"))

    assert (first["status"], second["status"], second["since"]) == ("checks_finished", "merged", first["finished_at"])
    assert world.source_files() == before


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:example/project.git",
        "https://github.com/example/project",
        "https://token@github.com/example/project.git",
        "ssh://git@github.com/example/project.git",
    ],
)
def test_github_remote_urls_name_the_repository(url: str) -> None:
    assert github_repository(url) == REPO


@pytest.mark.parametrize("url", ["git@gitlab.com:example/project.git", "/srv/git/project.git", "git@github-alias:x/y"])
def test_other_remotes_are_not_github(url: str) -> None:
    assert github_repository(url) is None


@pytest.mark.parametrize("default_branch", [False, True])
@pytest.mark.parametrize("outcome", ["success", "failure", "cancelled"])
def test_restricted_tokens_report_aggregate_results_and_queue_the_same_summary(
    world: WatchWorld, default_branch: bool, outcome: str
) -> None:
    if default_branch:
        world.checkout_branch("main")
        world.push(REPO, "main", H1)
    else:
        world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion=outcome)
    world.github.deny_check_details(REPO, H1)
    clock = FakeClock()

    result = world.watch(clock, CODEX_THREAD_ID="test-thread", GH_REPO="wrong/repository")

    assert result.exit_code == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["schema_version"] == 2
    assert (report["status"], report["head"], report["checks"]) == ("checks_finished", H1, [])
    assert (report["pull_request"] is None) == default_branch
    assert report["check_summary"] == [
        {
            "repository": REPO,
            "state": "SUCCESS" if outcome == "success" else "FAILURE",
            "total": 1,
            "pending": 0,
            "failed": 0 if outcome == "success" else 1,
            "check_runs": {outcome.upper(): 1},
            "commit_statuses": {},
            "details_available": False,
            "url": f"https://github.com/{REPO}/commit/{H1}/checks",
        }
    ]
    assert report["finished_at"] == clock.stamp(2)
    assert "Named check details unavailable" in result.stderr
    assert "permission denied; using aggregates" in result.stderr
    assert json.loads(world.codex.calls()[0][4]) == report
    assert set(world.github.routed_repositories()) == {REPO}
    [saved] = (Path(world.paths["current"]) / "watch").glob("*.json")
    assert json.loads(saved.read_text())["head"] == H1
    assert json.loads(saved.read_text())["schema_version"] == 1


def test_a_failure_does_not_finish_while_other_aggregate_work_is_pending(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.deny_check_details(REPO, H1)
    world.github.aggregate(REPO, H1, runs={"FAILURE": 1, "WAITING": 1}, state="FAILURE")
    clock = FakeClock()
    clock.at(3, lambda: world.github.aggregate(REPO, H1, runs={"FAILURE": 1, "SUCCESS": 1}, state="FAILURE"))

    result = world.watch(clock)

    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert (report["status"], report["finished_at"]) == ("checks_finished", clock.stamp(5))
    assert (report["check_summary"][0]["failed"], report["check_summary"][0]["pending"]) == (1, 0)
    assert "2 known, 1 pending" in result.stderr


@pytest.mark.parametrize("null_rollup", [False, True])
def test_zero_aggregate_counts_explicitly_report_no_ci_even_when_details_are_denied(
    world: WatchWorld, null_rollup: bool
) -> None:
    world.pushed_pull_request()
    world.github.aggregate(REPO, H1, null_rollup=null_rollup)
    world.github.deny_check_details(REPO, H1)

    report = world.report(FakeClock())

    [summary] = report["check_summary"]
    assert (summary["total"], summary["pending"], summary["failed"]) == (0, 0, 0)
    assert summary["state"] == (None if null_rollup else "SUCCESS")
    assert summary["check_runs"] == summary["commit_statuses"] == {}
    assert summary["details_available"] is False
    assert report["checks"] == []


@pytest.mark.parametrize(
    ("source", "state", "failed"),
    [("runs", "TIMED_OUT", 1), ("statuses", "SUCCESS", 0)],
)
def test_terminal_provider_states_preserve_counts_and_exit_zero(
    world: WatchWorld, source: str, state: str, failed: int
) -> None:
    world.pushed_pull_request()
    world.github.aggregate(REPO, H1, **{source: {state: 1}}, state="FAILURE" if failed else "SUCCESS")

    result = world.watch(FakeClock())

    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert report["status"] == "checks_finished"
    [summary] = report["check_summary"]
    assert (summary["total"], summary["pending"], summary["failed"]) == (1, 0, failed)
    assert summary["check_runs" if source == "runs" else "commit_statuses"] == {state: 1}


@pytest.mark.parametrize(
    ("source", "state"),
    [("runs", "IN_PROGRESS"), ("statuses", "EXPECTED")],
)
def test_pending_provider_states_wait_for_a_terminal_snapshot_and_two_quiet_minutes(
    world: WatchWorld, source: str, state: str
) -> None:
    world.pushed_pull_request()
    world.github.aggregate(REPO, H1, **{source: {state: 1}}, state="PENDING")
    clock = FakeClock()
    clock.at(3, lambda: world.github.aggregate(REPO, H1, **{source: {"SUCCESS": 1}}))

    report = world.report(clock)

    assert (report["status"], report["finished_at"]) == ("checks_finished", clock.stamp(5))
    assert report["check_summary"][0]["pending"] == 0


def test_latest_details_can_be_complete_when_aggregate_counts_include_superseded_attempts(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="failure")
    world.github.check_run(REPO, H1, 2, "tests", conclusion="success")
    world.github.aggregate(REPO, H1, runs={"FAILURE": 1, "SUCCESS": 1})

    report = world.report(FakeClock())

    assert report["checks"] == [
        {"name": "tests", "kind": "check_run", "conclusion": "success", "url": "https://ci.example/2"}
    ]
    assert report["check_summary"][0]["total"] == 2
    assert report["check_summary"][0]["failed"] == 1
    assert report["check_summary"][0]["details_available"] is True
    assert report["finished_at"] == FakeClock().stamp(2)


def test_an_unobservable_replacement_does_not_restart_aggregate_settling(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests", conclusion="success")
    clock = FakeClock()
    clock.at(1, lambda: world.github.check_run(REPO, H1, 2, "tests", conclusion="success"))

    report = world.report(clock)

    assert report["finished_at"] == clock.stamp(2)
    assert report["checks"][0]["url"] == "https://ci.example/2"


def test_a_fork_preserves_per_repository_counts_and_mixed_detail_permissions(world: WatchWorld) -> None:
    world.world.set_remotes({"origin": "https://github.com/me/project.git"})
    world.github.repository("me/project", parent=REPO)
    world.push("me/project", "feature", H1)
    world.github.open_pull_request(REPO, 9, "me:feature", head=H1)
    world.github.check_run("me/project", H1, 1, "tests", conclusion="success")
    world.github.check_run(REPO, H1, 1, "tests", conclusion="failure")
    world.github.deny_check_details(REPO, H1)

    report = world.report(FakeClock())

    assert [
        (row["repository"], row["total"], row["failed"], row["details_available"]) for row in report["check_summary"]
    ] == [
        ("me/project", 1, 0, True),
        (REPO, 1, 1, False),
    ]
    assert report["checks"] == [
        {"name": "tests", "kind": "check_run", "conclusion": "success", "url": "https://ci.example/1"}
    ]
    assert set(world.github.routed_repositories()) == {"me/project", REPO}


def test_invalid_required_aggregate_fails_the_installed_cli_without_saving_a_report(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.invalid_aggregate(REPO, H1, "wrong_commit")

    result = world.run("agent", "watch", ok=False)

    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["schema_version"] == 2
    assert report["error"]["code"] == "watch_failed"
    assert (
        f"invalid/incomplete GitHub check summary for {REPO}@{H1}: missing or mismatched commit"
        in report["error"]["message"]
    )
    assert not (Path(world.paths["current"]) / "watch").exists()


@pytest.mark.parametrize(
    "message",
    [
        "gh: Bad credentials (HTTP 401)",
        "gh: API rate limit exceeded (HTTP 403)",
        "gh: Secondary rate limit (HTTP 403)",
        "gh: Not Found (HTTP 404)",
        "gh: Forbidden (HTTP 403)",
        "gh: Bad gateway (HTTP 502)",
    ],
)
def test_optional_detail_errors_other_than_identified_permission_denial_fail_visibly(
    world: WatchWorld, message: str
) -> None:
    world.pushed_pull_request()
    world.github.fail(message, endpoint=f"repos/{REPO}/commits/{H1}/check-runs")

    result = world.watch(FakeClock())

    assert result.exit_code != 0
    assert json.loads(result.stdout)["error"]["code"] == "watch_failed"
    assert message in result.stdout
    assert not (Path(world.paths["current"]) / "watch").exists()


@pytest.mark.parametrize(
    ("field", "value"), [("status", "test-unknown"), ("status", []), ("name", None), ("id", True), ("details_url", 3)]
)
def test_malformed_optional_details_fail_instead_of_becoming_unavailable(
    world: WatchWorld, field: str, value: Any
) -> None:
    world.pushed_pull_request()
    world.github.invalid_check_details(REPO, H1, field=field, value=value)
    world.github.aggregate(REPO, H1, runs={"SUCCESS": 1})

    result = world.watch(FakeClock())

    assert result.exit_code != 0
    assert "invalid GitHub check-run details" in json.loads(result.stdout)["error"]["message"]


def test_optional_latest_details_include_every_page(world: WatchWorld) -> None:
    world.pushed_pull_request()
    for index in range(101):
        world.github.check_run(REPO, H1, index, f"tests-{index}", conclusion="success")

    report = world.report(FakeClock())

    assert len(report["checks"]) == 101
    assert report["checks"][-1]["name"] == "tests-100"
    assert report["check_summary"][0]["total"] == 101
    assert report["check_summary"][0]["details_available"] is True


def test_a_required_aggregate_permission_denial_cannot_degrade_to_no_checks(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.fail("gh: Resource not accessible by personal access token (HTTP 403)", endpoint="graphql")

    result = world.run("agent", "watch", ok=False)

    assert json.loads(result.stdout)["error"]["code"] == "watch_failed"
    assert not (Path(world.paths["current"]) / "watch").exists()


EXTERNAL_FEEDBACK = [
    "## External Feedback",
    " watch` in the background",
    "If the user said not to watch, never start a watch",
    "end the turn without polling",
    "`External review <n>`",
    "`pr-comment` entry",
    "skipping only unchanged comments already recorded by URL",
    "Record any edited feedback or updated check result received separately before closure and repeat review",
    "never as passing checks",
    "Schema-2 `check_summary`",
    "An empty `checks` list alone does not mean no CI ran or passed",
    "When details are unavailable, report that limitation",
    "missing details do not establish that nothing is actionable or that triage is complete",
    "latest-only rows",
    "separate Markdown file next to its review target",
    "When nothing is actionable",
    "watch again without changing code",
    "publish the reviewed changes with",
    "manual-push watch",
    "An operator can retry after inspection, including with a branch protection override. After an operator catch-up, repeat verification and independent review against the active brief before agent publication, even if a separate objective guided resolution.",
    "On trunk or a protected branch, leave the commit and push to the user on every round",
    "start the watch before their push",
    "on the default branch without a PR it carries `pull_request: null`",
    "repeat the independent local review",
    "publish the reviewed fix with",
    "If watching remains enabled and the summary has a PR, watch again",
    "With a PR, keep watching until the PR is merged or closed",
    "A `checks_finished` summary with `pull_request: null` and nothing actionable ends the watching",
    "A `merged` or `closed` summary ends the watching, but first record its comments as in step 2",
    "on `timed_out`, on a watch failure",
    "terminate the running background watch",
]


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_implement_prompt_adds_external_feedback_after_the_completion_rule(tmp_path: Path, mode: str) -> None:
    world = WatchWorld(tmp_path, mode=mode)

    prompt = world.run("agent", "prompt", "implement").stdout

    feedback = prompt.index("## External Feedback")
    args = ["agent-flow", "agent"]
    if mode == "stealth":
        args.extend(["--mode", "stealth", "--home", str(world.world.home), "--config", world.paths["config"]])
    command = shlex.join([*args, "commit-and-publish"])
    assert f"publish the reviewed changes with `{command}`" in prompt[feedback:]
    assert f"publish the reviewed fix with `{command}`" in prompt[feedback:]
    assert "Only active implementations with fresh review can create PRs" in prompt[feedback:]
    assert (
        "If local checks failed or are stale, do not publish or retry PR creation until checks pass for the current work, even with a fresh review."
        in prompt[feedback:]
    )
    assert "already-published head without a confirmed open PR" in prompt[feedback:]
    assert "retry PR creation without another push" in prompt[feedback:]
    assert "created or existing PR number and URL before watch" in prompt[feedback:]
    assert "Surface any PR warning separately from push status" in prompt[feedback:]
    catch_up = shlex.join([*args, "catch-up"])
    assert f"Use `{catch_up}` for local reconciliation on a clean checkout" in prompt[feedback:]
    assert (
        "rerun repository checks on the resulting local head, repeat independent implementation review against the same target, then retry publication before starting watch"
        in prompt[feedback:]
    )
    assert prompt.index("## Completion Rule") < feedback
    for text in EXTERNAL_FEEDBACK:
        assert text in prompt[feedback:], text
    assert f"{shlex.join(args)} finish --check" in prompt[feedback:]
    assert f"{shlex.join(args)} finish <brief>" in prompt[feedback:]
    assert "merge ends CI waiting immediately" in prompt
    assert "never start a watch" in prompt
    setup = world.run("agent", "prompt", "configure").stdout
    assert setup.index("finish --check") < setup.index("--archive-current")
    assert "Do not edit the previous implementation unless the user chooses to resume it." in setup
    assert "Agents require explicit user authorization for that flag." in setup
    for rendered in (setup, prompt[feedback:]):
        assert "Run required verification before fresh independent review, even with an empty diff" in rendered
    assert "operator command offers a confirmation" in setup
    assert "agent-flow close" not in prompt
    assert "After a merge of ad hoc work, only report the merge." in prompt


def test_ad_hoc_implement_prompt_limits_the_close_instruction_to_managed_work(world: WatchWorld) -> None:
    prompt = world.run("agent", "implement", "Tidy the README wording").stdout

    assert "For managed work, merge ends CI waiting immediately" in prompt
    assert "After a merge of ad hoc work, only report the merge." in prompt
    assert "Mode: ad hoc implementation" in prompt


def test_watch_records_ad_hoc_target_while_a_managed_brief_is_active(world):
    world.run("agent", "implement", str(world.world.reviewed_brief()))
    current = Path(world.paths["current"])
    workbook = current / "WORKBOOK.md"
    original = workbook.read_bytes()
    objective = current / "objective.md"
    objective.write_bytes(b"Ad hoc investigation\n")
    world.pushed_pull_request()
    result = world.watch(FakeClock(), target=objective)
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout)["head"] == H1
    log = (current / "objective.md.activity.md").read_text()
    assert "Started." in log and f"checks_finished, head {H1}" in log
    assert workbook.read_bytes() == original and objective.read_bytes() == b"Ad hoc investigation\n"


@pytest.mark.parametrize("fail_at", ["open", "start", "append", "close"])
def test_watch_delivers_completed_report_after_activity_io_failure(world, fail_at):
    world.run("agent", "implement", str(world.world.reviewed_brief()))
    world.pushed_pull_request()
    result = world.watch(FakeClock(), activity_file=FailingActivityFile(fail_at), CODEX_THREAD_ID="test-thread")
    assert result.exit_code == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "checks_finished" and report["head"] == H1
    assert "activity" in result.stderr.lower() and "test log" in result.stderr
    assert world.codex.calls() == [
        ["queue", "--thread", "test-thread", "--message", result.stdout.rstrip("\n"), "--resume"]
    ]
    later = FakeClock(start="2026-01-01T01:00:00+00:00")
    later.at(10, lambda: world.push(REPO, "feature", H2))
    resumed = world.report(later)
    assert resumed["head"] == H2
    assert resumed["since"] == report["finished_at"]
