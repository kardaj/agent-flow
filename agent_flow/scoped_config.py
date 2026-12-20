"""Preview and compare-and-swap updates to registered configuration."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

import click
import tomlkit

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.config_evidence import impact, project_remotes
from agent_flow.overlays import (
    SCOPES,
    Layers,
    Values,
    checked,
    difference,
    expand,
    fingerprint,
    flatten,
    member_paths,
    rows,
    runtime_values,
)
from agent_flow.paths import discover_root
from agent_flow.storage import (
    local_lock,
    match_project,
    outside_checkout,
    resolve_paths,
    state_home,
    write_json,
)
from agent_flow.trunk import Snapshot, TrunkGit, isolated, project_repository
from agent_flow.workspace_records import workspace_record
from agent_flow.workspaces import require_member_checkout


def select(member: str | None) -> Layers:
    paths = resolve_paths(discover_root())
    if paths.workspace_id:
        assert paths.work_home
        workspace = workspace_record(paths.workspace_id, paths.work_home)
        candidates = [m for m in workspace.members if member is None or member in (m.repository, m.name)]
        if len(candidates) != 1:
            raise ValueError("Select exactly one workspace member with --member OWNER/NAME")
        checkout = require_member_checkout(workspace, candidates[0])
        if (checkout.root / "agent-flow.config").is_file():
            raise ValueError(
                f"{candidates[0].repository} uses embedded configuration. Enter its checkout and select --mode stealth explicitly to inspect the registered configuration."
            )
        git = SubprocessGitAdapter(checkout.root)
        match = match_project(paths.work_home, {k: git.remote_url(k) or v for k, v in checkout.remotes.items()})
        if not match:
            raise ValueError("Member requires a registered stealth configuration")
        paths = member_paths(paths, checkout, match)
    elif member:
        raise ValueError("--member requires a workspace")
    if not paths.layered:
        raise ValueError("Select registered stealth with --mode stealth without --config")
    return Layers(paths)


def snapshot(layers: Layers) -> str:
    p = layers.paths
    assert p.project_store
    return fingerprint(
        {
            str(f): f.read_bytes().hex() if f.exists() else None
            for f in [*layers.files.values(), p.project_store / "project.json"]
        }
    )


def _persist(layers: Layers, scope: str, changes: Values, pinned: Snapshot | None, previous: bytes | None) -> None:
    file = layers.require(scope)
    if scope == "project":
        assert pinned
        pinned.publish(file, tomlkit.dumps(expand(changes)).encode(), previous)
    elif changes:
        write_json(file, {"target": layers.targets[scope], "changes": rows(changes)})
    else:
        file.unlink(missing_ok=True)


def _candidate(current: Values, intended: Path | None, patch: Path | None, remove: tuple[str, ...]) -> Values:
    if intended and (patch or remove):
        raise ValueError("Choose complete --intended or sparse --patch/--remove")
    if intended or patch:
        file = intended or patch
        assert file
        supplied = flatten(tomllib.loads(file.read_text()), sparse=patch is not None)
        current = supplied if intended else {**current, **supplied}
    for key in remove:
        matches = [k for k in current if ".".join(k) == key]
        if len(matches) != 1:
            raise ValueError(f"Unknown or ambiguous removal: {key}")
        current[matches[0]] = None
    return current


def _promotion(
    layers: Layers, scope: str, changes: Values, only: tuple[str, ...], retire: bool, result: dict
) -> dict[str, Values]:
    p = layers.paths
    if only:
        chosen = {k: v for k, v in changes.items() if ".".join(k) in only}
        if len(chosen) != len(set(only)):
            raise ValueError("Unknown or ambiguous --only key")
        changes = chosen
    if not changes:
        raise ValueError(f"No {scope} differences to promote")
    base = layers.read("project")
    proposed = {**base, **changes}
    updates = {"project": proposed}
    result.update(target=str(p.config), diff=rows(difference(base, proposed)))
    inherited_after = layers.resolve(updates, stop=scope)[0]
    redundant = {k for k in changes if fingerprint(inherited_after.get(k)) == fingerprint(changes[k])}
    result["retirable"] = [".".join(k) for k in sorted(redundant)]
    if retire:
        if result["diff"]:
            raise ValueError("Approve the project share first. Then preview --retire separately.")
        if not redundant:
            raise ValueError("No redundant selected overrides to retire")
        result.update(target=str(layers.require(scope)), retiring=result["retirable"])
        return {scope: {k: v for k, v in layers.read(scope).items() if k not in redundant}}
    return updates


def preview_diff(action: str, layers: Layers, scope: str, inherited: Values, current: Values) -> list[dict]:
    if action == "diff":
        return rows(difference(inherited, current))
    try:
        before = {**inherited, **layers.read(scope)}
    except ValueError:
        if action != "clear":
            raise
        return [{"clear_invalid_overlay": str(layers.require(scope))}]
    return rows(difference(before, current))


def edit(
    action: str,
    scope: str,
    member: str | None,
    approve: str | None,
    *,
    intended: Path | None = None,
    patch: Path | None = None,
    remove: tuple[str, ...] = (),
    only: tuple[str, ...] = (),
    retire: bool = False,
    git: TrunkGit | None = None,
) -> dict:
    layers = select(member)
    p = layers.paths
    selected = layers.require(scope)
    version = snapshot(layers)
    inherited, inherited_sources = layers.resolve(stop=scope)
    changes = {} if action == "clear" else layers.read(scope)
    current = {**inherited, **changes}
    if action == "configure":
        current = _candidate(current.copy(), intended, patch, remove)
        changes = difference(inherited, current)
    result: dict[str, Any] = {
        "context": layers.identity,
        "scope": scope,
        "target": str(selected),
        "diff": preview_diff(action, layers, scope, inherited, current),
    }
    if action == "diff":
        result["settings"] = expand(current)
        return result
    updates = {scope: changes}
    if action == "promote":
        updates = _promotion(layers, scope, changes, only, retire, result)

    def publish(pinned: Snapshot | None = None) -> dict:
        return _publish(
            layers, updates, result, version, member, approve, inherited, changes, pinned, inherited_sources
        )

    if "project" in updates:
        repo = project_repository(project_remotes(p))
        with isolated(repo, result, git) as trunk:
            try:
                checked(trunk.root, expand(updates["project"]))
            except ValueError as exc:
                raise ValueError(
                    f"{repo.key} trunk {repo.trunk} at {trunk.revision}, checkout {p.root} branch {p.branch or 'detached'}, {scope} proposal for project scope: {exc}. Restore required files and headings on trunk or correct the proposal before retrying."
                ) from exc
            result.update(
                repository=repo.key, trunk=repo.trunk, suggestion="Compatible with catalog trunk. Approve to share."
            )
            trunk.verify()
            return publish(trunk)
    return publish()


def _publish(
    layers: Layers,
    updates: dict[str, Values],
    result: dict,
    version: str,
    member: str | None,
    approve: str | None,
    inherited: Values,
    changes: Values,
    pinned: Snapshot | None,
    inherited_sources: dict[tuple[str, ...], str],
) -> dict:
    p = layers.paths

    def validate() -> None:
        values, sources = layers.resolve(updates)
        try:
            checked(p.root, expand(values), sources)
            if "project" not in updates:
                checked(
                    p.root,
                    expand({**inherited, **changes}),
                    {**inherited_sources, **dict.fromkeys(changes, result["scope"])},
                )
        except ValueError as exc:
            raise layers.failure(exc, sources) from exc

    validate()
    replacements = {layers.files[s]: v for s, v in updates.items()}
    result["impact"] = impact(p, replacements)
    token = fingerprint([version, result, {s: rows(v) for s, v in updates.items()}])
    result.update(approval=token, applied=False)
    if approve is not None:
        lock = state_home() / "registry.lock"
        outside_checkout(p.root, lock)
        with local_lock(lock):
            fresh = select(member)
            previous = p.config.read_bytes() if pinned else None
            if (
                token != approve
                or fresh.identity != layers.identity
                or snapshot(fresh) != version
                or impact(p, replacements) != result["impact"]
            ):
                raise ValueError("Configuration changed. Refresh preview and approve again.")
            validate()
            if pinned:
                if project_repository(project_remotes(p)) != pinned.repository:
                    raise ValueError("Catalog changed. Refresh preview.")
            for s, v in updates.items():
                if s != "project" or result["diff"]:
                    _persist(layers, s, v, pinned, previous)
            result["applied"] = True
    return result


def emit(value: dict) -> None:
    click.echo(json.dumps(value, indent=2, sort_keys=True))


@click.command()
@click.option("--effective", is_flag=True, required=True)
@click.option("--member")
def show(member: str | None, effective: bool) -> None:
    """Explain effective settings, including runtime defaults and explicit removals."""
    from agent_flow.config import config_from_data

    layers = select(member)
    values, sources = layers.resolve()
    effective_values = runtime_values(config_from_data(layers.paths.root, expand(values)), values)
    for key in values:
        if key[:-1] in (("review", "codex"), ("alignment_review",)) and key[-1] in ("model", "effort"):
            sources[key] = "default"
    defaults = [{"key": list(k), "scope": "default", "removed": False} for k in effective_values if k not in values]
    for key in (
        ("instructions", "update_agents_md"),
        ("integration", "update_pyproject"),
        ("integration", "manage_gitignore"),
        ("git", "create_branch_on_start"),
    ):
        if key in values:
            sources[key] = "stealth"
        for row in defaults:
            if row["key"] == list(key):
                row["scope"] = "stealth"
    emit(
        {
            "context": layers.identity,
            "settings": expand(effective_values),
            "sources": defaults
            + [{"key": list(k), "scope": s, "removed": k not in values} for k, s in sources.items()],
        }
    )


@click.command()
@click.option("--scope", type=click.Choice(SCOPES), default="local")
@click.option("--member")
def diff(scope: str, member: str | None) -> None:
    """Compare a layer against inheritance, excluding narrower overrides."""
    emit(edit("diff", scope, member, None))


@click.command()
@click.option("--scope", type=click.Choice(SCOPES[1:]), required=True)
@click.option("--member")
@click.option("--approve", help="Apply a preview token.")
def clear(scope: str, member: str | None, approve: str | None) -> None:
    """Remove just the selected overlay."""
    emit(edit("clear", scope, member, approve))


@click.command()
@click.option("--scope", type=click.Choice(SCOPES[1:]), default="local")
@click.option("--member")
@click.option("--to", type=click.Choice(["project"]), required=True)
@click.option("--only", multiple=True, help="Promote only this dotted key. Repeatable.")
@click.option("--approve", help="Apply a preview token.")
@click.option(
    "--retire", is_flag=True, help="After sharing, preview separate retirement of redundant selected overrides."
)
def promote(scope: str, member: str | None, to: str, only: tuple[str, ...], approve: str | None, retire: bool) -> None:
    """Check selected differences against fresh catalog trunk before sharing."""
    emit(edit("promote", scope, member, approve, only=only, retire=retire))


def describe(group: click.Group, configure: click.Command, audit: click.Command) -> None:
    """Share scoped command examples between the agent index and leaf help."""
    update = "context scope target diff impact approval applied"
    shared = "phase repository revision trunk suggestion"
    bulk = "schema_version operation dry_run ok run_id retry_of filters (after selection) results totals errors. Per repository: repository trunk revision status diff backup coverage findings errors registered embedded impact. Diagnostics: code phase message. Coverage: path scope status."
    sections = [group.epilog] if group.epilog else []
    sections.append("Registered stealth configuration")
    for command, example, keys in (
        (audit, "config audit --all --org example", bulk),
        (show, "config show --effective", "context settings sources"),
        (diff, "config diff --scope local", "context scope target diff settings"),
        (clear, "config clear --scope local", update),
        (promote, "config promote --to project", f"{update} retirable (conditional retiring {shared})"),
        (configure, "configure --patch candidate.toml", f"{update} (project scope also {shared})"),
    ):
        command.epilog = f"Example: agent-flow agent {example}\n\nJSON for this invocation: {keys}"
        if command in (configure, audit):
            command.epilog += "\n\nWithout routes, the selection is per invocation. Use --home . to select the current directory for this command. Omit --home to use the configured default. No marker is required. Keep work homes outside catalog source checkouts. With routes, --home changes fallback storage only and the configured catalogs remain combined unless AGENT_FLOW_REPOS_CONFIG replaces them."
        if command is configure:
            command.epilog += (
                f"\n\nExample: agent-flow agent configure --all --repo example/api --dry-run\n\nJSON for --all: {bulk}"
            )
        with click.Context(
            command, parent=click.Context(group, info_name="agent-flow agent"), info_name=example.split(" --")[0]
        ) as context:
            sections.append(command.get_help(context))
    group.epilog = "\n\n".join(sections)


def install(group: click.Group) -> None:
    for command in (show, diff, clear, promote):
        group.add_command(command)
