"""Catalog selection and durable, filter-specific retry records."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from agent_flow.adapters.clock import Clock, SystemClock
from agent_flow.adapters.git import SubprocessGitAdapter, github_repository
from agent_flow.catalog import Repository, require_catalog
from agent_flow.storage import digest, work_home, write_json

STATUSES = ("applied", "unchanged", "validated", "audited", "failed")


def diagnostic(code: str, phase: str, message: str) -> dict:
    return {"code": code, "phase": phase, "message": message}


def outcome(repo: Repository) -> dict:
    return {
        "repository": repo.key,
        "trunk": repo.trunk,
        "revision": None,
        "status": "failed",
        "diff": None,
        "backup": None,
        "coverage": [],
        "findings": [],
        "errors": [diagnostic("incomplete", "prepare", "Run interrupted. Retry this repository.")],
        "registered": None,
        "embedded": None,
        "impact": None,
    }


def totals(report: dict) -> dict:
    counts = Counter(row["status"] for row in report["results"])
    report["totals"] = {"selected": len(report["results"]), **{s: counts[s] for s in STATUSES}}
    report["ok"] = not (counts["failed"] or report["errors"])
    return report


def envelope(operation: str, dry: bool) -> dict:
    return totals(
        {
            "schema_version": 1,
            "operation": operation,
            "dry_run": dry,
            "run_id": None,
            "retry_of": None,
            "results": [],
            "errors": [],
        }
    )


def limit(values: tuple[str, ...]) -> int:
    if len(values) > 1 or (values and (not re.fullmatch("[0-9]+", values[0]) or int(values[0]) < 1)):
        raise ValueError(f"--workers must be a positive integer supplied once. Received {values}")
    return int(values[0]) if values else 4


@dataclass(frozen=True)
class Selection:
    org: tuple[str, ...]
    repo: tuple[str, ...]
    clock: Clock = SystemClock()

    @property
    def filters(self) -> dict:
        return {"org": sorted(set(self.org)), "repo": sorted(set(self.repo))}

    @property
    def directory(self) -> Path:
        directory = work_home() / "configure-runs" / digest(json.dumps(self.filters))
        if directory.resolve() != directory:
            raise ValueError("Unsafe configure history directory.")
        return directory

    def targets(self, retry: str | None) -> tuple[list[Repository], str | None]:
        catalog = require_catalog().repositories
        check_home(work_home(), catalog)
        orgs = set(self.org)
        names = set(self.repo)
        unknown = (orgs - {k.split("/")[0] for k in catalog}) | (names - set(catalog))
        if unknown:
            raise ValueError(f"Unknown catalog selectors: {sorted(unknown)}")
        selected = [
            catalog[k] for k in sorted(catalog) if (not orgs or k.split("/")[0] in orgs) and (not names or k in names)
        ]
        if not selected:
            raise ValueError(f"Empty catalog intersection for {self.filters}")
        if retry is None:
            return selected, None
        prior = self.previous(retry)
        failed = {row["repository"] for row in prior["results"] if row["status"] == "failed"}
        if failed - {r.key for r in selected}:
            raise ValueError(f"Failed repositories no longer match catalog for {prior['run_id']}")
        return [r for r in selected if r.key in failed], prior["run_id"]

    def previous(self, retry: str) -> dict:
        directory = self.directory
        requested = retry or "latest"
        try:
            if retry and not re.fullmatch(r"[0-9]+-[a-f0-9]{32}", retry):
                raise ValueError
            path = directory / (retry + ".json") if retry else max(directory.glob("*.json"))
            if path.is_symlink():
                raise ValueError
            data = json.loads(path.read_bytes())
            if not self.valid(data, path.stem):
                raise ValueError
            return data
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValueError(
                f"Missing, mismatched or unreadable configure run {requested} for {self.filters}. Only actual matching runs can be retried."
            ) from exc

    def valid(self, data: dict, identifier: str) -> bool:
        rows = data["results"]
        return (
            valid_summary(data)
            and data["run_id"] == identifier
            and data["operation"] == "configure"
            and data["dry_run"] is False
            and data["filters"] == self.filters
            and isinstance(rows, list)
            and all(valid_result(r) for r in rows)
            and len({r["repository"] for r in rows}) == len(rows)
        )

    def start(self, report: dict, retry: str | None) -> list[Repository]:
        repos, prior = self.targets(retry)
        report.update(
            run_id=f"{int(self.clock.now().timestamp() * 1_000_000):020d}-{uuid4().hex}",
            retry_of=prior,
            filters=self.filters,
            results=[outcome(r) for r in repos],
        )
        self.save(report)
        return repos

    def save(self, report: dict) -> None:
        totals(report)
        if report["operation"] == "configure" and not report["dry_run"]:
            write_json(self.directory / (report["run_id"] + ".json"), report)


def check_home(home: Path, catalog: dict[str, Repository]) -> None:
    """A work repository may be a checkout itself, but never a catalog source."""
    existing = next(p for p in (home, *home.parents) if p.exists())
    git = SubprocessGitAdapter(existing)
    checkout = git.checkout_info()
    if checkout is None:
        return
    if checkout.root != home or any(
        github_repository(git.remote_url(name) or url) in catalog for name, url in checkout.remotes.items()
    ):
        raise ValueError("Select a dedicated work home outside the source checkout.")


def diagnostics_valid(items: list) -> bool:
    return isinstance(items, list) and all(
        isinstance(item, dict)
        and set(item) == {"code", "phase", "message"}
        and all(isinstance(v, str) for v in item.values())
        for item in items
    )


def coverage_valid(entries: list) -> bool:
    return isinstance(entries, list) and all(
        isinstance(entry, dict)
        and isinstance(entry["path"], str)
        and isinstance(entry["scope"], str)
        and entry["status"] in ("mapped", "unmapped", "excluded", "uninspected")
        for entry in entries
    )


def valid_result(row: dict) -> bool:
    return (
        isinstance(row, dict)
        and isinstance(row["repository"], str)
        and isinstance(row["trunk"], str)
        and row["status"] in ("failed", "applied", "unchanged")
        and all(row[k] is None or isinstance(row[k], str) for k in ("revision", "diff", "backup"))
        and diagnostics_valid(row["errors"])
        and diagnostics_valid(row["findings"])
        and bool(row["errors"]) == (row["status"] == "failed")
        and coverage_valid(row["coverage"])
    )


def valid_summary(data: dict) -> bool:
    summary = totals(dict(data))
    return (
        type(data["schema_version"]) is int
        and data["schema_version"] == 1
        and diagnostics_valid(data["errors"])
        and data["ok"] is summary["ok"]
        and (data["retry_of"] is None or isinstance(data["retry_of"], str))
        and data["totals"] == summary["totals"]
        and all(type(v) is int for v in data["totals"].values())
    )
