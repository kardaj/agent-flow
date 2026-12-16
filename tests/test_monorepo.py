"""Repository-wide workflows with package context, through the installed CLI."""

from __future__ import annotations

from pathlib import Path

import pytest
import tomlkit
from fakes import WorkflowWorkspace

from agent_flow.brief import read_brief, write_brief


def monorepo(tmp_path: Path, mode: str, *, documents: bool = False) -> tuple[WorkflowWorkspace, Path]:
    world = WorkflowWorkspace(tmp_path)
    for directory in ("Sources", "Tests", "server", "cli", "protocol"):
        (world.source / directory).mkdir()
    for path in ("Sources/SDK.swift", "server/worker.ts", "cli/main.py", "protocol/event.json"):
        (world.source / path).write_text("original\n")
    world.checkouts[str(world.source)]["files"] = [
        "source.txt",
        "Sources/SDK.swift",
        "server/worker.ts",
        "cli/main.py",
        "protocol/event.json",
    ]
    world.save()
    world.run("init", "--mode", mode, "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    data = tomlkit.parse(config.read_text())
    if "surfaces" in data:
        del data["surfaces"]
    data["components"] = {
        "sdk": {"path": ".", "flavor": "swift-lib"},
        "server": {"path": "server", "flavor": "typescript-backend"},
        "cli": {"path": "cli", "flavor": "python-cli"},
    }
    if documents:
        (world.source / "SHARED.md").write_text("# Shared rules\n\nPreserve compatibility.\n")
        data["canonical_docs"] = {"architecture": {"paths": ["SHARED.md"]}}
        for identifier in ("sdk", "server", "cli"):
            path = f"{identifier}-TESTING.md"
            (world.source / path).write_text("# Scenarios\n\nVerify public behavior with controlled dependencies.\n")
            data["components"][identifier]["canonical_docs"] = {"architecture": {"paths": [path]}}
            data["components"][identifier]["test_review"] = {"checklist_path": path, "checklist_section": "Scenarios"}
    config.write_text(tomlkit.dumps(data))
    return world, config


def reviewed_public_change(world: WorkflowWorkspace) -> Path:
    """A brief author selects the public surface this lifecycle scenario changes."""
    path = Path(world.run("new", "cross-package-change").stdout.strip())
    brief = read_brief(path)
    brief.frontmatter["contact_surfaces"] = ["public_api"]
    brief.body = brief.body.replace(
        "## Component Changes",
        "## Component Changes\n\n### sdk\n\nEncode the new value and verify compatibility.\n\n### server\n\nAccept the value and verify ingestion.\n\n### cli\n\nReport the value and verify output.",
    )
    write_brief(brief)
    world.mark("brief-review", path)
    return path


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_monorepo_should_share_discovery_paths_and_state_when_invoked_from_packages(tmp_path: Path, mode: str) -> None:
    world, config = monorepo(tmp_path, mode)
    before = {
        str(path.relative_to(world.source)): path.read_bytes() for path in world.source.rglob("*") if path.is_file()
    }
    expected = world.json("agent", "paths")
    for directory in (world.source, world.source / "server", world.source / "cli"):
        discovery = world.json("agent", "discover", cwd=directory)
        assert discovery["storage"]["config"] == str(config)
        assert [(row["id"], row["path"], row["flavor"]) for row in discovery["components"]] == [
            ("sdk", ".", "swift-lib"),
            ("server", "server", "typescript-backend"),
            ("cli", "cli", "python-cli"),
        ]
        assert world.json("agent", "paths", cwd=directory) == expected
        assert len(world.json("agent", "status", cwd=directory)["components"]) == 3
    assert expected["component:server"] == str(world.source / "server")
    assert {
        str(path.relative_to(world.source)): path.read_bytes() for path in world.source.rglob("*") if path.is_file()
    } == before


@pytest.mark.parametrize(
    ("mode", "root_flavor"),
    [("embedded", "swift-app"), ("stealth", "web-app"), ("embedded", "python-lib")],
)
def test_monorepo_should_keep_app_ui_contracts_in_component_sections(
    tmp_path: Path, mode: str, root_flavor: str
) -> None:
    world = WorkflowWorkspace(tmp_path)
    world.run("init", "--mode", mode, "--no-agent", "--flavor", root_flavor)
    config = Path(world.json("agent", "paths")["config"])
    storage_root = world.source if mode == "embedded" else world.home
    assert config.is_relative_to(storage_root)
    data = tomlkit.parse(config.read_text())
    if root_flavor in {"swift-app", "web-app"}:
        single_brief = Path(world.run("new", "single-app-ui").stdout.strip())
        assert "## Copy\n" in single_brief.read_text()
        assert "## Design And Layout\n" in single_brief.read_text()
        assert (
            "write the full UI contract in `Copy` and `Design And Layout`"
            in world.run("agent", "prompt", "clarify").stdout
        )
    else:
        data["surfaces"] = {"enabled": ["ui", "accessibility"]}
    original_surfaces = data.get("surfaces")
    data["components"] = {"app": {"path": ".", "flavor": "web-app" if root_flavor == "python-lib" else root_flavor}}
    config.write_text(tomlkit.dumps(data))
    assert world.json("agent", "validate", "config", "--intended", str(config))["ok"]
    assert tomlkit.parse(config.read_text())["project"]["flavor"] == root_flavor
    assert tomlkit.parse(config.read_text()).get("surfaces") == original_surfaces
    for name in ("clarify", "review-brief"):
        prompt = world.run("agent", "prompt", name).stdout
        assert "copy, layout and user flows under the affected component in `Component Changes`" in prompt
        assert "write the full UI contract in `Copy` and `Design And Layout`" not in prompt
    path = Path(world.run("new", "component-app-ui").stdout.strip())
    assert path.is_relative_to(storage_root)
    brief = read_brief(path)
    assert "## Copy\n" not in brief.body
    assert "## Design And Layout\n" not in brief.body
    brief.frontmatter["contact_surfaces"] = ["ui"]
    brief.body = brief.body.replace(
        "## Component Changes",
        "## Component Changes\n\n### app\n\nThe user sees a Save button below the form. "
        "Selecting Save confirms success in the form and announces it to assistive technology.",
    ).replace(
        "## Critical Contact Surfaces",
        "## Critical Contact Surfaces\n\n### ui\n\nThe app user saves the form using the interaction "
        "described in Component Changes, app. A failed save leaves the entered values available for retry.",
    )
    write_brief(brief)
    assert world.json("agent", "validate", "brief", str(path))["ok"]


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_monorepo_should_render_scoped_authorities_and_flavor_guidance(tmp_path: Path, mode: str) -> None:
    world, _ = monorepo(tmp_path, mode, documents=True)
    for name in (
        "clarify",
        "review-brief",
        "implement",
        "review",
        "configure",
        "init-config",
        "alignment-review",
        "review-docs",
    ):
        prompt = world.run("agent", "prompt", name).stdout
        for document in ("SHARED.md", "sdk-TESTING.md", "server-TESTING.md", "cli-TESTING.md"):
            assert document in prompt
        if name not in {"alignment-review", "review-docs"}:
            assert "Swift package public API" in prompt
            assert "TypeScript backend" in prompt
            assert "Python CLI commands" in prompt
            assert "Component Changes" in prompt
        assert "flavor: `python-lib`" not in prompt
        assert "do not assign exclusive file ownership" in prompt
    assert world.json("agent", "validate", "config", "--intended", str(Path(world.json("agent", "paths")["config"])))[
        "ok"
    ]


@pytest.mark.parametrize(
    "setting,value", [("path", "../"), ("path", "missing"), ("flavor", "unknown"), ("workflow", {})]
)
def test_monorepo_should_reject_invalid_components_before_workflow_mutation(
    tmp_path: Path, setting: str, value: object
) -> None:
    world, config = monorepo(tmp_path, "embedded")
    data = tomlkit.parse(config.read_text())
    data["components"]["server"][setting] = value
    config.write_text(tomlkit.dumps(data))
    before = sorted(path.name for path in (world.source / "changes/briefs").iterdir())
    result = world.run("agent", "clarify", "new-change", ok=False)
    assert f"components.server.{setting}" in result.stderr
    assert sorted(path.name for path in (world.source / "changes/briefs").iterdir()) == before
    assert not Path(world.env["FAKE_PROVIDER_LOG"]).exists()


def test_monorepo_should_combine_defaults_but_preserve_explicit_surface_preferences(tmp_path: Path) -> None:
    world, config = monorepo(tmp_path, "embedded")
    prompt = world.run("agent", "prompt", "clarify").stdout
    section = prompt.split("Enabled contact surfaces:", 1)[1].split("Critical Contact Surfaces", 1)[0]
    assert [line.split("`")[1] for line in section.splitlines() if line.startswith("- `")] == [
        "public_api",
        "packaging",
        "configuration",
        "observability",
        "api",
        "persistence",
        "background_jobs",
        "external_integrations",
        "auth",
    ]
    data = tomlkit.parse(config.read_text())
    data["surfaces"] = {"enabled": ["observability", "public_api"]}
    config.write_text(tomlkit.dumps(data))
    before = config.read_bytes()
    prompt = world.run("agent", "prompt", "clarify").stdout
    section = prompt.split("Enabled contact surfaces:", 1)[1].split("Critical Contact Surfaces", 1)[0]
    assert [line.split("`")[1] for line in section.splitlines() if line.startswith("- `")] == [
        "observability",
        "public_api",
    ]
    assert config.read_bytes() == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_monorepo_should_keep_one_brief_lifecycle_and_validate_component_references(tmp_path: Path, mode: str) -> None:
    world, _ = monorepo(tmp_path, mode)
    brief = reviewed_public_change(world)
    assert "## Component Changes" in brief.read_text()
    validation = world.json("agent", "validate", "brief", str(brief))
    assert validation["ok"], validation
    world.run("agent", "implement", brief.stem)
    active = world.json("agent", "current")
    assert active["id"] == brief.stem
    workbook = Path(active["workbook_path"])
    before = workbook.read_bytes()
    world.run("agent", "implement", brief.stem, cwd=world.source / "cli")
    assert workbook.read_bytes() == before
    assert world.json("agent", "current", cwd=world.source / "server")["brief_path"] == active["brief_path"]
    target = Path(active["brief_path"])
    world.mark("implementation-review", target)
    assert (
        world.json("agent", "gate", "status", "--gate", "implementation-review", "--target", str(target))["state"]
        == "QUALITY_GATE_FRESH"
    )
    (world.source / "server/worker.ts").write_text("changed server behavior\n")
    assert (
        world.json("agent", "gate", "status", "--gate", "implementation-review", "--target", str(target))["state"]
        == "QUALITY_GATE_REQUIRED"
    )
    brief.write_text(brief.read_text().replace("## Component Changes", "## Component Changes\n\n### unknown-package"))
    result = world.json("agent", "validate", "brief", str(brief))
    assert not result["ok"]
    assert "component_unknown" in {error["code"] for error in result["errors"]}


@pytest.mark.parametrize(
    ("mode", "layers"),
    [("embedded", "shared"), ("stealth", "package"), ("embedded", "neither"), ("stealth", "both")],
)
def test_monorepo_should_accept_independently_optional_documentation_layers(
    tmp_path: Path, mode: str, layers: str
) -> None:
    world, config = monorepo(tmp_path, mode, documents=True)
    assert config.is_relative_to(world.source if mode == "embedded" else world.home)
    data = tomlkit.parse(config.read_text())
    if layers in {"package", "neither"}:
        del data["canonical_docs"]
    if layers in {"shared", "neither"}:
        for component in data["components"].values():
            del component["canonical_docs"]
            del component["test_review"]
    config.write_text(tomlkit.dumps(data))
    before = {str(path): path.read_bytes() for path in world.source.rglob("*") if path.is_file()}
    assert world.json("agent", "validate", "config", "--intended", str(config))["ok"]
    prompt = world.run("agent", "prompt", "implement").stdout
    assert ("SHARED.md" in prompt) == (layers in {"shared", "both"})
    assert ("cli-TESTING.md" in prompt) == (layers in {"package", "both"})
    assert {str(path): path.read_bytes() for path in world.source.rglob("*") if path.is_file()} == before


@pytest.mark.parametrize("fault", ["missing document", "bad section", "escaping root", "escaping document"])
def test_monorepo_should_reject_unusable_scoped_authorities(tmp_path: Path, fault: str) -> None:
    world, config = monorepo(tmp_path, "embedded", documents=True)
    data = tomlkit.parse(config.read_text())
    if fault == "missing document":
        data["components"]["server"]["canonical_docs"]["architecture"]["paths"] = ["missing.md"]
    elif fault == "bad section":
        data["components"]["server"]["test_review"]["checklist_section"] = "Missing heading"
    else:
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "policy.md").write_text("# External rule\n")
        (world.source / "escape").symlink_to(outside, target_is_directory=True)
        if fault == "escaping root":
            data["components"]["server"]["path"] = "escape"
        else:
            data["components"]["server"]["canonical_docs"]["architecture"]["paths"] = ["escape/policy.md"]
    config.write_text(tomlkit.dumps(data))
    result = world.run("agent", "prompt", "implement", ok=False)
    assert "components.server" in result.stderr
    assert not Path(world.env["FAKE_PROVIDER_LOG"]).exists()


@pytest.mark.parametrize(
    "flavor,focus",
    [
        ("swift-lib", "Swift package public API"),
        ("typescript-backend", "TypeScript backend"),
        ("python-cli", "Python CLI commands"),
    ],
)
def test_single_project_should_accept_new_flavors_without_component_workflow(
    tmp_path: Path, flavor: str, focus: str
) -> None:
    world = WorkflowWorkspace(tmp_path)
    world.run("init", "--no-agent", "--flavor", flavor)
    assert "components" not in world.json("agent", "discover")
    assert focus in world.run("agent", "prompt", "implement").stdout


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_monorepo_should_keep_the_repository_workflow_when_a_package_holds_its_own_configuration(
    tmp_path: Path, mode: str
) -> None:
    world, config = monorepo(tmp_path, mode)
    expected = world.json("agent", "paths")
    package = world.source / "cli"
    (world.source / ".git").mkdir()  # the fake Git has no on-disk metadata; discovery finds the checkout by it
    (package / "agent-flow.config").write_text('name = "shadow"\nflavor = "python-cli"\n')

    assert world.json("agent", "paths", cwd=package) == expected
    assert world.json("agent", "discover", cwd=package)["storage"]["config"] == str(config)
