"""Resolve sparse, identity-bound stealth overlays without contacting Git remotes."""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from agent_flow.adapters.git import CheckoutInfo
from agent_flow.config import config_from_data, stealth_settings, validate_settings, validate_source_containment
from agent_flow.documentation import registrations
from agent_flow.models import ProjectConfig, ProjectPaths
from agent_flow.storage import digest, outside_checkout, registered_config, state_home

SCOPES = ("project", "branch", "checkout", "local", "execution")
Key = tuple[str, ...]
Values = dict[Key, Any]


def fingerprint(data: object) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def flatten(data: dict, prefix: Key = (), *, sparse: bool = False) -> Values:
    result: Values = {}
    for name, value in data.items():
        key = (*prefix, name)
        if isinstance(value, dict) and prefix[-1:] != ("documentation",) and (value or sparse):
            result.update(flatten(value, key, sparse=sparse))
        else:
            result[key] = value
    return result


def expand(values: Values) -> dict:
    data: dict = {}
    for key, value in values.items():
        if value is None:
            continue
        table = data
        for part in key[:-1]:
            table = table.setdefault(part, {})
            if not isinstance(table, dict):
                raise ValueError(f"Conflicting setting {key}")
        table[key[-1]] = value.copy() if isinstance(value, dict) else value
    return data


def difference(before: Values, after: Values) -> Values:
    return {
        k: after.get(k)
        for k in sorted(before.keys() | after.keys())
        if fingerprint(after.get(k)) != fingerprint(before.get(k))
    }


def rows(values: Values) -> list[dict]:
    return [{"key": list(key), "value": v} for key, v in values.items()]


def requirements(config: ProjectConfig, sources: dict[Key, str] | None = None) -> list[str]:
    errors = [error.message for error in validate_settings(config).errors]
    for row in registrations(config):
        if row["status"] == "excluded" and not row["jobs"]:
            continue
        path = row["path"]
        validate_source_containment(config.paths.root, path, row["scope"])
        prefix = () if row["scope"] == "repository" else ("components", row["scope"].removeprefix("component:"))
        # A missing inherited map entry remains reviewable as a move or replacement.
        if sources and not row["jobs"] and sources.get((*prefix, "documentation", path)) == "project":
            continue
        if not (config.paths.root / path).is_file():
            errors.append(f"{row['scope']} missing required file {path}")
    return errors


def runtime_values(config: ProjectConfig, values: Values) -> Values:
    """Materialize typed defaults only for inspection and comparison, never for sparse writes."""
    config = stealth_settings(config)
    data = {
        "project": {"name": config.name, "flavor": config.flavor},
        "surfaces": {"enabled": config.surfaces},
        "architecture_review": {"design_review": config.architecture_design_review},
        **{
            key: asdict(getattr(config, key))
            for key in ("workflow", "adapters", "instructions", "integration", "git", "review", "alignment_review")
        },
    }
    resolved = flatten(data)
    for prefix, design in [
        ((), config.design_review),
        *[(("components", name), component.design_review) for name, component in config.components.items()],
    ]:
        if design:
            settings = asdict(design)
            for lens in ("taste", "alignment"):
                settings[lens] = {"docs": settings.pop(lens + "_docs")}
            resolved.update(flatten(settings, (*prefix, "design_review")))
    return {**values, **{key: value for key, value in resolved.items() if value is not None}}


def checked(root: Path, data: dict, sources: dict[Key, str] | None = None) -> ProjectConfig:
    config = config_from_data(root, data)
    if errors := requirements(config, sources):
        raise ValueError("; ".join(errors))
    return config


def member_paths(workspace: ProjectPaths, checkout: CheckoutInfo, match: tuple[Path, dict, str]) -> ProjectPaths:
    directory, record, remote = match
    home = workspace.work_home
    assert home
    return replace(
        ProjectPaths.from_root(checkout.root),
        mode="stealth",
        layered=True,
        config=registered_config(directory),
        project_store=directory,
        local_state=state_home() / digest(str(home)) / record["id"],
        work_home=home,
        project_id=record["id"],
        remote=remote,
        branch=checkout.branch,
        checkout_id=digest(str(checkout.root) + "\0" + str(checkout.git_dir)),
        workspace_id=workspace.workspace_id,
        execution_id=workspace.execution_id,
    )


