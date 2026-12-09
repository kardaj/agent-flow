---
id: 0005-stop-materializing-default-templates
sequence: 5
slug: stop-materializing-default-templates
status: todo
created_at: 2026-07-02T20:05:00+02:00
started_at:
finished_at:
branch: change/0005-stop-materializing-default-templates
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - tests
---
# Change Brief

## Request
Stop copying default agent-flow templates into external target repositories during sync. Repositories that install or initialize agent-flow should see generated prompts and workflow machinery, but not a full copy of package-owned default templates unless they have intentionally customized templates.

## Current Behavior
`agent-flow sync` refreshes `.agent-flow/` and repopulates `.agent-flow/templates` by copying package resources from `agent_flow/assets/templates`.

Rendered prompts under `prompts/agent-flow-*.md` are generated from `.agent-flow/templates`, so target repositories such as `../openapi-tools-mcp` receive visible template files even when they never customized prompt or brief templates.

The current config guidance also tells agents that `.agent-flow/templates` are copied from package assets unless intentionally customized. Several generated prompts tell agents to read `.agent-flow/templates` as local guidance.

This makes package-owned implementation details visible in target repositories, increases generated file surface area, and conflicts with the desired model where external repositories only see rendered prompts by default.

## Desired Behavior
Default templates remain inside the `agent_flow` package, under `agent_flow/assets/templates`, and continue to be packaged for wheel, sdist, embedded CLI, and offline sync behavior.

`agent-flow sync` should no longer materialize package-default templates into `.agent-flow/templates` for target repositories. A freshly initialized or synced external repository should not contain `.agent-flow/templates` solely because default templates exist in the package.

Rendered prompts should continue to be produced under the configured rendered prompts directory, usually `prompts/`. The rendering path should use package templates by default, with project-local overrides layered in only when a project has intentionally supplied them.

If a repository already has `.agent-flow/templates` from an older sync and those files match package defaults or were generated only as default copies, sync should remove them. Sync should not delete intentional project-specific overrides without a clear rule that distinguishes defaults from overrides.

Agents and humans should not need copied default templates to understand configuration or prompt source behavior. The CLI should expose the needed machine-readable information from the package templates or template registry, such as available templates, rendered prompt destinations, package-default source identifiers, and whether a project-local override is active.

## Context
The repository design already distinguishes package assets from generated target-project state:

- Package defaults live in `agent_flow/assets/templates`.
- `.agent-flow/` is regenerable workflow machinery for the target repository.
- `prompts/agent-flow-*.md` are the visible generated prompt surface.
- `agent-flow.config` is the durable committed contract.

This change should preserve installed and embedded operation. An external repo must be able to run `.agent-flow/cli.sh sync` offline using the embedded artifact and package-contained defaults without requiring source-tree-relative template files.

## Edge Cases
Existing projects may contain `.agent-flow/templates` created by previous versions. Sync should remove default-copy template files and remove empty template directories when practical.

Existing projects may contain intentional overrides under `.agent-flow/templates`. The implementation needs a conservative migration rule so user-authored overrides are not silently destroyed.

Projects may configure a non-default rendered prompts directory. The no-default-template-copy behavior should not affect rendered prompt output paths.

Embedded `<project-root>/.agent-flow/agent-flow.pyz` must still include enough package resources to render prompts after `.agent-flow/templates` has been removed.

CLI guidance and generated prompts that currently instruct agents to read `.agent-flow/templates` must be updated to reference the new CLI-provided source information or rendered prompts instead.

## Behavioral Test Scenarios
1. In a freshly initialized temporary project, `.agent-flow/templates` is not created solely from package defaults, while rendered prompt files such as `<project-root>/prompts/agent-flow-implement.md` still exist.

2. In a synced temporary project with an existing `.agent-flow/templates` tree containing files that match package defaults from a prior sync, sync removes those default-copy templates and keeps rendering prompts successfully.

3. In a synced temporary project with an intentional template override, sync preserves or explicitly recognizes the override and renders using the override according to the chosen override contract.

4. Running the embedded `.agent-flow/cli.sh sync` in a temporary project works without network access or a global `agent-flow` install and renders prompts from package-contained defaults without `.agent-flow/templates`.

5. The machine-readable CLI exposes template or prompt-source information sufficient for agents to inspect available templates, rendered prompt destinations, and active override status without reading copied default files.

6. `agent config help`, configure/init prompts, and generated workflow guidance no longer instruct agents to read `.agent-flow/templates` as the default source of local guidance.

7. Package tests verify that default templates remain included in package and embedded artifact behavior, not as target-repository generated files.

## Non-Goals
Do not move default templates outside the `agent_flow` package.

Do not remove rendered prompt files from target repositories.

Do not require network access, editable installs, or a source checkout for sync or prompt rendering.

Do not build a broad interactive template editor.

Do not make `.agent-flow/templates` the durable source of truth for default behavior.

## Open Questions
None.

## Accepted Assumptions / Risks
Accepted: external target repositories should stop receiving copied default templates and should normally see only rendered prompts plus required embedded workflow files.

Accepted: default templates can and should stay inside the package for installed, embedded, and offline operation.

Accepted: the CLI can provide the template/source information agents need, replacing the current practice of reading copied default templates in the target repo.

Risk: distinguishing generated default copies from intentional overrides may require a manifest, hash comparison against package defaults, or another conservative migration mechanism. The implementation should prefer preserving ambiguous user-authored files over deleting them silently.

Risk: prompt rendering currently uses `FileSystemLoader` against `.agent-flow/templates`; changing this to package defaults plus optional overrides may touch shared rendering behavior and embedded packaging.

## High-Level Implementation Notes
Likely changes include replacing the unconditional `_copy_default_templates` sync step with package-resource-backed prompt and brief template loading.

Rendering should probably use a Jinja loader that checks project-local overrides first, then falls back to package defaults. If `.agent-flow/templates` remains as the override directory, it should be absent by default and created only when a user or command intentionally adds overrides.

Add or extend a machine-readable agent CLI command for template/source introspection. Possible shapes include `agent template list`, `agent templates`, or `agent render sources`; the exact name is an implementation detail, but it should be usable from prompts and tests without prose parsing.

Update `agent_flow/config.py` help output and packaged prompt templates under `agent_flow/assets/templates/prompts` so agents no longer treat `.agent-flow/templates` as default local guidance.

Update tests that currently assert copied default templates exist. Add migration tests for old default template copies and override preservation.

Keep package templates and rendered prompts synchronized for this repository itself, but do not rely on target repositories carrying default template copies.

## Acceptance Criteria
Fresh init and sync do not create `.agent-flow/templates` for package-default templates.

Rendered prompt generation still works from package-contained defaults in normal and embedded CLI modes.

Sync removes old generated default template copies while preserving intentional overrides under a documented conservative rule.

The CLI exposes machine-readable template/source information sufficient for agents to understand prompt rendering inputs without copied default templates.

Generated guidance and config help no longer direct agents to read `.agent-flow/templates` as a default copied asset location.

Focused tests cover fresh init, sync migration, override behavior, embedded/offline rendering, CLI template/source introspection, and guidance updates.

## Review Checklist
Confirm package resources remain the source of installed defaults and are included in wheel, sdist, and embedded CLI behavior.

Confirm sync does not delete ambiguous user-authored overrides.

Confirm external target repositories only see rendered prompts by default.

Confirm agent-facing guidance has a replacement for `.agent-flow/templates` inspection.

Confirm tests exercise the behavior through temporary target projects rather than only direct helper calls.
