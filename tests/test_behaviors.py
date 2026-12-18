"""Exercise the behavior reference loop through the installed CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from fakes import StructuredReviewProvider, WorkflowWorkspace

REVIEW = ("agent", "review", "behaviors")
INDEX = "docs/behaviors.md"
TOPIC = "docs/behaviors/workflow.md"
ARCHIVE = {"search": "Checked guides and contributor instructions", "sections": []}
FACTS = {"checks": "Replayed the worker restart against jobs.py", "findings": [], "advisories": []}
MIGRATION = {"checks": "Checked navigation and retained instructions", "sections": [], "findings": [], "advisories": []}
ISSUE = {
    "passage": "Workflow, retries",
    "counterexample": "A restart loses an uncommitted checkpoint",
    "evidence": "jobs.py:restart",
    "correction": "Explain commit timing",
}
PLAN = {
    "assignments": ["Job lifecycle"],
    "scope_evidence": "Checked jobs.py and dispatch.py",
    "persistence": [],
    "background": [],
    "decisions": [],
}
LIMIT = {"name": "Attempt limit", "evidence": "jobs.py:may_retry", "kind": "threshold"}
PATH = {
    "trigger": "worker",
    "origin": "job counter",
    "capture": "on claim",
    "transformation": "increment",
    "evidence": "jobs.py:claim",
}
TRACE = {
    "name": "attempts",
    "coverage": "single",
    "callers_checked": "searched may_retry callers",
    "paths": [PATH],
    "precedence": "saved count",
    "contrast": "retry observes the increment",
}
BOUNDARY = {
    "domain": "first",
    "inputs": [TRACE],
    "item": "D1",
    "scenario": "Retry a failed job",
    "condition": "attempts < 3",
    "evidence": "jobs.py:may_retry",
    "cases": [
        {"position": "below", "value": "2", "outcome": "retry"},
        {"position": "at", "value": "3", "outcome": "stop"},
        {"position": "above", "value": "4", "outcome": "stop"},
    ],
}
CHOICE = {
    "domain": "first",
    "inputs": [dict(TRACE, coverage="distinct", paths=[PATH, dict(PATH, trigger="manual", origin="explicit request")])],
    "item": "D2",
    "scenario": "Missing policy",
    "condition": "inherit only if missing",
    "evidence": "jobs.py:policy",
    "cases": [
        {"position": "alternative", "value": "absent", "outcome": "inherit"},
        {"position": "alternative", "value": "zero", "outcome": "disable"},
    ],
}
STORE = {"name": "job.owner -> users", "evidence": "models.py:Job"}
JOB = {"name": "notify_owner", "evidence": "worker.py:notify"}
SCENARIO = {
    "scenario": "Restart a job",
    "outcome": "Skip committed work",
    "variation": "Retry earlier work",
    "evidence": "jobs.py:restart",
}
DECISION = {
    "id": "S1.1",
    "status": "covered",
    "reason": "The workflow explains restart",
    "home": TOPIC + "#workflow",
    "retained_id": "",
}
CONSOLIDATED = {"state": "submitted", "summary": "Checked restart", "decisions": [DECISION]}
MODEL = {
    "domain": "Jobs",
    "kind": "lifecycle",
    "rule": "The checkpoint survives a retry.",
    "scenario": "A retry after checkpointing skips completed work.",
    "change": "Before the checkpoint a retry starts over.",
    "evidence": "Private checkpoint test",
    "home": TOPIC + "#workflow",
}
EVIDENCE = (
    "## Domain model\nJob attempts share the job identity and can resume from a checkpoint.\n"
    f"## Behavior models\n```json\n{json.dumps([MODEL])}\n```\n"
    "## Source coverage\nPrivate source evidence.\n## Domain audits\nChecked job retries.\n"
    "## Documentation migration\nChecked README and docs.\n## Migration verification\nNo retired rules.\n"
)
FOLLOW_UP = "# Source check: VERIFIED\n\n## Reader-facing response\n\nB01: Commit clarified.\n\n" + EVIDENCE
FINDING = {
    "id": "B01",
    "paths": [TOPIC],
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
    provider.complete(report())
    provider.complete_lens("scope", PLAN)
    provider.complete_lens("archive", ARCHIVE)
    provider.complete_lens("migration", MIGRATION)
    provider.complete_lens("recheckmigration", FACTS)
    for domain in ("first", "second", "third"):
        provider.complete_lens("facts" + domain, FACTS)
        provider.complete_lens("recheckfacts" + domain, FACTS)
    world.env["PATH"] = f"{provider.directory}{os.pathsep}{world.env['PATH']}"
    return world, provider


@pytest.fixture
def setup_review(tmp_path: Path, author_project) -> tuple[WorkflowWorkspace, StructuredReviewProvider, Path]:
    world, provider = author_project
    (world.source / TOPIC).parent.mkdir(parents=True)
    (world.source / INDEX).write_text("# Behavior reference\n")
    (world.source / TOPIC).write_bytes(b"# Workflow\r\nFrozen topic text.\r\n")
    author = tmp_path / "author.md"
    author.write_text("# Source check: VERIFIED\n\n" + EVIDENCE)
    provider.complete_lens("first", {"rules": [SCENARIO]})
    provider.complete_lens("consolidation", CONSOLIDATED)
    (provider.directory / "consolidation-1").write_text(author.read_text())
    return world, provider, author


def report(*, revise: bool = False, follow_up: bool = False) -> dict[str, Any]:
    return {
        "verdict": "REVISE" if revise else "PASS",
        "coverage": [
            {"path": path, "question": "When does the job complete?", "assessment": "Read the workflow."}
            for path in (INDEX, TOPIC)
        ],
        "reader_priorities": "The main workflow.",
        "findings": [FINDING] if revise else [],
        "recheck": [{"id": "B01", "status": "resolved", "reason": "The draft explains the commit."}]
        if follow_up
        else [],
    }


def review_input(provider: StructuredReviewProvider) -> dict[str, Any]:
    return json.loads((provider.directory / "prompt-behavior").read_text().rpartition("\n\n")[2])


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_behavior_author_and_independent_review_loop(setup_review, mode: str) -> None:
    world, provider, author = setup_review
    world.run("init", "--mode", mode, "--no-agent")
    result = world.run("agent", "behaviors", "Explain checkpoints")
    assert "Explain checkpoints" in result.stdout
    assert "in place at `docs/behaviors.md`" in result.stdout
    assert "model `gpt-6.2-sol`, reasoning effort `high`" in result.stdout
    assert "trace resource lifecycles and data flows" in result.stdout
    assert "delete superseded behavior-only documents" in result.stdout
    assert "In mixed documents replace migrated passages with links" in result.stdout
    assert "audit the text that remains in mixed documents" in result.stdout
    assert "## Documentation migration" in result.stdout
    assert "## Domain audits" in result.stdout
    assert "earliest output and later use" in result.stdout
    assert "## Domain model" in result.stdout
    assert "## Behavior models" in result.stdout
    assert result.stdout.index("## Model the business") < result.stdout.index("## Write the reference")
    assert "change one condition" in result.stdout
    assert "## Migration verification" in result.stdout
    assert "at most 4 follow-ups" in result.stdout
    assert "## Maintaining this reference" in result.stdout
    assert "[Maintaining this reference](docs/behaviors.md#maintaining-this-reference)" in result.stdout
    pre_review = result.stdout.split("Before each initial or follow-up review,")[1].split("## Independent review loop")[
        0
    ]
    assert " validate docs`" in pre_review
    assert world.json(*REVIEW, "--status")["state"] == "unreviewed"
    assert not provider.calls.exists()
    provider.await_lenses("behavior", "domain")
    provider.complete_lens(
        "behavior", report(revise=True), report(follow_up=True), report(revise=True), report(follow_up=True)
    )

    first = world.json(*REVIEW, "--author-report", str(author))
    domain_prompt = (provider.directory / "prompt-domain").read_text()
    assert "Teach the domain" in domain_prompt and "change one input" not in domain_prompt
    assert "secondary concept" in domain_prompt
    assert "first producer" in domain_prompt
    for lens in ("domain", "behavior"):
        assert "explicit delegation of judgment" in (provider.directory / f"prompt-{lens}").read_text()
    assert "first producer" not in (provider.directory / "prompt-behavior").read_text()
    assert "secondary concept" not in (provider.directory / "prompt-behavior").read_text()
    assert "Teach the domain" not in (provider.directory / "prompt-behavior").read_text()
    assert json.loads(domain_prompt.rpartition("\n\n")[2]) == review_input(provider)
    assert first["reviews"]["domain"]["report"]["verdict"] == "PASS"
    assert first["reviews"]["behavior"]["report"]["verdict"] == "REVISE"
    assert first["reviews"]["domain"]["reviewer_session"] != first["reviews"]["behavior"]["reviewer_session"]
    assert "implementation README or another outside document" in (provider.directory / "prompt-behavior").read_text()
    assert "change one input" in (provider.directory / "prompt-behavior").read_text()
    assert MODEL["evidence"] not in provider.prompt.read_text()
    assert MODEL["evidence"] in first["source_report"]
    assert first["state"] == "revise"
    assert review_input(provider) == {
        "documents": {INDEX: "# Behavior reference\n", TOPIC: "# Workflow\r\nFrozen topic text.\r\n"}
    }
    review_workdir = Path(provider.cwd.read_text().strip())
    assert not review_workdir.exists()
    assert not review_workdir.is_relative_to(world.source)
    args = (provider.directory / "args-behavior").read_text().splitlines()
    assert args[args.index("--model") + 1] == "gpt-6-luna"
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert 'model_reasoning_effort="xhigh"' in args
    assert not Path(args[args.index("--output-schema") + 1]).exists()

    (world.source / TOPIC).write_text("# Workflow\nThe job commits before it completes.\n")
    author.write_text(FOLLOW_UP)
    follow_up = world.json(*REVIEW, "--follow-up", first["id"], "--author-report", str(author))
    assert follow_up["state"] == "needs_blind_review"
    domain_check = json.loads((provider.directory / "prompt-domain").read_text().rpartition("\n\n")[2])
    assert domain_check["regression_only"] and "follow_up" not in domain_check
    assert review_input(provider)["follow_up"] == {
        "previous_review": {"findings": [FINDING]},
        "author_response": "B01: Commit clarified.",
    }
    assert "Private source evidence" not in provider.prompt.read_text()

    blind = world.json(*REVIEW, "--blind-after", follow_up["id"])
    assert blind["state"] == "revise"
    assert blind["reviews"]["domain"]["carried_from"] == follow_up["id"]
    assert blind["fingerprint"] == follow_up["fingerprint"] != first["fingerprint"]
    assert set(review_input(provider)) == {"documents"}
    assert "Private source evidence" not in provider.prompt.read_text()
    assert not Path(provider.cwd.read_text().strip()).exists()

    (world.source / TOPIC).write_text("# Workflow\nThe job commits before it completes. Failed work can retry.\n")
    follow_up = world.json(*REVIEW, "--follow-up", blind["id"], "--author-report", str(author))
    final = follow_up
    assert final["blind_done"] and final["follow_ups"] == 2
    assert final["state"] == "ready"
    assert final["fingerprint"] != blind["fingerprint"]
    assert world.json(*REVIEW, "--status") == final
    record_path = Path(final["record_path"])
    assert record_path.is_relative_to(world.source) is (mode == "embedded")
    assert "Frozen topic text." not in Path(first["record_path"]).read_text()

    (world.source / TOPIC).rename(world.source / "docs/behaviors/renamed.md")
    assert world.json(*REVIEW, "--status")["state"] == "stale"
    stale_confirmation = world.run(*REVIEW, "--blind-after", follow_up["id"], ok=False)
    assert "requires a passing follow-up for the current draft" in stale_confirmation.stderr


def test_domain_findings_can_block_and_resolve_independently(setup_review) -> None:
    world, provider, author = setup_review
    domain = report(revise=True)
    domain["findings"] = [dict(FINDING, id="D01", prediction="An attempt may be the job itself.")]
    resolved = report(follow_up=True)
    resolved["recheck"][0]["id"] = "D01"
    provider.complete_lens("domain", domain, resolved, report())
    first = world.json(*REVIEW, "--author-report", str(author))
    assert first["state"] == "revise"
    assert first["report"]["findings"] == domain["findings"]
    author.write_text(FOLLOW_UP.replace("B01", "D01"))
    second = world.json(*REVIEW, "--follow-up", first["id"], "--author-report", str(author))
    assert second["state"] == "needs_blind_review"
    final = world.json(*REVIEW, "--blind-after", second["id"])
    assert final["state"] == "ready"
    assert provider.lens_launches("behavior") == 1
    assert provider.lens_launches("domain") == 3


def test_failed_domain_review_cannot_publish_half_a_pass(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("domain", report(), returncode=1)
    world.run(*REVIEW, "--author-report", str(author), ok=False)
    assert world.json(*REVIEW, "--status")["state"] == "unreviewed"
    assert provider.lens_launches("behavior") == 1


def test_two_open_reviews_keep_distinct_ids_and_responses(setup_review) -> None:
    world, provider, author = setup_review
    for lens, prefix in (("domain", "D"), ("behavior", "B")):
        initial = report(revise=True)
        initial["findings"] = [dict(FINDING, id=prefix + "01")]
        closed = report(follow_up=True)
        closed["recheck"][0]["id"] = prefix + "01"
        provider.complete_lens(lens, initial, closed, report())
    first = world.json(*REVIEW, "--author-report", str(author))
    assert [f["id"] for f in first["report"]["findings"]] == ["D01", "B01"]
    author.write_text(FOLLOW_UP.replace("B01:", "D01: Job defined.\nB01:"))
    second = world.json(*REVIEW, "--follow-up", first["id"], "--author-report", str(author))
    assert "B01" not in (provider.directory / "prompt-domain").read_text()
    assert "D01" not in (provider.directory / "prompt-behavior").read_text()
    final = world.json(*REVIEW, "--blind-after", second["id"])
    assert final["state"] == "ready"
    assert provider.lens_launches("domain") == provider.lens_launches("behavior") == 3


def test_blind_retry_returns_saved_result_and_preserves_latest_review(setup_review) -> None:
    world, provider, author = setup_review
    author.write_text(FOLLOW_UP)
    provider.complete_lens("behavior", report(revise=True), report(follow_up=True))
    initial = world.json(*REVIEW, "--author-report", str(author))
    parent = world.json(*REVIEW, "--follow-up", initial["id"], "--author-report", str(author))
    blind = (*REVIEW, "--blind-after", parent["id"])
    provider.complete_lens("behavior", report(), returncode=1)
    world.run(*blind, ok=False)
    assert world.json(*REVIEW, "--status") == parent
    provider.complete_lens("behavior", report(revise=True))
    completed = world.json(*blind)
    assert completed["state"] == "revise"
    provider.complete_lens("behavior", report())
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


@pytest.mark.parametrize("field", ["question", "assessment", "reader_priorities", "reason"])
def test_review_rejects_blank_assessment_text(setup_review, field: str) -> None:
    world, provider, author = setup_review
    author.write_text(FOLLOW_UP)
    invalid = report(follow_up=True)
    if field in {"question", "assessment"}:
        invalid["coverage"][1][field] = " \t"
    elif field == "reason":
        invalid["recheck"][0][field] = " \t"
    else:
        invalid[field] = " \t"
    provider.complete_lens("behavior", report(revise=True), invalid)
    previous = world.json(*REVIEW, "--author-report", str(author))
    result = world.run(*REVIEW, "--follow-up", previous["id"], "--author-report", str(author), ok=False)
    assert field in result.stderr
    assert world.json(*REVIEW, "--status") == previous


@pytest.mark.parametrize(
    "heading", ["Domain model", "Behavior models", "Domain audits", "Documentation migration", "Migration verification"]
)
def test_review_requires_audit_evidence_before_launch(setup_review, heading: str) -> None:
    world, provider, author = setup_review
    author.write_text(author.read_text().replace(f"## {heading}\n", f"## {heading}\n  \n## Other\n"))
    result = world.run(*REVIEW, "--author-report", str(author), ok=False)
    assert heading in result.stderr
    assert not provider.calls.exists()


@pytest.mark.parametrize(
    ("models", "error"),
    [
        ("[]", "at least one model"),
        ("[", "invalid Behavior models JSON"),
        (json.dumps([dict(MODEL, change=" ")]), "change must be nonblank"),
        (json.dumps([dict(MODEL, home="README.md#workflow")]), "reference page and heading"),
        (json.dumps([dict(MODEL, home=TOPIC + "#obsolete")]), "reference page and heading"),
    ],
)
def test_model_errors_prevent_reader_launch(setup_review, models: str, error: str) -> None:
    world, provider, author = setup_review
    author.write_text(author.read_text().replace(json.dumps([MODEL]), models))
    result = world.run(*REVIEW, "--author-report", str(author), ok=False)
    assert error in result.stderr
    assert not provider.calls.exists()


def test_follow_up_rechecks_model_homes_after_heading_changes(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("behavior", report(revise=True), report(follow_up=True))
    first = world.json(*REVIEW, "--author-report", str(author))
    (world.source / TOPIC).write_text("# Job checkpoints\n")
    author.write_text(FOLLOW_UP)
    args = (*REVIEW, "--follow-up", first["id"], "--author-report", str(author))
    assert "reference page and heading" in world.run(*args, ok=False).stderr
    author.write_text(FOLLOW_UP.replace("#workflow", "#job-checkpoints"))
    assert world.json(*args)["state"] == "needs_blind_review"
    assert MODEL["evidence"] not in provider.prompt.read_text()


def test_follow_up_limits_scope_but_checks_full_draft_freshness(setup_review) -> None:
    world, provider, author = setup_review
    author.write_text(FOLLOW_UP)
    changed = "docs/behaviors/storage.md"
    unrelated = "docs/behaviors/permissions.md"
    initial = report(revise=True)
    focused = report(follow_up=True)
    for path in (changed, unrelated):
        (world.source / path).write_text("# Topic\n")
        initial["coverage"].append(dict(initial["coverage"][0], path=path))
    focused["coverage"].append(initial["coverage"][2])
    provider.complete_lens(
        "domain", dict(report(), coverage=initial["coverage"]), dict(report(), coverage=focused["coverage"][::2])
    )
    provider.complete_lens("behavior", initial, focused)
    first = world.json(*REVIEW, "--author-report", str(author))
    (world.source / changed).write_text("# Checkpoints\n")
    second = world.json(*REVIEW, "--follow-up", first["id"], "--author-report", str(author))
    assert set(second["reviewed_paths"]) == set(review_input(provider)["documents"]) == {INDEX, TOPIC, changed}
    assert unrelated not in (provider.directory / "prompt-behavior").read_text()
    (world.source / unrelated).write_text("# Roles\n")
    assert world.json(*REVIEW, "--status")["state"] == "stale"


def test_unresolved_reviews_stop_with_open_findings(setup_review) -> None:
    world, provider, author = setup_review
    author.write_text(FOLLOW_UP)
    unresolved = report(revise=True, follow_up=True)
    unresolved["recheck"][0].update(status="open", reason="Still ambiguous.")
    provider.complete_lens(
        "behavior", report(revise=True), report(follow_up=True), report(revise=True), *[unresolved] * 3
    )
    result = world.json(*REVIEW, "--author-report", str(author))
    parent = world.json(*REVIEW, "--follow-up", result["id"], "--author-report", str(author))
    result = world.json(*REVIEW, "--blind-after", parent["id"])
    for count in range(2, 5):
        result = world.json(*REVIEW, "--follow-up", result["id"], "--author-report", str(author))
        assert result["follow_ups"] == count
    assert result["state"] == "review_limit"
    assert result["report"]["findings"] == [FINDING]
    world.run(*REVIEW, "--follow-up", result["id"], "--author-report", str(author), ok=False)
    assert provider.lens_launches("behavior") == 6
    assert provider.lens_launches("domain") == 1
    assert world.json(*REVIEW, "--status") == result


def test_follow_up_only_sends_current_findings_for_recheck(setup_review) -> None:
    world, provider, author = setup_review
    author.write_text(FOLLOW_UP)
    revised = report(follow_up=True, revise=True)
    revised["findings"] = [dict(FINDING, id="B03")]
    resolved = report(follow_up=True)
    resolved["recheck"][0]["id"] = "B03"
    provider.complete_lens("behavior", report(revise=True), revised, resolved)
    first = world.json(*REVIEW, "--author-report", str(author))
    second = world.json(*REVIEW, "--follow-up", first["id"], "--author-report", str(author))
    author.write_text(FOLLOW_UP.replace("B01", "B03"))
    world.json(*REVIEW, "--follow-up", second["id"], "--author-report", str(author))
    previous = review_input(provider)["follow_up"]["previous_review"]
    assert previous["findings"] == revised["findings"]
    assert "B01" not in json.dumps(previous)
    assert json.loads(Path(second["record_path"]).read_text())["reviews"]["behavior"]["report"] == revised


def test_review_rejects_findings_outside_draft(setup_review) -> None:
    world, provider, author = setup_review
    invalid = report(revise=True)
    invalid["findings"] = [dict(FINDING, paths=["README.md"])]
    provider.complete_lens("behavior", invalid)
    assert "affected supplied pages" in world.run(*REVIEW, "--author-report", str(author), ok=False).stderr


def test_review_change_during_independent_pass_leaves_stale_record(setup_review) -> None:
    world, provider, author = setup_review
    topic = world.source / TOPIC
    provider.change_during_review(topic, topic.read_text() + "Concurrent edit.\n")
    provider.complete_lens("behavior", report())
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
    provider.complete_lens("behavior", report(), invalid)
    initial = world.json(*REVIEW, "--author-report", str(author))
    assert initial["state"] == "ready"
    bad = world.run(*REVIEW, "--author-report", str(author), ok=False)
    assert "cover every supplied page" in bad.stderr
    assert not Path(provider.cwd.read_text().strip()).exists()
    provider.complete_lens("behavior", report(), returncode=1)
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
    provider.complete_lens("author", {"state": "blocked", "summary": "Stopped after capturing the author prompt."})
    world.run("behaviors", ok=False)
    for prompt in (
        (provider.directory / "prompt-author").read_text(),
        world.run("agent", "behaviors").stdout,
        world.run("agent", "prompt", "behaviors").stdout,
    ):
        assert "proceed with first-time generation from the available evidence" in prompt
        assert "\n[]\n" in prompt
        assert "in place at `docs/behaviors.md`" in prompt


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_behavior_author_receives_scoped_authorities(setup_review, legacy: bool, mode: str) -> None:
    world, provider, author = setup_review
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
    inventory = world.run("agent", "prompt", "behaviors").stdout
    assert all(path in inventory for path in ["cancellation.md", "orders/api.md", "invoices/api.md"])
    assert "tutorial.md" not in inventory
    assert "stop before editing" in inventory and "request the missing evidence" in inventory
    if legacy:
        assert "canonical_docs.contract" in inventory and "canonical_docs.api" in inventory
    else:
        assert '"label": "behavior"' in inventory
    request = "Explain orders cancellation"
    prompts = [world.run("agent", "behaviors", request).stdout]
    if not legacy:
        provider.complete_lens("author", {"state": "blocked", "summary": "Missing cancellation.md"})
        blocked = world.run("behaviors", request, ok=False)
        assert "Missing cancellation.md" in blocked.stdout
        assert provider.lens_launches("behavior") == 0
        prompts.append((provider.directory / "prompt-author").read_text())
        (world.source / "cancellation.md").write_text("# Cancellation")
    provider.complete_lens("author", {"state": "submitted", "summary": "Verified orders"})
    (provider.directory / ("author-1" if legacy else "author-2")).write_text(author.read_text())
    world.run("behaviors", request if legacy else "--resume")
    prompts.append((provider.directory / "prompt-author").read_text())
    for prompt in prompts:
        assert request in prompt
        assert "cancellation.md" in prompt and "orders/api.md" in prompt
        if legacy:
            assert "canonical_docs.contract" in prompt and "canonical_docs.api" in prompt
        assert "invoices/api.md" not in prompt and "tutorial.md" not in prompt
        assert "stop before editing" in prompt and "request the missing evidence" in prompt
        assert "Migrate every in-scope service rule from registered guides" in prompt
        assert "readers can predict service outcomes from the reference alone" in prompt
        assert "one maintained home in this reference" in prompt
        assert "or to the registered guide that still owns it" not in prompt


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_root_command_launches_sol_in_project(setup_review, mode) -> None:
    world, provider, author = setup_review
    world.run("init", "--mode", mode, "--no-agent")
    provider.complete_lens("author", {"state": "submitted", "summary": "Updated jobs"})
    (provider.directory / "author-1").write_text(author.read_text())
    (provider.directory / "author-2").write_text(FOLLOW_UP)
    provider.complete_lens("behavior", report(revise=True), report(follow_up=True), report())
    owner = world.run("behaviors", "Explain current job behavior")
    assert "Behavior reference ready" in owner.stdout
    assert provider.lens_launches("persistence") == provider.lens_launches("background") == 0
    assert provider.lens_launches("author") == 2
    for lens in ("scope", "first", "consolidation"):
        assert provider.lens_launches(lens) == 1
    for lens in ("scope", "first"):
        args = (provider.directory / f"args-{lens}").read_text().splitlines()
        assert args[args.index("--sandbox") + 1] == "read-only"
        assert "gpt-6.2-sol" in args
        discovery = (provider.directory / f"prompt-{lens}").read_text()
        assert "Explain current job behavior" in discovery and "Do not open the behavior reference" in discovery
        assert "Frozen topic text" not in discovery and "Private checkpoint test" not in discovery
    assert "jobs.py:restart" in (provider.directory / "prompt-consolidation").read_text()
    assert "jobs.py:restart" not in (provider.directory / "prompt-domain").read_text()
    assert provider.lens_launches("behavior") == 3
    assert Path((provider.directory / "cwd-author").read_text().strip()) == world.source.resolve()
    prompt = (provider.directory / "prompt-author").read_text()
    assert "Explain current job behavior" in prompt
    assert "previous review" in prompt
    assert "review behaviors --author-report" not in prompt
    assert world.json(*REVIEW, "--status")["blind_done"]
    if mode == "stealth":
        assert not (world.source / "changes").exists()
    args = (provider.directory / "args-author").read_text().splitlines()
    assert args[0] == "exec"
    assert args[args.index("--model") + 1] == "gpt-6.2-sol"
    assert 'model_reasoning_effort="high"' in args


def test_discovery_recovers_only_failed_batch_then_consolidates(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("author", {"state": "submitted", "summary": "Draft"})
    (provider.directory / "author-1").write_text(author.read_text())
    provider.complete_lens("scope", dict(PLAN, assignments=["Jobs", "Notifications"]))
    provider.await_lenses("first", "second")
    provider.complete_lens("second", {"rules": [dict(SCENARIO, evidence=" ")]})
    assert "Missing scenario or evidence" in world.run("behaviors", ok=False).stderr
    assert provider.lens_launches("consolidation") == 0
    provider.complete_lens("second", {"rules": [dict(SCENARIO, evidence="events.py:send")]})
    provider.complete_lens(
        "consolidation", dict(CONSOLIDATED, decisions=[DECISION, dict(DECISION, id="S2.1", status="added")])
    )
    (provider.directory / "change-consolidation").write_text("# Workflow\nA restart skips delivered notifications.")
    (provider.directory / "change-path-consolidation").write_text(str(world.source / TOPIC))
    result = world.run("behaviors", "--resume")
    assert "added or corrected 1 of 2" in result.stdout
    assert [provider.lens_launches(lens) for lens in ("author", "scope", "first", "second", "consolidation")] == [
        1,
        1,
        1,
        2,
        1,
    ]
    assert "delivered notifications" in (provider.directory / "prompt-domain").read_text()


@pytest.mark.parametrize(
    "decisions",
    [
        [],
        [DECISION, DECISION],
        [dict(DECISION, status="added")],
        [dict(DECISION, home="unknown.md")],
        [dict(DECISION, home=TOPIC + "#missing")],
        [dict(DECISION, status="merged", retained_id="S1.1")],
    ],
)
def test_unaccounted_discovery_blocks_luna(setup_review, decisions) -> None:
    world, provider, author = setup_review
    provider.complete_lens("author", {"state": "submitted", "summary": "Draft"})
    (provider.directory / "author-1").write_text(author.read_text())
    (provider.directory / "consolidation-2").write_text(author.read_text())
    provider.complete_lens("consolidation", dict(CONSOLIDATED, decisions=decisions))
    world.run("behaviors", ok=False)
    assert provider.lens_launches("consolidation") == 2
    assert provider.lens_launches("behavior") == provider.lens_launches("domain") == 0


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_structure_drives_author_and_independent_workers(setup_review, mode) -> None:
    world, provider, author = setup_review
    world.run("init", "--mode", mode, "--no-agent")
    provider.complete_lens("scope", dict(PLAN, persistence=[STORE], background=[JOB]))
    provider.complete_lens("author", {"state": "submitted", "summary": "Draft"})
    (provider.directory / "author-1").write_text(author.read_text())
    provider.await_lenses("first", "persistence", "background")
    rule = dict(SCENARIO, domain="first", producer="job completion", consumer="notification recipient")
    provider.complete_lens("persistence", {"rules": [dict(rule, items=["P1"])]})
    provider.complete_lens("background", {"rules": [dict(rule, items=["B2"])]})
    failure = world.run("behaviors", "Job scope", ok=False)
    assert "Missing ['B1'], unknown ['B2']" in failure.stderr
    assert provider.lens_launches("consolidation") == provider.lens_launches("domain") == 0
    provider.complete_lens("background", {"rules": [dict(rule, items=["B1"])]})
    provider.complete_lens(
        "consolidation",
        dict(
            CONSOLIDATED,
            decisions=[
                DECISION,
                dict(DECISION, id="S2.1"),
                dict(DECISION, id="S3.1", status="merged", retained_id="S2.1"),
            ],
        ),
    )
    world.run("behaviors", "--resume")
    for lens in ("scope", "author", "first", "persistence", "consolidation"):
        assert provider.lens_launches(lens) == 1
    assert provider.lens_launches("background") == 2
    for lens in ("author", "consolidation"):
        prompt = (provider.directory / f"prompt-{lens}").read_text()
        assert "job.owner" in prompt and "notify_owner" in prompt
    for lens, key in (("background", "worker.py:notify"), ("persistence", "models.py:Job")):
        prompt = (provider.directory / f"prompt-{lens}").read_text()
        assert key in prompt and "Job scope" in prompt and "Frozen topic text" not in prompt
        assert "read-only" in (provider.directory / f"args-{lens}").read_text()
    assert "worker.py:notify" not in (provider.directory / "prompt-domain").read_text()
    directory = Path(world.json(*REVIEW, "--status")["record_path"]).parent
    audit = json.loads((directory / "run.json").read_text())["discovery"]
    assert audit["rules"]["S3.1"]["items"] == ["notify_owner"]


@pytest.mark.parametrize(
    "plan",
    [
        dict(PLAN, scope_evidence=" "),
        dict(PLAN, persistence=[STORE, STORE]),
        dict(PLAN, background=[dict(JOB, evidence="")]),
    ],
)
def test_invalid_structure_stops_before_author(setup_review, plan) -> None:
    world, provider, _ = setup_review
    provider.complete_lens("scope", plan)
    world.run("behaviors", ok=False)
    assert provider.lens_launches("scope") == 1 and provider.lens_launches("author") == 0


@pytest.mark.parametrize(
    "invalid",
    [
        dict(BOUNDARY, cases=BOUNDARY["cases"][::2]),
        dict(BOUNDARY, cases=[dict(case, value="3") for case in BOUNDARY["cases"]]),
        dict(BOUNDARY, cases=[dict(case, outcome="stop") for case in BOUNDARY["cases"]]),
        dict(BOUNDARY, item="D2"),
        dict(BOUNDARY, condition=" "),
        dict(BOUNDARY, evidence=""),
        dict(BOUNDARY, inputs=[]),
        dict(BOUNDARY, inputs=[dict(TRACE, callers_checked=" ")]),
        dict(BOUNDARY, inputs=[dict(TRACE, coverage="distinct")]),
        dict(BOUNDARY, inputs=[dict(TRACE, coverage="shared", paths=[PATH, PATH])]),
        dict(BOUNDARY, inputs=[dict(TRACE, paths=[dict(PATH, capture="")])]),
        dict(CHOICE, item="D1"),
    ],
)
def test_boundary_checks_block_incomplete_comparisons(setup_review, invalid) -> None:
    world, provider, author = setup_review
    provider.complete_lens("scope", dict(PLAN, decisions=[LIMIT]))
    provider.complete_lens("author", {"state": "submitted", "summary": "Draft"})
    (provider.directory / "author-1").write_text(author.read_text())
    provider.complete_lens("decisions1", {"rules": [invalid]})
    result = world.run("behaviors", ok=False)
    assert "D1" in result.stderr
    assert provider.lens_launches("decisions1") == 1
    assert provider.lens_launches("consolidation") == provider.lens_launches("behavior") == 0


def test_decision_batches_resume_with_stable_ids_and_private_evidence(setup_review) -> None:
    world, provider, author = setup_review
    world.run("init", "--mode", "stealth", "--no-agent")
    thresholds = [dict(LIMIT, name=f"Job {i} limit") for i in range(16)]
    provider.complete_lens(
        "scope", dict(PLAN, decisions=[*thresholds, dict(LIMIT, name="Default policy", kind="alternatives")])
    )
    provider.complete_lens("author", {"state": "submitted", "summary": "Draft"})
    (provider.directory / "author-1").write_text(author.read_text())
    provider.await_lenses("decisions1", "decisions2")
    provider.complete_lens("decisions1", {"rules": [dict(BOUNDARY, item=f"D{i}") for i in range(1, 17)]})
    provider.complete_lens("decisions2", {"rules": [dict(CHOICE, item="D17", cases=CHOICE["cases"][:1])]})
    assert "D17" in world.run("behaviors", "Job retries", ok=False).stderr
    provider.complete_lens("decisions2", {"rules": [dict(CHOICE, item="D17")]})
    decisions = [DECISION, *[dict(DECISION, id=f"S2.{i}") for i in range(1, 17)], dict(DECISION, id="S3.1")]
    provider.complete_lens("consolidation", dict(CONSOLIDATED, decisions=decisions))
    world.run("behaviors", "--resume")
    for lens in ("author", "scope", "decisions1", "consolidation"):
        assert provider.lens_launches(lens) == 1
    assert provider.lens_launches("decisions2") == 2
    prompt = (provider.directory / "prompt-decisions2").read_text()
    assert "Job retries" in prompt and "Default policy" in prompt and "Job 0 limit" not in prompt
    assert "Frozen topic text" not in prompt
    assert "read-only" in (provider.directory / "args-decisions2").read_text()
    consolidated = (provider.directory / "prompt-consolidation").read_text()
    assert "Default policy" in consolidated and "jobs.py:policy" in consolidated and "Job 0 limit" in consolidated
    assert "explicit request" in consolidated and "jobs.py:claim" in consolidated
    assert "jobs.py:claim" not in (provider.directory / "prompt-domain").read_text()
    assert "jobs.py:policy" not in (provider.directory / "prompt-domain").read_text()
    assert not (world.source / "changes").exists()


@pytest.mark.parametrize("mode", ["stealth", "embedded"])
def test_large_consolidation_resumes_by_domain_then_reconciles(setup_review, mode) -> None:
    world, provider, author = setup_review
    world.run("init", "--mode", mode, "--no-agent")
    provider.complete_lens("scope", dict(PLAN, assignments=["Jobs", "Notifications"], decisions=[LIMIT]))
    submitted = {"state": "submitted", "summary": "Job handoff"}
    provider.complete_lens("author", submitted)
    (provider.directory / "author-1").write_text(author.read_text())
    provider.complete_lens("first", {"rules": [dict(SCENARIO, scenario=f"Retry {i}") for i in range(64)]})
    provider.complete_lens("second", {"rules": [dict(SCENARIO, scenario="Notify owner")]})
    provider.complete_lens("decisions1", {"rules": [BOUNDARY]})
    provider.complete_lens("batch1", dict(submitted, decisions=[dict(DECISION, id=f"S1.{i}") for i in range(1, 65)]))
    provider.complete_lens("batch2", dict(submitted, decisions=[]))
    assert "every discovery ID" in world.run("behaviors", "Job scope", ok=False).stderr
    assert provider.lens_launches("batch3") == provider.lens_launches("domain") == 0
    provider.complete_lens("batch2", dict(submitted, decisions=[dict(DECISION, id="S3.1")]))
    provider.complete_lens("batch3", dict(submitted, decisions=[dict(DECISION, id="S2.1")]))
    provider.complete_lens("reconcile", submitted)
    (provider.directory / "reconcile-1").write_text(author.read_text())
    result = world.run("behaviors", "--resume")
    assert "0 of 66" in result.stdout
    assert provider.lens_launches("batch1") == provider.lens_launches("reconcile") == 1
    assert provider.lens_launches("batch2") == 3
    batch = (provider.directory / "prompt-batch2").read_text()
    assert "Job scope" in batch and "jobs.py:claim" in batch and "Notify owner" not in batch
    assert "Notify owner" in (provider.directory / "prompt-batch3").read_text()
    final = (provider.directory / "prompt-reconcile").read_text()
    assert "Job handoff" in final and "jobs.py:claim" not in final
    assert world.json(*REVIEW, "--status")["state"] == "ready"


def test_independent_checks_repair_before_readers(setup_review) -> None:
    world, provider, author = setup_review
    legacy = {"source": "guide.md#jobs", "responsibility": "Restart entry point"}
    provider.complete_lens("archive", dict(ARCHIVE, sections=[legacy]))
    submitted = {"state": "submitted", "summary": "Verified"}
    provider.complete_lens("author", submitted)
    for n in (1, 2):
        (provider.directory / f"author-{n}").write_text(author.read_text())
    provider.complete_lens("factsfirst", dict(FACTS, findings=[ISSUE]))
    resolved = {"id": "factsfirst-1-1", "status": "resolved", "evidence": "Workflow now explains commit timing"}
    provider.complete_lens("recheckfactsfirst", dict(FACTS, rechecks=[]), dict(FACTS, rechecks=[resolved]))
    section = {"id": "L1", "status": "redirected", "evidence": "guide.md links to Workflow"}
    provider.complete_lens("migration", dict(MIGRATION, sections=[section]))
    provider.await_lenses("factsfirst", "migration")
    result = world.run("behaviors", ok=False)
    assert "must recheck each open finding" in result.stderr
    assert provider.lens_launches("behavior") == 0
    world.run("behaviors", "--resume")
    assert "Independent verification found 1" in result.stdout
    assert provider.lens_launches("archive") == provider.lens_launches("consolidation") == 1
    assert provider.lens_launches("migration") == provider.lens_launches("factsfirst") == 1
    assert provider.lens_launches("recheckfactsfirst") == 2
    assert "factsfirst-1-1" in (provider.directory / "prompt-recheckfactsfirst").read_text()
    assert provider.lens_launches("behavior") == 1
    assert ISSUE["counterexample"] in (provider.directory / "prompt-author").read_text()
    assert legacy["source"] in (provider.directory / "prompt-migration").read_text()
    assert "read-only" in (provider.directory / "args-factsfirst").read_text()
    assert "jobs.py:restart" in (provider.directory / "prompt-factsfirst").read_text()
    assert ISSUE["counterexample"] not in (provider.directory / "prompt-domain").read_text()


def test_missing_migration_account_blocks_and_resumes_without_redrafting(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("archive", dict(ARCHIVE, sections=[{"source": "old.md", "responsibility": "Jobs"}]))
    provider.complete_lens("author", {"state": "submitted", "summary": "Draft"})
    (provider.directory / "author-1").write_text(author.read_text())
    assert "every legacy section" in world.run("behaviors", ok=False).stderr
    assert provider.lens_launches("domain") == 0
    section = {"id": "L1", "status": "unresolved", "evidence": "Job behavior missing"}
    provider.complete_lens("migration", dict(MIGRATION, sections=[section]))
    assert "Unresolved legacy" in world.run("behaviors", "--resume", ok=False).stderr
    provider.complete_lens(
        "migration", dict(MIGRATION, sections=[dict(section, status="retained", evidence="Procedure")])
    )
    world.run("behaviors", "--resume")
    assert provider.lens_launches("author") == provider.lens_launches("archive") == 1


@pytest.mark.parametrize("count", [3, 5, 6])
def test_improving_audits_continue_up_to_five_repairs(setup_review, count) -> None:
    world, provider, author = setup_review
    issues = [dict(ISSUE, passage=f"Rule {i}") for i in range(count)]
    provider.complete_lens("migration", dict(MIGRATION, findings=issues))
    rounds = []
    for remaining in range(count, 0, -1):
        rows = [
            {
                "id": f"migration-1-{i}",
                "status": "resolved" if i == remaining else "open",
                "evidence": f"Checked rule {i} against jobs.py",
            }
            for i in range(1, remaining + 1)
        ]
        rounds.append(dict(FACTS, rechecks=rows))
    provider.complete_lens("recheckmigration", *rounds)
    provider.complete_lens("recheckfactsfirst", *([FACTS] * count))
    provider.complete_lens("author", *([{"state": "submitted", "summary": "Updated rules"}] * (count + 1)))
    for n in range(1, count + 2):
        (provider.directory / f"author-{n}").write_text(author.read_text())
    result = world.run("behaviors", ok=count <= 5)
    if count > 5:
        assert "5 repairs" in result.stderr
        assert provider.lens_launches("domain") == 0
        assert provider.lens_launches("author") == 6
        world.run("behaviors", "--resume")
    assert provider.lens_launches("recheckmigration") == count
    assert provider.lens_launches("domain") == 1


def test_optional_evidence_does_not_block_repaired_rule(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("migration", dict(MIGRATION, findings=[ISSUE], advisories=["Optional example"]))
    provider.complete_lens(
        "recheckmigration",
        dict(
            FACTS,
            rechecks=[
                {
                    "id": "migration-1-1",
                    "status": "advisory",
                    "evidence": "Workflow explains retries. Test link optional.",
                }
            ],
        ),
    )
    provider.complete_lens("author", {"state": "submitted", "summary": "Updated rules"})
    for n in (1, 2):
        (provider.directory / f"author-{n}").write_text(author.read_text())
    output = world.run("behaviors").stdout
    assert "Optional example" in output and "Test link optional" in output
    assert provider.lens_launches("author") == 2
    assert provider.lens_launches("domain") == 1


def test_repeated_audit_findings_stop_before_luna(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("migration", dict(MIGRATION, findings=[ISSUE]))
    provider.complete_lens(
        "recheckmigration",
        dict(FACTS, rechecks=[{"id": "migration-1-1", "status": "open", "evidence": "Still missing"}]),
    )
    provider.complete_lens("author", {"state": "submitted", "summary": "Submitted"})
    for n in (1, 2, 3):
        (provider.directory / f"author-{n}").write_text(author.read_text())
    assert "still blocked after 2 repairs without a new low" in world.run("behaviors", ok=False).stderr
    assert provider.lens_launches("author") == 3
    assert provider.lens_launches("domain") == 0


def test_resume_retries_failed_review_without_rerunning_author(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("author", {"state": "submitted", "summary": "Updated jobs"})
    (provider.directory / "author-1").write_text(author.read_text())
    provider.complete_lens("behavior", report(), returncode=1)
    assert "--resume" in world.run("behaviors", ok=False).stderr
    assert provider.lens_launches("behavior") == 2
    provider.complete_lens("behavior", report())
    world.run("behaviors", "--resume")
    world.run("behaviors", "--resume")
    assert provider.lens_launches("author") == 1
    assert provider.lens_launches("behavior") == 3


def test_interrupted_revision_rechecks_partial_report_on_original_chain(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("author", {"state": "submitted", "summary": "Updated jobs"}, {"state": "unfinished"})
    (provider.directory / "author-1").write_text(author.read_text())
    (provider.directory / "author-2").write_text("partial work")
    provider.complete_lens("behavior", report(revise=True), report(follow_up=True), report())
    world.run("behaviors", ok=False)
    initial = world.json(*REVIEW, "--status")
    directory = Path(initial["record_path"]).parent
    pending = json.loads((directory / "run.json").read_text())["pending_author"]
    partial = directory / f"{pending}.txt"
    assert partial.read_text() == "partial work"
    provider.complete_lens("author", {"state": "submitted", "summary": "Fixed"})
    (provider.directory / "author-3").write_text(FOLLOW_UP)
    world.run("behaviors", "--resume")
    prompt = (provider.directory / "prompt-author").read_text()
    assert str(partial) in prompt and initial["record_path"] in prompt
    final = world.json(*REVIEW, "--status")
    assert final["state"] == "ready" and final["blind_done"]
    assert json.loads((directory / f"{final['previous']}.json").read_text())["previous"] == initial["id"]


def test_reader_question_needs_author_evidence_before_escalation(setup_review) -> None:
    world, provider, author = setup_review
    question = dict(report(revise=True), verdict="NEEDS DECISION")
    confirmed = dict(question, recheck=[{"id": "B01", "status": "open", "reason": "Author confirms a product choice"}])
    provider.complete_lens("behavior", question, confirmed)
    initial = world.json(*REVIEW, "--author-report", str(author))
    assert initial["state"] == "revise"
    assert initial["reviews"]["behavior"]["report"]["verdict"] == "NEEDS DECISION"
    author.write_text(FOLLOW_UP.replace("Commit clarified.", "Product owner must choose."))
    follow = world.json(*REVIEW, "--author-report", str(author), "--follow-up", initial["id"])
    assert follow["state"] == "needs_decision"


def test_resume_old_reader_question_keeps_review_chain(setup_review) -> None:
    world, provider, author = setup_review
    provider.complete_lens("author", {"state": "submitted", "summary": "Draft"})
    (provider.directory / "author-1").write_text(author.read_text())
    world.run("behaviors")
    initial = world.json(*REVIEW, "--status")
    record = Path(initial["record_path"])
    initial["state"] = "needs_decision"
    initial["report"] = {"verdict": "NEEDS DECISION", "findings": [FINDING]}
    initial["reviews"]["behavior"]["report"] = dict(report(revise=True), verdict="NEEDS DECISION")
    initial["reviews"]["behavior"]["needs_confirmation"] = True
    record.write_text(json.dumps(initial))
    record.with_name("latest.json").write_text(json.dumps(initial))
    (provider.directory / "author-2").write_text(FOLLOW_UP)
    provider.complete_lens("behavior", report(follow_up=True), report())
    world.run("behaviors", "--resume")
    final = world.json(*REVIEW, "--status")
    assert final["state"] == "ready" and final["blind_done"]
    assert json.loads(record.with_name(final["previous"] + ".json").read_text())["previous"] == initial["id"]
    assert provider.lens_launches("scope") == 1


def test_author_decision_stops_before_readers(setup_review) -> None:
    world, provider, _ = setup_review
    provider.complete_lens("author", {"state": "needs_decision", "summary": "Which policy applies?"})
    result = world.run("behaviors", ok=False)
    assert "Which policy applies?" in result.stdout
    assert provider.lens_launches("behavior") == 0


def test_only_behavior_review_scopes_existing_link_debt(setup_review) -> None:
    world, _, author = setup_review
    old = "[Old](missing.md)\n"
    (world.source / "README.md").write_text(old)
    world.docs_baseline("origin/develop", "c" * 40, {"README.md": old, INDEX: old}, ["README.md", INDEX, TOPIC])
    ready = world.json(*REVIEW, "--base", "origin/develop", "--author-report", str(author))
    assert ready["state"] == "ready"
    assert not ready["reference_check"]["findings"][0]["blocking"]
    assert not world.json("agent", "validate", "docs", "--base", "origin/develop", ok=False)["ok"]
    (world.source / INDEX).write_text(old)
    blocked = world.json(*REVIEW, "--base", "origin/develop", "--author-report", str(author))
    assert blocked["state"] == "references_blocked"
    assert [r["source"] for r in blocked["reference_check"]["findings"] if r["blocking"]] == [INDEX]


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
    assert provider.lens_launches("domain") == provider.lens_launches("behavior") == 1
