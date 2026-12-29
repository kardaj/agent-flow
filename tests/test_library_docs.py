"""Exercise both library workflows through the installed command."""

import json
import os
from pathlib import Path

from fakes import StructuredReviewProvider, WorkflowWorkspace

GUIDES = "integration-guidelines"
TASK = {"task": "How do I schedule a job?", "origin": "downstream", "evidence": "scheduler/internal.py:21"}
ANSWER = {"number": 1, "answer": "Use schedule() per jobs.md"}
PASS = {"checks": "Compared schedule with tests", "findings": []}
GAP = {"passage": "jobs.md", "evidence": "Missing timeout", "fix": "Explain retry limits"}
DECISION = {
    "verdict": "gap",
    "guide": "jobs.md omits retry limits",
    "source": "jobs.py schedule",
    "reason": "The caller needs the retry limit",
}


def project(tmp_path, topic=GUIDES, mode="embedded"):
    world = WorkflowWorkspace(tmp_path)
    provider = StructuredReviewProvider(tmp_path / "provider")
    provider.complete(PASS)
    world.env["PATH"] = f"{provider.directory}{os.pathsep}{world.env['PATH']}"
    folder = world.source / "docs" / topic
    folder.mkdir(parents=True)
    (folder / "jobs.md").write_text("# Public job instructions\n")
    world.set_files(f"docs/{topic}/README.md", f"docs/{topic}/jobs.md")
    world.run("init", "--mode", mode, "--no-agent")
    inventory = (
        {"scenarios": [TASK]}
        if topic == GUIDES
        else {"features": [{"contract": "Schedules jobs", "evidence": "jobs.py"}]}
    )
    provider.complete_lens("discovery", {"search": "Read package", **inventory})
    provider.complete_lens("writer", {"summary": "Added job guide"})
    provider.complete_lens("consolidate", {"summary": "Removed repeated setup"})
    provider.change_during_lens("writer", folder / "README.md", "# Tasks\n\n[Schedule](jobs.md)\n")
    provider.complete_lens("consumer", {"answers": [ANSWER], "findings": []})
    provider.complete_lens("accuracy", PASS)
    return world, provider, folder


def test_feature_reference_rechecks_existing_before_writing(tmp_path):
    world, provider, folder = project(tmp_path, "features")
    command = ("document", "features", "Cover scheduling")
    world.run(*command)
    assert "Cover scheduling" in (provider.directory / "prompt-writer").read_text()
    assert "workspace-write" in (provider.directory / "args-writer").read_text()
    assert "jobs.py" in (provider.directory / "prompt-accuracy").read_text()
    assert "No documentation edits needed" in world.run(*command).stdout
    assert provider.lens_launches("writer") == 1
    assert provider.lens_launches("consumer") == 0
    assert provider.lens_launches("consolidate") == 0
    assert (folder / "README.md").is_file()


def test_blind_consumer_and_repair_in_stealth(tmp_path):
    world, provider, folder = project(tmp_path, mode="stealth")
    provider.complete_lens("consumer", {"answers": [ANSWER], "findings": [GAP]}, {"answers": [ANSWER], "findings": []})
    provider.complete_lens("accuracy", dict(PASS, decisions={"finding_1": DECISION}), PASS)
    (world.source / "docs" / "features").mkdir()
    (world.source / "docs" / "features" / "README.md").write_text("Private details")
    other = tmp_path / "caller"
    other.mkdir()
    world.run("document", GUIDES, "Private request", "--consumer", str(other), "--consumer", str(tmp_path / "provider"))
    p = provider.directory
    discovery = (p / "prompt-discovery").read_text()
    assert str(other.resolve()) in discovery and str(p.resolve()) in discovery
    assert "read-only" in (p / "args-discovery").read_text()
    blind = (p / "prompt-consumer").read_text()
    assert TASK["task"] in blind and "Public job instructions" in blind
    for private in [TASK["evidence"], "Private request", "Private details", GAP["fix"], str(other), "Added job guide"]:
        assert private not in blind
    cwd = Path((p / "cwd-consumer").read_text().strip())
    assert cwd != world.source and not cwd.exists()
    assert "read-only" in (p / "args-consumer").read_text()
    assert GAP["fix"] in (p / "prompt-consolidate").read_text()
    assert ANSWER["answer"] in (p / "prompt-accuracy").read_text()
    assert provider.lens_launches("consumer") == provider.lens_launches("accuracy") == 2
    (record,) = world.state.rglob("library-reviews/*.json")
    assert json.loads(record.read_text())["state"] == "ready"
    assert not (world.source / "changes").exists()


def test_documented_limit_does_not_trigger_another_rewrite(tmp_path):
    world, provider, folder = project(tmp_path)
    (folder / "README.md").write_text("[Schedule](jobs.md)\n")
    (folder / "jobs.md").write_text("No minimum version is declared. Verify the resolved build.\n")
    finding = dict(GAP, evidence="No version range", fix="Publish a compatibility matrix")
    provider.complete_lens("consumer", {"answers": [ANSWER], "findings": [finding]})
    decision = dict(
        DECISION,
        verdict="documented_limit",
        guide="jobs.md explains how to verify the build",
        source="pyproject.toml unpinned dependency",
        reason="No minimum release is declared",
    )
    provider.complete_lens("accuracy", dict(PASS, decisions={"finding_1": decision}))
    world.run("document", GUIDES)
    assert finding["fix"] in (provider.directory / "prompt-accuracy").read_text()
    assert not provider.lens_launches("writer")
    (record,) = world.source.rglob("library-reviews/*.json")
    assert json.loads(record.read_text())["rounds"][0]["accuracy"]["decisions"] == {"finding_1": decision}


