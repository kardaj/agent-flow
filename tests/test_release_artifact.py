"""Serve the packaged manifest and prompts from a wheel built through the sdist, outside the source tree."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest
from harness_manifest import from_json, load_manifest

SOURCE = Path(__file__).resolve().parents[1]
OFFLINE_CACHE_MISS = ("network connectivity is disabled", "network was disabled")


def uv(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["uv", *args], cwd=cwd, text=True, capture_output=True, check=False)
    if result.returncode != 0 and any(marker in result.stderr.lower() for marker in OFFLINE_CACHE_MISS):
        pytest.skip(f"uv {args[0]} needs packages missing from the offline uv cache: {result.stderr.strip()}")
    assert result.returncode == 0, result.stderr
    return result


@pytest.fixture
def installed_wheel(tmp_path: Path) -> Path:
    """Install the release wheel into a fresh environment and return its bin directory.

    Runtime dependencies come from the test interpreter's site-packages through a
    path entry, which the fresh environment reads after its own site-packages and
    without processing the editable install's `.pth` that points at the checkout.
    """
    if shutil.which("uv") is None:
        pytest.skip("uv is not on PATH, so the release artifact cannot be built")
    dist = tmp_path / "dist"
    built = uv("build", "--offline", "--out-dir", str(dist), str(SOURCE), cwd=tmp_path).stderr
    assert "Building wheel from source distribution" in built
    (sdist,) = dist.glob("*.tar.gz")
    (wheel,) = dist.glob("*.whl")
    assert sdist.name.startswith("agent_flow-")
    venv = tmp_path / "venv"
    uv("venv", "--offline", "--quiet", "--python", sys.executable, str(venv), cwd=tmp_path)
    python = venv / "bin" / "python"
    uv("pip", "install", "--offline", "--no-deps", "--python", str(python), str(wheel), cwd=tmp_path)
    site = subprocess.run(
        [str(python), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()
    (Path(site) / "test-runtime-dependencies.pth").write_text(sysconfig.get_path("purelib") + "\n")
    return venv / "bin"


def test_installed_wheel_serves_packaged_manifest_and_prompts(tmp_path: Path, installed_wheel: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    env = {key: value for key, value in os.environ.items() if key not in {"PYTHONPATH", "VIRTUAL_ENV"}}
    env["PATH"] = f"{installed_wheel}{os.pathsep}{env['PATH']}"

    def run(*args: str) -> str:
        return subprocess.run(args, cwd=project, env=env, text=True, capture_output=True, check=True).stdout

    located = run(
        "python",
        "-c",
        "import agent_flow, agent_flow.harness as h; print(agent_flow.__file__); print(h.manifest_source())",
    ).splitlines()
    package = installed_wheel.parent / "lib"
    assert all(Path(path).is_relative_to(package) for path in located)
    assert not any(Path(path).is_relative_to(SOURCE) for path in located)
    assets = (
        "prompts/workspace-review.md.j2",
        "prompts/review-feasibility.md.j2",
        "partials/delivery-evidence.md.j2",
        "partials/workspace-coverage.md.j2",
        "partials/openapi-inspection.md.j2",
        "partials/completion-review.md.j2",
    )
    loaded = run(
        "python",
        "-c",
        "import sys; from agent_flow.templates import template_environment; "
        "env = template_environment(); print(*(env.get_template(name).name for name in sys.argv[1:]), sep='\\n')",
        *assets,
    )
    assert loaded.splitlines() == list(assets)

    assert from_json(run("agent-flow", "manifest")) == load_manifest(SOURCE / "tool-manifest.toml")
    run("agent-flow", "init", "--no-agent")
    for mode in ("init-config", "configure", "clarify", "implement"):
        assert "agent-flow agent" in run("agent-flow", "agent", "prompt", mode)
    judgement = run("agent-flow", "agent", "prompt", "judgement")
    assert judgement.count("# Engineering Principles") == 1
    assert judgement.count("one transaction for related writes") == 1
    assert run("agent-flow", "agent", "prompt", "clarify").count("one transaction for related writes") == 1
    asset = Path(located[0]).parent / "assets/templates/prompts/judgement.md.j2"
    asset.rename(asset.with_suffix(".missing"))
    failed = subprocess.run(
        ["agent-flow", "agent", "prompt", "judgement"], cwd=project, env=env, text=True, capture_output=True
    )
    assert failed.returncode and "Escalate" in failed.stderr and not failed.stdout
    assert "agent-flow agent prompt judgement" in run("agent-flow", "agent", "prompt", "implement")
