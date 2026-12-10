"""Central Codex policy migration and guidance through disposable CLI projects."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

import pytest
from test_stealth import Workspace

TASK_VARIABLES = (
    "AGENT_FLOW_CODEX_BRIEF_REVIEW",
    "AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW",
    "AGENT_FLOW_CODEX_TESTING_REVIEW",
    "AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW",
    "AGENT_FLOW_CODEX_DESIGN_REVIEW",
)
SOL_TASKS = {"testing-review", "architecture-review", "design-review"}


def source_snapshot(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_initialization_never_persists_codex_task_policy(tmp_path: Path, mode: str) -> None:
    world = Workspace(tmp_path)
    world.env.update(dict.fromkeys(TASK_VARIABLES, "gpt-6-astra:high:fast"))
    source_before = source_snapshot(world.source)
    world.run("init", "--mode", mode, "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    data = tomllib.loads(config.read_text())
    assert "review" not in data and "alignment_review" not in data
    assert "gpt-6" not in config.read_text()
    if mode == "stealth":
        assert source_snapshot(world.source) == source_before


LEGACY_FORMS = [
    '[review.codex]\n# retain this operator note\nmodel = "custom-model" # removed setting comment\neffort = "arbitrary-old-effort"\n[alignment_review]\nmodel = "old"\neffort = "old"\n',
    'review = { codex = { model = "old", effort = "old" }, provider = "claude", claude = {model = "test-claude", effort = "medium"} } # sibling comment\nalignment_review = {model = "old", effort = "old"}\n',
    'review.codex.model = "old"\nreview.codex.effort = "old"\nreview.provider = "claude" # sibling comment\nreview.claude.model = "test-claude"\nreview.claude.effort = "medium"\nalignment_review.model = "old"\nalignment_review.effort = "old"\n',
    '["review"."codex"] # retain header note\n"model" = "old"\n"effort" = "old"\n["alignment_review"]\n"model" = "old"\n"effort" = "old"\n',
    'review = {codex = {model = "old", effort = "old"}} # retain container note\nalignment_review = {model = "old"}\n',
    '[review]\nprovider = "claude" # sibling comment\ncodex.model = "old"\ncodex.effort = "old"\n[review.claude]\nmodel = "test-claude"\neffort = "medium"\n[alignment_review]\nmodel = "old"\neffort = "old"\n',
]


@pytest.mark.parametrize(
    ("mode", "legacy"),
    [
        *(("embedded", legacy) for legacy in LEGACY_FORMS),
        ("stealth", LEGACY_FORMS[0]),
    ],
)
def test_sync_removes_legacy_policy_preserving_siblings_comments_and_clean_timestamps(
    tmp_path: Path, mode: str, legacy: str
) -> None:
    world = Workspace(tmp_path)
    world.run("init", "--mode", mode, "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    config.write_text(
        legacy
        + '# project comment\n[project]\nname = "Policy test"\nflavor = "python-lib"\n'
        + '[adapters.codex]\nargs = ["--model", "owner-model"] # owner comment\n'
    )
    expected = tomllib.loads(config.read_text())
    expected.pop("alignment_review", None)
    expected.get("review", {}).pop("codex", None)
    if "review" in expected and not expected["review"]:
        del expected["review"]
    source_before = source_snapshot(world.source)
    world.run("agent", "sync")
    after = config.read_bytes()
    assert tomllib.loads(after.decode()) == expected
    assert b"# project comment" in after and b"# owner comment" in after
    for comment in (
        "# sibling comment",
        "# retain this operator note",
        "# retain header note",
        "# retain container note",
    ):
        if comment in legacy:
            assert comment.encode() in after
    if mode == "stealth":
        assert source_snapshot(world.source) == source_before
    old_timestamp = 946684800
    os.utime(config, (old_timestamp, old_timestamp))
    world.run("agent", "sync")
    assert config.read_bytes() == after
    assert config.stat().st_mtime == old_timestamp


@pytest.mark.parametrize(
    ("mode", "invalid"),
    [
        ("embedded", "[project\n"),
        ("stealth", "[project]\nunknown = true\n"),
        ("embedded", '[review.claude]\neffort = "unsupported"\n'),
    ],
)
def test_invalid_unrelated_config_prevents_policy_cleanup(tmp_path: Path, mode: str, invalid: str) -> None:
    world = Workspace(tmp_path)
    world.run("init", "--mode", mode, "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    config.write_text('[review.codex]\nmodel = "legacy"\neffort = "old"\n' + invalid)
    before = config.read_bytes()
    result = world.run("agent", "sync", ok=False)
    assert result.returncode != 0
    assert config.read_bytes() == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_configuration_help_and_setup_prompts_explain_the_same_task_policy(tmp_path: Path, mode: str) -> None:
    world = Workspace(tmp_path)
    world.run("init", "--mode", mode, "--no-agent")
    help_data = world.json("agent", "config", "help")["codex_review_policy"]
    assert {item["variable"] for item in help_data["tasks"].values()} == set(TASK_VARIABLES)
    assert help_data["tasks"]["testing-review"]["default"] == "gpt-6.2-sol:high"
    assert help_data["tasks"]["architecture-review"]["default"] == "gpt-6.2-sol:high"
    assert help_data["tasks"]["design-review"]["default"] == "gpt-6.2-sol:high"
    assert help_data["alignment"]["coordinator"] == "gpt-6.2-sol:high"
    assert help_data["alignment"]["roles"] == {
        "documentation": "gpt-6.2-sol:high",
        "repository": "gpt-6.2-sol:high",
        "checklist": "gpt-6-luna:high",
    }
    assert all(
        item["default"] == "gpt-6-luna:xhigh" for task, item in help_data["tasks"].items() if task not in SOL_TASKS
    )
    for prompt_mode in ("configure", "init-config"):
        prompt = world.run("agent", "prompt", prompt_mode).stdout
        for variable in TASK_VARIABLES:
            assert variable in prompt
        assert "gpt-6-luna:xhigh" in prompt and "gpt-6.2-sol:high" in prompt
        assert "gpt-6-luna:high" in prompt
        assert "There is no alignment model/effort environment override" in prompt
        assert "variable is ignored" in help_data["alignment"]["policy"]
        assert "model:effort:tier" in prompt and "model:effort" in prompt
        assert "ignored immediately and removed on sync" in prompt
        assert "omitted tier retains Codex's preference" in prompt
        assert "never persisted" in prompt


def test_clean_config_keeps_existing_crlf_bytes_and_timestamp(tmp_path: Path) -> None:
    world = Workspace(tmp_path)
    world.run("init", "--no-agent")
    config = world.source / "agent-flow.config"
    before = config.read_text().replace("\n", "\r\n").encode()
    config.write_bytes(before)
    os.utime(config, (946684800, 946684800))
    world.run("agent", "sync")
    assert config.read_bytes() == before
    assert config.stat().st_mtime == 946684800


def test_sync_keeps_already_empty_policy_tables_and_their_comments(tmp_path: Path) -> None:
    world = Workspace(tmp_path)
    world.run("init", "--no-agent")
    config = world.source / "agent-flow.config"
    config.write_text('[project]\nflavor="python-lib"\n[review.codex]\n# keep note\n[alignment_review]\n')
    before = config.read_bytes()
    os.utime(config, (946684800, 946684800))
    world.run("agent", "sync")
    assert config.read_bytes() == before
    assert config.stat().st_mtime == 946684800
