"""Change Brief creation, parsing, and validation."""

from __future__ import annotations

import errno
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from agent_flow.config import RETIRED_ONLY_SURFACES_MESSAGE, ConfigError, has_only_retired_surfaces
from agent_flow.flavors import CANONICAL_SLOT_HEADINGS, REQUIRED_SLOTS_BY_FLAVOR, RETIRED_SURFACE_IDS, SURFACE_CATALOG
from agent_flow.models import BriefStatus, ChangeBrief, ProjectConfig, ValidationMessage, ValidationResult
from agent_flow.structured_surfaces import validate_structured_surfaces
from agent_flow.templates import render_optional_template

_FRONTMATTER_RE = re.compile(r"\A---\n(?P<frontmatter>.*?)\n---\n(?P<body>.*)\Z", re.DOTALL)
_HEADING_RE = re.compile(r"^##\s+(?P<title>.+?)\s*$", re.MULTILINE)
_SEQ_RE = re.compile(r"^(?P<sequence>\d+)-(?P<slug>.+)$")
_VISUAL_MOMENT_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_VISUAL_MOMENT_BULLET_RE = re.compile(r"^\s*-\s+`(?P<slug>[^`]*)`:\s+.+$")
MAX_BRIEF_SLUG_LENGTH = 64


def _sequence_parts(name: str) -> tuple[int, str, str] | None:
    """Read a numbered brief or archive name without imposing the current width."""

    stem = name.removesuffix(".md")
    match = _SEQ_RE.fullmatch(stem)
    if match is None:
        return None
    return int(match.group("sequence")), match.group("slug"), match.group("sequence")


def slugify(value: str) -> str:
    """Create a filesystem-safe slug."""

    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return re.sub(r"-+", "-", slug) or "change"


def _slug_length_error(slug: str) -> str | None:
    if len(slug) > MAX_BRIEF_SLUG_LENGTH:
        return f"Brief name is {len(slug)} characters; maximum is {MAX_BRIEF_SLUG_LENGTH}. Choose a shorter slug."
    return None


def allocate_sequence(config: ProjectConfig) -> int:
    """Allocate the next sequence from durable registries."""

    sequences: set[int] = set()
    for directory in (config.paths.briefs, config.paths.done):
        if not directory.exists():
            continue
        for child in directory.iterdir():
            parts = _sequence_parts(child.name)
            if parts:
                sequences.add(parts[0])
    return max(sequences, default=0) + 1


def create_brief(config: ProjectConfig, slug: str) -> ChangeBrief:
    """Create a todo Change Brief from the configured template."""

    if has_only_retired_surfaces(config):
        raise ConfigError("surfaces.enabled", f"surfaces_retired_only: {RETIRED_ONLY_SURFACES_MESSAGE}")
    normalized_slug = slugify(slug)
    if error := _slug_length_error(normalized_slug):
        raise ValueError(error)
    sequence = allocate_sequence(config)
    sequence_text = f"{sequence:0{config.workflow.sequence_digits}d}"
    change_id = f"{sequence_text}-{normalized_slug}"
    path = config.paths.briefs / f"{change_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"brief already exists: {path}")

    frontmatter = {
        "id": change_id,
        "sequence": sequence,
        "slug": normalized_slug,
        "status": BriefStatus.TODO.value,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "started_at": "",
        "finished_at": "",
        "branch": "",
        **({} if config.workspace else {"project_flavor": config.flavor}),
        "contact_surfaces": list(config.surfaces),
    }
    body = _render_brief_body(config)
    path.write_text(format_brief(frontmatter, body))
    return read_brief(path)


def read_brief(path: Path) -> ChangeBrief:
    """Read a Change Brief from disk."""

    text = path.read_text()
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return ChangeBrief(path=path, frontmatter={}, body=text)
    return ChangeBrief(
        path=path,
        frontmatter=_parse_frontmatter(match.group("frontmatter")),
        body=match.group("body"),
    )


def write_brief(brief: ChangeBrief) -> None:
    """Write a parsed Change Brief back to disk."""

    brief.path.write_text(format_brief(brief.frontmatter, brief.body))


def format_brief(frontmatter: dict[str, Any], body: str) -> str:
    """Format a Change Brief with a small YAML frontmatter subset."""

    lines = ["---"]
    for key, value in frontmatter.items():
        if isinstance(value, list):
            lines.append(f"{key}:")
            for item in value:
                lines.append(f"  - {item}")
        elif value is None or value == "":
            lines.append(f"{key}:")
        else:
            lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append(body.rstrip())
    return "\n".join(lines) + "\n"


