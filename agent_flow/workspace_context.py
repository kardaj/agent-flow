"""Live configuration and review scopes for one workspace."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.catalog import Catalog, require_catalog
from agent_flow.components import authority_paths, checklists, instruction_paths
from agent_flow.config import config_from_data, default_config, validate_source_containment, validate_test_review
from agent_flow.flavors import SURFACE_CATALOG
from agent_flow.models import ProjectConfig, ProjectPaths, TestReviewSettings
from agent_flow.storage import match_project, outside_checkout, registered_config
from agent_flow.workspace_records import Member, Workspace, workspace_record
from agent_flow.workspaces import require_member_checkout


@dataclass(frozen=True)
class MemberContext:
    member: Member
    root: Path
    trunk: str | None
    provenance: str
    config: ProjectConfig | None

    def row(self) -> dict[str, Any]:
        return {
            "name": self.member.name,
            "repository": self.member.repository,
            "role": self.member.role,
            "path": str(self.root),
            "trunk": self.trunk,
            "flavor": self.config.flavor if self.config else None,
            "configuration": self.provenance,
        }

    @property
    def workflow_directory(self) -> Path | None:
        """The member's own workflow records; only an embedded member keeps them in its checkout."""
        return self.root / "changes" if self.provenance == "embedded" else None

    def owns_workflow_path(self, path: str | Path) -> bool:
        return _is_workflow_path(self.root, self.workflow_directory, path)

    def instructions(self) -> list[str]:
        paths = {self.root / "AGENTS.md"}
        if self.config:
            for scope in (None, *self.config.components):
                paths.update(self.root / path for path in instruction_paths(self.config, scope))
        return sorted(
            str(path)
            for path in paths
            if path.resolve().is_relative_to(self.root) and not self.owns_workflow_path(path) and path.is_file()
        )


@dataclass(frozen=True)
class WorkspaceContext:
    record: Workspace
    catalog: Catalog
    members: tuple[MemberContext, ...]

    def row(self) -> dict[str, Any]:
        return {
            "id": self.record.id,
            "branch": self.record.branch,
            "members": [member.row() for member in self.members],
        }

    def edges(self) -> list[dict[str, str]]:
        by_key = {member.member.repository: member for member in self.members}
        return [
            {
                "source": by_key[source].member.name,
                "relation": relation,
                "target": by_key[target].member.name,
                "path": str(by_key[target].root),
            }
            for source, relation, target in self.catalog.edges()
            if source in by_key and target in by_key
        ]

    def require_workspace_target(self, target: Path) -> None:
        """Reject a review or implementation target taken from a member's own workflow records."""
        for member in self.members:
            if member.owns_workflow_path(target):
                raise ValueError(f"{target}: {member.member.name}'s changes/ directory is outside workspace scope")

    def catalog_evidence(self) -> dict[str, Any]:
        keys = {member.member.repository for member in self.members}
        return {
            "members": [
                (
                    member.member.repository,
                    member.member.role,
                    repo.trunk if repo else None,
                    repo.protected if repo else (),
                )
                for member in self.members
                for repo in [self.catalog.repositories.get(member.member.repository)]
            ],
            "edges": sorted({edge for edge in self.catalog.edges() if edge[0] in keys or edge[2] in keys}),
        }


def load_workspace_config(paths: ProjectPaths, selected: str | None = None) -> ProjectConfig:
    assert paths.work_home is not None
    workspace = workspace_record(paths.workspace_id, paths.work_home)
    catalog = require_catalog()
    members = tuple(
        _load_member(workspace, member, catalog, paths)
        for member in workspace.members
        if selected is None or selected in (member.name, member.repository)
    )
    surfaces = tuple(dict.fromkeys(surface for item in members if item.config for surface in item.config.surfaces))
    config = default_config(paths.root, name=workspace.id)
    if selected and len(members) == 1 and (owner := members[0].config):
        config = replace(
            config,
            flavor=owner.flavor,
            configured_flavor=owner.configured_flavor,
            configured_surfaces=owner.configured_surfaces,
        )
        surfaces = owner.surfaces
    return replace(
        config,
        paths=paths,
        surfaces=surfaces if selected else surfaces or tuple(SURFACE_CATALOG),
        integration=replace(config.integration, update_pyproject=False, manage_gitignore=False),
        instructions=replace(config.instructions, update_agents_md=False),
        workspace=WorkspaceContext(workspace, catalog, members),
    )


