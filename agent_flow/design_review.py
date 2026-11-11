"""Whole-UI design review: a repository capture hook, a theme-by-viewport variant matrix and a canned visual rubric.

The repository decides how screenshots are produced; agent-flow owns where they go, which variants must exist, the
inventory the reviewer must account for, and the report contract.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent_flow.config import load_config
from agent_flow.models import DesignReviewSettings, ProjectConfig, ProjectPaths, Viewport
from agent_flow.review_schema import (
    TEXT,
    TEXTS,
    ReportViolations,
    array_schema,
    enum_schema,
    object_schema,
    validate_report_schema,
)
from agent_flow.storage import check_write_paths, resolve_paths
from agent_flow.templates import render_template

ERROR_CODE = "design_review_failed"
LABEL = "design review report"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
CONTEXT_SUFFIXES = (".md", ".json")
MATERIAL_KINDS = ("defect", "missing state", "guidance conflict")
RUBRIC_AUTHORITY = "design rubric"
SCREENSHOTS_VARIABLE = "AGENT_FLOW_SCREENSHOTS_DIR"
VARIANTS_VARIABLE = "AGENT_FLOW_DESIGN_VARIANTS"


@dataclass(frozen=True)
class Variant:
    viewport: Viewport
    theme: str

    @property
    def id(self) -> str:
        return f"{self.viewport.id}-{self.theme}"

    def row(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "theme": self.theme,
            "viewport": self.viewport.id,
            "width": self.viewport.width,
            "height": self.viewport.height,
        }


@dataclass(frozen=True)
class Inventory:
    """Images found in each declared variant directory plus capture context files, in sorted order."""

    directory: Path
    images: dict[str, tuple[str, ...]]
    context: tuple[str, ...]

    def variant_of(self, path: str) -> str | None:
        return next((variant for variant, paths in self.images.items() if path in paths), None)

    @property
    def paths(self) -> tuple[str, ...]:
        return tuple(path for paths in self.images.values() for path in paths)


def variants(settings: DesignReviewSettings) -> list[Variant]:
    return [Variant(viewport, theme) for viewport in settings.viewports for theme in settings.themes]


@dataclass(frozen=True)
class Scope:
    """One design review: the root table, or one web-app component's table."""

    config: ProjectConfig
    component: str | None
    settings: DesignReviewSettings

    @property
    def paths(self) -> ProjectPaths:
        return self.config.paths

    @property
    def directory(self) -> Path:
        return screenshots_directory(self.paths, self.component)

    @property
    def label(self) -> str:
        return "root" if self.component is None else f"component {self.component}"


def _storage_base(paths: ProjectPaths) -> Path:
    if paths.mode == "stealth":
        assert paths.local_state is not None
        return paths.local_state
    return paths.current


def screenshots_directory(paths: ProjectPaths, component: str | None = None) -> Path:
    """Agent-flow's own directory per scope: the current workflow directory when embedded, machine-local state in
    stealth, with each component under its own directory."""
    base = _storage_base(paths) / "design-review"
    return (base if component is None else base / "components" / component) / "screenshots"


def _check_contained(paths: ProjectPaths, directory: Path) -> None:
    """Refuse a screenshots directory reached through a symbolic link, so cleanup never leaves its scope's storage."""
    base = _storage_base(paths)
    part = base / "design-review"
    for name in directory.relative_to(part).parts:
        if part.is_symlink():
            raise ValueError(f"design review screenshots directory must not be reached through a symbolic link: {part}")
        part = part / name
    if part.is_symlink():
        raise ValueError(f"design review screenshots directory must not be reached through a symbolic link: {part}")
    if not directory.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"design review screenshots directory resolves outside agent-flow storage: {directory}")


def design_review_config(root: Path) -> ProjectConfig:
    paths = resolve_paths(root)
    if not paths.config.is_file():
        raise ValueError(
            f"design-review requires an initialized agent-flow repository; missing configuration: {paths.config}"
        )
    return load_config(root)


