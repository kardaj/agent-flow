"""Versioned review evidence and bounded, best-effort record migration."""

from __future__ import annotations

import json
import math
import os
import re
import stat
import tempfile
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from agent_flow.models import ProjectPaths

SCHEMA_VERSION = 2
MAX_RECORD_DEPTH = 64
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")


class GateRecordError(ValueError):
    """Evidence cannot safely be interpreted by this reader."""

    def __init__(self, message: str, *, reason: str = "record_invalid") -> None:
        super().__init__(message)
        self.reason = reason


def parse_gate_record(payload: bytes) -> Any:
    """Turn parser resource-limit failures into an invalid-record diagnostic."""
    try:
        record = json.loads(
            payload, parse_constant=_reject_constant, parse_float=_finite_float, object_pairs_hook=_unique_object
        )
    except RecursionError as exc:
        raise GateRecordError("gate JSON exceeds the supported nesting depth") from exc
    pending = [(record, 0)]
    while pending:
        node, depth = pending.pop()
        if isinstance(node, (dict, list)):
            if depth >= MAX_RECORD_DEPTH:
                raise GateRecordError(f"gate JSON exceeds the supported nesting depth ({MAX_RECORD_DEPTH})")
            children = node.values() if isinstance(node, dict) else node
            pending.extend((child, depth + 1) for child in children)
    return record


def _reject_constant(value: str) -> Any:
    raise GateRecordError(f"non-standard JSON constant: {value}")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise GateRecordError("non-finite JSON number")
    return number


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise GateRecordError(f"duplicate JSON object member: {key!r}")
        result[key] = value
    return result


def normalized_files(record: Any, *, stealth: bool = False) -> dict[str, str]:
    """Validate present evidence, allowing lifecycle records with absent fields."""

    if not isinstance(record, dict):
        raise GateRecordError("gate record must be an object")
    legacy = "schema_version" not in record
    if not legacy and (type(record["schema_version"]) is not int or record["schema_version"] != SCHEMA_VERSION):
        raise GateRecordError(
            f"unsupported gate schema_version: {record['schema_version']!r}", reason="record_schema_unsupported"
        )
    _validate_evidence_fields(record)
    if "workspace_files" not in record:
        return {}
    return _normalize_entries(record["workspace_files"], legacy=legacy, stealth=stealth)


def _validate_evidence_fields(record: dict[str, Any]) -> None:
    for name in ("gate", "target", "review_agent_id", "readiness", "recorded_at", "reason"):
        if name in record and not isinstance(record[name], str):
            raise GateRecordError(f"{name} must be a string")
    for name in ("target_hash", "workspace_fingerprint", "active_brief_hash"):
        if name not in record or (name == "active_brief_hash" and record[name] is None):
            continue
        _check_digest(record[name], name, commit=False)


def _normalize_entries(entries: Any, *, legacy: bool, stealth: bool) -> dict[str, str]:
    if not isinstance(entries, dict):
        raise GateRecordError("workspace_files must be an object")
    result = {}
    for path, value in entries.items():
        if not isinstance(path, str) or not path:
            raise GateRecordError("workspace_files keys must be nonempty strings")
        commit = stealth and path == "@head"
        label = "git_commit" if commit else "sha256"
        if not legacy:
            if not isinstance(value, dict) or set(value) != {label}:
                raise GateRecordError(f"workspace_files[{path!r}] must contain only {label}")
            value = value[label]
        _check_digest(value, f"workspace_files[{path!r}].{label}", commit=commit)
        result[path] = value
    return result


def _check_digest(value: Any, name: str, *, commit: bool) -> None:
    pattern = _COMMIT if commit else _SHA256
    if not isinstance(value, str) or pattern.fullmatch(value) is None or (commit and not value.strip("0")):
        raise GateRecordError(f"invalid {'Git commit ID' if commit else 'SHA-256 fingerprint'} at {name}")


def versioned_record(record: dict[str, Any], *, stealth: bool = False) -> dict[str, Any]:
    """Copy evidence exactly, changing only its serialization and schema version."""

    files = normalized_files(record, stealth=stealth)
    updated = {**record, "schema_version": SCHEMA_VERSION}
    if "workspace_files" in record:
        updated["workspace_files"] = {
            path: {"git_commit" if stealth and path == "@head" else "sha256": value} for path, value in files.items()
        }
    return updated


class GateFiles(Protocol):
    """The filesystem operations needed for bounded discovery and atomic conversion."""

    def children(self, path: Path, boundary: Path) -> list[Path]: ...
    def read(self, path: Path, boundary: Path) -> bytes: ...
    def replace(self, path: Path, boundary: Path, before: bytes, after: bytes) -> None: ...


@contextmanager
def gate_record_lock(path: Path, *, wait: bool = True) -> Iterator[None]:
    """Lock the stable parent inode across record replacement, without lock artifacts."""
    import fcntl

    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        yield
    finally:
        os.close(directory)


def write_gate_record(path: Path, record: dict[str, Any], *, wait: bool = True, stealth: bool = False) -> None:
    payload = json.dumps(versioned_record(record, stealth=stealth), indent=2, sort_keys=True, allow_nan=False) + "\n"
    with gate_record_lock(path, wait=wait):
        path.write_text(payload)


