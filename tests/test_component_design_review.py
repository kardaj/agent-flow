"""Design review scoped to web-app components of a monorepo, through the installed CLI in disposable projects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_design_review import CONFIG, DesignWorld, design_report, finding

from agent_flow.config import ConfigError, config_from_data

WEB = """
[components.web]
path = "web"
flavor = "web-app"

[components.web.design_review]
capture = ["capture-ui", "web"]
docs = ["web/DESIGN.md"]
themes = ["light"]
viewports = [{ id = "wide", width = 1280, height = 720 }]
"""
ADMIN = """
[components.admin]
path = "admin"
flavor = "web-app"

[components.admin.design_review]
capture = ["capture-ui", "admin"]
themes = ["light"]
viewports = [{ id = "narrow", width = 360, height = 640 }]
"""
LIB = """
[components.lib]
path = "lib"
flavor = "python-lib"
"""
WEB_REPORT = design_report(["wide-light"], docs=["web/DESIGN.md"])
ADMIN_REPORT = design_report(["narrow-light"], docs=[])


def monorepo(tmp_path: Path, config: str, mode: str = "embedded") -> DesignWorld:
    design = DesignWorld(tmp_path, mode=mode, config=config)
    for name in ("web", "admin", "lib"):
        (design.source / name).mkdir()
    (design.source / "web" / "DESIGN.md").write_text("# Web design\n\n## Tokens\n\nUse the spacing scale.\n")
    design.provider.complete(WEB_REPORT)
    return design


def scope_files(directory: str) -> dict[str, bytes]:
    root = Path(directory)
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def mark_scope(directory: str) -> dict[str, bytes]:
    """Give every captured file in a scope distinct bytes, so a later capture that overwrites one shows up."""

    root = Path(directory)
    for path in root.rglob("*"):
        if path.is_file():
            path.write_bytes(f"kept {path.relative_to(root)}".encode())
    return scope_files(directory)


@pytest.mark.parametrize("command", [("agent", "design-review"), ("agent", "review", "design"), ("design-review",)])
def test_a_component_review_captures_and_judges_only_that_component(tmp_path: Path, command: tuple[str, ...]) -> None:
    design = monorepo(tmp_path, WEB + ADMIN + LIB)
    design.provider.complete(ADMIN_REPORT)
    admin = json.loads(design.run("agent", "design-review", "--component", "admin").stdout)
    admin_files = mark_scope(admin["capture"]["directory"])
    design.provider.complete(WEB_REPORT)

    result = design.run(*command, "--component", "web")

    call = design.captures()[-1]
    directory = Path(design.paths["current"]) / "design-review" / "components" / "web" / "screenshots"
    assert (call["argv"], Path(call["cwd"]), call["screenshots"]) == (["web"], design.source, str(directory))
    assert [variant["id"] for variant in call["variants"]] == ["wide-light"]
    assert sorted(admin_files) == [
        "JOURNEYS.md",
        "capture.json",
        "narrow-light/home.png",
        "narrow-light/nested/detail.webp",
        "narrow-light/notes.txt",
        "stray/ignored.png",
    ]
    assert scope_files(admin["capture"]["directory"]) == admin_files
    prompt = design.provider.prompt.read_text()
    assert "Scope: component `web` at `web`" in prompt and "`web/DESIGN.md`" in prompt
    assert "narrow-light" not in prompt
    if command[0] == "agent":
        report = json.loads(result.stdout)
        assert (report["component"], report["status"]) == ("web", "satisfied")
        assert report["reviews"]["alignment"] is None
        assert report["capture"]["directory"] == str(directory)
    else:
        assert result.stdout.startswith("Design review (component web): satisfied")


def test_root_and_component_scopes_never_touch_each_others_screenshots(tmp_path: Path) -> None:
    design = monorepo(tmp_path, CONFIG + WEB)
    design.provider.complete(design_report())
    root = json.loads(design.run("agent", "design-review").stdout)
    root_files = mark_scope(root["capture"]["directory"])
    design.provider.complete(WEB_REPORT)

    web = json.loads(design.run("agent", "design-review", "--component", "web").stdout)
    root_after_web = scope_files(root["capture"]["directory"])
    web_files = mark_scope(web["capture"]["directory"])
    design.provider.complete(design_report())
    again = json.loads(design.run("agent", "design-review").stdout)

    assert (root["component"], web["component"], again["component"]) == (None, "web", None)
    assert root_after_web == root_files
    assert scope_files(web["capture"]["directory"]) == web_files


def test_without_a_root_table_the_only_component_table_is_selected(tmp_path: Path) -> None:
    design = monorepo(tmp_path, WEB + LIB)

    report = json.loads(design.run("agent", "design-review").stdout)

    assert report["component"] == "web"
    assert design.captures()[0]["argv"] == ["web"]


@pytest.mark.parametrize(
    ("config", "arguments", "message"),
    [
        (
            WEB + ADMIN,
            (),
            "needs --component when several components configure design_review; available: "
            "--component web, --component admin",
        ),
        (
            CONFIG + WEB + LIB,
            ("--component", "mobile"),
            "--component mobile: no such component; available: root, --component web",
        ),
        (CONFIG + WEB + LIB, ("--component", "lib"), "--component lib: the component has no design_review table"),
        (CONFIG, ("--component", "web"), "--component web: no such component; available: root"),
        (LIB, (), "requires a [design_review] table, or a [components.<id>.design_review] table"),
    ],
)
def test_scope_selection_failures_list_the_scopes_before_capture(
    tmp_path: Path, config: str, arguments: tuple[str, ...], message: str
) -> None:
    design = monorepo(tmp_path, config)

    result = design.run("agent", "design-review", *arguments, ok=False)

    error = json.loads(result.stdout)["error"]
    assert error["code"] == "design_review_failed" and message in error["message"]
    assert design.captures() == [] and design.launches() == 0
    human = design.run("design-review", *arguments, ok=False)
    assert human.stdout == "" and message in human.stderr


def test_a_missing_component_document_fails_before_capture(tmp_path: Path) -> None:
    design = monorepo(tmp_path, WEB)
    (design.source / "web" / "DESIGN.md").unlink()

    result = design.run("agent", "design-review", "--component", "web", ok=False)

    assert (
        "components.web.design_review.docs must name existing files: web/DESIGN.md does not exist"
        in (json.loads(result.stdout)["error"]["message"])
    )
    assert design.captures() == [] and design.launches() == 0


def test_the_component_prompt_renders_its_scope_without_capture(tmp_path: Path) -> None:
    design = monorepo(tmp_path, CONFIG + WEB)

    prompt = design.run("agent", "prompt", "design-review", "--component", "web").stdout
    root = design.run("agent", "prompt", "design-review").stdout

    assert design.captures() == []
    assert "Scope: component `web` at `web`" in prompt and "`wide-light`" in prompt and "0 images" in prompt
    assert "Scope: component" not in root and "`narrow-dark`" in root
    rejected = design.run("agent", "prompt", "implement", "--component", "web", ok=False)
    assert "--component is available only for the design-review prompt" in rejected.stderr


def test_no_capture_reviews_only_the_components_existing_screenshots(tmp_path: Path) -> None:
    design = monorepo(tmp_path, CONFIG + WEB)
    missing = design.run("agent", "design-review", "--component", "web", "--no-capture", ok=False)
    assert "variants have no images: wide-light" in json.loads(missing.stdout)["error"]["message"]
    design.run("agent", "design-review", "--component", "web")

    report = json.loads(design.run("agent", "design-review", "--component", "web", "--no-capture").stdout)

    assert len(design.captures()) == 1
    assert report["capture"]["ran"] is False and [row["image_count"] for row in report["variants"]] == [2]
    assert {entry["variant"] for entry in report["reviews"]["taste"]["screenshots"]} == {"wide-light"}


def test_stealth_component_screenshots_live_in_machine_local_state(tmp_path: Path) -> None:
    design = monorepo(tmp_path, WEB, mode="stealth")
    before = design.source_files()

    report = json.loads(design.run("agent", "design-review", "--component", "web").stdout)

    directory = Path(report["capture"]["directory"])
    assert directory.parts[-4:] == ("design-review", "components", "web", "screenshots")
    assert directory.is_relative_to(design.world.state) and not directory.is_relative_to(design.source)
    assert design.source_files() == before


def test_unreadable_images_are_defects_and_missing_states_keep_their_kind(tmp_path: Path) -> None:
    design = monorepo(tmp_path, WEB)
    unreadable = finding(
        screenshots=["wide-light/home.png"],
        variants=["wide-light"],
        evidence="The image could not be opened.",
        correction="Fix the capture so it writes a valid PNG.",
    )
    missing = finding(
        "missing state",
        id="M1",
        variants=[],
        screenshots=[],
        authority="web/DESIGN.md#Tokens",
        title="Empty state is not captured",
    )
    design.provider.complete(
        design_report(
            ["wide-light"], docs=["web/DESIGN.md"], findings=[unreadable, missing], unreadable=("wide-light/home.png",)
        )
    )

    report = json.loads(design.run("agent", "design-review", "--component", "web").stdout)

    taste = report["reviews"]["taste"]
    assert report["status"] == "needs work" and taste["reviewer"]["repair"] is None
    assert [item["kind"] for item in taste["findings"]] == ["defect", "missing state"]

    silent = design_report(
        ["wide-light"], docs=["web/DESIGN.md"], unreadable=("wide-light/home.png",), status="satisfied"
    )
    design.provider.complete(silent, silent)
    result = design.run("agent", "design-review", "--component", "web", ok=False)
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "design_review_failed" and "report repair failed" in error["message"]

    design.provider.complete(design_report(["wide-light"], docs=["web/DESIGN.md"], unreadable=("web/DESIGN.md",)))
    assert json.loads(design.run("agent", "design-review", "--component", "web").stdout)["status"] == "incomplete"


def component(identifier: str = "web", flavor: str = "web-app", **table: Any) -> dict[str, Any]:
    return {"components": {identifier: {"path": "web", "flavor": flavor, "design_review": {"capture": ["x"], **table}}}}


@pytest.mark.parametrize(
    ("data", "key"),
    [
        (component(flavor="python-lib"), "components.web.design_review"),
        (component(".."), "components....design_review"),
        (component("a/b"), "components.a/b.design_review"),
        (component(".hidden"), "components..hidden.design_review"),
        (component(themes=["Dark"]), "components.web.design_review.themes"),
        (component(docs=["../DESIGN.md"]), "components.web.design_review.docs"),
        (component(screenshots="shots"), "components.web.design_review.screenshots"),
        (
            {"components": {"web": {"path": "web", "flavor": "web-app", "design_review": {}}}},
            "components.web.design_review.capture",
        ),
    ],
)
def test_invalid_component_tables_fail_configuration_loading_naming_the_component(
    tmp_path: Path, data: dict[str, Any], key: str
) -> None:
    (tmp_path / "web").mkdir()

    with pytest.raises(ConfigError) as error:
        config_from_data(tmp_path, data)

    assert error.value.key == key


def test_unsafe_ids_load_without_a_design_review_table(tmp_path: Path) -> None:
    (tmp_path / "web").mkdir()
    for identifier in ("..", ".hidden"):
        loaded = config_from_data(tmp_path, {"components": {identifier: {"path": "web", "flavor": "web-app"}}})
        assert loaded.components[identifier].design_review is None
    loaded = config_from_data(tmp_path, component("web_2.x", docs=["web/DESIGN.md"]))
    assert loaded.components["web_2.x"].design_review is not None


def test_an_invalid_component_table_fails_the_command(tmp_path: Path) -> None:
    design = monorepo(tmp_path, WEB.replace('flavor = "web-app"', 'flavor = "python-lib"'))

    result = design.run("agent", "design-review", ok=False)

    message = json.loads(result.stdout)["error"]["message"]
    assert "components.web.design_review is available only for web-app components" in message
    assert design.captures() == []


@pytest.mark.parametrize("enabled", [True, False])
def test_monorepo_architecture_prompt_points_the_recommendation_at_component_tables(
    tmp_path: Path, enabled: bool
) -> None:
    design = monorepo(tmp_path, WEB + ("" if enabled else "\n[architecture_review]\ndesign_review = false\n"))

    prompt = design.run("agent", "prompt", "architecture-review").stdout

    if enabled:
        assert "recommends agent-flow's design review loop" in prompt
        assert "`[components.<id>.design_review]` for a `web-app` component" in prompt
    else:
        assert "the design review recommendation, is disabled" in prompt
        assert "recommends agent-flow's design review loop" not in prompt