def validate_brief(config: ProjectConfig, path: Path) -> ValidationResult:
    """Validate a Change Brief as an implementation contract."""

    errors: list[ValidationMessage] = []
    warnings: list[ValidationMessage] = []
    if not path.exists():
        return ValidationResult(
            ok=False,
            errors=[ValidationMessage("brief_missing", f"brief does not exist: {path}", str(path))],
        )

    brief = read_brief(path)
    if not brief.frontmatter:
        errors.append(ValidationMessage("frontmatter_missing", "brief is missing YAML frontmatter", str(path)))
        return ValidationResult(ok=False, errors=errors, warnings=warnings)

    _validate_frontmatter_identity(config, brief, errors)
    _validate_required_sections(config, brief, errors)
    _validate_surfaces(config, brief, errors, warnings)
    if config.workspace:
        _validate_member_changes(config, brief, errors)
    if config.components:
        section = section_text_by_heading(brief.body).get("component changes", "")
        in_fence = False
        for line in section.splitlines():
            if line.lstrip().startswith(("```", "~~~")):
                in_fence = not in_fence
            if not in_fence and (match := re.match(r"^###\s+(.+?)\s*$", line)):
                identifier = match.group(1).strip("` ")
                if identifier not in config.components:
                    errors.append(
                        ValidationMessage(
                            "component_unknown", f"unknown component in Component Changes: {identifier}", str(path)
                        )
                    )
    if config.visual_moments_instruction and config.visual_moments_instruction.strip():
        _, moment_errors = parse_visual_moments(brief.body, path)
        errors.extend(moment_errors)
    errors.extend(validate_structured_surfaces(path, path.read_text(), brief.frontmatter.get("contact_surfaces", [])))
    _warn_empty_contract_sections(brief, warnings)

    return ValidationResult(ok=not errors, errors=errors, warnings=warnings)


def parse_visual_moments(body: str, path: Path) -> tuple[list[str], list[ValidationMessage]]:
    """Read named screenshot moments from scenario lists in a brief."""

    moments: list[str] = []
    errors: list[ValidationMessage] = []
    in_list = False
    list_indent = 0
    for line in body.splitlines():
        if line.strip() == "Visual moments:":
            in_list = True
            list_indent = len(line) - len(line.lstrip())
            continue
        if not in_list or not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if indent < list_indent or line.lstrip().startswith("#"):
            in_list = False
            continue
        if not line.lstrip().startswith("-"):
            errors.append(
                ValidationMessage(
                    "visual_moment_slug_invalid", f"invalid visual moment item: {line.strip()}", str(path)
                )
            )
            continue
        match = _VISUAL_MOMENT_BULLET_RE.fullmatch(line)
        slug = match.group("slug") if match else line.strip()
        if not match or not _VISUAL_MOMENT_SLUG_RE.fullmatch(slug):
            errors.append(
                ValidationMessage("visual_moment_slug_invalid", f"invalid visual moment slug: {slug}", str(path))
            )
        elif slug in moments:
            errors.append(
                ValidationMessage("visual_moment_slug_duplicate", f"duplicate visual moment slug: {slug}", str(path))
            )
        else:
            moments.append(slug)
    return moments, errors


def resolve_brief_path(config: ProjectConfig, brief_or_id: str | None) -> Path:
    """Resolve a brief id, padded sequence, slug, path, or current marker."""

    if not brief_or_id:
        current = config.paths.current / "CHANGE.md"
        if current.exists():
            return current
        raise FileNotFoundError("no brief provided and no current change exists")

    candidate = Path(brief_or_id)
    try:
        if candidate.exists():
            return candidate
    except OSError as exc:
        # A new request can exceed the filesystem's component limit before
        # create_brief gets to report its stricter, portable slug limit.
        if exc.errno != errno.ENAMETOOLONG:
            raise

    value = brief_or_id.removesuffix(".md")
    if value.isascii() and value.isdecimal():
        sequence_match = _find_sequence_brief(config, value)
        if sequence_match:
            return sequence_match
    durable_match = _find_durable_brief(config, value)
    if durable_match:
        return durable_match
    current_match = _match_current_brief(config, brief_or_id)
    if current_match:
        return current_match
    raise FileNotFoundError(f"could not resolve brief: {brief_or_id}")


def is_numbered_brief_reference(value: str) -> bool:
    """Distinguish explicit numbered references from free-form objectives."""
    return re.fullmatch(r"[0-9]+(?:-[^\s/\\]+)?", Path(value).name.removesuffix(".md")) is not None


def section_text_by_heading(markdown: str) -> dict[str, str]:
    """Return body sections keyed by lowercase level-two heading."""

    matches = list(_HEADING_RE.finditer(markdown))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        sections[match.group("title").strip().lower()] = markdown[start:end].strip()
    return sections


