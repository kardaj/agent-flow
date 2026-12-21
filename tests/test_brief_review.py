"""Joint sign-off through the installed brief review commands."""

import json
import os
import select
import shutil
import subprocess
from pathlib import Path

import pytest
from fakes import StructuredReviewProvider, WorkflowWorkspace
from prompt_checks import assert_delivery_guidance, assert_design_guidance, assert_review_role


@pytest.fixture
def pair(tmp_path, request):
    w = WorkflowWorkspace(tmp_path)
    w.run("init", "--mode", getattr(request, "param", "embedded"), "--no-agent")
    w.target = Path(w.run("new", "test-review").stdout.strip())
    provider = StructuredReviewProvider(tmp_path / "reviews")
    w.env["PATH"] = str(provider.directory) + os.pathsep + w.env["PATH"]
    provider.brief_pair()
    provider.await_lenses("general", "feasibility")
    w.provider = provider
    w.log = tmp_path / "pair.log"
    w.review = ("agent", "review", "brief", "--target", str(w.target), "-o", str(w.log))
    w.gate = ("agent", "gate", "mark-clean", "--target", str(w.target), "--review-agent-id")
    return w


def propose_reservation_flag(target):
    target.write_text(target.read_text() + "\nPrevent duplicate reservations. Consider a status flag.\n")


@pytest.mark.parametrize("pair", ["embedded", "stealth"], indirect=True)
def test_design_guidance_follows_managed_brief(pair):
    w = pair
    propose_reservation_flag(w.target)
    assert_design_guidance(w.run("agent", "prompt", "clarify").stdout, "clarify")
    assert_design_guidance(w.run("agent", "clarify", "0001").stdout, "clarify")
    approval(w)
    assert_design_guidance((w.provider.directory / "prompt-general").read_text())
    assert_design_guidance((w.provider.directory / "prompt-feasibility").read_text(), "feasibility")
    ordinary = w.source / "ordinary.md"
    ordinary.write_text(w.target.read_text())
    w.run("agent", "review", "brief", "--target", str(ordinary))
    assert_design_guidance((w.provider.directory / "prompt-feasibility").read_text())


def approval(w):
    output = w.run(*w.review).stdout
    assert output.count("Review agent ID: ") == 1 and output.endswith("## Readiness\nready\n")
    return output.split("Review agent ID: ")[1].splitlines()[0]


