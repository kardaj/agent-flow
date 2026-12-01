"""Submodule gate freshness through disposable projects and installed CLIs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from agent_flow.project import Project

MARK = (
    "agent",
    "gate",
    "mark-clean",
    "--gate",
    "implementation-review",
    "--target",
    "changes/current/objective.md",
    "--review-agent-id",
    "test-reviewer",
    "--readiness",
    "ready",
)
STATUS = ("agent", "gate", "status", "--gate", "implementation-review")
COMMIT = "1" * 40
OTHER_COMMIT = "2" * 40
GIT_SCRIPT = """#!/bin/sh
if [ -f fake-git-error ]; then cat fake-git-error >&2; exit 128; fi
case "$1 $2" in
  'ls-files --stage')
    if [ -f fake-stage-error ]; then cat fake-stage-error >&2; exit 128; fi
    cat fake-git-stages ;;
  'ls-files --cached')
    if [ -f fake-files-error ]; then cat fake-files-error >&2; exit 128; fi
    cat fake-git-files ;;
  'rev-parse --verify')
    if [ -f fake-head-error ]; then cat fake-head-error >&2; exit 128; fi
    cat fake-git-head ;;
  'rev-parse --show-toplevel')
    if [ -f fake-root-error ]; then cat fake-root-error >&2; exit 128; fi
    if [ -f fake-git-root ]; then cat fake-git-root; else pwd -P; fi ;;
  *) echo unsupported git request >&2; exit 1 ;;
esac
"""


class SubmoduleProject:
    """Model Git's inspection results at the subprocess boundary."""

    def __init__(self, root: Path) -> None:
        self.root = root
        Project.init(root, name="Example", flavor="python-lib", update_agents_md=False)
        (root / "changes/current/objective.md").write_text("Review submodule changes.\n")
        self.bin = root / "fake-bin"
        self.bin.mkdir()
        git = self.bin / "git"
        git.write_text(GIT_SCRIPT)
        git.chmod(0o755)
        self.index(root, ["dependency"], {"dependency": COMMIT})

    def index(self, root: Path, files: list[str], gitlinks: dict[str, str]) -> None:
        (root / "fake-git-files").write_bytes(b"".join(path.encode() + b"\0" for path in files))
        (root / "fake-git-stages").write_bytes(
            b"".join(f"160000 {commit} 0\t{path}\0".encode() for path, commit in gitlinks.items())
        )

    def checkout(self, path: Path) -> Path:
        path.mkdir(parents=True)
        (path / ".git").write_text("gitdir: fixture\n")
        (path / "source.txt").write_text("original\n")
        (path / "fake-git-head").write_text(COMMIT + "\n")
        self.index(path, ["source.txt"], {})
        return path

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["agent-flow", *args],
            cwd=self.root,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"},
            text=True,
            capture_output=True,
            check=False,
        )

    def cli(self, *args: str) -> dict:
        result = self.run(*args)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    @property
    def record(self) -> Path:
        return self.root / "changes/current/gates/implementation-review.json"

    def assert_closed(self, previous: bytes | None) -> None:
        result = self.run(*MARK)
        assert result.returncode != 0
        assert "workspace_unfingerprintable" in result.stderr
        if previous is None:
            assert not self.record.exists()
        else:
            assert self.record.read_bytes() == previous
            assert self.cli(*STATUS)["reason"] == "workspace_unfingerprintable"


@pytest.fixture
def project(tmp_path: Path) -> Iterator[SubmoduleProject]:
    try:
        yield SubmoduleProject(tmp_path)
    finally:
        shutil.rmtree(tmp_path)


def test_tracked_file_changes_stale_submodule_gate(project: SubmoduleProject) -> None:
    dependency = project.checkout(project.root / "dependency")
    project.cli(*MARK)
    assert project.cli(*STATUS)["state"] == "QUALITY_GATE_FRESH"
    (dependency / "source.txt").write_text("changed\n")
    status = project.cli(*STATUS)
    assert status["reason"] == "workspace_changed"
    assert status["workspace_changes"] == {"added": [], "changed": ["dependency"], "removed": []}


def test_checkout_head_changes_stale_gate_with_identical_contents(project: SubmoduleProject) -> None:
    dependency = project.checkout(project.root / "dependency")
    project.cli(*MARK)
    (dependency / "fake-git-head").write_text(OTHER_COMMIT + "\n")
    assert project.cli(*STATUS)["reason"] == "workspace_changed"


@pytest.mark.parametrize("empty_directory", [False, True])
def test_indexed_commit_changes_stale_uninitialized_submodule_gate(
    project: SubmoduleProject,
    empty_directory: bool,
) -> None:
    if empty_directory:
        (project.root / "dependency").mkdir()
    project.cli(*MARK)
    assert project.cli(*STATUS)["state"] == "QUALITY_GATE_FRESH"
    project.index(project.root, ["dependency"], {"dependency": OTHER_COMMIT})
    assert project.cli(*STATUS)["workspace_changes"]["changed"] == ["dependency"]


