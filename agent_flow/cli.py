"""Click command line interface for agent-flow."""

from __future__ import annotations

import json
import os
import shlex
import threading
import tomllib
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any, BinaryIO

import click

from agent_flow import design_review as design
from agent_flow import library_docs, scoped_config, transitions, workspace_coverage
from agent_flow.activity import ActivityOpener, activity, activity_destination, open_activity, watch_result
from agent_flow.adapters import PROVIDERS, codex_review_args
from agent_flow.adapters.agent_cli import (
    AgentCliAdapter,
    AgentCliCommandNotFoundError,
    AgentCliInvocation,
    SubprocessAgentCliAdapter,
    _open_review_log,
    resolve_executable,
)
from agent_flow.adapters.capture import CaptureAdapter, CaptureCommandNotFoundError, SubprocessCaptureAdapter
from agent_flow.adapters.clock import Clock, SystemClock
from agent_flow.adapters.codex_wake import THREAD_VARIABLE, CodexWake, CodexWakeError, SubprocessCodexWake
from agent_flow.adapters.github import GhGitHubAdapter, GitHubAdapter
from agent_flow.adapters.structured_review import (
    StructuredReviewAdapter,
    StructuredReviewResult,
    SubprocessStructuredReviewAdapter,
)
from agent_flow.alignment import ALIGNMENT_SCHEMA, human_alignment_report, validate_alignment_report
from agent_flow.behaviors import review_behaviors, reviewer_prompts, run_behaviors
from agent_flow.behaviors import review_status as behavior_review_status
from agent_flow.brief import is_numbered_brief_reference, resolve_brief_path, validate_brief
from agent_flow.catalog import Catalog
from agent_flow.components import authority_paths, component_rows
from agent_flow.config import CONFIG_FILE_NAME, ConfigError, config_help, default_config, load_config, validate_config
from agent_flow.defaults import BEHAVIORS_AUTHOR, LUNA
from agent_flow.executions import BriefReviewRequiredError
from agent_flow.flavors import FLAVOR_SURFACES, RETIRED_SURFACE_IDS
from agent_flow.models import GateName, ProjectConfig, ValidationMessage
from agent_flow.paths import discover_root
from agent_flow.practice_review import (
    ARCHITECTURE,
    KINDS,
    TESTING,
    PracticeKind,
    human_review_report,
    review_config,
    review_schema,
    validate_review_report,
)
from agent_flow.project import Project
from agent_flow.review_schema import ReportViolations
from agent_flow.storage import LockOpener, local_lock
from agent_flow.templates import render_template
from agent_flow.trunk import CatalogGit, TrunkGit
from agent_flow.workflow import (
    PROMPT_NAMES,
    ActiveChangeExistsError,
    SyncReport,
    activate_change,
    alignment_review_plan,
    artifacts_add,
    artifacts_list,
    artifacts_validate,
    current,
    design_review_plan,
    doctor,
    finish_change,
    gate_review_plan,
    gate_status,
    invalidate_gate,
    launch_plan,
    mark_gate_clean,
    new_change,
    paths_dict,
    practice_review_plan,
    render_prompt,
    status,
    sync_project,
    validate_all,
    validate_workbook,
    workbook_append,
)
from agent_flow.workspace_records import Workspace


def main() -> None:
    """Run the CLI."""

    try:
        cli()
    except (OSError, ValueError, RuntimeError) as exc:
        click.ClickException(str(exc)).show()
        raise SystemExit(1) from exc


_HOME_HELP = "Select the work home. With routes, select fallback storage for unmatched projects only."


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--home", type=click.Path(path_type=Path), help=_HOME_HELP)
@click.option(
    "--config", "config_path", type=click.Path(path_type=Path), help="Explicit external repository configuration."
)
@click.option("--mode", type=click.Choice(["embedded", "stealth"]), default=None)
@click.option("--execution", default=None, help="Explicitly select an execution owned by this checkout.")
@click.option("--workspace", default=None, help="Select a multi-repository workspace by ID.")
@click.pass_context
def cli(
    ctx: click.Context,
    home: Path | None,
    config_path: Path | None,
    mode: str | None,
    execution: str | None,
    workspace: str | None,
) -> None:
    """Manage agentic coding workflows."""
    from agent_flow.storage import OPTIONS, StorageOptions

    if workspace is not None and (mode is not None or config_path is not None):
        raise click.UsageError("--workspace cannot be combined with --mode or --config")
    token = OPTIONS.set(StorageOptions(home, config_path, mode, execution, workspace))
    ctx.call_on_close(lambda: OPTIONS.reset(token))


@cli.command("diff-review")
@click.argument("target", required=False)
@click.argument("directory", required=False, type=click.Path(path_type=Path))
@click.option("--base", help="Local base ref (defaults to origin's default branch).")
@click.option("--dry-run", is_flag=True, help="Preview PR feedback without posting it. Local reviews always preview.")
@click.option("--output", type=click.Path(path_type=Path), help="New directory for the preview.")
def diff_review_command(
    target: str | None, directory: Path | None, base: str | None, dry_run: bool, output: Path | None
) -> None:
    """Preview local changes or review and publish feedback on a GitHub PR URL.

    Use 'diff-review publish DIRECTORY' to post a previously saved PR preview.
    Use 'diff-review refresh DIRECTORY --output NEW_DIRECTORY' to renew it for review.
    """
    from agent_flow.diff_review import review_local
    from agent_flow.pr_review import default_preview, publish_saved, review_pull_request

    if target == "publish":
        if directory is None or base or dry_run or output:
            raise click.UsageError("Use diff-review publish DIRECTORY")
        publish_saved(directory)
    elif target == "refresh" and directory is not None:
        if base or dry_run or output is None:
            raise click.UsageError("Use diff-review refresh DIRECTORY --output NEW_DIRECTORY")
        publish_saved(directory, refresh_to=output)
    elif directory is not None:
        raise click.UsageError("Only diff-review publish and refresh accept a saved preview directory.")
    elif target and "://" in target:
        if base:
            raise click.UsageError("A PR URL already selects its base.")
        if output and not dry_run:
            raise click.UsageError("Use --dry-run with --output to save a PR preview.")
        review_pull_request(target, dry_run=dry_run, output=output)
    else:
        review_local(target, base, output or default_preview("diff"))


@cli.group("home")
def home_commands() -> None:
    """Manage the personal work repository location."""


@cli.group("config")
def config_commands() -> None:
    """Reconcile the current checkout's config with its portable copy."""


@config_commands.command("import")
@click.option("--force", is_flag=True, help="Replace a divergent portable copy.")
def config_import(force: bool) -> None:
    """Verify the checkout config on catalog trunk before importing into the work home."""
    from agent_flow.config_transfer import transfer_config

    click.echo(transfer_config("import", force=force))


@config_commands.command("apply")
@click.option("--force", is_flag=True, help="Replace a divergent checkout config.")
def config_apply(force: bool) -> None:
    """Apply the portable config to the current checkout."""
    from agent_flow.config_transfer import transfer_config

    click.echo(transfer_config("apply", force=force))


@cli.group("workspace")
def workspace_commands() -> None:
    """Create, inspect and retire multi-repository workspaces."""


WORKSPACE_GUIDANCE = (
    "Use the current checkout by default. If changes span multiple repositories, "
    "propose a workspace to coordinate them. Create one only when the user explicitly requests or approves it."
)


@click.group("workspace", short_help="Use only on explicit request or approval.", epilog=WORKSPACE_GUIDANCE)
def agent_workspace_commands() -> None:
    """Coordinate changes across repositories in separate clones."""


@workspace_commands.command("create", epilog=WORKSPACE_GUIDANCE)
@click.argument("workspace_id")
@click.option("--repo", "changed", multiple=True)
@click.option("--reference", "references", multiple=True)
@click.option("--branch")
def workspace_create(
    workspace_id: str, changed: tuple[str, ...], references: tuple[str, ...], branch: str | None
) -> None:
    """Clone the selected repositories and their submodules recursively for a new workspace."""
    from agent_flow import workspaces
    from agent_flow.adapters.git_write import SubprocessGitWriter
    from agent_flow.catalog import require_catalog
    from agent_flow.storage import workspace_home

    catalog = require_catalog()
    result = workspaces.create(
        workspace_home(), catalog, SubprocessGitWriter(), workspace_id, changed, references, branch
    )
    _json(workspaces.creation_result(result, catalog))


@workspace_commands.command("add")
@click.argument("workspace_id")
@click.option("--repo", "changed", multiple=True)
@click.option("--reference", "references", multiple=True)
def workspace_add(workspace_id: str, changed: tuple[str, ...], references: tuple[str, ...]) -> None:
    """Clone new members with submodules recursively or promote a reference member."""
    from agent_flow import workspaces
    from agent_flow.adapters.git_write import SubprocessGitWriter
    from agent_flow.catalog import require_catalog
    from agent_flow.storage import workspace_home

    catalog = require_catalog()
    result = workspaces.add(workspace_home(), catalog, SubprocessGitWriter(), workspace_id, changed, references)
    _json(workspaces.creation_result(result, catalog))


@workspace_commands.command("list")
@click.option("--all", "all_records", is_flag=True)
@click.option("--json", "json_output", is_flag=True)
def workspace_list(all_records: bool, json_output: bool) -> None:
    """List local workspace clones and their deletion status."""
    from agent_flow import workspaces
    from agent_flow.catalog import require_catalog
    from agent_flow.storage import workspace_home

    require_catalog()
    report = workspaces.list_workspaces(workspace_home(), workspaces.WorkspaceFiles(), all_records=all_records)
    _print_workspaces(report, json_output=json_output)


@workspace_commands.command("delete")
@click.argument("workspace_id")
@click.option("--force", is_flag=True, help="Delete clones even when they contain local work.")
def workspace_delete(workspace_id: str, force: bool) -> None:
    """Remove local clones and bindings while retaining portable work records."""
    from agent_flow import workspaces
    from agent_flow.catalog import require_catalog
    from agent_flow.storage import workspace_home

    require_catalog()
    _json(workspaces.delete(workspace_home(), workspaces.WorkspaceFiles(), workspace_id, force=force))


@workspace_commands.command("gc")
@click.option("--apply", is_flag=True, help="Delete workspaces eligible for collection.")
@click.option("--json", "json_output", is_flag=True)
def workspace_gc(apply: bool, json_output: bool) -> None:
    """Report which finished workspaces can be safely removed."""
    from agent_flow import workspaces
    from agent_flow.catalog import require_catalog
    from agent_flow.storage import workspace_home

    report = workspaces.collect(
        workspace_home(), require_catalog(), _adapters().github, workspaces.WorkspaceFiles(), apply=apply
    )
    _print_workspaces(report, json_output=json_output)


def _print_workspaces(report: dict, *, json_output: bool) -> None:
    if json_output:
        _json(report)
        return
    for row in report["workspaces"]:
        status = row.get("verdict") or (row["deletion"] or {}).get("status", "record only")
        deleted = " [deleted]" if row.get("deleted") else ""
        click.echo(f"{row['id']} ({row['branch']}) {status}{deleted}")
        if row.get("reason"):
            click.echo(f"  {row['reason']}")
        if row["last_activity"]:
            click.echo(f"  Last activity {row['last_activity']}")
        for member in row["members"]:
            state = f", {member['state']}" if member.get("state") else ""
            request = f" {member['pull_request']}" if member.get("pull_request") else ""
            click.echo(f"  {member['repository']} ({member['role']}{state}){request}")
        for reason in (row["deletion"] or {}).get("reasons", []):
            click.echo(f"  {reason}")


agent_workspace_commands.add_command(workspace_create)
agent_workspace_commands.add_command(workspace_add)


@cli.group("policy")
def policy_commands() -> None:
    """Inspect opt-in compliance rules or check changes or entire working trees."""


@policy_commands.command("explain")
def policy_explain() -> None:
    """Explain source and push destination policies without running reviewers."""
    from agent_flow.compliance import explain

    explain(Path.cwd())


@policy_commands.command("check")
@click.option(
    "--all",
    "whole_tree",
    is_flag=True,
    help="Check all current tracked and non-ignored untracked files, including unchanged files. "
    "Instruction policies may send these files to the reviewer in batches. Excludes Git history.",
)
def policy_check(whole_tree: bool) -> None:
    """Check proposed changes in the checkout or writable workspace members."""
    from agent_flow.compliance import review

    review(Path.cwd(), whole_tree=whole_tree)
    click.echo("Policy check completed.")


@cli.command("commit")
@click.option("--force", is_flag=True, help="Override the catalog's protected-branch rule.")
def commit_command(force: bool) -> None:
    """Commit staged changes with a generated subject, staging all if needed."""
    _commit_changes(force=force, publish=False)


@cli.command("commit-and-publish")
@click.option("--force", is_flag=True, help="Override the catalog's protected-branch rule.")
def commit_and_publish(force: bool) -> None:
    """Commit pending work, catch up listed branches, and publish when ready."""
    _operator_publication(publish=True, force=force)


@cli.command("catch-up")
@click.option("--force", is_flag=True, help="Override the catalog's protected-branch rule.")
def catch_up(force: bool) -> None:
    """Reconcile a clean, catalog-listed branch locally with its remote and integration base."""
    _operator_publication(publish=False, force=force)


def _operator_publication(*, publish: bool, force: bool) -> None:
    from agent_flow.adapters.git import SubprocessGitAdapter
    from agent_flow.catalog import load_catalog
    from agent_flow.commits import require_checkout
    from agent_flow.storage import OPTIONS
    from agent_flow.workspace_records import select_workspace

    catalog = load_catalog()
    options = OPTIONS.get()
    workspace = (
        select_workspace(Path.cwd(), options.workspace)
        if options.workspace or not (options.mode or options.config)
        else None
    )
    if not workspace:
        checkout = require_checkout(Path.cwd())
        if catalog is None or catalog.match(SubprocessGitAdapter(checkout.root), checkout) is None:
            if publish:
                _commit_checkout(checkout.root, None, force=force, publish=True)
                return
            raise click.ClickException("catch-up requires a listed repository catalog entry")
    _publication(None, publish=publish, agent_operation=False, force=force)