@pytest.mark.parametrize(("held", "other"), [("general", "feasibility"), ("feasibility", "general")])
def test_one_answer_cannot_authorize_the_gate(pair, held, other):
    w = pair
    with (
        w.provider.hold_reply(held) as (await_reply, release),
        subprocess.Popen(
            ["agent-flow", *w.review],
            cwd=w.source,
            env=w.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as process,
    ):
        try:
            await_reply(other)
            status = w.json("agent", "validate", "brief-review", "0001")
            assert status["record"]["readiness"] == "pending"
            w.run(*w.gate, f"test-{other}-session-1", ok=False)
        finally:
            release()
        output, errors = process.communicate(timeout=20)
    assert process.returncode == 0, errors
    assert output.count("Review agent ID: ") == 1


def rollout_plan(brief: str, decision: str) -> str:
    heading = "## Desired Behavior\n"
    assert brief.count(heading) == 1
    return brief.replace(heading, f"{heading}\n## Rollout\n\n{decision}\n")


def test_clarification_requires_a_revised_plan_and_fresh_paired_approval(pair):
    w = pair
    owner = w.run("agent", "prompt", "clarify").stdout
    assert owner.count("review brief --target <brief> -o <log>") == 1
    assert_delivery_guidance(owner, planning=True)
    original = w.target.read_text()
    proposal = (
        "Require PR checks before publication and a pilot before expansion. "
        "Wait for producer deployment before testing either sibling or deciding the live consumer contract."
    )
    w.target.write_text(rollout_plan(original, proposal))
    finding = "PR checks require publication. Require them before operator handoff. Keep the pilot before expansion."
    finding += " Test siblings locally now. Only the consumer contract decision needs the deployed producer."
    w.provider.complete_lens("feasibility", {"report": finding, "readiness": "needs clarification"})
    output = w.run(*w.review).stdout
    assert finding in output and output.endswith("## Readiness\nneeds clarification\n")
    prompt = (w.provider.directory / "prompt-feasibility").read_text()
    assert_review_role(prompt, "feasibility")
    assert_review_role((w.provider.directory / "prompt-general").read_text(), "general")
    assert "`## Rollout`" in prompt
    assert "Review agent ID:" not in output
    assert w.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_REQUIRED"

    # The user agrees to narrow the dependency and keep both later checks.
    revision = (
        "Test both siblings locally. Run PR checks after publication and before handoff. "
        "Only decide the consumer contract after the operator deploys the producer. Pilot before expansion."
    )
    w.target.write_text(rollout_plan(original, revision))
    w.run("agent", "validate", "brief", str(w.target))
    w.provider.brief_pair()
    w.run(*w.gate, approval(w))
    assert w.provider.lens_launches("general") == w.provider.lens_launches("feasibility") == 2
    assert w.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_FRESH"
    w.target.write_text(rollout_plan(original, proposal))
    assert w.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_REQUIRED"


def test_delivery_instructions_switch_from_planning_to_implementation(pair):
    assert "add ## Rollout after Desired Behavior" in pair.target.read_text()
    assert "\n## Rollout\n" not in pair.target.read_text()
    pair.run(*pair.gate, approval(pair))
    for role in ("general", "feasibility"):
        prompt = (pair.provider.directory / f"prompt-{role}").read_text()
        assert_delivery_guidance(prompt, planning=True)
    pair.run("agent", "implement", "0001")
    for mode in ("implement", "review"):
        prompt = pair.run("agent", "prompt", mode).stdout
        assert_delivery_guidance(prompt, planning=False)


@pytest.mark.parametrize(
    ("general", "focused", "expected"),
    [
        ("ready", "needs clarification", "needs clarification"),
        ("needs clarification", "ready", "needs clarification"),
        ("conflicted", "needs clarification", "conflicted"),
        ("needs clarification", "conflicted", "conflicted"),
    ],
)
def test_joint_verdict_supersedes_unused_approval(pair, general, focused, expected):
    w = pair
    old = approval(w)
    w.provider.brief_pair(general, focused)
    report = w.run(*w.review).stdout
    assert report.endswith(f"## Readiness\n{expected}\n")
    assert "Review agent ID:" not in report
    assert "Checked general" in report and "Checked feasibility" in report
    w.run(*w.gate, old, ok=False)


@pytest.mark.parametrize("role", ["general", "feasibility"])
@pytest.mark.parametrize("exit_code", [0, 7])
def test_failed_review_preserves_both_findings_and_requires_fresh_pair(pair, role, exit_code):
    w = pair
    finding = "A live pilot must precede expansion."
    report = {"report": finding}
    if exit_code:
        report["readiness"] = "ready"
    w.provider.complete_lens(role, report, returncode=exit_code)
    other = "general" if role == "feasibility" else "feasibility"
    result = w.run(*w.review, ok=False)
    assert result.returncode == (exit_code or 1)
    assert f"{role.title()} review failed" in result.stdout
    assert finding in result.stdout
    assert finding in w.log.read_text().split(f"{role.title()} review failed", 1)[1]
    assert w.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_REQUIRED"
    assert f"Checked {other}" in result.stdout and "Review agent ID:" not in result.stdout
    assert f"Checked {other}" in w.log.read_text()
    w.provider.brief_pair()
    token = approval(w)
    w.run(*w.gate, "test-general-session-2", ok=False)
    w.run(*w.gate, token)
    assert w.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_FRESH"


def test_default_checks_and_resume_reject_changed_active_brief(pair):
    w = pair
    w.run(*w.gate, approval(w))
    w.run("agent", "implement", "0001")
    gate = ("agent", "gate", "status", "--gate", "brief-review")
    assert w.json(*gate)["state"] == "QUALITY_GATE_FRESH"
    w.run("agent", "implement", "0001")
    active = w.source / "changes/current/CHANGE.md"
    active.write_text(active.read_text() + "\nChanged scope\n")
    assert w.json(*gate)["reason"] == "target_changed"
    assert w.json("agent", "status")["checks"]["brief_review_gate"]["reason"] == "target_changed"
    assert "target_changed" in w.run("agent", "implement", "0001", ok=False).stderr


def test_changed_inputs_block_approval_and_recording(pair):
    w = pair
    token = approval(w)
    w.target.write_text(w.target.read_text() + "\nChanged scope\n")
    w.run(*w.gate, token, ok=False)
    w.provider.change_during_lens("feasibility", w.target, "different contract")
    result = w.run(*w.review, ok=False)
    assert "Stale brief review" in result.stderr
    assert "Review agent ID:" not in result.stdout


@pytest.mark.parametrize(
    ("asset", "role"),
    [
        ("design-principles.md.j2", "Feasibility"),
        ("review-brief.md.j2", "General"),
        ("review-feasibility.md.j2", "Feasibility"),
    ],
)
def test_missing_prompt_revokes_old_pair_before_launch(pair, asset, role):
    w = pair
    old = approval(w)
    w.run(*w.gate, old)
    package = w.base / "incomplete" / "agent_flow"
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "agent_flow", package, ignore=shutil.ignore_patterns("__pycache__", asset)
    )
    w.env["PYTHONPATH"] = str(package.parent)
    result = w.run(*w.review, ok=False)
    assert role in result.stderr and asset in result.stderr and asset in w.log.read_text()
    assert w.provider.lens_launches("general") == w.provider.lens_launches("feasibility") == 1
    assert w.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_REQUIRED"