def test_nested_submodules_and_spaces_stale_gate(project: SubmoduleProject) -> None:
    project.index(project.root, ["outer library"], {"outer library": COMMIT})
    dependency = project.checkout(project.root / "outer library")
    project.index(dependency, ["source.txt", "nested library"], {"nested library": OTHER_COMMIT})
    nested = project.checkout(dependency / "nested library")
    project.index(nested, ["source with spaces.txt"], {})
    source = nested / "source with spaces.txt"
    source.write_text("original\n")
    project.cli(*MARK)
    source.write_text("changed\n")
    assert project.cli(*STATUS)["workspace_changes"]["changed"] == ["outer library"]


def test_untracked_files_stale_gate_but_ignored_outputs_do_not(project: SubmoduleProject) -> None:
    dependency = project.checkout(project.root / "dependency")
    project.cli(*MARK)
    (dependency / "ignored.log").write_text("build output\n")
    assert project.cli(*STATUS)["state"] == "QUALITY_GATE_FRESH"
    (dependency / "new.txt").write_text("untracked\n")
    project.index(dependency, ["source.txt", "new.txt"], {})
    assert project.cli(*STATUS)["reason"] == "workspace_changed"
    project.cli(*MARK)
    (dependency / "source.txt").unlink()
    assert project.cli(*STATUS)["reason"] == "workspace_changed"


@pytest.mark.parametrize(
    ("location", "command"),
    [
        (location, command)
        for location in ("parent", "dependency", "nested")
        for command in ("stage", "files", "head", "root")
        if location != "parent" or command not in {"head", "root"}
    ],
)
def test_git_inspection_failures_preserve_previous_gate(
    project: SubmoduleProject,
    location: str,
    command: str,
) -> None:
    dependency = project.checkout(project.root / "dependency")
    project.index(dependency, ["source.txt", "nested"], {"nested": OTHER_COMMIT})
    nested = project.checkout(dependency / "nested")
    project.cli(*MARK)
    previous = project.record.read_bytes()
    root = {"parent": project.root, "dependency": dependency, "nested": nested}[location]
    (root / f"fake-{command}-error").write_text("cannot inspect Git state\n")
    project.assert_closed(previous)


@pytest.mark.parametrize("previous_record", [False, True])
@pytest.mark.parametrize("condition", ["symlink", "nonempty", "file", "wrong-root", "unmerged"])
def test_invalid_gitlinks_fail_closed(project: SubmoduleProject, previous_record: bool, condition: str) -> None:
    previous = None
    if previous_record:
        project.cli(*MARK)
        previous = project.record.read_bytes()
    dependency = project.root / "dependency"
    if condition == "symlink":
        dependency.symlink_to("missing-checkout")
    elif condition == "nonempty":
        dependency.mkdir()
        (dependency / "source.txt").write_text("incomplete checkout\n")
    elif condition == "file":
        dependency.write_text("not a checkout\n")
    elif condition == "wrong-root":
        project.checkout(dependency)
        (dependency / "fake-git-root").write_text(str(project.root) + "\n")
    else:
        (project.root / "fake-git-stages").write_bytes(f"160000 {COMMIT} 2\tdependency\0".encode())
    project.assert_closed(previous)


@pytest.mark.parametrize("path", ["../outside", "/outside", "a/../outside", "a//b", "./dependency", ""])
def test_invalid_gitlink_paths_preserve_previous_gate(project: SubmoduleProject, path: str) -> None:
    project.cli(*MARK)
    previous = project.record.read_bytes()
    project.index(project.root, ["dependency"], {path: COMMIT})
    project.assert_closed(previous)


@pytest.mark.parametrize(
    "output", [b"bad entry\0", b"160000 bad 0\tdependency\0", b"160000 " + COMMIT.encode() + b" 0\tdependency"]
)
def test_malformed_index_output_preserves_previous_gate(project: SubmoduleProject, output: bytes) -> None:
    project.cli(*MARK)
    previous = project.record.read_bytes()
    (project.root / "fake-git-stages").write_bytes(output)
    project.assert_closed(previous)


def test_gitlink_parent_symlink_fails_closed(project: SubmoduleProject) -> None:
    project.cli(*MARK)
    previous = project.record.read_bytes()
    outside = project.root / "outside"
    outside.mkdir()
    (project.root / "alias").symlink_to(outside, target_is_directory=True)
    project.index(project.root, ["alias/dependency"], {"alias/dependency": COMMIT})
    project.assert_closed(previous)


