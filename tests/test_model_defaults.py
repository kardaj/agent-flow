"""Shared model policy at the source and installed CLI boundaries."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from agent_flow.defaults import ALIGNMENT_REVIEW, REVIEW
from agent_flow.models import ProjectConfig, ProjectPaths


def invoke(root: Path, *args: str, embedded: bool = False) -> subprocess.CompletedProcess[str]:
    command = (
        [str(root / ".agent-flow" / "cli.sh")]
        if embedded
        else [sys.executable, "-c", "from agent_flow.cli import main; main()"]
    )
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    return subprocess.run([*command, *args], cwd=root, env=env, capture_output=True, text=True)


@pytest.mark.parametrize("embedded", [False, True])
@pytest.mark.parametrize("old_model", ["gpt-5.6-luna", "gpt-5.6-sol", "gpt-6-sol", "custom-model"])
def test_sync_overwrites_model_and_effort_policy_and_preserves_other_config(
    tmp_path: Path, embedded: bool, old_model: str
) -> None:
    result = invoke(tmp_path, "init", "--no-agent", "--no-agents-md")
    assert result.returncode == 0, result.stderr
    config = tmp_path / "agent-flow.config"
    before = (
        '# project comment\n[project]\nname = "Policy test"\nflavor = "python-lib"\n'
        '[surfaces]\nenabled = ["configuration", "tests", "public_api"] # selection\n'
        '[review]\nprovider = "claude" # provider\n'
        "[review.codex]\n"
        f'model = "{old_model}" # model comment\neffort = "low" # effort comment\n'
        '[review.claude]\nmodel = "sonnet"\neffort = "medium"\n'
        '[alignment_review]\nmodel = "gpt-5.6-luna"\neffort = "medium"\n'
        '[adapters.codex]\nargs = ["--model", "owner-model"]\n'
        "[instructions]\nupdate_agents_md = false\n"
    )
    config.write_text(before)

    result = invoke(tmp_path, "sync", embedded=embedded)

    assert result.returncode == 0, result.stderr
    after = config.read_text()
    expected = before.replace(f'model = "{old_model}" # model', f'model = "{REVIEW.model}" # model')
    expected = expected.replace('effort = "low" # effort', f'effort = "{REVIEW.effort}" # effort')
    expected = expected.replace(
        '[alignment_review]\nmodel = "gpt-5.6-luna"\neffort = "medium"',
        f'[alignment_review]\nmodel = "{ALIGNMENT_REVIEW.model}"\neffort = "{ALIGNMENT_REVIEW.effort}"',
    )
    assert after == expected
    old_timestamp = 946684800
    os.utime(config, (old_timestamp, old_timestamp))
    result = invoke(tmp_path, "sync", embedded=embedded)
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
    assert invoke(tmp_path, "init", "--no-agent", "--no-agents-md").returncode == 0
    config = tmp_path / "agent-flow.config"
    config.write_text(review_config + '[project]\nname = "Example"\nflavor = "python-lib"\n')

    result = invoke(tmp_path, "sync", embedded=True)

    assert result.returncode == 0, result.stderr
    data = tomllib.loads(config.read_text())
    assert data["review"]["codex"] == {"model": REVIEW.model, "effort": REVIEW.effort}
    assert data["alignment_review"] == {"model": ALIGNMENT_REVIEW.model, "effort": ALIGNMENT_REVIEW.effort}
    assert data["project"]["name"] == "Example"


def test_invalid_config_is_not_rewritten_by_sync(tmp_path: Path) -> None:
    assert invoke(tmp_path, "init", "--no-agent", "--no-agents-md").returncode == 0
    config = tmp_path / "agent-flow.config"
    config.write_text('[project]\nname = "Example"\nunknown = true\n')
    before = config.read_bytes()

    result = invoke(tmp_path, "sync", embedded=True)

    assert result.returncode != 0
    assert "project.unknown" in result.stderr
    assert config.read_bytes() == before


def test_configuration_prompts_explain_sync_model_policy(tmp_path: Path) -> None:
    assert invoke(tmp_path, "init", "--no-agent", "--no-agents-md").returncode == 0

    for mode in ("configure", "init-config"):
        result = invoke(tmp_path, "agent", "prompt", mode, embedded=True)

        assert result.returncode == 0, result.stderr
        assert "Codex model versions and reasoning effort are shared policy" in result.stdout
        assert "`[review.codex]` and `[alignment_review]` model/effort values" in result.stdout
        assert "shipped by the installed agent-flow version" in result.stdout
        assert "overrides of these values" in result.stdout
        assert "overwritten by sync" in result.stdout or "sync overwrites" in result.stdout
        assert "`.agent-flow/cli.sh agent config help`" in result.stdout


def test_typed_defaults_match_the_shared_policy(tmp_path: Path) -> None:
    config = ProjectConfig(name="Example", flavor="python-lib", paths=ProjectPaths.from_root(tmp_path))
    assert (config.review.codex.model, config.review.codex.effort) == (REVIEW.model, REVIEW.effort)
    assert (config.alignment_review.model, config.alignment_review.effort) == (
        ALIGNMENT_REVIEW.model,
        ALIGNMENT_REVIEW.effort,
    )


def test_upstream_policy_changes_reach_config_and_embedded_cli_on_sync(tmp_path: Path) -> None:
    downstream = tmp_path / "downstream"
    downstream.mkdir()
    assert invoke(downstream, "init", "--no-agent", "--no-agents-md").returncode == 0
    artifact = downstream / ".agent-flow" / "agent-flow.pyz"
    old_artifact = artifact.read_bytes()
    upstream = tmp_path / "upstream"
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "agent_flow",
        upstream / "agent_flow",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy2(Path(__file__).resolve().parents[1] / "tool-manifest.toml", upstream / "tool-manifest.toml")
    policy = upstream / "agent_flow" / "defaults.py"
    policy.write_text(
        policy.read_text()
        .replace(
            'LUNA = ModelDefaults(model="gpt-6-luna", effort="xhigh")',
            'LUNA = ModelDefaults(model="future-luna", effort="medium")',
        )
        .replace("REVIEW = LUNA\n", "REVIEW = SOL\n", 1)
    )

    result = subprocess.run(
        [sys.executable, "-c", "from agent_flow.cli import main; main()", "sync"],
        cwd=downstream,
        env={**os.environ, "PYTHONPATH": str(upstream)},
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    config_path = downstream / "agent-flow.config"
    data = tomllib.loads(config_path.read_text())
    assert data["review"]["codex"] == {"model": "gpt-6.1-sol", "effort": "xhigh"}
    assert data["alignment_review"] == {"model": "future-luna", "effort": "medium"}
    assert artifact.read_bytes() != old_artifact
    # The refreshed embedded CLI ships the new policy too, without needing source imports.
    config_path.write_text('[project]\nname = "Example"\n')
    result = invoke(downstream, "sync", embedded=True)
    assert result.returncode == 0, result.stderr
    data = tomllib.loads(config_path.read_text())
    assert data["review"]["codex"] == {"model": "gpt-6.1-sol", "effort": "xhigh"}
    assert data["alignment_review"] == {"model": "future-luna", "effort": "medium"}


def test_sync_preserves_existing_line_endings_and_unchanged_config(tmp_path: Path) -> None:
    assert invoke(tmp_path, "init", "--no-agent", "--no-agents-md").returncode == 0
    config = tmp_path / "agent-flow.config"
    before = config.read_text().replace("\n", "\r\n").encode("utf-8")
    config.write_bytes(before)
    old_timestamp = 946684800
    os.utime(config, (old_timestamp, old_timestamp))

    result = invoke(tmp_path, "sync", embedded=True)

    assert result.returncode == 0, result.stderr
    assert config.read_bytes() == before
    assert config.stat().st_mtime == old_timestamp