@pytest.mark.parametrize(
    ("provider", "argument"),
    [
        ("codex", "resume"),
        ("claude", "--continue"),
        ("claude", "--session-id=test-session"),
        ("claude", "-rtest-session"),
        ("claude", "--fork-session"),
    ],
)
def test_brief_review_rejects_session_reuse_before_launch(pair, provider, argument):
    w = pair
    (w.source / "agent-flow.config").write_text(
        '[project]\nflavor="python-lib"\n[review.claude]\nmodel="test-model"\n'
        f'[adapters.{provider}]\nargs=["{argument}"]\n'
    )
    w.log.write_text("previous transcript")
    result = w.run(*w.review, "--agent", provider, ok=False)
    assert "conflicts with the review invocation" in result.stderr
    assert not w.provider.calls.exists() and w.log.read_text() == "previous transcript"


def test_unavailable_provider_diagnoses_both_assignments(pair):
    w = pair
    config = w.source / "agent-flow.config"
    config.write_text('[project]\nflavor="python-lib"\n[adapters.codex]\ncommand="test-unavailable-provider"\n')
    result = w.run(*w.review, ok=False)
    for role in ("General", "Feasibility"):
        assert role in result.stderr and role in w.log.read_text()
    assert "Review agent ID:" not in result.stdout


def test_unopenable_transcript_prevents_both_launches(pair):
    pair.log.mkdir()
    result = pair.run(*pair.review, ok=False)
    assert str(pair.log) in result.stderr
    assert not pair.provider.calls.exists()
    assert "Review agent ID:" not in result.stdout
    assert pair.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_REQUIRED"


@pytest.mark.parametrize("exit_code", [0, 7])
def test_closed_transcript_drains_both_and_preserves_provider_status(pair, exit_code):
    w = pair
    tools = w.provider.directory
    w.provider.complete_lens("general", {"report": "Checked general", "readiness": "ready"}, returncode=exit_code)
    hold = tools / "hold-general"
    os.mkfifo(hold)
    os.mkfifo(w.log)
    # Keep one provider waiting until the transcript reader has closed. Its
    # report will hit a broken pipe even if the other provider already exited.
    with (
        hold.open("r+b", buffering=0) as release,
        w.log.open("r+b", buffering=0) as reader,
        subprocess.Popen(
            ["agent-flow", *w.review],
            cwd=w.source,
            env=w.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as process,
    ):
        try:
            assert select.select([reader], [], [], 20)[0]
            assert b"General" in reader.read(1024)
        finally:
            reader.close()
            release.write(b"finish\n")
        output, errors = process.communicate(timeout=30)
    assert process.returncode == (exit_code or 1)
    assert "Checked feasibility" in output and "Review agent ID:" not in output
    assert all((tools / f"finished-{role}").exists() for role in ("general", "feasibility"))
    assert "review output log failed" in errors
    assert w.json("agent", "validate", "brief-review", "0001")["state"] == "QUALITY_GATE_REQUIRED"


def test_log_failure_drains_both_without_approval(pair, monkeypatch):
    import io

    from click.testing import CliRunner

    from agent_flow.cli import CliAdapters, cli

    w = pair

    class BrokenLog(io.BytesIO):
        def write(self, content):
            raise OSError("test log full")

    monkeypatch.chdir(w.source)
    for name, value in w.env.items():
        if os.environ.get(name) != value:
            monkeypatch.setenv(name, value)
    result = CliRunner().invoke(cli, w.review, obj=CliAdapters(workspace_log_opener=lambda _: BrokenLog()))
    assert result.exit_code != 0 and "test log full" in result.output
    assert "Checked general" in result.output and "Checked feasibility" in result.output
    assert "Review agent ID:" not in result.output


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_single_approval_requires_recovery_before_activation_and_resume(tmp_path, mode):
    w = WorkflowWorkspace(tmp_path)
    w.run("init", "--mode", mode, "--no-agent")
    queued = Path(w.run("new", "test-recovery").stdout.strip())
    for path in (queued, None):
        target = path or Path(w.json("agent", "current")["brief_path"])
        book = target.with_name("WORKBOOK.md")
        before = book.read_bytes() if book.exists() else None
        gate = Path(w.mark("brief-review", target)["record"])
        record = json.loads(gate.read_text())
        del record["assessments"]
        gate.write_text(json.dumps(record))
        assert w.json("agent", "gate", "status", "--target", str(target))["reason"] == "combined_review_required"
        w.run("agent", "implement", "0001", ok=False)
        w.mark("brief-review", target)
        w.run("agent", "implement", "0001")
        if before is not None:
            assert book.read_bytes() == before
