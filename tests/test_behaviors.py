"""Exercise the behavior reference loop through the installed CLI."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fakes import StructuredReviewProvider, WorkflowWorkspace

REVIEW = ("agent", "review", "behaviors")
INDEX = "docs/behaviors.md"
TOPIC = "docs/behaviors/workflow.md"
FINDING = {
    "id": "B01",
    "situation": "A reader starts a job.",
    "prediction": "The result may be immediate.",
    "consequence": "The reader may expect work to have committed.",
    "evidence": "The workflow begins at submission.",
    "fix": "Say when the work commits.",
}


@pytest.fixture
def author_project(tmp_path: Path) -> tuple[WorkflowWorkspace, StructuredReviewProvider]:
    world = WorkflowWorkspace(tmp_path)
    provider = StructuredReviewProvider(tmp_path / "behavior-provider")
    world.env["PATH"] = f"{provider.directory}{os.pathsep}{world.env['PATH']}"
    return world, provider


@pytest.fixture
def setup_review(tmp_path: Path, author_project) -> tuple[WorkflowWorkspace, StructuredReviewProvider, Path]:
    world, provider = author_project
    (world.source / TOPIC).parent.mkdir(parents=True)
    (world.source / INDEX).write_text("# Behavior reference\n")
    (world.source / TOPIC).write_bytes(b"# Workflow\r\nFrozen topic text.\r\n")
    author = tmp_path / "author.md"
    author.write_text("# Source check: VERIFIED\n\n## Source coverage\n\nPrivate source evidence.\n")
    return world, provider, author


def report(*, revise: bool = False, follow_up: bool = False) -> dict[str, Any]:
    return {
        "verdict": "REVISE" if revise else "PASS",
        "coverage": [
            {"path": path, "question": "When does the job complete?", "assessment": "Read the workflow."}
            for path in (INDEX, TOPIC)
        ],
        "reader_priorities": "The main workflow.",
        "repetition": "No material repetition.",
        "findings": [FINDING] if revise else [],
        "recheck": [{"id": "B01", "status": "resolved", "reason": "The draft explains the commit."}]
        if follow_up
        else [],
    }


def review_input(provider: StructuredReviewProvider) -> dict[str, Any]:
    return json.loads(provider.prompt.read_text().rpartition("\n\n")[2])


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_behavior_author_and_independent_review_loop(setup_review, mode: str) -> None:
    world, provider, author = setup_review
    world.run("init", "--mode", mode, "--no-agent")
    result = world.run("agent", "behaviors", "Explain checkpoints")
    assert "Explain checkpoints" in result.stdout
    assert "in place at `docs/behaviors.md`" in result.stdout
    assert "## Maintaining this reference" in result.stdout
    assert "[Maintaining this reference](docs/behaviors.md#maintaining-this-reference)" in result.stdout
    pre_review = result.stdout.split("Before each initial or follow-up review,")[1].split("## Independent review loop")[
        0
    ]
    assert " validate docs`" in pre_review
    assert world.json(*REVIEW, "--status")["state"] == "unreviewed"
    assert not provider.calls.exists()
    provider.complete(
        report(revise=True), report(follow_up=True), report(revise=True), report(follow_up=True), report()
    )

    first = world.json(*REVIEW, "--author-report", str(author))
    assert first["state"] == "revise"
    assert review_input(provider) == {
        "documents": {INDEX: "# Behavior reference\n", TOPIC: "# Workflow\r\nFrozen topic text.\r\n"}
    }
    review_workdir = Path(provider.cwd.read_text().strip())
    assert not review_workdir.exists()
    assert not review_workdir.is_relative_to(world.source)
    args = provider.args.read_text().splitlines()
    assert args[args.index("--model") + 1] == "gpt-6-luna"
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert 'model_reasoning_effort="xhigh"' in args
    assert not Path(args[args.index("--output-schema") + 1]).exists()

    (world.source / TOPIC).write_text("# Workflow\nThe job commits before it completes.\n")
    author.write_text(
        "# Source check: VERIFIED\n\n## Reader-facing response\n\nB01: Commit clarified.\n\n"
        "## Source coverage\n\nPrivate source evidence.\n"
    )
    follow_up = world.json(*REVIEW, "--follow-up", first["id"], "--author-report", str(author))
    assert follow_up["state"] == "needs_blind_review"
    assert review_input(provider)["follow_up"] == {
        "previous_review": report(revise=True),
        "author_response": "B01: Commit clarified.",
    }
    assert "Private source evidence" not in provider.prompt.read_text()

    blind = world.json(*REVIEW, "--blind-after", follow_up["id"])
    assert blind["state"] == "revise"
    assert blind["fingerprint"] == follow_up["fingerprint"] != first["fingerprint"]
    assert set(review_input(provider)) == {"documents"}
    assert "Private source evidence" not in provider.prompt.read_text()
    assert not Path(provider.cwd.read_text().strip()).exists()

    (world.source / TOPIC).write_text("# Workflow\nThe job commits before it completes. Failed work can retry.\n")
    follow_up = world.json(*REVIEW, "--follow-up", blind["id"], "--author-report", str(author))
    assert follow_up["state"] == "needs_blind_review"
    final = world.json(*REVIEW, "--blind-after", follow_up["id"])
    assert final["state"] == "ready"
    assert final["fingerprint"] == follow_up["fingerprint"] != blind["fingerprint"]
    assert world.json(*REVIEW, "--status") == final
    record_path = Path(final["record_path"])
    assert record_path.is_relative_to(world.source) is (mode == "embedded")
    assert "Frozen topic text." not in Path(first["record_path"]).read_text()

    (world.source / TOPIC).rename(world.source / "docs/behaviors/renamed.md")
    assert world.json(*REVIEW, "--status")["state"] == "stale"
    stale_confirmation = world.run(*REVIEW, "--blind-after", follow_up["id"], ok=False)
    assert "requires a passing follow-up for the current draft" in stale_confirmation.stderr


def test_blind_retry_returns_saved_result_and_preserves_latest_review(setup_review) -> None:
    world, provider, author = setup_review
    author.write_text(
        "# Source check: VERIFIED\n## Reader-facing response\nCommit clarified.\n## Source coverage\nTests.\n"
    )
    provider.complete(report(revise=True), report(follow_up=True))
    initial = world.json(*REVIEW, "--author-report", str(author))
    parent = world.json(*REVIEW, "--follow-up", initial["id"], "--author-report", str(author))
    blind = (*REVIEW, "--blind-after", parent["id"])
    provider.complete(report(), returncode=1)
    world.run(*blind, ok=False)
    assert world.json(*REVIEW, "--status") == parent
    provider.complete(report(revise=True))
    completed = world.json(*blind)
    assert completed["state"] == "revise"
    provider.complete(report())
    calls = provider.calls.read_bytes()
    assert world.json(*blind) == completed
    assert provider.calls.read_bytes() == calls
    # Simulate interruption between the immutable result write and the latest-record write.
    latest = Path(completed["record_path"]).with_name("latest.json")
    latest.write_bytes(Path(parent["record_path"]).read_bytes())
    assert world.json(*blind) == completed
    assert world.json(*REVIEW, "--status") == completed
    assert provider.calls.read_bytes() == calls
    later = world.json(*REVIEW, "--author-report", str(author))
    calls = provider.calls.read_bytes()
    assert world.json(*blind) == completed
    assert provider.calls.read_bytes() == calls
    assert world.json(*REVIEW, "--status") == later


@pytest.mark.parametrize("field", ["question", "assessment", "reader_priorities", "repetition", "reason"])
def test_review_rejects_blank_assessment_text(setup_review, field: str) -> None:
    world, provider, author = setup_review
    author.write_text(
        "# Source check: VERIFIED\n## Reader-facing response\nCommit clarified.\n## Source coverage\nTests.\n"
    )
    invalid = report(follow_up=True)
    if field in {"question", "assessment"}:
        invalid["coverage"][1][field] = " \t"
    elif field == "reason":
        invalid["recheck"][0][field] = " \t"
    else:
        invalid[field] = " \t"
    provider.complete(report(revise=True), invalid)
    previous = world.json(*REVIEW, "--author-report", str(author))
    result = world.run(*REVIEW, "--follow-up", previous["id"], "--author-report", str(author), ok=False)
    assert field in result.stderr
    assert world.json(*REVIEW, "--status") == previous


def test_review_change_during_independent_pass_leaves_stale_record(setup_review) -> None:
    world, provider, author = setup_review
    topic = world.source / TOPIC
    provider.change_during_review(topic, topic.read_text() + "Concurrent edit.\n")
    provider.complete(report())
    result = world.json(*REVIEW, "--author-report", str(author))
    assert result["state"] == "stale"
    assert result["report"]["verdict"] == "PASS"
    assert "Concurrent edit." not in provider.prompt.read_text()
    assert "Concurrent edit." in (world.source / TOPIC).read_text()
    assert not Path(provider.cwd.read_text().strip()).exists()
    assert world.json(*REVIEW, "--status")["state"] == "stale"


def test_initial_pass_completes_and_invalid_review_cannot_replace_it(setup_review) -> None:
    world, provider, author = setup_review
    invalid = report()
    invalid["coverage"].pop()
    provider.complete(report(), invalid)
    initial = world.json(*REVIEW, "--author-report", str(author))
    assert initial["state"] == "ready"
    bad = world.run(*REVIEW, "--author-report", str(author), ok=False)
    assert "cover every supplied page" in bad.stderr
    assert not Path(provider.cwd.read_text().strip()).exists()
    provider.complete(report(), returncode=1)
    failed = world.run(*REVIEW, "--author-report", str(author), ok=False)
    assert "configured reviewer exited" in failed.stderr
    assert not Path(provider.cwd.read_text().strip()).exists()
    assert world.json(*REVIEW, "--status") == initial


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_author_can_start_first_reference_without_registered_sources(author_project, mode: str) -> None:
    world, provider = author_project
    world.run("init", "--mode", mode, "--no-agent")
    assert not (world.source / INDEX).exists()
    assert not (world.source / TOPIC).parent.exists()
    assert not any(row["label"] == "behavior" for row in world.json("agent", "docs", "map")["entries"])
    provider.complete(report())
    world.run("behaviors")
    for prompt in (
        provider.prompt.read_text(),
        world.run("agent", "behaviors").stdout,
        world.run("agent", "prompt", "behaviors").stdout,
    ):
        assert "proceed with first-time generation from the available evidence" in prompt
        assert "\n[]\n" in prompt
        assert "in place at `docs/behaviors.md`" in prompt


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_behavior_author_receives_scoped_authorities(setup_review, legacy: bool, mode: str) -> None:
    world, provider, _ = setup_review
    world.run("init", "--mode", mode, "--no-agent")
    for folder in ("orders", "invoices"):
        (world.source / folder).mkdir()
    config = Path(world.json("agent", "paths")["config"])
    assert config.is_relative_to(world.source) is (mode == "embedded")
    config.write_text("""