def _commit_changes(*, force: bool, publish: bool) -> None:
    from agent_flow.catalog import load_catalog, require_catalog
    from agent_flow.storage import OPTIONS, workspace_home
    from agent_flow.workspace_records import select_workspace
    from agent_flow.workspaces import locked_workspace

    catalog = load_catalog()
    if workspace := select_workspace(Path.cwd(), OPTIONS.get().workspace):
        with locked_workspace(workspace.id, workspace_home()) as current:
            _commit_workspace(current, catalog or require_catalog(), force=force, publish=publish)
    else:
        _commit_checkout(Path.cwd(), catalog, force=force, publish=publish)


def _commit_workspace(
    workspace: Workspace,
    catalog: Catalog,
    *,
    force: bool,
    publish: bool,
) -> None:
    from agent_flow.adapters.commit_subject import CodexSubjectGenerator
    from agent_flow.adapters.git_write import SubprocessGitWriter
    from agent_flow.commits import workspace_commit

    outcomes, failed = workspace_commit(
        workspace,
        catalog,
        SubprocessGitWriter(),
        CodexSubjectGenerator(),
        force=force,
        publish=publish,
    )
    for member in workspace.members:
        if member.name in outcomes:
            steps = outcomes[member.name]
            click.echo(f"{member.name}: " + "; ".join(step.describe() for step in steps))

    if failed:
        raise click.exceptions.Exit(1)
    if not outcomes:
        click.echo("Nothing to commit.")


def _commit_checkout(
    root: Path,
    catalog: Catalog | None,
    *,
    force: bool,
    publish: bool,
) -> None:
    from agent_flow.adapters.commit_subject import CodexSubjectGenerator
    from agent_flow.adapters.git import SubprocessGitAdapter
    from agent_flow.adapters.git_write import SubprocessGitWriter
    from agent_flow.commits import make_commit, preflight, push_commit, require_checkout

    writer = SubprocessGitWriter()
    checkout = require_checkout(root)
    repository = catalog.match(SubprocessGitAdapter(checkout.root), checkout) if catalog else None
    target = preflight(checkout, repository, force=force, publish=publish)
    subject = make_commit(
        target,
        writer,
        CodexSubjectGenerator(),
        report_subject=click.echo,
    )
    if subject is None:
        raise click.ClickException("No changes to commit.")
    if publish:
        push_commit(target, writer)


@home_commands.command("init")
@click.argument("path", type=click.Path(path_type=Path))
def home_init(path: Path) -> None:
    """Select a work directory without initializing or changing Git."""
    from agent_flow.storage import initialize_home

    try:
        click.echo(str(initialize_home(path)))
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


@click.group("execution")
def execution_commands() -> None:
    """Manage independent stealth execution attempts."""


@execution_commands.command("list")
def execution_list() -> None:
    from agent_flow.executions import require_stealth
    from agent_flow.storage import read_json

    config = _config()
    require_stealth(config)
    assert config.paths.project_store is not None
    _json([read_json(path) for path in sorted((config.paths.project_store / "executions").glob("*/execution.json"))])


@execution_commands.command("update")
@click.argument("action", type=click.Choice(["pause", "resume", "abandon", "adopt", "rebind"]))
def execution_update(action: str) -> None:
    """Update the selected execution; use --execution ID for explicit selection."""
    from agent_flow.executions import update_execution

    _json(update_execution(_config(), action))


@cli.command("close")
@click.argument("brief")
def close_command(brief: str) -> None:
    """Close a stealth brief after completing an execution of its current revision."""
    from agent_flow.executions import close_brief

    _json(close_brief(_config(), brief))


@cli.command("remote-alias")
@click.argument("remote")
def remote_alias(remote: str) -> None:
    """Associate another remote URL with the current stealth project."""
    from agent_flow.storage import add_remote_alias

    click.echo(add_remote_alias(_config().paths, remote))


@cli.command()
@click.option("--name", default=None, help="Project display name.")
@click.option(
    "--flavor",
    default="python-lib",
    type=click.Choice(list(FLAVOR_SURFACES)),
    show_default=True,
)
@click.option(
    "--agent/--no-agent", "launch_agent", default=True, help="Launch the configuration assistant after bootstrap."
)
@click.option("--provider", type=click.Choice(["codex", "claude"]), default=None, help="Agent provider to launch.")
@click.option("--mode", type=click.Choice(["embedded", "stealth"]), default=None)
def init(
    name: str | None,
    flavor: str,
    launch_agent: bool,
    provider: str | None,
    mode: str | None,
) -> None:
    """Initialize agent-flow in the current repository."""

    try:
        from agent_flow.storage import OPTIONS, register_project

        if OPTIONS.get().config is not None:
            raise click.UsageError(
                "init does not accept --config; use init --mode stealth to register a project, or configure to edit the selected config"
            )
        selected_mode = mode or OPTIONS.get().mode or "embedded"
        if selected_mode == "stealth":
            OPTIONS.set(replace(OPTIONS.get(), mode="stealth"))
            paths = register_project(discover_root(), name=name, flavor=flavor)
            project = Project(paths.root, load_config(paths.root))
        else:
            if mode == "embedded":
                OPTIONS.set(replace(OPTIONS.get(), mode="embedded"))
            project = Project.init(name=name, flavor=flavor)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Initialized agent-flow for {project.config.name} ({project.config.flavor}).")
    click.echo(f"Config: {project.config.paths.config}")
    if launch_agent:
        launched = _launch_adapter(project.config, "init-config", required=False, provider=provider)
        if not launched:
            click.echo("Agent-assisted configuration did not run; the default initialized workflow remains usable.")


def _catalog_options(command):
    command = click.option("--repo", multiple=True, help="Filter by OWNER/NAME. Repeatable.")(command)
    command = click.option("--org", multiple=True, help="Filter by organization. Repeatable.")(command)
    return click.option("--all", "all_projects", is_flag=True, help="Select catalog trunks in fresh isolated clones.")(
        command
    )


def _catalog_run(operation, org, repo, **kwargs):
    from agent_flow.catalog_config import run
    from agent_flow.catalog_runs import Selection

    adapters = _adapters()
    result = run(
        operation,
        Selection(org, repo, adapters.clock),
        adapters.trunk_git,
        adapters.structured_review,
        lambda text: click.echo(text, err=True),
        **kwargs,
    )
    scoped_config.emit(result)
    if not result["ok"]:
        raise click.exceptions.Exit(1)


@config_commands.command("audit")
@_catalog_options
def audit(all_projects: bool, org: tuple[str, ...], repo: tuple[str, ...]) -> None:
    """Audit external configuration against catalog trunks without writes or agents."""
    _catalog_run("audit", org, repo, invalid=not all_projects)


@cli.command()
@_catalog_options
@click.option("--workers", multiple=True, help="One positive concurrency limit for --all. Defaults to four.")
@click.option("--dry-run", is_flag=True, help="Validate fresh proposals without publishing or saving retry history.")
@click.option(
    "--retry-failed",
    is_flag=False,
    flag_value="",
    default=None,
    metavar="[RUN-ID]",
    help="Retry only failures from the latest matching actual run or a named matching run.",
)
@click.option("--provider", type=click.Choice(["codex", "claude"]), default=None, help="Agent provider to launch.")
@click.option(
    "--scope",
    type=click.Choice(scoped_config.SCOPES),
    help="Registered stealth defaults to local. Project writes verify trunk.",
)
@click.option("--member", help="Workspace member OWNER/NAME.")
@click.option("--intended", type=click.Path(path_type=Path), help="Complete intended layer including inheritance.")
@click.option("--patch", type=click.Path(path_type=Path), help="Sparse TOML changes.")
@click.option("--remove", multiple=True, help="Remove an inherited dotted key.")
@click.option("--approve", help="Apply a matching preview token.")
def configure(
    all_projects: bool,
    org: tuple[str, ...],
    repo: tuple[str, ...],
    workers: tuple[str, ...],
    dry_run: bool,
    retry_failed: str | None,
    provider: str | None,
    scope: str | None,
    member: str | None,
    intended: Path | None,
    patch: Path | None,
    remove: tuple[str, ...],
    approve: str | None,
) -> None:
    """Launch configuration, approve a scoped update or run one configuration agent per catalog trunk with --all."""
    if all_projects or org or repo or workers or dry_run or retry_failed is not None:
        _catalog_run(
            "configure",
            org,
            repo,
            provider=provider,
            dry=dry_run,
            retry=retry_failed,
            workers=workers,
            invalid=not all_projects or any((intended, patch, remove, approve, scope, member)),
        )
        return
    if intended or patch or remove:
        scoped_config.emit(
            scoped_config.edit(
                "configure",
                scope or "local",
                member,
                approve,
                intended=intended,
                patch=patch,
                remove=remove,
                git=_adapters().trunk_git,
            )
        )
        return
    if approve:
        raise ValueError("Supply the previewed changes with --approve")

    config, load_error = _config_or_default(member)
    if load_error is not None:
        click.echo(
            "Warning: agent-flow.config could not be loaded; "
            "launching configure with repair context so the agent can repair it.",
            err=True,
        )
    status_text = _config_status(load_error)
    member_dirs: tuple[Path, ...] = ()
    if scope or member or config.paths.layered or config.workspace:
        layers = scoped_config.select(member)
        scope = scope or "local"
        target = layers.require(scope)
        if config.workspace:
            paths = layers.paths
            assert paths.project_store and paths.local_state and paths.work_home
            member_dirs = (
                paths.project_store,
                paths.local_state,
                paths.config.parent,
                paths.work_home / "config/projects" / paths.project_id,
            )
        click.echo(f"Configuration scope {scope} at {target}", err=True)
        status_text = (
            (status_text or "")
            + f"\nUse agent config diff --scope {scope} and agent configure --scope {scope} for {target}."
            + (f" Include --member {member}." if member else "")
        )
    _launch_adapter(
        config,
        "configure",
        provider=provider,
        config_status=status_text,
        selection=(scope or "local", member),
        member_dirs=member_dirs,
    )


@cli.command()
@click.option("--dry-run", is_flag=True, help="Preview all maintenance and gate migrations without writing.")
def sync(dry_run: bool) -> None:
    """Refresh workflow setup and migrate gate records on a best-effort basis."""

    report = SyncReport()
    try:
        config = sync_project(discover_root(), dry_run=dry_run, report=report)
    except Exception as exc:
        _print_sync_report(report, dry_run=dry_run)
        raise click.ClickException(str(exc)) from exc
    _print_sync_report(report, dry_run=dry_run)
    verb = "Previewed synchronization" if dry_run else "Synchronized agent-flow"
    click.echo(f"{verb} for {config.name} ({config.flavor}).")
    if config.paths.external:
        click.echo(f"External config: {config.paths.config}")
        return


def _print_sync_report(report: SyncReport, *, dry_run: bool) -> None:
    for change in report.changes:
        click.echo(f"{'Would: ' if dry_run else ''}{change}")
    if report.gates is None:
        click.echo("Gate migration: not run.")
        return
    for entry in report.gates.entries:
        failed = entry["outcome"] in {"failed", "discovery_failed"}
        detail = f": {entry['reason']}" if entry["reason"] else ""
        click.echo(f"{'Warning: ' if failed else ''}{entry['outcome']}: {entry['path']}{detail}", err=failed)
    totals = ", ".join(f"{name}={count}" for name, count in report.gates.totals.items())
    coverage = "complete" if report.gates.complete else "partial; work can continue"
    click.echo(f"Gate migration{' preview' if dry_run else ''}: {totals}; coverage={coverage}.")


