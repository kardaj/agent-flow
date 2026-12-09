---
id: 0010-idempotent-sync-github-remote
sequence: 10
slug: idempotent-sync-github-remote
status: done
created_at: 2026-07-03T17:47:15+02:00
started_at: 2026-07-03T18:11:43+02:00
finished_at: 2026-07-07T09:25:34+02:00
branch: change/0010-idempotent-sync-github-remote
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

Make `agent-flow sync` idempotent for the embedded local CLI/package. If the GitHub-backed agent-flow source has not changed, running sync again should not rewrite `<project-root>/.agent-flow/agent-flow.pyz` or otherwise dirty the target repository. The implementation may use commit-oriented metadata where practical, but it must also notice local package source changes even when the package version is unchanged.

## Desired Behavior

`agent-flow sync` should become a true no-op when the effective generated workflow installation is already current. This matters because `<project-root>/.agent-flow/agent-flow.pyz` is a committed package artifact in target repositories; rewriting it when upstream code did not change creates noisy diffs and makes users distrust sync. The practical outcome is that running `agent-flow sync` twice from the same agent-flow source leaves the target project byte-for-byte unchanged on the second run.

The freshness decision for the embedded CLI/package should be metadata-driven where possible. The embedded artifact should carry enough package identity to decide whether the already-installed artifact represents the same GitHub-backed agent-flow source as the management CLI running sync. A GitHub commit identity is the preferred stable signal when it is available from the package/source checkout or build metadata, because the user's model of "remote changed" is "the agent-flow GitHub repository changed."

Commit metadata must not be the only freshness signal when it would hide real local changes. If local package code, packaged templates, or embedded runtime dependencies used to build `<project-root>/.agent-flow/agent-flow.pyz` have changed while the version and GitHub commit are unchanged or unavailable, sync should update the embedded artifact. Existing source-hash behavior is a reasonable fallback or supplement, provided it includes every input bundled into the artifact and remains deterministic across repeated no-op syncs.

The idempotency contract applies to the whole managed sync output, not only the zipapp. A no-op sync should not rewrite `<project-root>/.agent-flow/agent-flow.pyz`, `<project-root>/.agent-flow/cli.sh`, rendered prompts, `agent-flow.config`, Python `[tool.agent-flow]` metadata, `.gitignore`, or the managed `AGENTS.md` block when their effective content is unchanged. Sync should still update any managed file whose effective content has changed because the package source, templates, config defaults, project config, flavor, local template overrides, or target repository files changed.

## Critical Contact Surfaces

### Public API

- `agent-flow sync`
  - purpose: refresh project-local embedded workflow assets while avoiding writes when the installed result is already current.
  - inputs: current working directory project root discovery; existing `agent-flow.config`; existing `<project-root>/.agent-flow/agent-flow.pyz` and any embedded package metadata; package/source identity from the management CLI; existing generated prompts, `<project-root>/.agent-flow/cli.sh`, `pyproject.toml`, `.gitignore`, and `AGENTS.md`.
  - outputs: exit code remains `0` on successful sync; success text may continue to name the project, local CLI, and embedded artifact, but must not require callers to parse stdout to determine correctness; if output is changed, it should distinguish updated files from an already-current no-op without changing command arguments.
  - errors: existing validation and zipapp build errors remain; if metadata cannot be read from an existing artifact, sync may fall back to deterministic content/source comparison rather than failing solely for missing metadata.
  - compatibility: command name, arguments, project discovery, embedded CLI path `<project-root>/.agent-flow/cli.sh`, and artifact path `<project-root>/.agent-flow/agent-flow.pyz` remain unchanged.
  - side effects: writes only files whose effective content or package identity needs to change; a repeated sync from the same effective source should leave the target project byte-for-byte unchanged.

### Packaging

- `<project-root>/.agent-flow/agent-flow.pyz`
  - dependencies: no new required runtime dependency unless needed to read/write lightweight artifact metadata; prefer standard-library zip/zipapp facilities if sufficient.
  - entrypoints/scripts: still executes `agent_flow.cli.embedded_main` through the existing `<project-root>/.agent-flow/cli.sh` wrapper.
  - generated assets: artifact should include package identity metadata that can be read during future syncs, ideally including `agent_flow.__version__`, an embedded input hash covering agent-flow source files, package templates, and bundled runtime dependency content or immutable dependency identities, plus a GitHub commit identity when available.
  - compatibility constraints: existing artifacts without metadata must remain syncable; sync should treat them as comparable by fallback hash/content behavior or update them once to add metadata.
  - release/backward-compatibility expectations: first sync after this change may rewrite older artifacts to add metadata; subsequent syncs from the same effective source must not rewrite them.