class AtomicReplacement(Protocol):
    """The final atomic filesystem rename, injectable for concurrent-writer conditions."""

    def replace(self, source: Path, destination: Path) -> None: ...


class LocalAtomicReplacement:
    def replace(self, source: Path, destination: Path) -> None:
        os.replace(source, destination)


class LocalGateFiles:
    """Inspect only owned storage and replace a record on its original filesystem."""

    def __init__(self, *, replacement: AtomicReplacement | None = None) -> None:
        self.replacement = replacement or LocalAtomicReplacement()

    @staticmethod
    def checked(path: Path, boundary: Path) -> Path:
        # Resolve the parent, not the boundary itself: an escaping storage-root
        # symlink must not turn its destination into an authorized boundary.
        try:
            anchor = boundary.parent.resolve() / boundary.name
            resolved = path.resolve()
        except RuntimeError as exc:
            # Python 3.12 reports symlink loops as RuntimeError rather than
            # OSError. Translate this filesystem condition at the adapter edge.
            raise OSError(f"cannot resolve gate storage path {path}: {exc}") from exc
        if not resolved.is_relative_to(anchor):
            raise OSError(f"gate storage path escapes {anchor}: {path}")
        return resolved

    def children(self, path: Path, boundary: Path) -> list[Path]:
        checked = self.checked(path, boundary)
        try:
            return sorted(checked.iterdir())
        except FileNotFoundError:
            return []

    def read(self, path: Path, boundary: Path) -> bytes:
        return self.checked(path, boundary).read_bytes()

    def replace(self, path: Path, boundary: Path, before: bytes, after: bytes) -> None:
        path = self.checked(path, boundary)
        with gate_record_lock(path, wait=False):
            self._replace_locked(path, before, after)

    def _replace_locked(self, path: Path, before: bytes, after: bytes) -> None:
        mode = stat.S_IMODE(path.stat().st_mode)
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".gate-migration-", delete=False) as stream:
                temporary = stream.name
                stream.write(after)
                stream.flush()
                os.fchmod(stream.fileno(), mode)
                os.fsync(stream.fileno())
            if path.read_bytes() != before:
                raise OSError("record changed during migration; preserved concurrent evidence")
            self.replacement.replace(Path(temporary), path)
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)


@dataclass
class MigrationReport:
    """Record outcomes and discovery failures without claiming unknown coverage."""

    entries: list[dict[str, str]] = field(default_factory=list)

    def add(self, path: Path, outcome: str, reason: str = "") -> None:
        self.entries.append({"path": str(path), "outcome": outcome, "reason": reason})

    @property
    def totals(self) -> dict[str, int]:
        return {
            outcome: sum(entry["outcome"] == outcome for entry in self.entries)
            for outcome in ("migrated", "would_migrate", "current", "failed", "discovery_failed")
        }

    @property
    def complete(self) -> bool:
        return not any(entry["outcome"] in {"failed", "discovery_failed"} for entry in self.entries)


class GateMigrationWarning(UserWarning):
    """Nonfatal partial migration; library callers can inspect the complete report."""

    def __init__(self, report: MigrationReport) -> None:
        self.report = report
        super().__init__(f"Partial gate migration: {json.dumps({'entries': report.entries, 'totals': report.totals})}")


def migrate_gate_records(
    paths: ProjectPaths, *, dry_run: bool = False, files: GateFiles | None = None
) -> MigrationReport:
    """Migrate supported stores without selecting executions or inspecting the workspace."""

    files = files or LocalGateFiles()
    report = MigrationReport()
    patterns: tuple[tuple[str, ...], ...]
    if paths.mode == "stealth":
        assert paths.local_state is not None
        boundary = paths.local_state
        patterns = (
            ("brief-gates", "*.json"),
            ("executions", "*", "gates", "*.json"),
            ("checkouts", "*", "*", "gates", "*.json"),
        )
    else:
        boundary = paths.root / "changes"
        patterns = (
            ("current", "gates", "*.json"),
            ("briefs", ".gates", "*.json"),
            ("done", "*", "gates", "*.json"),
            ("archived", "*", "*", "gates", "*.json"),
        )

    def discover(directory: Path, pattern: tuple[str, ...]) -> list[Path]:
        try:
            children = files.children(directory, boundary)
        except OSError as exc:
            report.add(directory, "discovery_failed", str(exc))
            return []
        candidates = [child for child in children if child.match(pattern[0])]
        if len(pattern) == 1:
            return candidates
        return [record for child in candidates for record in discover(child, pattern[1:])]

    for path in sorted({path for pattern in patterns for path in discover(boundary, pattern)}):
        try:
            before = files.read(path, boundary)
            record = parse_gate_record(before)
            updated = versioned_record(record, stealth=paths.mode == "stealth")
            if "schema_version" in record:
                report.add(path, "current")
                continue
            if dry_run:
                report.add(path, "would_migrate")
                continue
            after = (json.dumps(updated, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
            files.replace(path, boundary, before, after)
            report.add(path, "migrated")
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            report.add(path, "failed", str(exc))
    return report


def warn_partial_migration(report: MigrationReport) -> None:
    if not report.complete:
        warnings.warn(GateMigrationWarning(report), stacklevel=2)