class Layers:
    def __init__(self, paths: ProjectPaths):
        self.paths = paths
        assert paths.local_state and paths.project_store and paths.work_home
        self.identity = {
            "project": paths.project_id,
            "checkout": paths.checkout_id,
            "branch": paths.branch,
            "execution": paths.execution_id,
            "workspace": paths.workspace_id,
        }
        self.files = {"project": paths.config}
        self.targets: dict[str, dict] = {}
        for scope, fields in (
            ("branch", ("branch",)),
            ("checkout", ("checkout",)),
            ("local", ("checkout", "branch")),
            ("execution", ("workspace", "execution", "checkout")),
        ):
            if any(not self.identity[k] for k in fields if k != "workspace"):
                continue
            target = {"project": paths.project_id, "scope": scope, **{k: self.identity[k] for k in fields}}
            parent = paths.work_home / "config/projects" / paths.project_id if scope == "branch" else paths.local_state
            file = parent / "overlays" / scope / (fingerprint(target) + ".json")
            outside_checkout(paths.root, file)
            if file.resolve() != file:
                raise ValueError(f"Unsafe overlay path {file}")
            self.targets[scope] = target
            self.files[scope] = file
        outside_checkout(paths.root, paths.config)

    def require(self, scope: str) -> Path:
        if scope not in self.files:
            raise ValueError(
                f"{scope} requires "
                + (
                    "a selected execution"
                    if scope == "execution" and not self.paths.execution_id
                    else "a named branch, HEAD is detached"
                )
            )
        return self.files[scope]

    def read(self, scope: str) -> Values:
        file = self.require(scope)
        if scope == "project":
            return flatten(tomllib.loads(file.read_text()))
        if not file.exists():
            return {}
        try:
            record = json.loads(file.read_text())
            if (
                set(record) != {"target", "changes"}
                or record["target"] != self.targets[scope]
                or not isinstance(record["changes"], list)
            ):
                raise ValueError("wrong identity or format")
            values: Values = {}
            for item in record["changes"]:
                key = item["key"]
                if (
                    set(item) != {"key", "value"}
                    or not isinstance(key, list)
                    or not key
                    or not all(isinstance(k, str) and k for k in key)
                    or tuple(key) in values
                ):
                    raise ValueError("invalid setting")
                values[tuple(key)] = item["value"]
            concrete = {k: v for k, v in values.items() if v is not None}
            if flatten(expand(concrete)) != concrete:
                raise ValueError("use one complete rule per documentation path and one change per setting")
            return values
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Invalid {scope} overlay {file}: {exc}. Repair or clear --scope {scope}") from exc

    def resolve(
        self, overrides: dict[str, Values] | None = None, *, stop: str | None = None
    ) -> tuple[Values, dict[Key, str]]:
        values: Values = {}
        sources = {}
        for scope in self.files:
            if scope == stop:
                break
            changes = overrides[scope] if overrides and scope in overrides else self.read(scope)
            for k, v in changes.items():
                sources[k] = scope
                if v is None:
                    values.pop(k, None)
                else:
                    values[k] = v
        return values, sources

    def load(self) -> ProjectConfig:
        values, sources = self.resolve()
        data = expand(values)
        try:
            config = config_from_data(self.paths.root, data)
            if any(s != "project" for s in sources.values()) and (errors := requirements(config, sources)):
                raise ValueError("; ".join(errors))
        except ValueError as exc:
            raise self.failure(exc, sources) from exc
        return replace(stealth_settings(config), effective_data=expand(runtime_values(config, values)))

    def failure(self, error: Exception, sources: dict[Key, str]) -> ValueError:
        p = self.paths
        owners = {
            ".".join(k): s
            for k, s in sources.items()
            if any(part in ("documentation", "test_review", "canonical_docs", "design_review") for part in k)
        }
        return ValueError(
            f"{p.remote} checkout {p.root} branch {p.branch}: {error}. Restore the file or fix its owning scope: {owners or 'project'}"
        )
