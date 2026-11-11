"""The Git upstream read against real Git in a throwaway repository."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from agent_flow.adapters.git import GitWorkspaceError, SubprocessGitAdapter


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    git(tmp_path, "init", "--quiet")
    return tmp_path


def test_a_tracked_branch_names_its_upstream_remote_and_branch(repository: Path) -> None:
    git(repository, "config", "branch.feature.remote", "origin")
    git(repository, "config", "branch.feature.merge", "refs/heads/review/feature")

    assert SubprocessGitAdapter(repository).upstream("feature") == ("origin", "review/feature")


@pytest.mark.parametrize("configured", [[], ["remote"], ["merge"]])
def test_a_branch_without_a_complete_upstream_has_none(repository: Path, configured: list[str]) -> None:
    values = {"remote": "origin", "merge": "refs/heads/feature"}
    for key in configured:
        git(repository, "config", f"branch.feature.{key}", values[key])

    assert SubprocessGitAdapter(repository).upstream("feature") is None


def test_an_unreadable_configuration_fails(repository: Path) -> None:
    (repository / ".git" / "config").write_text('[branch "feature"\n')

    with pytest.raises(GitWorkspaceError):
        SubprocessGitAdapter(repository).upstream("feature")