def select_scope(config: ProjectConfig, component: str | None) -> Scope:
    """The root table by default, the only component table when there is no root table, or the named component."""
    tables = {identifier: value.design_review for identifier, value in config.components.items()}
    configured = [identifier for identifier, settings in tables.items() if settings is not None]
    choices = (["root"] if config.design_review is not None else []) + [f"--component {name}" for name in configured]
    available = f"; available: {', '.join(choices)}" if choices else ""
    if component is not None:
        settings = tables.get(component)
        if component not in tables:
            raise ValueError(f"design-review --component {component}: no such component{available}")
        if settings is None:
            raise ValueError(
                f"design-review --component {component}: the component has no design_review table{available}"
            )
        return Scope(config, component, settings)
    if config.design_review is not None:
        return Scope(config, None, config.design_review)
    if len(configured) == 1:
        return Scope(config, configured[0], tables[configured[0]])  # type: ignore[arg-type]
    if configured:
        raise ValueError(f"design-review needs --component when several components configure design_review{available}")
    raise ValueError(
        "design-review requires a [design_review] table, or a [components.<id>.design_review] table for a web-app "
        "component, with a capture command in agent-flow.config; see `agent-flow agent config help`"
    )


def _table_name(scope: Scope) -> str:
    return "design_review" if scope.component is None else f"components.{scope.component}.design_review"


def check_documents(scope: Scope) -> None:
    problems = []
    for document in scope.settings.docs:
        path = scope.paths.root / document
        if path.is_dir():
            problems.append(f"{document} is a directory")
        elif not path.is_file():
            problems.append(f"{document} does not exist")
    if problems:
        raise ValueError(f"{_table_name(scope)}.docs must name existing files: " + "; ".join(problems))


def take_inventory(scope: Scope) -> Inventory:
    directory = scope.directory
    images = {}
    for variant in variants(scope.settings):
        root = directory / variant.id
        found = root.rglob("*") if root.is_dir() else ()
        images[variant.id] = tuple(
            sorted(
                path.relative_to(directory).as_posix()
                for path in found
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
            )
        )
    context = tuple(
        sorted(
            path.relative_to(directory).as_posix()
            for path in (directory.rglob("*") if directory.is_dir() else ())
            if path.is_file() and path.suffix.lower() in CONTEXT_SUFFIXES
        )
    )
    return Inventory(directory, images, context)


def require_images(inventory: Inventory) -> None:
    missing = [variant for variant, paths in inventory.images.items() if not paths]
    if missing:
        raise ValueError(
            f"design review variants have no images: {', '.join(missing)}. The capture command must write each "
            f"variant's images to the directory named for it in {VARIANTS_VARIABLE}, under {inventory.directory}"
        )


def prepare_capture(scope: Scope) -> tuple[Path, dict[str, str]]:
    """Empty the scope's screenshots directory, create each variant directory and describe them to the capture command."""
    directory = scope.directory
    check_write_paths(scope.paths, directory)
    _check_contained(scope.paths, directory)
    if directory.exists():
        shutil.rmtree(directory)
    rows = []
    for variant in variants(scope.settings):
        (directory / variant.id).mkdir(parents=True)
        rows.append({**variant.row(), "directory": str(directory / variant.id)})
    return directory, {SCREENSHOTS_VARIABLE: str(directory), VARIANTS_VARIABLE: json.dumps(rows)}


def render_prompt(scope: Scope) -> str:
    inventory = take_inventory(scope)
    component = scope.config.components[scope.component] if scope.component is not None else None
    return render_template(
        "prompts/design-review.md.j2",
        {
            "root": scope.paths.root,
            "component": None if component is None else {"id": scope.component, "path": component.path},
            "directory": inventory.directory,
            "docs": scope.settings.docs,
            "variants": [
                {**variant.row(), "images": inventory.images[variant.id]} for variant in variants(scope.settings)
            ],
            "context": inventory.context,
            "rubric": RUBRIC_AUTHORITY,
        },
    )


REPORT_SCHEMA = object_schema(
    schema_version={"type": "integer", "enum": [1]},
    status=enum_schema("satisfied", "needs work", "incomplete"),
    summary=TEXT,
    documents=array_schema(object_schema(path=TEXT, status=enum_schema("read", "unreadable"))),
    screenshots=array_schema(
        object_schema(path=TEXT, variant=TEXT, status=enum_schema("reviewed", "unreadable"), notes=TEXT)
    ),
    findings=array_schema(
        object_schema(
            id=TEXT,
            kind=enum_schema("defect", "missing state", "guidance conflict", "pattern"),
            impact=enum_schema("high", "medium", "low"),
            title=TEXT,
            variants=TEXTS,
            screenshots=TEXTS,
            screen=TEXT,
            evidence=TEXT,
            authority=TEXT,
            correction=TEXT,
        )
    ),
    limitations=TEXTS,
)


