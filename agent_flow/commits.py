"""Commit orchestration and catalog-based branch protection."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from agent_flow.adapters.commit_subject import SubjectGenerator
from agent_flow.adapters.git import CheckoutInfo, SubprocessGitAdapter, github_repository
from agent_flow.adapters.git_write import GitWriter
from agent_flow.catalog import Catalog, Repository
from agent_flow.compliance import Check, Inputs, PushChecks, diagnostic, publication
from agent_flow.storage import normalize_remote
from agent_flow.workspace_records import Workspace
from agent_flow.workspaces import require_member_checkout


@dataclass(frozen=True)
class CommitTarget:
    checkout: CheckoutInfo
    remote: str | None
    repository: Repository | None = None
    verify_remote_identity: bool = False


@dataclass(frozen=True)
class PublicationStep:
    status: str
    subject: str = ""
    sha: str | None = None
    diagnostic: str = ""

    def describe(self, *, journal: bool = False) -> str:
        message = " ".join(filter(None, (self.status, self.subject, self.sha if journal else None)))
        return f"{message}: {self.diagnostic}" if self.diagnostic and not journal else message


def require_checkout(directory: Path) -> CheckoutInfo:
    checkout = SubprocessGitAdapter(directory).checkout_info()
    if checkout is None:
        raise ValueError(f"{directory}: run this command inside a Git working tree")
    return checkout


CommitOperation = Literal["commit", "catch-up", "commit-and-publish"]


def preflight(
    checkout: CheckoutInfo,
    repository: Repository | None,
    *,
    force: bool,
    operation: CommitOperation,
    expected_branch: str | None = None,
    agent_operation: bool = False,
) -> CommitTarget:
    branch = checkout.branch
    name = repository.key if repository else str(checkout.root)
    if agent_operation:
        if repository is None:
            raise ValueError(f"{name}: repository is not listed in the repository catalog")
        if not repository.agent_commit:
            raise ValueError(f"{name}: agent commits and publishing are disabled by the repository catalog")
    if not branch:
        raise ValueError(f"{name}: detached HEAD")
    if expected_branch is not None and branch != expected_branch:
        raise ValueError(f"{name}: branch {branch!r} differs from workspace branch {expected_branch!r}")
    if repository is None:
        return CommitTarget(checkout, None)
    verify_identity = agent_operation
    if (rule := repository.protection(branch)) and (agent_operation or not force):
        if (
            agent_operation
            or operation != "commit-and-publish"
            or branch not in repository.disable_operator_publish_protection_on
        ):
            hint = "" if agent_operation else "; use --force to override"
            raise ValueError(f"{name}: branch {branch!r} is protected by {rule}{hint}")
        # A repository's exception cannot authorize a different push destination.
        verify_identity = True
    if operation == "commit":
        return CommitTarget(checkout, None)
    remote = publish_remote(checkout, repository)
    target = CommitTarget(checkout, remote, repository, verify_remote_identity=verify_identity)
    verify_push_destination(target)
    return target


def publish_remote(checkout: CheckoutInfo, repository: Repository) -> str:
    branch = checkout.branch
    name = repository.key
    git = SubprocessGitAdapter(checkout.root)
    upstream = git.upstream(branch)
    if upstream is not None and upstream[1] != branch:
        raise ValueError(f"{name}: branch {branch!r} tracks a differently named upstream {upstream[1]!r}")
    remote = git.branch_remote(branch)
    if remote is None and len(checkout.remotes) == 1:
        remote = next(iter(checkout.remotes))
    if remote is None or remote not in checkout.remotes:
        raise ValueError(f"{name}: branch {branch!r} has no usable configured remote or sole remote")
    return remote


def verify_push_destination(target: CommitTarget) -> None:
    if target.verify_remote_identity:
        repository = target.repository
        assert repository is not None
        assert target.remote is not None
        git = SubprocessGitAdapter(target.checkout.root)
        urls = git.push_urls(target.remote)
        if not urls or any(
            normalize_remote(url).casefold() != f"github.com/{repository.key.casefold()}" for url in urls
        ):
            raise ValueError(
                f"{repository.key}: push destination for {target.remote!r} must match the catalog repository"
            )
        if (github_repository(git.fetch_url(target.remote)) or "").casefold() != repository.key.casefold():
            raise ValueError(
                f"{repository.key}: fetch destination for {target.remote!r} must match the catalog repository"
            )


def push_commit(target: CommitTarget, writer: GitWriter, approval: PushChecks | None = None) -> None:
    checkout = target.checkout
    checks = approval or publication(checkout.root, checkout.branch, target.remote)
    verify_push_destination(target)
    checks.verify()
    writer.push(checkout.root, checkout.branch, checks.remote or target.remote, checks.guard)


def make_commit(
    target: CommitTarget,
    writer: GitWriter,
    generator: SubjectGenerator,
    *,
    report_subject: Callable[[str], None] | None = None,
    activity_path: Path | None = None,
    report: Callable[[str], None] = diagnostic,
) -> str | None:
    root = target.checkout.root
    git = SubprocessGitAdapter(root)
    if git.current_branch() != target.checkout.branch:
        raise ValueError(f"{root}: branch changed after commit preflight")
    original_head = git.ref("HEAD")
    diff = git.staged_diff("--binary")
    if not diff and git.has_changes():
        writer.stage_all(root, activity_path)
        diff = git.staged_diff("--binary")
    if not diff:
        return None
    check = Check(root, "commit", report=report)
    check.prepare(Inputs(root).staged)
    if check.matches:
        check.verify()
        # A patch can include removed secrets and context outside the checked snapshot.
        data = check.subject_data()
    else:
        data = _change_data(git, diff)

    def generate() -> str:
        return generator.generate(
            root, data, before_launch=check.verify, cancellation=check.cancellation if check.matches else None
        )

    subject = check.alongside(generate)
    check.message(subject)
    if diff != git.staged_diff("--binary"):
        raise ValueError(f"{root}: staged changes changed during subject generation")
    if original_head != git.ref("HEAD") or git.current_branch() != target.checkout.branch:
        raise ValueError(f"{root}: HEAD changed during subject generation")
    if report_subject is not None:
        report_subject(subject)
    check.verify()
    writer.commit(root, subject)
    return subject


def workspace_commit(
    workspace: Workspace,
    catalog: Catalog,
    writer: GitWriter,
    generator: SubjectGenerator,
    *,
    force: bool,
    publish: bool,
    agent_operation: bool = False,
) -> tuple[dict[str, list[PublicationStep]], bool]:
    targets, outcomes = workspace_targets(
        workspace,
        catalog,
        force=force,
        operation="commit-and-publish" if publish else "commit",
        agent_operation=agent_operation,
    )
    committed, failed = _commit_members(targets, outcomes, writer, generator)
    if publish and failed:
        for name in targets:
            outcomes[name].append(PublicationStep("push skipped after commit failure"))
    elif publish:
        failed = _push_members(targets, outcomes, committed, writer)
    return outcomes, failed


def workspace_targets(
    workspace: Workspace,
    catalog: Catalog,
    *,
    force: bool,
    operation: CommitOperation,
    agent_operation: bool,
) -> tuple[dict[str, CommitTarget], dict[str, list[PublicationStep]]]:
    targets: dict[str, CommitTarget] = {}
    outcomes: dict[str, list[PublicationStep]] = {}
    for member in workspace.members:
        checkout = require_member_checkout(workspace, member)
        if member.role == "reference":
            if SubprocessGitAdapter(checkout.root).has_changes():
                outcomes[member.name] = [PublicationStep("reference member has local changes, skipped")]
            continue
        repository = catalog.repositories.get(member.repository)
        if repository is None:
            raise ValueError(
                f"{member.repository}: branch {checkout.branch!r} cannot be checked because the repository is absent from {catalog.path}"
            )
        if agent_operation and catalog.match(SubprocessGitAdapter(checkout.root), checkout) != repository:
            raise ValueError(f"{member.repository}: checkout does not match the workspace's catalog repository")
        targets[member.name] = preflight(
            checkout,
            repository,
            force=force,
            operation=operation,
            expected_branch=workspace.branch,
            agent_operation=agent_operation,
        )
        outcomes[member.name] = []
    return targets, outcomes


def _commit_members(
    targets: dict[str, CommitTarget],
    outcomes: dict[str, list[PublicationStep]],
    writer: GitWriter,
    generator: SubjectGenerator,
) -> tuple[set[str], bool]:
    committed: set[str] = set()
    failed = False
    for name, target in targets.items():
        if failed:
            outcomes[name].append(PublicationStep("commit skipped after earlier failure"))
            continue
        try:
            subject = make_commit(target, writer, generator)
            if subject is not None:
                committed.add(name)
                outcomes[name].append(publication_step("committed", target, subject))
            else:
                outcomes[name].append(PublicationStep("nothing to commit"))
        except (OSError, ValueError, RuntimeError) as exc:
            outcomes[name].append(PublicationStep("commit failed", diagnostic=str(exc)))
            failed = True
    return committed, failed


def publication_step(status: str, target: CommitTarget, subject: str = "") -> PublicationStep:
    try:
        sha = SubprocessGitAdapter(target.checkout.root).branch_tip(target.checkout.branch)
    except (OSError, ValueError, RuntimeError) as exc:
        return PublicationStep(status, subject, diagnostic=f"could not record commit SHA: {exc}")
    return PublicationStep(status, subject, sha)


def _push_members(
    targets: dict[str, CommitTarget],
    outcomes: dict[str, list[PublicationStep]],
    committed: set[str],
    writer: GitWriter,
) -> bool:
    failed = False
    for name, target in targets.items():
        assert target.remote is not None
        checkout = target.checkout
        try:
            git = SubprocessGitAdapter(checkout.root)
            if name in committed or git.has_unpushed(checkout.branch, target.remote):
                step = publication_step("pushed", target)
                push_commit(target, writer)
                outcomes[name].append(step)
        except (OSError, ValueError, RuntimeError) as exc:
            outcomes[name].append(PublicationStep("push failed", diagnostic=str(exc)))
            failed = True
    return failed


def _change_data(git: SubprocessGitAdapter, diff: str) -> str:
    if len(diff.encode(errors="surrogateescape")) <= 200_000:
        return diff
    inventory = git.staged_diff("--name-status")
    counts = git.staged_diff("--numstat")
    files = re.split(r"(?m)(?=^diff --git )", diff)[1:]
    budget = min(12_000, 160_000 // max(1, len(files)))
    excerpts = []
    for file in files:
        lines = file.splitlines()
        sample = "\n".join(line if len(line) <= 1000 else line[:1000] + " [line truncated]" for line in lines[:80])
        excerpts.append(
            sample[:budget] + ("\n[file diff truncated]" if len(lines) > 80 or len(sample) > budget else "")
        )
    summary = (
        "Large diff: excerpts are truncated. Do not infer omitted details.\n\n"
        f"Staged file inventory:\n{inventory}\nAdded/deleted line counts per file:\n{counts}\nDiff excerpts:\n"
        + "\n".join(excerpts)
    )
    if len(summary.encode(errors="surrogateescape")) <= 900_000:
        return summary
    entries = inventory.splitlines()
    if len(inventory.encode(errors="surrogateescape")) <= 800_000:
        sample_inventory = inventory
    else:
        step = max(1, (len(entries) + 999) // 1000)
        sample_inventory = "\n".join(entry[:150] for entry in entries[::step])
    return f"Very large change: file inventory only. Staged files: {len(entries)}\n{sample_inventory}"