@pytest.mark.parametrize("path", ["../outside", "/outside", "a/../outside", "a//b", "./dependency", ".git/config", ""])
def test_invalid_file_listing_paths_preserve_previous_gate(project: SubmoduleProject, path: str) -> None:
    project.cli(*MARK)
    previous = project.record.read_bytes()
    (project.root / "fake-git-files").write_bytes(path.encode() + b"\0")
    project.assert_closed(previous)


@pytest.mark.parametrize("head", ["", "bad", "0" * 39, COMMIT + "\n" + OTHER_COMMIT])
def test_malformed_checkout_head_preserves_previous_gate(project: SubmoduleProject, head: str) -> None:
    dependency = project.checkout(project.root / "dependency")
    project.cli(*MARK)
    previous = project.record.read_bytes()
    (dependency / "fake-git-head").write_text(head + "\n")
    project.assert_closed(previous)


def test_initialization_changes_stale_gate(project: SubmoduleProject) -> None:
    project.cli(*MARK)
    (project.root / "dependency").mkdir()
    assert project.cli(*STATUS)["reason"] == "workspace_changed"
    project.cli(*MARK)
    (project.root / "dependency").rmdir()
    project.checkout(project.root / "dependency")
    assert project.cli(*STATUS)["reason"] == "workspace_changed"


@pytest.mark.parametrize("change", ["executable", "symlink", "nested-index"])
def test_submodule_file_modes_symlinks_and_nested_index_stale_gate(
    project: SubmoduleProject,
    change: str,
) -> None:
    dependency = project.checkout(project.root / "dependency")
    source = dependency / "source.txt"
    if change == "symlink":
        source.unlink()
        source.symlink_to("missing-target")
    elif change == "nested-index":
        project.index(dependency, ["source.txt", "nested"], {"nested": COMMIT})
    project.cli(*MARK)
    if change == "executable":
        source.chmod(0o755)
    elif change == "symlink":
        source.unlink()
        source.symlink_to("other-target")
    else:
        project.index(dependency, ["source.txt", "nested"], {"nested": OTHER_COMMIT})
    assert project.cli(*STATUS)["reason"] == "workspace_changed"


def test_regular_staged_files_retain_fingerprinting(project: SubmoduleProject) -> None:
    source = project.root / "source.txt"
    source.write_text("original\n")
    project.index(project.root, ["source.txt"], {})
    (project.root / "fake-git-stages").write_bytes(f"100644 {COMMIT} 0\tsource.txt\0".encode())
    project.cli(*MARK)
    source.write_text("changed\n")
    assert project.cli(*STATUS)["workspace_changes"]["changed"] == ["source.txt"]


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def commit_all(root: Path, message: str) -> None:
    git(root, "add", "--all")
    git(root, "commit", "--quiet", "--no-gpg-sign", "-m", message)


@pytest.fixture
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep real Git away from the host's configuration and identity."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    git(tmp_path, "config", "--global", "user.name", "Test")
    git(tmp_path, "config", "--global", "user.email", "test@example.com")
    git(tmp_path, "config", "--global", "init.defaultBranch", "main")


def test_real_submodule_checkout_and_gitlink_drive_gate_freshness(tmp_path: Path, isolated_git: None) -> None:
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "--quiet")
    (upstream / ".gitignore").write_text("*.log\n")
    (upstream / "source.txt").write_text("original\n")
    commit_all(upstream, "Initial dependency")
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "--quiet")
    git(root, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(upstream), "dependency")
    Project.init(root, name="Example", flavor="python-lib", update_agents_md=False)
    (root / "changes/current/objective.md").write_text("Review submodule changes.\n")
    dependency = root / "dependency"

    def gate(*args: str) -> dict:
        result = subprocess.run(["agent-flow", *args], cwd=root, text=True, capture_output=True, check=False)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    gate(*MARK)
    assert gate(*STATUS)["state"] == "QUALITY_GATE_FRESH"
    (dependency / "build.log").write_text("build output\n")
    assert gate(*STATUS)["state"] == "QUALITY_GATE_FRESH"
    (dependency / "source.txt").write_text("changed\n")
    status = gate(*STATUS)
    assert status["reason"] == "workspace_changed"
    assert status["workspace_changes"] == {"added": [], "changed": ["dependency"], "removed": []}

    (dependency / "source.txt").write_text("original\n")
    assert gate(*STATUS)["state"] == "QUALITY_GATE_FRESH"

    git(dependency, "commit", "--quiet", "--no-gpg-sign", "--allow-empty", "-m", "Move checkout HEAD only")
    assert git(root, "diff", "--name-only") == "dependency\n"
    assert gate(*STATUS)["workspace_changes"]["changed"] == ["dependency"]
    gate(*MARK)
    git(root, "add", "dependency")
    assert git(root, "diff", "--cached", "--name-only", "--", "dependency") == "dependency\n"
    status = gate(*STATUS)
    assert status["reason"] == "workspace_changed"
    assert status["workspace_changes"]["changed"] == ["dependency"]
