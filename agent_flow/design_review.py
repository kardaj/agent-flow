"""Whole-UI design review: a repository capture hook, a theme-by-viewport variant matrix and two canned lenses.

The repository decides how screenshots are produced; agent-flow owns where they go, which variants must exist, the
inventory each reviewer must account for, and the report contract. The taste lens judges the UI against the canned
design rubric; the alignment lens, enabled by design-system documents, compares it with the design system those
documents describe and link. Both lenses review the same frozen inventory, and the aggregate is satisfied only when
both are.
"""

from __future__ import annotations

import hashlib
import json
import re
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
SCHEMA_VERSION = 2
TASTE = "taste"
ALIGNMENT = "alignment"
LENSES = (TASTE, ALIGNMENT)
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
CONTEXT_SUFFIXES = (".md", ".json")
MATERIAL_KINDS = ("defect", "missing state", "guidance conflict")
RUBRIC_AUTHORITY = "design rubric"
VERDICTS = ("aligned", "drift", "unreferenced", "unassessed")
SCREENSHOTS_VARIABLE = "AGENT_FLOW_SCREENSHOTS_DIR"
VARIANTS_VARIABLE = "AGENT_FLOW_DESIGN_VARIANTS"
_URL = r"https?://(?:[^\s<>()]|\([^\s<>()]*\))+"
EXACT_LINKS = (re.compile(r"\]\(\s*<?(" + _URL + r")>?"), re.compile(r"<(https?://[^\s<>]+)>"))
BARE_LINK = re.compile(r"https?://(?:[^\s<>()\[\]\"'`]|\([^\s<>()\[\]\"'`]*\))+")
BARE_TRAILING = ".,;:!?*_~"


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


@dataclass(frozen=True)
class Lens:
    """One reviewer's view of a scope: its documents and the external links they contain."""

    name: str
    docs: tuple[str, ...]
    links: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return f"design review {self.name} lens report"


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

    @property
    def table(self) -> str:
        return "design_review" if self.component is None else f"components.{self.component}.design_review"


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
    if paths.workspace_id:
        raise ValueError(
            "design-review is repository-scoped; enter a member and select --mode embedded or --mode stealth"
        )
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


def require_lens(scope: Scope, lens: str) -> None:
    if lens not in scope.settings.lenses:
        raise ValueError(
            f"the {lens} lens needs a [{scope.table}.{lens}] table with docs describing the design system "
            f"({scope.label})"
        )


def check_documents(scope: Scope) -> None:
    settings = scope.settings
    buckets = (
        ("docs", settings.docs),
        ("taste.docs", settings.taste_docs),
        ("alignment.docs", settings.alignment_docs),
    )
    for key, documents in buckets:
        problems = []
        for document in documents:
            path = scope.paths.root / document
            if path.is_dir():
                problems.append(f"{document} is a directory")
            elif not path.is_file():
                problems.append(f"{document} does not exist")
        if problems:
            raise ValueError(f"{scope.table}.{key} must name existing files: " + "; ".join(problems))


def document_links(root: Path, documents: tuple[str, ...]) -> tuple[str, ...]:
    """Every distinct http(s) link written in the documents, in order of appearance.

    Markdown link destinations and `<...>` autolinks are taken exactly; a bare URL drops trailing punctuation, as
    GitHub's autolink extension does, so prose and emphasis around it are not part of the link.
    """
    links: dict[str, None] = {}
    for document in documents:
        path = root / document
        text = path.read_text(errors="replace") if path.is_file() else ""
        found = [
            (match.start(1), match.end(1), match.group(1))
            for pattern in EXACT_LINKS
            for match in pattern.finditer(text)
        ]
        for match in BARE_LINK.finditer(text):
            if not any(start <= match.start() < end for start, end, _ in found):
                found.append((match.start(), match.end(), match.group().rstrip(BARE_TRAILING)))
        for _, _, url in sorted(found):
            links.setdefault(url, None)
    return tuple(links)


def lens(scope: Scope, name: str) -> Lens:
    docs = scope.settings.lens_docs(name)
    return Lens(name, docs, document_links(scope.paths.root, docs))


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


def fingerprint(inventory: Inventory) -> dict[str, str]:
    """A digest of every inventoried image and context file, so both lenses provably judged the same files."""
    digests = {}
    for path in (*inventory.paths, *inventory.context):
        file = inventory.directory / path
        digests[path] = hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else "missing"
    return digests


