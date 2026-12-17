"""Inspect shared settings against a pinned checkout without workflow discovery."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from agent_flow import documentation
from agent_flow.catalog_runs import diagnostic
from agent_flow.config import ConfigError, config_from_data, default_config
from agent_flow.models import ComponentConfig, ProjectConfig
from agent_flow.overlays import requirements


def safe(message: str) -> str:
    return re.sub(
        r"(?i)(?:[a-z]+://\S+|(?:password|token|secret|api[_-]?key)\s*[:=]\s*\S+|(?:gh[pousr]_|sk-)[\w-]+)",
        "[redacted]",
        message,
    )


class Inventory(Protocol):
    def __call__(self, config: ProjectConfig, errors: list[OSError]) -> list[dict]: ...


def coverage(config: ProjectConfig, row: dict, scan: Inventory) -> None:
    errors: list[OSError] = []
    entries = scan(config, errors)
    indexed = {(r["path"], r["scope"]): r["status"] for r in entries}
    for error in errors:
        path = Path(error.filename or config.paths.root).relative_to(config.paths.root).as_posix()
        scopes = (
            [scope for name, scope in indexed if name == path]
            or [
                f"component:{name}"
                for name, component in config.components.items()
                if Path(path).is_relative_to(component.path)
            ]
            or ["repository"]
        )
        for scope in scopes:
            indexed[path, scope] = "uninspected"
    for (path, scope), status in sorted(indexed.items()):
        row["coverage"].append({"path": path, "scope": scope, "status": status})
        if status in ("unmapped", "uninspected"):
            row["errors"].append(
                diagnostic(status, "inventory", f"{scope} {path}: {status}. Check access and map or exclude the path.")
            )


def references(root: Path, row: dict) -> None:
    # Inspect content independently of the embedded configuration or its validity.

    config = default_config(root)
    config = replace(config, paths=replace(config.paths, config=root / ".git" / "unused-config"))
    refs = documentation.references(config, "HEAD")
    for limitation in refs.get("limitations", []):
        row["errors"].append(diagnostic("incomplete_inventory", "inventory", safe(limitation)))
    for issue in refs["findings"]:
        if issue["kind"] == "scan_error":
            row["errors"].append(diagnostic("incomplete_inventory", "inventory", issue["source"]))
        else:
            row["findings"].append(
                diagnostic(
                    "content_reference",
                    "references",
                    safe(f"{issue['source']} line {issue['line']}: {issue['reason']}"),
                )
            )


def inspect_project(root: Path, data: dict, row: dict, scan: Inventory) -> None:
    from copy import deepcopy

    remaining = deepcopy(data)
    # Keep every validation failure blocking while retaining independent map evidence.
    while True:
        try:
            config = config_from_data(root, remaining)
            break
        except (ValueError, OSError) as exc:
            row["errors"].append(diagnostic("invalid_configuration", "validate", safe(str(exc))))
            if not isinstance(exc, ConfigError) or not discard_invalid_section(remaining, exc.key):
                config = default_config(root)
                break
    if remaining != data:
        config = restore_map_evidence(config, data)
    coverage(config, row, scan)
    for problem in requirements(config):
        row["errors"].append(diagnostic("invalid_requirement", "validate", safe(problem)))


def discard_invalid_section(data: dict, key: str) -> bool:
    parts = key.split(".")
    if len(parts) > 2 and parts[0] == "components" and isinstance(data.get("components"), dict):
        member = data["components"].get(parts[1])
        if isinstance(member, dict) and parts[2] in {"test_review", "design_review", "documentation", "canonical_docs"}:
            return member.pop(parts[2], None) is not None
        return data["components"].pop(parts[1], None) is not None
    return data.pop(parts[0], None) is not None


def restore_map_evidence(config: ProjectConfig, data: dict) -> ProjectConfig:
    """Recover map rows independently after a blocking schema error. Never publish this view."""
    root = config.paths.root

    def entries(section: dict) -> dict:
        rules = section.get("documentation")
        if not isinstance(rules, dict):
            return {}
        return documentation.resolve(root, {"documentation": rules}, "", partial=True)

    components = dict(config.components)
    if isinstance(data.get("components"), dict):
        for name, section in data["components"].items():
            if not isinstance(section, dict):
                continue
            path = section.get("path")
            if not isinstance(path, str) or not path or Path(path).is_absolute() or ".." in Path(path).parts:
                continue
            model = components.get(name, ComponentConfig(path, ""))
            components[name] = replace(model, documentation=entries(section))
    return replace(config, components=components, documentation=entries(data))