def _render_brief_body(config: ProjectConfig) -> str:
    template_name = "briefs/change.md.j2"
    rendered = render_optional_template(template_name, {"config": config})
    return rendered if rendered is not None else _fallback_brief_body()


def _fallback_brief_body() -> str:
    return """# Change Brief

## Request

## Desired Behavior

## Critical Contact Surfaces

## Context

## Edge Cases

## Behavioral Test Scenarios

## Non-Goals

## Open Questions

## Accepted Assumptions / Risks

## High-Level Implementation Notes

## Acceptance Criteria

## Review Checklist
"""


def _validate_frontmatter_identity(config: ProjectConfig, brief: ChangeBrief, errors: list[ValidationMessage]) -> None:
    path = brief.path
    sequence = brief.frontmatter.get("sequence")
    slug = brief.frontmatter.get("slug")
    identity = _sequence_parts(brief.id)
    filename = identity if path.name == "CHANGE.md" else _sequence_parts(path.name)
    if not isinstance(sequence, int) or sequence < 1:
        errors.append(
            ValidationMessage("sequence_invalid", "frontmatter sequence must be a positive integer", str(path))
        )
    if not slug:
        errors.append(ValidationMessage("slug_missing", "frontmatter slug is required", str(path)))
    if error := _slug_length_error(brief.slug):
        errors.append(ValidationMessage("slug_too_long", error, str(path)))
    if path.name != "CHANGE.md" and (filename is None or filename[0] != sequence or filename[1] != slug):
        errors.append(
            ValidationMessage(
                "filename_sequence_mismatch",
                "filename must contain the frontmatter sequence and slug or be changes/current/CHANGE.md",
                str(path),
            )
        )
    if (
        identity is None
        or identity[0] != sequence
        or identity[1] != slug
        or (path.name != "CHANGE.md" and brief.id != path.stem)
    ):
        errors.append(ValidationMessage("id_mismatch", "frontmatter id must match the numbered filename", str(path)))
    if brief.frontmatter.get("status") not in {BriefStatus.TODO.value, BriefStatus.DONE.value}:
        errors.append(ValidationMessage("status_invalid", "status must be todo or done", str(path)))


def _validate_required_sections(config: ProjectConfig, brief: ChangeBrief, errors: list[ValidationMessage]) -> None:
    flavor = (
        "python-lib"
        if config.components or config.workspace
        else str(brief.frontmatter.get("project_flavor") or config.flavor)
    )
    for slot in _missing_required_slots(brief.body, flavor):
        errors.append(
            ValidationMessage("required_slot_missing", f"missing required canonical slot: {slot}", str(brief.path))
        )


def _validate_member_changes(config: ProjectConfig, brief: ChangeBrief, errors: list[ValidationMessage]) -> None:
    assert config.workspace is not None
    roles = {member.member.name: member.member.role for member in config.workspace.members}
    sections = section_text_by_heading(brief.body)

    def error(code: str, message: str) -> None:
        errors.append(ValidationMessage(code, message, str(brief.path)))

    if "member changes" not in sections:
        error("member_changes_missing", "missing Member Changes section")
        return
    members = _member_subsections(sections["member changes"])
    for name in sorted(members - roles.keys()):
        error("member_unknown", f"unknown member in Member Changes: {name}")
    changed = {name for name in members if roles.get(name) == "changed"}
    order = sections.get("landing order")
    if len(changed) > 1 and order is None:
        error("landing_order_missing", "missing Landing Order section for multiple changed members")
    if order is not None:
        errors.extend(_validate_landing_order(brief.path, order, changed))


def _member_subsections(section: str) -> set[str]:
    members = set()
    fenced = False
    for line in section.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        if not fenced and (heading := re.fullmatch(r"###\s+(.+?)\s*", line)):
            members.add(heading[1].strip("` "))
    return members


def _validate_landing_order(path: Path, order: str, changed: set[str]) -> list[ValidationMessage]:
    errors = []
    listed: set[str] = set()

    def error(code: str, message: str) -> None:
        errors.append(ValidationMessage(code, message, str(path)))

    for line in order.splitlines():
        if not line.strip() or line.startswith("<!--"):
            continue
        match = re.match(r"^\s*\d+[.)]\s+`?([A-Za-z0-9._-]+)`?(?=$|\s|[:,;])", line)
        if not match:
            if listed and line.startswith(("  ", "\t")):
                continue
            error("landing_order_item_invalid", f"expected a numbered member item in Landing Order: {line.strip()}")
            continue
        name = match[1]
        if name not in changed:
            error("landing_order_member_invalid", f"Landing Order lists {name}, which has no changed-member subsection")
        if name in listed:
            error("landing_order_duplicate", f"Landing Order lists {name} more than once")
        listed.add(name)
    if len(changed) > 1 or listed:
        for name in sorted(changed - listed):
            error("landing_order_member_missing", f"Landing Order omits {name}")
    return errors