@cli.command("new")
@click.argument("slug")
def new_command(slug: str) -> None:
    """Create a todo Change Brief with a normalized slug of at most 64 characters."""

    config = _config()
    try:
        path = new_change(config, slug)
    except (ConfigError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(str(path))


@cli.group()
def document() -> None:
    """Generate and maintain repository documentation."""


@document.command()
@click.argument("request", required=False)
@click.option("--resume", is_flag=True, help="Continue the last interrupted behavior run with its original request.")
def behaviors(request: str | None, resume: bool) -> None:
    """Consolidate behavior docs with Sol and run independent Luna reviews through completion."""

    config = _config()
    if config.workspace:
        raise click.ClickException(
            "behaviors is repository-scoped; enter a member and select --mode embedded or --mode stealth"
        )
    _prepare_launch_workspace(config, "behaviors")
    plan = launch_plan(config, provider="codex")
    if not _confirm_agent_launch(plan, "behaviors", config.paths.root):
        return
    try:
        run = run_behaviors(
            config.paths,
            partial(_behavior_author, config, plan),
            _behavior_readers(config),
            _adapters().structured_review,
            request,
            resume=resume,
            progress=click.echo,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(
            f"{exc}. Use agent-flow document behaviors --resume to continue an interrupted run."
        ) from exc
    record = run["record"]
    if record:
        click.echo(f"Review record: {record['record_path']}")
        for finding in record.get("reference_check", {}).get("findings", []):
            severity = "Blocking" if finding["blocking"] else "Advisory"
            click.echo(f"{severity}: {finding['source']}:{finding['line']} → {finding['target']}")
    if run["state"] != "ready":
        for issue in record.get("report", {}).get("findings", []):
            click.echo(f"{issue['id']}: {issue['fix']}")
        raise click.ClickException(f"Behavior run incomplete: {run['state']}")
    click.echo("Behavior reference ready: docs/behaviors/README.md")


cli.add_command(behaviors)


@document.command("features")
@click.argument("request", required=False)
def document_features(request: str | None) -> None:
    """Maintain the library feature reference for contributors."""
    _run_document("features", request)


@document.command("integration-guidelines")
@click.argument("request", required=False)
@click.option(
    "--consumer",
    multiple=True,
    type=click.Path(exists=True, file_okay=False, resolve_path=True, path_type=Path),
    help="Inspect this checkout read-only instead of automatic workspace siblings. Repeat for multiple consumers.",
)
def document_integration_guidelines(request: str | None, consumer: tuple[Path, ...]) -> None:
    """Discover caller workflows and verify guides with an independent consumer."""
    _run_document("integration-guidelines", request, consumer)


@document.command("transitions")
@click.argument("request", required=False)
def document_transitions(request: str | None) -> None:
    """Document active deployment and architecture transitions and retire completed work."""
    _run_document("transitions", request)


def _run_document(mode: str, request: str | None, consumers: tuple[Path, ...] = ()) -> None:
    config = _config()
    if config.workspace:
        raise click.ClickException(f"{mode} is repository-scoped. Enter a member checkout.")
    _prepare_launch_workspace(config, mode)
    plan = launch_plan(config, provider="codex")
    if not _confirm_agent_launch(plan, mode, config.paths.root):
        return
    try:
        author = _document_author(config, plan, mode, "")
        adapter = _adapters().structured_review
        if mode == "transitions":
            transitions.run_transitions(config.paths, author, adapter, request, click.echo)
        else:
            library_docs.run_library_docs(config.paths, author, adapter, request, click.echo, consumers)
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    title = {"transitions": "Transition", "features": "Feature", "integration-guidelines": "Integration guidelines"}[
        mode
    ]
    click.echo(f"{title} index ready: docs/{mode}/README.md")


@cli.command()
@click.argument("brief_or_request", required=False)
@click.option("--ad-hoc", is_flag=True, help="Do not create a durable brief for raw requests.")
@click.option("--provider", type=click.Choice(["codex", "claude"]), default=None, help="Agent provider to launch.")
def clarify(brief_or_request: str | None, ad_hoc: bool, provider: str | None) -> None:
    """Open a clarification loop."""

    config = _config()
    brief_path, objective = _clarify_target(config, brief_or_request, ad_hoc)
    if brief_path is not None:
        result = validate_brief(config, brief_path)
        click.echo(f"Brief: {brief_path}")
        click.echo(f"Brief validation: {'ok' if result.ok else 'needs work'}")
        click.echo("Clarification is not complete until a fresh ready brief quality gate is recorded.")
    _launch_adapter(config, "clarify", brief_path=brief_path, objective=objective, provider=provider)


def _clarify_target(config, brief_or_request: str | None, ad_hoc: bool) -> tuple[Path | None, str | None]:
    """Resolve a clarification target, creating a durable brief for a new request."""

    if ad_hoc:
        return None, brief_or_request or ""
    if not brief_or_request:
        return None, None
    try:
        return resolve_brief_path(config, brief_or_request), None
    except FileNotFoundError:
        try:
            return new_change(config, brief_or_request), None
        except (ConfigError, ValueError) as exc:
            raise click.ClickException(str(exc)) from exc


@cli.command()
@click.argument("brief_or_objective", required=False)
@click.option("--provider", type=click.Choice(["codex", "claude"]), default=None, help="Agent provider to launch.")
@click.option("--archive-current", is_flag=True, help="Preserve conflicting current work as an unfinished attempt.")
def implement(brief_or_objective: str | None, provider: str | None, archive_current: bool) -> None:
    """Implement a brief, ordinary Markdown request, or ad hoc objective, leaving Git unchanged."""

    config = _config()
    brief_path, objective = _implement_target(config, brief_or_objective)
    _launch_adapter(
        config,
        "implement",
        brief_path=brief_path,
        objective=objective,
        provider=provider,
        archive_current=archive_current,
    )


def _implement_target(config, brief_or_objective: str | None) -> tuple[Path | None, str | None]:
    """Resolve an implementation target to a managed brief or an ad hoc objective."""

    brief_path: Path | None = None
    objective: str | None = None
    if brief_or_objective:
        try:
            brief_path = resolve_brief_path(config, brief_or_objective)
        except FileNotFoundError as exc:
            if is_numbered_brief_reference(brief_or_objective):
                raise click.ClickException(
                    f"{exc}. Searched brief store: {config.paths.briefs}. "
                    "Check storage selection with --home, AGENT_FLOW_HOME, or agent-flow agent discover."
                ) from exc
            objective = brief_or_objective
    else:
        try:
            brief_path = resolve_brief_path(config, None)
        except FileNotFoundError:
            brief_path = None
    if brief_path is not None:
        _reject_archived_snapshot(config, brief_path)
        if config.workspace:
            try:
                config.workspace.require_workspace_target(brief_path.resolve())
            except ValueError as exc:
                raise click.ClickException(str(exc)) from exc
        if _is_markdown_request(config, brief_path):
            objective = f"Implement the ad hoc request in Markdown file {brief_path.resolve()}:\n\n{brief_path.read_text(encoding='utf-8')}"
            brief_path = None
        else:
            brief_path = brief_path.resolve()
    return brief_path, objective


def _reject_archived_snapshot(config: ProjectConfig, path: Path) -> None:
    """An unfinished archived attempt stays managed work; it is retried through its canonical brief."""

    archive = config.paths.done.parent / "archived"
    for candidate in (path.absolute(), path.resolve()):
        if candidate.is_relative_to(archive.absolute()) or candidate.is_relative_to(archive.resolve()):
            base = archive.absolute() if candidate.is_relative_to(archive.absolute()) else archive.resolve()
            brief_id = candidate.relative_to(base).parts[0]
            raise click.ClickException(
                f"{path} belongs to an archived unfinished attempt; implement its canonical brief {brief_id} instead"
            )


def _is_markdown_request(config: ProjectConfig, path: Path) -> bool:
    if not path.is_file() or path.suffix.lower() != ".md":
        return False
    managed_directories = (config.paths.briefs, config.paths.current, config.paths.done)
    return not any(
        path.absolute().is_relative_to(directory.absolute()) or path.resolve().is_relative_to(directory.resolve())
        for directory in managed_directories
    )


@cli.command("status")
@click.option("--explain", "explain_storage", is_flag=True, help="Show configuration and execution resolution.")
def status_command(explain_storage: bool) -> None:
    """Show workflow status."""

    config = _config()
    data = status(config)
    if explain_storage:
        _json({**data["storage"], **({"workspace": data["workspace"]} if "workspace" in data else {})})
    click.echo(f"Project: {config.name} ({config.flavor})")
    if data["current"]:
        click.echo(f"Current: {data['current']['id']}")
    else:
        click.echo("Current: none")
    click.echo(f"Briefs: {len(data['briefs'])}")
    click.echo(f"Brief review gate: {data['checks']['brief_review_gate']['state']}")
    click.echo(f"Implementation gate: {data['checks']['implementation_review_gate']['state']}")


@cli.command()
def finish() -> None:
    """Archive the current managed change."""

    try:
        result = finish_change(_config())
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps(result, indent=2))


_AGENT_FINISH_HELP = """
Guarded completion

\b
agent-flow agent finish --check [--local-only]
agent-flow agent finish BRIEF [--local-only]

Use --check for a read-only assessment. A blocked assessment exits zero.
Otherwise supply the active managed BRIEF by ID or unique padded sequence.
Finish rechecks eligibility and exits nonzero on refusal. Both flags default
to off. Delivery is required by default. Use --local-only only on explicit
user request to waive delivery for this brief. Independent review and workbook
approval remain required. Neither form publishes changes.

JSON includes brief, eligible, reasons, next_actions, basis and delivery.
A verified sign-off adds review_attempt. Successful closure adds closed,
git_action, remaining_changes and either archive (embedded) or execution
and canonical (external).

\b
Examples
agent-flow agent finish --check
agent-flow agent finish 0042-guard-agent-finish-and-recover-merged-briefs
"""


@cli.group(epilog=_AGENT_FINISH_HELP)
@click.option("--home", type=click.Path(path_type=Path), help=_HOME_HELP)
@click.option("--config", "config_path", type=click.Path(path_type=Path), help="Explicit external configuration.")
@click.option("--mode", type=click.Choice(["embedded", "stealth"]), default=None)
@click.option("--execution", default=None, help="Select an execution owned by this checkout.")
@click.option("--workspace", default=None, help="Select a multi-repository workspace by ID.")
@click.pass_context
def agent(
    ctx: click.Context,
    home: Path | None,
    config_path: Path | None,
    mode: str | None,
    execution: str | None,
    workspace: str | None,
) -> None:
    """Machine-readable commands for agents."""
    from agent_flow.storage import OPTIONS, StorageOptions

    inherited = OPTIONS.get()
    token = OPTIONS.set(
        StorageOptions(
            home if home is not None else inherited.home,
            config_path if config_path is not None else inherited.config,
            mode if mode is not None else inherited.mode,
            execution if execution is not None else inherited.execution,
            workspace if workspace is not None else inherited.workspace,
        )
    )
    ctx.call_on_close(lambda: OPTIONS.reset(token))


agent.add_command(execution_commands)
agent.add_command(sync)
agent.add_command(agent_workspace_commands)


@agent.command("finish", epilog=_AGENT_FINISH_HELP)
@click.argument("brief", required=False)
@click.option("--check", is_flag=True, help="Assess current work without closing it.")
@click.option("--local-only", is_flag=True, help="Waive delivery only when explicitly requested by the user.")
def agent_finish(brief: str | None, check: bool, local_only: bool) -> None:
    """Assess or finish independently reviewed managed work. Supply BRIEF to close it."""
    from agent_flow.completion import assess, finish

    if check == (brief is not None):
        raise click.UsageError("Supply either --check or an explicit brief reference")
    config = _existing_valid_config()
    try:
        adapters = _adapters()
        if brief is None:
            _json(assess(config, adapters.github, adapters.clock, local_only))
        else:
            _json(finish(config, adapters.github, adapters.clock, local_only, brief))
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


@agent.command("commit-and-publish", short_help="Commit, catch up, push and create or report a PR when eligible.")
@click.option("--target", type=click.Path(path_type=Path), help="Managed brief or ad hoc review target.")
def agent_commit_and_publish(target: Path | None) -> None:
    """Commit pending work, catch up, publish and create or report a PR when eligible.

    Only active implementations with fresh review can open a non-draft PR against catalog trunk.
    Report the number and URL of a created or existing PR. If creation cannot be confirmed,
    warn without undoing a successful push.
    """
    _publication(target, publish=True, agent_operation=True)


@agent.command("catch-up")
@click.option("--target", type=click.Path(path_type=Path), help="Managed brief or ad hoc review target.")
def agent_catch_up(target: Path | None) -> None:
    """Bring a clean branch up to date with its remote and PR base or trunk locally."""
    _publication(target, publish=False, agent_operation=True)


def _publication(target: Path | None, *, publish: bool, agent_operation: bool, force: bool = False) -> None:
    from agent_flow.catalog import require_catalog
    from agent_flow.publication import Publication, publication_targets
    from agent_flow.storage import workflow_lock

    config = _config()
    workspace = config.workspace
    with (
        workflow_lock(config, "publish", _adapters().acquire_lock) if workspace else nullcontext(),
        activity(
            config,
            "commit-and-publish" if publish else "catch-up",
            activity_destination(config, target),
            _adapters().activity_opener,
            _activity_warning,
        ) as record,
    ):
        operation = Publication(
            config,
            _adapters().github,
            target,
            record,
            click.echo,
            _activity_warning,
            agent_operation=agent_operation,
            force=force,
        )
        targets = publication_targets(
            config, require_catalog(), agent_operation=agent_operation, force=force, report=operation.report
        )
        operation.run(targets, publish=publish)


def _activity_warning(message: str) -> None:
    click.echo(message, err=True)


@cli.command("lockdown")
def lockdown_command() -> None:
    """Export the harness-neutral command policy without inspecting a project."""
    from agent_flow.harness import command_policy

    _json(command_policy(cli))


@cli.command("manifest")
def manifest_command() -> None:
    """Export the versioned tool manifest without inspecting a project."""
    from harness_manifest import to_json

    from agent_flow.harness import tool_manifest

    click.echo(to_json(tool_manifest()), nl=False)


@agent.command("discover")
def agent_discover() -> None:
    """Read-only discovery for user-invoked agent-flow skills."""
    from agent_flow.adapters.git import SubprocessGitAdapter
    from agent_flow.catalog import load_catalog
    from agent_flow.storage import agent_command, explain, workspace_home
    from agent_flow.workspace_records import workspace_records

    config = _config()
    configured = config.paths.config.is_file()
    extra: dict[str, Any] = {}
    if catalog := (config.workspace.catalog if config.workspace else load_catalog()):
        git = SubprocessGitAdapter(Path.cwd())
        checkout = git.checkout_info()
        repository = catalog.match(git, checkout) if checkout else None
        extra["catalog"] = {"path": str(catalog.path), "repositories": list(catalog.repositories)}
        extra["workspaces"] = [
            {"id": workspace.id, "has_clones": bool(workspace.directory and workspace.directory.is_dir())}
            for workspace in workspace_records(workspace_home())
        ]
        if repository:
            extra["repository"] = {
                "key": repository.key,
                "trunk": repository.trunk,
                "neighbours": catalog.neighbours({repository.key}),
            }
    _json(
        {
            "configured": configured,
            "storage": explain(config.paths),
            **extra,
            **({"workspace": config.workspace.row()} if config.workspace else {}),
            **({"components": component_rows(config)} if config.components else {}),
            "instruction": (
                f"Before implementation or PR work run `{agent_command(config.paths)} prompt implement`; "
                f"before creating or editing briefs run `{agent_command(config.paths)} prompt clarify` and follow its output."
            )
            if configured
            else None,
        }
    )


@agent.command("status")
def agent_status() -> None:
    """Print JSON workflow status."""

    _json(status(_config()))


@agent.command("prompt")
@click.argument("mode", type=click.Choice(list(PROMPT_NAMES)))
@click.option(
    "--flavor", type=click.Choice(list(FLAVOR_SURFACES)), default=None, help="Testing- or architecture-review standard."
)
@click.option(
    "--no-design-review",
    is_flag=True,
    help="Architecture review only: disable the web-app design review recommendation.",
)
@click.option("--component", default=None, help="Design review only: the web-app component to review.")
@click.option(
    "--lens",
    type=click.Choice(list(design.LENSES)),
    default=None,
    help="Design review only: the lens whose prompt to render; default taste.",
)
def agent_prompt(
    mode: str, flavor: str | None, no_design_review: bool, component: str | None, lens: str | None
) -> None:
    """Print one rendered workflow prompt."""

    try:
        if flavor is not None and mode not in KINDS:
            raise ValueError("--flavor is available only for the testing-review and architecture-review prompts")
        if no_design_review and mode != ARCHITECTURE.command:
            raise ValueError("--no-design-review is available only for the architecture-review prompt")
        if component is not None and mode != "design-review":
            raise ValueError("--component is available only for the design-review prompt")
        if lens is not None and mode != "design-review":
            raise ValueError("--lens is available only for the design-review prompt")
        if mode == "design-review":
            scope = design.select_scope(design.design_review_config(discover_root()), component)
            click.echo(design.render_prompt(scope, lens or design.TASTE), nl=False)
            return
        if mode in KINDS:
            config = review_config(KINDS[mode], discover_root(), flavor)
            if no_design_review:
                config = replace(config, architecture_design_review=False)
        elif mode == "configure":
            # Inspect the same repair context that `configure` launches with when the saved config cannot load.
            config = _config_or_default()[0]
        else:
            config = _config()
        click.echo(render_prompt(config, mode), nl=False)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


@agent.command("clarify")
@click.argument("brief_or_request", required=False)
@click.option("--ad-hoc", is_flag=True, help="Do not create a durable brief for raw requests.")
def agent_clarify(brief_or_request: str | None, ad_hoc: bool) -> None:
    """Resolve or create the brief and print the clarification workflow for this session."""

    config = _existing_valid_config()
    brief_path, objective = _clarify_target(config, brief_or_request, ad_hoc)
    _echo_session_prompt(config, "clarify", brief_path, objective)


@agent.command("behaviors")
@click.argument("request", required=False)
def agent_behaviors(request: str | None) -> None:
    """Print the behavior documentation and migration workflow for this session."""

    _echo_session_prompt(_config(), "behaviors", None, request)


@agent.command("implement")
@click.argument("brief_or_objective", required=False)
@click.option("--archive-current", is_flag=True, help="Preserve conflicting current work unfinished when authorized.")
def agent_implement(brief_or_objective: str | None, archive_current: bool) -> None:
    """Activate the reviewed brief when needed and print the implementation workflow for this session."""

    config = _existing_valid_config()
    brief_path, objective = _implement_target(config, brief_or_objective)
    _echo_session_prompt(
        config,
        "implement",
        brief_path,
        objective,
        archive_current=archive_current,
    )


def _echo_session_prompt(
    config,
    mode: str,
    brief_path: Path | None,
    objective: str | None,
    *,
    archive_current: bool = False,
) -> None:
    """Prepare the workflow like an owner launch, then print its prompt instead of starting a session."""

    try:
        _prepare_launch_workspace(config, mode, brief_path)
        if mode == "implement" and brief_path is not None:
            activated = _activate_implementation(
                config,
                brief_path,
                archive_current=archive_current,
            )
            assert activated is not None  # Non-interactive activation either succeeds or raises.
            config, brief_path = activated
        prompt = _launch_prompt(config, mode, brief_path=brief_path, objective=objective)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(prompt, nl=False)


@agent.command("paths")
def agent_paths() -> None:
    """Print JSON configured paths."""

    _json(paths_dict(_config()))


@agent.command("current")
def agent_current() -> None:
    """Print JSON current change metadata."""

    _json(current(_config()) or {})


@agent.group("validate")
def agent_validate() -> None:
    """Validation commands."""


@agent.group("config")
def agent_config() -> None:
    """Configuration commands."""


scoped_config.install(config_commands)
scoped_config.install(agent_config)
agent.add_command(configure)
agent_config.add_command(audit)
scoped_config.describe(agent, configure, audit)


@agent_config.command("help")
def agent_config_help() -> None:
    """Print machine-readable config edit guidance."""

    from agent_flow.storage import agent_command

    data = config_help()
    data["catalog"] = {
        "audit": "agent-flow agent config audit --all [--org ORG] [--repo OWNER/NAME]",
        "configure": "agent-flow agent configure --all [--org ORG] [--repo OWNER/NAME] [--workers N] [--dry-run] [--retry-failed [RUN-ID]]",
        "scope": "Shared project only. Each successful clone launches one agent for configure, including preview. Audit never launches agents.",
    }
    config = _config()
    if config.paths.external:
        command = agent_command(config.paths)
        data["purpose"] = (
            "Edit the selected external configuration; stealth creates no workflow files in the source checkout."
        )
        data["safe_update_flow"] = [
            f"Read {config.paths.config}.",
            f"Write an intended config outside {config.paths.root}.",
            f"Run {command} validate config --intended <path>.",
            f"Replace {config.paths.config} only when validation returns ok: true.",
            f"Run {command} sync.",
        ]
        data["do_not_edit_directly"] = [
            "Execution snapshots; edit and review the canonical brief, then adopt its revision."
        ]
    if config.paths.layered or config.workspace:
        data["safe_update_flow"] = [
            *(
                [
                    f"Use --member {item.member.repository} for {item.config.paths.config}."
                    for item in config.workspace.members
                    if item.config and item.config.paths.layered
                ]
                if config.workspace
                else [f"Inspect {config.paths.config}."]
            ),
            "Inspect config show --effective and config diff --scope local. Select a registered workspace member with --member OWNER/NAME.",
            "Preview agent configure --scope local --patch FILE or --remove KEY. Use --member in a workspace.",
            "Repeat with --approve TOKEN after approval. Use config promote --to project to verify sharing against trunk.",
        ]
    _json(data)


@agent_validate.command("all")
def agent_validate_all() -> None:
    """Validate all durable briefs."""

    _json(validate_all(_config()).to_dict())


@agent_validate.command("docs")
@click.option("--base", help="Local Git ref to compare with the current checkout.")
def agent_validate_docs(base: str | None) -> None:
    """Report blocking and advisory findings for local documentation references."""
    from agent_flow.doc_refs import validate_docs

    report = validate_docs(_config().paths, base)
    _json(report)
    if not report["ok"]:
        raise click.exceptions.Exit(1)


@agent_validate.command("brief")
@click.argument("brief")
def agent_validate_brief(brief: str) -> None:
    """Validate a Change Brief."""

    config = _config()
    _json(validate_brief(config, resolve_brief_path(config, brief)).to_dict())


@agent_validate.command("config")
@click.option("--intended", type=click.Path(path_type=Path), required=True)
@click.option("--initial", is_flag=True, help="Allow first-run initial project flavor selection.")
@click.option("--allow-flavor-change", is_flag=True, help="Allow a user-requested change to a saved project flavor.")
def agent_validate_config(intended: Path, initial: bool, allow_flavor_change: bool) -> None:
    """Validate an intended config file against the current config."""

    root = discover_root()
    try:
        current_flavor = load_config(root).configured_flavor
    except Exception as exc:
        try:
            saved_flavor = _config_or_default()[0].configured_flavor
        except Exception:
            saved_flavor = None
        # An unrelated load error leaves a readable explicit flavor protected.
        result = validate_config(
            root,
            intended,
            current_flavor=saved_flavor,
            allow_initial_flavor_change=saved_flavor is None or initial or allow_flavor_change,
        )
        result.warnings.append(ValidationMessage("config_current_invalid", f"current config cannot be loaded: {exc}"))
        _json(result.to_dict())
        return
    _json(
        validate_config(
            root, intended, current_flavor=current_flavor, allow_initial_flavor_change=initial or allow_flavor_change
        ).to_dict()
    )


@agent_validate.command("brief-review")
@click.argument("brief")
def agent_validate_brief_review(brief: str) -> None:
    """Validate brief review gate freshness."""

    config = _config()
    _json(gate_status(config, GateName.BRIEF_REVIEW.value, resolve_brief_path(config, brief)))


@agent.group("workbook")
def agent_workbook() -> None:
    """Workbook commands."""


@agent_workbook.command("append")
@click.option("--kind", required=True)
@click.option("--title", required=True)
@click.option("--body", default="")
def agent_workbook_append(kind: str, title: str, body: str) -> None:
    """Append a workbook entry."""

    config = _config()
    if kind == "review" and title == "Ready sign-off" and not body:
        from agent_flow.completion_review import read_receipt, ready_summary

        try:
            receipt = read_receipt(config)
            if receipt.get("workbook") != "approved":
                raise ValueError("No ready workbook sign-off")
            body = ready_summary(receipt["reviewer"])
        except (OSError, ValueError, KeyError) as exc:
            raise click.ClickException(str(exc)) from exc
    _json({"path": str(workbook_append(config, kind, title, body))})


@agent_workbook.command("validate")
def agent_workbook_validate() -> None:
    """Validate the current workbook."""

    _json(validate_workbook(_config()).to_dict())


@agent.group("artifacts")
def agent_artifacts() -> None:
    """Artifact commands."""


@agent_artifacts.command("add")
@click.argument("path", type=click.Path(path_type=Path))
@click.option("--kind", required=True)
@click.option("--name", required=True)
def agent_artifacts_add(path: Path, kind: str, name: str) -> None:
    """Register an artifact."""

    _json({"registry": str(artifacts_add(_config(), path, kind, name))})


@agent_artifacts.command("list")
def agent_artifacts_list() -> None:
    """List registered artifacts."""

    _json({"artifacts": artifacts_list(_config())})


@agent_artifacts.command("validate")
def agent_artifacts_validate() -> None:
    """Validate registered artifacts."""

    _json(artifacts_validate(_config()).to_dict())


@agent.group("gate")
def agent_gate() -> None:
    """Quality-gate commands."""


@agent_gate.command("status")
@click.option("--gate", "gate_name", default=GateName.BRIEF_REVIEW.value)
@click.option("--target", type=click.Path(path_type=Path), default=None)
def agent_gate_status(gate_name: str, target: Path | None) -> None:
    """Print quality-gate status."""

    _json(gate_status(_config(), gate_name, target))


@agent_gate.command("review")
@click.option("--gate", "gate_name", type=click.Choice([item.value for item in GateName]), required=True)
@click.option("--target", type=click.Path(path_type=Path), default=None)
@click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]), default=None)
@click.option("-o", "--output", type=click.Path(path_type=Path), default=None)
def agent_gate_review(gate_name: str, target: Path | None, review_agent: str | None, output: Path | None) -> None:
    """Run the configured independent read-only reviewer."""

    _run_review(gate_name, target, review_agent, output)


