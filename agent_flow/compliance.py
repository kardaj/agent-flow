"""Local checks precede provider disclosure. Only complete checks produce reusable evidence."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from contextvars import copy_context
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

import click

from agent_flow.adapters.agent_cli import ReviewCancellation, ReviewView
from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.adapters.git_write import PushDestination, PushGuard
from agent_flow.adapters.policy_checks import (
    Inputs,
    Item,
    ProviderFailure,
    assess,
    freeze_documents,
    review_copy,
    review_documents,
)
from agent_flow.defaults import LUNA, ModelDefaults
from agent_flow.policies import (
    Match,
    check_policy_storage,
    configured,
    identities,
    matches_for,
    policy_identity,
    select,
)
from agent_flow.storage import OPTIONS, Homes, digest, outside_checkout, state_home, write_json
from agent_flow.workspace_records import select_workspace


def diagnostic(message: str) -> None:
    click.echo(message, err=True)


@dataclass(frozen=True)
class Assessment:
    match: Match
    candidate: str
    record: Path
    label: str


@dataclass
class Check:
    root: Path
    event: str
    destinations: tuple[str, ...] = ()
    report: Callable[[str], None] = diagnostic
    checker: ModelDefaults = field(default=LUNA, kw_only=True)
    matches: tuple[Match, ...] = field(init=False)
    cancellation: ReviewCancellation = field(default_factory=ReviewCancellation)
    pending: list[Assessment] = field(default_factory=list)
    guards: list[Callable[[], bool]] = field(default_factory=list)
    snapshots: list[tuple[Callable[[], list[Item]], list[Item]]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.matches = select(self.root, self.event, self.destinations)
        if self.matches:
            git = SubprocessGitAdapter(self.root)
            self.context = (git.current_branch(), git.ref("HEAD"))
            self.directory = state_home() / "compliance" / digest(str(self.root))
            outside_checkout(self.root, self.directory)
            check_policy_storage(self.directory)
            if self.directory.resolve() != self.directory:
                raise ValueError("Unsafe compliance evidence directory")
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)

    def verify_context(self) -> None:
        if not all(guard() for guard in self.guards) or self.matches != select(
            self.root, self.event, self.destinations
        ):
            raise ValueError("Compliance policy or identity changed. Retry.")
        if self.matches:
            git = SubprocessGitAdapter(self.root)
            if self.context != (git.current_branch(), git.ref("HEAD")):
                raise ValueError("Compliance candidate changed. Retry.")

    def verify(self) -> None:
        self.verify_context()
        if any(read() != prior for read, prior in self.snapshots):
            raise ValueError("Compliance candidate changed. Retry.")

    def finding(
        self,
        match: Match,
        detail: str,
        location: str = "",
        *,
        label: str = "content",
        candidate_bytes: int | None = None,
    ) -> None:
        path = self.directory / f"{uuid4().hex}.json"
        write_json(
            path,
            {
                "stage": self.event,
                "policy": match.rule.name,
                "identity": match.identity,
                "detail": detail,
                "candidate": label,
                "candidate_bytes": candidate_bytes,
            },
        )
        summary = f"{self.event} policy {match.rule.key} failed or incomplete ({label})."
        message = f"{summary} Inspect {path} and retry."
        # Activity can be shared. Only the local diagnostic gets the private record path.
        outcome = "Blocked" if match.rule.blocking else "Warning"
        safe = (
            location if location and all(not p.search(location) for m in self.matches for p in m.rule.patterns) else ""
        )
        if self.report is diagnostic:
            diagnostic(f"{outcome}: {message} {safe}".rstrip())
        else:
            self.report(f"{outcome}: {summary}")
            diagnostic(f"Inspect {path} and retry. {safe}".rstrip())
        if match.rule.blocking:
            raise ValueError(message)

    def prepare(self, read: Callable[[], list[Item]], *, immutable: bool = False, whole_tree: bool = False) -> None:
        if not self.matches:
            return
        try:
            items = read()
        except (OSError, ValueError, RuntimeError) as exc:
            for match in self.matches:
                self.finding(match, str(exc))
            return
        if not immutable:
            self.snapshots.append((read, items))
        if whole_tree:
            self.report(f"Checking {len(items)} working-tree files. Matching review policies: {len(self.matches)}.")
        for match in self.matches:
            self.inspect(match, items, whole_tree=whole_tree)

    def _label(self, items: list[Item]) -> str:
        message = items and items[0].message and not items[0].revision
        if self.event == "commit":
            if items and items[0].external:
                return "merge conflict context"
            return "commit message" if message else "staged content"
        if self.event == "push":
            return "pull request text" if message else "outgoing history"
        return "content"

    def inspect(self, match: Match, items: list[Item], *, local_only: bool = False, whole_tree: bool = False) -> None:
        rule = match.rule
        label = self._label(items)
        covered = []
        findings = []
        for item in items:
            if (
                not item.message
                and not item.external
                and any(pattern.fullmatch(item.path) for pattern in rule.exemptions)
            ):
                continue
            if item.content is None or any(p.search(item.path) or p.search(item.content) for p in rule.patterns):
                if whole_tree:
                    reason = "unsupported" if item.content is None else "forbidden"
                    findings.append(f"{reason}: {json.dumps(item.path, ensure_ascii=False)}")
                    continue
                location = f"{item.revision} {item.path or 'message'}".strip()
                self.finding(match, f"Forbidden or unsupported candidate at {location}", location, label=label)
                return
            if not local_only and rule.instructions:
                covered.append(item)
        if findings:
            count = len(findings)
            summary = f"{count} file{'s' if count != 1 else ''} flagged by local checks."
            if rule.instructions:
                summary += " Skipped provider assessment for this policy."
            self.finding(match, "\n".join([summary, *findings]), summary)
            return
        if covered:
            batches = list(_tree_batches(covered)) if whole_tree or self.event in ("commit", "push") else [covered]
            for index, batch in enumerate(batches, 1):
                description = f"{label} batch {index}/{len(batches)}" if len(batches) > 1 else label
                self._queue(match, batch, description, whole_tree=whole_tree)

    def _queue(self, match: Match, items: list[Item], label: str, *, whole_tree: bool = False) -> None:
        candidate = json.dumps([asdict(item) for item in items], ensure_ascii=False)
        scope = "working-tree-v1" if whole_tree else 2
        key = digest(repr((scope, self.checker, self.event, match, self.context, self.destinations, candidate)))
        record = self.directory / f"{key}.json"
        if (
            record.is_file()
            and not record.is_symlink()
            and record.read_bytes() == (json.dumps({"approved": key}, indent=2) + "\n").encode()
        ):
            kind = "text" if items[0].message and not items[0].revision else "content"
            self.report(f"{self.event}: reused matching {kind} approval for policy {match.rule.key} ({label})")
        else:
            self.pending.append(Assessment(match, candidate, record, label))

    def authorize_provider(self) -> None:
        """Reserve advisory work for overlap after required assessments pass."""
        if not any(job.match.rule.blocking for job in self.pending):
            return
        advisory = [job for job in self.pending if not job.match.rule.blocking]
        self.pending = [job for job in self.pending if job.match.rule.blocking]
        self.finish()
        self.verify()
        self.pending = advisory

    def finish(self) -> None:
        while self.pending:
            job = self.pending.pop(0)
            match, candidate, record = job.match, job.candidate, job.record
            try:
                passed, detail = assess(self.event, match.rule.instructions, candidate, self.cancellation, self.checker)
            except ProviderFailure as exc:
                passed, detail = False, str(exc)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                passed, detail = False, type(exc).__name__
            if not passed:
                self.finding(match, detail, label=job.label, candidate_bytes=len(candidate.encode()))
            else:
                write_json(record, {"approved": record.stem})
                self.report(f"{self.event}: policy {match.rule.key} approved {job.label}")

    def message(self, *texts: str) -> None:
        self.prepare(lambda: [Item("", text, message=True) for text in texts])
        self.finish()
        self.verify()

    def subject_data(self) -> str:
        if not self.snapshots:
            return "Candidate unavailable for inspection"
        rows = [asdict(item) for item in self.snapshots[0][1] if item.content is not None]
        return json.dumps(rows, ensure_ascii=False)[:200_000]

    def alongside(self, generate: Callable[[], str]) -> str:
        """Overlap generation with advisory checks only after mandatory approval."""
        self.authorize_provider()
        if not self.pending:
            return generate()
        with ThreadPoolExecutor(max_workers=2) as pool:
            try:
                content = pool.submit(copy_context().run, self.finish)
                generated = pool.submit(copy_context().run, generate)
                jobs: list[Future[Any]] = [content, generated]
                for job in as_completed(jobs):
                    job.result()
                return generated.result()
            except BaseException:
                self.cancellation.cancel()
                raise


_BATCH_BYTES = 200_000
_CONTEXT_CHARS = 256


@dataclass(frozen=True)
class _Excerpt(Item):
    excerpt_start: int = 0


def _encoded_size(item: Item) -> int:
    # Each entry contributes either the array brackets or a comma and space.
    return len(json.dumps(asdict(item), ensure_ascii=False).encode()) + 2


def _tree_parts(item: Item) -> Iterator[tuple[Item, int]]:
    size = _encoded_size(item)
    if size <= _BATCH_BYTES:
        yield item, size
        return

    text = item.content
    assert text is not None  # Local inspection rejects unsupported content before batching.
    start = 0
    while start < len(text):
        # Bound the serialized bytes, including JSON escaping, without splitting UTF-8 characters.
        budget = _BATCH_BYTES - _encoded_size(
            _Excerpt(item.path, "", item.revision, item.message, item.external, start)
        )
        low, high = start, min(len(text), start + budget)
        while low < high:
            mid = (low + high + 1) // 2
            if len(json.dumps(text[start:mid], ensure_ascii=False).encode()) - 2 <= budget:
                low = mid
            else:
                high = mid - 1
        if low <= start + _CONTEXT_CHARS and low < len(text):
            raise ValueError("File metadata exceeds the policy batch limit")
        part = _Excerpt(item.path, text[start:low], item.revision, item.message, item.external, start)
        yield part, _encoded_size(part)
        if low == len(text):
            return
        start = low - _CONTEXT_CHARS


def _tree_batches(items: list[Item]) -> Iterator[list[Item]]:
    """Preserve whole files where possible and overlap adjacent excerpts for context."""
    batch: list[Item] = []
    size = 0
    for source in items:
        for item, length in _tree_parts(source):
            if batch and size + length > _BATCH_BYTES:
                yield batch
                batch, size = [], 0
            batch.append(item)
            size += length
    if batch:
        yield batch


def roots(root: Path, *, include_references: bool = False) -> list[Path]:
    workspace = select_workspace(root, OPTIONS.get().workspace)
    if workspace:
        from agent_flow.workspaces import require_member_checkout

        return [
            require_member_checkout(workspace, m).root
            for m in workspace.members
            if include_references or m.role != "reference"
        ]
    checkout = SubprocessGitAdapter(root).checkout_info()
    if not checkout:
        raise ValueError("Policy inspection requires a checkout")
    return [checkout.root]


def _explain_destinations(path: Path) -> tuple[str, ...]:
    from agent_flow.catalog import load_catalog
    from agent_flow.commits import publish_remote

    git = SubprocessGitAdapter(path)
    checkout = git.checkout_info()
    if not checkout or not checkout.branch or not checkout.remotes:
        return ()
    catalog = load_catalog(policy_lookup=True)
    repository = catalog.match(git, checkout) if catalog else None
    try:
        remote = publish_remote(checkout, repository) if repository else None
        _, urls, _ = push_plan(git, checkout.branch, remote)
    except (ValueError, RuntimeError) as exc:
        click.echo(f"Push destination unavailable: {exc}", err=True)
        return ()
    return destination_names(urls)


def explain(root: Path) -> None:
    homes = Homes.load()
    for path in roots(root, include_references=True):
        sources = identities(path)
        destinations = _explain_destinations(path)
        for label, names in (("source", sources), ("destination", destinations)):
            for identity in names:
                click.echo(
                    f"{label} {identity} personal={homes.personal} project={homes.route(identity) or homes.personal}"
                )
        matches = select(path, "")
        additional = tuple(name for name in destinations if name not in sources)
        if additional and configured():
            matches += matches_for(path, "push", additional)
        if not matches:
            click.echo("No applicable policies")
        for match in matches:
            rule = match.rule
            click.echo(
                f"{rule.name} ({rule.key}) from {rule.home} matched {match.reason} on {match.identity}: {', '.join(rule.events)} {'blocking' if rule.blocking else 'advisory'}"
            )


def _assess_all(checks: list[Check], cancel: ReviewCancellation) -> None:
    try:
        for check in checks:
            check.finish()
    except BaseException:
        cancel.cancel()
        raise


def review(root: Path, *, documents: tuple[Path, ...] = (), whole_tree: bool = False) -> Callable[[], None]:
    """Run the checks and return a live-input recheck for deferred gate writes."""
    with review_checks(root, documents=documents, whole_tree=whole_tree) as (_, _, approve, _):
        approve()
    return approve


def _inspect_review_context(check: Check, frozen: Inputs, files: set[str], documents: list[Item]) -> None:
    # Batch mandatory context into one assessment per policy, excluding already checked items.
    seen = set(check.snapshots[0][1])
    context = list(documents)
    seen.update(documents)
    for name in sorted(files):
        item = frozen.file(name, None)
        if item.content is None and not (frozen.root / name).exists():
            continue
        if item not in seen:
            context.append(item)
    for match in check.matches:
        check.inspect(match, context, local_only=not match.rule.blocking)


@contextmanager
def _review_view(root: Path, checks: list[Check], documents: tuple[Path, ...]) -> Iterator[ReviewView | None]:
    if not documents or not any(check.matches for check in checks):
        yield None
        return
    expected = review_documents(root, documents)
    protected = {check.root: check for check in checks if check.matches and check.snapshots}
    for check in checks:
        if check.root not in protected:
            for match in check.matches:
                check.inspect(match, expected, local_only=True)
    if not protected:
        yield None
        return
    first = next(iter(protected.values()))
    first.snapshots.append((lambda: review_documents(root, documents), expected))
    with TemporaryDirectory(prefix="agent-flow-candidate-") as directory:
        view = Path(directory).resolve() / "checkout"
        view.mkdir()
        workspace = select_workspace(root, OPTIONS.get().workspace)
        sources = [workspace.member_path(m) for m in workspace.members] if workspace else [root]
        for source in sources:
            destination = view / source.relative_to(root)
            if source in protected:
                check = protected[source]
                files = review_copy(source, destination, check.snapshots[0][1], documents)
                _inspect_review_context(check, Inputs(destination), files, expected)
            else:
                destination.parent.mkdir(exist_ok=True, parents=True)
                destination.symlink_to(source, target_is_directory=True)
        yield ReviewView(view, freeze_documents(root, view, documents, sources, expected))


def _absence_guard(root: Path, include_references: bool) -> Callable[[], None]:
    def verify() -> None:
        if configured() and any(select(path, "review") for path in roots(root, include_references=include_references)):
            raise ValueError("Compliance policy changed. Retry.")

    return verify


def _prepare_review(checks: list[Check], whole_tree: bool) -> None:
    if whole_tree and not any(check.matches for check in checks):
        diagnostic("No applicable review policies.")
    for check in checks:
        inputs = Inputs(check.root)
        check.prepare(inputs.working_tree if whole_tree else inputs.review, whole_tree=whole_tree)


@contextmanager
def review_checks(
    root: Path,
    *,
    documents: tuple[Path, ...] = (),
    whole_tree: bool = False,
) -> Iterator[tuple[ReviewCancellation | None, Callable[[], None] | None, Callable[[], None], ReviewView | None]]:
    if not configured():
        if whole_tree:
            diagnostic("No applicable review policies.")
        verify_absence = _absence_guard(root, bool(documents))
        yield None, verify_absence, verify_absence, None
        return
    cancel = ReviewCancellation()
    checks = [Check(path, "review", cancellation=cancel) for path in roots(root, include_references=bool(documents))]
    _prepare_review(checks, whole_tree)

    with _review_view(root, checks, documents) as view, ThreadPoolExecutor(max_workers=1) as pool:
        for check in checks:
            check.authorize_provider()
        future = pool.submit(_assess_all, checks, cancel)

        def verify() -> None:
            for check in checks:
                check.verify()

        def approve() -> None:
            future.result()
            verify()

        try:
            yield cancel, verify, approve, view
            if view:
                verify()
        except BaseException:
            cancel.cancel()
            raise


def destination_names(urls: list[str]) -> tuple[str, ...]:
    return tuple(policy_identity(url) for url in urls)


def push_plan(git: SubprocessGitAdapter, branch: str, remote: str | None) -> tuple[str, list[str], bool]:
    name = (
        remote
        or git._config_value(f"branch.{branch}.pushRemote")
        or git._config_value("remote.pushDefault")
        or git.branch_remote(branch)
        or "origin"
    )
    urls = git.push_urls(name)
    if not urls:
        raise ValueError("Cannot establish push destinations")
    if remote:
        return name, urls, False
    custom = any(
        git._config_value(key) is not None
        for key in (f"remote.{name}.push", f"remote.{name}.mirror", "push.followTags", "push.recurseSubmodules")
    )
    upstream = git.upstream(branch)
    return (
        name,
        urls,
        bool(
            custom
            or git._config_value("push.default") not in (None, "simple", "current")
            or (upstream and upstream[1] != branch)
        ),
    )


@dataclass(frozen=True)
class PushChecks:
    destinations: tuple[Check, ...]
    remote: str | None = None
    guard: PushGuard | None = None

    def verify(self) -> None:
        for destination in self.destinations:
            destination.verify()


def outstanding_destinations(root: Path, branch: str, remote: str | None, head: str) -> bool:
    """The fetch remote alone cannot establish completion of a protected multi-URL push."""
    if not remote or not configured():
        return False
    inputs = Inputs(root)
    urls = inputs.git.push_urls(remote)
    if len(urls) < 2 or not any(select(root, "push", (identity,)) for identity in destination_names(urls)):
        return False
    return any(not delivered(inputs, inputs.tip(url, branch), head) for url in urls)


def delivered(inputs: Inputs, tip: str, head: str) -> bool:
    return bool(tip) and inputs.git.contains_commit(tip, head)


def publication(root: Path, branch: str, remote: str | None, report: Callable[[str], None] = diagnostic) -> PushChecks:
    if not configured():
        return PushChecks((Check(root, "push"),))
    inputs = Inputs(root)
    git = inputs.git
    plan = push_plan(git, branch, remote)
    name, urls, custom = plan
    destinations = tuple(Check(root, "push", (identity,), report) for identity in destination_names(urls))
    head = None
    if any(check.matches for check in destinations):
        head = git.ref("HEAD")
        if not head or git.current_branch() != branch:
            raise ValueError("Missing or changed push head")
    tips: list[PushDestination] = []
    for url, check in zip(urls, destinations, strict=True):
        check.guards.append(lambda: push_plan(git, branch, remote) == plan)
        if head is None:
            continue
        if custom:
            raise ValueError("Cannot verify configured push refspecs. Use an explicit single branch destination.")
        if check.matches and check.context != (branch, head):
            raise ValueError("Compliance candidate changed. Retry.")
        tips.append(prepare_destination(inputs, branch, url, check, head, multiple=len(urls) > 1))
    guard = PushGuard(head, tuple(tips), report) if head else None
    checks = PushChecks(destinations, name if guard else None, guard)
    for check in checks.destinations:
        check.finish()
    checks.verify()
    return checks


def prepare_destination(
    inputs: Inputs, branch: str, url: str, check: Check, head: str, *, multiple: bool
) -> PushDestination:
    tip = inputs.tip(url, branch)
    if multiple and delivered(inputs, tip, head):
        check.guards.append(lambda: inputs.tip(url, branch) == tip)
        return PushDestination(url, tip, delivered=True)
    if not check.matches:
        return PushDestination(url, None)
    if tip and not inputs.git.contains_commit(head, tip):
        raise ValueError("Protected push requires a fast-forward. Reconcile the branch and retry.")
    check.guards.append(lambda: inputs.tip(url, branch) == tip)
    check.prepare(lambda: inputs.outgoing(head, tip), immutable=True)
    return PushDestination(url, tip)