SECTION_SEPARATORS = "#:>§,;( \t`"


def authority_document(authority: str, docs: tuple[str, ...]) -> str | None:
    """Return the configured document an authority cites, when it names that exact path followed by a section."""
    text = authority.strip().lstrip("`")
    for path in docs:
        rest = text[len(path) :]
        if (
            text.startswith(path)
            and rest[:1] in tuple(SECTION_SEPARATORS)
            and rest.strip(SECTION_SEPARATORS + "-–—'\")")
        ):
            return path
    return None


def document_authority(authority: str, docs: tuple[str, ...]) -> bool:
    """A configured document path followed by the section it refers to."""
    return authority_document(authority, docs) is not None


def validate_report(report: Any, scope: Scope, inventory: Inventory) -> dict[str, Any]:
    validate_report_schema(report, REPORT_SCHEMA, label=LABEL)
    docs = scope.settings.docs
    declared = set(inventory.images)
    violations: list[str] = []
    documents = [entry["path"] for entry in report["documents"]]
    if sorted(documents) != sorted(docs):
        violations.append(f"documents must list each configured document exactly once: expected {list(docs)}")
    reported = [entry["path"] for entry in report["screenshots"]]
    missing = [path for path in inventory.paths if path not in reported]
    invented = sorted({path for path in reported if inventory.variant_of(path) is None})
    repeated = sorted({path for path in reported if reported.count(path) > 1})
    if missing or invented or repeated:
        violations.append(
            "screenshots must list each inventoried image exactly once"
            f" (missing: {', '.join(missing) or 'none'}; not inventoried: {', '.join(invented) or 'none'};"
            f" repeated: {', '.join(repeated) or 'none'})"
        )
    for entry in report["screenshots"]:
        variant = inventory.variant_of(entry["path"])
        if variant is not None and entry["variant"] != variant:
            violations.append(f"screenshot {entry['path']!r} belongs to variant {variant!r}, not {entry['variant']!r}")
        if not entry["notes"].strip():
            violations.append(f"screenshot {entry['path']!r} requires notes on what it shows or why it is unreadable")
    _validate_findings(report["findings"], docs, declared, inventory, violations)
    _validate_readable_evidence(report, docs, violations)
    material = any(finding["kind"] in MATERIAL_KINDS for finding in report["findings"])
    unreadable = any(entry["status"] == "unreadable" for entry in report["documents"])
    expected = "needs work" if material else "incomplete" if unreadable else "satisfied"
    if report["status"] != expected:
        violations.append(f"status is {report['status']!r} but its findings and coverage require {expected!r}")
    if not report["summary"].strip():
        violations.append("summary must not be empty")
    if violations:
        raise ReportViolations(LABEL, violations)
    return report


def _validate_findings(
    findings: list[dict[str, Any]],
    docs: tuple[str, ...],
    declared: set[str],
    inventory: Inventory,
    violations: list[str],
) -> None:
    identifiers = [finding["id"] for finding in findings]
    if len(set(identifiers)) != len(identifiers) or any(not value.strip() for value in identifiers):
        violations.append(f"findings require unique nonempty IDs: {identifiers}")
    for finding in findings:
        label = f"finding {finding['id']!r}"
        unknown_variants = [variant for variant in finding["variants"] if variant not in declared]
        unknown_images = [path for path in finding["screenshots"] if inventory.variant_of(path) is None]
        if unknown_variants:
            violations.append(f"{label} cites undeclared variants: {', '.join(unknown_variants)}")
        if unknown_images:
            violations.append(f"{label} cites images outside the inventory: {', '.join(unknown_images)}")
        if any(not finding[field].strip() for field in ("title", "evidence", "correction")):
            violations.append(f"{label} requires a title, evidence and a correction")
        _validate_evidence(finding, label, docs, inventory, violations)


