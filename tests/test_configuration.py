"""Configuration discovery and tailoring through the installed CLI."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest


def agent(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["agent-flow", "agent", *arguments], cwd=root, capture_output=True, text=True, check=True)


def test_configure_should_tailor_a_missing_config_for_a_swift_repository(tmp_path: Path) -> None:
    (tmp_path / "Example.xcodeproj").mkdir()
    (tmp_path / "ExampleApp.swift").write_text("import SwiftUI\n")
    prompt = agent(tmp_path, "prompt", "configure").stdout

    assert "Configuration source: missing" in prompt
    assert "Flavor source: default" in prompt
    assert "Surface source: default" in prompt
    assert "do not change `[project].flavor`" not in prompt
    assert "Copy its exact valid values" not in prompt
    assert "existing workflow prompts" in prompt
    assert "visual_moments.instruction" in prompt
    assert "testing-review --flavor python-lib" not in prompt

    intended = tmp_path / "intended.config"
    intended.write_text('[project]\nname = "Example"\nflavor = "swift-app"\n')
    result = json.loads(agent(tmp_path, "validate", "config", "--intended", str(intended)).stdout)

    assert result == {"ok": True, "errors": [], "warnings": []}
    assert not (tmp_path / "agent-flow.config").exists()


@pytest.mark.parametrize("explicit_surfaces", [False, True])
def test_configure_should_distinguish_saved_surface_preferences_from_defaults(
    tmp_path: Path, explicit_surfaces: bool
) -> None:
    text = '[project]\nname = "Example"\nflavor = "swift-app"\n'
    if explicit_surfaces:
        text += '\n[surfaces]\nenabled = ["accessibility", "ui"]\n'
    (tmp_path / "agent-flow.config").write_text(text)

    prompt = agent(tmp_path, "prompt", "configure").stdout

    assert "Configuration source: saved" in prompt
    assert "Flavor source: explicit" in prompt
    assert f"Surface source: {'explicit' if explicit_surfaces else 'default'}" in prompt
    assert ("Copy its exact valid values" in prompt) is explicit_surfaces
    if explicit_surfaces:
        assert prompt.index("- `accessibility`:") < prompt.index("- `ui`:")
    assert (tmp_path / "agent-flow.config").read_text() == text


def test_initial_configuration_should_treat_bootstrap_values_as_suggestions(tmp_path: Path) -> None:
    subprocess.run(["agent-flow", "init", "--no-agent"], cwd=tmp_path, capture_output=True, check=True)

    prompt = agent(tmp_path, "prompt", "init-config").stdout

    assert "Configuration source: bootstrap" in prompt
    assert "Flavor source: bootstrap" in prompt
    assert "Surface source: bootstrap" in prompt
    assert "Copy its exact valid values" not in prompt
    assert "--intended <path> --initial" in prompt


def test_configure_should_require_authorization_to_change_a_saved_flavor(tmp_path: Path) -> None:
    (tmp_path / "agent-flow.config").write_text('[project]\nname = "Example"\nflavor = "python-lib"\n')
    intended = tmp_path / "intended.config"
    intended.write_text('[project]\nname = "Example"\nflavor = "swift-app"\n')

    rejected = json.loads(agent(tmp_path, "validate", "config", "--intended", str(intended)).stdout)
    assert rejected["ok"] is False
    assert rejected["errors"][0]["code"] == "project_flavor_change"
    approved = json.loads(
        agent(tmp_path, "validate", "config", "--intended", str(intended), "--allow-flavor-change").stdout
    )
    assert approved["ok"] is True


def test_configure_should_allow_initial_flavor_selection_when_saved_config_omits_it(tmp_path: Path) -> None:
    (tmp_path / "agent-flow.config").write_text('[project]\nname = "Example"\n')
    intended = tmp_path / "intended.config"
    intended.write_text('[project]\nname = "Example"\nflavor = "swift-app"\n')

    prompt = agent(tmp_path, "prompt", "configure").stdout
    assert "Flavor source: default" in prompt
    assert json.loads(agent(tmp_path, "validate", "config", "--intended", str(intended)).stdout)["ok"]


def test_repair_should_keep_a_saved_flavor_protected_when_an_unrelated_setting_is_invalid(tmp_path: Path) -> None:
    saved = '[project]\nname = "Example"\nflavor = "web-app"\n\n[surfaces]\nenabled = [1]\n'
    (tmp_path / "agent-flow.config").write_text(saved)
    intended = tmp_path / "intended.config"
    intended.write_text('[project]\nname = "Example"\nflavor = "swift-app"\n')

    rejected = json.loads(agent(tmp_path, "validate", "config", "--intended", str(intended)).stdout)
    approved = json.loads(
        agent(tmp_path, "validate", "config", "--intended", str(intended), "--allow-flavor-change").stdout
    )
    prompt = agent(tmp_path, "prompt", "configure").stdout

    assert [error["code"] for error in rejected["errors"]] == ["project_flavor_change"]
    assert [warning["code"] for warning in rejected["warnings"]] == ["config_current_invalid"]
    assert approved["ok"] is True
    assert "Flavor source: explicit" in prompt
    assert (tmp_path / "agent-flow.config").read_text() == saved
