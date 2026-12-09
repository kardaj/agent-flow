"""Deterministic host environment for workflow tests."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture(scope="session")
def installed_provider_bin(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Return a directory holding stub provider executables discoverable on PATH."""

    directory = tmp_path_factory.mktemp("installed-providers")
    for provider in ("codex", "claude"):
        executable = directory / provider
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o755)
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


@pytest.fixture
def tmp_path(tmp_path: Path) -> Iterator[Path]:
    """Release this test's checkout while leaving concurrent sessions under pytest's lock."""
    try:
        yield tmp_path
    finally:
        if tmp_path.exists():
            shutil.rmtree(tmp_path)


@pytest.fixture(autouse=True)
def isolated_agent_host(monkeypatch: pytest.MonkeyPatch, installed_provider_bin: Path, tmp_path: Path) -> None:
    """Hide the surrounding agent host and make both providers resolvable on PATH."""

    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.delenv("CODEX_THREAD_ID", raising=False)
    for task in ("BRIEF", "IMPLEMENTATION", "ALIGNMENT", "TESTING", "ARCHITECTURE", "DESIGN"):
        monkeypatch.delenv(f"AGENT_FLOW_CODEX_{task}_REVIEW", raising=False)
    monkeypatch.setenv(
        "PATH", f"{installed_provider_bin}{os.pathsep}{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"
    )
    monkeypatch.setenv("AGENT_FLOW_HOME", str(tmp_path / "personal-work"))
    monkeypatch.setenv("AGENT_FLOW_STATE_HOME", str(tmp_path / "personal-state"))
    monkeypatch.setenv("AGENT_FLOW_USER_CONFIG", str(tmp_path / "user-settings.toml"))
    monkeypatch.setenv("AGENT_FLOW_REPOS_CONFIG", str(tmp_path / "repos.toml"))
    monkeypatch.delenv("AGENT_FLOW_WORKSPACE_ROOT", raising=False)


@pytest.fixture
def isolated_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Run real Git against this test's checkout and private configuration."""
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    with TemporaryDirectory(dir=tmp_path.parent) as directory:
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(Path(directory) / "gitconfig"))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        monkeypatch.setenv("GIT_ATTR_NOSYSTEM", "1")
        monkeypatch.setenv("XDG_CONFIG_HOME", directory)
        yield