def _load_member(workspace: Workspace, member: Member, catalog: Catalog, paths: ProjectPaths) -> MemberContext:
    home = paths.work_home
    assert home
    try:
        checkout = require_member_checkout(workspace, member)
        root = checkout.root
        repository = catalog.repositories.get(member.repository)
        trunk = repository.trunk if repository is not None else None
        path = root / "agent-flow.config"
        provenance = "embedded"
        if not path.is_file():
            git = SubprocessGitAdapter(root)
            remotes = {name: git.remote_url(name) or url for name, url in checkout.remotes.items()}
            match = match_project(home, remotes)
            if match is None:
                return MemberContext(member, root, trunk, "none", None)
            path = registered_config(match[0])
            outside_checkout(root, path)
            provenance = "stealth"
            from agent_flow.overlays import Layers, member_paths

            selected = member_paths(paths, checkout, match)
            config = replace(Layers(selected).load(), paths=selected)
        else:
            config = config_from_data(root, tomllib.loads(path.read_text(encoding="utf-8")))
        config = replace(config, paths=replace(config.paths, config=path))
        if provenance == "embedded":
            config = _scope_member_guidance(config)
        return MemberContext(member, root, trunk, provenance, config)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ValueError(f"{member.repository}: {exc}") from exc


def _is_workflow_path(root: Path, directory: Path | None, path: str | Path) -> bool:
    if directory is None:
        return False
    candidate = root / path
    return candidate.is_relative_to(directory) or candidate.resolve().is_relative_to(directory)


def _scope_member_guidance(config: ProjectConfig) -> ProjectConfig:
    """Keep an embedded member's workflow records out of workspace review guidance."""
    root = config.paths.root

    def included(path: str, key: str) -> bool:
        selected = validate_source_containment(root, path, key)
        return not _is_workflow_path(root, root / "changes", selected)

    def documents(groups: dict[str, tuple[str, ...]], prefix: str = "") -> dict[str, tuple[str, ...]]:
        return {
            key: scoped
            for key, paths in groups.items()
            if (scoped := tuple(path for path in paths if included(path, f"{prefix}canonical_docs.{key}.paths")))
        }

    def checklist(settings: TestReviewSettings | None, prefix: str = "") -> TestReviewSettings | None:
        if settings is not None and not included(settings.checklist_path, f"{prefix}test_review.checklist_path"):
            return None
        return settings

    return replace(
        config,
        documentation={p: rule for p, rule in config.documentation.items() if included(p, "documentation")},
        canonical_docs=documents(config.canonical_docs),
        test_review=checklist(config.test_review),
        components={
            name: replace(
                component,
                documentation={
                    p: rule
                    for p, rule in component.documentation.items()
                    if included(p, f"components.{name}.documentation")
                },
                canonical_docs=documents(component.canonical_docs, f"components.{name}."),
                test_review=checklist(component.test_review, f"components.{name}."),
            )
            for name, component in config.components.items()
        },
    )


def implementation_review_config(config: ProjectConfig, override: str | None) -> ProjectConfig:
    """Resolve one review policy without changing owner or reference settings."""
    from agent_flow.config import _validate_review
    from agent_flow.models import ValidationMessage

    assert config.workspace
    configured = {
        member.member.name: member.config
        for member in config.workspace.members
        if member.member.role == "changed" and member.config is not None
    }
    if not configured:
        return config
    selected = next(iter(configured.values()))
    provider = override or selected.review.provider
    names = ", ".join(configured)
    if not override and any(item.review.provider != provider for item in configured.values()):
        raise ValueError(f"Conflicting workspace review providers for {names}. Select one with --agent.")
    if provider not in {"claude", "codex"}:
        raise ValueError(f"unknown review agent: {provider!r}")
    for name, item in configured.items():
        adapter = getattr(item.adapters, provider)
        expected = getattr(selected.adapters, provider)
        if (adapter.command, adapter.args, getattr(item.review, provider)) != (
            expected.command,
            expected.args,
            getattr(selected.review, provider),
        ):
            raise ValueError(
                f"Conflicting workspace review settings for {provider} in {names}. Align command, arguments, model and effort."
            )
        errors: list[ValidationMessage] = []
        _validate_review(item, provider, errors)
        if errors:
            raise ValueError(f"{name}: {errors[0].message}")
    return replace(config, review=selected.review, adapters=selected.adapters)


def validate_member_authorities(context: WorkspaceContext, *, alignment: bool = False) -> None:
    """Require configured member authorities; alignment instead inventories a missing root document."""
    for member in context.members:
        if member.config is None:
            continue
        optional = (
            {member.config.paths.root / path for paths in member.config.canonical_docs.values() for path in paths}
            if alignment and not member.config.components
            else set()
        )
        for path in authority_paths(member.config):
            if not path.is_file() and path not in optional:
                raise ValueError(f"{member.member.repository}: configured document is missing: {path}")
        validation = validate_test_review(member.config)
        if not validation.ok:
            raise ValueError(f"{member.member.repository}: {validation.to_dict()}")


def template_members(context: WorkspaceContext) -> list[dict[str, Any]]:
    return [
        {
            **member.row(),
            "instructions": member.instructions(),
            "components": member.config.components if member.config else {},
            "documents": [str(path) for path in authority_paths(member.config)] if member.config else [],
            "missing_documents": [str(path) for path in authority_paths(member.config) if not path.is_file()]
            if member.config
            else [],
            "checklists": checklists(member.config) if member.config else {},
        }
        for member in context.members
    ]
