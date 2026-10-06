"""Per-brief review records exercised through disposable project CLIs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from agent_flow.project import Project


def _cli(root: Path, *args: str, git_bin: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if git_bin is not None:
        env["PATH"] = f"{git_bin}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        [str(root / ".agent-flow/cli.sh"), *args], cwd=root, env=env, capture_output=True, text=True, check=False
    )


def _json_cli(root: Path, *args: str) -> dict[str, object]:
    result = _cli(root, *args)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _mark(root: Path, brief: Path, reviewer: str) -> Path:
    result = _json_cli(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "brief-review",
        "--target",
        str(brief.relative_to(root)),
        "--review-agent-id",
        reviewer,
    )
    return Path(result["record"])


def _status(root: Path, brief: Path) -> dict[str, object]:
    return _json_cli(
        root, "agent", "gate", "status", "--gate", "brief-review", "--target", str(brief.relative_to(root))
    )


def _disable_start_branches(root: Path) -> None:
    with (root / "agent-flow.config").open("a") as config:
        config.write("\n[git]\ncreate_branch_on_start = false\n")


def test_cli_init_lists_queued_review_gate_in_gitignore(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "example"\n')
    source_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{source_root}{os.pathsep}{env['PYTHONPATH']}" if env.get("PYTHONPATH") else str(source_root)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from agent_flow.cli import main; main()",
            "init",
            "--name",
            "Example",
            "--flavor",
            "python-lib",
            "--no-agents-md",
            "--no-agent",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    entries = (tmp_path / ".gitignore").read_text().splitlines()
    assert "changes/current/" in entries
    assert "changes/briefs/.gates/" in entries


def test_queued_reviews_stay_independent_and_started_record_moves(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    a = project.new_change("first")
    b = project.new_change("second")
    a_record = _mark(tmp_path, a.path, "review-a")
    b_record = _mark(tmp_path, b.path, "review-b")
    before = a_record.read_bytes()
    b_before = b_record.read_bytes()
    assert a_record != b_record
    assert _status(tmp_path, a.path)["state"] == "QUALITY_GATE_FRESH"
    assert _status(tmp_path, b.path)["state"] == "QUALITY_GATE_FRESH"
    assert _json_cli(tmp_path, "agent", "validate", "brief-review", a.id)["state"] == "QUALITY_GATE_FRESH"

    _disable_start_branches(tmp_path)
    started = _cli(tmp_path, "start", a.id)
    assert started.returncode == 0, started.stderr
    current_record = tmp_path / "changes/current/gates/brief-review.json"
    assert not a_record.exists()
    assert current_record.read_bytes() == before
    assert b_record.exists()
    assert b_record.read_bytes() == b_before
    assert _status(tmp_path, b.path)["state"] == "QUALITY_GATE_FRESH"
    assert _json_cli(tmp_path, "agent", "status")["checks"]["brief_review_gate"]["state"] == "QUALITY_GATE_FRESH"
    targeted_current = _status(tmp_path, tmp_path / "changes/current/CHANGE.md")
    assert targeted_current["state"] == "QUALITY_GATE_REQUIRED"
    assert targeted_current["reason"] == "target_changed"
    assert _json_cli(tmp_path, "agent", "gate", "status", "--gate", "brief-review")["state"] == "QUALITY_GATE_FRESH"
    assert _mark(tmp_path, tmp_path / "changes/current/CHANGE.md", "active") == current_record
    assert json.loads(current_record.read_text())["review_agent_id"] == "active"
    assert _status(tmp_path, tmp_path / "changes/current/CHANGE.md")["state"] == "QUALITY_GATE_FRESH"


def test_missing_or_failed_start_keeps_queued_record(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    a = project.new_change("first")
    b = project.new_change("second")
    record = _mark(tmp_path, a.path, "review-a")
    before = record.read_bytes()
    b_before = b.path.read_bytes()
    assert _cli(tmp_path, "start", b.id).returncode != 0
    assert _status(tmp_path, b.path)["reason"] == "no_record"
    assert b.path.read_bytes() == b_before
    assert record.read_bytes() == before
    assert not (tmp_path / "changes/current/CHANGE.md").exists()

    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = branch ]; then echo main; exit 0; fi\n'
        'if [ "$1" = rev-parse ]; then exit 1; fi\n'
        "echo branch failure >&2; exit 1\n"
    )
    fake_git.chmod(0o755)
    failed = _cli(tmp_path, "start", a.id, git_bin=fake_bin)
    assert failed.returncode != 0
    assert "branch failure" in failed.stderr
    assert record.read_bytes() == before
    assert not (tmp_path / "changes/current/gates/brief-review.json").exists()


def test_finish_archives_the_moved_brief_review_record(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("first")
    queued = _mark(tmp_path, brief.path, "review-a")
    before = queued.read_bytes()
    _disable_start_branches(tmp_path)
    assert _cli(tmp_path, "start", brief.id).returncode == 0
    finished = _cli(tmp_path, "finish")
    assert finished.returncode == 0, finished.stderr
    assert (tmp_path / "changes/done" / brief.id / "gates/brief-review.json").read_bytes() == before
    assert not queued.exists()
    assert not (tmp_path / "changes/current/gates/brief-review.json").exists()
    assert not (tmp_path / "changes/current/gates").exists()

    next_brief = project.new_change("second")
    next_record = _mark(tmp_path, next_brief.path, "review-b")
    restarted = _cli(tmp_path, "start", next_brief.id)
    assert restarted.returncode == 0, restarted.stderr
    assert not next_record.exists()
    assert (tmp_path / "changes/current/gates/brief-review.json").exists()


def test_late_start_failure_rolls_back_current_files_and_queued_brief(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("first")
    source_before = brief.path.read_bytes()
    queued = _mark(tmp_path, brief.path, "review-a")
    gate_before = queued.read_bytes()
    existing = tmp_path / "changes/current/notes.md"
    existing.write_text("keep me\n")
    broken_template = tmp_path / ".agent-flow/templates/briefs/workbook.md.j2"
    broken_template.parent.mkdir(parents=True)
    broken_template.write_text("{% if %}\n")
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = branch ]; then if [ -f branch-state ]; then cat branch-state; else echo main; fi; exit 0; fi\n'
        'if [ "$1" = rev-parse ]; then exit 1; fi\n'
        'if [ "$1" = switch ] && [ "$2" = -c ]; then printf "%s\\n" "$3" > branch-state; exit 0; fi\n'
        "exit 1\n"
    )
    fake_git.chmod(0o755)

    failed = _cli(tmp_path, "start", brief.id, git_bin=fake_bin)
    assert failed.returncode != 0
    assert (tmp_path / "branch-state").read_text().strip() == f"change/{brief.id}"
    assert brief.path.read_bytes() == source_before
    assert queued.read_bytes() == gate_before
    assert not (tmp_path / "changes/current/CHANGE.md").exists()
    assert not (tmp_path / "changes/current/WORKBOOK.md").exists()
    assert not (tmp_path / "changes/current/gates/brief-review.json").exists()
    assert existing.read_text() == "keep me\n"


def test_start_preserves_existing_current_gate_and_queued_gate(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("first")
    source_before = brief.path.read_bytes()
    queued = _mark(tmp_path, brief.path, "review-a")
    queued_before = queued.read_bytes()
    current_gate = tmp_path / "changes/current/gates/brief-review.json"
    current_gate.write_text('{"gate": "brief-review", "readiness": "ready", "target": "legacy"}\n')
    current_before = current_gate.read_bytes()
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> git-calls\nexit 1\n')
    fake_git.chmod(0o755)

    failed = _cli(tmp_path, "start", brief.id, git_bin=fake_bin)
    assert failed.returncode != 0
    assert "brief review record already exists" in failed.stderr
    assert not (tmp_path / "git-calls").exists()
    assert brief.path.read_bytes() == source_before
    assert queued.read_bytes() == queued_before
    assert current_gate.read_bytes() == current_before
    assert not (tmp_path / "changes/current/CHANGE.md").exists()


def test_edit_invalidate_and_invalid_targets_are_scoped(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    a = project.new_change("first")
    b = project.new_change("second")
    a_record = _mark(tmp_path, a.path, "review-a")
    b_record = _mark(tmp_path, b.path, "review-b")
    b_before = b_record.read_bytes()
    assert _json_cli(tmp_path, "agent", "validate", "brief-review", a.id)["state"] == "QUALITY_GATE_FRESH"
    assert _json_cli(tmp_path, "agent", "validate", "brief-review", b.id)["state"] == "QUALITY_GATE_FRESH"
    a.path.write_text(a.path.read_text() + "\nAdded detail.\n")
    assert _status(tmp_path, a.path)["reason"] == "target_changed"
    assert _status(tmp_path, b.path)["state"] == "QUALITY_GATE_FRESH"
    assert _json_cli(tmp_path, "agent", "validate", "brief-review", a.id)["reason"] == "target_changed"
    assert _json_cli(tmp_path, "agent", "validate", "brief-review", b.id)["state"] == "QUALITY_GATE_FRESH"
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "invalidate",
        "--gate",
        "brief-review",
        "--target",
        str(a.path.relative_to(tmp_path)),
        "--reason",
        "withdrawn",
    )
    assert _status(tmp_path, a.path)["reason"] == "not_ready"
    assert _status(tmp_path, b.path)["state"] == "QUALITY_GATE_FRESH"
    assert b_record.read_bytes() == b_before

    nested = tmp_path / "changes/briefs/nested"
    nested.mkdir()
    (nested / "inside.md").write_text("brief\n")
    (tmp_path / "outside.md").write_text("brief\n")
    before_files = {path.relative_to(tmp_path): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    for target in (
        "outside.md",
        "changes/briefs/nested/inside.md",
        "changes/current/OTHER.md",
        "changes/current/CHANGE.md",
    ):
        for command in (
            ("mark-clean", "--review-agent-id", "review-x"),
            ("invalidate", "--reason", "withdrawn"),
        ):
            result = _cli(
                tmp_path, "agent", "gate", *command[:1], "--gate", "brief-review", "--target", target, *command[1:]
            )
            assert result.returncode != 0
            assert "brief_review_target_invalid" in result.stderr
    after_files = {path.relative_to(tmp_path): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    assert after_files == before_files
    status = _cli(tmp_path, "agent", "gate", "status", "--gate", "brief-review", "--target", "outside.md")
    assert status.returncode == 0, status.stderr
    assert json.loads(status.stdout)["reason"] == "no_record"
    assert sorted(path.name for path in a_record.parent.glob("*.json")) == sorted([a_record.name, b_record.name])


def test_queued_record_name_comes_from_file_and_rejects_alias(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("safe")
    brief.path.write_text(brief.path.read_text().replace(f"id: {brief.id}", "id: ../escape"))
    record = _mark(tmp_path, brief.path, "review-a")
    assert record.name == f"{brief.path.stem}.json"
    assert not (tmp_path / "changes/escape.json").exists()

    alias = tmp_path / "alias.md"
    alias.symlink_to(brief.path)
    result = _cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "brief-review",
        "--target",
        "alias.md",
        "--review-agent-id",
        "review-b",
    )
    assert result.returncode != 0
    assert "brief_review_target_invalid" in result.stderr


def test_sync_migrates_only_unclaimed_queued_record_and_doctor_warns(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    help_data = _json_cli(tmp_path, "agent", "config", "help")
    integration = next(item for item in help_data["extension_points"] if item["table"] == "integration")
    assert "changes/current/" in integration["fields"]["manage_gitignore"]
    assert "changes/briefs/.gates/" in integration["fields"]["manage_gitignore"]
    assert "changes/briefs/.gates/" in (tmp_path / ".gitignore").read_text().splitlines()
    a = project.new_change("first")
    legacy = tmp_path / "changes/current/gates/brief-review.json"
    record = _mark(tmp_path, a.path, "review-a")
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_bytes(record.read_bytes())
    record.unlink()
    before = legacy.read_bytes()
    assert _cli(tmp_path, "sync").returncode == 0
    assert record.read_bytes() == before
    assert not legacy.exists()
    assert _status(tmp_path, a.path)["state"] == "QUALITY_GATE_FRESH"
    assert _cli(tmp_path, "sync").returncode == 0
    assert record.read_bytes() == before
    assert "changes/briefs/.gates/" in (tmp_path / ".gitignore").read_text().splitlines()

    legacy.write_bytes(before)
    assert _cli(tmp_path, "sync").returncode == 0
    assert legacy.read_bytes() == before
    assert record.read_bytes() == before
    orphan = record.parent / "missing.json"
    orphan.write_text("{}\n")
    (tmp_path / ".gitignore").write_text("changes/current/\n")
    with (tmp_path / "agent-flow.config").open("a") as config:
        config.write("\n[integration]\nmanage_gitignore = false\n")
    ignore_before = (tmp_path / ".gitignore").read_bytes()
    assert _cli(tmp_path, "sync").returncode == 0
    assert (tmp_path / ".gitignore").read_bytes() == ignore_before
    diagnosis = _json_cli(tmp_path, "agent", "doctor")
    assert diagnosis["ok"] is True
    warnings = diagnosis["warnings"]
    codes = [warning["code"] for warning in warnings]
    assert "brief_gates_not_gitignored" in codes
    assert any(
        warning["code"] == "brief_review_record_orphaned" and warning["path"] == str(orphan) for warning in warnings
    )


def test_start_succeeds_after_sync_migrates_legacy_record(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    a = project.new_change("first")
    legacy = tmp_path / "changes/current/gates/brief-review.json"
    record = _mark(tmp_path, a.path, "review-a")
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_bytes(record.read_bytes())
    record.unlink()
    assert _cli(tmp_path, "sync").returncode == 0
    assert record.exists()
    assert not legacy.exists()
    _disable_start_branches(tmp_path)
    started = _cli(tmp_path, "start", a.id)
    assert started.returncode == 0, started.stderr
    assert not record.exists()
    assert legacy.exists()


def test_sync_leaves_legacy_record_for_current_or_nonqueued_target(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    a = project.new_change("first")
    legacy = tmp_path / "changes/current/gates/brief-review.json"
    queued = _mark(tmp_path, a.path, "review-a")
    legacy.write_bytes(queued.read_bytes())
    queued.unlink()
    (tmp_path / "changes/current/CHANGE.md").write_text("active\n")
    assert _cli(tmp_path, "sync").returncode == 0
    assert legacy.exists()
    assert not queued.exists()

    (tmp_path / "changes/current/CHANGE.md").unlink()
    contents = json.loads(legacy.read_text())
    contents["target"] = "outside.md"
    legacy.write_text(json.dumps(contents))
    assert _cli(tmp_path, "sync").returncode == 0
    assert legacy.exists()
    assert not queued.exists()


def test_brief_gate_files_do_not_stale_implementation_review(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("first")
    (tmp_path / "changes/current/CHANGE.md").write_text("current\n")
    (tmp_path / "agent-flow.config").write_text(
        (tmp_path / "agent-flow.config").read_text() + "\n[integration]\nmanage_gitignore = false\n"
    )
    # The Git fake reports this record as tracked even though .gitignore management is disabled.
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        '#!/bin/sh\nif [ "$1 $2" = "ls-files --stage" ]; then exit 0; fi\n'
        'if [ "$1" = ls-files ]; then cat fake-git-tracked-files; exit 0; fi\nexit 1\n'
    )
    fake_git.chmod(0o755)
    (tmp_path / "fake-git-tracked-files").write_bytes(b"changes/briefs/.gates/0001-first.json\0")
    marked = _cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-implementation",
        git_bin=fake_bin,
    )
    assert marked.returncode == 0, marked.stderr
    _mark(tmp_path, brief.path, "review-brief")
    status = _cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=fake_bin)
    assert status.returncode == 0, status.stderr
    assert json.loads(status.stdout)["state"] == "QUALITY_GATE_FRESH"


def test_explicit_queued_record_target_stales_after_review_update(tmp_path: Path) -> None:
    project = Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    brief = project.new_change("first")
    record = _mark(tmp_path, brief.path, "review-a")
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        '#!/bin/sh\nif [ "$1 $2" = "ls-files --stage" ]; then exit 0; fi\n'
        'if [ "$1" = ls-files ]; then cat fake-git-tracked-files; exit 0; fi\nexit 1\n'
    )
    fake_git.chmod(0o755)
    (tmp_path / "fake-git-tracked-files").write_bytes(f"{record.relative_to(tmp_path)}\0".encode())
    marked = _cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(record.relative_to(tmp_path)),
        "--review-agent-id",
        "review-implementation",
        git_bin=fake_bin,
    )
    assert marked.returncode == 0, marked.stderr
    _mark(tmp_path, brief.path, "review-b")
    status = _cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=fake_bin)
    assert status.returncode == 0, status.stderr
    result = json.loads(status.stdout)
    assert result["state"] == "QUALITY_GATE_REQUIRED"
    assert result["reason"] == "target_changed"
    assert result["workspace_changes"] is None