@agent.group("review")
def agent_review() -> None:
    """Launch an independent provider-aware review."""


@agent_review.command("brief")
@click.option("--target", type=click.Path(path_type=Path), required=True)
@click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]), default=None)
@click.option("-o", "--output", type=click.Path(path_type=Path), default=None)
def agent_review_brief(target: Path, review_agent: str | None, output: Path | None) -> None:
    """Review a Change Brief for correctness and feasibility. Record the combined ready ID separately."""

    _run_review(GateName.BRIEF_REVIEW.value, target, review_agent, output)


@agent_review.command("implementation")
@click.option("--target", type=click.Path(path_type=Path), default=None)
@click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]), default=None)
@click.option("-o", "--output", type=click.Path(path_type=Path), default=None)
def agent_review_implementation(target: Path | None, review_agent: str | None, output: Path | None) -> None:
    """Review implementation in the project workspace."""

    _run_review(GateName.IMPLEMENTATION_REVIEW.value, target, review_agent, output)


def _behavior_author(config: ProjectConfig, plan: dict[str, Any], objective: str) -> AgentCliInvocation:
    return _document_author(
        config, plan, "behaviors", render_prompt(config, "behaviors", objective=objective, managed_author=True)
    )


def _document_author(config: ProjectConfig, plan: dict[str, Any], mode: str, prompt: str) -> AgentCliInvocation:
    args = list(plan["args"])
    if plan["mode"] != "exec":
        args.insert(0, "exec")
    if not any(arg in {"--sandbox", "-s"} or arg.startswith("--sandbox=") for arg in args):
        args.extend(["--sandbox", "workspace-write"])
    args.extend(
        ["--model", BEHAVIORS_AUTHOR.model, "-c", f"model_reasoning_effort={json.dumps(BEHAVIORS_AUTHOR.effort)}"]
    )
    return AgentCliInvocation(
        adapter="codex",
        command=plan["command"],
        args=args,
        cwd=config.paths.root,
        prompt=prompt,
        mode=mode,
        prompt_via_stdin=True,
    )


def _behavior_readers(config: ProjectConfig) -> dict[str, AgentCliInvocation]:
    return {
        lens: AgentCliInvocation(
            adapter="codex",
            command=config.adapters.codex.command,
            args=codex_review_args(["--skip-git-repo-check"], LUNA.model, LUNA.effort),
            prompt=prompt,
            mode="review-behaviors",
            prompt_via_stdin=True,
        )
        for lens, prompt in reviewer_prompts().items()
    }


@agent_review.command("behaviors")
@click.option("--base", help="Local comparison ref for the documentation reference check.")
@click.option(
    "--author-report", type=click.Path(path_type=Path, dir_okay=False), help="Sol's source verification report."
)
@click.option("--follow-up", metavar="REVIEW_ID", help="Recheck the blocking findings from this review.")
@click.option("--blind-after", metavar="REVIEW_ID", help="Independently review the draft from a passing follow-up.")
@click.option(
    "--status", "status_only", is_flag=True, help="Show the latest recorded review and its current freshness."
)
def agent_review_behaviors(
    author_report: Path | None, follow_up: str | None, blind_after: str | None, status_only: bool, base: str | None
) -> None:
    """Review domain comprehension and behavioral reasoning in parallel with Luna."""

    config = _config()
    try:
        if status_only:
            if author_report is not None or follow_up is not None or blind_after is not None:
                raise ValueError("--status takes no review inputs")
            _json(behavior_review_status(config.paths, base))
            return
        if blind_after is not None and (author_report is not None or follow_up is not None):
            raise ValueError("--blind-after uses the prior follow-up as its only review input")
        _json(
            review_behaviors(
                config.paths,
                _behavior_readers(config),
                _adapters().structured_review,
                author_report=author_report,
                follow_up=follow_up,
                blind_after=blind_after,
                base=base,
            )
        )
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc


@agent.group("docs")
def agent_docs() -> None:
    """Inspect documentation configuration."""


@agent_docs.command("map")
@click.option("--changed")
def docs_map(changed: str | None) -> None:
    """Show the resolved map or candidates for one changed path."""
    from agent_flow.documentation import inspect_map

    try:
        config = _config()
        if config.workspace:
            raise ValueError("Select a repository member to inspect its map")
        _json(inspect_map(config, changed))
    except (click.ClickException, ValueError, RuntimeError, OSError) as exc:
        _json({"schema_version": 1, "error": {"code": "documentation_map_failed", "message": str(exc)}})
        raise click.exceptions.Exit(1) from exc


@cli.command("documentation-review")
@click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]))
@click.option("-o", "--output", type=click.Path(path_type=Path))
@click.option("--verbose", is_flag=True)
def documentation_review(review_agent: str | None, output: Path | None, verbose: bool) -> None:
    """Assess documentation coverage and accuracy."""
    _run_alignment(review_agent, output, verbose, json_output=False, documentation=True)


@agent.command("documentation-review")
@click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]))
@click.option("-o", "--output", type=click.Path(path_type=Path))
@click.option("--verbose", is_flag=True)
def agent_documentation_review(review_agent: str | None, output: Path | None, verbose: bool) -> None:
    """Return a structured documentation assessment."""
    _run_alignment(review_agent, output, verbose, json_output=True, documentation=True)


