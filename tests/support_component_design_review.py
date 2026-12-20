"""Shared component design review setup for disposable test projects."""

from __future__ import annotations

from pathlib import Path

from support_design_review import DesignWorld, design_report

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

WEB_REPORT = design_report(["wide-light"], docs=["web/DESIGN.md"])


def monorepo(tmp_path: Path, config: str, mode: str = "embedded") -> DesignWorld:
    design = DesignWorld(tmp_path, mode=mode, config=config)
    for name in ("web", "admin", "lib"):
        (design.source / name).mkdir()
    (design.source / "web" / "DESIGN.md").write_text("# Web design\n\n## Tokens\n\nUse the spacing scale.\n")
    design.provider.complete(WEB_REPORT)
    return design
