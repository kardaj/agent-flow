"""Resolve document registrations and their review scope."""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from uuid import uuid4

from agent_flow.adapters.agent_cli import AgentCliInvocation
from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.doc_refs import DOC_TYPES, _checkout_files, validate_docs
from agent_flow.models import ComponentConfig, ProjectConfig, ProjectPaths
from agent_flow.review_schema import (
    TEXT,
    TEXTS,
    ReportViolations,
    array_schema,
    enum_schema,
    object_schema,
    validate_report_schema,
)

LABELS = {"canonical", "architecture", "testing", "design", "behavior"}
ROLES = {"reference", "guide", "plan", "standard", "usage-example", "index", "record"}
Row = dict[str, Any]

IMPLEMENTATION_FIELDS = {
    "inspection": enum_schema("complete", "incomplete"),
    "findings": array_schema(object_schema(location=TEXT, problem=TEXT, evidence=TEXT, correction=TEXT)),
}


def validate_implementation_assessment(value: Row) -> None:
    """Check a schema-valid documentation pass before combining the independent verdicts."""
    violations = []
    if not value["report"].strip():
        violations.append("report must contain a narrative")
    for index, finding in enumerate(value["findings"]):
        for field, detail in finding.items():
            if not detail.strip():
                violations.append(f"findings[{index}].{field} must not be blank")
    if value["inspection"] == "complete":
        expected = "needs work" if value["findings"] else "ready"
        if value["readiness"] != expected:
            violations.append(
                f"complete inspection with {len(value['findings'])} findings requires {expected}, got {value['readiness']}"
            )
    if violations:
        raise ReportViolations("documentation-review", violations)


def files(root: Path, errors: list[OSError] | None = None) -> set[str]:
    git = SubprocessGitAdapter(root)
    return _checkout_files(root, git, git.checkout_info(), errors)


def validate_rule(root: Path, pattern: str, rule: Row, key: str) -> None:
    from agent_flow.config import ConfigError, validate_source_containment

    validate_source_containment(root, pattern, key)
    if str(Path(pattern)) != pattern or pattern == "." or not isinstance(rule, dict):
        raise ConfigError(key, f"Invalid {key} entry {pattern!r}")
    if rule.get("exclude") is not True or len(rule) != 1:
        label = rule.get("label")
        if (
            rule.keys() - {"role", "label", "format"}
            or ("format" in rule and rule["format"] != "openapi")
            or not isinstance(rule.get("role"), str)
            or rule["role"] not in ROLES
            or ("label" in rule and (not isinstance(label, str) or label not in LABELS))
        ):
            raise ConfigError(key, f"Invalid {key} role, label, format or exclusion for {pattern}")


def review_jobs(owner: ProjectConfig | ComponentConfig) -> dict[str, list[str]]:
    jobs: dict[str, list[str]] = {}
    if test := owner.test_review:
        jobs[test.checklist_path] = ["test checklist: " + (test.checklist_section or "whole file")]
    if design := owner.design_review:
        for lens, paths in [
            ("shared", design.docs),
            ("taste", design.taste_docs),
            ("alignment", design.alignment_docs),
        ]:
            for path in paths:
                jobs.setdefault(path, []).append("design " + lens)
    return jobs


def resolve(root: Path, data: Row, scope: str, *, partial: bool = False) -> dict[str, Row]:
    from agent_flow.config import ConfigError

    rules = data.get("documentation", {})
    key = scope + "documentation"
    if not isinstance(rules, dict) or ("documentation" in data and "canonical_docs" in data):
        raise ConfigError(
            key,
            f"{key} must be a table replacing legacy canonical_docs. Preserve roles and review jobs and migrate the owning scope before adding map overlays.",
        )
    matches: dict[str, list[str]] = {}
    inventory = files(root) if rules else set()
    for pattern, rule in rules.items():
        try:
            validate_rule(root, pattern, rule, key)
        except ConfigError:
            if not partial:
                raise
            continue
        if any(c in pattern for c in "*?["):
            try:
                for candidate in root.glob(pattern):
                    relative = candidate.relative_to(root).as_posix()
                    if relative in inventory:
                        matches.setdefault(relative, []).append(pattern)
            except ValueError as exc:
                raise ConfigError(key, str(exc)) from exc
        else:
            matches.setdefault(pattern, []).append(pattern)
    return _resolve_matches(matches, rules, key, partial)


