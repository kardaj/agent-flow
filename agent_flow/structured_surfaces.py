"""Structured Critical Contact Surface validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Callable, cast

from agent_flow.api_surface import validate_api_surface
from agent_flow.models import ValidationMessage

STRUCTURED_SURFACES = ("persistence", "api")

_CRITICAL_SURFACES_TITLE = "critical contact surfaces"
_HEADING_RE = re.compile(r"^(?P<marks>#{1,7})\s+(?P<title>.+?)\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_PERSISTENCE_MARKDOWN_BULLET_RE = re.compile(r"^\s*[-*+]\s+")


class StructuredSurfaceValidatorUnavailable(RuntimeError):
    """A required structured-surface validator cannot run."""


@dataclass(frozen=True)
class StructuredSurfacePayload:
    """Extracted structured surface payload."""

    surface: str
    content: str
    start_line: int


def validate_structured_surfaces(path: Path, text: str, contact_surfaces: object) -> list[ValidationMessage]:
    """Validate parser-checkable Critical Contact Surface subsections."""

    listed_surfaces = set(contact_surfaces) if isinstance(contact_surfaces, list) else set()
    section = _extract_critical_contact_surfaces(text)
    if section is None:
        return []

    errors: list[ValidationMessage] = []
    subsections = _extract_surface_subsections(section)
    for surface in STRUCTURED_SURFACES:
        payloads = subsections.get(surface, [])
        required = surface in listed_surfaces or bool(payloads)
        if not required:
            continue
        if not payloads:
            errors.append(
                _error("structured_surface_payload_missing", path, surface, f"missing `### {surface}` subsection")
            )
            continue
        if len(payloads) > 1:
            errors.append(
                _error(
                    "structured_surface_payload_ambiguous",
                    path,
                    surface,
                    f"multiple `### {surface}` subsections found",
                    payloads[1].start_line,
                )
            )
            continue
        payload = _trim_payload(payloads[0])
        if not payload.content:
            errors.append(
                _error(
                    "structured_surface_payload_missing",
                    path,
                    surface,
                    f"`### {surface}` must contain a structured payload",
                    payload.start_line,
                )
            )
            continue
        if surface == "persistence":
            errors.extend(_validate_persistence_payload(path, payload))
        elif surface == "api":
            errors.extend(_validate_api_payload(path, payload))
    return errors


def _validate_persistence_payload(path: Path, payload: StructuredSurfacePayload) -> list[ValidationMessage]:
    for offset, line in enumerate(payload.content.splitlines()):
        if _FENCE_RE.match(line):
            return [
                _error(
                    "structured_surface_payload_ambiguous",
                    path,
                    payload.surface,
                    "persistence payload must be raw DBML, not a fenced code block",
                    payload.start_line + offset,
                )
            ]
        if _PERSISTENCE_MARKDOWN_BULLET_RE.match(line):
            return [
                _error(
                    "structured_surface_payload_ambiguous",
                    path,
                    payload.surface,
                    "persistence payload must be raw DBML, not Markdown bullets",
                    payload.start_line + offset,
                )
            ]

    try:
        pydbml = _load_pydbml()
        pydbml(payload.content)
    except StructuredSurfaceValidatorUnavailable as exc:
        return [_error("structured_surface_validator_unavailable", path, payload.surface, str(exc), payload.start_line)]
    except Exception as exc:  # pragma: no cover - pydbml exception classes vary by parser path.
        error_line = _exception_line(exc, payload.start_line)
        return [
            _error(
                "structured_surface_format_invalid",
                path,
                payload.surface,
                f"DBML validation failed with pydbml: {_concise_detail(exc)}",
                error_line,
            )
        ]
    return []


def _validate_api_payload(path: Path, payload: StructuredSurfacePayload) -> list[ValidationMessage]:
    if any(_FENCE_RE.match(line) for line in payload.content.splitlines()):
        return [
            _error(
                "structured_surface_payload_ambiguous",
                path,
                payload.surface,
                "api payload must be strict Markdown bullets, not a fenced code block",
                payload.start_line,
            )
        ]
    return validate_api_surface(path, payload.content, payload.start_line)


def _load_pydbml() -> Callable[[str], object]:
    try:
        pydbml = import_module("pydbml")
    except ImportError as exc:
        raise StructuredSurfaceValidatorUnavailable(
            "DBML validator pydbml is unavailable; install the package dependencies and retry"
        ) from exc
    return cast(Callable[[str], object], pydbml.PyDBML)


@dataclass(frozen=True)
class _MarkdownSection:
    lines: list[str]
    start_line: int


def _extract_critical_contact_surfaces(text: str) -> _MarkdownSection | None:
    lines = text.splitlines()
    start: int | None = None
    end = len(lines)
    for index, line in enumerate(lines):
        match = _HEADING_RE.match(line)
        if not match or len(match.group("marks")) != 2:
            continue
        title = match.group("title").strip().lower()
        if title == _CRITICAL_SURFACES_TITLE:
            start = index + 1
            continue
        if start is not None:
            end = index
            break
    if start is None:
        return None
    return _MarkdownSection(lines=lines[start:end], start_line=start + 1)


def _extract_surface_subsections(section: _MarkdownSection) -> dict[str, list[StructuredSurfacePayload]]:
    result: dict[str, list[StructuredSurfacePayload]] = {}
    current_surface: str | None = None
    current_start = 0
    current_lines: list[str] = []

    def flush() -> None:
        if current_surface is None:
            return
        result.setdefault(current_surface, []).append(
            StructuredSurfacePayload(current_surface, "\n".join(current_lines), current_start)
        )

    for offset, line in enumerate(section.lines):
        match = _HEADING_RE.match(line)
        if match and len(match.group("marks")) == 3:
            flush()
            current_surface = match.group("title").strip().lower()
            current_start = section.start_line + offset + 1
            current_lines = []
            continue
        if current_surface is not None:
            current_lines.append(line)
    flush()
    return result


def _trim_payload(payload: StructuredSurfacePayload) -> StructuredSurfacePayload:
    lines = payload.content.splitlines()
    start = 0
    end = len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return StructuredSurfacePayload(payload.surface, "\n".join(lines[start:end]), payload.start_line + start)


def _exception_line(exc: Exception, start_line: int) -> int:
    lineno = getattr(exc, "lineno", None)
    if isinstance(lineno, int) and lineno > 0:
        return start_line + lineno - 1
    return start_line


def _concise_detail(exc: Exception) -> str:
    detail = str(exc).splitlines()[0].strip() if str(exc).strip() else type(exc).__name__
    return detail[:300]


def _error(code: str, path: Path, surface: str, detail: str, line: int | None = None) -> ValidationMessage:
    location = f"{path}:{line}" if line else str(path)
    return ValidationMessage(code, f"{surface} structured payload invalid: {detail}", location)