def require_unchanged(scope: Scope, before: dict[str, str]) -> None:
    """Fail when any image or context file was changed, added or removed since `before` was taken."""
    after = fingerprint(take_inventory(scope))
    changed = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
    if changed:
        raise ValueError(
            "design review inventory changed while the reviewers ran, so the lenses may have judged different "
            f"files: {', '.join(changed)}"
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


def render_prompt(scope: Scope, name: str = TASTE, inventory: Inventory | None = None) -> str:
    """Render one lens's prompt for `inventory`, or for the scope's current screenshots when none is given."""
    require_lens(scope, name)
    inventory = inventory if inventory is not None else take_inventory(scope)
    from agent_flow.documentation import authorities

    view = lens(scope, name)
    component = scope.config.components[scope.component] if scope.component is not None else None
    return render_template(
        "prompts/design-review.md.j2",
        {
            "lens": name,
            "root": scope.paths.root,
            "component": None if component is None else {"id": scope.component, "path": component.path},
            "directory": inventory.directory,
            "docs": view.docs,
            "mapped_docs": [
                {key: row[key] for key in ("path", "scope", "role", "label")}
                for row in authorities(scope.config)
                if row["path"] in view.docs and row["scope"] in {"repository", f"component:{scope.component}"}
            ],
            "links": view.links,
            "variants": [
                {**variant.row(), "images": inventory.images[variant.id]} for variant in variants(scope.settings)
            ],
            "context": inventory.context,
            "rubric": RUBRIC_AUTHORITY,
        },
    )


FINDING_SCHEMA = object_schema(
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
REFERENCE_SCHEMA = object_schema(url=TEXT, status=enum_schema("opened", "inaccessible"), notes=TEXT)
FAMILY_SCHEMA = object_schema(family=TEXT, verdict=enum_schema(*VERDICTS), screenshots=TEXTS, sources=TEXTS, notes=TEXT)


def report_schema(name: str) -> dict[str, Any]:
    """The report one lens returns; the wrapper adds scope, capture, variant and reviewer metadata."""
    fields: dict[str, Any] = {
        "status": enum_schema("satisfied", "needs work", "incomplete"),
        "summary": TEXT,
        "documents": array_schema(object_schema(path=TEXT, status=enum_schema("read", "unreadable"))),
        "screenshots": array_schema(
            object_schema(path=TEXT, variant=TEXT, status=enum_schema("reviewed", "unreadable"), notes=TEXT)
        ),
        "references": array_schema(REFERENCE_SCHEMA),
        "findings": array_schema(FINDING_SCHEMA),
        "limitations": TEXTS,
    }
    if name == ALIGNMENT:
        fields["families"] = array_schema(FAMILY_SCHEMA)
    return object_schema(**fields)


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


@dataclass(frozen=True)
class _Evidence:
    """What a lens report says it could and could not read."""

    lens: Lens
    inventory: Inventory
    opened: frozenset[str]
    inaccessible: frozenset[str]
    unreadable_documents: frozenset[str]

    def source(self, value: str) -> str | None:
        """Classify a cited authority or family source: rubric, document, reference, inaccessible, or invalid."""
        text = value.strip()
        if self.lens.name == TASTE and text == RUBRIC_AUTHORITY:
            return "rubric"
        if document_authority(value, self.lens.docs):
            return "document"
        if text in self.opened:
            return "reference"
        if text in self.inaccessible:
            return "inaccessible"
        return None


def validate_report(report: Any, lens: Lens, inventory: Inventory) -> dict[str, Any]:
    validate_report_schema(report, report_schema(lens.name), label=lens.label)
    docs = lens.docs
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
    evidence = _Evidence(
        lens,
        inventory,
        frozenset(entry["url"] for entry in report["references"] if entry["status"] == "opened"),
        frozenset(entry["url"] for entry in report["references"] if entry["status"] == "inaccessible"),
        frozenset(entry["path"] for entry in report["documents"] if entry["status"] == "unreadable"),
    )
    _validate_references(report["references"], lens, violations)
    _validate_findings(report["findings"], evidence, violations)
    _validate_readable_evidence(report, evidence, violations)
    if lens.name == ALIGNMENT:
        _validate_families(report["families"], report["findings"], evidence, violations)
    expected = lens_status(report)
    if report["status"] != expected:
        violations.append(f"status is {report['status']!r} but its findings and coverage require {expected!r}")
    if not report["summary"].strip():
        violations.append("summary must not be empty")
    if violations:
        raise ReportViolations(lens.label, violations)
    return report


def lens_status(report: dict[str, Any]) -> str:
    """Material findings first, then anything the reviewer could not read or open."""
    if any(finding["kind"] in MATERIAL_KINDS for finding in report["findings"]):
        return "needs work"
    unreadable = any(entry["status"] == "unreadable" for entry in report["documents"])
    inaccessible = any(entry["status"] == "inaccessible" for entry in report["references"])
    return "incomplete" if unreadable or inaccessible else "satisfied"


def aggregate_status(statuses: list[str]) -> str:
    if "needs work" in statuses:
        return "needs work"
    return "incomplete" if "incomplete" in statuses else "satisfied"


def _validate_references(references: list[dict[str, Any]], lens: Lens, violations: list[str]) -> None:
    urls = [entry["url"] for entry in references]
    repeated = sorted({url for url in urls if urls.count(url) > 1})
    if repeated:
        violations.append(f"references must list each external source once: repeated {', '.join(repeated)}")
    for entry in references:
        if entry["url"] not in lens.links:
            violations.append(
                f"reference {entry['url']!r} is not a link in this lens's configured documents; cite a source exactly "
                "as a configured document links it"
            )
        if not entry["notes"].strip():
            violations.append(f"reference {entry['url']!r} requires notes on what it showed or why it could not open")


def _validate_findings(findings: list[dict[str, Any]], evidence: _Evidence, violations: list[str]) -> None:
    identifiers = [finding["id"] for finding in findings]
    if len(set(identifiers)) != len(identifiers) or any(not value.strip() for value in identifiers):
        violations.append(f"findings require unique nonempty IDs: {identifiers}")
    declared = set(evidence.inventory.images)
    for finding in findings:
        label = f"finding {finding['id']!r}"
        unknown_variants = [variant for variant in finding["variants"] if variant not in declared]
        unknown_images = [path for path in finding["screenshots"] if evidence.inventory.variant_of(path) is None]
        if unknown_variants:
            violations.append(f"{label} cites undeclared variants: {', '.join(unknown_variants)}")
        if unknown_images:
            violations.append(f"{label} cites images outside the inventory: {', '.join(unknown_images)}")
        if any(not finding[field].strip() for field in ("title", "evidence", "correction")):
            violations.append(f"{label} requires a title, evidence and a correction")
        _validate_evidence(finding, label, evidence, violations)


def _validate_readable_evidence(report: dict[str, Any], evidence: _Evidence, violations: list[str]) -> None:
    """An unreadable image is itself a defect to fix; otherwise no finding rests on unreadable or inaccessible
    evidence."""
    images = {entry["path"] for entry in report["screenshots"] if entry["status"] == "unreadable"}
    defects = {path for finding in report["findings"] if finding["kind"] == "defect" for path in finding["screenshots"]}
    for path in sorted(images - defects):
        violations.append(f"unreadable screenshot {path!r} must be reported as a defect finding citing it")
    for finding in report["findings"]:
        cited = [path for path in finding["screenshots"] if path in images and finding["kind"] != "defect"]
        document = authority_document(finding["authority"], evidence.lens.docs)
        if document in evidence.unreadable_documents:
            cited.append(document)
        if evidence.source(finding["authority"]) == "inaccessible":
            cited.append(finding["authority"].strip())
        if cited:
            violations.append(
                f"finding {finding['id']!r} relies on evidence reported unreadable or inaccessible: {', '.join(cited)}"
            )


def _validate_evidence(finding: dict[str, Any], label: str, evidence: _Evidence, violations: list[str]) -> None:
    """Each finding kind has its own evidence rule; no capture manifest exists to infer missing states from."""
    source = evidence.source(finding["authority"])
    if source is None:
        allowed = f"{RUBRIC_AUTHORITY!r}, " if evidence.lens.name == TASTE else ""
        violations.append(
            f"{label} authority must be {allowed}a configured document path with its section, or an opened "
            "reference URL"
        )
    from_document = source == "document"
    kind = finding["kind"]
    if kind in {"defect", "pattern"} and not finding["screenshots"]:
        violations.append(f"{label}: a {kind} must cite the inventoried screenshots showing it")
    if kind == "guidance conflict" and not from_document:
        violations.append(f"{label}: a guidance conflict needs a configured document section as its authority")
    if kind == "missing state":
        present = {evidence.inventory.variant_of(path) for path in finding["screenshots"]}
        counterpart = (
            bool(finding["screenshots"]) and bool(finding["variants"]) and not present.intersection(finding["variants"])
        )
        if not counterpart and not from_document:
            violations.append(
                f"{label}: a missing state must cite the images where the state exists and list the variants "
                "lacking it, or cite a configured document section requiring it"
            )


def _validate_families(
    families: list[dict[str, Any]], findings: list[dict[str, Any]], evidence: _Evidence, violations: list[str]
) -> None:
    """Every family appears once; drift is backed by a defect; only an unassessed family cites an inaccessible
    reference."""
    names = [family["family"].strip() for family in families]
    if any(not name for name in names) or len(set(names)) != len(names):
        violations.append(f"families must each appear exactly once with a nonempty name: {names}")
    defects = [set(finding["screenshots"]) for finding in findings if finding["kind"] == "defect"]
    for family in families:
        label = f"family {family['family']!r}"
        screenshots = family["screenshots"]
        if not screenshots:
            violations.append(f"{label} must cite the inventoried screenshots it compared")
        unknown = [path for path in screenshots if evidence.inventory.variant_of(path) is None]
        if unknown:
            violations.append(f"{label} cites images outside the inventory: {', '.join(unknown)}")
        if not family["notes"].strip():
            violations.append(f"{label} requires notes on what was compared")
        if family["verdict"] == "drift" and not any(cited & set(screenshots) for cited in defects):
            violations.append(f"{label} drifts and must be backed by a defect finding citing its screenshots")
        _validate_family_sources(family, label, evidence, violations)


def _validate_family_sources(family: dict[str, Any], label: str, evidence: _Evidence, violations: list[str]) -> None:
    verdict = family["verdict"]
    kinds = [evidence.source(source) for source in family["sources"]]
    invalid = [source for source, kind in zip(family["sources"], kinds, strict=True) if kind in {None, "rubric"}]
    if invalid:
        violations.append(
            f"{label} sources must be configured document sections or listed reference URLs: {', '.join(invalid)}"
        )
    if verdict in {"aligned", "drift"} and not {"document", "reference"}.intersection(kinds):
        violations.append(f"{label} is {verdict} and must cite an opened reference or a configured document section")
    if verdict == "unassessed" and "inaccessible" not in kinds:
        violations.append(f"{label} is unassessed and must cite the inaccessible reference it depends on")
    if verdict != "unassessed" and "inaccessible" in kinds:
        violations.append(f"{label} cites an inaccessible reference; only an unassessed family may cite one")


def capture_summary(scope: Scope, ran: bool) -> dict[str, Any]:
    return {"ran": ran, "directory": str(scope.directory), "command": list(scope.settings.capture)}


def variant_summary(scope: Scope, inventory: Inventory) -> list[dict[str, Any]]:
    return [{**variant.row(), "image_count": len(inventory.images[variant.id])} for variant in variants(scope.settings)]


def combined_report(
    scope: Scope, inventory: Inventory, *, ran: bool, reviews: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """The schema-2 report: wrapper-owned scope, capture and variants plus one report per lens and the aggregate."""
    statuses = [review["status"] for review in reviews.values()]
    summary = "; ".join(f"{name}: {review['status']}" for name, review in reviews.items())
    if ALIGNMENT not in reviews:
        summary += "; alignment: not configured"
    return {
        "schema_version": SCHEMA_VERSION,
        "status": aggregate_status(statuses),
        "summary": summary,
        "component": scope.component,
        "capture": capture_summary(scope, ran),
        "variants": variant_summary(scope, inventory),
        "reviews": {TASTE: reviews[TASTE], ALIGNMENT: reviews.get(ALIGNMENT)},
    }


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
    for name in LENSES:
        review = report["reviews"][name]
        lines.append("")
        if review is None:
            lines.append(f"{name.capitalize()} lens: not configured; only the taste lens ran")
            continue
        lines.extend([f"{name.capitalize()} lens: {review['status']}", review["summary"]])
        lines.extend(_lens_lines(review))
    return "\n".join(lines)


def _lens_lines(review: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if review["findings"]:
        lines.extend(["", "Findings:"])
    for finding in review["findings"]:
        scope = f"; {', '.join(finding['variants'])}" if finding["variants"] else ""
        lines.append(f"- [{finding['impact']}] {finding['id']}: {finding['title']} ({finding['kind']}{scope})")
        if finding["screen"].strip():
            lines.append(f"  Screen: {finding['screen']}")
        evidence = f" ({', '.join(finding['screenshots'])})" if finding["screenshots"] else ""
        lines.append(f"  Evidence: {finding['evidence']}{evidence}")
        lines.append(f"  Authority: {finding['authority']}")
        lines.append(f"  Correction: {finding['correction']}")
    if review.get("families"):
        lines.extend(["", "Families:"])
        lines.extend(
            f"- {family['family']}: {family['verdict']}"
            + (f" ({', '.join(family['sources'])})" if family["sources"] else "")
            for family in review["families"]
        )
    inaccessible = [
        f"{entry['url']}: {entry['notes']}" for entry in review["references"] if entry["status"] == "inaccessible"
    ]
    if inaccessible:
        lines.extend(["", "Inaccessible references:", *(f"- {value}" for value in inaccessible)])
    unreadable = [
        f"{entry['path']}: {entry.get('notes', 'unreadable')}"
        for entry in [*review["documents"], *review["screenshots"]]
        if entry["status"] == "unreadable"
    ]
    if unreadable:
        lines.extend(["", "Unreadable:", *(f"- {value}" for value in unreadable)])
    if review["limitations"]:
        lines.extend(["", "Limitations:", *(f"- {value}" for value in review["limitations"])])
    return lines
