"""Shared design review setup for disposable test projects."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from fakes import LocalProject, StructuredReviewProvider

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
        self.world = LocalProject(tmp_path)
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