def test_missing_consumer_decision_blocks_success(tmp_path):
    world, provider, _ = project(tmp_path)
    provider.complete_lens("consumer", {"answers": [ANSWER], "findings": [GAP]})
    provider.complete_lens("accuracy", dict(PASS, decisions={"finding_15": DECISION}))
    result = world.run("document", GUIDES, ok=False)
    assert "report.decisions" in result.stderr


def test_decisions_match_findings_even_when_returned_in_reverse_order(tmp_path):
    world, provider, _ = project(tmp_path)
    limit = dict(GAP, fix="Guarantee a minimum version")
    provider.complete_lens(
        "consumer", {"answers": [ANSWER], "findings": [limit, GAP]}, {"answers": [ANSWER], "findings": []}
    )
    provider.complete_lens(
        "accuracy",
        dict(
            PASS,
            decisions={
                "finding_2": DECISION,
                "finding_1": dict(DECISION, verdict="documented_limit", reason="No minimum release is declared"),
            },
        ),
        PASS,
    )
    world.run("document", GUIDES)
    prompt = (provider.directory / "prompt-consolidate").read_text()
    assert GAP["fix"] in prompt and limit["fix"] not in prompt


def test_consolidation_has_fresh_reviews_and_repairs_without_restarting(tmp_path):
    world, provider, folder = project(tmp_path)
    page = folder / "jobs.md"
    page.write_text("# Jobs\n\nDuplicate setup\n")
    provider.change_during_lens("consolidate", page, "# Short guide\n")
    answer = {"answers": [ANSWER], "findings": []}
    provider.complete_lens("consumer", answer, answer, answer)
    provider.complete_lens("accuracy", PASS, dict(PASS, findings=[GAP]), PASS)
    world.run("document", GUIDES)
    (record,) = world.source.rglob("library-reviews/*.json")
    rounds = json.loads(record.read_text())["rounds"]
    assert [r["phase"] for r in rounds] == ["draft", "final", "final"]
    assert [r["lines"][f"docs/{GUIDES}/jobs.md"] for r in rounds] == [3, 1, 1]
    assert len({r["consumer"]["session"] for r in rounds}) == 3
    assert len({r["accuracy"]["session"] for r in rounds}) == 3
    assert "workspace-write" in (provider.directory / "args-consolidate").read_text()
    assert TASK["task"] in (provider.directory / "prompt-consolidate").read_text()
    blind = (provider.directory / "prompt-consumer").read_text()
    assert "# Short guide" in blind and "Duplicate setup" not in blind and "Removed repeated setup" not in blind
    assert GAP["fix"] in (provider.directory / "prompt-writer").read_text()
    assert "No documentation edits needed" in world.run("document", GUIDES).stdout
    assert provider.lens_launches("consolidate") == 1
    assert provider.lens_launches("writer") == 2


def test_consolidation_cannot_pass_with_broken_navigation(tmp_path):
    world, provider, folder = project(tmp_path)
    provider.change_during_lens("consolidate", folder / "README.md", "# No links\n")
    world.run("document", GUIDES)
    assert "Link docs/integration-guidelines/jobs.md" in (provider.directory / "prompt-writer").read_text()
    assert provider.lens_launches("consumer") == 2
    assert provider.lens_launches("consolidate") == 1


def test_fallback_requires_every_answer(tmp_path):
    world, provider, _ = project(tmp_path)
    provider.complete_lens("discovery", {"search": "Only examples", "scenarios": [dict(TASK, origin="library")]})
    provider.complete_lens("consumer", {"answers": [], "findings": []})
    result = world.run("document", GUIDES, ok=False)
    assert "No downstream calls found" in result.stdout
    assert "one consumer answer per scenario" in result.stderr
    (record,) = world.source.rglob("library-reviews/*.json")
    assert json.loads(record.read_text())["state"] == "incomplete"


def test_repeated_accuracy_findings_block_success(tmp_path):
    world, provider, _ = project(tmp_path)
    # Draft, consolidated guides and three failed repairs.
    provider.complete_lens("consumer", *[{"answers": [ANSWER], "findings": []}] * 5)
    provider.complete_lens("accuracy", *[dict(PASS, findings=[GAP])] * 5)
    result = world.run("document", GUIDES, ok=False)
    assert "repairs exhausted" in result.stderr
    assert GAP["fix"] in (provider.directory / "prompt-consolidate").read_text()
    assert provider.lens_launches("consolidate") == 1
    assert provider.lens_launches("writer") == 4
    assert GAP["fix"] in (provider.directory / "prompt-writer").read_text()


def test_unlinked_topic_blocks_review(tmp_path):
    world, provider, folder = project(tmp_path, "features")
    provider.change_during_lens("writer", folder / "README.md", "# Features\n")
    world.run("document", "features", ok=False)
    assert "Link docs/features/jobs.md" in (provider.directory / "prompt-writer").read_text()
    assert not provider.lens_launches("accuracy")
