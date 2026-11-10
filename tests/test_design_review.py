"""Whole-UI design review through the installed CLI in disposable projects, with fake capture and provider processes."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from fakes import FakeCapture, StructuredReviewProvider, WorkflowWorkspace

from agent_flow.cli import CliAdapters, cli
from agent_flow.config import ConfigError, config_from_data
from agent_flow.design_review import Inventory, validate_report
from agent_flow.models import DesignReviewSettings, ProjectConfig, ProjectPaths, Viewport
from agent_flow.review_schema import ReportViolations

COMMANDS = [("design-review",), ("agent", "design-review"), ("agent", "review", "design")]
DOCS = ["docs/DESIGN.md", "docs/BEHAVIORS.md"]
CONFIG = """
[design_review]
capture = ["capture-ui", "--all"]
docs = ["docs/DESIGN.md", "docs/BEHAVIORS.md"]
themes = ["light", "dark"]
viewports = [
  { id = "wide", width = 1280, height = 720 },
  { id = "narrow", width = 360, height = 640 },
]
"""
VARIANTS = ["wide-light", "wide-dark", "narrow-light", "narrow-dark"]
IMAGES = ("home.png", "nested/detail.webp")
CAPTURE = """import json, os, pathlib, sys
record = pathlib.Path(os.environ["FAKE_CAPTURE_RECORD"])
calls = json.loads(record.read_text()) if record.exists() else []
calls.append({
    "argv": sys.argv[1:],
    "cwd": os.getcwd(),
    "screenshots": os.environ.get("AGENT_FLOW_SCREENSHOTS_DIR"),
    "variants": json.loads(os.environ.get("AGENT_FLOW_DESIGN_VARIANTS", "null")),
})
record.write_text(json.dumps(calls))
for line in range(30):
    print(f"capture line {line}", flush=True)
mode = os.environ.get("FAKE_CAPTURE_MODE", "honor")
if mode == "fail":
    sys.exit(3)
if mode == "fixed":
    target = pathlib.Path("artifacts/contact-sheets")
    target.mkdir(parents=True, exist_ok=True)
    (target / "sheet.png").write_bytes(b"png")
    sys.exit(0)
directory = pathlib.Path(os.environ["AGENT_FLOW_SCREENSHOTS_DIR"])
(directory / "JOURNEYS.md").write_text("# Journeys\\n")
(directory / "capture.json").write_text('{"time": "2026-01-02T03:04:05Z", "timezone": "UTC", "locale": "en"}')
(directory / "stray").mkdir(exist_ok=True)
(directory / "stray" / "ignored.png").write_bytes(b"png")
skip = set(os.environ.get("FAKE_CAPTURE_SKIP", "").split(","))
for variant in json.loads(os.environ["AGENT_FLOW_DESIGN_VARIANTS"]):
    if variant["id"] in skip:
        continue
    folder = pathlib.Path(variant["directory"])
    (folder / "nested").mkdir(parents=True, exist_ok=True)
    (folder / "home.png").write_bytes(b"png")
    (folder / "nested" / "detail.webp").write_bytes(b"webp")
    (folder / "notes.txt").write_text("not an image")
    if os.environ.get("FAKE_CAPTURE_EXTRA"):
        (folder / os.environ["FAKE_CAPTURE_EXTRA"]).write_bytes(b"png")
