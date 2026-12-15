"""Whole-UI design review through the installed CLI in disposable projects, with fake capture and provider processes."""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from fakes import FakeCapture, StructuredReviewProvider, WorkflowWorkspace

from agent_flow.cli import CliAdapters, cli
from agent_flow.config import ConfigError, config_from_data
from agent_flow.design_review import Inventory, Lens, validate_report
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
    references: list[dict[str, Any]] | None = None,
    families: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """One lens report as a provider returns it; `families` makes it an alignment report."""
    findings = findings or []
    references = references or []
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
        blocked = any(entry["status"] == "unreadable" for entry in documents) or any(
            entry["status"] == "inaccessible" for entry in references
        )
        status = "needs work" if material else "incomplete" if blocked else "satisfied"
    report = {
        "status": status,
        "summary": "The captured screens are consistent across variants.",
        "documents": documents,
        "screenshots": screenshots,
        "references": references,
        "findings": findings,
        "limitations": ["Keyboard focus cannot be judged from still images."],
    }
    if families is not None:
        report["families"] = families
    return report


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
    assert args[args.index("--model") + 1] == "gpt-6.2-sol"
    assert 'model_reasoning_effort="high"' in args
    assert args[args.index("--sandbox") + 1] == "read-only"
    if command[0] == "agent":
        report = json.loads(result.stdout)
        assert report["schema_version"] == 2 and report["status"] == "satisfied" and report["component"] is None
        assert report["reviews"]["alignment"] is None and report["reviews"]["taste"]["status"] == "satisfied"
        assert report["capture"] == {"ran": True, "directory": str(directory), "command": ["capture-ui", "--all"]}
        assert [(row["id"], row["width"], row["height"], row["image_count"]) for row in report["variants"]] == [
            ("wide-light", 1280, 720, 2),
            ("wide-dark", 1280, 720, 2),
            ("narrow-light", 360, 640, 2),
            ("narrow-dark", 360, 640, 2),
        ]
        reviewer = report["reviews"]["taste"]["reviewer"]
        assert reviewer["provider"] == "codex" and reviewer["repair"] is None
    else:
        assert result.stdout.startswith("Design review (root): satisfied")
        assert "Taste lens: satisfied" in result.stdout
        assert "Alignment lens: not configured; only the taste lens ran" in result.stdout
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
    assert all("stale" not in entry["path"] for entry in second["reviews"]["taste"]["screenshots"])

    reviewed = json.loads(design.run("agent", "design-review", "--no-capture").stdout)
    assert len(design.captures()) == 2
    assert reviewed["capture"]["ran"] is False
    assert [row["image_count"] for row in reviewed["variants"]] == [2, 2, 2, 2]


