"""Bounded catalog operations. Workers inspect clones, only the coordinator publishes."""

from __future__ import annotations

import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
from contextvars import copy_context
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import tomlkit

from agent_flow.adapters.git import CheckoutInfo
from agent_flow.adapters.structured_review import StructuredReviewAdapter
from agent_flow.catalog import Repository, require_catalog
from agent_flow.catalog_audit import Inventory, inspect_project, references, safe
from agent_flow.catalog_proposals import conflicts, preserve, propose, redacted_diff
from agent_flow.catalog_runs import Selection, diagnostic, envelope, limit, totals
from agent_flow.config_evidence import impact
from agent_flow.documentation import inventory
from agent_flow.models import ProjectPaths
from agent_flow.overlays import flatten
from agent_flow.storage import (
    digest,
    match_project,
    normalize_remote,
    project_registration,
    registered_config,
    state_home,
    work_home,
    write_bytes_atomic,
)
from agent_flow.trunk import Snapshot, TrunkGit, isolated


def read(path: Path) -> bytes | None:
    if path.resolve() != path:
        raise ValueError("Unsafe shared configuration path.")
    return path.read_bytes() if path.exists() else None


@dataclass(frozen=True)
class Saved:
    directory: Path
    target: Path
    registration: bytes | None
    content: bytes | None

    @classmethod
    def load(cls, repo: Repository) -> Saved:
        from agent_flow.storage import project_home, project_key

        home = project_home({"origin": repo.url}, work_home())
        match = match_project(home, {"origin": repo.url})
        directory = match[0] if match else home / "projects" / digest(project_key(normalize_remote(repo.url)))
        target = registered_config(directory)
        return cls(directory, target, read(directory / "project.json"), read(target))

    def paths(self, snapshot: Snapshot) -> ProjectPaths:
        home = self.directory.parent.parent
        return replace(
            ProjectPaths.from_root(snapshot.root),
            mode="stealth",
            config=self.target,
            project_store=self.directory,
            local_state=state_home() / digest(str(home)) / self.directory.name,
            work_home=home,
            project_id=self.directory.name,
            remote=normalize_remote(snapshot.repository.url),
        )


@dataclass
class Candidate:
    snapshot: Snapshot
    saved: Saved
    data: dict

    def publish(self, row: dict, identifier: str) -> None:
        repo = self.snapshot.repository
        checkout = CheckoutInfo(self.snapshot.root, self.snapshot.root / ".git", repo.trunk, {"origin": repo.url})
        content = tomlkit.dumps(self.data).encode()
        target = self.saved.target
        wrote = False
        try:
            with project_registration(checkout) as directory:
                if (
                    directory != self.saved.directory
                    or Saved.load(repo) != self.saved
                    or require_catalog().repositories.get(repo.key) != repo
                ):
                    raise ValueError("Catalog, registration or configuration changed. Retry with fresh inputs.")
                self.snapshot.verify()
                if not row["diff"] and self.saved.registration:
                    row["status"] = "unchanged"
                    return
                if self.saved.content is not None:
                    backup = (
                        directory.parent.parent
                        / "configure-backups"
                        / identifier
                        / directory.name
                        / "agent-flow.config"
                    )
                    if read(backup) is not None:
                        raise ValueError("Backup already exists.")
                    write_bytes_atomic(backup, self.saved.content)
                    row["backup"] = str(backup)
                self.snapshot.publish(target, content, self.saved.content)
                wrote = True
        except BaseException:
            if (
                wrote
                and not self.saved.registration
                and not (self.saved.directory / "project.json").exists()
                and read(target) == content
            ):
                if self.saved.content is None:
                    target.unlink()
                else:
                    write_bytes_atomic(target, self.saved.content)
            raise
        row.update(status="applied", registered=True)


def decode(content: bytes | None, row: dict, embedded: bool = False) -> dict:
    if content is None:
        return {}
    try:
        return tomllib.loads(content.decode())
    except (ValueError, UnicodeError):
        row["findings" if embedded else "errors"].append(
            diagnostic(
                "invalid_configuration",
                "inspect",
                "Invalid TOML in "
                + ("embedded" if embedded else "shared")
                + " agent-flow.config. Repair it and retry.",
            )
        )
        return {}


def problem(row: dict, exc: Exception) -> None:
    phase = row["phase"]
    code = phase + "_failed"
    message = f"Check {phase} inputs and retry."
    if isinstance(exc, TimeoutError):
        code = phase + "_timeout"
        message = f"{phase} timed out. Retry."
    elif isinstance(exc, (ValueError, RuntimeError)):
        message = safe(str(exc))
    row["errors"].append(diagnostic(code, phase, message))
    row["status"] = "failed"