"""


def images(variants: list[str] = VARIANTS, extra: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    return [(variant, f"{variant}/{name}") for variant in variants for name in (*IMAGES, *extra)]


def design_report(
    variants: list[str] = VARIANTS,
    *,
    docs: list[str] = DOCS,
    findings: list[dict[str, Any]] | None = None,
    unreadable: tuple[str, ...] = (),
    status: str | None = None,
    extra: tuple[str, ...] = (),
) -> dict[str, Any]:
    findings = findings or []
    documents = [{"path": path, "status": "unreadable" if path in unreadable else "read"} for path in docs]
    screenshots = [
        {
            "path": path,
            "variant": variant,
            "status": "unreadable" if path in unreadable else "reviewed",
            "notes": "Dashboard with three fake projects.",
        }
        for variant, path in images(variants, extra)
    ]
    if status is None:
        material = any(finding["kind"] != "pattern" for finding in findings)
        blocked = any(entry["status"] == "unreadable" for entry in [*documents, *screenshots])
        status = "needs work" if material else "incomplete" if blocked else "satisfied"
    return {
        "schema_version": 1,
        "status": status,
        "summary": "The captured screens are consistent across variants.",
        "documents": documents,
        "screenshots": screenshots,
        "findings": findings,
        "limitations": ["Keyboard focus cannot be judged from still images."],
    }


def finding(kind: str = "defect", **fields: Any) -> dict[str, Any]:
    return {
        "id": "D1",
        "kind": kind,
        "impact": "medium",
        "title": "Header actions wrap on narrow screens",
        "variants": ["narrow-light"],
        "screenshots": ["narrow-light/home.png"],
        "screen": "Dashboard",
        "evidence": "The refresh button drops below the title.",
        "authority": "design rubric",
        "correction": "Collapse secondary actions into the overflow menu.",
        **fields,
    }


class DesignWorld:
    """A disposable initialized project with fake capture and provider executables on PATH."""

    def __init__(self, tmp_path: Path, mode: str = "embedded", config: str = CONFIG) -> None:
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.world = WorkflowWorkspace(tmp_path)
        self.source = self.world.source
        self.provider = StructuredReviewProvider(tmp_path / "provider tools")
        tools = tmp_path / "capture tools"
        tools.mkdir()
        capture = tools / "capture-ui"
        capture.write_text(f"#!{sys.executable}\n{CAPTURE}")
        capture.chmod(0o755)
        self.record = tmp_path / "capture-record.json"
        self.world.env.update(
            {
                "PATH": f"{self.provider.directory}{os.pathsep}{tools}{os.pathsep}{self.world.env['PATH']}",
                "FAKE_CAPTURE_RECORD": str(self.record),
            }
        )
        self.world.run("init", "--mode", mode, "--no-agent")
        self.paths = self.world.json("agent", "paths")
        (self.source / "docs").mkdir()
        for document in DOCS:
            (self.source / document).write_text("# Design\n\n## Tokens\n\nUse the spacing scale.\n")
        self.config = Path(self.paths["config"])
        self.config.write_text(self.config.read_text() + config)
        self.provider.complete(design_report())

    def run(self, *args: str, ok: bool = True, **environment: str):
        saved = dict(self.world.env)
        self.world.env.update(environment)
        try:
            return self.world.run(*args, ok=ok)
        finally:
            self.world.env.clear()
            self.world.env.update(saved)

    def reviewed_brief(self, slug: str, *, ui: bool = True) -> Path:
        """Create a managed brief, enable the `ui` contact surface when asked, and mark its brief review clean."""
        brief = Path(self.world.run("new", slug).stdout.strip())
        if ui:
            brief.write_text(brief.read_text().replace("contact_surfaces:\n", "contact_surfaces:\n  - ui\n", 1))
        self.world.mark("brief-review", brief)
        return brief

    def captures(self) -> list[dict[str, Any]]:
        return json.loads(self.record.read_text()) if self.record.exists() else []

    def launches(self) -> int:
        return len(self.provider.calls.read_text().splitlines()) if self.provider.calls.exists() else 0

    def source_files(self) -> set[str]:
        current = Path(self.paths["current"])
        return {
            str(path.relative_to(self.source))
            for path in self.source.rglob("*")
            if path.is_file() and not path.is_relative_to(current)
        }


@pytest.fixture
def design(tmp_path: Path) -> DesignWorld:
    return DesignWorld(tmp_path)


@pytest.mark.parametrize("command", COMMANDS)
def test_design_review_should_capture_every_variant_once_and_review_every_image(
    design: DesignWorld, command: tuple[str, ...]
) -> None:
    before = design.source_files()

    result = design.run(*command)

    [call] = design.captures()
    directory = Path(design.paths["current"]) / "design-review" / "screenshots"
    assert call["argv"] == ["--all"]
    assert Path(call["cwd"]) == design.source
    assert call["screenshots"] == str(directory)
    assert call["variants"] == [
        {
            "id": f"{viewport}-{theme}",
            "theme": theme,
            "viewport": viewport,
            "width": width,
            "height": height,
            "directory": str(directory / f"{viewport}-{theme}"),
        }
        for viewport, width, height in (("wide", 1280, 720), ("narrow", 360, 640))
        for theme in ("light", "dark")
    ]
    assert design.source_files() == before
    prompt = design.provider.prompt.read_text()
    for variant, path in images():
        assert f"`{variant}`" in prompt and f"`{path}`" in prompt
    for path in ("JOURNEYS.md", "capture.json", *DOCS):
        assert f"`{path}`" in prompt
    assert "ignored.png" not in prompt and "notes.txt" not in prompt
    assert "1280x720" in prompt and "360x640" in prompt
    args = design.provider.args.read_text().splitlines()
    assert args[args.index("--model") + 1] == "gpt-6.1-sol"
    assert 'model_reasoning_effort="high"' in args
    assert args[args.index("--sandbox") + 1] == "read-only"
    if command[0] == "agent":
        report = json.loads(result.stdout)
        assert report["status"] == "satisfied"
        assert report["capture"] == {"ran": True, "directory": str(directory), "command": ["capture-ui", "--all"]}
        assert [(row["id"], row["width"], row["height"], row["image_count"]) for row in report["variants"]] == [
            ("wide-light", 1280, 720, 2),
            ("wide-dark", 1280, 720, 2),
            ("narrow-light", 360, 640, 2),
            ("narrow-dark", 360, 640, 2),
        ]
        assert report["reviewer"]["provider"] == "codex" and report["reviewer"]["repair"] is None
    else:
        assert result.stdout.startswith("Design review: satisfied")
        assert "wide-light 1280x720: 2 images" in result.stdout
        assert "Capture: ran capture-ui --all" in result.stdout


def test_default_variants_apply_and_a_light_only_matrix_requires_only_light_directories(tmp_path: Path) -> None:
    defaults = DesignWorld(tmp_path / "defaults", config='\n[design_review]\ncapture = ["capture-ui"]\n')
    defaults.provider.complete(design_report(["desktop-light", "desktop-dark", "mobile-light", "mobile-dark"], docs=[]))
    report = json.loads(defaults.run("agent", "design-review").stdout)
    assert [(row["id"], row["width"], row["height"]) for row in report["variants"]] == [
        ("desktop-light", 1440, 900),
        ("desktop-dark", 1440, 900),
        ("mobile-light", 390, 844),
        ("mobile-dark", 390, 844),
    ]

    light = DesignWorld(tmp_path / "light", config='\n[design_review]\ncapture = ["capture-ui"]\nthemes = ["light"]\n')
    light.provider.complete(design_report(["desktop-light", "mobile-light"], docs=[]))
    report = json.loads(light.run("agent", "design-review").stdout)
    assert [row["id"] for row in report["variants"]] == ["desktop-light", "mobile-light"]
    assert [row["id"] for row in light.captures()[0]["variants"]] == ["desktop-light", "mobile-light"]


def test_each_capture_starts_empty_and_no_capture_reviews_the_last_capture(design: DesignWorld) -> None:
    missing = design.run("agent", "design-review", "--no-capture", ok=False)
    assert json.loads(missing.stdout)["error"]["code"] == "design_review_failed"
    assert "wide-light, wide-dark, narrow-light, narrow-dark" in missing.stderr
    assert design.captures() == [] and design.launches() == 0

    design.provider.complete(design_report(extra=("stale.png",)))
    design.run("agent", "design-review", FAKE_CAPTURE_EXTRA="stale.png")
    design.provider.complete(design_report())
    second = json.loads(design.run("agent", "design-review").stdout)
    assert "stale.png" not in design.provider.prompt.read_text()
    assert all("stale" not in entry["path"] for entry in second["screenshots"])

    reviewed = json.loads(design.run("agent", "design-review", "--no-capture").stdout)
    assert len(design.captures()) == 2
    assert reviewed["capture"]["ran"] is False
    assert [row["image_count"] for row in reviewed["variants"]] == [2, 2, 2, 2]


def test_rendered_implementation_loop_always_regenerates_screenshots(design: DesignWorld) -> None:
    brief = design.reviewed_brief("ui change")
    prompt = design.run("agent", "implement", str(brief)).stdout
    loop = prompt[prompt.index("## Design Review Loop") : prompt.index("## Findings And Bug Reports")]
    assert "design-review -o <log>" in loop and "Never use `--no-capture`" in loop


@pytest.mark.parametrize("command", [COMMANDS[0], COMMANDS[1]])
@pytest.mark.parametrize(
    ("environment", "config", "message"),
    [
        ({"FAKE_CAPTURE_MODE": "fail"}, CONFIG, "exited with status 3"),
        ({}, CONFIG.replace('"capture-ui"', '"missing-capture"'), "capture command not found: missing-capture"),
        ({"FAKE_CAPTURE_SKIP": "narrow-dark"}, CONFIG, "variants have no images: narrow-dark"),
        ({}, CONFIG.replace("docs/BEHAVIORS.md", "docs/MISSING.md"), "docs/MISSING.md does not exist"),
        ({}, CONFIG.replace("docs/BEHAVIORS.md", "docs/folder.md"), "docs/folder.md is a directory"),
    ],
)
def test_capture_and_document_failures_stop_before_the_provider(
    tmp_path: Path, command: tuple[str, ...], environment: dict[str, str], config: str, message: str
) -> None:
    design = DesignWorld(tmp_path, config=config)
    (design.source / "docs" / "folder.md").mkdir()

    result = design.run(*command, ok=False, **environment)

    assert message in result.stderr
    assert design.launches() == 0
    if command[0] == "agent":
        assert json.loads(result.stdout)["error"]["code"] == "design_review_failed"
    else:
        assert result.stdout == ""
    if environment.get("FAKE_CAPTURE_MODE") == "fail":
        assert "capture-ui --all" in result.stderr
        assert "capture line 29" in result.stderr and "capture line 10" in result.stderr
        assert "capture line 9\n" not in result.stderr
    if "does not exist" in message or "directory" in message:
        assert design.captures() == []


def test_design_review_requires_initialization_and_configuration(tmp_path: Path) -> None:
    design = DesignWorld(tmp_path / "configured", config="")
    result = design.run("agent", "design-review", ok=False)
    assert "[design_review] table" in json.loads(result.stdout)["error"]["message"]
    assert "[design_review] table" in design.run("agent", "prompt", "design-review", ok=False).stderr

    bare = tmp_path / "bare"
    bare.mkdir()
    result = design.world.run("agent", "design-review", cwd=bare, ok=False)
    assert json.loads(result.stdout)["error"]["code"] == "design_review_failed"


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_prompt_renders_rubric_documents_variants_and_inventory_without_capture(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode)
    before = design.source_files()
    empty = design.run("agent", "prompt", "design-review").stdout
    assert design.captures() == []
    assert "Cross-variant comparison" in empty and "`docs/DESIGN.md`" in empty
    assert "`wide-light`: theme `light`, viewport `wide` at 1280x720 pixels, 0 images" in empty

    design.run("agent", "design-review")
    rendered = design.run("agent", "prompt", "design-review").stdout
    assert len(design.captures()) == 1
    assert "`narrow-dark/nested/detail.webp`" in rendered and "`JOURNEYS.md`" in rendered
    [call] = design.captures()
    assert f"Screenshots directory: `{call['screenshots']}`" in rendered
    assert design.source_files() == before
    for flag in ("--agent", "-o", "--verbose", "--no-capture"):
        assert design.run("agent", "prompt", "design-review", flag, ok=False).returncode != 0


@pytest.mark.parametrize(
    ("findings", "unreadable", "expected"),
    [
        ([finding()], ("wide-dark/home.png",), "needs work"),
        (
            [
                finding(
                    "missing state",
                    variants=["narrow-light", "narrow-dark"],
                    screenshots=["wide-light/nested/detail.webp"],
                    title="Detail view is not captured on narrow screens",
                )
            ],
            (),
            "needs work",
        ),
        ([], ("wide-dark/home.png",), "incomplete"),
        ([], ("docs/BEHAVIORS.md",), "incomplete"),
        ([finding("pattern")], (), "satisfied"),
        ([], (), "satisfied"),
    ],
)
def test_status_precedence_is_reported(
    design: DesignWorld, findings: list[dict[str, Any]], unreadable: tuple[str, ...], expected: str
) -> None:
    design.provider.complete(design_report(findings=findings, unreadable=unreadable))
    report = json.loads(design.run("agent", "design-review").stdout)
    assert report["status"] == expected and report["reviewer"]["repair"] is None


@pytest.mark.parametrize(
    "invalid",
    [
        lambda report: report["screenshots"].pop(),
        lambda report: report["screenshots"].append({**report["screenshots"][0], "path": "wide-light/invented.png"}),
        lambda report: report["screenshots"][0].update(variant="narrow-dark"),
        lambda report: report["findings"].append(finding(screenshots=["wide-light/unknown.png"])),
        lambda report: report["findings"].append(finding(variants=["tablet-light"])),
        lambda report: report["documents"].pop(),
        lambda report: report["screenshots"].append(dict(report["screenshots"][0])),
        lambda report: report["documents"].append(dict(report["documents"][0])),
        lambda report: report["findings"].append(finding(screenshots=[])),
        lambda report: report.update(status="needs work"),
        lambda report: report["findings"].append(finding("guidance conflict")),
        lambda report: report["findings"].append(finding("missing state", screenshots=[], variants=[])),
    ],
)
def test_invalid_reports_get_one_repair_then_fail(design: DesignWorld, invalid: Any) -> None:
    broken = design_report()
    invalid(broken)
    design.provider.complete(broken, design_report())
    repaired = json.loads(design.run("agent", "design-review").stdout)
    assert repaired["reviewer"]["repair"]["violations"] and design.launches() == 2

    design.provider.complete(broken, broken)
    result = design.run("agent", "design-review", ok=False)
    assert "report repair failed" in json.loads(result.stdout)["error"]["message"]
    assert design.launches() == 4


def settings_config(tmp_path: Path) -> tuple[ProjectConfig, Inventory]:
    config = ProjectConfig(
        name="ui",
        flavor="web-app",
        paths=ProjectPaths.from_root(tmp_path),
        design_review=DesignReviewSettings(
            capture=("capture-ui",),
            docs=tuple(DOCS),
            viewports=(Viewport("wide", 1280, 720), Viewport("narrow", 360, 640)),
        ),
    )
    by_variant = {variant: tuple(path for owner, path in images() if owner == variant) for variant in VARIANTS}
    return config, Inventory(tmp_path, by_variant, ())


@pytest.mark.parametrize(
    ("kind", "fields", "valid"),
    [
        ("missing state", {"variants": ["narrow-light", "narrow-dark"], "screenshots": ["wide-light/home.png"]}, True),
        ("missing state", {"variants": [], "screenshots": [], "authority": "docs/BEHAVIORS.md#Empty states"}, True),
        ("missing state", {"variants": [], "screenshots": []}, False),
        ("missing state", {"variants": ["wide-light"], "screenshots": ["wide-light/home.png"]}, False),
        ("guidance conflict", {"authority": "docs/DESIGN.md#Tokens"}, True),
        ("guidance conflict", {"authority": "docs/DESIGN.md#Tokens", "screenshots": [], "variants": []}, True),
        ("guidance conflict", {"authority": "design rubric"}, False),
        ("guidance conflict", {"authority": "docs/OTHER.md#Tokens"}, False),
        ("guidance conflict", {"authority": "docs/DESIGN.md"}, False),
        ("guidance conflict", {"authority": "docs/DESIGN.md-forged#Tokens"}, False),
        ("guidance conflict", {"authority": "docs/DESIGN.mdx#Tokens"}, False),
        ("guidance conflict", {"authority": "docs/DESIGN.md Tokens"}, True),
        ("defect", {"screenshots": []}, False),
        ("pattern", {"screenshots": []}, False),
        ("defect", {"authority": "the team wiki"}, False),
    ],
)
def test_finding_evidence_rules(tmp_path: Path, kind: str, fields: dict[str, Any], valid: bool) -> None:
    config, inventory = settings_config(tmp_path)
    report = design_report(findings=[finding(kind, **fields)])
    if valid:
        assert validate_report(report, config, inventory) is report
    else:
        with pytest.raises(ReportViolations):
            validate_report(report, config, inventory)


@pytest.mark.parametrize(
    ("table", "key"),
    [
        ({}, "design_review.capture"),
        ({"capture": []}, "design_review.capture"),
        ({"capture": ["run", ""]}, "design_review.capture"),
        ({"capture": ["run", 1]}, "design_review.capture"),
        ({"capture": "bun run sheet"}, "design_review.capture"),
        ({"capture": ["run"], "docs": ["/abs/DESIGN.md"]}, "design_review.docs"),
        ({"capture": ["run"], "docs": ["../DESIGN.md"]}, "design_review.docs"),
        ({"capture": ["run"], "docs": ["docs/mockup.png"]}, "design_review.docs"),
        ({"capture": ["run"], "screenshots": "shots"}, "design_review.screenshots"),
        ({"capture": ["run"], "themes": []}, "design_review.themes"),
        ({"capture": ["run"], "themes": ["light", "light"]}, "design_review.themes"),
        ({"capture": ["run"], "themes": ["a/b"]}, "design_review.themes"),
        ({"capture": ["run"], "themes": [".."]}, "design_review.themes"),
        ({"capture": ["run"], "themes": ["Dark"]}, "design_review.themes"),
        ({"capture": ["run"], "themes": ["2x"]}, "design_review.themes"),
        ({"capture": ["run"], "viewports": []}, "design_review.viewports"),
        ({"capture": ["run"], "viewports": [{"id": "a", "width": 0, "height": 1}]}, "design_review.viewports[0].width"),
        ({"capture": ["run"], "viewports": [{"id": "a", "width": 1}]}, "design_review.viewports[0].height"),
        (
            {"capture": ["run"], "viewports": [{"id": "a", "width": 1, "height": 1, "scale": 2}]},
            "design_review.viewports[0].scale",
        ),
        (
            {"capture": ["run"], "viewports": [{"id": "a", "width": 1, "height": 1}] * 2},
            "design_review.viewports",
        ),
        ({"capture": ["run"], "viewports": [{"id": "../a", "width": 1, "height": 1}]}, "design_review.viewports"),
        (
            {
                "capture": ["run"],
                "themes": ["c", "b-c"],
                "viewports": [{"id": "a-b", "width": 1, "height": 1}, {"id": "a", "width": 1, "height": 1}],
            },
            "design_review.viewports",
        ),
    ],
)
def test_invalid_design_review_configuration_names_the_key(tmp_path: Path, table: dict[str, Any], key: str) -> None:
    with pytest.raises(ConfigError) as error:
        config_from_data(tmp_path, {"design_review": table})
    assert error.value.key == key


def test_component_tables_and_non_boolean_architecture_switch_are_rejected(tmp_path: Path) -> None:
    (tmp_path / "web").mkdir()
    component = {"components": {"web": {"path": "web", "flavor": "web-app", "design_review": {"capture": ["x"]}}}}
    with pytest.raises(ConfigError) as error:
        config_from_data(tmp_path, component)
    assert error.value.key == "components.web.design_review"
    with pytest.raises(ConfigError) as error:
        config_from_data(tmp_path, {"architecture_review": {"design_review": "no"}})
    assert error.value.key == "architecture_review.design_review"
    assert (
        config_from_data(tmp_path, {"architecture_review": {"design_review": False}}).architecture_design_review
        is False
    )
    assert config_from_data(tmp_path, {}).architecture_design_review is True


def test_invalid_configuration_fails_the_command_with_the_key(tmp_path: Path) -> None:
    design = DesignWorld(tmp_path, config='\n[design_review]\ncapture = ["capture-ui"]\nthemes = ["Dark"]\n')
    result = design.run("agent", "design-review", ok=False)
    assert "design_review.themes" in json.loads(result.stdout)["error"]["message"]
    assert design.captures() == []


@pytest.mark.parametrize(
    ("value", "outcome"),
    [
        (None, ("gpt-6.1-sol", "high", None)),
        ("gpt-6-astra:medium:fast", ("gpt-6-astra", "medium", "fast")),
        ("", None),
        ("gpt-6-astra", None),
        ("gpt-6-astra:extreme", None),
    ],
)
def test_design_review_task_control(design: DesignWorld, value: str | None, outcome: tuple | None) -> None:
    environment = {"AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW": "other-model:low", "AGENT_FLOW_CODEX_TESTING_REVIEW": ""}
    if value is not None:
        environment["AGENT_FLOW_CODEX_DESIGN_REVIEW"] = value
    result = design.run("agent", "design-review", ok=outcome is not None, **environment)
    if outcome is None:
        assert "AGENT_FLOW_CODEX_DESIGN_REVIEW" in json.loads(result.stdout)["error"]["message"]
        assert design.captures() == [] and design.launches() == 0
        return
    args = design.provider.args.read_text().splitlines()
    model, effort, tier = outcome
    assert args[args.index("--model") + 1] == model
    assert f'model_reasoning_effort="{effort}"' in args
    assert (f'service_tier="{tier}"' in args) == (tier is not None)


def test_verbose_streams_and_output_saves_capture_then_transcript(design: DesignWorld, tmp_path: Path) -> None:
    log = tmp_path / "logs" / "design.log"
    result = design.run("agent", "design-review", "--verbose", "-o", str(log))
    report = json.loads(result.stdout)
    assert report["status"] == "satisfied"
    assert result.stderr.index("capture line 0") < result.stderr.index("PRIVATE EXPLORATION")
    saved = log.read_text()
    assert saved.index("capture line 29") < saved.index("thread.started")

    quiet = design.run("agent", "design-review")
    assert "capture line" not in quiet.stderr and "PRIVATE EXPLORATION" not in quiet.stderr

    inside = design.run("agent", "design-review", "-o", str(design.source / "design.log"), ok=False)
    assert "outside the source repository" in json.loads(inside.stdout)["error"]["message"]
    linked = tmp_path / "linked.log"
    linked.write_text("keep")
    os.link(linked, tmp_path / "other.log")
    refused = design.run("agent", "design-review", "-o", str(linked), ok=False)
    assert "hard-linked" in json.loads(refused.stdout)["error"]["message"]
    assert linked.read_text() == "keep"


def test_stealth_screenshots_live_in_machine_local_state(tmp_path: Path) -> None:
    design = DesignWorld(tmp_path, mode="stealth")
    before = {str(path.relative_to(design.source)) for path in design.source.rglob("*") if path.is_file()}

    report = json.loads(design.run("agent", "design-review").stdout)

    [call] = design.captures()
    directory = Path(call["screenshots"])
    assert directory.parts[-2:] == ("design-review", "screenshots")
    assert directory.is_relative_to(design.world.state) and not directory.is_relative_to(design.source)
    assert all(Path(row["directory"]).parent == directory for row in call["variants"])
    assert report["capture"]["directory"] == str(directory)
    assert f"Screenshots directory: `{directory}`" in design.provider.prompt.read_text()
    assert report["screenshots"] and all(entry["status"] == "reviewed" for entry in report["screenshots"])
    assert {str(path.relative_to(design.source)) for path in design.source.rglob("*") if path.is_file()} == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_capture_writing_to_its_own_location_fails_with_missing_variants(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode)
    result = design.run("agent", "design-review", ok=False, FAKE_CAPTURE_MODE="fixed")
    assert "wide-light, wide-dark, narrow-light, narrow-dark" in json.loads(result.stdout)["error"]["message"]
    assert design.launches() == 0


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize(("configured", "ui"), [(True, True), (True, False), (False, True)])
def test_implementation_prompt_includes_the_loop_only_for_configured_ui_briefs(
    tmp_path: Path, mode: str, configured: bool, ui: bool
) -> None:
    design = DesignWorld(tmp_path, mode=mode, config=CONFIG if configured else "")
    brief = design.reviewed_brief("screen change", ui=ui)
    before = {str(path.relative_to(design.source)) for path in design.source.rglob("*") if path.is_file()}

    prompt = design.run("agent", "implement", str(brief)).stdout

    assert ("## Design Review Loop" in prompt) == (configured and ui)
    if configured and ui:
        loop = prompt[prompt.index("## Design Review Loop") : prompt.index("## Findings And Bug Reports")]
        assert loop.index("design-review") < prompt.index("## Completion Rule") - prompt.index("## Design Review Loop")
        for phrase in (
            "`review` workbook entry",
            "`review-resolution` workbook entry",
            "`satisfied`",
            "`pattern` findings do not block",
            "still `incomplete`, record the limitation",
            "stop and ask the user",
            "Do not run the implementation quality gate",
        ):
            assert phrase in loop
    if mode == "stealth":
        after = {str(path.relative_to(design.source)) for path in design.source.rglob("*") if path.is_file()}
        assert after == before


def test_ad_hoc_objective_does_not_inherit_the_active_ui_brief_loop(design: DesignWorld) -> None:
    brief = design.reviewed_brief("ui change")
    assert "## Design Review Loop" in design.run("agent", "implement", str(brief)).stdout

    prompt = design.run("agent", "implement", "Fix the footer copyright year").stdout

    assert "Mode: ad hoc implementation" in prompt
    assert "## Design Review Loop" not in prompt
    assert "## Design Review Loop" in design.run("agent", "implement").stdout


@pytest.mark.parametrize(
    ("fields", "unreadable", "valid"),
    [
        ({}, ("wide-dark/home.png",), True),
        ({}, ("narrow-light/home.png",), False),
        ({"authority": "docs/DESIGN.md#Tokens"}, ("docs/DESIGN.md",), False),
        ({"authority": "docs/DESIGN.md#Tokens"}, ("docs/BEHAVIORS.md",), True),
    ],
)
def test_findings_never_rest_on_unreadable_evidence(
    tmp_path: Path, fields: dict[str, Any], unreadable: tuple[str, ...], valid: bool
) -> None:
    config, inventory = settings_config(tmp_path)
    report = design_report(findings=[finding(**fields)], unreadable=unreadable)
    if valid:
        assert validate_report(report, config, inventory) is report
    else:
        with pytest.raises(ReportViolations, match="unreadable"):
            validate_report(report, config, inventory)


def test_in_process_capture_fake_models_missing_command_and_empty_variants(tmp_path: Path) -> None:
    design = DesignWorld(tmp_path)
    runner = CliRunner()
    environment = {**design.world.env}
    fake = FakeCapture(installed=False)
    previous = Path.cwd()
    os.chdir(design.source)
    try:
        result = runner.invoke(cli, ["agent", "design-review"], obj=CliAdapters(capture=fake), env=environment)
        assert "capture command not found: capture-ui" in json.loads(result.stdout)["error"]["message"]
        fake = FakeCapture(empty={"wide-dark"})
        result = runner.invoke(cli, ["agent", "design-review"], obj=CliAdapters(capture=fake), env=environment)
        assert "variants have no images: wide-dark" in json.loads(result.stdout)["error"]["message"]
        assert fake.calls[0]["cwd"] == design.source
        fake = FakeCapture(returncode=2, lines=[f"line {number}" for number in range(25)])
        result = runner.invoke(cli, ["agent", "design-review"], obj=CliAdapters(capture=fake), env=environment)
        message = json.loads(result.stdout)["error"]["message"]
        assert "exited with status 2" in message and "line 24" in message and "line 4\n" not in message
        fake = FakeCapture(returncode=2, lines=["capture broke"], log_error="disk full")
        result = runner.invoke(cli, ["agent", "design-review"], obj=CliAdapters(capture=fake), env=environment)
        message = json.loads(result.stdout)["error"]["message"]
        assert "capture-ui --all exited with status 2" in message and "capture broke" in message
        assert "review transcript failed: disk full" in message
        fake = FakeCapture(log_error="disk full")
        result = runner.invoke(cli, ["agent", "design-review"], obj=CliAdapters(capture=fake), env=environment)
        assert "review transcript failed: disk full" in json.loads(result.stdout)["error"]["message"]
    finally:
        os.chdir(previous)
    assert design.launches() == 0


CLAUDE_REVIEW = '\n[review.claude]\nmodel = "test-claude"\neffort = "medium"\n'


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_claude_reviewer_uses_its_selection_and_is_granted_external_screenshots(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode, config=CONFIG + CLAUDE_REVIEW)
    design.provider.complete(design_report(), provider="claude")

    report = json.loads(design.run("agent", "review", "design", "--agent", "claude").stdout)

    args = design.provider.args.read_text().splitlines()
    directory = report["capture"]["directory"]
    granted = [args[index + 1] for index, value in enumerate(args) if value == "--add-dir"]
    assert report["reviewer"]["provider"] == "claude" and report["reviewer"]["model"] == "test-claude"
    assert args[args.index("--model") + 1] == "test-claude"
    assert args[args.index("--permission-mode") + 1] == "plan"
    assert (directory in granted) == (mode == "stealth")
    assert f"Screenshots directory: `{directory}`" in design.provider.prompt.read_text()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_architecture_prompt_applies_the_design_review_switch_in_both_storage_modes(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode)
    before = design.source_files()
    enabled = design.run("agent", "prompt", "architecture-review", "--flavor", "web-app").stdout
    assert "web-app-architecture v2" in enabled
    assert "item 20 recommends agent-flow's design review loop" in enabled

    design.config.write_text(design.config.read_text() + "\n[architecture_review]\ndesign_review = false\n")
    disabled = design.run("agent", "prompt", "architecture-review", "--flavor", "web-app").stdout

    assert "item 20, the design review recommendation, is disabled" in disabled
    assert "recommends agent-flow's design review loop" not in disabled
    assert design.source_files() == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_config_help_and_configure_prompt_document_both_tables(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode)
    tables = {entry["table"]: entry for entry in design.world.json("agent", "config", "help")["extension_points"]}
    review = tables["design_review"]
    assert set(review["fields"]) == {"capture", "docs", "themes", "viewports"}
    assert "AGENT_FLOW_SCREENSHOTS_DIR" in review["fields"]["capture"]
    assert "AGENT_FLOW_DESIGN_VARIANTS" in review["fields"]["capture"]
    assert "ui surface" in review["use"] and "component-scoped tables are rejected" in review["use"]
    assert set(tables["architecture_review"]["fields"]) == {"design_review"}
    assert "--no-design-review" in tables["architecture_review"]["use"]

    prompt = design.run("agent", "prompt", "configure").stdout
    assert "root `[design_review]` table" in prompt
    assert "`[architecture_review] design_review = false`" in prompt
    assert "AGENT_FLOW_CODEX_DESIGN_REVIEW" in prompt


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("link", ["design-review", "design-review/screenshots"])
def test_capture_refuses_symlinked_screenshot_storage_without_deleting_the_target(
    tmp_path: Path, mode: str, link: str
) -> None:
    design = DesignWorld(tmp_path / "world", mode=mode)
    design.run("agent", "design-review")
    [call] = design.captures()
    base = Path(call["screenshots"]).parent.parent
    shutil.rmtree(base / "design-review")
    design.record.unlink()
    launched = design.launches()
    outside = tmp_path / "outside"
    target = outside / "screenshots" if link == "design-review" else outside
    target.mkdir(parents=True)
    (target / "keep.txt").write_text("precious\n")
    (base / link).parent.mkdir(parents=True, exist_ok=True)
    (base / link).symlink_to(outside, target_is_directory=True)

    result = design.run("agent", "design-review", ok=False)

    assert "symbolic link" in json.loads(result.stdout)["error"]["message"]
    assert (target / "keep.txt").read_text() == "precious\n"
    assert design.captures() == [] and design.launches() == launched