@pytest.mark.parametrize(
    ("command", "environment", "config", "message"),
    [
        (("design-review",), {"FAKE_CAPTURE_MODE": "fail"}, CONFIG, "exited with status 3"),
        (
            ("agent", "design-review"),
            {},
            CONFIG.replace('"capture-ui"', '"missing-capture"'),
            "capture command not found: missing-capture",
        ),
        (
            ("agent", "design-review"),
            {"FAKE_CAPTURE_SKIP": "narrow-dark"},
            CONFIG,
            "variants have no images: narrow-dark",
        ),
        (
            ("design-review",),
            {},
            CONFIG.replace("docs/BEHAVIORS.md", "docs/MISSING.md"),
            "docs/MISSING.md does not exist",
        ),
        (
            ("agent", "design-review"),
            {},
            CONFIG.replace("docs/BEHAVIORS.md", "docs/folder.md"),
            "docs/folder.md is a directory",
        ),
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
    rules = """
[documentation]
"docs/DESIGN.md"={role="standard",label="design"}
"docs/BEHAVIORS.md"={role="reference",label="behavior"}
"outside.md"={role="standard",label="design"}
"""
    design = DesignWorld(tmp_path, mode=mode, config=CONFIG + rules)
    before = design.source_files()
    empty = design.run("agent", "prompt", "design-review").stdout
    assert design.captures() == []
    assert "Cross-variant comparison" in empty and "`docs/DESIGN.md`" in empty
    assert '"label": "design"' in empty and '"label": "behavior"' in empty
    assert "outside.md" not in empty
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
        ([finding()], ("narrow-light/home.png",), "needs work"),
        ([finding(screenshots=["wide-dark/home.png"], variants=["wide-dark"])], ("wide-dark/home.png",), "needs work"),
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
    assert report["status"] == expected and report["reviews"]["taste"]["reviewer"]["repair"] is None


def test_design_review_reports_the_violation_and_accepts_a_corrected_report(design: DesignWorld) -> None:
    broken = design_report()
    missing = broken["screenshots"].pop()["path"]
    design.provider.complete(broken, design_report())

    result = design.run("agent", "design-review")

    assert design.launches() == 2
    assert len(design.captures()) == 1
    assert f"missing: {missing}" in design.provider.prompt.read_text()
    report = json.loads(result.stdout)
    assert report["status"] == "satisfied"
    review = report["reviews"]["taste"]
    assert any(image["path"] == missing for image in review["screenshots"])
    assert f"missing: {missing}" in review["reviewer"]["repair"]["violations"][0]


def test_design_review_refuses_a_report_that_remains_invalid_after_one_repair(design: DesignWorld) -> None:
    broken = design_report()
    missing = broken["screenshots"].pop()["path"]
    design.provider.complete(broken, broken)

    result = design.run("agent", "design-review", ok=False)

    assert result.returncode == 1
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "design_review_failed"
    assert "report repair failed" in error["message"]
    assert f"missing: {missing}" in error["message"]
    assert design.launches() == 2
    assert len(design.captures()) == 1


def settings_config(tmp_path: Path) -> tuple[Lens, Inventory]:
    by_variant = {variant: tuple(path for owner, path in images() if owner == variant) for variant in VARIANTS}
    return Lens("taste", tuple(DOCS)), Inventory(tmp_path, by_variant, ())


@pytest.mark.parametrize(
    ("invalidate", "message"),
    [
        pytest.param(
            lambda report: report["screenshots"].pop(),
            "missing: narrow-dark/nested/detail.webp",
            id="missing-screenshot",
        ),
        pytest.param(
            lambda report: report["screenshots"].append(
                {**report["screenshots"][0], "path": "wide-light/invented.png"}
            ),
            "not inventoried: wide-light/invented.png",
            id="invented-screenshot",
        ),
        pytest.param(
            lambda report: report["screenshots"][0].update(variant="narrow-dark"),
            "screenshot 'wide-light/home.png' belongs to variant 'wide-light'",
            id="wrong-variant",
        ),
        pytest.param(
            lambda report: report["findings"].append(finding(screenshots=["wide-light/unknown.png"])),
            "finding 'D1' cites images outside the inventory: wide-light/unknown.png",
            id="unknown-evidence-image",
        ),
        pytest.param(
            lambda report: report["findings"].append(finding(variants=["tablet-light"])),
            "finding 'D1' cites undeclared variants: tablet-light",
            id="unknown-evidence-variant",
        ),
        pytest.param(
            lambda report: report["documents"].pop(),
            "documents must list each configured document exactly once",
            id="missing-document",
        ),
        pytest.param(
            lambda report: report["screenshots"].append(dict(report["screenshots"][0])),
            "repeated: wide-light/home.png",
            id="repeated-screenshot",
        ),
        pytest.param(
            lambda report: report["documents"].append(dict(report["documents"][0])),
            "documents must list each configured document exactly once",
            id="repeated-document",
        ),
        pytest.param(
            lambda report: report.update(status="needs work"),
            "status is 'needs work' but its findings and coverage require 'satisfied'",
            id="unsupported-status",
        ),
        pytest.param(
            lambda report: report["screenshots"][0].update(status="unreadable"),
            "unreadable screenshot 'wide-light/home.png' must be reported as a defect",
            id="unreported-unreadable-screenshot",
        ),
    ],
)
def test_report_validation_locates_contract_violations(
    tmp_path: Path, invalidate: Callable[[dict[str, Any]], object], message: str
) -> None:
    lens, inventory = settings_config(tmp_path)
    report = design_report()
    invalidate(report)

    with pytest.raises(ReportViolations) as error:
        validate_report(report, lens, inventory)

    assert message in str(error.value)


@pytest.mark.parametrize(
    ("kind", "fields", "violation"),
    [
        ("missing state", {"variants": ["narrow-light", "narrow-dark"], "screenshots": ["wide-light/home.png"]}, None),
        ("missing state", {"variants": [], "screenshots": [], "authority": "docs/BEHAVIORS.md#Empty states"}, None),
        ("missing state", {"variants": [], "screenshots": []}, "a missing state must cite the images"),
        (
            "missing state",
            {"variants": ["wide-light"], "screenshots": ["wide-light/home.png"]},
            "a missing state must cite the images",
        ),
        ("guidance conflict", {"authority": "docs/DESIGN.md#Tokens"}, None),
        ("guidance conflict", {"authority": "docs/DESIGN.md#Tokens", "screenshots": [], "variants": []}, None),
        (
            "guidance conflict",
            {"authority": "design rubric"},
            "a guidance conflict needs a configured document section",
        ),
        ("guidance conflict", {"authority": "docs/OTHER.md#Tokens"}, "authority must be"),
        ("guidance conflict", {"authority": "docs/DESIGN.md"}, "authority must be"),
        ("guidance conflict", {"authority": "docs/DESIGN.md-forged#Tokens"}, "authority must be"),
        ("guidance conflict", {"authority": "docs/DESIGN.mdx#Tokens"}, "authority must be"),
        ("guidance conflict", {"authority": "docs/DESIGN.md Tokens"}, None),
        ("defect", {"screenshots": []}, "a defect must cite the inventoried screenshots"),
        ("pattern", {"screenshots": []}, "a pattern must cite the inventoried screenshots"),
        ("defect", {"authority": "the team wiki"}, "authority must be"),
    ],
)
def test_finding_evidence_rules(tmp_path: Path, kind: str, fields: dict[str, Any], violation: str | None) -> None:
    config, inventory = settings_config(tmp_path)
    report = design_report(findings=[finding(kind, **fields)])
    if violation is None:
        assert validate_report(report, config, inventory) is report
    else:
        with pytest.raises(ReportViolations, match=violation):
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


def test_non_boolean_architecture_switch_is_rejected(tmp_path: Path) -> None:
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
        (None, ("gpt-6.2-sol", "high", None)),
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


def test_verbose_streams_and_output_saves_capture_then_lens_transcripts(design: DesignWorld, tmp_path: Path) -> None:
    log = tmp_path / "logs" / "design.log"
    result = design.run("agent", "design-review", "--verbose", "-o", str(log))
    report = json.loads(result.stdout)
    assert report["status"] == "satisfied"
    assert result.stderr.index("capture line 0") < result.stderr.index("PRIVATE EXPLORATION")
    provider_lines = [
        line for line in result.stderr.splitlines() if "PRIVATE EXPLORATION" in line or "diagnostic" in line
    ]
    assert provider_lines and all(line.startswith("[taste] ") for line in provider_lines)
    assert "capture line 29" in log.read_text() and "thread.started" not in log.read_text()
    transcript = (tmp_path / "logs" / "design.taste.log").read_text()
    assert "thread.started" in transcript and "[taste]" not in transcript
    assert not (tmp_path / "logs" / "design.alignment.log").exists()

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
    screenshots = report["reviews"]["taste"]["screenshots"]
    assert screenshots and all(entry["status"] == "reviewed" for entry in screenshots)
    assert {str(path.relative_to(design.source)) for path in design.source.rglob("*") if path.is_file()} == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_capture_writing_to_its_own_location_fails_with_missing_variants(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode)
    result = design.run("agent", "design-review", ok=False, FAKE_CAPTURE_MODE="fixed")
    assert "wide-light, wide-dark, narrow-light, narrow-dark" in json.loads(result.stdout)["error"]["message"]
    assert design.launches() == 0


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_implementation_prompt_has_no_design_review_step(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode)
    brief = design.reviewed_brief("screen change")

    prompt = design.run("agent", "implement", str(brief)).stdout

    assert "## Completion Rule" in prompt
    assert "Design Review" not in prompt and "design-review" not in prompt


@pytest.mark.parametrize(
    ("fields", "unreadable", "valid"),
    [
        ({}, ("narrow-light/home.png",), True),
        ({}, ("wide-dark/home.png",), False),
        ({"kind": "pattern"}, ("narrow-light/home.png",), False),
        ({"authority": "docs/DESIGN.md#Tokens"}, ("docs/DESIGN.md",), False),
        ({"authority": "docs/DESIGN.md#Tokens"}, ("docs/BEHAVIORS.md",), True),
    ],
)
def test_findings_never_rest_on_unreadable_evidence(
    tmp_path: Path, fields: dict[str, Any], unreadable: tuple[str, ...], valid: bool
) -> None:
    config, inventory = settings_config(tmp_path)
    report = design_report(findings=[finding(**fields)], unreadable=unreadable, status="needs work")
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
    reviewer = report["reviews"]["taste"]["reviewer"]
    assert reviewer["provider"] == "claude" and reviewer["model"] == "test-claude"
    assert args[args.index("--model") + 1] == "test-claude"
    assert args[args.index("--permission-mode") + 1] == "plan"
    assert (directory in granted) == (mode == "stealth")
    assert f"Screenshots directory: `{directory}`" in design.provider.prompt.read_text()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_architecture_prompt_applies_the_design_review_switch_in_both_storage_modes(tmp_path: Path, mode: str) -> None:
    design = DesignWorld(tmp_path, mode=mode)
    before = design.source_files()
    enabled = design.run("agent", "prompt", "architecture-review", "--flavor", "web-app").stdout
    assert "web-app-architecture v3" in enabled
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
    assert set(review["fields"]) == {"capture", "docs", "themes", "viewports", "taste", "alignment"}
    assert "alignment lens" in review["use"] and "inaccessible" in review["fields"]["alignment"]
    assert "AGENT_FLOW_SCREENSHOTS_DIR" in review["fields"]["capture"]
    assert "AGENT_FLOW_DESIGN_VARIANTS" in review["fields"]["capture"]
    assert "not part of the implementation workflow" in review["use"]
    assert "components.<id>.design_review" in review["use"] and "--component" in review["use"]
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
