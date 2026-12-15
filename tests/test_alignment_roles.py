"""Fixed alignment roles and documentation quality contracts through installed CLIs."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_stealth import Workspace


def configure_alignment_inputs(
    world: Workspace, config: Path, *, checklist: bool, section: str | None = "Tests"
) -> None:
    """Give the review a canonical policy and an optional test checklist."""
    (world.source / "docs").mkdir()
    (world.source / "docs/policy.md").write_text("# Policy\nErrors identify the invalid field.\n")
    additions = '\n[canonical_docs.policy]\npaths = ["docs/policy.md"]\n'
    if checklist:
        (world.source / "docs/testing.md").write_text("# Checklist\n## Tests\nUse controlled dependencies.\n")
        additions += '\n[test_review]\nchecklist_path="docs/testing.md"\n'
        if section is not None:
            additions += f'checklist_section="{section}"\n'
    config.write_text(config.read_text() + additions)


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize(("checklist", "section"), [(False, None), (True, None), (True, "Tests")])
def test_rendered_alignment_assigns_parallel_fresh_roles_and_reconciles_child_coverage(
    tmp_path: Path, mode: str, checklist: bool, section: str | None
) -> None:
    world = Workspace(tmp_path)
    world.run("init", "--mode", mode, "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    configure_alignment_inputs(world, config, checklist=checklist, section=section)
    before = config.read_bytes()
    world.env["AGENT_FLOW_CODEX_ALIGNMENT_REVIEW"] = "malformed-former-variable"

    prompt = world.run("agent", "prompt", "alignment-review").stdout

    assert "Documentation reviewer: model `gpt-6.2-sol`, reasoning effort `high`" in prompt
    assert "Repository-alignment reviewer: model `gpt-6.2-sol`, reasoning effort `high`" in prompt
    assert "start separate documentation and repository-alignment children before waiting for either" in prompt
    assert 'fork_turns="none"' in prompt
    assert "Children must not delegate further" in prompt
    assert "Self-review cannot substitute for a missing mandatory child" in prompt
    assert "coherence and durability" in prompt
    assert "child's identity and verified contributions" in prompt
    documentation_contract = world.run("agent", "prompt", "review-docs").stdout.rstrip()
    assert documentation_contract in prompt
    assert "whole-file checklist requires JSON null" in prompt
    if checklist:
        assert "Code/test checklist workers: model `gpt-6-luna`, reasoning effort `high`" in prompt
        assert '`test_checklist.path` is `"docs/testing.md"`' in prompt
        if section is not None:
            assert "Checklist section: `Tests`" in prompt
            assert '`test_checklist.section` is `"Tests"`' in prompt
        else:
            assert "Apply the entire checklist file" in prompt
            assert "`test_checklist.section` is `null`" in prompt
        assert "Assign shared fixtures and cross-area behavior to an explicit worker" in prompt
        assert "worker identities and verified contributions" in prompt
    else:
        assert "Code/test checklist workers:" not in prompt
        assert "## Test checklist" not in prompt
        assert "`test_checklist.path` is `null`" in prompt
        assert "`test_checklist.section` is `null`" in prompt
    assert config.read_bytes() == before
    assert not Path(world.env["FAKE_PROVIDER_LOG"]).exists()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_documentation_prompt_checks_temporary_work_and_preserves_useful_lasting_detail(
    tmp_path: Path, mode: str
) -> None:
    world = Workspace(tmp_path)
    world.run("init", "--mode", mode, "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    configure_alignment_inputs(world, config, checklist=False)

    prompt = world.run("agent", "prompt", "review-docs").stdout

    assert "docs/policy.md" in prompt
    for content in (
        "active plans for individual tasks",
        "implementation progress",
        "unresolved task lists",
        "session notes",
        "debugging transcripts",
        "verification snapshots",
        "chronological work history",
    ):
        assert content in prompt
    for detail in (
        "Exact interfaces",
        "error behavior",
        "operational procedures",
        "enduring limitations",
        "decisions and rationale",
    ):
        assert detail in prompt
    assert "smallest removal, condensation or relocation" in prompt
    assert "Keep transition constraints and retirement conditions in the migration plan" in prompt
    assert "delivered behavior belongs in a maintained reference" in prompt
    assert "preserve any enduring rule or rationale" in prompt.lower()
    assert "Do not use implementation, tests, Git diffs, Change Briefs, or unconfigured documents" in prompt
    assert "Do not edit files, implement fixes, mark gates clean, or spawn agents" in prompt
