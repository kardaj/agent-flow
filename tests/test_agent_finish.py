"""Exercise guarded completion through installed agent commands in disposable checkouts."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner
from fakes import (
    FakeClock,
    FakeGitHub,
    StructuredReviewProvider,
    WorkflowWorkspace,
    complete_workbook_entry,
    watch_with_clock,
)
from prompt_checks import assert_design_guidance

from agent_flow.cli import CliAdapters, cli
from agent_flow.templates import render_template


@pytest.fixture
def managed(tmp_path, request):
    w = WorkflowWorkspace(tmp_path)
    w.run("init", "--mode", getattr(request, "param", "embedded"), "--no-agent")
    assert w.json("agent", "finish", "--check")["brief"] is None
    w.brief = w.reviewed_brief("guard")
    w.run("agent", "implement", "0001")
    w.active = Path(w.json("agent", "current")["brief_path"])
    w.book = w.active.with_name("WORKBOOK.md")
    w.provider = StructuredReviewProvider(tmp_path / "reviews")
    w.github = FakeGitHub(tmp_path / "bin")
    w.github.repository("example/project")
    w.env.update(w.github.env)
    w.env["FAKE_PROVIDER_EVENTS"] = str(w.provider.events)
    return w


@pytest.mark.parametrize("command", [("agent",), ("agent", "finish")])
def test_finish_help_explains_both_forms_and_output(tmp_path, command):
    result = subprocess.run(
        ["agent-flow", *command, "--help"], cwd=tmp_path, check=True, capture_output=True, text=True
    )
    help_text = " ".join(result.stdout.split())
    for required in (
        "agent finish --check",
        "agent finish BRIEF",
        "agent finish 0042-guard-agent-finish-and-recover-merged-briefs",
        "--local-only",
        "explicit user request",
        "eligible",
        "reasons",
        "next_actions",
        "delivery",
        "remaining_changes",
        "review_attempt",
        "closed",
        "git_action",
        "archive",
        "execution",
        "canonical",
    ):
        assert required in help_text


def review(w, delivery=(), *, readiness="ready", workbook="approved", ok=True):
    w.provider.complete(
        {"readiness": readiness, "report": "Reviewed scenarios", "workbook": workbook, "delivery": list(delivery)}
    )
    result = w.run("agent", "review", "implementation", "--target", str(w.active), ok=ok)
    if ok and readiness == "ready":
        assert "test-review-session" in result.stdout
        w.run(
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            "implementation-review",
            "--target",
            str(w.active),
            "--review-agent-id",
            "test-review-session",
        )


def assess(w, *options):
    return w.json("agent", "finish", "--check", *options)


@pytest.mark.parametrize("content", [b"# No frontmatter", b"---\nstatus: todo\n---\n# Missing ID", b"\xff"])
def test_invalid_active_brief_blocks_assessment_without_mutation(managed, content):
    w = managed
    w.active.write_bytes(content)
    before = w.active.read_bytes(), w.brief.read_bytes(), w.book.read_bytes()
    result = assess(w)
    assert not result["eligible"] and result["reasons"] and result["next_actions"]
    w.run("agent", "finish", "0001", ok=False)
    assert before == (w.active.read_bytes(), w.brief.read_bytes(), w.book.read_bytes())


def test_approved_review_cannot_replace_missing_workbook_evidence(managed):
    w = managed
    review(w)
    before = w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes()
    result = assess(w, "--local-only")
    assert not result["eligible"] and "Complete the implementation workbook" in str(result["reasons"])
    w.run("agent", "finish", "0001", "--local-only", ok=False)
    assert before == (w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes())


@pytest.mark.parametrize("missing", [True, False])
def test_embedded_source_must_exist_and_match_after_review(managed, missing):
    w = managed
    evidence(w)
    review(w)
    assert assess(w, "--local-only")["eligible"]
    if missing:
        w.brief.unlink()
    else:
        w.brief.write_text(w.brief.read_text() + "\nDifferent scope.\n")
    before = w.active.read_bytes(), w.book.read_bytes(), None if missing else w.brief.read_bytes()
    result = assess(w, "--local-only")
    assert not result["eligible"] and "Missing or divergent canonical brief" in str(result["reasons"])
    w.run("agent", "finish", "0001", "--local-only", ok=False)
    assert before == (w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes() if w.brief.exists() else None)


def timed_finish(w, *args, clock=None):
    """Run provider-only recovery with simulated watch time and real provider subprocesses."""
    from contextlib import chdir

    with chdir(w.source):
        result = CliRunner().invoke(
            cli, ["agent", "finish", *args], obj=CliAdapters(clock=clock or FakeClock()), env=w.env
        )
    assert result.exit_code == 0, result.stderr + result.stdout
    return json.loads(result.stdout)


def test_direct_delivery_waits_for_late_checks_even_without_an_initial_rollup(managed):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.github.push(repo, "main", head)
    review(w, [{"repository": repo, "branch": "main", "head": head, "pr": 0}])
    clock = FakeClock()
    clock.at(1, lambda: w.github.check_run(repo, head, 1, "late"))
    assert not timed_finish(w, "--check", clock=clock)["eligible"]
    assert clock.elapsed_minutes() >= 1
    w.github.check_run(repo, head, 1, "late", conclusion="success")
    clock = FakeClock()
    result = timed_finish(w, "--check", clock=clock)
    assert not result["eligible"]
    assert clock.elapsed_minutes() >= 2
    record_triage(w, result, "Late check passed")
    review(w, [{"repository": repo, "branch": "main", "head": head, "pr": 0}])
    assert timed_finish(w, "--check")["eligible"]


@pytest.mark.parametrize("managed", ["stealth"], indirect=True)
def test_failed_canonical_write_restores_active_execution_and_allows_retry(managed):
    w = managed
    evidence(w)
    review(w)
    execution = w.active.with_name("execution.json")
    before = execution.read_bytes(), w.brief.read_bytes(), w.book.read_bytes()
    parent = w.brief.parent
    mode = parent.stat().st_mode
    try:
        parent.chmod(0o555)
        if os.access(parent, os.W_OK):
            pytest.skip("This account bypasses directory write permissions")
        failure = w.run("agent", "finish", "0001", "--local-only", ok=False)
        assert "rolled back" in failure.stderr
    finally:
        parent.chmod(mode)
    assert before == (execution.read_bytes(), w.brief.read_bytes(), w.book.read_bytes())
    assert w.json("agent", "current")["id"] == w.brief.stem
    assert w.json("agent", "finish", "0001", "--local-only")["closed"]
    assert json.loads(execution.read_text())["status"] == "completed"
    assert "status: done" in w.brief.read_text()


def workbook_entry(w, kind, title, *sections):
    w.run("agent", "workbook", "append", "--kind", kind, "--title", title)
    complete_workbook_entry(w.book, *sections)
    assert w.json("agent", "workbook", "validate")["ok"]


def evidence(w):
    workbook_entry(
        w,
        "implementation",
        "Scenarios",
        "Implemented 1",
        "Matches brief",
        "Verified with tests",
        "None",
        "None",
        "None",
    )


def test_future_pilot_remains_pending_through_local_review(managed):
    w = managed
    evidence(w)
    pending = "Operator must run the pilot after deployment. Wider rollout waits for a successful comparison."
    workbook_entry(w, "review", "Pilot handoff", "Independent local checks", "No local gaps", pending)
    w.provider.complete({"readiness": "ready", "report": pending, "workbook": "approved", "delivery": []})
    result = w.run("agent", "review", "implementation", "--target", str(w.active))
    assert pending in result.stdout and "## Readiness\nready" in result.stdout
    w.run(
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(w.active),
        "--review-agent-id",
        "test-review-session",
    )
    assert w.json("agent", "gate", "status", "--gate", "implementation-review")["state"] == "QUALITY_GATE_FRESH"
    w.run(
        "agent",
        "workbook",
        "append",
        "--kind",
        "verification",
        "--title",
        "Deployment",
        "--body",
        "Operator deployed. Pilot pending.",
    )
    assert pending in w.book.read_text() and "Pilot passed" not in w.book.read_text()
    result_text = "Pilot passed. The operator compared all rows of test-dataset and found zero differences. Wider rollout may proceed."
    w.run("agent", "workbook", "append", "--kind", "verification", "--title", "Pilot", "--body", result_text)
    book = w.book.read_text()
    assert book.index(pending) < book.index("Pilot pending") < book.index(result_text)
    assert w.json("agent", "workbook", "validate")["ok"]


def record_triage(w, result, disposition):
    workbook_entry(
        w, "review", "External review", "Checks", f"{disposition}\n{result['delivery'][0]['triage_key']}", "Direct push"
    )


def settled_watch(w):
    w.github.push("example/project", "main", "a" * 40)
    assert watch_with_clock(w.source, FakeClock(), **w.env)["status"] == "checks_finished"


def test_unbacked_workbook_activity_cannot_prove_merge(managed):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.github.open_pull_request(repo, 7, "example:topic", head=head)
    review(w, [{"repository": repo, "branch": "topic", "head": head, "pr": 7}])
    w.run(
        "agent",
        "workbook",
        "append",
        "--kind",
        "activity",
        "--title",
        "watch (abcdef123456)",
        "--body",
        f"{repo} topic: merged, head {head} PR #7.",
    )
    before = w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes()
    assert not assess(w)["eligible"]
    w.run("agent", "finish", "0001", ok=False)
    assert before == (w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes())


def test_direct_delivery_with_reviewed_watch_result(managed):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.github.check_run(repo, head, 1, "tests", conclusion="success")
    settled_watch(w)
    calls = w.github.calls()
    workbook_entry(w, "review", "External review 1", "Checks", "Tests passed.", "No feedback.")
    review(w, [{"repository": repo, "branch": "main", "head": head, "pr": 0}])
    assert assess(w)["eligible"]
    assert w.json("agent", "finish", "0001")["closed"]
    assert w.github.calls() == calls


@pytest.mark.parametrize("managed", ["stealth"], indirect=True)
def test_incomplete_execution_record_refuses_without_traceback(managed):
    w = managed
    execution = w.active.with_name("execution.json")
    record = json.loads(execution.read_text())
    del record["brief_hash"]
    execution.write_text(json.dumps(record))
    before = (execution.read_bytes(), w.brief.read_bytes(), w.book.read_bytes())
    assert not assess(w, "--local-only")["eligible"]
    refusal = w.run("agent", "finish", "0001", "--local-only", ok=False)
    assert "Traceback" not in refusal.stderr and "brief_hash" in refusal.stderr
    assert before == (execution.read_bytes(), w.brief.read_bytes(), w.book.read_bytes())


@pytest.mark.parametrize("managed", ["stealth"], indirect=True)
def test_unavailable_delivery_provider_preserves_binding_and_revision(managed):
    w = managed
    evidence(w)
    review(w, [{"repository": "example/project", "branch": "topic", "head": "a" * 40, "pr": 7}])
    execution = w.active.with_name("execution.json")
    before = (execution.read_bytes(), w.brief.read_bytes(), w.book.read_bytes())
    w.github.fail("Provider offline")
    result = assess(w)
    assert not result["eligible"] and "example/project" in str(result["reasons"])
    w.run("agent", "finish", "0001", ok=False)
    assert before == (execution.read_bytes(), w.brief.read_bytes(), w.book.read_bytes())
    assert w.json("agent", "current")["id"] == w.brief.stem


@pytest.mark.parametrize("field", ["attempt", "delivery", "documentation", "assignments"])
def test_incomplete_receipt_blocks_assessment_and_closure(managed, field):
    w = managed
    evidence(w)
    review(w)
    path = w.active.parent / "completion.json"
    receipt = json.loads(path.read_text())
    if field == "assignments":
        del receipt[field]["Architecture"]
    else:
        del receipt[field]
    path.write_text(json.dumps(receipt))
    before = (w.active.read_bytes(), w.brief.read_bytes(), w.book.read_bytes(), path.read_bytes())
    for opts in ((), ("--local-only",)):
        result = assess(w, *opts)
        assert not result["eligible"] and result["next_actions"]
        refusal = w.run("agent", "finish", "0001", *opts, ok=False)
        assert "Traceback" not in refusal.stderr and "receipt" in refusal.stderr
    assert before == (w.active.read_bytes(), w.brief.read_bytes(), w.book.read_bytes(), path.read_bytes())


@pytest.mark.parametrize("edited", [False, True], ids=["normal-merge", "edited-feedback"])
def test_merged_watch_with_terminal_comment_finishes_without_waiting_for_checks(managed, edited):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.switch_branch("feature")
    w.github.push(repo, "feature", head)
    w.github.open_pull_request(repo, 7, "example:feature", head=head)
    review(w)
    assert assess(w, "--local-only")["eligible"]
    url = w.github.comment(repo, 7, "comment", "alice", "2026-01-01T00:00:00Z", "Missing coverage")
    w.github.check_run(repo, head, 1, "tests")
    w.github.close_pull_request(repo, 7, merged=True)
    w.env.pop("CODEX_THREAD_ID", None)
    report = w.json("agent", "watch")
    assert report["status"] == "merged" and report["comments"][0]["url"] == url
    calls = w.github.calls()
    assert url in w.book.read_text()
    assert not assess(w)["eligible"]
    w.run("agent", "finish", "0001", ok=False)
    assert w.active.is_file()
    workbook_entry(w, "pr-comment", "Terminal feedback", f"{url} Already covered by scenario 1.", "None", "Reran test.")
    assert not assess(w)["eligible"]
    review(w, [{"repository": repo, "branch": "feature", "head": head, "pr": 7}])
    assert assess(w)["eligible"]
    if not edited:
        assert w.json("agent", "finish", "0001")["closed"]
        assert w.github.calls() == calls
        return
    # A terminal watch does not poll again. Feedback separately received by the
    # owner is substantive even if the URL was already dispositioned.
    w.github.edit_comment(repo, 7, url, "Missing coverage for scenario 2")
    assert assess(w)["eligible"]
    workbook_entry(w, "pr-comment", "Edited feedback", f"{url} Missing coverage for scenario 2", "Pending", "Pending")
    assert not assess(w)["eligible"]
    w.run("agent", "finish", "0001", ok=False)
    assert w.active.is_file()
    workbook_entry(w, "pr-comment", "Disposition", f"{url} Already covered by scenario 2.", "None", "Reran test.")
    review(w, [{"repository": repo, "branch": "feature", "head": head, "pr": 7}])
    assert w.json("agent", "finish", "0001")["closed"]
    assert w.github.calls() == calls


def test_identical_checks_require_separate_triage_for_each_repository_and_head(managed):
    w = managed
    evidence(w)
    keys = set()
    for repo, head in (("example/project", "a" * 40), ("example/project", "b" * 40), ("example/other", "b" * 40)):
        w.set_remotes({"origin": f"https://github.com/{repo}.git"})
        w.checkouts[str(w.source)]["head"] = head
        w.save()
        w.github.repository(repo)
        w.github.push(repo, "main", head)
        w.github.check_run(repo, head, 7, "lint", conclusion="success")
        review(w, [{"repository": repo, "branch": "main", "head": head, "pr": 0}])
        report = timed_finish(w, "--check")
        assert not report["eligible"]
        keys.add(report["delivery"][0]["triage_key"])
        record_triage(w, report, "Lint passed")
    assert len(keys) == 3


def prepare_documentation_review(w):
    evidence(w)
    (w.source / "guide.md").write_text("# Changed guidance")
    w.checkouts[str(w.source)]["status"] = ["?? guide.md"]
    w.set_files("source.txt", "guide.md")
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    w.provider.complete({"readiness": "ready", "report": "Reviewed", "workbook": "approved", "delivery": []})


@pytest.mark.parametrize("managed", ["embedded", "stealth"], indirect=True)
def test_combined_documentation_prompt_and_signoff(managed):
    w = managed
    prepare_documentation_review(w)
    w.provider.complete_documentation(workbook="approved", delivery=[])
    result = w.run("agent", "review", "implementation", "--target", str(w.active))
    assert result.stdout.strip().endswith("## Readiness\nready")
    prompt = (w.provider.directory / "documentation-prompt").read_text()
    assert "Do not wait for another assessment or its receipt" in prompt
    for field in ("findings", "location", "problem", "evidence", "correction"):
        assert f"`{field}`" in prompt
    state = Path(w.json("agent", "paths")["gates"]).parent
    receipt = json.loads((state / "completion.json").read_text())
    assert receipt["readiness"] == "ready"
    assert receipt["documentation"]["session_id"] == "test-doc-session"
    gate = ["--gate", "implementation-review", "--target", str(w.active)]
    w.run("agent", "gate", "mark-clean", *gate, "--review-agent-id", "test-review-session")
    assert w.json("agent", "gate", "status", *gate)["state"] == "QUALITY_GATE_FRESH"


@pytest.mark.parametrize("failure", ["invalid", "provider", "stale"])
def test_documentation_repair_failure_preserves_pending_attempt(managed, failure):
    w = managed
    prepare_documentation_review(w)
    w.provider.complete_documentation(readiness="needs work", workbook="approved", delivery=[])
    response = {
        "inspection": "complete",
        "readiness": "ready",
        "report": "Checked",
        "findings": [],
        "workbook": "approved",
        "delivery": [],
    }
    if failure == "invalid":
        response["readiness"] = "needs work"
    if failure == "stale":
        w.provider.change_during_lens("doc-repair", w.source / "guide.md", "# Revised")
    w.provider.complete_lens("doc-repair", response, returncode=7 if failure == "provider" else None)
    result = w.run("agent", "review", "implementation", "--target", str(w.active), ok=False)
    assert w.provider.lens_launches("doc-repair") == 1
    if failure == "stale":
        assert "Stale snapshot" in result.stderr
    else:
        assert "documentation-review failed, retry combined review" in result.stderr
        assert "report repair failed" in result.stderr
        if failure == "invalid":
            assert "0 findings" in result.stderr
    assert json.loads((w.active.parent / "completion.json").read_text())["readiness"] == "pending"
    assert json.loads((w.active.parent / "documentation-pass.json").read_text()) == {"required": True}
    w.run(
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(w.active),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )


def test_archive_retains_combined_evidence_after_late_failure_and_retry(managed):
    w = managed
    prepare_documentation_review(w)
    w.provider.complete_documentation(workbook="approved", delivery=[])
    reviewed = w.run("agent", "review", "implementation", "--target", str(w.active))
    assert "## Documentation" in reviewed.stdout
    w.run(
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(w.active),
        "--review-agent-id",
        "test-review-session",
    )
    current = w.active.parent
    expected = {
        name: (current / name).read_bytes()
        for name in ("completion.json", "documentation-pass.json", "WORKBOOK.md", "gates/implementation-review.json")
    }
    source = w.brief.read_bytes()
    mode = w.brief.parent.stat().st_mode
    try:
        w.brief.parent.chmod(0o555)
        if os.access(w.brief.parent, os.W_OK):
            pytest.skip("This account bypasses directory write permissions")
        failed = w.run("agent", "finish", "0001", "--local-only", ok=False)
        assert "rolled back" in failed.stderr and str(w.brief) in failed.stderr
    finally:
        w.brief.parent.chmod(mode)
    assert w.active.read_bytes() == w.brief.read_bytes() == source
    assert not (current.parent / "done" / w.brief.stem).exists()
    assert not list(current.parent.glob(".finishing-*"))
    assert all((current / name).read_bytes() == content for name, content in expected.items())
    archive = Path(w.json("agent", "finish", "0001", "--local-only")["archive"])
    assert all((archive / name).read_bytes() == content for name, content in expected.items())


def test_terminal_failure_after_signoff_requires_reviewed_triage(managed):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.github.push(repo, "main", head)
    delivery = {"repository": repo, "branch": "main", "head": head, "pr": 0}
    review(w, [delivery])
    w.github.check_run(repo, head, 7, "lint", conclusion="failure")
    blocked = timed_finish(w, "--check")
    assert not blocked["eligible"]
    assert "failure" in str(blocked["delivery"])
    record_triage(w, blocked, "lint failed on an unrelated baseline rule. Confirmed no new violations.")
    assert not assess(w)["eligible"]
    review(w, [delivery])
    assert timed_finish(w, "--check")["eligible"]
    w.github.check_run(repo, head, 8, "integration", conclusion="failure")
    assert not timed_finish(w, "--check")["eligible"]


@pytest.mark.parametrize("state", ["dirty", "unpublished", "missing_history"])
def test_merge_cannot_cover_undelivered_edits_present_before_review(managed, state):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.github.open_pull_request(repo, 7, "example:topic", head=head)
    w.github.close_pull_request(repo, 7, merged=True)
    (w.source / "source.txt").write_text("Local implementation edit")
    checkout = w.checkouts[str(w.source)]
    if state == "dirty":
        checkout["status"] = [" M source.txt"]
    else:
        checkout["head"] = "b" * 40
        w.github.push(repo, "main", head)
        if state == "missing_history":
            checkout["fail"] = {f"--no-replace-objects merge-base --is-ancestor {checkout['head']} {head}": "missing"}
    w.save()
    review(w, [{"repository": repo, "branch": "topic", "head": head, "pr": 7}])
    before = w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes()
    result = assess(w)
    assert not result["eligible"]
    reason = {"dirty": "uncommitted", "unpublished": "unpublished", "missing_history": "ancestry"}[state]
    assert repo in str(result["reasons"]) and reason in str(result["reasons"])
    w.run("agent", "finish", "0001", ok=False)
    assert before == (w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes())


@pytest.mark.parametrize("pr", [0, 7])
def test_published_checkout_predating_delivery_is_not_ready(managed, pr):
    w = managed
    evidence(w)
    repo, base, head = "example/project", "a" * 40, "b" * 40
    w.checkouts[str(w.source)]["ancestors"] = {head: [base]}
    w.save()
    w.github.push(repo, "main", head)
    branch = "topic" if pr else "main"
    if pr:
        w.github.open_pull_request(repo, pr, "example:topic", head=head)
        w.github.close_pull_request(repo, pr, merged=True)
    else:
        with w.book.open("a") as stream:
            stream.write(f"\n### now - activity: watch (abcdef123456)\n\n{repo} main: checks_finished, head {head}.\n")
    review(w, [{"repository": repo, "branch": branch, "head": head, "pr": pr}])
    before = w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes()
    result = assess(w)
    assert not result["eligible"] and "does not contain" in str(result["reasons"])
    w.run("agent", "finish", "0001", ok=False)
    assert before == (w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes())


def test_recovery_after_squash_requires_the_confirmed_merge_commit(managed):
    w = managed
    evidence(w)
    repo, topic, squash, later = "example/project", "b" * 40, "c" * 40, "d" * 40
    w.github.open_pull_request(repo, 7, "example:topic", head=topic)
    w.github.close_pull_request(repo, 7, merged=True, merge_commit=squash)
    w.github.push(repo, "main", later)
    checkout = w.checkouts[str(w.source)]
    checkout.update(head=later, ancestors={later: [squash]})
    w.save()
    review(w, [{"repository": repo, "branch": "topic", "head": topic, "pr": 7}])
    assert assess(w)["eligible"]
    checkout["ancestors"] = {}
    w.save()
    assert not assess(w)["eligible"]
    w.run("agent", "finish", "0001", ok=False)
    assert w.active.is_file()


def test_finish_rechecks_feedback_after_initial_provider_read(managed):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.github.open_pull_request(repo, 7, "example:topic", head=head)
    w.github.close_pull_request(repo, 7, merged=True)
    review(w, [{"repository": repo, "branch": "topic", "head": head, "pr": 7}])
    assert assess(w)["eligible"]
    before = w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes()
    w.github.comment_after_feedback_read(repo, 7)
    result = w.run("agent", "finish", "0001", ok=False)
    assert "pr-comment" in result.stderr
    assert before == (w.active.read_bytes(), w.book.read_bytes(), w.brief.read_bytes())


def test_saved_checks_after_signoff_require_reviewed_triage(managed):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    delivery = [{"repository": repo, "branch": "main", "head": head, "pr": 0}]
    review(w, delivery)
    w.github.check_run(repo, head, 1, "lint", conclusion="failure")
    settled_watch(w)
    assert not assess(w)["eligible"]
    w.run("agent", "finish", "0001", ok=False)
    assert w.active.is_file()
    workbook_entry(w, "review", "External review 1", "Checks", "Lint failure verified as pre-existing.", "Direct push")
    assert not assess(w)["eligible"]
    review(w, delivery)
    assert assess(w)["eligible"]


def test_provider_merge_requires_reviewed_comment_dispositions(managed):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    w.github.open_pull_request(repo, 7, "example:topic", head=head)
    w.github.close_pull_request(repo, 7, merged=True)
    delivery = [{"repository": repo, "branch": "topic", "head": head, "pr": 7}]
    review(w, delivery)
    url = w.github.comment(repo, 7, "review_comment", "alice", "2026-01-01T00:00:00Z", "Missing coverage")
    result = assess(w)
    assert not result["eligible"]
    row = result["delivery"][0]
    assert row["comments"][0]["url"] == url
    w.run("agent", "finish", "0001", ok=False)
    assert w.active.is_file()
    workbook_entry(
        w, "pr-comment", "Coverage", f"{url} Covered by scenario 1.\n{row['triage_key']}", "None", "Verified"
    )
    assert not assess(w)["eligible"]
    review(w, delivery)
    assert assess(w)["eligible"]
    w.github.edit_comment(repo, 7, url, "Missing coverage for scenario 2")
    updated = assess(w)
    assert not updated["eligible"]
    new_key = updated["delivery"][0]["triage_key"]
    assert new_key != row["triage_key"]
    w.run("agent", "finish", "0001", ok=False)
    assert w.active.is_file()
    workbook_entry(w, "pr-comment", "Edited feedback", f"{url} Verified scenario 2.\n{new_key}", "None", "Verified")
    review(w, delivery)
    assert w.json("agent", "finish", "0001")["closed"]


@pytest.mark.parametrize("advanced", [False, True])
def test_provider_recovers_parent_merge_for_fork_with_matching_head(managed, advanced):
    w = managed
    evidence(w)
    repo, parent, head = "example/project", "upstream/project", "a" * 40
    w.github.repository(repo, parent=parent)
    w.github.repository(parent)
    w.github.open_pull_request(parent, 11, "example:topic", head=head)
    merge, later = "c" * 40, "d" * 40
    w.github.close_pull_request(parent, 11, merged=True, merge_commit=merge)
    if advanced:
        w.github.push(repo, "main", head)
        w.github.push(parent, "main", later)
        w.checkouts[str(w.source)].update(head=later, ancestors={later: [merge]})
        w.save()
    review(w, [{"repository": repo, "branch": "topic", "head": head, "pr": 11}])
    assert assess(w)["eligible"]
    assert w.json("agent", "finish", "0001")["closed"]


@pytest.mark.parametrize("managed", ["embedded", "stealth"], indirect=True)
def test_stale_brief_blocks_finish_until_review_and_adoption(managed):
    w = managed
    evidence(w)
    review(w)
    w.brief.write_text(w.brief.read_text() + "\nChanged scope.\n")
    if w.active.read_bytes() != w.brief.read_bytes() and not (w.active.parent / "execution.json").exists():
        w.active.write_bytes(w.brief.read_bytes())
    assert not assess(w, "--local-only")["eligible"]
    w.run("agent", "finish", "0001", "--local-only", ok=False)
    assert w.json("agent", "current")["id"] == w.brief.stem
    if (w.active.parent / "execution.json").exists():
        w.run("agent", "execution", "update", "adopt", ok=False)
        w.mark("brief-review", w.brief)
        assert not assess(w, "--local-only")["eligible"]
        w.run("agent", "execution", "update", "adopt")
    else:
        assert "stale brief review" in str(assess(w, "--local-only")["reasons"])
        w.mark("brief-review", w.active)
    assert not assess(w, "--local-only")["eligible"]
    review(w)
    assert assess(w, "--local-only")["eligible"]


@pytest.mark.parametrize("managed", ["embedded", "stealth"], indirect=True)
def test_local_completion_requires_specific_independent_signoff(managed):
    w = managed
    w.run("agent", "finish", ok=False)
    w.run("agent", "finish", "--check", "0001", ok=False)
    w.mark("implementation-review", w.active)
    before = w.book.read_bytes()
    result = assess(w, "--local-only")
    assert result["brief"] == w.brief.stem and not result["eligible"]
    assert result["reasons"] and result["next_actions"]
    assert "delivery" not in str(result["next_actions"])
    assert "delivery" in str(assess(w)["next_actions"])
    assert before == w.book.read_bytes()
    evidence(w)
    assert not assess(w, "--local-only")["eligible"]
    review(w)
    # The receipt and matching gate establish approval before the optional summary.
    assert assess(w, "--local-only")["eligible"]
    w.run("agent", "workbook", "append", "--kind", "review", "--title", "Ready sign-off")
    signed = w.book.read_text()
    for changed in (signed.replace("test-review-session", "wrong-reviewer"), signed + "\nNew finding\n"):
        w.book.write_text(changed)
        assert not assess(w, "--local-only")["eligible"]
        w.run("agent", "finish", "0001", "--local-only", ok=False)
    w.book.write_text(signed)
    assert not assess(w)["eligible"]
    assert assess(w, "--local-only")["eligible"]
    w.run("agent", "finish", "0002", "--local-only", ok=False)
    original = w.brief.read_bytes()
    w.brief.write_bytes(original + b"Changed scope")
    w.run("agent", "finish", "0001", "--local-only", ok=False)
    w.brief.write_bytes(original)
    assert w.active.is_file()
    result = w.json("agent", "finish", "0001", "--local-only")
    assert result["basis"] == "local" and result["closed"]
    assert not assess(w)["eligible"]
    if "archive" in result:
        archive = Path(result["archive"])
        assert (archive / "completion.json").is_file()
        assert (archive / "WORKBOOK.md").exists() and (archive / "gates/implementation-review.json").exists()
        assert not w.brief.exists() and not w.active.exists()
    else:
        assert "status: done" in w.brief.read_text() and w.book.exists()
        assert json.loads(w.active.with_name("execution.json").read_text())["status"] == "completed"
        assert sorted(p.name for p in w.source.iterdir()) == ["source.txt"]


@pytest.mark.parametrize("pr", [0, 17])
def test_conflict_and_recovery_with_later_commits(managed, isolated_git_config, pr):
    w = managed
    w.reviewed_brief("next")
    tools = w.base / "real-git"
    tools.mkdir()
    (tools / "git").symlink_to(shutil.which("git"))
    w.env["PATH"] = str(tools) + os.pathsep + w.env["PATH"]

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=w.source, env=w.env, text=True).strip()

    def commit(message):
        git("add", ".")
        git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", message)
        return git("rev-parse", "HEAD")

    git("init", "-q", "-b", "main")
    repo = "example/project"
    git("remote", "add", "origin", f"https://github.com/{repo}.git")
    (w.source / ".gitignore").write_text("changes/current/\nchanges/briefs/.gates/\n")
    base = commit("Base project")
    (w.source / "source.txt").write_text("Delivered behavior")
    head = commit("Implement the active brief")
    evidence(w)
    review(w)
    (w.source / "other.txt").write_text("Unrelated later change")
    later = commit("Other work")
    assert not git("status", "--porcelain")
    error = w.run("agent", "implement", "0002", ok=False).stderr
    assert "finish --check" in error and w.brief.stem in error and "0002-next" in error
    assert error.index("finish --check") < error.index("Run required verification") < error.index("independent review")
    assert "even with no diff" in error
    assert "workspace_changed" in str(assess(w)["reasons"])
    delivery = {"repository": repo, "branch": "feature" if pr else "main", "head": head, "pr": pr}
    w.github.push(repo, "main", base)
    review(w, [delivery])
    assert not assess(w)["eligible"]
    w.run("agent", "finish", "0001", ok=False)
    assert w.json("agent", "current")["id"] == w.brief.stem and w.book.is_file()
    assert not git("status", "--porcelain")
    w.github.push(repo, "main", later)
    if pr:
        w.github.open_pull_request(repo, pr, "example:feature", head=head)
        w.github.close_pull_request(repo, pr, merged=True)
    else:
        w.github.check_run(repo, head, 1, "tests", conclusion="success")
    review(w, [delivery])
    assert (
        "QUALITY_GATE_FRESH"
        == w.json("agent", "gate", "status", "--gate", "implementation-review", "--target", str(w.active))["state"]
    )
    if pr:
        assert assess(w)["eligible"]
        w.run("agent", "finish", "0001")
    else:
        record_triage(w, timed_finish(w, "--check"), "Historical tests passed")
        review(w, [delivery])
        assert timed_finish(w, "--check")["eligible"]
        assert timed_finish(w, "0001")["closed"]
    w.run("agent", "implement", "0002")
    assert w.json("agent", "current")["sequence"] == 2


def test_stale_evidence_and_superseded_reviews(managed):
    w = managed
    evidence(w)
    artifact = w.active.with_name("image.txt")
    artifact.write_text("before")
    w.run("agent", "artifacts", "add", str(artifact), "--kind", "note", "--name", "example")
    review(w)
    assert assess(w, "--local-only")["eligible"]
    artifact.write_text("new")
    assert not assess(w, "--local-only")["eligible"]
    artifact.write_text("before")
    with w.book.open("a") as stream:
        stream.write("\n### now - activity: watch (abcdef123456)\n\nStarted.\n")
    assert assess(w, "--local-only")["eligible"]
    with w.book.open("a") as stream:
        stream.write("\n### now - pr-comment: unresolved\n\nFailing verification.\n")
    w.run("agent", "finish", "0001", "--local-only", ok=False)
    review(w, workbook="incomplete")
    assert not assess(w, "--local-only")["eligible"]
    review(w)
    review(w, readiness="needs work")
    assert not assess(w, "--local-only")["eligible"]
    review(w)
    w.env["FAKE_PROVIDER_EVENTS"] = str(w.base / "absent")
    review(w, ok=False)
    assert not assess(w, "--local-only")["eligible"]


@pytest.mark.parametrize("pr", [0, 7])
def test_provider_confirmation_is_bound_to_the_reviewed_delivery(managed, pr):
    w = managed
    evidence(w)
    repo, head = "example/project", "a" * 40
    branch = "feature" if pr else "main"
    w.github.push(repo, branch, head)
    w.github.check_run(repo, head, 1, "pending")
    if pr:
        w.github.open_pull_request(repo, pr, "example:feature", head=head)
        w.github.close_pull_request(repo, pr, merged=False)
        w.github.open_pull_request(repo, 8, "example:feature", head=head)
        w.github.close_pull_request(repo, 8, merged=True)
    review(w, [{"repository": repo, "branch": branch, "head": head, "pr": pr}])
    assert not assess(w)["eligible"]
    if pr:
        w.github.close_pull_request(repo, pr, merged=True)
    else:
        w.github.check_run(repo, head, 1, "pending", conclusion="success")
        record_triage(w, timed_finish(w, "--check"), "The pending check finished successfully")
        review(w, [{"repository": repo, "branch": branch, "head": head, "pr": pr}])
    assert (assess(w) if pr else timed_finish(w, "--check"))["eligible"]
    original = (w.source / "source.txt").read_bytes()
    (w.source / "source.txt").write_text("Undelivered change")
    w.run("agent", "finish", "0001", ok=False)
    (w.source / "source.txt").write_bytes(original)
    assert (w.json("agent", "finish", "0001") if pr else timed_finish(w, "0001"))["closed"]


@pytest.mark.parametrize("managed", ["embedded", "stealth"], indirect=True)
def test_explicit_ad_hoc_review_excludes_managed_design_guidance(managed):
    w = managed
    target = w.source / "request.md"
    target.write_text("Check a separate request.")
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    w.provider.complete("No findings.\nready")
    w.run("agent", "review", "implementation", "--target", str(target))
    prompt = w.provider.prompt.read_text()
    assert f"Target: {target.name}" in prompt and "Managed review role:" not in prompt
    assert_design_guidance(prompt)


def test_ad_hoc_target_and_open_questions_do_not_authorize_closure(managed):
    w = managed
    evidence(w)
    review(w)
    other = w.source / "request.md"
    other.write_bytes(w.active.read_bytes())
    w.mark("implementation-review", other)
    assert not assess(w, "--local-only")["eligible"]
    w.active.write_text(w.active.read_text().replace("## Open Questions", "## Open Questions\n\nWhich region?"))
    w.brief.write_bytes(w.active.read_bytes())
    w.mark("brief-review", w.active)
    review(w)
    assert "open questions" in str(assess(w, "--local-only")["reasons"])


def test_interrupted_archive_can_be_retried(managed):
    w = managed
    evidence(w)
    review(w)
    # A dangling artifact forces copytree to fail before the live workbook is moved.
    directory = w.active.parent / "artifacts"
    directory.mkdir(exist_ok=True)
    broken = directory / "broken"
    broken.symlink_to(w.base / "missing")
    review(w)
    failure = w.run("agent", "finish", "0001", "--local-only", ok=False)
    assert "rolled back" in failure.stderr and w.active.exists() and w.book.exists()
    broken.unlink()
    review(w)
    assert w.json("agent", "finish", "0001", "--local-only")["closed"]


def test_changed_during_managed_review_cannot_grant_a_receipt(managed):
    w = managed
    evidence(w)
    review(w)
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    w.provider.change_during_review(w.source / "source.txt", "Changed during review")
    review(w, ok=False)
    (w.source / "source.txt").write_text("original\n")
    assert not assess(w, "--local-only")["eligible"]


@pytest.mark.parametrize("managed", ["embedded", "stealth"], indirect=True)
def test_judgement_scope_and_history(managed):
    w = managed
    original = w.book.read_bytes()
    owner = w.run("agent", "implement", "0001").stdout
    assert "prompt judgement" in owner
    assert "workbook append --kind judgement --title <topic> --body <record>" in owner
    child = w.run("agent", "prompt", "judgement").stdout
    assert child.count("# Engineering Principles") == 1
    duties = render_template("partials/judgement-role.md.j2", {}).strip()
    assert duties and child.count(duties) == 1 and duties not in owner
    principles = render_template("partials/engineering-principles.md.j2", {}).strip()
    assert principles and child.split("# Engineering Principles")[1].strip() == principles
    assert principles not in owner
    compliance = render_template("partials/compliance-completion.md.j2", {}).strip()
    assert compliance and owner.count(compliance) == 1
    assert "`agent-flow commit-and-publish`" in owner
    assert "`--force`" in owner
    for mode in ("clarify", "review-brief", "review"):
        prompt = w.run("agent", "prompt", mode).stdout
        assert "prompt judgement" not in prompt and "# Engineering Principles" not in prompt
        assert principles not in prompt
    assert "# Engineering Principles" not in owner
    ad_hoc = w.run("agent", "implement", "Explain the API").stdout
    assert "Mode: ad hoc implementation" in ad_hoc
    assert "# Engineering Principles" not in ad_hoc
    assert_design_guidance(owner, "implement")
    assert_design_guidance(w.run("agent", "prompt", "implement").stdout, "implement")
    assert_design_guidance(child, "judgement")
    assert_design_guidance(ad_hoc)
    for args in ((), ("Prevent duplicate reservations with a flag",)):
        assert_design_guidance(w.run("agent", "clarify", "--ad-hoc", *args).stdout)
    assert w.book.read_bytes() == original

    def record(body, ok=True):
        return w.run("agent", "workbook", "append", "--kind", "judgement", "--title", "Delay", "--body", body, ok=ok)

    first = "How long to wait? Delay advisor (test-agent-1) chose 1s over 2s to leave room for retries."
    record(first)
    evidence(w)
    review(w)
    assert assess(w, "--local-only")["eligible"]
    w.run("agent", "implement", "0001")
    assert w.book.read_text().count(first) == 1
    saved = w.book.with_suffix(".saved")
    w.book.rename(saved)
    w.book.mkdir()
    failure = "Shorter deadline. Delegation unavailable. Escalated 100ms vs 200ms."
    record(failure, ok=False)
    w.book.rmdir()
    saved.rename(w.book)
    record(failure)
    record("Operator chose 100ms, superseding 1s.")
    history = w.book.read_text()
    assert history.count(" - judgement: Delay") == 3
    assert history.index(first) < history.index(failure) < history.index("superseding 1s")
    assert not assess(w, "--local-only")["eligible"]
    if not w.book.is_relative_to(w.source):
        assert not (w.source / "changes").exists()


def test_review_does_not_ignore_feedback_or_workbook_edits(managed):
    w = managed
    evidence(w)
    review(w)
    original = w.book.read_text()
    for edit in (
        original.replace("Verified with tests", "Verification incomplete"),
        original
        + "\n### now - activity: watch (abcdef123456)\n\nexample/project main: merged, head abc PR #3. | feedback received https://example.com/issue\n",
    ):
        assert edit != original
        w.book.write_text(edit)
        assert not assess(w, "--local-only")["eligible"]
    w.book.write_text(original)
    assert assess(w, "--local-only")["eligible"]


def configure_cli_checklist(w):
    project = Path(w.json("agent", "paths")["config"])
    with project.open("a") as out:
        out.write('\n[test_review]\nchecklist_path="source.txt"\nchecklist_section="CLI tests"\n')
    (w.source / "source.txt").write_text("# CLI tests\nCheck failure exits.")


@pytest.mark.parametrize("managed", ["embedded", "stealth"], indirect=True)
@pytest.mark.parametrize("custom", [True, False])
def test_parallel_roles(managed, custom):
    w = managed
    roles = ("Correctness", "Architecture", "Verification")
    configure_cli_checklist(w)
    if custom:
        w.env["AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW"] = "gpt-6-luna:high:fast"
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    w.checkouts[str(w.source)]["status"] = [
        "?? .agent-flow/local",
        "?? changes/current/state",
        "?? changes/briefs/.gates/gate",
        "?? candidate",
    ]
    w.set_files("source.txt")
    w.provider.await_lenses(*roles)
    obligation = "checklist:checkout/source.txt (repository) #CLI tests"
    proof = {
        "obligation": obligation,
        "status": "verified",
        "citations": [{"path": "source.txt", "line": 1}],
        "evidence": "Checked nonzero CLI exit status",
    }
    response = {"readiness": "ready", "report": "Checked", "workbook": "approved", "delivery": []}
    response["coverage"] = [proof]
    w.provider.complete(response)
    w.provider.complete_lens(
        "Verification" if custom else "Architecture",
        dict(response, readiness="needs work", report="Missing failure-path test"),
    )
    result = w.run("agent", "review", "implementation", "--target", str(w.active))
    assert "Missing failure-path test" in result.stdout
    assert result.stdout.strip().endswith("## Readiness\nneeds work")
    for role in roles:
        args = (w.provider.directory / f"args-{role}").read_text()
        assert "gpt-6-luna" in args and ("fast" if custom else "xhigh") in args
        prompt = (w.provider.directory / f"prompt-{role}").read_text()
        assert_design_guidance(prompt, None if role == "Verification" else role)
        assert "source.txt" in prompt and "CLI tests" in prompt
        inventory = json.loads(prompt.split("Local inventory: ")[1].splitlines()[0])
        expected = (
            ["candidate"]
            if w.active.is_relative_to(w.source)
            else ["changes/current/state", "changes/briefs/.gates/gate", "candidate"]
        )
        assert inventory["untracked"] == expected
        assert w.provider.lens_launches(role) == 1
    w.run(
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(w.active),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )

    w.provider.complete(response)
    w.provider.complete_lens("Architecture", dict(response, coverage=[]))
    missing = w.run("agent", "review", "implementation", "--target", str(w.active))
    assert f"Missing evidence for {obligation}" in missing.stdout
    assert missing.stdout.strip().endswith("## Readiness\nblocked")
    w.run(
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(w.active),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )
    w.provider.complete(response)
    ready = w.run("agent", "review", "implementation", "--target", str(w.active))
    assert ready.stdout.strip().endswith("## Readiness\nready")


@pytest.mark.parametrize("conflict", ["workbook", "delivery"])
@pytest.mark.parametrize("role", ["Architecture", "Verification"])
def test_role_disagreement(managed, conflict, role):
    w = managed
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    response = {"readiness": "ready", "report": "Checked", "workbook": "approved", "delivery": []}
    w.provider.complete(response)
    other = dict(response)
    other[conflict] = (
        "incomplete"
        if conflict == "workbook"
        else [{"repository": "example/project", "head": "a" * 40, "branch": "feature", "pr": 3}]
    )
    if role == "Verification":
        prepare_documentation_review(w)
        w.provider.complete_documentation(workbook=other["workbook"], delivery=other["delivery"])
    else:
        w.provider.complete_lens(role, other)
    result = w.run("agent", "review", "implementation", "--target", str(w.active))
    assert "conflicts with Correctness" in result.stdout
    assert json.dumps(other[conflict], sort_keys=True) in result.stdout
    assert result.stdout.strip().endswith("## Readiness\nblocked")
    assert json.loads((w.active.parent / "completion.json").read_text())["readiness"] == "pending"
    w.run(
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(w.active),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )


def configure_claude_review(w, options):
    (w.source / "agent-flow.config").write_text(
        '[project]\nflavor="python-lib"\n[review.claude]\nmodel="test-model"\n[adapters.claude]\nargs='
        + json.dumps(options)
        + "\n"
    )


@pytest.mark.parametrize("options", [["--continue"], ["--resume=another"], []])
def test_managed_claude_sessions(managed, options):
    w = managed
    configure_claude_review(w, options)
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    w.provider.complete(
        {"readiness": "ready", "report": "Verified", "workbook": "approved", "delivery": []}, provider="claude"
    )
    log = w.base / "launch.log"
    log.write_text("unchanged")
    result = w.run(
        "agent",
        "review",
        "implementation",
        "--agent",
        "claude",
        "--target",
        str(w.active),
        "-o",
        str(log),
        ok=not options,
    )
    if options:
        assert "conflicts with the review invocation" in result.stderr
        assert not w.provider.calls.exists() and log.read_text() == "unchanged"
    else:
        for role in ("Correctness", "Architecture", "Verification"):
            assert "test-model" in (w.provider.directory / f"args-{role}").read_text()


def test_partial_role_failure(managed):
    w = managed
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    ready = {"readiness": "ready", "report": "Checked", "workbook": "approved", "delivery": []}
    w.provider.complete(ready)
    w.provider.complete_lens("Architecture", dict(ready, readiness="needs work", report="Duplicate history read"))
    w.provider.complete_lens("Verification", ready, returncode=7)
    result = w.run("agent", "review", "implementation", "--target", str(w.active), ok=False)
    assert "Architecture" in result.stderr and "Duplicate history read" in result.stderr
    assert "Verification" in result.stderr and "Review agent ID:" not in result.stdout
    assert json.loads((w.active.parent / "completion.json").read_text())["readiness"] == "pending"


def test_managed_role_timeout(managed, monkeypatch):
    import threading

    from agent_flow.adapters.structured_review import SubprocessStructuredReviewAdapter

    w = managed
    evidence(w)
    review(w)
    w.env["PATH"] = str(w.provider.directory) + os.pathsep + w.env["PATH"]
    w.provider.stall("Architecture")
    intervals = []

    def short_timer(seconds, callback):
        intervals.append(seconds)
        return threading.Timer(2, callback)

    adapter = SubprocessStructuredReviewAdapter(timer_factory=short_timer)
    monkeypatch.chdir(w.source)
    result = CliRunner().invoke(
        cli,
        ["agent", "review", "implementation", "--target", str(w.active)],
        env=w.env,
        obj=CliAdapters(structured_review=adapter),
    )
    assert result.exit_code and "Architecture" in result.output and "provider timed out" in result.output, result.output
    assert intervals == [3600] * 3
    w.provider.assert_reaped("Architecture")
    assert "Review agent ID:" not in result.output
    assert json.loads((w.active.parent / "completion.json").read_text())["readiness"] == "pending"
    assert (
        w.json("agent", "gate", "status", "--gate", "implementation-review", "--target", str(w.active))["state"]
        == "QUALITY_GATE_REQUIRED"
    )
    assert not assess(w, "--local-only")["eligible"]