[project]
name="test-shop"
flavor="python-backend"
[documentation]
"cancellation.md"={role="guide", label="behavior"}
"tutorial.md"={role="guide"}
[components.orders]
path="orders"
flavor="python-backend"
[components.orders.documentation]
"orders/api.md"={role="reference", label="behavior"}
[components.invoices]
path="invoices"
flavor="python-backend"
[components.invoices.documentation]
"invoices/api.md"={role="reference", label="behavior"}
""")
    if legacy:
        config.write_text("""
[project]
name="test-shop"
flavor="python-backend"
[canonical_docs.contract]
paths=["cancellation.md"]
[components.orders]
path="orders"
flavor="python-backend"
[components.orders.canonical_docs.api]
paths=["orders/api.md"]
[components.invoices]
path="invoices"
flavor="python-backend"
[components.invoices.canonical_docs.api]
paths=["invoices/api.md"]
""")
    (world.source / "orders/api.md").touch()
    if legacy:
        (world.source / "invoices/api.md").touch()
        (world.source / "cancellation.md").write_text("# Cancellation")
    provider.complete(report())
    inventory = world.run("agent", "prompt", "behaviors").stdout
    assert all(path in inventory for path in ["cancellation.md", "orders/api.md", "invoices/api.md"])
    assert "tutorial.md" not in inventory
    assert "stop before editing" in inventory and "request the missing evidence" in inventory
    if legacy:
        assert "canonical_docs.contract" in inventory and "canonical_docs.api" in inventory
    else:
        assert '"label": "behavior"' in inventory
    request = "Explain orders cancellation"
    for available in (True,) if legacy else (False, True):
        if available and not legacy:
            (world.source / "cancellation.md").write_text("# Cancellation")
        instructions = world.run("agent", "behaviors", request).stdout
        world.run("behaviors", request)
        for prompt in [instructions, provider.prompt.read_text()]:
            assert "cancellation.md" in prompt and "orders/api.md" in prompt
            if legacy:
                assert "canonical_docs.contract" in prompt and "canonical_docs.api" in prompt
            assert "invoices/api.md" not in prompt and "tutorial.md" not in prompt
            assert "stop before editing" in prompt and "request the missing evidence" in prompt


def test_root_command_launches_sol_in_project(setup_review) -> None:
    world, provider, _ = setup_review
    provider.complete(report())
    owner = subprocess.run(
        ["agent-flow", "behaviors", "Explain current job behavior"],
        cwd=world.source,
        env=world.env,
        capture_output=True,
        text=True,
    )
    assert owner.returncode == 0, owner.stderr
    assert Path(provider.cwd.read_text().strip()) == world.source.resolve()
    assert "Explain current job behavior" in provider.prompt.read_text()
    args = provider.args.read_text().splitlines()
    assert args[args.index("--model") + 1] == "gpt-6.2-sol"
    assert 'model_reasoning_effort="high"' in args


def test_ready_depends_on_references_outside_reviewed_pages(setup_review) -> None:
    world, provider, author = setup_review
    source = world.source / "README.md"
    source.write_text("[Runbook](docs/run.md)\n")
    commit = "c" * 40
    world.docs_baseline(
        "origin/develop",
        commit,
        {"README.md": source.read_text(), "docs/run.md": "# Recovery\n"},
        ["README.md", INDEX, TOPIC, "docs/run.md"],
    )
    provider.complete(report())
    reviewed = world.json(*REVIEW, "--base", "origin/develop", "--author-report", str(author))
    assert reviewed["state"] == "references_blocked"
    assert reviewed["reference_check"]["findings"][0]["source"] == "README.md"
    assert world.json(*REVIEW, "--status") == reviewed
    runbook = world.source / "docs/run.md"
    runbook.touch()
    source.write_text("`docs/run.md` and `docs/example.md`\n")
    assert world.json(*REVIEW, "--status")["state"] == "ready"
    runbook.unlink()
    blocked = world.json(*REVIEW, "--status")
    assert blocked["state"] == "references_blocked"
    assert [(f["kind"], f["blocking"]) for f in blocked["reference_check"]["findings"]] == [
        ("removed_literal", True),
        ("literal", False),
    ]
    assert provider.calls.read_text().splitlines() == ["launch"]