@dataclass
class Worker:
    git: TrunkGit
    adapter: StructuredReviewAdapter
    provider: str | None
    audit: bool
    scan: Inventory

    def prepare(self, repo: Repository, row: dict, stack: ExitStack) -> Candidate | None:
        row.update(errors=[], phase="resolve")
        try:
            snapshot = stack.enter_context(isolated(repo, row, self.git))
            row["phase"] = "inspect"
            saved = Saved.load(repo)
            row["registered"] = bool(saved.registration)
            embedded = snapshot.root / "agent-flow.config"
            row["embedded"] = embedded.is_file()
            if row["embedded"]:
                row["findings"].append(
                    diagnostic(
                        "embedded_precedence",
                        "inspect",
                        "Embedded agent-flow.config wins default discovery. Select stealth explicitly.",
                    )
                )
            data = decode(saved.content, row)
            if row["embedded"]:
                conflicts(data, decode(read(embedded), row, True), row)
            try:
                references(snapshot.root, row)
            except (OSError, ValueError, RuntimeError):
                row["errors"].append(
                    diagnostic(
                        "incomplete_inventory",
                        "references",
                        "Cannot inspect trunk references. Check file access and encoding.",
                    )
                )
            if self.audit:
                self.audit_project(snapshot, saved, data, row)
                return None
            return self.configure(snapshot, saved, data, row)
        except Exception as exc:
            problem(row, exc)
            if row["phase"] in ("provider", "validate") and not row["coverage"]:
                try:
                    inspect_project(snapshot.root, data, row, self.scan)
                except (ValueError, OSError, RuntimeError):
                    row["errors"].append(
                        diagnostic("incomplete_inventory", "inventory", "Could not inspect saved configuration.")
                    )
            return None

    def audit_project(self, snapshot: Snapshot, saved: Saved, data: dict, row: dict) -> None:
        if not saved.registration or saved.content is None:
            row["errors"].append(
                diagnostic(
                    "missing_registration" if not saved.registration else "missing_configuration",
                    "inspect",
                    "Missing stealth registration or configuration. Run configure --all for this repository.",
                )
            )
        row["phase"] = "inventory"
        inspect_project(snapshot.root, data, row, self.scan)
        if not row["errors"]:
            row["status"] = "audited"

    def configure(self, snapshot: Snapshot, saved: Saved, data: dict, row: dict) -> Candidate | None:
        row["phase"] = "provider"
        proposal = propose(snapshot, data, self.provider, self.adapter, row)
        if proposal is None:
            inspect_project(snapshot.root, data, row, self.scan)
            return None
        row["phase"] = "validate"
        merged = preserve(data, proposal, snapshot.root)
        row["diff"] = redacted_diff(data, merged)
        inspect_project(snapshot.root, merged, row, self.scan)
        if row["errors"]:
            return None
        snapshot.verify()
        row["impact"] = impact(saved.paths(snapshot), {saved.target: flatten(merged)})
        return Candidate(snapshot, saved, merged)


def run(
    operation: str,
    selection: Selection,
    git: TrunkGit,
    adapter: StructuredReviewAdapter,
    progress: Callable[[str], None],
    *,
    provider: str | None = None,
    dry: bool = False,
    retry: str | None = None,
    workers: tuple[str, ...] = (),
    scan: Inventory = inventory,
    invalid: bool = False,
) -> dict:
    report = envelope(operation, dry)
    try:
        if invalid:
            raise ValueError("Use --all with catalog options only.")
        count = limit(workers)
        repos = selection.start(report, retry)
        if retry is not None:
            progress(f"Retry of {report['retry_of']}: " + (", ".join(r.key for r in repos) or "nothing to retry"))
        if repos:
            worker = Worker(git, adapter, provider, operation == "audit", scan)
            coordinate(report, selection, worker, repos, count, progress)
    except (Exception, KeyboardInterrupt) as exc:
        phase = "run" if report["run_id"] else "selection"
        message = (
            safe(str(exc))
            if isinstance(exc, (ValueError, RuntimeError))
            else "Run interrupted or storage unavailable. Check the work home and retry."
        )
        report["errors"].append(diagnostic(phase + "_failed", phase, message))
    return totals(report)


def coordinate(
    report: dict,
    selection: Selection,
    worker: Worker,
    repos: list[Repository],
    count: int,
    progress: Callable[[str], None],
) -> None:
    with ExitStack() as cleanup, ThreadPoolExecutor(max_workers=min(count, len(repos))) as pool:
        futures = {}
        for i, repo in enumerate(repos):
            stack = cleanup.enter_context(ExitStack())
            row: dict = dict(report["results"][i], findings=[], coverage=[])
            future = pool.submit(copy_context().run, worker.prepare, repo, row, stack)
            futures[future] = (i, row, stack)
        for future in as_completed(futures):
            i, row, stack = futures[future]
            try:
                candidate = future.result()
                if candidate and report["dry_run"]:
                    row["status"] = "validated"
                elif candidate:
                    row["phase"] = "publish"
                    candidate.publish(row, report["run_id"])
            except KeyboardInterrupt:
                row["status"] = "failed"
                row["errors"].append(diagnostic("interrupted", row["phase"], "Run interrupted. Retry this repository."))
                report["results"][i] = row
                selection.save(report)
                raise
            except Exception as exc:
                problem(row, exc)
            finally:
                stack.close()
            report["results"][i] = row
            selection.save(report)
            progress(f"{row['repository']}: {row['status']}")
