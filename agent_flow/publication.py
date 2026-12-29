"""Local reconciliation and reviewed publication for human and agent callers."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from agent_flow.activity import ActivityLog
from agent_flow.adapters.commit_subject import CodexSubjectGenerator
from agent_flow.adapters.git import SubprocessGitAdapter, github_repository
from agent_flow.adapters.git_write import PushFailed, RemoteAdvanced, SubprocessGitWriter
from agent_flow.adapters.github import GitHubAdapter, GitHubError, PullRequest
from agent_flow.adapters.reconciliation import (
    ResolutionFailed,
    ancestor,
    fetch_tip,
    git,
    integrate,
    require_clean,
    require_idle,
)
from agent_flow.catalog import Catalog
from agent_flow.commits import (
    CommitOperation,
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


def open_request(
    github: GitHubAdapter, repository: str, branch: str, closed: Callable[[PullRequest], None] | None = None
) -> PullRequest | None:
    parent = github.repository(repository).parent
    requests = []
    for candidate in dict.fromkeys(filter(None, [repository, parent])):
        for request in github.pull_requests(candidate, repository.split("/")[0], branch):
            if not request.head_repository or not request.head_branch:
                if request.state == "open":
                    raise ValueError(f"{request.url}: missing PR head identity")
                continue
            if request.head_repository.lower() == repository.lower() and request.head_branch == branch:
                requests.append(request)
    selected = select_pull_request(requests)
    if selected and selected.state != "open":
        if closed:
            closed(selected)
        return None
    return selected


@dataclass(frozen=True)
class Reconciliation:
    changed: bool
    pending: bool
    head: str
    trunk_tip: str | None = None
    request: PullRequest | None = None
    on_fetch_remote: bool = False
    integration_commit: str | None = None


def integration_tip(
    root: Path,
    github: GitHubAdapter,
    repository: str,
    trunk: str,
    branch: str,
    remote: str,
    report: Callable[[str], None],
    observed: Callable[[PullRequest], None],
) -> tuple[str | None, str, PullRequest | None]:
    if branch == trunk:
        return None, "", None
    with activity_step(report, f"{repository}/{branch}: GitHub could not establish the PR destination"):
        request = open_request(github, repository, branch, observed)
        base_repo, base_branch = repository, trunk
        if request:
            if not request.base_branch:
                raise ValueError(f"{request.url}: missing PR destination branch")
            observed(request)
            base_repo, base_branch = request.repository, request.base_branch
    base_remote = remote
    if base_repo != repository:
        base_remote = f"ssh://git@github.com/{base_repo}.git"
        if github_repository(git(root, "ls-remote", "--get-url", "--", base_remote)) != base_repo:
            raise ValueError(f"{base_repo}: fetch destination does not match the PR base repository")
    label = f"{base_repo}/{base_branch}"
    with activity_step(report, f"{repository}: could not fetch the integration base {label}"):
        return fetch_tip(root, base_remote, base_branch), label, request


def reconcile(
    target: CommitTarget,
    github: GitHubAdapter,
    objective: str,
    activity_path: Path | None,
    invalidate: Callable[[], None],
    report: Callable[[str], None],
    provider: ProviderSettings,
    progress: Callable[[Reconciliation], None],
    observed: Callable[[PullRequest], None],
) -> Reconciliation:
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
            progress(Reconciliation(True, retained != feature, retained))
            report(f"{repository.key} {branch}: {outcome}. Review required.")
        return bool(outcome)

    feature_changed = integrate_tip(feature, f"{remote}/{branch}", is_feature=True)
    base, base_label, request = integration_tip(
        root, github, repository.key, repository.trunk, branch, remote, report, observed
    )
    base_changed = integrate_tip(base, base_label, is_feature=False)
    head = git(root, "rev-parse", "HEAD")
    if head == feature:
        report(f"{repository.key}: {head} is already published on {remote}/{branch}.")
    checked = f"{remote}/{branch}" + (f" and {base_label}" if base_label else "")
    report(f"{repository.key} {branch}: checked {checked}.")
    return Reconciliation(
        feature_changed or base_changed,
        head != (feature or base),
        head,
        None if request else base,
        request,
        head == feature,
        base,
    )


def publication_targets(
    config: ProjectConfig,
    catalog: Catalog,
    *,
    agent_operation: bool,
    force: bool,
    publish: bool,
    report: Callable[[str], None],
) -> dict[str, CommitTarget]:
    operation: CommitOperation = "commit-and-publish" if publish else "catch-up"
    if config.workspace:
        targets, outcomes = workspace_targets(
            config.workspace.record, catalog, force=force, operation=operation, agent_operation=agent_operation
        )
        for name, steps in outcomes.items():
            for step in steps:
                report(f"{name}: {step.describe()}")
        return targets
    checkout = require_checkout(config.paths.root)
    repo = catalog.match(SubprocessGitAdapter(checkout.root), checkout)
    if repo is None and not agent_operation:
        raise ValueError("catch-up requires a listed repository catalog entry")
    target = preflight(checkout, repo, force=force, operation=operation, agent_operation=agent_operation)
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
        self.review_targets: dict[str, CommitTarget] = {}
        self.creation_bases: dict[str, str] = {}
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

    def local_step(self, name: str, target: CommitTarget, results: dict[str, Reconciliation]) -> None:
        def progress(state: Reconciliation) -> None:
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
                lambda request: self.remember_target(target, request, None),
            )
            result = results[name]
            if result.request:
                self.remember_target(target, result.request, result.integration_commit)
        except (ValueError, RuntimeError, OSError) as exc:
            self.report(
                f"{target.checkout.root} {target.checkout.branch}: catch-up failed; completed local steps retained."
            )
            if any(result.changed for result in results.values()):
                self.hold(results)
            raise RuntimeError(f"{target.checkout.root}: catch-up failed: {exc}") from exc

    def commit(self, name: str, target: CommitTarget) -> None:
        try:
            subject = make_commit(
                target, self.writer, CodexSubjectGenerator(), activity_path=self.activity.path, report=self.report
            )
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

    def hold(self, results: dict[str, Reconciliation]) -> None:
        for name, result in results.items():
            if result.pending:
                self.report(f"{name}: still local at {result.head}.")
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
            if publish:
                for name, target in targets.items():
                    self.commit(name, target)
            for target in targets.values():
                require_clean(target.checkout.root, self.activity.path)
            results: dict[str, Reconciliation] = {}
            for name, target in targets.items():
                self.local_step(name, target, results)
            if any(result.changed for result in results.values()):
                self.hold(results)
            elif publish:
                # Stealth and workspace gates include HEAD, which a local commit can change.
                gated = self.agent_operation and self.tracks_review()
                contract = self.contract if self.contract.is_file() else None
                reviewed = (
                    gated
                    and gate_status(self.config, "implementation-review", contract)["state"] == "QUALITY_GATE_FRESH"
                )
                self.publish(
                    targets, results, can_push=not gated or reviewed, can_create=reviewed and contract is not None
                )
            else:
                self.report("Up to date.")

    def require_publishable(self, target: CommitTarget, head: str, can_push: bool) -> None:
        name = target.repository.key if target.repository else str(target.checkout.root)
        if not can_push:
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

    def publish(
        self, targets: dict[str, CommitTarget], results: dict[str, Reconciliation], *, can_push: bool, can_create: bool
    ) -> None:
        from agent_flow.compliance import outstanding_destinations, publication

        approvals = {
            name: publication(t.checkout.root, t.checkout.branch, t.remote, self.report)
            for name, t in targets.items()
            if results[name].pending
            or (
                results[name].on_fetch_remote
                and outstanding_destinations(t.checkout.root, t.checkout.branch, t.remote, results[name].head)
            )
        }
        self.verify_approvals(approvals)
        remaining = results.copy()
        failures = []
        for name, target in targets.items():
            result = results[name]
            head = result.head
            if name not in approvals:
                self.report(f"{name}: up to date; nothing to publish.")
                if self.agent_operation:
                    self.retry_pr(target, result, can_push=can_push, can_create=can_create)
                continue
            self.require_publishable(target, head, can_push)
            try:
                push_commit(target, self.writer, approvals[name])
            except RemoteAdvanced:
                self.report(f"{name}: remote advanced during push; checking the branch again.")
                self.local_step(name, target, remaining)
                if remaining[name].changed:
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
            if self.agent_operation:
                self.follow_up_pr(target, result, can_create=can_create)
        if failures:
            raise RuntimeError("\n".join(failures))

    @staticmethod
    def verify_approvals(approvals: dict) -> None:
        for approval in approvals.values():
            approval.verify()

    def retry_pr(self, target: CommitTarget, result: Reconciliation, *, can_push: bool, can_create: bool) -> None:
        assert target.repository
        if result.request:
            self.report_pr(target.repository.key, target.checkout.branch, result.request, result.head, created=False)
        elif self.contract.is_file() and result.trunk_tip and result.trunk_tip != result.head:
            if not can_push and self.skip_unchanged(target, result.trunk_tip, result.head):
                return
            self.require_publishable(target, result.head, can_push)
            if can_create:
                self.follow_up_pr(target, result, can_create=True)

    def skip_unchanged(self, target: CommitTarget, base: str, head: str) -> bool:
        assert target.repository
        root = target.checkout.root
        if git(root, "rev-parse", f"{base}^{{tree}}") != git(root, "rev-parse", f"{head}^{{tree}}"):
            return False
        self.report(
            f"{target.repository.key} {target.checkout.branch}: no changes against {target.repository.trunk}, skipping PR."
        )
        return True

    def warn_pr(self, name: str, branch: str, reason: str) -> None:
        message = (
            f"Warning: {name} {branch} remains published, but {reason}. "
            "Retry the same command with all original options, including --workspace and --target if supplied."
        )
        self.warn(message)
        self.activity(message)

    def remember_target(self, target: CommitTarget, request: PullRequest, tip: str | None) -> None:
        from agent_flow.review_scope import observe

        same = target.repository and request.repository.lower() == target.repository.key.lower()
        observe(self.config.paths, target.checkout.root, request, remote=target.remote if same else None, tip=tip)

    def report_pr(self, name: str, branch: str, request: PullRequest, head: str, *, created: bool) -> None:
        if request.head != head:
            self.warn_pr(name, branch, f"the PR head {request.head} differs from the verified commit {head}")
            return
        if name in self.review_targets:
            target = self.review_targets[name]
            self.remember_target(
                target,
                request,
                self.creation_bases.get(name)
                if target.repository and request.base_branch == target.repository.trunk
                else None,
            )
        status = "created" if created else "existing"
        self.report(f"{name} {branch}: {status} PR #{request.number} {request.url}")

    def fallback_trunk(self, target: CommitTarget, head: str) -> str | None:
        """The PR used for reconciliation closed. Never integrate new work after pushing."""
        assert target.repository and target.remote
        verify_push_destination(target)
        root = target.checkout.root
        tip = fetch_tip(root, target.remote, target.repository.trunk)
        if ancestor(root, tip, head):
            return tip
        self.warn_pr(
            target.repository.key,
            target.checkout.branch,
            "the previous PR closed and catalog trunk requires catch-up, verification and review before PR creation",
        )
        return None

    def follow_up_pr(self, target: CommitTarget, result: Reconciliation, *, can_create: bool) -> None:
        if not can_create and not result.request:
            return
        repository = target.repository
        assert repository
        name, trunk = repository.key, repository.trunk
        self.review_targets[name] = target
        root, branch = target.checkout.root, target.checkout.branch
        reason = "could not confirm the open PR on GitHub"
        try:
            request = open_request(self.github, name, branch, lambda closed: self.remember_target(target, closed, None))
            if request:
                self.report_pr(name, branch, request, result.head, created=False)
                return
            if not can_create:
                self.warn_pr(name, branch, "could not confirm the previous open PR")
                return
            reason = "the previous PR closed and catalog trunk could not be verified"
            base = result.trunk_tip or self.fallback_trunk(target, result.head)
            if not base:
                return
            reason = "could not compare published changes with trunk"
            if self.skip_unchanged(target, base, result.head):
                return
            subjects = git(root, "log", "--format=%s", f"{base}..{result.head}", "--").splitlines() or [result.head]
            title = subjects[0][:240]
            body = "\n".join(f"- {subject}" for subject in subjects)[:60000]
            reason = "could not verify the published branch head"
            if self.github.branch_head(name, branch) != result.head:
                raise ValueError(reason)
            from agent_flow.compliance import Check

            reason = "PR policy check failed. Resolve the finding and retry publication"
            check = Check(root, "push", ("github.com/" + name.casefold(),), self.report)
            check.message(title, body)
            if check.matches:
                reason = "Remote branch head changed or could not be verified after PR validation. Retry publication"
                if self.github.branch_head(name, branch) != result.head:
                    raise ValueError(reason)
            reason = "PR policy check failed. Resolve the finding and retry publication"
            check.verify()
            reason = "GitHub could not confirm PR creation. Check PR write permission and GitHub availability"
            self.creation_bases[name] = base
            self.create_or_recover_pr(name, branch, trunk, title, body, result.head)
        except (OSError, ValueError, RuntimeError):
            self.warn_pr(name, branch, reason)

    def create_or_recover_pr(self, name: str, branch: str, trunk: str, title: str, body: str, head: str) -> None:
        try:
            request = self.github.create_pull_request(name, branch, trunk, title, body)
            if (
                request.state != "open"
                or (request.head_repository or "").lower() != name.lower()
                or request.head_branch != branch
                or request.base_branch != trunk
                or request.head != head
            ):
                raise GitHubError("unexpected PR identity")
        except (OSError, ValueError, RuntimeError):
            recovered = open_request(self.github, name, branch)
            if not recovered:
                raise
            self.report_pr(name, branch, recovered, head, created=False)
        else:
            self.report_pr(name, branch, request, head, created=True)
