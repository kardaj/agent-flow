"""Exercise document commands via the installed entry point and fake provider."""

import json
import os
from pathlib import Path

import pytest
from fakes import StructuredReviewProvider, WorkflowWorkspace
from prompt_checks import PromptProbe, objects

from agent_flow.models import ProjectPaths

INDEX = "docs/transitions/README.md"
COMMAND = ("document", "transitions")
PASS = {"checks": "Checked deployment constraints against guide.md", "findings": []}
CASE = {"name": "Move data", "sources": ["guide.md"], "rationale": "Dual writes before cutover"}
ASSESSMENT = {
    "basis": "unknown",
    "dependency": "Unconfirmed",
    "gaps": [],
    "status": "uncertain",
    "evidence": "No cutover evidence",
    "outstanding": ["Verify deployment"],
    "durable": [],
}


@pytest.mark.parametrize(
    "lens", ["inventory", "architecture", "investigate", "writer", "transition", "preservation", "adjudicate"]
)
def test_each_transition_lens_receives_materiality_rules_once(lens):
    policy = "partials/transition-materiality.md.j2"
    purpose = "partials/document-purpose.md.j2"
    migration = "partials/transition-migration.md.j2"
    probe = PromptProbe(policy, purpose, migration)
    context = {
        "lens": lens,
        "request": None,
        "registered": [],
        "paths": ProjectPaths.from_root(Path("/project")),
        "agent_cli": "agent-flow agent",
        "candidate": CASE,
        "cases": [CASE],
        "inventory": [CASE],
        "prior": [],
        "feedback": {},
        "disputes": [],
    }
    prompt = probe("prompts/transitions.md.j2", context)
    probe.assert_blocks(prompt, policy, purpose, migration)


@pytest.fixture
def project(tmp_path: Path):
    world = WorkflowWorkspace(tmp_path)
    provider = StructuredReviewProvider(tmp_path / "provider")
    provider.complete(PASS)
    world.env["PATH"] = f"{provider.directory}{os.pathsep}{world.env['PATH']}"
    (world.source / INDEX).parent.mkdir(parents=True)
    world.set_files(INDEX)
    provider.complete_lens("inventory", {"search": "Read guides and code", "candidates": []})
    provider.complete_lens("architecture", {"search": "Checked boundaries and exceptions", "candidates": []})
    provider.complete_lens("writer", {"summary": "Index updated", "disputes": [], "decisions": []})
    provider.change_during_lens("writer", world.source / INDEX, "# Active transitions\n\nNo active transitions.\n")
    for lens in ("transition", "preservation"):
        provider.complete_lens(lens, PASS)
    return world, provider


@pytest.mark.parametrize("mode", ["stealth", "embedded"])
def test_empty_index_and_storage(project, mode):
    world, provider = project
    world.run("init", "--mode", mode, "--no-agent")
    provider.await_lenses("transition", "preservation")
    result = world.run(*COMMAND, "Keep existing runbooks")
    assert "Transition index ready" in result.stdout
    writer = (provider.directory / "prompt-writer").read_text()
    assert "Keep existing runbooks" in writer
    assert "use the [transition index](docs/transitions/README.md) to read the relevant plan" in writer
    assert "[Maintaining transitions](docs/transitions/README.md#maintaining-transitions)" in writer
    assert "update the plan and index in the same change" in writer
    assert "Remove only registrations for pages you retire" in writer
    assert ("configure --scope branch --remove" in writer) == (mode == "stealth")
    assert "workspace-write" in (provider.directory / "args-writer").read_text()
    for lens in ("inventory", "architecture", "transition", "preservation"):
        assert "read-only" in (provider.directory / f"args-{lens}").read_text()
    base = world.state if mode == "stealth" else world.source
    (record,) = base.rglob("transition-reviews/*.json")
    assert json.loads(record.read_text())["state"] == "ready"
    if mode == "stealth":
        assert not (world.source / "changes").exists()


@pytest.mark.parametrize("overlap", [False, True])
def test_architecture_slices_reach_writer_and_readers_once(project, overlap):
    world, provider = project
    world.init()
    structural = dict(CASE, sources=["architecture.md"], rationale="Temporary adapter across slices")
    provider.complete_lens("architecture", {"search": "Checked boundaries", "candidates": [structural]})
    if overlap:
        provider.complete_lens("inventory", {"search": "Checked deployments", "candidates": [CASE]})
    provider.complete_lens(
        "investigate",
        dict(
            ASSESSMENT,
            status="active",
            basis="committed",
            dependency="Adapter required until callers migrate",
            outstanding=["Remove old adapter after final caller"],
        ),
    )
    provider.complete_lens(
        "writer",
        {
            "summary": "Recorded migration",
            "disputes": [],
            "decisions": [
                {"name": "Move data", "destination": "docs/transitions/move.md", "reason": "Adapter still used"}
            ],
        },
    )
    folder = world.source / "docs/transitions"
    (folder / "move.md").write_text("# Move data")
    world.set_files(INDEX, "docs/transitions/move.md")
    provider.change_during_lens("writer", world.source / INDEX, "# Transitions\n[Move data](move.md)\n")
    world.run(*COMMAND, "Preserve client docs")
    assert provider.lens_launches("architecture") == 1
    assert provider.lens_launches("investigate") == 1
    assert "Preserve client docs" in (provider.directory / "prompt-architecture").read_text()
    policy = PromptProbe()("partials/transition-materiality.md.j2", {})
    for lens in ("investigate", "writer", "transition", "preservation"):
        prompt = (provider.directory / f"prompt-{lens}").read_text()
        assert "architecture.md" in prompt
        assert policy and prompt.count(policy) == 1
        if overlap:
            assert "Dual writes before cutover" in prompt
        if lens != "investigate":
            assert "Remove old adapter after final caller" in prompt


