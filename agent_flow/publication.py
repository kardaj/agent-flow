"""Local reconciliation and reviewed publication for human and agent callers."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from agent_flow.activity import ActivityLog
from agent_flow.adapters.commit_subject import CodexSubjectGenerator
from agent_flow.adapters.git import SubprocessGitAdapter, github_repository
from agent_flow.adapters.git_write import PushFailed, RemoteAdvanced, SubprocessGitWriter
from agent_flow.adapters.github import GitHubAdapter
from agent_flow.adapters.reconciliation import ResolutionFailed, fetch_tip, git, integrate, require_clean, require_idle
from agent_flow.catalog import Catalog
from agent_flow.commits import (
    CommitTarget,
    make_commit,
    preflight,
    publication_step,
    push_commit,
    require_checkout,
    verify_push_destination,
    workspace_targets,
)
from agent_flow.models import ProjectConfig, ProviderSettings
from agent_flow.storage import local_lock
from agent_flow.watch import select_pull_request
from agent_flow.workflow import gate_status, invalidate_gate


@contextmanager
def activity_step(report: Callable[[str], None], description: str) -> Iterator[None]:
    try:
        yield
    except (ValueError, RuntimeError, OSError) as exc:
        # Provider stderr can contain authenticated URLs. Keep the durable reason under our control.
        reason = str(exc) if isinstance(exc, ResolutionFailed) else description
        report(f"{reason}. Completed local steps retained. Check the command diagnostic and retry.")
        raise


def integration_base(github: GitHubAdapter, repository: str, branch: str, trunk: str) -> tuple[str, str]:
    parent = github.repository(repository).parent
    requests = []
    for candidate in dict.fromkeys(filter(None, [repository, parent])):
        for request in github.pull_requests(candidate, repository.split("/")[0], branch):
            if request.state != "open":
                continue
            if not request.head_repository or not request.head_branch:
                raise ValueError(f"{request.url}: missing PR head identity")
            if request.head_repository.lower() == repository.lower() and request.head_branch == branch:
                requests.append(request)
    selected = select_pull_request(requests)
    if selected is None:
        return repository, trunk
    if not selected.base_branch:
        raise ValueError(f"{selected.url}: missing PR destination branch")
    return selected.repository, selected.base_branch


def integration_tip(
    root: Path,
    github: GitHubAdapter,
    repository: str,
    trunk: str,
    branch: str,
    remote: str,
    report: Callable[[str], None],
) -> tuple[str | None, str]:
    if branch == trunk:
        return None, ""
    with activity_step(report, f"{repository}/{branch}: GitHub could not establish the PR destination"):
        base_repo, base_branch = integration_base(github, repository, branch, trunk)
    base_remote = remote
    if base_repo != repository:
        base_remote = f"ssh://git@github.com/{base_repo}.git"
        if github_repository(git(root, "ls-remote", "--get-url", "--", base_remote)) != base_repo:
            raise ValueError(f"{base_repo}: fetch destination does not match the PR base repository")
    label = f"{base_repo}/{base_branch}"
    with activity_step(report, f"{repository}: could not fetch the integration base {label}"):
        return fetch_tip(root, base_remote, base_branch), label


def reconcile(
    target: CommitTarget,
    github: GitHubAdapter,
    objective: str,
    activity_path: Path | None,
    invalidate: Callable[[], None],
    report: Callable[[str], None],
    provider: ProviderSettings,
    progress: Callable[[tuple[bool, bool, str]], None],
) -> tuple[bool, bool, str]:
    repository = target.repository
    remote = target.remote
    assert repository and remote
    checkout = target.checkout
    root, branch = checkout.root, checkout.branch
    verify_push_destination(target)
    feature = None
    with activity_step(report, f"{repository.key}: could not fetch the remote feature branch {remote}/{branch}"):
        if SubprocessGitAdapter(root).remote_branch_exists(remote, branch):
            feature = fetch_tip(root, remote, branch)

    def integrate_tip(tip: str | None, label: str, *, is_feature: bool) -> bool:
        if tip is None:
            return False
        with activity_step(report, f"{repository.key}/{branch}: could not integrate {label} ({tip})"):
            outcome = integrate(
                root,
                branch,
                tip,
                label,
                feature=is_feature,
                objective=objective,
                provider=provider,
                before_advance=invalidate,
                activity_path=activity_path,
            )
        if outcome:
            retained = git(root, "rev-parse", "HEAD")
            progress((True, retained != feature, retained))
            report(f"{repository.key} {branch}: {outcome}. Review required.")
        return bool(outcome)

    feature_changed = integrate_tip(feature, f"{remote}/{branch}", is_feature=True)
    base, base_label = integration_tip(root, github, repository.key, repository.trunk, branch, remote, report)
    base_changed = integrate_tip(base, base_label, is_feature=False)
    head = git(root, "rev-parse", "HEAD")
    if head == feature:
        report(f"{repository.key}: {head} is already published on {remote}/{branch}.")
    checked = f"{remote}/{branch}" + (f" and {base_label}" if base_label else "")
    report(f"{repository.key} {branch}: checked {checked}.")
    return feature_changed or base_changed, head != (feature or base), head


def publication_targets(
    config: ProjectConfig, catalog: Catalog, *, agent_operation: bool, force: bool, report: Callable[[str], None]
) -> dict[str, CommitTarget]:
    if config.workspace:
        targets, outcomes = workspace_targets(
            config.workspace.record, catalog, force=force, publish=True, agent_operation=agent_operation
        )
        for name, steps in outcomes.items():
            for step in steps:
                report(f"{name}: {step.describe()}")
        return targets
    checkout = require_checkout(config.paths.root)
    repo = catalog.match(SubprocessGitAdapter(checkout.root), checkout)
    if repo is None and not agent_operation:
        raise ValueError("catch-up requires a listed repository catalog entry")
    target = preflight(checkout, repo, force=force, publish=True, agent_operation=agent_operation)
    return {repo.key if repo else str(checkout.root): target}


class Publication:
    def __init__(
        self,
        config: ProjectConfig,
        github: GitHubAdapter,
        target: Path | None,
        activity: ActivityLog,
        echo: Callable[[str], None],
        warn: Callable[[str], None],
        *,
        agent_operation: bool,
        force: bool,
    ):
        self.config = config
        self.agent_operation = agent_operation
        self.retry_command = (
            ("agent " if agent_operation else "agent-flow ") + "commit-and-publish" + (" --force" if force else "")
        )
        self.github = github
        self.activity = activity
        self.echo = echo
        self.warn = warn
        self.writer = SubprocessGitWriter()
        self.member_providers = (
            {member.root: member.config.adapters.codex for member in config.workspace.members if member.config}
            if config.workspace
            else {}
        )
        brief = config.paths.current / "CHANGE.md"
        self.managed = brief.is_file()
        self.contract = brief if self.managed or target is None else target.resolve()
        objective_path = target.resolve() if target else brief
        self.objective = objective_path.read_text() if objective_path.is_file() else ""

    def report(self, message: str) -> None:
        self.echo(message)
        self.activity(message)

    def tracks_review(self) -> bool:
        return self.managed or (
            self.agent_operation and self.config.paths.gate_dir.joinpath("implementation-review.json").exists()
        )

    def invalidate(self) -> None:
        if self.tracks_review():
            invalidate_gate(
                self.config,
                "implementation-review",
                "Catch-up changed the local branch; review the updated code.",
                self.contract,
            )

    def local_step(self, name: str, target: CommitTarget, results: dict[str, tuple[bool, bool, str]]) -> None:
        def progress(state: tuple[bool, bool, str]) -> None:
            results[name] = state

        try:
            results[name] = reconcile(
                target,
                self.github,
                self.objective,
                self.activity.path,
                self.invalidate,
                self.report,
                self.member_providers.get(target.checkout.root, self.config.adapters.codex),
                progress,
            )
        except (ValueError, RuntimeError, OSError) as exc:
            self.report(
                f"{target.checkout.root} {target.checkout.branch}: catch-up failed; completed local steps retained."
            )
            if any(changed for changed, _, _ in results.values()):
                self.hold(results)
            raise RuntimeError(f"{target.checkout.root}: catch-up failed: {exc}") from exc

    def commit(self, name: str, target: CommitTarget) -> None:
        try:
            subject = make_commit(target, self.writer, CodexSubjectGenerator(), activity_path=self.activity.path)
        except (ValueError, RuntimeError, OSError):
            self.report(f"{name}: commit failed. Earlier commits remain local. Check the diagnostic and retry.")
            raise
        if subject:
            step = publication_step("Committed", target, subject)
            if step.diagnostic:
                self.warn(step.diagnostic)
            if self.agent_operation:
                self.report(f"Committed {step.sha or '(SHA unavailable)'} on {target.checkout.branch}: {subject}")
            else:
                self.report(
                    f"{name}: committed {subject} ({step.sha or 'SHA unavailable'} on {target.checkout.branch})."
                )
        elif self.config.workspace:
            self.report(f"{name}: nothing to commit.")

    def hold(self, results: dict[str, tuple[bool, bool, str]]) -> None:
        for name, (_, pending, head) in results.items():
            if pending:
                self.report(f"{name}: still local at {head}.")
        message = f"Review required. Check the updated code and call {self.retry_command} again when ready."
        if self.agent_operation and self.managed:
            message += " Run verification and independent implementation review against the active brief first."
        elif self.agent_operation and self.tracks_review():
            message += " Run verification and independent implementation review for the same target first."
        self.report(message)

    def run(self, targets: dict[str, CommitTarget], *, publish: bool) -> None:
        if not targets:
            self.report("Nothing to commit." if publish else "No writable members to catch up.")
            return
        with ExitStack() as locks:
            for target in sorted(targets.values(), key=lambda item: item.checkout.git_dir):
                locks.enter_context(local_lock(target.checkout.git_dir / "agent-flow-publication.lock"))
                require_idle(target.checkout.root)
            gated = self.agent_operation and self.tracks_review()
            freshness = (
                gate_status(self.config, "implementation-review", self.contract if self.contract.is_file() else None)
                if gated
                else None
            )
            if publish:
                for name, target in targets.items():
                    self.commit(name, target)
            for target in targets.values():
                require_clean(target.checkout.root, self.activity.path)
            results: dict[str, tuple[bool, bool, str]] = {}
            for name, target in targets.items():
                self.local_step(name, target, results)
            if any(changed for changed, _, _ in results.values()):
                self.hold(results)
            elif publish:
                self.publish(targets, results, freshness is None or freshness["state"] == "QUALITY_GATE_FRESH")
            else:
                self.report("Up to date.")

    def publish(
        self, targets: dict[str, CommitTarget], results: dict[str, tuple[bool, bool, str]], reviewed: bool
    ) -> None:
        remaining = results.copy()
        failures = []
        for name, target in targets.items():
            _, pending, head = results[name]
            if not pending:
                self.report(f"{name}: up to date; nothing to publish.")
                continue
            if not reviewed:
                scope = "the active brief" if self.managed else "the same target"
                raise ValueError(
                    f"{name}: review required. Run checks and independent implementation review for {scope} before retrying."
                )
            require_clean(target.checkout.root, self.activity.path)
            if (
                SubprocessGitAdapter(target.checkout.root).current_branch() != target.checkout.branch
                or git(target.checkout.root, "rev-parse", "HEAD") != head
            ):
                raise ValueError(f"{name}: checkout changed before publication; retry")
            try:
                push_commit(target, self.writer)
            except RemoteAdvanced:
                self.report(f"{name}: remote advanced during push; checking the branch again.")
                self.local_step(name, target, remaining)
                if remaining[name][0]:
                    self.hold(remaining)
                else:
                    self.report("Remote changed during push; retry publication.")
                break
            except (OSError, ValueError, RuntimeError) as exc:
                reason = (
                    exc.reason if isinstance(exc, PushFailed) else "could not validate or reach the push destination"
                )
                self.report(
                    f"{name}: push of {head} to {target.remote}/{target.checkout.branch} failed ({reason}). Check the push diagnostic and retry publication."
                )
                if self.agent_operation or not self.config.workspace:
                    raise
                failures.append(f"{name}: {exc}")
                continue
            self.report(f"Pushed {head} to {target.remote}/{target.checkout.branch} ({name}).")
            del remaining[name]
        if failures:
            raise RuntimeError("\n".join(failures))
