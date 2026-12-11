"""Agent-owned local reconciliation and reviewed publication."""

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
    repository = target.authorized_repository
    remote = target.remote
    assert repository and remote
    checkout = target.checkout
    root, branch = checkout.root, checkout.branch
    verify_push_destination(target)
    with activity_step(report, f"{repository.key}/{branch}: GitHub could not establish the PR destination"):
        base_repo, base_branch = integration_base(github, repository.key, branch, repository.trunk)
    base_remote = remote
    if base_repo != repository.key:
        base_remote = f"ssh://git@github.com/{base_repo}.git"
        if github_repository(git(root, "ls-remote", "--get-url", "--", base_remote)) != base_repo:
            raise ValueError(f"{base_repo}: fetch destination does not match the PR base repository")
    feature = None
    with activity_step(report, f"{repository.key}: could not fetch the remote feature branch {remote}/{branch}"):
        if SubprocessGitAdapter(root).remote_branch_exists(remote, branch):
            feature = fetch_tip(root, remote, branch)
    with activity_step(report, f"{repository.key}: could not fetch the integration base {base_repo}/{base_branch}"):
        base = fetch_tip(root, base_remote, base_branch)
    changed = False
    for tip, label, is_feature in ((feature, f"{remote}/{branch}", True), (base, f"{base_repo}/{base_branch}", False)):
        if tip is None:
            continue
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
            changed = True
            retained = git(root, "rev-parse", "HEAD")
            progress((True, retained != feature, retained))
            report(f"{repository.key} {branch}: {outcome}. Review required.")
    head = git(root, "rev-parse", "HEAD")
    if head == feature:
        report(f"{repository.key}: {head} is already published on {remote}/{branch}.")
    report(f"{repository.key} {branch}: checked {remote}/{branch} and {base_repo}/{base_branch}.")
    return changed, head != (feature or base), head


def publication_targets(config: ProjectConfig, catalog: Catalog) -> dict[str, CommitTarget]:
    if config.workspace:
        targets, _ = workspace_targets(
            config.workspace.record, catalog, force=False, publish=True, agent_operation=True
        )
        return targets
    checkout = require_checkout(config.paths.root)
    repo = catalog.match(SubprocessGitAdapter(checkout.root), checkout)
    target = preflight(checkout, repo, force=False, publish=True, agent_operation=True)
    return {repo.key if repo else str(checkout.root): target}


class AgentPublication:
    def __init__(
        self,
        config: ProjectConfig,
        github: GitHubAdapter,
        target: Path | None,
        activity: ActivityLog,
        echo: Callable[[str], None],
        warn: Callable[[str], None],
    ):
        self.config = config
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
        self.contract = target.resolve() if target else config.paths.current / "CHANGE.md"
        self.objective = self.contract.read_text() if self.contract.is_file() else ""
        self.managed = self.contract.is_file() and self.contract == config.paths.current / "CHANGE.md"

    def report(self, message: str) -> None:
        self.echo(message)
        self.activity(message)

    def invalidate(self) -> None:
        if self.managed or self.config.paths.gate_dir.joinpath("implementation-review.json").exists():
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

    def commit(self, target: CommitTarget) -> None:
        subject = make_commit(target, self.writer, CodexSubjectGenerator(), activity_path=self.activity.path)
        if subject:
            step = publication_step("Committed", target, subject)
            if step.diagnostic:
                self.warn(step.diagnostic)
            self.report(f"Committed {step.sha or '(SHA unavailable)'} on {target.checkout.branch}: {subject}")

    def hold(self, results: dict[str, tuple[bool, bool, str]]) -> None:
        for name, (_, pending, head) in results.items():
            if pending:
                self.report(f"{name}: still local at {head}.")
        message = "Review required. Check the updated code and call agent commit-and-publish again when ready."
        if self.managed or self.config.paths.gate_dir.joinpath("implementation-review.json").exists():
            message += " Run verification and independent implementation review for the same target first."
        self.report(message)

    def run(self, targets: dict[str, CommitTarget], *, publish: bool) -> None:
        with ExitStack() as locks:
            for target in sorted(targets.values(), key=lambda item: item.checkout.git_dir):
                locks.enter_context(local_lock(target.checkout.git_dir / "agent-flow-publication.lock"))
                require_idle(target.checkout.root)
            gated = self.managed or self.config.paths.gate_dir.joinpath("implementation-review.json").exists()
            freshness = (
                gate_status(self.config, "implementation-review", self.contract if self.objective else None)
                if gated
                else None
            )
            if publish:
                for target in targets.values():
                    self.commit(target)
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
        for name, target in targets.items():
            _, pending, head = results[name]
            if not pending:
                self.report(f"{name}: up to date; nothing to publish.")
                continue
            if not reviewed:
                raise ValueError(
                    f"{name}: review required. Run checks and independent implementation review for the same target before retrying."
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
                return
            except (OSError, ValueError, RuntimeError) as exc:
                reason = (
                    exc.reason if isinstance(exc, PushFailed) else "could not validate or reach the push destination"
                )
                self.report(
                    f"{name}: push of {head} to {target.remote}/{target.checkout.branch} failed ({reason}). Check the push diagnostic and retry publication."
                )
                raise
            self.report(f"Pushed {head} to {target.remote}/{target.checkout.branch} ({name}).")
            del remaining[name]