@pytest.mark.parametrize("old_name", ["docs/plans.md", "docs/transitions.md"])
def test_former_index_is_not_treated_as_a_completed_transition_index(project, old_name):
    world, provider = project
    world.init()
    old_index = world.source / old_name
    old_index.write_text("# Active transition plans\n")
    world.set_files(old_name)
    provider.change_during_lens("writer", old_index, old_index.read_text())
    result = world.run(*COMMAND, ok=False)
    assert "repairs exhausted" in result.stderr
    assert "Missing or empty docs/transitions/README.md" in (provider.directory / "prompt-writer").read_text()
    migration = PromptProbe()("partials/transition-migration.md.j2", {}).strip()
    for lens in ("inventory", "writer"):
        assert migration in (provider.directory / f"prompt-{lens}").read_text()


def test_satisfactory_index_is_reviewed_without_writing(project):
    world, provider = project
    world.init()
    index = world.source / INDEX
    index.write_text("# Transitions\n\nNo current transitions.\n")
    provider.complete_lens("inventory", {"search": "Read guide", "candidates": [CASE]})
    provider.complete_lens("investigate", dict(ASSESSMENT, status="active", basis="proposal"))
    result = world.run(*COMMAND)
    assert "No documentation edits needed" in result.stdout
    assert provider.lens_launches("writer") == 0
    assert index.read_text() == "# Transitions\n\nNo current transitions.\n"
    for lens in ("transition", "preservation"):
        assert provider.lens_launches(lens) == 1
    (record,) = world.state.rglob("transition-reviews/*.json")
    run = json.loads(record.read_text())
    assert run["state"] == "ready"
    assert run["cases"][0]["status"] == "uncertain"


@pytest.mark.parametrize("source", ["investigation", "reader"])
def test_only_concrete_defects_reopen_existing_index(project, source):
    world, provider = project
    world.init()
    (world.source / INDEX).write_text("# Transitions\n")
    defect = "Missing prerequisite in guide.md"
    provider.complete_lens("inventory", {"search": "Read guide", "candidates": [CASE]})
    provider.complete_lens("investigate", dict(ASSESSMENT, gaps=[defect] if source == "investigation" else []))
    if source == "reader":
        provider.complete_lens(
            "transition",
            dict(PASS, findings=[{"anchors": [], "passage": "guide", "evidence": defect, "fix": "Restore gate"}]),
            PASS,
        )
    provider.complete_lens(
        "writer",
        {
            "summary": "Restored prerequisite",
            "disputes": [],
            "decisions": [{"name": "Move data", "destination": "guide.md", "reason": "Prerequisite"}],
        },
    )
    world.run(*COMMAND)
    assert provider.lens_launches("writer") == 1
    assert defect in (provider.directory / "prompt-writer").read_text()
    assert provider.lens_launches("transition") >= 2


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


def test_review_uses_current_registrations_after_writer_retires_a_mapping(project):
    world, provider = project
    world.run("init", "--mode", "embedded", "--no-agent")
    config = world.source / "agent-flow.config"
    original = config.read_text()
    guide = "docs/old-guide.md"
    (world.source / guide).write_text("# Former rollout")
    config.write_text(original + f'\n[documentation]\n"{guide}" = {{ role = "plan" }}\n')
    world.set_files(INDEX, guide, "agent-flow.config")
    (world.source / INDEX).write_text("# Transitions\n")
    provider.complete_lens(
        "preservation",
        {
            "checks": "Checked rollout",
            "findings": [{"anchors": [], "passage": "rollout", "evidence": "Obsolete", "fix": "Retire mapping"}],
        },
        PASS,
    )
    provider.change_during_lens("writer", config, original)
    world.run(*COMMAND)
    assert guide in (provider.directory / "prompt-writer").read_text()
    assert guide not in (provider.directory / "prompt-preservation").read_text()