def _validate_surfaces(
    config: ProjectConfig,
    brief: ChangeBrief,
    errors: list[ValidationMessage],
    warnings: list[ValidationMessage],
) -> None:
    surfaces = brief.frontmatter.get("contact_surfaces", [])
    if not isinstance(surfaces, list) or not surfaces:
        errors.append(
            ValidationMessage(
                "surfaces_missing",
                "frontmatter contact_surfaces must list at least one surface",
                str(brief.path),
            )
        )
        return
    for surface in surfaces:
        if surface in RETIRED_SURFACE_IDS:
            warnings.append(
                ValidationMessage(
                    "surface_retired",
                    f"{surface} is retired; put its behavior in Behavioral Test Scenarios",
                    str(brief.path),
                )
            )
        elif surface not in SURFACE_CATALOG:
            warnings.append(
                ValidationMessage("surface_unknown", f"unknown contact surface: {surface}", str(brief.path))
            )


def _warn_empty_contract_sections(brief: ChangeBrief, warnings: list[ValidationMessage]) -> None:
    body_sections = section_text_by_heading(brief.body)
    for title in ("Acceptance Criteria", "Behavioral Test Scenarios", "Review Checklist"):
        text = body_sections.get(title.lower(), "").strip()
        if not text:
            warnings.append(ValidationMessage("section_empty", f"section is empty: {title}", str(brief.path)))


def _find_sequence_brief(config: ProjectConfig, value: str) -> Path | None:
    matches = []
    for directory in (config.paths.briefs, config.paths.done):
        for child in sorted(directory.glob(f"{value}-*")):
            if child.is_file() and child.suffix == ".md":
                matches.append(child)
            elif child.is_dir() and (child / "CHANGE.md").is_file():
                matches.append(child / "CHANGE.md")
    current = _match_current_brief(config, value)
    stored_ids = {path.parent.name if path.name == "CHANGE.md" else path.stem for path in matches}
    if current and read_brief(current).id not in stored_ids:
        matches.append(current)
    if len(matches) > 1:
        raise ValueError(f"ambiguous brief reference: {value}; matches: " + ", ".join(map(str, matches)))
    return matches[0] if matches else None


def _find_durable_brief(config: ProjectConfig, value: str) -> Path | None:
    for directory in (config.paths.briefs, config.paths.done):
        match = _find_brief_in_directory(directory, value)
        if match:
            return match
    return None


def _find_brief_in_directory(directory: Path, value: str) -> Path | None:
    if not directory.exists():
        return None
    for child in directory.iterdir():
        if child.is_file() and child.stem in {value, f"{value}.md"}:
            return child
        if child.is_file() and child.stem.endswith(f"-{value}"):
            return child
        if child.is_dir() and child.name == value and (child / "CHANGE.md").exists():
            return child / "CHANGE.md"
    return None


def _match_current_brief(config: ProjectConfig, brief_or_id: str) -> Path | None:
    current = config.paths.current / "CHANGE.md"
    if not current.exists():
        return None
    current_brief = read_brief(current)
    value = brief_or_id.removesuffix(".md")
    if value in {current_brief.id, current_brief.slug} or (
        value.isascii() and value.isdecimal() and current_brief.id.startswith(f"{value}-")
    ):
        return current
    return None


def _parse_frontmatter(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    current_list_key: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line:
            continue
        if current_list_key and line.startswith("  - "):
            data[current_list_key].append(_parse_scalar(line[4:]))
            continue
        current_list_key = None
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not value:
            data[key] = []
            current_list_key = key
        else:
            data[key] = _parse_scalar(value)
    for key, value in list(data.items()):
        if value == [] and key not in {"contact_surfaces"}:
            data[key] = ""
    return data


def _parse_scalar(value: str) -> str | int | bool:
    if value in {"true", "false"}:
        return value == "true"
    if value.isdigit():
        return int(value)
    return value.strip('"')


def _missing_required_slots(body: str, flavor: str) -> list[str]:
    headings = {match.group("title").strip().lower() for match in _HEADING_RE.finditer(body)}
    missing: list[str] = []
    for slot in REQUIRED_SLOTS_BY_FLAVOR.get(flavor, REQUIRED_SLOTS_BY_FLAVOR["python-lib"]):
        aliases = CANONICAL_SLOT_HEADINGS.get(slot, ())
        if not any(alias.lower() in headings for alias in aliases):
            missing.append(slot)
    return missing
