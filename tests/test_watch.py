"""External review watch: the current branch's GitHub pull request seen through fake `gh`, `git` and `codex` processes.

Waiting behavior runs in-process with a simulated clock injected through `CliAdapters`; immediate outcomes and
failures also run through the installed CLI.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result
from fakes import FakeClock, FakeCodex, FakeGitHub, WorkflowWorkspace

from agent_flow.cli import CliAdapters, cli
from agent_flow.watch import github_repository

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
        self.checkout["branch"] = branch
        self.checkout["config"] = (
            {f"branch.{branch}.remote": upstream, f"branch.{branch}.merge": f"refs/heads/{branch}"} if upstream else {}
        )
        self.world.save()

    def pushed_pull_request(self, head: str = H1, number: int = 7, branch: str = "feature") -> str:
        """The branch is on GitHub with an open pull request."""
        self.github.push(REPO, branch, head)
        return self.github.open_pull_request(REPO, number, f"example:{branch}", head=head)

    def watch(self, clock: FakeClock, **environment: str) -> Result:
        """Run `agent watch` in-process with simulated time; every other outside system is a real subprocess."""
        previous = Path.cwd()
        os.chdir(self.source)
        try:
            return CliRunner().invoke(
                cli, ["agent", "watch"], obj=CliAdapters(clock=clock), env={**self.world.env, **environment}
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
        """A PATH holding the fake git, agent-flow and system tools, plus only the fake tools not named."""
        only_git = self.world.base / "only-git"
        only_git.mkdir(exist_ok=True)
        if not (only_git / "git").exists():
            (only_git / "git").symlink_to(self.world.base / "bin" / "git")
        directories = [str(only_git), str(Path(sys.executable).parent), "/usr/bin", "/bin"]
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
    assert json.loads(result.stdout) == {
        "schema_version": 1,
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
        "finished_at": clock.stamp(3),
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
    world.github.push(REPO, "feature", H2)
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
    world.github.push(REPO, "feature", H1)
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
    world.github.push(REPO, "feature", H1)
    clock = FakeClock()
    clock.at(10, lambda: world.github.open_pull_request(REPO, 7, "example:feature", head=H1))
    clock.at(11, lambda: world.github.check_run(REPO, H1, 1, "pr-ci"))
    clock.at(12, lambda: world.github.check_run(REPO, H1, 1, "pr-ci", conclusion="success"))

    report = world.report(clock)

    assert [check["name"] for check in report["checks"]] == ["pr-ci"]
    assert report["finished_at"] == clock.stamp(13)


def test_a_head_without_checks_reports_an_empty_list_two_minutes_after_head_and_pull_request(
    world: WatchWorld,
) -> None:
    world.github.push(REPO, "feature", H1)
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
    assert report["finished_at"] == clock.stamp(4)


def test_a_second_push_while_checks_are_pending_reports_only_the_newest_head(world: WatchWorld) -> None:
    world.pushed_pull_request()
    world.github.check_run(REPO, H1, 1, "tests")
    clock = FakeClock()

    def push_again() -> None:
        world.github.push(REPO, "feature", H2)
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
    assert report["finished_at"] == clock.stamp(5)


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
    assert report["finished_at"] == clock.stamp(6)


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
    clock.at(2, lambda: world.github.push_during("/check-runs", REPO, "feature", H2, skip=1))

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


def test_timeout_reports_and_records_nothing(world: WatchWorld) -> None:
    world.github.push(REPO, "feature", H1)
    clock = FakeClock(oversleep_minutes=29)

    report = world.report(clock)

    assert (report["status"], report["head"], report["pull_request"]) == ("timed_out", None, None)
    assert report["finished_at"] == clock.stamp(360)
    world.github.open_pull_request(REPO, 7, "example:feature", head=H1)
    later = world.report(FakeClock(start="2026-01-01T08:00:00+00:00"))
    assert (later["status"], later["head"], later["since"]) == ("checks_finished", H1, None)


def test_a_fork_pull_request_against_the_parent_is_found_and_preferred_over_a_closed_one(
    world: WatchWorld,
) -> None:
    world.checkout["remotes"] = {"origin": "https://github.com/me/project.git"}
    world.world.save()
    world.github.repository("me/project", parent=REPO)
    world.github.push("me/project", "feature", H1)
    world.github.open_pull_request("me/project", 3, "me:feature", head=H1, updated_at="2026-06-01T00:00:00Z")
    world.github.close_pull_request(3, merged=False)
    url = world.github.open_pull_request(REPO, 9, "me:feature", head=H1)
    world.github.check_run(REPO, H1, 1, "upstream-ci", conclusion="success")

    report = world.report(FakeClock())

    assert report["repository"] == "me/project"
    assert report["pull_request"] == {"number": 9, "url": url, "state": "open"}
    assert [check["name"] for check in report["checks"]] == ["upstream-ci"]


def test_checks_running_in_the_fork_are_waited_for_beside_those_of_the_parent(world: WatchWorld) -> None:
    world.checkout["remotes"] = {"origin": "https://github.com/me/project.git"}
    world.world.save()
    world.github.repository("me/project", parent=REPO)
    world.github.push("me/project", "feature", H1)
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
    assert report["finished_at"] == clock.stamp(10)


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
    world.checkout.update(remotes={"origin": "https://deploy:s3cr3t-token@gitlab.com/example/project.git"})
    world.world.save()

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


def test_a_failed_watch_still_wakes_the_codex_session(world: WatchWorld) -> None:
    world.github.fail("HTTP 502: Bad gateway")

    result = world.run("agent", "watch", ok=False, CODEX_THREAD_ID="thread-1")

    [call] = world.codex.calls()
    assert call[4] == result.stdout.removesuffix("\n")
    assert json.loads(call[4])["error"]["code"] == "watch_failed"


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


EXTERNAL_FEEDBACK = [
    "## External Feedback",
    " watch` in the background",
    "Unless the user said not to watch",
    "end the turn without polling",
    "`External review <n>`",
    "`pr-comment` entry",
    "skipping comments already recorded by URL",
    "never as passing checks",
    "separate Markdown file next to its review target",
    "When nothing is actionable",
    "watch again without changing code",
    "Keep watching until the PR is merged or closed",
    "A `merged` or `closed` summary ends the watching, but first record its comments as in step 2",
    "on `timed_out`, on a watch failure",
    "terminate the running background watch",
]


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_implement_prompt_adds_external_feedback_after_the_completion_rule(tmp_path: Path, mode: str) -> None:
    world = WatchWorld(tmp_path, mode=mode)

    prompt = world.run("agent", "prompt", "implement").stdout

    feedback = prompt.index("## External Feedback")
    assert prompt.index("## Completion Rule") < feedback
    for text in EXTERNAL_FEEDBACK:
        assert text in prompt[feedback:], text
    if mode == "embedded":
        assert "ready to close with `agent-flow finish`, which archives and closes it" in prompt
        assert "agent-flow close" not in prompt
    else:
        assert "--mode stealth" in prompt[feedback:]
        assert "finish`, then `" in prompt and " close <brief>`, because stealth `finish`" in prompt
    assert "After a merge of ad hoc work, only report the merge." in prompt


def test_ad_hoc_implement_prompt_limits_the_close_instruction_to_managed_work(world: WatchWorld) -> None:
    prompt = world.run("agent", "implement", "Tidy the README wording").stdout

    assert "After a merge of managed work, tell the user the brief is ready to close" in prompt
    assert "After a merge of ad hoc work, only report the merge." in prompt
    assert "Mode: ad hoc implementation" in prompt