- embedded package identity metadata
  - dependencies: source identity may be derived from Git metadata in a source checkout, installed package direct-url metadata, build-time metadata, or another deterministic package-local mechanism; bundled runtime dependency identity may use content hashes, installed distribution names/versions plus file hashes, or another immutable input digest; network access to GitHub should not be required for ordinary no-op sync.
  - compatibility constraints: GitHub commit identity is preferred but optional when unavailable; embedded input hash remains authoritative enough to detect local agent-flow code, template, or bundled dependency changes.
  - generated assets: metadata must be embedded in or adjacent to the zipapp in a way sync can read before deciding to rebuild/copy.
  - side effects: metadata should prevent timestamp-only or zip-order-only differences from dirtying `<project-root>/.agent-flow/agent-flow.pyz`.

### Configuration

- existing sync-managed configuration outputs
  - contract: `agent-flow.config` sparse writing, default migration, local template override preservation, Python `[tool.agent-flow]` metadata, `.gitignore`, and managed `AGENTS.md` semantics stay the same except that writers should avoid touching files whose target text/data is unchanged.
  - migration behavior: older projects may receive one metadata-adding artifact update, but config format and user-authored config values must not change solely to support idempotency.
  - compatibility: no new required user configuration key; any optional internal metadata path should be generated/managed by sync.

### Observability

- sync result reporting
  - logs/stdout: successful command output may report whether files were updated or already current; if this is added, keep wording human-readable and do not make it a machine-readable API.
  - status/progress fields: no new `agent status` field is required.
  - metrics/alerts: none.
  - cardinality-sensitive labels: none.

### Tests

- no-op sync idempotency tests
  - contract: use the CLI throwaway-project and idempotency patterns from `docs/testing.md`.
  - behavior: after an initial sync, a second sync from the same effective source leaves managed outputs byte-for-byte unchanged, including `<project-root>/.agent-flow/agent-flow.pyz`, `<project-root>/.agent-flow/cli.sh`, rendered prompts, `agent-flow.config`, `pyproject.toml`, `.gitignore`, and `AGENTS.md`.
  - material negative cases: repeated sync must not rewrite the zipapp because of timestamps, cache paths, zip file ordering, or copy metadata.

- package-change detection tests
  - contract: use the outside-world fake boundary guidance from `docs/testing.md` for package identity and artifact-building inputs.
  - behavior: when the effective embedded input hash changes for agent-flow source, packaged templates, or bundled runtime dependencies, sync updates `<project-root>/.agent-flow/agent-flow.pyz` even if `agent_flow.__version__` is unchanged.
  - material negative cases: package version equality alone must not suppress an artifact update.

- bundled dependency freshness tests
  - contract: simulate dependency input changes through a compact fake or helper seam, not by installing alternate real dependency versions.
  - behavior: a simulated bundled runtime dependency content or immutable identity change causes sync to update `<project-root>/.agent-flow/agent-flow.pyz` even when agent-flow version, GitHub commit identity, and agent-flow source/template inputs are unchanged.
  - material negative cases: dependency changes must not be hidden by a stable GitHub commit identity for agent-flow itself.

- legacy artifact metadata tests
  - contract: use synthetic throwaway project artifacts as described in `docs/testing.md`.
  - behavior: an existing artifact without the new metadata can still be synced; sync either compares by fallback content/hash or rewrites once to add metadata.
  - material negative cases: missing or unreadable metadata should not produce a partial `.agent-flow/` install.

## Context

`agent-flow sync` is the management command that refreshes embedded workflow assets for a target repository. Earlier work intentionally made `<project-root>/.agent-flow/cli.sh` and `<project-root>/.agent-flow/agent-flow.pyz` committed-style project-local assets so humans and agents can use `<project-root>/.agent-flow/cli.sh` without depending on a global install, network access, or a package index.

The current implementation builds or copies an embedded artifact, resets `.agent-flow/`, recreates directories, installs the artifact, writes the local wrapper, renders prompts, updates Python metadata, and updates the managed `AGENTS.md` block. Some of those writes may be content-stable, but the zipapp and directory reset path can still produce a dirty working tree after a no-op sync.

The user wants "remote" to mean the agent-flow GitHub repository. They also confirmed that if local package code changes while the package version does not, sync should still update the embedded package. That means a GitHub commit can be a preferred identity signal, but the final contract cannot rely on version or commit alone.

`docs/testing.md` is the canonical testing guide for this repository. The tests contract above names only behavior-specific expectations; default CLI fixture patterns, outside-world fake boundaries, idempotency assertions, and command tooling come from that document.

## Edge Cases

- First sync after this change may update existing embedded artifacts that do not yet carry freshness metadata.
- If the management CLI is running from an embedded artifact, sync should preserve the existing protection against overwriting the running artifact in place.
- If GitHub commit metadata is unavailable because the package came from a wheel, sdist, editable checkout without Git metadata, or another local source, sync should fall back to deterministic package source/template identity rather than requiring network access.
- If local files outside the managed sync surface changed, sync should not mask or revert them.
- If local template overrides exist, sync should continue preserving intentional overrides and should update rendered prompts only when the rendered output changes.
- If generated files have the same content but different existing timestamps, sync should not rewrite them solely to normalize timestamps.
- If an existing artifact is corrupt or unreadable, sync should fail clearly or replace it through the existing safe sync path; it must not leave a partial embedded installation.

