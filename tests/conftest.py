"""Deterministic host environment for workflow tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def installed_provider_bin(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a directory holding stub provider executables discoverable on PATH."""

    directory = tmp_path_factory.mktemp("installed-providers")
    for provider in ("codex", "claude"):
        executable = directory / provider
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o755)
    return directory


@pytest.fixture(autouse=True)
def isolated_agent_host(monkeypatch: pytest.MonkeyPatch, installed_provider_bin: Path) -> None:
    """Hide the surrounding agent host and make both providers resolvable on PATH."""

    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.setenv("PATH", f"{installed_provider_bin}{os.pathsep}{os.environ['PATH']}")