def _validate_readable_evidence(report: dict[str, Any], docs: tuple[str, ...], violations: list[str]) -> None:
    """An unreadable image is itself a defect to fix; otherwise no finding rests on unreadable evidence."""
    images = {entry["path"] for entry in report["screenshots"] if entry["status"] == "unreadable"}
    documents = {entry["path"] for entry in report["documents"] if entry["status"] == "unreadable"}
    defects = {path for finding in report["findings"] if finding["kind"] == "defect" for path in finding["screenshots"]}
    for path in sorted(images - defects):
        violations.append(f"unreadable screenshot {path!r} must be reported as a defect finding citing it")
    for finding in report["findings"]:
        cited = [path for path in finding["screenshots"] if path in images and finding["kind"] != "defect"]
        document = authority_document(finding["authority"], docs)
        if document in documents:
            cited.append(document)
        if cited:
            violations.append(f"finding {finding['id']!r} relies on evidence reported unreadable: {', '.join(cited)}")


def _validate_evidence(
    finding: dict[str, Any], label: str, docs: tuple[str, ...], inventory: Inventory, violations: list[str]
) -> None:
    """Each finding kind has its own evidence rule; no capture manifest exists to infer missing states from."""
    from_document = document_authority(finding["authority"], docs)
    if finding["authority"].strip() != RUBRIC_AUTHORITY and not from_document:
        violations.append(
            f"{label} authority must be {RUBRIC_AUTHORITY!r} or a configured document path with its section"
        )
    kind = finding["kind"]
    if kind in {"defect", "pattern"} and not finding["screenshots"]:
        violations.append(f"{label}: a {kind} must cite the inventoried screenshots showing it")
    if kind == "guidance conflict" and not from_document:
        violations.append(f"{label}: a guidance conflict needs a configured document section as its authority")
    if kind == "missing state":
        present = {inventory.variant_of(path) for path in finding["screenshots"]}
        counterpart = (
            bool(finding["screenshots"]) and bool(finding["variants"]) and not present.intersection(finding["variants"])
        )
        if not counterpart and not from_document:
            violations.append(
                f"{label}: a missing state must cite the images where the state exists and list the variants "
                "lacking it, or cite a configured document section requiring it"
            )


def capture_summary(scope: Scope, ran: bool) -> dict[str, Any]:
    return {"ran": ran, "directory": str(scope.directory), "command": list(scope.settings.capture)}


def variant_summary(scope: Scope, inventory: Inventory) -> list[dict[str, Any]]:
    return [{**variant.row(), "image_count": len(inventory.images[variant.id])} for variant in variants(scope.settings)]


def human_report(report: dict[str, Any]) -> str:
    capture = report["capture"]
    scope = "root" if report["component"] is None else f"component {report['component']}"
    lines = [
        f"Design review ({scope}): {report['status']}",
        report["summary"],
        (
            f"Capture: ran {' '.join(capture['command'])}"
            if capture["ran"]
            else "Capture: not run; reviewed the screenshots left by the last capture"
        )
        + f" ({capture['directory']})",
        "Variants: "
        + ", ".join(
            f"{variant['id']} {variant['width']}x{variant['height']}: {variant['image_count']} images"
            for variant in report["variants"]
        ),
    ]
    if report["findings"]:
        lines.extend(["", "Findings:"])
    for finding in report["findings"]:
        scope = f"; {', '.join(finding['variants'])}" if finding["variants"] else ""
        lines.append(f"- [{finding['impact']}] {finding['id']}: {finding['title']} ({finding['kind']}{scope})")
        if finding["screen"].strip():
            lines.append(f"  Screen: {finding['screen']}")
        evidence = f" ({', '.join(finding['screenshots'])})" if finding["screenshots"] else ""
        lines.append(f"  Evidence: {finding['evidence']}{evidence}")
        lines.append(f"  Authority: {finding['authority']}")
        lines.append(f"  Correction: {finding['correction']}")
    unreadable = [
        f"{entry['path']}: {entry.get('notes', 'unreadable')}"
        for entry in [*report["documents"], *report["screenshots"]]
        if entry["status"] == "unreadable"
    ]
    if unreadable:
        lines.extend(["", "Unreadable:", *(f"- {value}" for value in unreadable)])
    if report["limitations"]:
        lines.extend(["", "Limitations:", *(f"- {value}" for value in report["limitations"])])
    return "\n".join(lines)
