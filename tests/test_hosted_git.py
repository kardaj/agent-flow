"""Exercise the hosted repository stand-in through the production gh adapter."""

import os

import pytest
from fakes import FakeGitHub

from agent_flow.adapters.github import GhGitHubAdapter

API = "example/api"
LIB = "example/library"
HEAD = "a" * 40


@pytest.fixture
def host(tmp_path, monkeypatch):
    github = FakeGitHub(tmp_path / "host")
    monkeypatch.setenv("PATH", str(github.directory) + os.pathsep + os.environ["PATH"])
    for key, value in github.env.items():
        monkeypatch.setenv(key, value)
    github.repository(API)
    return github


def test_identical_pr_numbers_and_branch_names_are_repository_local(host):
    host.repository(LIB)
    for repo in (API, LIB):
        host.open_pull_request(repo, 42, "example:topic", head=HEAD)
    host.close_pull_request(API, 42, merged=True)
    host.push(API, "topic", "b" * 40)
    gh = GhGitHubAdapter()
    assert gh.pull_requests(LIB, "example", "topic")[0].head == HEAD
    assert gh.pull_requests(API, "example", "topic")[0].state == "merged"
    assert gh.pull_requests(LIB, "example", "topic")[0].state == "open"


def test_independent_checks_with_the_same_name_both_count(host):
    gh = GhGitHubAdapter()
    host.check_run(API, HEAD, 1, "Test and lint", conclusion="failure")
    host.check_run(API, HEAD, 2, "Test and lint", conclusion="success")
    assert gh.check_snapshot(API, HEAD).check_runs == {"FAILURE": 1, "SUCCESS": 1}
    assert {row.key for row in gh.checks(API, HEAD).checks} == {"check_run:1", "check_run:2"}
    host.check_run(API, HEAD, 3, "Test and lint", replaces=1)
    assert gh.check_snapshot(API, HEAD).check_runs == {"IN_PROGRESS": 1, "SUCCESS": 1}
    host.check_run(API, HEAD, 3, "Test and lint", conclusion="success")
    assert {row.key for row in gh.checks(API, HEAD).checks} == {"check_run:2", "check_run:3"}
    assert gh.check_snapshot(API, HEAD).check_runs == {"SUCCESS": 2}
