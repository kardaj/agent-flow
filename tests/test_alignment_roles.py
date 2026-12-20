"""Fixed alignment roles and documentation quality contracts through installed CLIs."""

from __future__ import annotations

from pathlib import Path

import pytest
from fakes import LocalProject as Workspace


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

    assert prompt.count("`gpt-6.2-sol`") >= 3
    assert prompt.count("`high`") >= 3 + int(checklist)
    assert 'fork_turns="none"' in prompt
    documentation_contract = world.run("agent", "prompt", "review-docs").stdout.rstrip()
    assert documentation_contract in prompt
    if checklist:
        assert "`gpt-6-luna`" in prompt
        assert '`test_checklist.path` is `"docs/testing.md"`' in prompt
        if section is not None:
            assert "`Tests`" in prompt
            assert '`test_checklist.section` is `"Tests"`' in prompt
        else:
            assert "`test_checklist.section` is `null`" in prompt
    else:
        assert "`gpt-6-luna`" not in prompt
        assert "`test_checklist.path` is `null`" in prompt
        assert "`test_checklist.section` is `null`" in prompt
    assert config.read_bytes() == before
    assert not Path(world.env["FAKE_PROVIDER_LOG"]).exists()
