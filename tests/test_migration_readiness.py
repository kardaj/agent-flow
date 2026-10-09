"""PennyBird migration contracts exercised through installed project CLIs."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from agent_flow.project import Project


def _cli(root: Path, *args: str, git_bin: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if git_bin is not None:
        env["PATH"] = f"{git_bin}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        [str(root / ".agent-flow/cli.sh"), *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        input="y\n",
        check=False,
    )


def _json_cli(root: Path, *args: str, git_bin: Path | None = None) -> dict[str, object]:
    result = _cli(root, *args, git_bin=git_bin)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _fake_git(root: Path, files: list[str]) -> Path:
    directory = root / "fake-bin"
    directory.mkdir()
    git = directory / "git"
    git.write_text(
        "#!/bin/sh\n"
        'if [ "$1 $2" = "ls-files --stage" ]; then exit 0; fi\n'
        'if [ "$1" = ls-files ]; then cat fake-git-files; exit 0; fi\n'
        "echo unsupported git request >&2\nexit 1\n"
    )
    git.chmod(0o755)
    _git_files(root, files)
    return directory


def _git_files(root: Path, files: list[str]) -> None:
    (root / "fake-git-files").write_bytes(b"".join(path.encode() + b"\0" for path in files))


def test_embedded_gate_tracks_workspace_and_ignores_generated_state(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    target = tmp_path / "changes/current/CHANGE.md"
    target.write_text("brief one\n")
    source = tmp_path / "source.txt"
    source.write_text("one\n")
    git_bin = _fake_git(tmp_path, ["source.txt"])
    gate = ("agent", "gate", "status", "--gate", "implementation-review")
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-1",
    )

    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["reason"] == "no_record"
    _json_cli(tmp_path, *mark, "--readiness", "needs work", git_bin=git_bin)
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["reason"] == "not_ready"
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["state"] == "QUALITY_GATE_FRESH"
    assert (
        _json_cli(tmp_path, "agent", "status", git_bin=git_bin)["checks"]["implementation_review_gate"]["reason"]
        is None
    )

    (tmp_path / "changes/current/notes.md").write_text("new workbook note\n")
    (tmp_path / "ignored-output.log").write_text("untracked ignored content\n")
    _json_cli(tmp_path, "agent", "workbook", "append", "--kind", "note", "--title", "checkpoint", git_bin=git_bin)
    assert _cli(tmp_path, "sync", git_bin=git_bin).returncode == 0
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["state"] == "QUALITY_GATE_FRESH"

    (tmp_path / ".gitignore").write_text("*.secret\n")
    ignored_but_tracked = tmp_path / "tracked.secret"
    ignored_but_tracked.write_text("one\n")
    _git_files(tmp_path, ["source.txt", "tracked.secret"])
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["added"] == ["tracked.secret"]
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    ignored_but_tracked.write_text("two\n")
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["changed"] == ["tracked.secret"]
    _json_cli(tmp_path, *mark, git_bin=git_bin)

    source.write_text("two\n")
    changed = _json_cli(tmp_path, *gate, git_bin=git_bin)
    assert changed["reason"] == "workspace_changed"
    assert changed["workspace_changes"] == {"added": [], "changed": ["source.txt"], "removed": []}
    assert (
        _json_cli(tmp_path, "agent", "status", git_bin=git_bin)["checks"]["implementation_review_gate"][
            "workspace_changes"
        ]
        == changed["workspace_changes"]
    )

    _json_cli(tmp_path, *mark, git_bin=git_bin)
    added = tmp_path / "new.txt"
    added.write_text("untracked\n")
    _git_files(tmp_path, ["source.txt", "tracked.secret", "new.txt"])
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["added"] == ["new.txt"]
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    source.unlink()
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["removed"] == ["source.txt"]


def test_embedded_gate_tracks_executable_symlinks_overrides_and_old_records(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    target = tmp_path / "changes/current/CHANGE.md"
    target.write_text("brief\n")
    script = tmp_path / "run.sh"
    script.write_text("exit 0\n")
    link = tmp_path / "missing-link"
    link.symlink_to("missing-target")
    folder = tmp_path / "folder"
    folder.mkdir()
    directory_link = tmp_path / "directory-link"
    directory_link.symlink_to(folder, target_is_directory=True)
    git_bin = _fake_git(tmp_path, ["run.sh", "missing-link", "directory-link"])
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-1",
    )
    gate = ("agent", "gate", "status", "--gate", "implementation-review")
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    script.chmod(0o655)
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["state"] == "QUALITY_GATE_FRESH"
    script.chmod(0o755)
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["changed"] == ["run.sh"]
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    link.unlink()
    link.symlink_to("another-target")
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["changed"] == ["missing-link"]
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    directory_link.unlink()
    directory_link.symlink_to("another-folder", target_is_directory=True)
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["changed"] == ["directory-link"]

    _json_cli(tmp_path, *mark, git_bin=git_bin)
    override = tmp_path / ".agent-flow/templates/prompts/implement.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text("custom prompt\n")
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["workspace_changes"]["added"] == [
        ".agent-flow/templates/prompts/implement.md.j2"
    ]
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    target.write_text("brief changed\n")
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["reason"] == "target_changed"

    record_path = tmp_path / "changes/current/gates/implementation-review.json"
    record = json.loads(record_path.read_text())
    record.pop("workspace_fingerprint")
    record_path.write_text(json.dumps(record))
    assert _json_cli(tmp_path, *gate, git_bin=git_bin)["reason"] == "record_outdated"


@pytest.mark.parametrize(
    "target_path",
    ["changes/current/WORKBOOK.md", "changes/current/notes.md", ".agent-flow/cli.sh"],
)
def test_explicit_target_changes_stale_gate_even_when_workspace_excludes_it(tmp_path: Path, target_path: str) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    target = tmp_path / target_path
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("first\n")
    git_bin = _fake_git(tmp_path, [])
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        target_path,
        "--review-agent-id",
        "review-1",
        git_bin=git_bin,
    )
    target.write_bytes(target.read_bytes() + b"\n# changed\n")
    status = _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)
    assert status["reason"] == "target_changed"
    assert status["workspace_changes"] is None


def test_explicit_excluded_target_executable_bit_stales_gate(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    target = tmp_path / ".agent-flow/agent-flow.pyz"
    target.chmod(0o644)
    git_bin = _fake_git(tmp_path, [])
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        ".agent-flow/agent-flow.pyz",
        "--review-agent-id",
        "review-1",
        git_bin=git_bin,
    )
    target.chmod(0o755)
    status = _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)
    assert status["reason"] == "target_changed"
    assert status["workspace_changes"] is None


def test_brief_review_preserves_relative_target_in_record(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    target = tmp_path / "changes/current/CHANGE.md"
    target.write_text("brief\n")
    record_path = _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "brief-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-1",
    )["record"]
    assert json.loads(Path(record_path).read_text())["target"] == "changes/current/CHANGE.md"


def test_template_walk_failure_keeps_gate_required(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    (tmp_path / "changes/current/CHANGE.md").write_text("brief\n")
    override = tmp_path / ".agent-flow/templates/private/implement.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text("custom\n")
    git_bin = _fake_git(tmp_path, [])
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-1",
    )
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    record = tmp_path / "changes/current/gates/implementation-review.json"
    original_record = record.read_bytes()
    override.parent.chmod(0)
    try:
        status = _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)
        assert status["reason"] == "workspace_unfingerprintable"
        assert "private" in status["detail"]
        failed = _cli(tmp_path, *mark, git_bin=git_bin)
        assert failed.returncode != 0
        assert "workspace_unfingerprintable" in failed.stderr
        assert record.read_bytes() == original_record
    finally:
        override.parent.chmod(0o755)


def test_embedded_gate_reports_git_failure_without_record(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    target = tmp_path / "changes/current/CHANGE.md"
    target.write_text("brief\n")
    git_bin = _fake_git(tmp_path, [])
    (git_bin / "git").write_text("#!/bin/sh\necho no repository >&2\nexit 128\n")
    mark = _cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-1",
        git_bin=git_bin,
    )
    assert mark.returncode != 0
    assert "workspace_unfingerprintable" in mark.stderr
    assert not (tmp_path / "changes/current/gates/implementation-review.json").exists()


def test_embedded_gate_reports_workspace_change_for_fingerprinted_target(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    active_brief = tmp_path / "changes/current/CHANGE.md"
    active_brief.write_text("brief one\n")
    source = tmp_path / "source.py"
    source.write_text("value = 1\n")
    git_bin = _fake_git(tmp_path, ["source.py"])
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "source.py",
        "--review-agent-id",
        "review-1",
        git_bin=git_bin,
    )
    source.write_text("value = 2\n")
    status = _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)
    assert status["reason"] == "workspace_changed"
    assert status["workspace_changes"]["changed"] == ["source.py"]
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "source.py",
        "--review-agent-id",
        "review-2",
        git_bin=git_bin,
    )
    active_brief.write_text("brief two\n")
    status = _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)
    assert status["reason"] == "target_changed"
    assert status["workspace_changes"] is None
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "source.py",
        "--review-agent-id",
        "review-3",
        git_bin=git_bin,
    )
    active_brief.chmod(0o755)
    assert (
        _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)["reason"]
        == "target_changed"
    )


def test_embedded_gate_reports_git_failure_after_clean_record(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    (tmp_path / "changes/current/CHANGE.md").write_text("brief\n")
    git_bin = _fake_git(tmp_path, [])
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-1",
        git_bin=git_bin,
    )
    (git_bin / "git").write_text("#!/bin/sh\necho git unavailable >&2\nexit 128\n")
    status = _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)
    assert status["reason"] == "workspace_unfingerprintable"
    assert "git unavailable" in status["detail"]


def test_embedded_gate_reports_unreadable_fingerprinted_file(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    (tmp_path / "changes/current/CHANGE.md").write_text("brief\n")
    source = tmp_path / "source.txt"
    source.write_text("content\n")
    git_bin = _fake_git(tmp_path, ["source.txt"])
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        "changes/current/CHANGE.md",
        "--review-agent-id",
        "review-1",
    )
    _json_cli(tmp_path, *mark, git_bin=git_bin)
    source.chmod(0)
    try:
        status = _json_cli(tmp_path, "agent", "gate", "status", "--gate", "implementation-review", git_bin=git_bin)
        assert status["reason"] == "workspace_unfingerprintable"
        assert "source.txt" in status["detail"]
        failed = _cli(tmp_path, *mark, git_bin=git_bin)
        assert failed.returncode != 0
        assert "workspace_unfingerprintable" in failed.stderr
    finally:
        source.chmod(0o644)


def test_embedded_paths_numbering_and_retired_settings(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    config = tmp_path / "agent-flow.config"
    config.write_text(
        config.read_text()
        + '\n[workflow]\nsequence_digits = 3\nbriefs_dir = "elsewhere"\ndone_dir = "docs/features"\ncurrent_dir = "old/current"\n'
    )
    (tmp_path / "changes/briefs/001-old.md").write_text("old\n")
    (tmp_path / "changes/briefs/0003-new.md").write_text("new\n")
    history = tmp_path / "docs/features/030-history"
    history.mkdir(parents=True)
    before = config.read_bytes()
    assert _cli(tmp_path, "sync").returncode == 0
    assert config.read_bytes() == before
    warnings = _json_cli(tmp_path, "agent", "doctor")["warnings"]
    assert len([warning for warning in warnings if warning["code"] == "setting_retired"]) == 3
    created = _cli(tmp_path, "new", "next-feature")
    assert created.returncode == 0, created.stderr
    assert "004-next-feature.md" in created.stdout
    assert history.exists()
    help_text = json.dumps(_json_cli(tmp_path, "agent", "config", "help"))
    assert "briefs_dir" not in help_text
    assert "visual_moments" in help_text
    configure = _cli(tmp_path, "agent", "prompt", "configure").stdout
    assert "workflow.done_dir" in configure
    intended = tmp_path / "intended.config"
    intended.write_bytes(config.read_bytes())
    validated = _json_cli(tmp_path, "agent", "validate", "config", "--intended", str(intended))
    assert validated["ok"] is True
    assert len([warning for warning in validated["warnings"] if warning["code"] == "setting_retired"]) == 3


def test_embedded_retired_brief_and_current_paths_are_ignored(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    config = tmp_path / "agent-flow.config"
    config.write_text(config.read_text() + '\n[workflow]\nbriefs_dir = "old/briefs"\ncurrent_dir = "old/current"\n')
    old_brief = tmp_path / "old/briefs/0042-old.md"
    old_brief.parent.mkdir(parents=True)
    old_brief.write_text("old queued brief\n")
    old_current = tmp_path / "old/current/CHANGE.md"
    old_current.parent.mkdir(parents=True)
    old_current.write_text("old active change\n")
    assert _cli(tmp_path, "sync").returncode == 0
    assert _json_cli(tmp_path, "agent", "current") == {}
    created = _cli(tmp_path, "new", "fresh")
    assert created.returncode == 0, created.stderr
    assert (tmp_path / "changes/briefs/0001-fresh.md").exists()
    assert old_brief.read_text() == "old queued brief\n"
    assert old_current.read_text() == "old active change\n"


def test_embedded_fixed_layout_finish_does_not_move_old_history(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    config = tmp_path / "agent-flow.config"
    config.write_text(config.read_text() + '\n[workflow]\ndone_dir = "docs/features"\n\n[git]\nenabled = false\n')
    history = tmp_path / "docs/features/030-old/notes.md"
    history.parent.mkdir(parents=True)
    history.write_text("old feature\n")
    assert _cli(tmp_path, "sync").returncode == 0
    assert _cli(tmp_path, "new", "first").returncode == 0
    brief = next((tmp_path / "changes/briefs").glob("*.md"))
    _json_cli(
        tmp_path,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "brief-review",
        "--target",
        str(brief),
        "--review-agent-id",
        "review-1",
    )
    started = _cli(tmp_path, "implement", str(brief))
    assert started.returncode == 0, started.stderr
    assert _json_cli(tmp_path, "agent", "status")["checks"]["brief_review_gate"]["reason"] is None
    finished = _cli(tmp_path, "finish")
    assert finished.returncode == 0, finished.stderr
    assert (tmp_path / "changes/done/0001-first/CHANGE.md").exists()
    assert history.read_text() == "old feature\n"


def test_embedded_numbering_reads_mixed_width_archive_folders(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    config = tmp_path / "agent-flow.config"
    config.write_text(config.read_text() + "\n[workflow]\nsequence_digits = 3\n")
    (tmp_path / "changes/done/0007-old-change").mkdir()
    assert _cli(tmp_path, "sync").returncode == 0
    created = _cli(tmp_path, "new", "next-feature")
    assert created.returncode == 0, created.stderr
    assert "008-next-feature.md" in created.stdout
    brief = tmp_path / "changes/briefs/008-next-feature.md"
    mixed_width = tmp_path / "changes/briefs/0008-next-feature.md"
    mixed_width.write_text(brief.read_text().replace("008-next-feature", "0008-next-feature"))
    brief.unlink()
    validated = _json_cli(tmp_path, "agent", "validate", "brief", str(mixed_width))
    assert validated["ok"] is True
    assert not any(error["code"] in {"filename_sequence_mismatch", "id_mismatch"} for error in validated["errors"])


@pytest.mark.parametrize("flavor", ["swift-app", "web-app"])
def test_embedded_app_brief_requires_current_behavior(tmp_path: Path, flavor: str) -> None:
    Project.init(tmp_path, name="Example", flavor=flavor, update_agents_md=False)
    created = _cli(tmp_path, "new", "feature")
    assert created.returncode == 0, created.stderr
    brief = next((tmp_path / "changes/briefs").glob("*.md"))
    text = brief.read_text()
    assert text.index("## Request") < text.index("## Current Behavior") < text.index("## Desired Behavior")
    brief.write_text(text.replace("## Current Behavior\n\n", ""))
    result = _json_cli(tmp_path, "agent", "validate", "brief", str(brief))
    assert any(
        error["code"] == "required_slot_missing" and "current_behavior" in error["message"]
        for error in result["errors"]
    )


def test_embedded_visual_moments_and_workbook_sections(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="swift-app", update_agents_md=False)
    config = tmp_path / "agent-flow.config"
    config.write_text(config.read_text() + '\n[visual_moments]\ninstruction = "Capture with the project helper"\n')
    original_config = config.read_bytes()
    intended = tmp_path / "intended.config"
    intended.write_bytes(original_config)
    assert _json_cli(tmp_path, "agent", "validate", "config", "--intended", str(intended))["ok"] is True
    assert _cli(tmp_path, "sync").returncode == 0
    assert config.read_bytes() == original_config
    assert "visual_moments" in json.dumps(_json_cli(tmp_path, "agent", "config", "help"))
    clarify = _cli(tmp_path, "agent", "prompt", "clarify").stdout
    implement = _cli(tmp_path, "agent", "prompt", "implement").stdout
    review = _cli(tmp_path, "agent", "prompt", "review").stdout
    review_brief = _cli(tmp_path, "agent", "prompt", "review-brief").stdout
    assert "Capture with the project helper" in implement
    assert "Behavioral Test Scenario whose outcome needs visual inspection" in clarify
    assert "Visual moments:" in clarify
    assert "artifacts add <path> --kind visual-moment" in implement
    assert "open every registered visual-moment screenshot" in review
    assert "scenarios needing visual inspection name unique `Visual moments:` slugs" in review_brief
    assert "say what each screenshot must show" in review_brief
    assert _cli(tmp_path, "new", "visual-feature").returncode == 0
    source = next((tmp_path / "changes/briefs").glob("*.md"))
    brief = tmp_path / "changes/current/CHANGE.md"
    brief.write_text(
        source.read_text().replace(
            "## Behavioral Test Scenarios\n\n",
            "## Behavioral Test Scenarios\n\n- On launch:\n  Visual moments:\n  - `account-rows`: rows shown\n  - `account-rows`: repeated\n  - `Account_Rows`: invalid\n",
        )
    )
    result = _json_cli(tmp_path, "agent", "validate", "brief", str(brief))
    codes = {error["code"] for error in result["errors"]}
    assert {"visual_moment_slug_duplicate", "visual_moment_slug_invalid"} <= codes
    brief.write_text(brief.read_text().replace("  - `Account_Rows`: invalid", "  * account-rows: malformed"))
    malformed = _json_cli(tmp_path, "agent", "validate", "brief", str(brief))
    assert any(
        error["code"] == "visual_moment_slug_invalid" and "* account-rows: malformed" in error["message"]
        for error in malformed["errors"]
    )
    brief.write_text(brief.read_text().replace("  - `account-rows`: repeated\n  * account-rows: malformed\n", ""))
    assert any(
        error["code"] == "visual_moment_missing"
        for error in _json_cli(tmp_path, "agent", "artifacts", "validate")["errors"]
    )
    image = tmp_path / "moment.png"
    image.write_bytes(b"png")
    _json_cli(tmp_path, "agent", "artifacts", "add", str(image), "--kind", "visual-moment", "--name", "account-rows")
    assert _json_cli(tmp_path, "agent", "artifacts", "validate")["ok"] is True
    image.unlink()
    assert any(
        error["code"] == "artifact_missing" for error in _json_cli(tmp_path, "agent", "artifacts", "validate")["errors"]
    )

    _json_cli(tmp_path, "agent", "workbook", "append", "--kind", "implementation", "--title", "work done")
    workbook = tmp_path / "changes/current/WORKBOOK.md"
    assert "#### Tests And Verification" in workbook.read_text()
    assert any(
        error["code"] == "workbook_entry_incomplete"
        for error in _json_cli(tmp_path, "agent", "workbook", "validate")["errors"]
    )
    for heading in (
        "What Changed",
        "Canonical And Brief Alignment",
        "Tests And Verification",
        "Surprises And Struggles",
        "Workflow Learnings",
        "Follow-Ups",
    ):
        text = workbook.read_text()
        workbook.write_text(text.replace(f"#### {heading}\n\n", f"#### {heading}\n\nNone\n\n"))
    assert _json_cli(tmp_path, "agent", "workbook", "validate")["ok"] is True


def test_embedded_empty_visual_instruction_disables_moment_requirements(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="swift-app", update_agents_md=False)
    config = tmp_path / "agent-flow.config"
    config.write_text(
        '[project]\nname = "Example"\nflavor = "swift-app"\n\n[surfaces]\nenabled = ["ui"]\n\n[visual_moments]\ninstruction = ""\n'
    )
    assert _cli(tmp_path, "sync").returncode == 0
    for mode in ("clarify", "review-brief", "implement", "review", "configure", "init-config"):
        assert "visual moment" not in _cli(tmp_path, "agent", "prompt", mode).stdout.lower()
    assert _cli(tmp_path, "new", "feature").returncode == 0
    source = next((tmp_path / "changes/briefs").glob("*.md"))
    brief = tmp_path / "changes/current/CHANGE.md"
    brief.write_text(
        source.read_text().replace(
            "## Behavioral Test Scenarios\n\n",
            "## Behavioral Test Scenarios\n\n- On launch:\n  Visual moments:\n  * Bad_Slug: no screenshot\n",
        )
    )
    assert _json_cli(tmp_path, "agent", "validate", "brief", str(brief))["ok"] is True
    assert _json_cli(tmp_path, "agent", "artifacts", "validate")["ok"] is True


@pytest.mark.parametrize("flavor", ["swift-app", "web-app", "python-backend", "python-lib"])
def test_embedded_prompts_keep_moments_optional_and_enforce_review_rules(tmp_path: Path, flavor: str) -> None:
    Project.init(tmp_path, name="Example", flavor=flavor, update_agents_md=False)
    prompts = {
        mode: _cli(tmp_path, "agent", "prompt", mode).stdout
        for mode in ("clarify", "review-brief", "implement", "review", "configure", "init-config")
    }
    assert all("visual moment" not in prompt.lower() for prompt in prompts.values())
    implement = prompts["implement"]
    review = prompts["review"]
    assert "every Behavioral Test Scenario" in implement
    assert "focused failing test" in implement
    assert "valid, already addressed, invalid, out of scope, or blocked" in implement
    assert "During ongoing implementation work, requests to check, handle" in implement
    assert "investigation alone does not authorize edits" in implement
    assert review.index("## Findings") < review.index("## Test Gaps") < review.index("## Scope Notes")
    assert "List missing coverage for any Behavioral Test Scenario or acceptance criterion as blocking" in review
    assert "A missing pre-fix reproducer for a review or PR bug is blocking" in review
    assert "unless the workbook explains why one was impractical" in review
    assert "pre-existing-blocking" in review
    if flavor == "swift-app":
        assert "app builds successfully" in implement
        assert "Xcode project" in implement
    if flavor in {"swift-app", "web-app"}:
        assert all(
            "write the full UI contract in `Copy` and `Design And Layout`" in prompts[mode]
            for mode in ("clarify", "review-brief")
        )


def test_embedded_workbook_kinds_and_legacy_entry(tmp_path: Path) -> None:
    Project.init(tmp_path, name="Example", flavor="python-lib", update_agents_md=False)
    (tmp_path / "changes/current/CHANGE.md").write_text("brief\n")
    expected = {
        "implementation": (
            "What Changed",
            "Canonical And Brief Alignment",
            "Tests And Verification",
            "Surprises And Struggles",
            "Workflow Learnings",
            "Follow-Ups",
        ),
        "review": ("Review", "Findings", "Scope Notes"),
        "review-resolution": ("Dispositions", "Changes", "Verification"),
        "pr-comment": ("Comments And Dispositions", "Changes", "Verification"),
    }
    for kind, headings in expected.items():
        _json_cli(tmp_path, "agent", "workbook", "append", "--kind", kind, "--title", kind)
        text = (tmp_path / "changes/current/WORKBOOK.md").read_text()
        assert [line.removeprefix("#### ") for line in text.splitlines() if line.startswith("#### ")][
            -len(headings) :
        ] == list(headings)
        assert _json_cli(tmp_path, "agent", "workbook", "validate")["ok"] is False
        workbook = tmp_path / "changes/current/WORKBOOK.md"
        prefix, latest = workbook.read_text().rsplit("### ", 1)
        workbook.write_text(prefix + "### " + latest.replace(f"#### {headings[-1]}\n\n", "", 1))
        incomplete = _json_cli(tmp_path, "agent", "workbook", "validate")
        assert any(kind in error["message"] and headings[-1] in error["message"] for error in incomplete["errors"])
    _json_cli(tmp_path, "agent", "workbook", "append", "--kind", "note", "--title", "freeform")
    assert _json_cli(tmp_path, "agent", "workbook", "validate")["ok"] is True
    workbook = tmp_path / "changes/current/WORKBOOK.md"
    workbook.write_text(
        workbook.read_text()
        + "\n### 2020-01-01T00:00:00+00:00 - implementation: old entry\n\n#### Tests And Verification\n\n"
    )
    assert _json_cli(tmp_path, "agent", "workbook", "validate")["ok"] is True