def test_repair_followed_by_blind_confirmation(project):
    world, provider = project
    world.init()
    provider.complete_lens("inventory", {"search": "Read guide", "candidates": [CASE]})
    provider.complete_lens("investigate", dict(ASSESSMENT, durable=["guide.md requires approval before a cutover"]))
    provider.complete_lens(
        "writer",
        {
            "summary": "Preserved guide",
            "disputes": [],
            "decisions": [{"name": "Move data", "destination": "guide.md", "reason": "Pending"}],
        },
    )
    finding = {"anchors": [], "passage": "guide", "evidence": "No rollout record", "fix": "Keep dual writes"}
    second = {"anchors": [], "passage": "index", "evidence": "Missing link", "fix": "Link the guide"}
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
            "disputes": [],
            "decisions": [{"name": "Move data", "destination": "guide.md", "reason": "Pending"}],
        },
    )
    world.run(*COMMAND)
    prompt = (provider.directory / "prompt-writer").read_text()
    assert any(row.get("name") == CASE["name"] and row.get("status") == "uncertain" for row in objects(prompt))
    assert "Verify deployment" in prompt
    assert "Verify deployment" in (provider.directory / "prompt-preservation").read_text()


def test_orphan_plan_blocks_readiness_and_bounds_repairs(project):
    world, provider = project
    world.init()
    folder = world.source / "docs/transitions"
    (folder / "move.md").write_text("# Move")
    assert "repairs exhausted" in world.run(*COMMAND, ok=False).stderr
    assert provider.lens_launches("transition") == 0
    assert provider.lens_launches("writer") == 4
    assert "Link docs/transitions/move.md" in (provider.directory / "prompt-writer").read_text()


@pytest.mark.parametrize("valid", [True, False])
def test_anchor_dispute_uses_the_actual_link_and_heading(project, valid):
    world, provider = project
    world.init()
    target = "../behaviors/data.md#export-dates-and-write-mode"
    source = "docs/transitions/datastore.md"
    (world.source / "docs/behaviors").mkdir()
    (world.source / INDEX).write_text("[Plan](datastore.md)")
    (world.source / source).write_text(f"[Export]({target})")
    (world.source / "docs/behaviors/data.md").write_text("### Export dates and write mode" if valid else "### Other")
    world.set_files(INDEX, source, "docs/behaviors/data.md")
    provider.change_during_lens("writer", world.source / INDEX, "[Plan](datastore.md)")
    finding = {
        "passage": "datastore.md:1",
        "evidence": "Heading missing",
        "fix": "Fix anchor",
        "anchors": [{"source": source, "line": 1, "target": target}],
    }
    for lens in ("transition", "preservation"):
        provider.complete_lens(lens, dict(PASS, findings=[finding]))
    world.run(*COMMAND, ok=valid)
    (record,) = world.state.rglob("transition-reviews/*.json")
    run = json.loads(record.read_text())
    assert (run["state"] == "ready") == valid
    assert provider.lens_launches("writer") == (0 if valid else 4)
    assert provider.lens_launches("adjudicate") == 0
    if valid:
        assert run["initial_review"]["blind"]["transition"]["verified_links"][0]["target"] == target


@pytest.mark.parametrize("verdict", ["dismiss", "uphold", "uncertain", "missing"])
def test_disputed_findings_require_independent_evidence(project, verdict):
    world, provider = project
    world.init()
    (world.source / INDEX).write_text("# Transitions")
    finding = {"passage": "guide", "evidence": "No rollback gate", "fix": "Describe stop condition", "anchors": []}
    provider.complete_lens("transition", dict(PASS, findings=[finding]), PASS)
    draft = {"summary": "Checked guide", "decisions": [], "disputes": []}
    dispute = {"id": "transition-1", "evidence": "guide.md section Stop already specifies a gate"}
    provider.complete_lens("writer", dict(draft, disputes=[dispute]), draft)
    ruling = {"id": "transition-1", "verdict": verdict, "evidence": "Checked Stop against deployment code"}
    provider.complete_lens("adjudicate", {"rulings": [] if verdict == "missing" else [ruling]})
    result = world.run(*COMMAND, ok=verdict != "missing")
    assert provider.lens_launches("adjudicate") == 1
    assert "read-only" in (provider.directory / "args-adjudicate").read_text()
    assert dispute["evidence"] in (provider.directory / "prompt-adjudicate").read_text()
    if verdict == "missing":
        assert "ruling" in result.stderr
        return
    assert provider.lens_launches("writer") == (1 if verdict == "dismiss" else 2)
    assert provider.lens_launches("transition") >= 2
    assert dispute["evidence"] not in (provider.directory / "prompt-transition").read_text()
    if verdict != "dismiss":
        assert ruling["evidence"] in (provider.directory / "prompt-writer").read_text()


def test_document_group_and_compatibility_alias(project):
    world, _ = project
    help_text = world.run("document", "--help").stdout
    assert "transitions" in help_text
    assert "plans" not in help_text
    old = world.run("behaviors", "--help").stdout
    new = world.run("document", "behaviors", "--help").stdout
    assert "--resume" in new
    assert new.replace("document behaviors", "behaviors") == old