def _resolve_matches(matches: dict[str, list[str]], rules: Row, key: str, partial: bool) -> dict[str, Row]:
    from agent_flow.config import ConfigError

    result = {}
    for path, patterns in sorted(matches.items()):
        winner = path if path in patterns else patterns[0]
        rule = rules[winner]
        if (
            path not in patterns
            and len({(rules[p].get("role"), rules[p].get("label"), rules[p].get("format")) for p in patterns}) > 1
        ):
            if partial:
                result[path] = {**unmapped(), "status": "uninspected"}
                continue
            raise ConfigError(key, f"Conflicting {key} mappings for {path}: {patterns}")
        result[path] = {
            "role": rule.get("role"),
            **({"format": rule["format"]} if "format" in rule else {}),
            "label": rule.get("label"),
            "status": "excluded" if rule.get("exclude") else "mapped",
            "rules": [winner, *[p for p in patterns if p != winner]],
        }
    return result


def groups(entries: dict[str, Row]) -> dict[str, tuple[str, ...]]:
    labels: dict[str, list[str]] = {}
    for path, row in entries.items():
        if label := row["label"]:
            labels.setdefault(label, []).append(path)
    return {k: tuple(v) for k, v in labels.items()}


def source_example(path: str) -> bool:
    source = Path(path)
    return bool({"examples", "example", "samples"} & set(source.parts[:-1])) and source.suffix.lower() in {
        ".py",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".swift",
        ".go",
        ".rb",
        ".rs",
        ".java",
        ".sh",
        ".kt",
        ".ipynb",
    }


def packaging_file(path: str) -> bool:
    name = Path(path).name.lower()
    return (
        name
        in {
            "pyproject.toml",
            "setup.cfg",
            "setup.py",
            "manifest.in",
            "uv.lock",
            "poetry.lock",
            "pipfile",
            "pipfile.lock",
            "package.json",
            "package-lock.json",
            "yarn.lock",
            "pnpm-lock.yaml",
            "bun.lock",
            "cargo.toml",
            "cargo.lock",
            "package.swift",
            "package.resolved",
        }
        or name.startswith("requirements")
        and name.endswith((".txt", ".in"))
    )


def registrations(config: ProjectConfig) -> list[Row]:
    """Describe configured sources and jobs without walking unrelated checkout files."""
    rows = []
    owners: dict[str, ProjectConfig | ComponentConfig] = {"repository": config}
    owners.update({f"component:{key}": item for key, item in config.components.items()})
    for scope, owner in owners.items():
        entries = dict(owner.documentation)
        for label, paths in owner.canonical_docs.items():
            for path in paths:
                if path not in owner.documentation:
                    legacy = entries.setdefault(path, {"role": None, "label": None, "status": "mapped", "rules": []})
                    legacy["rules"].append("canonical_docs." + label)
        jobs = review_jobs(owner)
        for path in sorted(entries.keys() | jobs.keys()):
            rows.append(
                dict(
                    path=path,
                    scope=scope,
                    jobs=jobs.get(path, []),
                    selection_reasons=[],
                    **entries.get(path, unmapped()),
                )
            )
    return rows


def authorities(config: ProjectConfig, *, include_jobs: bool = True) -> list[Row]:
    """Include legacy registrations and explicit jobs, even without a primary label."""
    return [
        row
        for row in registrations(config)
        if row["label"] or (include_jobs and row["jobs"]) or (row["status"] == "mapped" and row["role"] is None)
    ]