## Behavioral Test Scenarios

- Running `agent-flow sync` twice in a throwaway initialized Python project leaves the target project byte-for-byte unchanged on the second run.
- The second sync does not change `<project-root>/.agent-flow/agent-flow.pyz` when the embedded input hash and available GitHub commit identity match the installed artifact.
- The second sync does not rewrite `<project-root>/.agent-flow/cli.sh`, rendered prompts, `agent-flow.config`, `[tool.agent-flow]` metadata in `pyproject.toml`, `.gitignore`, or the managed `AGENTS.md` block when their content is already correct.
- Changing package source/template identity or bundled runtime dependency identity causes a later sync to update `<project-root>/.agent-flow/agent-flow.pyz` even when `agent_flow.__version__` is unchanged.
- An existing artifact without new metadata remains syncable and does not crash sync.
- A project with intentional local template overrides still preserves those overrides and only rewrites rendered prompts when their effective rendered content changes.
- Non-Python flavors still sync the embedded CLI without writing Python project metadata, and repeated sync is still a no-op for unchanged outputs.

## Non-Goals

- Do not add a new user-facing sync command or change the canonical `<project-root>/.agent-flow/cli.sh` / `<project-root>/.agent-flow/agent-flow.pyz` paths.
- Do not require network access to GitHub for ordinary sync idempotency.
- Do not make package version equality the only freshness check.
- Do not change the durable config model or require users to add config keys for idempotency.
- Do not stop sync from updating managed outputs when package source, templates, config defaults, project config, flavor, overrides, or target file content actually changed.
- Do not solve unrelated dirty working tree state outside the managed sync surface.

## Open Questions

None.

## Accepted Assumptions / Risks

- Accepted: GitHub commit metadata is preferred when available, because the user defines "remote" as the GitHub repository.
- Accepted: embedded input hashing remains necessary because local package, template, and bundled runtime dependency changes must update the artifact even when version and commit metadata do not change.
- Accepted: preserving byte-for-byte working tree state is more important than preserving existing timestamp-normalization behavior.
- Accepted: sync stdout is secondary to file idempotency; it may be improved to report no-op/update status, but tests should primarily assert file behavior.
- Risk: deterministic zipapp generation can be sensitive to file ordering, timestamps, permissions, and cache paths; implementation should avoid relying on raw rebuild bytes when metadata/content comparison can skip rebuilding or copying.
- Risk: build/install environments may not expose GitHub commit metadata consistently, so fallback source hashing must remain reliable.
- Risk: old artifacts may need one rewrite to add metadata; that is acceptable if subsequent syncs are stable.

## High-Level Implementation Notes

- Introduce a small package identity helper near the embedded artifact build/install code that returns version, embedded input hash for agent-flow source/templates/bundled dependencies, and best-effort GitHub commit identity.
- Embed identity metadata into the zipapp or an adjacent managed metadata file before deciding future no-op behavior.
- Prefer write-if-changed helpers for text/binary managed files so sync can preserve existing files when target content is identical.
- Avoid resetting all of `.agent-flow/` before deciding whether managed artifacts and directories need changes; preserve the current behavior for removing stale generated files and default template copies where that behavior is intentional.
- Keep existing config preservation, local template override handling, prompt rendering, pyproject metadata, `.gitignore`, and `AGENTS.md` contracts intact.
- Add focused tests before changing implementation so the no-op dirty-working-tree failure is visible.
- Follow `docs/testing.md` for CLI fixture shape, fake boundaries, idempotency assertions, and Python tooling.

## Acceptance Criteria

- A second `agent-flow sync` from the same effective agent-flow source leaves managed outputs byte-for-byte unchanged.
- `<project-root>/.agent-flow/agent-flow.pyz` is not rewritten on no-op sync.
- `<project-root>/.agent-flow/cli.sh`, rendered prompts, `agent-flow.config`, `pyproject.toml`, `.gitignore`, and managed `AGENTS.md` are not rewritten on no-op sync when their effective content is unchanged.
- Sync updates `<project-root>/.agent-flow/agent-flow.pyz` when package source/templates or bundled runtime dependency inputs change even if `agent_flow.__version__` is unchanged.
- GitHub commit identity is used as package freshness metadata when available, without making network access mandatory for no-op sync.
- Existing artifacts without the new metadata remain compatible.
- Existing sync behavior for config preservation, default migration, template override preservation, Python metadata, and non-Python flavor handling remains intact.
- Focused tests cover no-op sync, package-change detection with unchanged version, bundled runtime dependency freshness, and legacy artifact metadata handling.
- Required formatting and linting pass.

## Review Checklist

- The implementation contract prevents noisy committed artifact diffs on repeated sync.
- The package freshness rule does not rely on version, GitHub commit, or agent-flow source alone.
- GitHub commit metadata is useful when available but does not create a network dependency.
- Existing embedded CLI offline behavior remains intact.
- Write-if-changed behavior covers all managed sync outputs, not just the zipapp.
- Tests exercise target projects through the same CLI/sync paths users run.
