"""The Git adapter's upstream, HEAD and working tree reads against real Git in a throwaway repository."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from agent_flow.adapters.git import GitWorkspaceError, SubprocessGitAdapter


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fresh repository whose Git reads ignore the developer's global and system configuration."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path.parent / f"{tmp_path.name}-gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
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


@pytest.fixture
def committed(repository: Path) -> Path:
    (repository / ".gitignore").write_text("changes/current/\n*.log\n")
    (repository / "source.txt").write_text("original\n")
    git(repository, "add", ".gitignore", "source.txt")
    git(
        repository,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
        "-m",
        "Initial",
    )
    return repository


def test_head_is_the_checked_out_commit(committed: Path) -> None:
    assert SubprocessGitAdapter(committed).head() == git(committed, "rev-parse", "HEAD").strip()


def test_ignored_files_leave_the_tree_clean(committed: Path) -> None:
    (committed / "changes" / "current").mkdir(parents=True)
    (committed / "changes" / "current" / "CHANGE.md").write_text("brief\n")
    (committed / "run.log").write_text("log\n")

    assert SubprocessGitAdapter(committed).has_changes() is False


@pytest.mark.parametrize("change", ["unstaged", "staged", "untracked"])
def test_tracked_changes_and_untracked_files_make_the_tree_dirty(committed: Path, change: str) -> None:
    if change == "untracked":
        (committed / "notes.txt").write_text("notes\n")
    else:
        (committed / "source.txt").write_text("changed\n")
        if change == "staged":
            git(committed, "add", "source.txt")

    assert SubprocessGitAdapter(committed).has_changes() is True


def test_reading_head_without_a_commit_fails(repository: Path) -> None:
    with pytest.raises(GitWorkspaceError):
        SubprocessGitAdapter(repository).head()
