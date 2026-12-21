"""Shared monorepo setup for disposable test projects."""

from __future__ import annotations

from pathlib import Path

import tomlkit
from fakes import LocalProject


def monorepo(tmp_path: Path, mode: str, *, documents: bool = False) -> tuple[LocalProject, Path]:
    world = LocalProject(tmp_path)
    for directory in ("Sources", "Tests", "server", "cli", "protocol"):
        (world.source / directory).mkdir()
    for path in ("Sources/SDK.swift", "server/worker.ts", "cli/main.py", "protocol/event.json"):
        (world.source / path).write_text("original\n")
    world.run("init", "--mode", mode, "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    data = tomlkit.parse(config.read_text())
    if "surfaces" in data:
        del data["surfaces"]
    data["components"] = {
        "sdk": {"path": ".", "flavor": "swift-lib"},
        "server": {"path": "server", "flavor": "typescript-backend"},
        "cli": {"path": "cli", "flavor": "python-cli"},
    }
    if documents:
        (world.source / "SHARED.md").write_text("# Shared rules\n\nPreserve compatibility.\n")
        data["canonical_docs"] = {"architecture": {"paths": ["SHARED.md"]}}
        for identifier in ("sdk", "server", "cli"):
            path = f"{identifier}-TESTING.md"
            (world.source / path).write_text("# Scenarios\n\nVerify public behavior with controlled dependencies.\n")
            data["components"][identifier]["canonical_docs"] = {"architecture": {"paths": [path]}}
            data["components"][identifier]["test_review"] = {"checklist_path": path, "checklist_section": "Scenarios"}
    config.write_text(tomlkit.dumps(data))
    return world, config
