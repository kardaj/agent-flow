"""Structured Critical Contact Surface validation."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Callable, cast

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
                "api payload must be embedded API Blueprint Markdown, not a fenced code block",
                payload.start_line,
            )
        ]

    translated, translation_error = _translate_embedded_api_blueprint(payload)
    if translation_error:
        return [
            _error(
                "structured_surface_translation_invalid",
                path,
                payload.surface,
                translation_error[0],
                translation_error[1],
            )
        ]

    validation_error = _validate_api_blueprint_with_drafter(translated)
    if validation_error:
        return [
            _error(
                validation_error.code,
                path,
                payload.surface,
                validation_error.message,
                _map_api_blueprint_line_to_brief(payload.start_line, validation_error.line_offset),
            )
        ]
    return []


def _load_pydbml() -> Callable[[str], object]:
    try:
        pydbml = import_module("pydbml")
    except ImportError as exc:
        raise StructuredSurfaceValidatorUnavailable(
            "DBML validator pydbml is unavailable; install the package dependencies and retry"
        ) from exc
    return cast(Callable[[str], object], pydbml.PyDBML)


def _translate_embedded_api_blueprint(payload: StructuredSurfacePayload) -> tuple[str, tuple[str, int] | None]:
    translated_lines: list[str] = []
    saw_heading = False
    for offset, line in enumerate(payload.content.splitlines()):
        match = _HEADING_RE.match(line)
        if not match:
            translated_lines.append(line)
            continue
        level = len(match.group("marks"))
        if level < 4 or level > 6:
            return (
                "",
                (
                    "api headings inside `### api` must use `####`, `#####`, or `######` so they can be rebased",
                    payload.start_line + offset,
                ),
            )
        saw_heading = True
        translated_lines.append(f"{'#' * (level - 3)} {match.group('title')}")

    if not saw_heading:
        return "", ("api payload must include embedded API Blueprint headings at `####` or deeper", payload.start_line)

    translated = "\n".join(translated_lines).strip() + "\n"
    if not translated.startswith("FORMAT:"):
        translated = "FORMAT: 1A\n\n" + translated
    return translated, None


def _map_api_blueprint_line_to_brief(payload_start_line: int, temp_line: int) -> int:
    boilerplate_lines = 2
    if temp_line <= boilerplate_lines:
        return payload_start_line
    return payload_start_line + temp_line - boilerplate_lines - 1


@dataclass
class _ApiBlueprintValidationError:
    code: str
    message: str
    line_offset: int = 1


def _validate_api_blueprint_with_drafter(text: str) -> _ApiBlueprintValidationError | None:
    drafter = _resolve_drafter()
    if drafter is None:
        return _ApiBlueprintValidationError(
            "structured_surface_validator_unavailable",
            "API Blueprint validator drafter is unavailable; install Drafter and ensure `drafter` is on PATH",
        )
    with tempfile.NamedTemporaryFile("w", suffix=".apib", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        try:
            result = subprocess.run([drafter, "--validate", handle.name], capture_output=True, check=False, text=True)
        except OSError as exc:
            return _ApiBlueprintValidationError(
                "structured_surface_validator_unavailable",
                f"API Blueprint validator drafter cannot run: {_concise_detail(exc)}",
            )
    full_detail = _process_detail(result)
    detail = _concise_process_detail(result)
    if result.returncode != 0 or _drafter_reports_issues(full_detail):
        issue_detail = _drafter_issue_detail(full_detail) or detail
        return _ApiBlueprintValidationError(
            "structured_surface_format_invalid",
            f"API Blueprint validation failed with drafter: {issue_detail}",
            _drafter_line_number(issue_detail),
        )
    return None


def _resolve_drafter() -> str | None:
    configured = os.environ.get("AGENT_FLOW_DRAFTER_BIN")
    if configured:
        return configured if Path(configured).exists() else None
    return shutil.which("drafter")


def _concise_process_detail(result: subprocess.CompletedProcess[str]) -> str:
    detail = _process_detail(result)
    first_line = detail.splitlines()[0].strip() if detail else f"exit status {result.returncode}"
    return first_line[:300]


def _process_detail(result: subprocess.CompletedProcess[str]) -> str:
    detail = "\n".join(part.strip() for part in (result.stderr, result.stdout) if part.strip())
    return detail or f"exit status {result.returncode}"


def _drafter_reports_issues(detail: str) -> bool:
    return bool(re.search(r"\b(error|warning)\b", detail, flags=re.IGNORECASE))


def _drafter_issue_detail(detail: str) -> str | None:
    for line in detail.splitlines():
        if _drafter_reports_issues(line):
            return line.strip()[:300]
    return None


def _drafter_line_number(detail: str) -> int:
    match = re.search(r"(?:line|Line)\D+(\d+)", detail)
    if not match:
        return 1
    return max(int(match.group(1)), 1)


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
