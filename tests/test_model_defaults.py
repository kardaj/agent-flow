"""Shared model policy at the source and installed CLI boundaries."""

from __future__ import annotations

import os
import subprocess
import tomllib
from pathlib import Path

import pytest

from agent_flow.defaults import ALIGNMENT_REVIEW, REVIEW


def invoke(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    command = ["agent-flow"]
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    return subprocess.run([*command, *args], cwd=root, env=env, capture_output=True, text=True)


def test_sync_overwrites_model_and_effort_policy_and_preserves_other_config(tmp_path: Path) -> None:
    result = invoke(tmp_path, "init", "--no-agent")
    assert result.returncode == 0, result.stderr
    config = tmp_path / "agent-flow.config"
    before = (
        '# project comment\n[project]\nname = "Policy test"\nflavor = "python-lib"\n'
        '[surfaces]\nenabled = ["configuration", "tests", "public_api"] # selection\n'
        '[review]\nprovider = "claude" # provider\n'
        "[review.codex]\n"
        'model = "custom-model" # model comment\neffort = "low" # effort comment\n'
        '[review.claude]\nmodel = "sonnet"\neffort = "medium"\n'
        '[alignment_review]\nmodel = "gpt-5.6-luna"\neffort = "medium"\n'
        '[adapters.codex]\nargs = ["--model", "owner-model"]\n'
        "[instructions]\nupdate_agents_md = false\n"
    )
    config.write_text(before)

    result = invoke(tmp_path, "sync")

    assert result.returncode == 0, result.stderr
    after = config.read_text()
    expected = before.replace('model = "custom-model" # model', f'model = "{REVIEW.model}" # model')
    expected = expected.replace('effort = "low" # effort', f'effort = "{REVIEW.effort}" # effort')
    expected = expected.replace(
        '[alignment_review]\nmodel = "gpt-5.6-luna"\neffort = "medium"',
        f'[alignment_review]\nmodel = "{ALIGNMENT_REVIEW.model}"\neffort = "{ALIGNMENT_REVIEW.effort}"',
    )
    assert after == expected
    old_timestamp = 946684800
    os.utime(config, (old_timestamp, old_timestamp))
    result = invoke(tmp_path, "sync")
    assert result.returncode == 0, result.stderr
    assert config.read_text() == after
    assert config.stat().st_mtime == old_timestamp


@pytest.mark.parametrize(
    "review_config",
    [
        "",
        '[review.codex]\neffort = "low"\n',
        'review = { codex = { model = "gpt-6-sol", effort = "medium" } }\n',
        'review.codex.model = "gpt-5.6-sol"\nreview.codex.effort = "low"\n',
        "[\"review\".\"codex\"] # quoted table\nmodel = 'gpt-5.6-luna'\neffort = 'low'\n",
    ],
)
def test_sync_materializes_defaults_in_supported_toml_forms(tmp_path: Path, review_config: str) -> None:
    assert invoke(tmp_path, "init", "--no-agent").returncode == 0
    config = tmp_path / "agent-flow.config"
    config.write_text(review_config + '[project]\nname = "Example"\nflavor = "python-lib"\n')

    result = invoke(tmp_path, "sync")

    assert result.returncode == 0, result.stderr
    data = tomllib.loads(config.read_text())
    assert data["review"]["codex"] == {"model": REVIEW.model, "effort": REVIEW.effort}
    assert data["alignment_review"] == {"model": ALIGNMENT_REVIEW.model, "effort": ALIGNMENT_REVIEW.effort}
    assert data["project"]["name"] == "Example"


def test_invalid_config_is_not_rewritten_by_sync(tmp_path: Path) -> None:
    assert invoke(tmp_path, "init", "--no-agent").returncode == 0
    config = tmp_path / "agent-flow.config"
    config.write_text('[project]\nname = "Example"\nunknown = true\n')
    before = config.read_bytes()

    result = invoke(tmp_path, "sync")

    assert result.returncode != 0
    assert "project.unknown" in result.stderr
    assert config.read_bytes() == before


def test_configuration_prompts_explain_sync_model_policy(tmp_path: Path) -> None:
    assert invoke(tmp_path, "init", "--no-agent").returncode == 0

    for mode in ("configure", "init-config"):
        result = invoke(tmp_path, "agent", "prompt", mode)

        assert result.returncode == 0, result.stderr
        assert "Codex model versions and reasoning effort are shared policy" in result.stdout
        assert "`[review.codex]` and `[alignment_review]` model/effort values" in result.stdout
        assert "overwritten by sync" in result.stdout or "sync overwrites" in result.stdout
        assert "`agent-flow agent config help`" in result.stdout


def test_sync_preserves_existing_line_endings_and_unchanged_config(tmp_path: Path) -> None:
    assert invoke(tmp_path, "init", "--no-agent").returncode == 0
    config = tmp_path / "agent-flow.config"
    before = config.read_text().replace("\n", "\r\n").encode("utf-8")
    config.write_bytes(before)
    old_timestamp = 946684800
    os.utime(config, (old_timestamp, old_timestamp))

    result = invoke(tmp_path, "sync")

    assert result.returncode == 0, result.stderr
    assert config.read_bytes() == before
    assert config.stat().st_mtime == old_timestamp
