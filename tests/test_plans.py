"""Exercise document commands via the installed entry point and fake provider."""

import json
import os
from pathlib import Path

import pytest
from fakes import StructuredReviewProvider, WorkflowWorkspace

INDEX = "docs/plans.md"
COMMAND = ("document", "plans")
PASS = {"checks": "Checked deployment constraints against guide.md", "findings": []}
CASE = {"name": "Move data", "sources": ["guide.md"], "rationale": "Dual writes before cutover"}
ASSESSMENT = {
    "status": "uncertain",
    "evidence": "No cutover evidence",
    "outstanding": ["Verify deployment"],
    "durable": [],
}


@pytest.fixture
def project(tmp_path: Path):
    world = WorkflowWorkspace(tmp_path)
    provider = StructuredReviewProvider(tmp_path / "provider")
    provider.complete(PASS)
    world.env["PATH"] = f"{provider.directory}{os.pathsep}{world.env['PATH']}"
    (world.source / "docs").mkdir()
    world.set_files(INDEX)
    provider.complete_lens("inventory", {"search": "Read guides and code", "candidates": []})
    provider.complete_lens("writer", {"summary": "Index updated", "decisions": []})
    provider.change_during_lens("writer", world.source / INDEX, "# Active plans\n\nNo active plans.\n")
    for lens in ("transition", "preservation"):
        provider.complete_lens(lens, PASS)
    return world, provider


@pytest.mark.parametrize("mode", ["stealth", "embedded"])
def test_empty_index_and_storage(project, mode):
    world, provider = project
    world.run("init", "--mode", mode, "--no-agent")
    provider.await_lenses("transition", "preservation")
    result = world.run(*COMMAND, "Keep existing runbooks")
    assert "Plan index ready" in result.stdout
    assert "Keep existing runbooks" in (provider.directory / "prompt-writer").read_text()
    assert "workspace-write" in (provider.directory / "args-writer").read_text()
    for lens in ("inventory", "transition", "preservation"):
        assert "read-only" in (provider.directory / f"args-{lens}").read_text()
    base = world.state if mode == "stealth" else world.source
    (record,) = base.rglob("plan-reviews/*.json")
    assert json.loads(record.read_text())["state"] == "ready"
    if mode == "stealth":
        assert not (world.source / "changes").exists()


def test_registered_entry_point_is_visible_before_first_write(project):
    world, provider = project
    world.run("init", "--mode", "embedded", "--no-agent")
    (world.source / "docs/old-guide.md").write_text("# Former rollout")
    with (world.source / "agent-flow.config").open("a") as config:
        config.write('\n[canonical_docs.rollout]\npaths = ["docs/old-guide.md"]\n')
    world.set_files(INDEX, "docs/old-guide.md", "agent-flow.config")
    world.run(*COMMAND)
    assert provider.lens_launches("writer") == 1
    for lens in ("writer", "transition", "preservation"):
        assert "docs/old-guide.md" in (provider.directory / f"prompt-{lens}").read_text()


def test_repair_followed_by_blind_confirmation(project):
    world, provider = project
    world.init()
    provider.complete_lens("inventory", {"search": "Read guide", "candidates": [CASE]})
    provider.complete_lens("investigate", dict(ASSESSMENT, durable=["guide.md requires approval before a cutover"]))
    provider.complete_lens(
        "writer",
        {
            "summary": "Preserved guide",
            "decisions": [{"name": "Move data", "destination": "guide.md", "reason": "Pending"}],
        },
    )
    finding = {"passage": "guide", "evidence": "No rollout record", "fix": "Keep dual writes"}
    second = {"passage": "index", "evidence": "Missing link", "fix": "Link the guide"}
    provider.complete_lens("preservation", dict(PASS, findings=[finding]), dict(PASS, findings=[second]), PASS)
    world.run(*COMMAND)
    assert provider.lens_launches("writer") == 3
    assert provider.lens_launches("preservation") == 4
    assert "Link the guide" in (provider.directory / "prompt-writer").read_text()
    assert "guide.md requires approval" in (provider.directory / "prompt-preservation").read_text()
    assert "Keep dual writes" in (provider.directory / "prompt-writer").read_text()
    assert "Keep dual writes" not in (provider.directory / "prompt-preservation").read_text()


def test_contradictory_retirement_is_preserved_for_review(project):
    world, provider = project
    world.init()
    provider.complete_lens("inventory", {"search": "Read guide", "candidates": [CASE]})
    provider.complete_lens("investigate", dict(ASSESSMENT, status="completed"))
    provider.complete_lens(
        "writer",
        {
            "summary": "Retained guide",
            "decisions": [{"name": "Move data", "destination": "guide.md", "reason": "Pending"}],
        },
    )
    world.run(*COMMAND)
    prompt = (provider.directory / "prompt-writer").read_text()
    assert '"status": "uncertain"' in prompt
    assert "Verify deployment" in prompt
    assert "Verify deployment" in (provider.directory / "prompt-preservation").read_text()


def test_orphan_plan_blocks_readiness_and_bounds_repairs(project):
    world, provider = project
    world.init()
    folder = world.source / "docs/plans"
    folder.mkdir()
    (folder / "move.md").write_text("# Move")
    assert "repairs exhausted" in world.run(*COMMAND, ok=False).stderr
    assert provider.lens_launches("transition") == 0
    assert provider.lens_launches("writer") == 4
    assert "Link docs/plans/move.md" in (provider.directory / "prompt-writer").read_text()


def test_document_group_and_compatibility_alias(project):
    world, _ = project
    old = world.run("behaviors", "--help").stdout
    new = world.run("document", "behaviors", "--help").stdout
    assert "--resume" in new
    assert new.replace("document behaviors", "behaviors") == old