def inventory(config: ProjectConfig, errors: list[OSError] | None = None) -> list[Row]:
    rows = registrations(config)
    pages = {p for p in files(config.paths.root, errors) if Path(p).suffix.lower() in DOC_TYPES or source_example(p)}
    pages.difference_update(row["path"] for row in rows)
    for path in sorted(pages):
        scopes = [f"component:{k}" for k, c in config.components.items() if Path(path).is_relative_to(c.path)]
        for scope in scopes or ["repository"]:
            rows.append(dict(path=path, scope=scope, jobs=[], selection_reasons=[], **unmapped()))
    return rows


def unmapped() -> Row:
    return {"role": None, "label": None, "status": "unmapped", "rules": []}


def _documented_paths(root: Path, row: Row) -> set[str]:
    """Resolve checkout paths and document-relative links as cross-component evidence."""
    source = root / row["path"]
    if row["status"] != "mapped" or row["role"] == "record" or not source.is_file():
        return set()
    if not source.resolve().is_relative_to(root.resolve()):
        return set()
    text = source.read_text(encoding="utf-8", errors="replace")
    paths = set()
    for match in re.finditer(r"`([^`\n]+)`|\]\(([^)#\n]+)|([\w./-]+/[\w./-]+)", text):
        literal, link, plain = match.groups()
        target = unquote(literal or link or plain)
        if "://" in target:
            continue
        if not link or target.startswith("/"):
            paths.add(posixpath.normpath(target.lstrip("/")))
        if not target.startswith("/"):
            paths.add(posixpath.normpath(str(Path(row["path"]).parent / target)))
    return paths


def _local_reasons(row: Row, change: str) -> list[str]:
    path = row["path"]
    scope = row["scope"]
    if row["status"] == "unmapped":
        return [f"{scope} via {job}" for job in row["jobs"]]
    if row["status"] != "mapped" or (row["role"] == "record" and not row["label"]):
        return []
    if path.startswith("changes/briefs/") and row["role"] == "plan":
        return []
    parent = Path(path).parent
    if Path(path).stem.lower() == "readme" and parent != Path(".") and not Path(change).is_relative_to(parent):
        return []
    if row["role"] == "usage-example" and packaging_file(change):
        return []
    return [f"{scope} guidance via {row['rules'][0]}"]


def _matches(config: ProjectConfig, row: Row, changes: list[str]) -> dict[str, list[str]]:
    path = row["path"]
    scope = row["scope"]
    matches: dict[str, list[str]] = {}
    documented = None
    for change in changes:
        if change == path:
            matches.setdefault("changed document", []).append(change)
            continue
        if scope != "repository" and not Path(change).is_relative_to(config.components[scope.split(":", 1)[1]].path):
            if documented is None:
                documented = _documented_paths(config.paths.root, row)
            if change in documented:
                reason = f"{scope} dependency named in {path} via {row['rules'][0]}"
                matches.setdefault(reason, []).append(change)
            continue
        for reason in _local_reasons(row, change):
            matches.setdefault(reason, []).append(change)
    return matches


def select(config: ProjectConfig, rows: list[Row], changes: list[str], *, change_sets: Row) -> list[Row]:
    selected = []
    shared = {tuple(changes): "changes"}

    def describe(document: str, reason: str, paths: list[str]) -> str:
        if len(paths) == 1:
            return f"{paths[0]}: {reason}"
        # A changed document has its own reason. Share the underlying scope even when
        # each document omits a different path from the same guidance assignment.
        exception = ""
        if document in changes:
            included = set(paths) | {document}
            paths = [path for path in changes if path in included]
            exception = " except this document"
        key = tuple(paths)
        if key not in shared:
            name = f"set{len(shared)}"
            change_sets[name] = paths
            shared[key] = f"change_sets.{name}"
        return f"All paths in {shared[key]}{exception}: {reason}"

    for row in rows:
        path = row["path"]
        matches = _matches(config, row, changes)
        reasons = [describe(path, reason, paths) for reason, paths in matches.items()]
        if reasons:
            selected.append(dict(row, selection_reasons=reasons))
    return selected