@cli.command("alignment-review")
@click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]), default=None)
@click.option(
    "-o", "--output", type=click.Path(path_type=Path), default=None, help="Save the complete provider transcript."
)
@click.option("--verbose", is_flag=True, help="Stream the provider transcript to stderr.")
def alignment_review(review_agent: str | None, output: Path | None, verbose: bool) -> None:
    """Review canonical alignment and print a concise human report."""

    _run_alignment(review_agent, output, verbose, json_output=False)


@agent.command("alignment-review")
@click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]), default=None)
@click.option(
    "-o", "--output", type=click.Path(path_type=Path), default=None, help="Save the complete provider transcript."
)
@click.option("--verbose", is_flag=True, help="Stream the provider transcript to stderr; stdout stays JSON.")
def agent_alignment_review(review_agent: str | None, output: Path | None, verbose: bool) -> None:
    """Review canonical alignment and return one validated JSON result."""

    _run_alignment(review_agent, output, verbose, json_output=True)


agent_review.add_command(agent_alignment_review, "alignment")


def _practice_review_options(verbose_help: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    def decorate(function: Callable[..., None]) -> Callable[..., None]:
        for option in (
            click.option("--verbose", is_flag=True, help=verbose_help),
            click.option(
                "-o",
                "--output",
                type=click.Path(path_type=Path),
                default=None,
                help="Save the provider transcript outside the repository.",
            ),
            click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]), default=None),
            click.option("--flavor", type=click.Choice(list(FLAVOR_SURFACES)), default=None),
        ):
            function = option(function)
        return function

    return decorate


ROOT_VERBOSE = "Stream the provider transcript to stderr."
AGENT_VERBOSE = "Stream the provider transcript to stderr; stdout stays JSON."


@cli.command("testing-review")
@_practice_review_options(ROOT_VERBOSE)
def testing_review(flavor: str | None, review_agent: str | None, output: Path | None, verbose: bool) -> None:
    """Assess testing practices against a bundled standard and propose documentation."""
    _run_practice_review(TESTING, flavor, review_agent, output, verbose, json_output=False)


@agent.command("testing-review")
@_practice_review_options(AGENT_VERBOSE)
def agent_testing_review(flavor: str | None, review_agent: str | None, output: Path | None, verbose: bool) -> None:
    """Assess testing practices and return one validated JSON result without initializing."""
    _run_practice_review(TESTING, flavor, review_agent, output, verbose, json_output=True)


agent_review.add_command(agent_testing_review, "testing")


NO_DESIGN_REVIEW = click.option(
    "--no-design-review",
    "no_design_review",
    is_flag=True,
    help="Disable the web-app design review recommendation for this invocation.",
)


@cli.command("architecture-review")
@_practice_review_options(ROOT_VERBOSE)
@NO_DESIGN_REVIEW
def architecture_review(
    flavor: str | None, review_agent: str | None, output: Path | None, verbose: bool, no_design_review: bool
) -> None:
    """Assess hexagonal architecture against a bundled standard and propose documentation and checks."""
    _run_practice_review(
        ARCHITECTURE, flavor, review_agent, output, verbose, json_output=False, design_review=not no_design_review
    )


@agent.command("architecture-review")
@_practice_review_options(AGENT_VERBOSE)
@NO_DESIGN_REVIEW
def agent_architecture_review(
    flavor: str | None, review_agent: str | None, output: Path | None, verbose: bool, no_design_review: bool
) -> None:
    """Assess architecture and return one validated JSON result without initializing."""
    _run_practice_review(
        ARCHITECTURE, flavor, review_agent, output, verbose, json_output=True, design_review=not no_design_review
    )


agent_review.add_command(agent_architecture_review, "architecture")


def _design_review_options(verbose_help: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    def decorate(function: Callable[..., None]) -> Callable[..., None]:
        for option in (
            click.option("--verbose", is_flag=True, help=verbose_help),
            click.option(
                "-o",
                "--output",
                type=click.Path(path_type=Path),
                default=None,
                help=(
                    "Save capture output to this path and each lens transcript beside it as <stem>.taste<suffix> "
                    "and <stem>.alignment<suffix>, outside the repository."
                ),
            ),
            click.option("--agent", "review_agent", type=click.Choice(["codex", "claude"]), default=None),
            click.option(
                "--no-capture",
                is_flag=True,
                help="Review the screenshots left by the last capture instead of running the capture command.",
            ),
            click.option(
                "--component",
                default=None,
                help="Review this web-app component's [components.<id>.design_review] scope instead of the root.",
            ),
        ):
            function = option(function)
        return function

    return decorate


DESIGN_VERBOSE = (
    "Stream capture output, then both lens transcripts with [taste] or [alignment] line prefixes, to stderr."
)


@cli.command("design-review")
@_design_review_options(DESIGN_VERBOSE)
def design_review_command(
    component: str | None, no_capture: bool, review_agent: str | None, output: Path | None, verbose: bool
) -> None:
    """Capture the UI variants and review every screenshot against the design rubric and configured documents."""
    _run_design_review(component, no_capture, review_agent, output, verbose, json_output=False)


@agent.command("design-review")
@_design_review_options(DESIGN_VERBOSE + " Stdout stays JSON.")
def agent_design_review(
    component: str | None, no_capture: bool, review_agent: str | None, output: Path | None, verbose: bool
) -> None:
    """Capture the UI variants, review every screenshot and return one validated JSON result."""
    _run_design_review(component, no_capture, review_agent, output, verbose, json_output=True)


agent_review.add_command(agent_design_review, "design")


class ReviewRunError(ValueError):
    """A structured reviewer that failed before delivering a report, keeping its exit status."""

    def __init__(self, message: str, returncode: int) -> None:
        super().__init__(message)
        self.returncode = returncode


def _external_transcript(output: Path | None, config: ProjectConfig, command: str) -> Path | None:
    """Assessment transcripts live outside the source repository and never overwrite a hard-linked file."""
    protected = _review_inputs(config, "alignment-review", None)
    protected.append(config.paths.agents_md)
    output_path = _review_output_path(output, protected, config=config)
    if output_path is not None and output_path.is_relative_to(config.paths.root):
        raise ValueError(f"{command} transcripts must be outside the source repository")
    if output_path is not None and output_path.exists() and output_path.stat().st_nlink > 1:
        raise ValueError(f"{command} transcript must not overwrite a hard-linked file")
    return output_path


def _validated_review(
    invocation: AgentCliInvocation,
    schema: dict[str, Any],
    validate: Callable[[Any], dict[str, Any]],
    *,
    label: str,
    verbose: bool,
    append: bool = False,
    adapter: StructuredReviewAdapter | None = None,
    prefix: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run a structured review, allowing one repair turn when only the delivered report breaks its contract.

    Pass `adapter` when running off the main thread, where the Click context that carries injected adapters is
    unavailable; `prefix` labels this reviewer's stderr lines.
    """

    adapter = adapter or _adapters().structured_review
    result = _structured_review(invocation, schema, verbose=verbose, append=append, adapter=adapter, prefix=prefix)
    try:
        return validate(result.report), {"session_id": result.session_id, "repair": None}
    except ReportViolations as exc:
        violations = exc.violations
    count = f"{len(violations)} contract violation{'s' if len(violations) != 1 else ''}"
    click.echo(f"{prefix or ''}Review report has {count}; requesting one repair.", err=True)
    prompt = render_template(
        "prompts/report-repair.md.j2",
        {
            "review": label,
            "root": invocation.cwd,
            "violations": violations,
            "report": json.dumps(result.report, indent=2),
            "prompt": invocation.prompt,
        },
    )
    try:
        repaired = _structured_review(
            replace(invocation, prompt=prompt), schema, verbose=verbose, append=True, adapter=adapter, prefix=prefix
        )
        repair = {"session_id": repaired.session_id, "violations": violations}
        return validate(repaired.report), {"session_id": result.session_id, "repair": repair}
    except ReviewRunError as exc:
        raise ReviewRunError(f"report repair failed: {exc}", exc.returncode) from exc
    except ReportViolations as exc:
        raise ValueError(f"report repair failed: {exc}") from exc


def _structured_review(
    invocation: AgentCliInvocation,
    schema: dict[str, Any],
    *,
    verbose: bool,
    append: bool = False,
    adapter: StructuredReviewAdapter | None = None,
    prefix: str | None = None,
) -> StructuredReviewResult:
    reviewer = adapter or _adapters().structured_review
    invocation.check_prompt_size()
    result = reviewer.review(invocation, schema, verbose=verbose, append=append, prefix=prefix)
    if result.error:
        raise ReviewRunError(result.error, result.returncode or 1)
    if result.log_error:
        raise OSError(f"review transcript failed: {result.log_error}")
    return result


def _run_practice_review(
    kind: PracticeKind,
    flavor: str | None,
    review_agent: str | None,
    output: Path | None,
    verbose: bool,
    *,
    json_output: bool,
    design_review: bool = True,
) -> None:
    try:
        config = review_config(kind, discover_root(), flavor)
        if not design_review:
            config = replace(config, architecture_design_review=False)
        plan = practice_review_plan(config, kind.command, review_agent)
        output_path = _external_transcript(output, config, kind.command)
        invocation = AgentCliInvocation(
            adapter=str(plan["adapter"]),
            command=str(plan["command"]),
            args=list(plan["args"]),
            prompt=str(plan["prompt"]),
            mode=kind.command,
            prompt_via_stdin=PROVIDERS[str(plan["adapter"])].prompt_via_stdin,
            cwd=config.paths.root,
            output_path=output_path,
        )
        click.echo(
            f"Reviewing {kind.name}: provider={plan['adapter']}"
            + (f" model={plan['model']} effort={plan['reasoning_effort']}" if plan["adapter"] != "codex" else ""),
            err=True,
        )
        if output_path is not None:
            click.echo(f"Review transcript: {output_path}", err=True)
        report, reviewer = _validated_review(
            invocation,
            review_schema(kind, config),
            lambda value: validate_review_report(kind, value, config),
            label=kind.name,
            verbose=verbose,
        )
        report["reviewer"] = {
            "provider": plan["adapter"],
            "model": plan["model"],
            "effort": plan["reasoning_effort"],
            **reviewer,
        }
        if json_output:
            _json(report)
        else:
            click.echo(human_review_report(kind, report))
    except (click.ClickException, AgentCliCommandNotFoundError, OSError, RuntimeError, ValueError) as exc:
        message = str(exc)
        exit_code = exc.returncode if isinstance(exc, ReviewRunError) else 1
        if json_output:
            _json({"schema_version": 1, "error": {"code": kind.error_code, "message": message}})
        click.echo(f"Error: {message}", err=True)
        raise click.exceptions.Exit(exit_code) from exc


def _run_design_review(
    component: str | None,
    no_capture: bool,
    review_agent: str | None,
    output: Path | None,
    verbose: bool,
    *,
    json_output: bool,
) -> None:
    try:
        config = design.design_review_config(discover_root())
        scope = design.select_scope(config, component)
        design.check_documents(scope)
        plan = design_review_plan(config, review_agent)
        output_path = _external_transcript(output, config, "design-review")
        transcripts = {
            name: _external_transcript(_lens_transcript(output_path, name), config, "design-review")
            for name in scope.settings.lenses
        }
        directory = scope.directory
        for path in (output_path, *transcripts.values()):
            if path is not None and path.is_relative_to(directory):
                raise ValueError("design-review transcripts must be outside the screenshots directory")
        if output_path is not None:
            click.echo(f"Review transcript: {output_path}", err=True)
        if not no_capture:
            _capture(scope, verbose=verbose, output_path=output_path)
        inventory = design.take_inventory(scope)
        design.require_images(inventory)
        before = design.fingerprint(inventory)
        args = list(plan["args"])
        if plan["adapter"] == "claude" and not directory.is_relative_to(config.paths.root):
            args.extend(["--add-dir", str(directory)])
        lenses = [design.lens(scope, name) for name in scope.settings.lenses]
        invocations = {
            view.name: AgentCliInvocation(
                adapter=str(plan["adapter"]),
                command=str(plan["command"]),
                args=list(args),
                prompt=design.render_prompt(scope, view.name, inventory),
                mode="design-review",
                prompt_via_stdin=PROVIDERS[str(plan["adapter"])].prompt_via_stdin,
                cwd=config.paths.root,
                output_path=transcripts[view.name],
            )
            for view in lenses
        }
        click.echo(
            f"Reviewing design ({scope.label}): provider={plan['adapter']} images={len(inventory.paths)} "
            f"lenses={','.join(view.name for view in lenses)}"
            + (f" model={plan['model']} effort={plan['reasoning_effort']}" if plan["adapter"] != "codex" else ""),
            err=True,
        )
        reviews = _run_lenses(lenses, invocations, inventory, verbose=verbose)
        design.require_unchanged(scope, before)
        for review in reviews.values():
            review["reviewer"] = {
                "provider": plan["adapter"],
                "model": plan["model"],
                "effort": plan["reasoning_effort"],
                **review["reviewer"],
            }
        report = design.combined_report(scope, inventory, ran=not no_capture, reviews=reviews)
        if json_output:
            _json(report)
        else:
            click.echo(design.human_report(report))
    except (
        click.ClickException,
        AgentCliCommandNotFoundError,
        CaptureCommandNotFoundError,
        OSError,
        RuntimeError,
        ValueError,
    ) as exc:
        message = str(exc)
        exit_code = exc.returncode if isinstance(exc, ReviewRunError) else 1
        if json_output:
            _json({"schema_version": 1, "error": {"code": design.ERROR_CODE, "message": message}})
        click.echo(f"Error: {message}", err=True)
        raise click.exceptions.Exit(exit_code) from exc


LENS_FAILURES = (click.ClickException, AgentCliCommandNotFoundError, OSError, RuntimeError, ValueError)


def _lens_transcript(output_path: Path | None, lens: str) -> Path | None:
    """Each lens transcript sits beside the capture transcript, so concurrent reviewers never interleave."""
    return None if output_path is None else output_path.with_name(f"{output_path.stem}.{lens}{output_path.suffix}")


def _run_lenses(
    lenses: list[design.Lens],
    invocations: dict[str, AgentCliInvocation],
    inventory: design.Inventory,
    *,
    verbose: bool,
) -> dict[str, dict[str, Any]]:
    """Run every lens concurrently on the same inventory; any lens failure fails the review, naming that lens."""
    adapter = _adapters().structured_review

    def review(view: design.Lens) -> dict[str, Any]:
        report, reviewer = _validated_review(
            invocations[view.name],
            design.report_schema(view.name),
            lambda value: design.validate_report(value, view, inventory),
            label=f"design review {view.name} lens",
            verbose=verbose,
            adapter=adapter,
            prefix=f"[{view.name}] ",
        )
        return {**report, "reviewer": reviewer}

    with ThreadPoolExecutor(max_workers=len(lenses)) as pool:
        futures = {view.name: pool.submit(review, view) for view in lenses}
    reviews: dict[str, dict[str, Any]] = {}
    failures: list[tuple[str, BaseException]] = []
    for name, future in futures.items():
        error = future.exception()
        if error is not None and not isinstance(error, LENS_FAILURES):
            raise error
        if error is None:
            reviews[name] = future.result()
        else:
            failures.append((name, error))
    if failures:
        message = "; ".join(f"design review {name} lens failed: {error}" for name, error in failures)
        codes = [error.returncode for _, error in failures if isinstance(error, ReviewRunError)]
        raise ReviewRunError(message, codes[0] if codes else 1)
    return reviews


def _capture(scope: design.Scope, *, verbose: bool, output_path: Path | None) -> None:
    command = scope.settings.capture
    directory, environment = design.prepare_capture(scope)
    click.echo(f"Capturing design review variants ({scope.label}): {shlex.join(command)} -> {directory}", err=True)
    result = _adapters().capture.capture(
        command, scope.paths.root, environment, verbose=verbose, output_path=output_path
    )
    transcript = f"review transcript failed: {result.log_error}" if result.log_error else None
    if result.returncode:
        tail = "\n".join(result.tail) or "(no output)"
        raise ValueError(
            f"design review capture command {shlex.join(command)} exited with status {result.returncode}; "
            f"final output:\n{tail}" + (f"\n{transcript}" if transcript else "")
        )
    if transcript:
        raise OSError(transcript)


def _run_alignment(
    review_agent: str | None, output: Path | None, verbose: bool, *, json_output: bool, documentation: bool = False
) -> None:
    from agent_flow import documentation as docs
    from agent_flow.workflow import documentation_plan

    label = "documentation" if documentation else "alignment"
    try:
        config = _config() if documentation else _existing_valid_config(review_agent=review_agent, alignment=True)
        protected = _review_inputs(config, "alignment-review", None)
        if documentation:
            if config.workspace or not config.paths.config.is_file():
                raise ValueError("Select a configured repository for documentation review")
            plan = documentation_plan(config, review_agent)
            rows, refs = docs.standalone_evidence(config)
            protected.extend(config.paths.root / r["path"] for r in rows)
            plan["prompt"] = render_template(
                "prompts/documentation-review.md.j2",
                {"standalone": True, "evidence": json.dumps({"entries": rows, "references": refs})},
            ) + docs.inspection_guidance(rows)
        else:
            plan = alignment_review_plan(config, review_agent)
        output_path = _review_output_path(output, protected, config=config)
        invocation = AgentCliInvocation(
            adapter=str(plan["adapter"]),
            command=str(plan["command"]),
            args=list(plan["args"]),
            prompt=str(plan["prompt"]).rstrip()
            + f"\n\n## agent-flow review invocation context\n\nReview: {label}-review\n",
            mode=label + "-review",
            prompt_via_stdin=PROVIDERS[str(plan["adapter"])].prompt_via_stdin,
            cwd=config.paths.root,
            output_path=output_path,
        )
        click.echo(
            f"Reviewing {label}: provider={plan['adapter']}"
            + (f" model={plan['model']}" if plan["adapter"] != "codex" else ""),
            err=True,
        )
        if output_path is not None:
            click.echo(f"Review transcript: {output_path}", err=True)
        report, reviewer = _validated_review(
            invocation,
            docs.SCHEMA if documentation else ALIGNMENT_SCHEMA,
            lambda value: docs.report(value, rows, refs) if documentation else validate_alignment_report(value, config),
            label=label,
            verbose=verbose,
        )
        report["reviewer"] = {
            "provider": plan["adapter"],
            "model": plan["model"],
            "effort": plan["reasoning_effort"],
            **reviewer,
        }
        if json_output:
            _json(report)
        else:
            click.echo(docs.human(report) if documentation else human_alignment_report(report))
    except (click.ClickException, AgentCliCommandNotFoundError, OSError, RuntimeError, ValueError) as exc:
        message = str(exc)
        exit_code = exc.returncode if isinstance(exc, ReviewRunError) else 1
        if json_output:
            _json({"schema_version": 1, "error": {"code": label + "_review_failed", "message": message}})
            click.echo(f"Error: {message}", err=True)
            raise click.exceptions.Exit(exit_code) from exc
        click.echo(f"Error: {message}", err=True)
        raise click.exceptions.Exit(exit_code) from exc


def _workspace_log_header(
    write: Callable[[str, bytes], None], members: list[dict[str, Any]], assignments: list[str]
) -> None:
    for member in members:
        write("Scope", f"{member['name']} {json.dumps(member['coverage'])}\n".encode())
    for name in assignments:
        write(name, b"Assigned\n")


@contextmanager
def _workspace_transcript(
    output: Path | None, members: list[dict[str, Any]], assignments: list[str]
) -> Iterator[Callable[[str, bytes], None]]:
    import sys

    if output is None:
        yield lambda name, chunk: None
        return
    stream = _adapters().workspace_log_opener(output)
    lock = threading.Lock()
    error: OSError | None = None
    previous = ""

    def write(name: str, chunk: bytes) -> None:
        nonlocal error, previous
        with lock:
            if error is not None:
                return
            try:
                if previous != name:
                    chunk = f"\n## {name}\n".encode() + chunk
                    previous = name
                if stream.write(chunk) != len(chunk):
                    raise OSError("incomplete review transcript write")
                stream.flush()
            except OSError as exc:
                error = exc

    try:
        _workspace_log_header(write, members, assignments)
        yield write
    finally:
        try:
            stream.close()
        except OSError as exc:
            error = error or exc
        if error is not None and sys.exception() is not None:
            # Keep the original exception (and provider status) authoritative.
            click.echo(f"Error: review output log failed: {error}", err=True)
    if error is not None:
        raise OSError(f"review output log failed: {error}") from error


def _review_documents(
    config: ProjectConfig, invocation: AgentCliInvocation, resolved_target: Path | None, approve: Callable[[], None]
) -> bool:
    from agent_flow import completion_review
    from agent_flow.documentation import review_context
    from agent_flow.storage import check_write_paths, write_json

    if resolved_target is None and (config.paths.current / "CHANGE.md").is_file():
        resolved_target = config.paths.current / "CHANGE.md"
    managed = resolved_target == config.paths.current / "CHANGE.md"
    receipt = config.paths.gate_dir.parent / "documentation-pass.json"
    if config.workspace:
        from agent_flow import workspace_review

        before = workspace_review.snapshot(config, resolved_target)
        members, evidence = workspace_review.plan(config, resolved_target)
        if invocation.output_path:
            protected = [Path(root) / row["path"] for root, data in evidence.items() for row in data["entries"]]
            _review_output_path(invocation.output_path, protected, config=config)
        click.echo(
            workspace_review.run(
                config,
                invocation,
                resolved_target,
                receipt,
                before,
                members,
                evidence,
                _adapters().structured_review,
                _workspace_transcript,
                attempt=completion_review.begin(config) if managed and config.paths.execution_id else None,
                approve=approve,
            )
        )
        return True
    attempt = completion_review.begin(config) if managed else None
    if attempt:
        from agent_flow import documentation, review_scope, workspace_review

        before = workspace_review.snapshot(config, resolved_target)
        scope = review_scope.inventory(config, config.paths.root)
        evidence = documentation._implementation_evidence(
            config,
            documentation.affected(
                config,
                scope=scope,
                workflow_path=review_scope.exclusions(config, config.paths.root),
            ),
        )
    else:
        evidence = review_context(config)
    if evidence and invocation.output_path:
        protected = [config.paths.root / row["path"] for row in evidence["entries"]]
        _review_output_path(invocation.output_path, protected, config=config)
    if evidence or receipt.exists():
        check_write_paths(config.paths, receipt)
        write_json(receipt, {"required": bool(evidence)})
    if attempt:
        _managed_review(config, invocation, resolved_target, evidence, receipt, attempt, approve, scope, before)
        return True
    if evidence:
        _combined_review(config, invocation, resolved_target, evidence, receipt, approve)
        return True
    return False


def _pass_assessment(value: dict[str, Any]) -> dict[str, Any]:
    if not value["report"].strip():
        raise ValueError("empty assessment")
    if value.get("inspection") == "incomplete":
        return {
            **value,
            "readiness": "blocked",
            "report": value["report"] + "\nIncomplete inspection. Retry documentation review with implementation.",
        }
    return value


def _implementation_pass(
    job: AgentCliInvocation,
    adapter: StructuredReviewAdapter,
    attempt: str | None,
    required: workspace_coverage.Requirements | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    from agent_flow import completion_review, documentation
    from agent_flow.review_schema import TEXT, enum_schema, object_schema, validate_report_schema

    fields = {"readiness": enum_schema("ready", "needs work", "blocked"), "report": TEXT}
    if job.mode == "documentation-review":
        fields.update(documentation.IMPLEMENTATION_FIELDS)
    if attempt:
        fields.update(completion_review.REVIEW_FIELDS)
    if required and required.obligations:
        fields["coverage"] = workspace_coverage.SCHEMA["properties"]["coverage"]
    schema = object_schema(**fields)

    def validate(value: dict[str, Any]) -> dict[str, Any]:
        if job.mode == "documentation-review" and isinstance(value, dict):
            missing = [f"missing required field: {key}" for key in fields if key not in value]
            if missing:
                raise ReportViolations(job.mode, missing)
        validate_report_schema(value, schema, label=job.mode)
        if job.mode == "documentation-review":
            documentation.validate_implementation_assessment(value)
        if required and required.obligations and (gaps := required.gaps(value)):
            value = dict(value, readiness="blocked", report="\n".join([value["report"], *gaps]))
        return _pass_assessment(value)

    try:
        return _validated_review(job, schema, validate, label=job.mode, verbose=False, adapter=adapter)
    except (RuntimeError, OSError, ValueError, AgentCliCommandNotFoundError) as exc:
        raise ValueError(f"{job.mode} failed, retry combined review: {exc}") from exc


def _role_report(role: str, value: dict[str, Any]) -> str:
    title = "Documentation and Verification" if role == "Verification" and "findings" in value else role
    lines = [f"## {title}", value["report"]]
    for key in ("workbook", "delivery", "coverage"):
        if key in value:
            lines.append(f"{key}: {json.dumps(value[key], sort_keys=True)}")
    for finding in value.get("findings", []):
        lines.append(
            f"- {finding['location']}: {finding['problem']}\n  Evidence: {finding['evidence']}\n  Correction: {finding['correction']}"
        )
    return "\n".join([*lines, value["readiness"]])


def _check_completion_agreement(reports: dict[str, Any]) -> None:
    primary = reports["Correctness"]["assessment"]

    def delivery(row: dict[str, Any]) -> set[str]:
        return {json.dumps(item, sort_keys=True) for item in row["delivery"]}

    for item in reports.values():
        row = item["assessment"]
        if row["workbook"] != primary["workbook"] or delivery(row) != delivery(primary):
            row["readiness"] = "blocked"
            row["report"] += "\nWorkbook or delivery evidence conflicts with Correctness. Resolve before sign-off."


def _emit_roles(reports: dict[str, Any], write: Callable[[str, bytes], None]) -> None:
    for role, result in reports.items():
        message = _role_report(role, result["assessment"])
        write(role, (message + "\n").encode())
        click.echo(message)


def _role_prompt(
    config: ProjectConfig,
    invocation: AgentCliInvocation,
    target: Path | None,
    evidence: dict[str, Any],
    scope: dict[str, Any],
    role: str,
    required: workspace_coverage.Requirements,
) -> str:
    from agent_flow import documentation, review_scope

    prompt = invocation.prompt
    if role == "Verification" and evidence:
        prompt = (
            render_template(
                "prompts/documentation-review.md.j2",
                {"standalone": False, "evidence": documentation.review_evidence(invocation, target, evidence)},
            )
            + documentation.inspection_guidance(evidence["entries"])
            + "\n"
            + render_prompt(config, "review", verification=True, inventory_dir=invocation.inventory_dir)
        )
    prompt += review_scope.guidance(role, scope)
    if required.obligations:
        prompt += required.repository_instructions()
        prompt += "\nFor each instruction cite how its rules apply. For each checklist explain application to every edited test scenario, or justify inapplicability.\n"
    return prompt


def _managed_review(
    config: ProjectConfig,
    invocation: AgentCliInvocation,
    target: Path | None,
    evidence: dict[str, Any],
    receipt: Path,
    attempt: str,
    approve: Callable[[], None],
    scope: dict[str, Any],
    before: tuple[str, str | None],
) -> None:
    from agent_flow import completion_review, review_scope, workspace_review
    from agent_flow.adapters.agent_cli import ReviewCancellation
    from agent_flow.storage import write_json

    inputs = completion_review.snapshot(config, before[0])
    adapter = _adapters().structured_review
    cancellation = invocation.cancellation or ReviewCancellation()
    required = workspace_coverage.repository_requirements(config)
    roles = list(review_scope.ROLES)
    summary = json.dumps(scope, sort_keys=True)
    click.echo(f"Local inventory: {summary}")
    with _workspace_transcript(invocation.output_path, [], roles) as write:
        write("Scope", (summary + "\n").encode())

        def prepare(role: str) -> AgentCliInvocation:
            docs = role == "Verification" and bool(evidence)
            prompt = _role_prompt(config, invocation, target, evidence, scope, role, required)
            job = replace(
                invocation,
                prompt=prompt,
                timeout_seconds=3600,
                mode="documentation-review" if docs else invocation.mode,
                output_path=None,
                on_output=lambda chunk: write(role, chunk),
                cancellation=cancellation,
            )
            job.check_prompt_size()
            return job

        jobs = {role: prepare(role) for role in roles}

        def assess(role: str) -> dict[str, Any]:
            try:
                report, meta = _implementation_pass(jobs[role], adapter, attempt, required)
                if not meta.get("session_id"):
                    raise ValueError("Missing reviewer identity")
                return {"assessment": report, "meta": meta}
            except ValueError as exc:
                raise ValueError(f"{role}: {exc}") from exc

        try:
            with workspace_review._assignment_pool(cancellation, 3) as pool:
                reports = workspace_review._collect_assessments({role: pool.submit(assess, role) for role in roles})
            approve()
            if before != workspace_review.snapshot(config, target) or not review_scope.unchanged(
                config, config.paths.root, scope
            ):
                raise ValueError("Stale snapshot. Retry implementation and documentation review.")
            if evidence:
                verification = reports["Verification"]
                verification["assessment"] = _documentation_assessment(config, evidence, verification["assessment"])
            _check_completion_agreement(reports)
            _emit_roles(reports, write)
        except BaseException as exc:
            write("Diagnostics", str(exc).encode())
            raise
    states = {item["assessment"]["readiness"] for item in reports.values()}
    status = "blocked" if "blocked" in states else "needs work" if "needs work" in states else "ready"
    primary = reports["Correctness"]
    reviewer = primary["meta"]["session_id"]
    if status == "ready":
        doc_meta = reports["Verification"]["meta"] if evidence else None
        if doc_meta:
            write_json(
                receipt,
                {
                    "required": True,
                    "fingerprint": before[0],
                    "target": before[1],
                    "reviewer": reviewer,
                    "documentation": doc_meta,
                },
            )
        completion_review.complete(
            config,
            attempt,
            inputs,
            primary["assessment"],
            reviewer,
            doc_meta,
            assignments={name: item["meta"]["session_id"] for name, item in reports.items()},
        )
    click.echo(f"Review agent ID: {reviewer}\n## Readiness\n{status}")


def _combined_review(
    config: ProjectConfig,
    invocation: AgentCliInvocation,
    target: Path | None,
    evidence: dict[str, Any],
    receipt: Path,
    approve: Callable[[], None],
) -> None:
    from tempfile import TemporaryDirectory

    from agent_flow.documentation import inspection_guidance, review_evidence
    from agent_flow.pr_review import review_temp_root
    from agent_flow.workflow import _hash_workspace_path, _workspace_fingerprint, documentation_plan

    adapter = _adapters().structured_review

    def snapshot() -> tuple[str, str | None]:
        return _workspace_fingerprint(config)[0], _hash_workspace_path(target, str(target)) if target else None

    before = snapshot()

    def run_pass(job: AgentCliInvocation) -> tuple[dict[str, Any], dict[str, Any]]:
        return _implementation_pass(job, adapter, None)

    plan = documentation_plan(config, invocation.adapter)
    with TemporaryDirectory(dir=review_temp_root()) as directory:
        log = Path(directory) / "documentation.log" if invocation.output_path else None
        docs = replace(
            invocation,
            args=plan["args"],
            mode="documentation-review",
            output_path=log,
            prompt=render_template(
                "prompts/documentation-review.md.j2",
                {
                    "standalone": False,
                    "evidence": review_evidence(invocation, target, evidence),
                },
            )
            + inspection_guidance(evidence["entries"]),
        )
        invocation.check_prompt_size()
        docs.check_prompt_size()
        with ThreadPoolExecutor(max_workers=2) as pool:
            second = pool.submit(run_pass, docs)
            try:
                primary, meta = run_pass(invocation)
                assessment, doc_meta = second.result()
            finally:
                if log and invocation.output_path:
                    second.exception()
                    if log.exists():
                        with invocation.output_path.open("ab") as stream:
                            stream.write(log.read_bytes())
    approve()
    if before != snapshot():
        raise ValueError("Stale snapshot. Retry implementation and documentation review.")
    assessment = _documentation_assessment(config, evidence, assessment)
    _combined_verdict(primary, meta, assessment, doc_meta, before, receipt)


def _documentation_assessment(
    config: ProjectConfig, evidence: dict[str, Any], assessment: dict[str, Any]
) -> dict[str, Any]:
    from agent_flow.documentation import inspection_gaps

    if config.workspace:
        for root, data in evidence.items():
            for limitation in data["limitations"]:
                click.echo(f"Documentation limitation for {root}: {limitation}")
    if gaps := inspection_gaps(config, evidence):
        assessment = _pass_assessment(
            {**assessment, "inspection": "incomplete", "report": "\n".join([assessment["report"], *gaps])}
        )
    return assessment


def _combined_verdict(
    primary: dict[str, Any],
    meta: dict[str, Any],
    assessment: dict[str, Any],
    doc_meta: dict[str, Any],
    before: tuple[str, str | None],
    receipt: Path,
) -> None:
    from agent_flow.storage import write_json

    for name, value in [("Implementation", primary), ("Documentation", assessment)]:
        click.echo(f"## {name}\n{value['report']}")
        if name == "Documentation":
            for finding in value["findings"]:
                click.echo(
                    f"\n- {finding['location']}: {finding['problem']}\n  Evidence: {finding['evidence']}\n  Correction: {finding['correction']}"
                )
        click.echo(value["readiness"])
    statuses = {primary["readiness"], assessment["readiness"]}
    status = "blocked" if "blocked" in statuses else "needs work" if "needs work" in statuses else "ready"
    reviewer = meta.get("session_id") or doc_meta.get("session_id")
    if status == "ready":
        if not reviewer:
            raise ValueError("Missing combined reviewer identity")
        write_json(
            receipt,
            {
                "required": True,
                "fingerprint": before[0],
                "target": before[1],
                "reviewer": reviewer,
                "documentation": doc_meta,
            },
        )
    click.echo(f"Review agent ID: {reviewer}\n## Readiness\n{status}")


def _prepare_gate_review(
    config: ProjectConfig, gate_name: str, resolved_target: Path | None, output: Path | None
) -> Path | None:
    if config.workspace and resolved_target is not None:
        config.workspace.require_workspace_target(resolved_target)
    if config.workspace and gate_name == GateName.IMPLEMENTATION_REVIEW.value:
        from agent_flow.workflow import restart_workspace_review

        restart_workspace_review(config)
    return _review_output_path(output, _review_inputs(config, gate_name, resolved_target), config=config)


def _run_review(gate_name: str, target: Path | None, review_agent: str | None, output: Path | None) -> None:
    from tempfile import TemporaryDirectory

    from agent_flow.pr_review import review_temp_root
    from agent_flow.storage import workflow_lock

    config = _existing_valid_config(review_agent=review_agent)
    coordinated = config.workspace and gate_name == GateName.IMPLEMENTATION_REVIEW.value
    with workflow_lock(config, "review", _adapters().acquire_lock) if coordinated else nullcontext():
        if coordinated:
            config = _existing_valid_config(review_agent=review_agent)
        with TemporaryDirectory(dir=review_temp_root()) as directory:
            _launch_gate_review(config, gate_name, target, review_agent, output, Path(directory))


def _launch_gate_review(
    config: ProjectConfig,
    gate_name: str,
    target: Path | None,
    review_agent: str | None,
    output: Path | None,
    inventory_dir: Path,
) -> None:
    from subprocess import CalledProcessError

    from agent_flow import brief_review

    if gate_name == GateName.BRIEF_REVIEW.value and target is None:
        raise click.UsageError("--target is required for brief-review")
    try:
        resolved_target = _review_target(
            config.paths.root,
            target,
            extra_roots=[config.paths.briefs, config.paths.current] if config.paths.external else [],
        )
        output_path = _prepare_gate_review(config, gate_name, resolved_target, output)
        if config.workspace and gate_name == GateName.IMPLEMENTATION_REVIEW.value:
            from agent_flow.workspace_context import implementation_review_config

            config = implementation_review_config(config, review_agent)
        plan = gate_review_plan(config, gate_name, review_agent, target=resolved_target, inventory_dir=inventory_dir)
        prompt = str(plan["prompt"])
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    context = [
        "",
        "## agent-flow review invocation context",
        "",
        f"Gate: {gate_name}",
    ]
    if resolved_target is not None:
        context.append(f"Target: {config.paths.display(resolved_target)}")
    prompt = prompt.rstrip() + "\n" + "\n".join(context) + "\n"
    invocation = AgentCliInvocation(
        adapter=str(plan["adapter"]),
        command=str(plan["command"]),
        args=list(plan["args"]),
        prompt=prompt,
        mode=gate_name,
        inventory_dir=inventory_dir,
        prompt_via_stdin=PROVIDERS[str(plan["adapter"])].prompt_via_stdin,
        cwd=config.paths.root,
        output_path=output_path,
    )
    click.echo(
        f"Launching configured {gate_name} reviewer: provider={plan['adapter']}"
        + (f" model={plan['model']}" if plan["adapter"] != "codex" else ""),
        err=True,
    )
    if output_path is not None:
        click.echo(f"Review output log: {output_path}", err=True)
    try:
        if gate_name == GateName.BRIEF_REVIEW.value:
            assert resolved_target
            path = brief_review.record_path(config, resolved_target)
            _review_output_path(output_path, [config.paths.config, *([path] if path else [])], config=config)
            brief_review.run(
                config,
                resolved_target,
                invocation,
                path,
                _adapters().structured_review,
                _workspace_transcript,
                lambda: _existing_valid_config(review_agent=review_agent),
                click.echo,
            )
            return
        _launch_implementation(config, invocation, resolved_target)
    except click.exceptions.Exit:
        raise
    except CalledProcessError as exc:
        click.echo(f"Error: configured reviewer exited with status {exc.returncode}", err=True)
        raise click.exceptions.Exit(exc.returncode) from exc
    except (AgentCliCommandNotFoundError, OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc


def _launch_implementation(config: ProjectConfig, invocation: AgentCliInvocation, target: Path | None) -> None:
    from agent_flow.compliance import review_checks

    documents = _review_documents_for_policy(config, target)
    with review_checks(config.paths.root, documents=documents) as (cancellation, before_launch, approve, view):
        invocation = replace(invocation, cancellation=cancellation, before_launch=before_launch, review_view=view)
        if _review_documents(config, invocation, target, approve):
            return
        invocation.check_prompt_size()
        approve()
        result = _adapters().agent_cli.launch(invocation)
        if result.returncode:
            click.echo(f"Error: configured reviewer exited with status {result.returncode}", err=True)
            raise click.exceptions.Exit(result.returncode)
        if result.log_error is not None:
            raise click.ClickException(f"review output log failed: {result.log_error}")


def _review_documents_for_policy(config: ProjectConfig, target: Path | None) -> tuple[Path, ...]:
    current = config.paths.current
    objective = (config.paths.root / target).resolve() if target else current / "CHANGE.md"
    return objective, current / "WORKBOOK.md"


def _workspace_review_inputs(config: ProjectConfig) -> list[Path]:
    assert config.workspace
    paths = config.paths
    protected = [
        config.workspace.record.binding,
        config.workspace.catalog.path,
        paths.current / "execution.json",
        paths.current / "WORKBOOK.md",
        paths.artifacts_registry,
        paths.gate_dir / "brief-review.json",
        paths.gate_dir / "implementation-review.json",
    ]
    if paths.binding is not None:
        protected.append(paths.binding)
    for member in config.workspace.members:
        protected.extend(Path(path) for path in member.instructions())
        if member.config:
            protected.append(member.config.paths.config)
            protected.extend(authority_paths(member.config))
            protected.extend(member.root / path for path in member.config.documentation)
            for component in member.config.components.values():
                protected.extend(member.root / path for path in component.documentation)
    return protected


def _review_inputs(config: ProjectConfig, review_name: str, target: Path | None) -> list[Path]:
    protected = [target] if target is not None else []
    protected.append(config.paths.gate_dir.parent / "completion.json")
    protected.append(config.paths.gate_dir.parent / "review-scope.json")
    protected.append(config.paths.gate_dir.parent / "documentation-pass.json")
    active_brief = config.paths.current / "CHANGE.md"
    if review_name in {"alignment-review", GateName.IMPLEMENTATION_REVIEW.value} and active_brief.is_file():
        protected.append(active_brief)
    if review_name == GateName.IMPLEMENTATION_REVIEW.value:
        protected.append(config.paths.config)
        protected.extend(config.paths.root / name for name in config.documentation)
        for owner in config.components.values():
            protected.extend(config.paths.root / name for name in owner.documentation)
    if review_name == "alignment-review" or config.workspace:
        protected.append(config.paths.config)
        protected.extend(authority_paths(config))
    if config.workspace:
        protected.extend(_workspace_review_inputs(config))
    return protected


def _review_target(root: Path, target: Path | None, extra_roots: list[Path] | None = None) -> Path | None:
    if target is None:
        return None
    resolved = (root / target).resolve()
    if not any(resolved.is_relative_to(directory.resolve()) for directory in [root, *(extra_roots or [])]):
        raise click.UsageError("--target must be inside the project or its resolved brief/execution store")
    if not resolved.is_file():
        raise click.UsageError(f"--target does not exist or is not a file: {target}")
    return resolved


def _review_output_path(
    output: Path | None, protected: list[Path], *, config: ProjectConfig | None = None
) -> Path | None:
    if output is None:
        return None
    resolved = output.resolve()
    if config is not None and config.paths.external and resolved.is_relative_to(config.paths.root):
        raise click.UsageError("stealth review logs must be outside the source checkout")
    if config is not None and config.workspace:
        protected = [*protected, *(Path(entry["path"]) for entry in artifacts_list(config))]
    for input_path in protected:
        if resolved == input_path.resolve() or (
            resolved.exists() and input_path.exists() and resolved.samefile(input_path)
        ):
            raise click.UsageError(f"--output would overwrite protected review input: {input_path}")
    if config is not None and config.workspace and resolved.is_file() and resolved.stat().st_nlink > 1:
        raise click.UsageError("workspace review transcript must not overwrite a hard-linked file")
    return resolved


@agent_gate.command("mark-clean")
@click.option("--gate", "gate_name", default=GateName.BRIEF_REVIEW.value)
@click.option("--target", type=click.Path(path_type=Path), required=True)
@click.option("--review-agent-id", required=True)
@click.option("--readiness", default="ready")
def agent_gate_mark_clean(gate_name: str, target: Path, review_agent_id: str, readiness: str) -> None:
    """Record a clean review gate."""

    from agent_flow.storage import workflow_lock

    config = _config()
    coordinated = config.workspace and gate_name == GateName.IMPLEMENTATION_REVIEW.value
    with workflow_lock(config, "review", _adapters().acquire_lock) if coordinated else nullcontext():
        verify = None
        if gate_name == GateName.IMPLEMENTATION_REVIEW.value:
            from agent_flow.compliance import review

            verify = review(config.paths.root, documents=_review_documents_for_policy(config, target))
        record = mark_gate_clean(
            config, gate_name, target, review_agent_id, readiness, before_write=verify or (lambda: None)
        )
        _json({"record": str(record)})


@agent_gate.command("invalidate")
@click.option("--gate", "gate_name", default=GateName.BRIEF_REVIEW.value)
@click.option("--reason", required=True)
@click.option("--target", type=click.Path(path_type=Path), default=None)
def agent_gate_invalidate(gate_name: str, reason: str, target: Path | None) -> None:
    """Invalidate a gate."""

    _json({"record": str(invalidate_gate(_config(), gate_name, reason, target))})


@agent.command("watch")
@click.option("--target", type=click.Path(path_type=Path), help="Managed brief or ad hoc review target.")
def agent_watch(target: Path | None) -> None:
    """Wait for checks on a newly pushed head, new PR comments, or a merge or close, then print one JSON summary."""
    from agent_flow.adapters.git import SubprocessGitAdapter
    from agent_flow.watch import (
        ERROR_CODE,
        SCHEMA_VERSION,
        WORKSPACE_SCHEMA_VERSION,
        WaitingForPush,
        Watch,
        WorkspaceWatch,
    )

    adapters = _adapters()
    schema = SCHEMA_VERSION
    report: dict[str, Any] | None = None

    watch: Watch | None = None

    def progress(message: str | WaitingForPush) -> None:
        click.echo(str(message), err=True)
        if isinstance(message, WaitingForPush) and (
            not managed or watch is None or message.target == watch.starting_target
        ):
            record(f"{message.target.repository} {message.target.branch}: {message}")

    try:
        config = _config()
        git = SubprocessGitAdapter(config.paths.root)
        destination = activity_destination(config, target)
        clean_journal = None
        if destination is not None and destination.is_relative_to(git.root) and not git.path_has_changes(destination):
            clean_journal = destination
        with activity(config, "watch", destination, adapters.activity_opener, _activity_warning) as record:
            managed = record.path == config.paths.current / "WORKBOOK.md"
            if config.workspace:
                schema = WORKSPACE_SCHEMA_VERSION
                report = WorkspaceWatch(config.paths, config.workspace, adapters.github, adapters.clock, progress).run()
            else:
                watch = Watch(
                    config.paths,
                    git,
                    adapters.github,
                    adapters.clock,
                    progress,
                    journal=clean_journal,
                )
                report = watch.run()
            if not managed or watch is None or watch.current_target == watch.starting_target:
                record(watch_result(report))
    except (click.ClickException, OSError, ValueError, RuntimeError) as exc:
        message = exc.format_message() if isinstance(exc, click.ClickException) else str(exc)
        report = {"schema_version": schema, "error": {"code": ERROR_CODE, "message": message}}
    assert report is not None
    summary = json.dumps(report, indent=2, sort_keys=True)
    thread = os.environ.get(THREAD_VARIABLE)
    if thread:
        try:
            adapters.codex_wake.queue(thread, summary)
            click.echo(f"Queued the summary to Codex session {thread}", err=True)
        except CodexWakeError as exc:
            click.echo(f"Codex wake-up failed: {exc}", err=True)
    click.echo(summary)
    if "error" in report:
        click.echo(f"Error: {report['error']['message']}", err=True)
        raise click.exceptions.Exit(1)


@agent.command("doctor")
def agent_doctor() -> None:
    """Print JSON setup diagnostics."""

    _json(doctor(_config()).to_dict())


def _config() -> ProjectConfig:
    try:
        return load_config(discover_root())
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc


def _config_or_default(member: str | None = None) -> tuple[ProjectConfig, str | None]:
    """Return the loaded config, or a repair config plus the load error message."""

    root = discover_root()
    from agent_flow.storage import resolve_paths

    paths = resolve_paths(root)
    config_path = paths.config
    if not config_path.exists():
        if paths.external:
            raise click.ClickException(f"missing configuration: {config_path}")
        return default_config(root), f"missing {CONFIG_FILE_NAME}: {config_path}"
    try:
        if member and paths.workspace_id:
            from agent_flow.workspace_context import load_workspace_config

            return load_workspace_config(paths, member), None
        return load_config(root), None
    except (OSError, ValueError) as exc:
        if paths.workspace_id:
            raise click.ClickException(str(exc)) from exc
        return replace(_repair_config_context(root, config_path), paths=paths), str(exc)


def _repair_config_context(root: Path, config_path: Path) -> ProjectConfig:
    """Recover safe prompt context when unrelated config keys prevent loading."""

    fallback = default_config(root)
    try:
        data = tomllib.loads(config_path.read_text())
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return fallback
    project = data.get("project")
    if isinstance(project, dict):
        raw_name = project.get("name")
        raw_flavor = project.get("flavor")
        name = raw_name if isinstance(raw_name, str) and raw_name.strip() else fallback.name
        flavor = raw_flavor if isinstance(raw_flavor, str) and raw_flavor in FLAVOR_SURFACES else fallback.flavor
        fallback = default_config(root, name=name, flavor=flavor)
        if raw_flavor == flavor:
            fallback = replace(fallback, configured_flavor=flavor)
    surfaces = data.get("surfaces")
    if not isinstance(surfaces, dict):
        return fallback
    enabled = surfaces.get("enabled")
    if not isinstance(enabled, list):
        return fallback
    configured_surfaces = tuple(surface for surface in enabled if isinstance(surface, str))
    return replace(
        fallback,
        surfaces=tuple(surface for surface in configured_surfaces if surface not in RETIRED_SURFACE_IDS),
        configured_surfaces=configured_surfaces,
    )


def _config_status(load_error: str | None) -> str:
    if load_error is None:
        return "Config status: loaded"
    return "Config status: agent-flow.config could not be loaded\n\n```\n" + load_error + "\n```"


def _existing_valid_config(*, review_agent: str | None = None, alignment: bool = False):
    root = discover_root()
    from agent_flow.storage import resolve_paths

    config_path = resolve_paths(root).config
    if not config_path.exists():
        raise click.ClickException(f"missing {CONFIG_FILE_NAME}: {config_path}")
    try:
        config = load_config(root)
    except Exception as exc:
        raise click.ClickException(f"agent-flow.config cannot be loaded: {exc}") from exc
    if config.workspace:
        from agent_flow.workspace_context import validate_member_authorities

        validate_member_authorities(config.workspace, alignment=alignment)
        return config
    from agent_flow.config import validate_settings

    result = validate_settings(config, config.flavor, review_provider=review_agent)
    if not result.ok:
        raise click.ClickException(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    return config


def _json(data: object) -> None:
    click.echo(json.dumps(data, indent=2, sort_keys=True))


def _launch_adapter(
    config,
    mode: str,
    *,
    brief_path: Path | None = None,
    objective: str | None = None,
    required: bool = True,
    provider: str | None = None,
    config_status: str | None = None,
    selection: tuple[str, str | None] | None = None,
    member_dirs: tuple[Path, ...] = (),
    archive_current: bool = False,
) -> bool:
    _prepare_launch_workspace(config, mode, brief_path)
    for directory in member_dirs:
        directory.mkdir(parents=True, exist_ok=True)
    plan = launch_plan(config, brief_path, provider=provider, member_dirs=member_dirs)
    if not _confirm_agent_launch(plan, mode, config.paths.root):
        return False

    if mode == "implement" and brief_path is not None:
        activated = _activate_implementation(
            config,
            brief_path,
            interactive=True,
            archive_current=archive_current,
        )
        if activated is None:
            click.echo("Implementation session was not started.")
            return False
        config, brief_path = activated
        plan = launch_plan(config, brief_path, provider=provider)

    if mode == "implement":
        click.echo("Implementation is not complete after non-workbook changes until a clean quality gate is recorded.")
    return _run_owner_agent(config, mode, plan, brief_path, objective, required, config_status, selection)


def _prepare_launch_workspace(config: ProjectConfig, mode: str, brief_path: Path | None = None) -> None:
    if config.paths.external:
        from agent_flow.executions import require_implementation_execution

        if mode == "implement" and brief_path is None:
            require_implementation_execution(config)
        # Stealth path resolution (storage.py) always sets both directories.
        assert config.paths.local_state is not None and config.paths.project_store is not None
        config.paths.local_state.mkdir(parents=True, exist_ok=True)
        config.paths.project_store.mkdir(parents=True, exist_ok=True)


def _run_owner_agent(config, mode, plan, brief_path, objective, required, config_status, selection=None) -> bool:
    prompt = _launch_prompt(
        config, mode, brief_path=brief_path, objective=objective, config_status=config_status, selection=selection
    )
    invocation = AgentCliInvocation(
        adapter=str(plan["adapter"]),
        command=str(plan["command"]),
        args=list(plan["args"]),
        prompt=prompt,
        mode=mode,
        cwd=config.paths.root,
    )
    click.echo(f"Launching {plan['adapter']} {mode} session...")
    try:
        result = _adapters().agent_cli.launch(invocation)
    except AgentCliCommandNotFoundError as exc:
        if required:
            raise click.ClickException(str(exc)) from exc
        click.echo(f"Agent launch unavailable: {exc}")
        return False
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    if result.returncode:
        message = f"adapter exited with status {result.returncode}"
        if required:
            raise click.ClickException(message)
        click.echo(f"Agent launch failed: {message}")
        return False
    return True


@dataclass(frozen=True)
class CliAdapters:
    """Outside-world adapters used by CLI commands; pass a replacement as the root Click context object."""

    agent_cli: AgentCliAdapter = field(default_factory=SubprocessAgentCliAdapter)
    structured_review: StructuredReviewAdapter = field(default_factory=SubprocessStructuredReviewAdapter)
    capture: CaptureAdapter = field(default_factory=SubprocessCaptureAdapter)
    github: GitHubAdapter = field(default_factory=GhGitHubAdapter)
    clock: Clock = field(default_factory=SystemClock)
    codex_wake: CodexWake = field(default_factory=SubprocessCodexWake)
    workspace_log_opener: Callable[[Path], BinaryIO] = field(default=_open_review_log)
    activity_opener: ActivityOpener = field(default=open_activity)
    acquire_lock: LockOpener = field(default=local_lock)
    trunk_git: TrunkGit = field(default_factory=CatalogGit)


def _adapters() -> CliAdapters:
    context = click.get_current_context(silent=True)
    adapters = context.find_root().obj if context is not None else None
    return adapters if isinstance(adapters, CliAdapters) else CliAdapters()


def _activate_implementation(
    config: ProjectConfig,
    brief_path: Path,
    *,
    interactive: bool = False,
    archive_current: bool = False,
) -> tuple[ProjectConfig, Path] | None:
    while True:
        try:
            activate_change(
                config,
                str(brief_path),
                archive_current=archive_current,
            )
            config = load_config(config.paths.root)
            return config, config.paths.current / "CHANGE.md"
        except BriefReviewRequiredError as exc:
            from agent_flow.storage import agent_command, cli_command

            command = cli_command(config.paths) if interactive else agent_command(config.paths)
            raise click.ClickException(
                f"{exc}. Run `{command} clarify {shlex.quote(brief_path.stem)}` first, then retry implementation."
            ) from exc
        except ActiveChangeExistsError as exc:
            if not interactive:
                from agent_flow.storage import agent_command

                command = agent_command(config.paths)
                active_id = (current(config) or {}).get("id")
                if not active_id:
                    raise click.ClickException("Active change moved. Retry implementation.") from exc
                raise click.ClickException(
                    f"another change is active: {active_id}. Run `{command} finish --check`. "
                    "For apparently delivered work, recover only substantiated evidence and triage received feedback. "
                    "Run required verification even with no diff and record the results. "
                    f"Use `{command} prompt implement` to refresh missing or stale independent reviews and gates, "
                    f"then reassess with `{command} finish --check`. "
                    "Do not edit the old implementation or overwrite a divergent brief. "
                    f"If eligible, run `{command} finish {active_id}`, then retry `{command} implement {shlex.quote(brief_path.stem)}`. "
                    "Otherwise report blockers and ask whether to resume or preserve unfinished work. "
                    "Use --archive-current only with explicit user authorization."
                ) from exc
            click.echo(str(exc))
            if not click.confirm("Archive the current unfinished work and implement this brief?", default=False):
                return None
            archive_current = True
        except (OSError, ValueError, RuntimeError) as exc:
            raise click.ClickException(str(exc)) from exc


def _confirm_agent_launch(plan: dict, mode: str, root: Path) -> bool:
    if plan.get("enabled"):
        return True
    if mode != "implement":
        click.echo(json.dumps(plan, indent=2))
        return False
    if resolve_executable(str(plan["command"]), root) is None:
        raise click.ClickException(str(AgentCliCommandNotFoundError(str(plan["command"]))))
    click.echo("Automatic agent launching is disabled by workflow.start_launches_agent = false.")
    if click.confirm(f"Start implementation with {plan['adapter']} anyway?", default=False):
        return True
    click.echo("Implementation session was not started.")
    return False


def _launch_prompt(
    config,
    mode: str,
    *,
    brief_path: Path | None = None,
    objective: str | None = None,
    config_status: str | None = None,
    selection: tuple[str, str | None] | None = None,
) -> str:
    prompt = render_prompt(
        config,
        mode,
        configure_selection=selection,
        ad_hoc=brief_path is None and objective is not None,
        objective=brief_path.read_text() if mode == "clarify" and brief_path else objective or "",
    )
    mode_label = {
        "clarify": "clarification",
        "implement": "implementation",
        "configure": "configuration",
        "init-config": "initial configuration",
    }.get(mode, mode)
    context_lines = ["", "## agent-flow invocation context", ""]
    if brief_path:
        context_lines.extend([f"Mode: brief-targeted {mode_label}", f"Change Brief: {brief_path}"])
    elif objective:
        context_lines.extend([f"Mode: ad hoc {mode_label}", f"Objective: {objective}"])
    else:
        context_lines.append(f"Mode: raw {mode_label} chat. No Change Brief was provided.")
    if config_status is not None:
        context_lines.extend(["", config_status])
    return prompt.rstrip() + "\n" + "\n".join(context_lines) + "\n"