def _mentions(objective: str, term: str) -> bool:
    return term != "." and bool(re.search(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", objective, re.I))


def workspace_objective_entries(config: ProjectConfig, objective: str) -> dict[str, list[Row]]:
    assert config.workspace
    members = config.workspace.members
    named = {m.member.name for m in members if _mentions(objective, m.member.name)}
    if not named:
        named = {
            m.member.name
            for m in members
            if m.config
            and any(
                _mentions(objective, key) or _mentions(objective, component.path)
                for key, component in m.config.components.items()
            )
        }
    result = {}
    for member in members:
        name = member.member.name
        if not member.config or (named and name not in named):
            continue
        reason = f"objective names {name} or its component" if named else "workspace objective"
        result[name] = [
            dict(row, selection_reasons=[f"{reason}: {row['scope']} via {', '.join(row['rules'])}"])
            for row in objective_entries(member.config, objective)
            if not member.owns_workflow_path(row["path"])
        ]
    return result


def objective_entries(config: ProjectConfig, objective: str, *, behavior_only: bool = False) -> list[Row]:
    """Narrow scoped candidates only when the request actually identifies a component."""
    if behavior_only:
        # Unmigrated authorities have no role or primary label. Their group
        # names alone cannot determine whether they own a behavior contract.
        rows = [r for r in authorities(config, include_jobs=False) if r["label"] in (None, "behavior")]
    else:
        rows = inventory(config)
    named = {
        f"component:{key}"
        for key, component in config.components.items()
        if _mentions(objective, key) or _mentions(objective, component.path)
    }
    return [
        row
        for row in rows
        if row["path"] in objective
        or (
            row["status"] == "mapped"
            and (not named or row["scope"] == "repository" or row["scope"] in named)
            and (row["label"] or row["role"] != "record")
            and (behavior_only or not row["path"].startswith("changes/briefs/"))
        )
    ]


def inspect_map(config: ProjectConfig, changed: str | None) -> Row:
    from agent_flow.config import validate_source_containment

    errors: list[OSError] = []
    rows = inventory(config, errors)
    if changed is not None:
        validate_source_containment(config.paths.root, changed, "--changed")
        rows = select(config, rows, [changed], change_sets={})
    limitations = [str(error) for error in errors]
    failed = {error.filename for error in errors}
    for row in rows:
        path = config.paths.root / row["path"]
        if row["status"] == "excluded" or str(path) in failed:
            continue
        try:
            if not path.is_file():
                limitations.append(f"Missing file: {row['path']}")
        except OSError as error:
            limitations.append(str(error))
    return {"entries": rows, "limitations": limitations}


def _comparison_paths(
    config: ProjectConfig, base: str | None, scope: Row | None, limitations: list[str]
) -> list[str] | None:
    if scope is not None:
        if "head" not in scope:
            return None
        return sorted({name for group in ("committed", "staged", "unstaged", "untracked") for name in scope[group]})
    git = SubprocessGitAdapter(config.paths.root)
    checkout = git.checkout_info()
    if not checkout:
        return None
    from agent_flow.doc_refs import _base_commit

    try:
        _, commit = _base_commit(git, checkout, base)
    except ValueError as exc:
        limitations.append(str(exc))
        commit = git.ref("HEAD")
    return git.changed_paths(commit) if commit else sorted(files(config.paths.root))


def affected(
    config: ProjectConfig,
    base: str | None = None,
    *,
    scope: Row | None = None,
    unconfigured_member: bool = False,
    retain_changes: bool = False,
    workflow_path: Callable[[str], bool] | None = None,
) -> Row:
    missing_baseline = scope is not None and not scope["base"]
    base = (scope["base"] or "HEAD") if scope is not None else base
    limitations: list[str] = []
    changes = _comparison_paths(config, base, scope, limitations)
    if changes is None:
        return {}
    rows = inventory(config)
    if workflow_path:
        rows = [row for row in rows if not workflow_path(row["path"])]
        changes = [p for p in changes if not workflow_path(p)]
    elif not unconfigured_member:
        changes = [p for p in changes if not p.startswith(("changes/current/", "changes/briefs/.gates/"))]
    fallback = [row for row in rows if row["status"] == "mapped"] if missing_baseline else []
    if not changes and not limitations and not fallback:
        return {}
    refs: Row = (
        {"limitations": limitations.copy(), "findings": []} if limitations else references(config, base, workflow_path)
    )
    change_sets: Row = {}
    candidates = select(config, rows, changes, change_sets=change_sets)
    if fallback:
        limitations.append("No reliable baseline. Inspect mapped guidance against the brief and local history.")
        selected = {(r["path"], r["scope"]) for r in candidates}
        candidates.extend(
            dict(row, selection_reasons=["Baseline unavailable"])
            for row in fallback
            if (row["path"], row["scope"]) not in selected
        )
    if unconfigured_member:
        limitations.append("Member has no documentation configuration")
        candidates.extend(
            dict(row, selection_reasons=["Unconfigured member: inspect local guidance for changed behavior"])
            for row in rows
            if row["path"] not in changes
        )
    paths = {r["path"] for r in rows}
    candidates.extend(
        {"path": path, "status": "removed", "selection_reasons": ["deleted or renamed"]}
        for path in changes
        if path not in paths and Path(path).suffix.lower() in DOC_TYPES
    )
    refs["findings"] = [
        f for f in refs["findings"] if f["introduced"] or f["source"] in changes or f["target"].split("#")[0] in changes
    ]
    if (
        not retain_changes
        and not candidates
        and not limitations
        and not refs.get("limitations")
        and not any(f["blocking"] for f in refs["findings"])
    ):
        return {}
    return {
        "changes": changes,
        "change_sets": change_sets,
        "entries": candidates,
        "references": refs,
        "limitations": limitations,
    }


def inspection_gaps(config: ProjectConfig, evidence: Row) -> list[str]:
    """Surface failed comparisons and scans even when a reviewer reports complete coverage."""
    contexts = evidence if config.workspace else {str(config.paths.root): evidence}
    gaps: list[str] = []
    for root, data in contexts.items():
        refs = data["references"]
        gaps.extend(f"{root}: {reason}" for reason in refs.get("limitations", []))
        gaps.extend(
            f"{root}/{item['source']}: {item['reason']}" for item in refs["findings"] if item["kind"] == "scan_error"
        )
    return gaps


def _document_impact(root: Path, entry: Row, changes: set[str], modules: set[str]) -> bool:
    """Repository-wide guidance is always context, but may be unaffected by the diff."""
    path = Path(entry["path"])
    if entry["path"] in changes or entry["scope"] != "repository":
        return True
    if path.stem.lower() == "readme" and path.parent != Path("."):
        return True  # Selection already checked the module boundary.
    if changes.intersection(_documented_paths(root, entry)):
        return True
    source = root / path
    if not source.is_file() or not source.resolve().is_relative_to(root.resolve()):
        return False
    identifiers = set(re.findall(r"[\w-]+", source.read_text(encoding="utf-8", errors="replace")))
    return bool(modules.intersection(identifiers | {path.stem}))


def _implementation_evidence(config: ProjectConfig, data: Row) -> Row:
    if not data or data["limitations"] or data["references"].get("limitations"):
        return data
    if any(item["blocking"] for item in data["references"]["findings"]):
        return data
    changes = set(data["changes"])
    modules = {Path(path).stem for path in changes if not packaging_file(path)}
    if any(_document_impact(config.paths.root, entry, changes, modules) for entry in data["entries"]):
        return data
    return {}


def inventory_text(payload: Any, directory: Path | None, count: int, job: AgentCliInvocation | None = None) -> str:
    """Keep previews self-contained. Large launch inventories live through report repair."""
    text = json.dumps(payload)
    if directory is None or len(text) <= 128 * 1024:
        return text
    path = directory / f"documentation-{uuid4().hex}.json"
    if job and job.review_view:
        text = job.review_view.redirect(text)
    path.write_text(text, encoding="utf-8")
    return (
        f"Documentation inventory ({count} entries) in {path}. Read the complete JSON in chunks as needed. "
        "Resolve selection reasons against changes and change_sets in the same inventory. "
        "If any required evidence is inaccessible, report incomplete inspection and block readiness."
    )


def review_evidence(job: AgentCliInvocation, target: Path | None, evidence: Row) -> str:
    maps = [evidence] if "entries" in evidence else evidence.values()
    payload = {"target": str(target) if target else None, "map": evidence}
    return inventory_text(payload, job.inventory_dir, sum(len(data["entries"]) for data in maps), job)


def inspection_guidance(rows: Iterable[Row]) -> str:
    from agent_flow.templates import render_template

    if any(
        row.get("format") == "openapi"
        and row.get("coverage") != "excluded"
        and (row.get("coverage") != "context" or row.get("disposition_required"))
        for row in rows
    ):
        return "\n" + render_template("partials/openapi-inspection.md.j2", {}) + "\n"
    return ""


def review_context(config: ProjectConfig) -> Row:
    if config.workspace:
        result = {}
        for member in config.workspace.members:
            member_config = member.config or ProjectConfig(
                name=member.member.name, flavor="", paths=ProjectPaths.from_root(member.root)
            )
            data = affected(
                member_config, unconfigured_member=member.config is None, workflow_path=member.owns_workflow_path
            )
            if _implementation_evidence(member_config, data):
                result[str(member.root)] = data
        return result
    return _implementation_evidence(config, affected(config))


def references(
    config: ProjectConfig, base: str | None = None, workflow_path: Callable[[str], bool] | None = None
) -> Row:
    try:
        return validate_docs(config.paths, base, workflow_path=workflow_path)
    except (ValueError, RuntimeError, OSError) as exc:
        return {"limitations": [str(exc)], "findings": []}


def standalone_evidence(config: ProjectConfig) -> tuple[list[Row], Row]:
    """Retain inventory failures even if the later reference scan succeeds."""
    errors: list[OSError] = []
    rows = inventory(config, errors)
    refs = references(config)
    if errors:
        reported = {f["source"] for f in refs["findings"] if f["kind"] == "scan_error"}
        refs.setdefault("limitations", []).extend(
            str(error)
            for error in errors
            if str(Path(error.filename or config.paths.root).relative_to(config.paths.root)) not in reported
        )
    return rows, refs


FINDING = object_schema(
    category=enum_schema("uncategorized", "missing-file", "missing-guidance", "migration", "content", "needs-sorting"),
    scope=TEXT,
    location=TEXT,
    evidence=TEXT,
    next_action=TEXT,
    verification=TEXT,
)
SCHEMA = object_schema(summary=TEXT, findings=array_schema(FINDING), limitations=TEXTS, uninspected=TEXTS)


def _coverage_groups(rows: list[Row]) -> dict[tuple[str, str], list[str]]:
    grouped: dict[tuple[str, str], list[str]] = {}
    legacy: dict[str, list[str]] = {}
    for row in rows:
        if row["status"] == "unmapped":
            grouped.setdefault((row["scope"], "uncategorized"), []).append(row["path"])
        elif row["status"] == "mapped" and row["role"] is None:
            legacy.setdefault(row["scope"], []).append(row["path"])
    if len(legacy) == 1:
        scope, paths = next(iter(legacy.items()))
        grouped[scope, "migration"] = paths
    elif legacy:
        grouped["repository", "migration"] = [f"{scope}: {path}" for scope, paths in legacy.items() for path in paths]
    return grouped


def mechanical_findings(rows: list[Row], refs: Row) -> list[Row]:
    findings = []
    grouped = _coverage_groups(rows)
    for (scope, category), paths in grouped.items():
        findings.append(
            {
                "category": category,
                "scope": scope,
                "location": ", ".join(sorted(set(paths))),
                "evidence": "Legacy document groups" if category == "migration" else "No classification",
                "next_action": "agent-flow agent prompt configure"
                + (
                    " — inspect example sources for role usage-example"
                    if any(source_example(path) for path in paths)
                    else ""
                ),
                "verification": "Check docs map and representative --changed paths",
            }
        )
    for issue in refs["findings"]:
        if issue["blocking"] and issue["kind"] != "scan_error":
            findings.append(
                {
                    "category": "missing-file" if issue["reason"] == "missing path" else "content",
                    "scope": issue.get("scope", "repository"),
                    "location": f"{issue['source']}:{issue['line']}",
                    "evidence": json.dumps(issue),
                    "next_action": "Check for a replacement and correct the reference",
                    "verification": "agent-flow agent validate docs",
                }
            )
    return findings


def merge_findings(provider: list[Row], mechanical: list[Row]) -> list[Row]:
    findings = list(provider)
    for issue in mechanical:
        matches = [
            f
            for f in findings
            if f["category"] == issue["category"] and (issue["category"] == "migration" or f["scope"] == issue["scope"])
        ]
        if issue["category"] in {"migration", "uncategorized"}:
            # Inventory owns coverage. Keep the reviewer's advice tied to the paths it assessed.
            for detail in matches:
                findings.remove(detail)
                for field in ("evidence", "next_action", "verification"):
                    note = detail[field]
                    if field == "next_action":
                        note = note.removeprefix("agent-flow agent prompt configure").lstrip(" —")
                    if note and note != issue[field]:
                        issue[field] += f"\n{detail['location']}: {note}"
            findings.append(issue)
        elif not any(f["location"] == issue["location"] for f in matches):
            findings.append(issue)
    return findings


def report(value: Row, rows: list[Row], refs: Row) -> Row:
    validate_report_schema(value, SCHEMA, label="documentation review")
    limitations = value["limitations"] + refs.get("limitations", [])
    findings = merge_findings(value["findings"], mechanical_findings(rows, refs))
    limitations.extend(f["source"] + ": " + f["reason"] for f in refs["findings"] if f["kind"] == "scan_error")
    uninspected = dict.fromkeys(value["uninspected"])
    excluded_only = {row["path"] for row in rows if row["status"] == "excluded"} - {
        row["path"] for row in rows if row["status"] != "excluded"
    }
    limitations.extend("Uninspected: " + path for path in uninspected if path not in excluded_only)
    coverage = []
    exclusions = []
    for row in rows:
        path = row["path"]
        status = row["status"]
        if status == "excluded":
            exclusions.append({"path": path, "scope": row["scope"], "rule": row["rules"][0]})
        elif path in uninspected:
            status = "uninspected"
        coverage.append({"path": path, "scope": row["scope"], "status": status})
    return {
        "schema_version": 1,
        "status": "incomplete" if limitations else "needs work" if findings else "clean",
        "summary": value["summary"],
        "findings": findings,
        "coverage": coverage,
        "exclusions": exclusions,
        "limitations": limitations,
    }


def human(result: Row) -> str:
    lines = [
        result["status"],
        result["summary"],
        f"Coverage: {len(result['coverage'])} paths, {len(result['exclusions'])} exclusions",
    ]
    lines.extend("Excluded {scope} {path} via {rule}".format(**item) for item in result["exclusions"])
    lines.extend(result["limitations"])
    repairs = []
    for item in result["findings"]:
        line = "{scope} {location} ({category}): {evidence} — {next_action}. Verify: {verification}".format(**item)
        if item["category"] in {"migration", "uncategorized"}:
            repairs.append(line.replace("agent-flow agent prompt configure", "").strip())
        else:
            lines.append(line)
    if repairs:
        lines.extend(["agent-flow agent prompt configure", *repairs])
    return "\n".join(lines)
