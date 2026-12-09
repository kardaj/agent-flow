---
id: 0019-agent-flow-local-only-stealth-installation
sequence: 19
slug: agent-flow-local-only-stealth-installation
status: done
created_at: 2026-07-31T09:47:30+02:00
started_at: 2026-07-31T10:05:55+02:00
finished_at: 2026-07-31T12:01:06+02:00
branch: change/0019-agent-flow-local-only-stealth-installation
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

Add an opt-in local-only installation mode for agent-flow. A developer should be able to retain the embedded CLI, prompts, configuration, briefs, workbooks, gates, and generated Codex instructions in one clone without adding any of those artifacts or any agent-flow integration edits to the repository's tracked content.

## Desired Behavior

`agent-flow init --local` should install a complete working agent-flow workflow whose files are clone-local and effectively ignored through Git's per-clone exclude file. Existing shared installation remains the default, so current users and downstream repositories do not change behavior unless they explicitly choose local mode.

Local synchronization should refresh the embedded installation, rendered prompts, normalized local configuration, and generated `<project-root>/AGENTS.override.md` while preserving intentional template overrides and local workflow state. It must never edit tracked `AGENTS.md`, `.gitignore`, `pyproject.toml`, or another tracked project file. This matters because the local installation is an individual developer tool rather than repository integration: agent-flow capabilities remain available without producing content that teammates, CI, or hosted Codex must commit or consume.

The tracked `AGENTS.md`, when present, remains the canonical source of repository instructions. Because Codex selects `<project-root>/AGENTS.override.md` instead of `AGENTS.md` when both exist in one directory, agent-flow should generate the complete ignored override from the source instructions, optional future local inputs, and the current managed workflow block. When the source does not exist, it is treated as empty and the override contains the generated agent-flow block without a placeholder source section.

Users remain responsible for running sync before launching Codex. Existing configure, clarify, start, and implement launch behavior should not automatically synchronize, reject a stale installation, or otherwise change. Status and doctor diagnostics should make local-installation freshness and safety visible without becoming launch guards.

Local mode should support a safe lifecycle: initialization owns clone-local exclude entries, synchronization verifies generated outputs without mutating tracked state, configuration guidance can explain how to select local mode, and uninstall removes regenerable local installation assets while preserving local workflow data and intentional template overrides by default.

## Critical Contact Surfaces

### public_api

- `agent-flow init --local`
  - purpose: initialize an opt-in local-only installation in the current Git worktree.
  - inputs:
    - `--local: flag` selects local installation mode.
    - existing `--name`, `--flavor`, and agent-launch options retain their current meanings.
    - `--no-agents-md` is incompatible with `--local` because the complete generated override is required for local Codex instructions.
  - outputs:
    - ignored local configuration and embedded CLI.
    - rendered prompts and workflow directories.
    - generated `<project-root>/AGENTS.override.md`.
    - agent-flow-owned entries in the worktree's Git exclude file.
    - a success message only after local safety verification passes.
  - errors:
    - current directory is not in a usable Git worktree.
    - a generated target is tracked or cannot be made effectively ignored.
    - configuration paths are unsafe, source and output instruction paths are equal, or the instruction source cannot be read when it exists.
    - synchronization would change tracked or index state.
  - compatibility: ordinary `agent-flow init` remains shared mode with its existing tracked-integration behavior and existing options.
  - side effects: writes only clone-local ignored outputs and the worktree's Git exclude file; does not modify tracked files or Git index entries.

- `agent-flow sync` and `.agent-flow/cli.sh sync`
  - purpose: perform the complete mode-aware synchronization using the installed agent-flow version.
  - inputs:
    - persisted `installation.mode`.
    - current configuration, package templates, intentional local template overrides, instruction source, and Git state.
  - outputs:
    - refreshed embedded artifact and wrapper.
    - normalized local configuration when needed.
    - regenerated prompts.
    - a fresh generated instruction override in local mode.
    - refreshed local verification metadata used by status and doctor.
  - errors:
    - any local generated target is tracked or not effectively ignored.
    - embedded artifact construction, prompt rendering, instruction composition, atomic writing, or Git verification fails.
    - pre-sync and post-sync tracked/index state differ.
  - compatibility: shared mode retains current `.gitignore`, `pyproject.toml`, and managed-instruction integration; local mode suppresses all such tracked-file integration writes.
  - side effects: local mode reconciles agent-flow-owned Git exclude entries and writes only ignored local outputs; write-if-changed behavior preserves timestamps for unchanged managed files.

- `agent-flow configure` and `.agent-flow/cli.sh configure`
  - purpose: retain the current configuration-assistant launch while allowing the generated configure prompt to explain and select local mode.
  - inputs:
    - existing configuration and the user's requested installation-mode change.
  - outputs:
    - current agent-assisted configuration session behavior.
    - guidance that switching an already tracked installation requires a separate manual cleanup commit before local sync can succeed.
  - errors: existing configuration and adapter-launch failures remain unchanged.
  - compatibility: configure does not migrate Git tracking state, run sync automatically, or change current launch timing.
  - side effects: no new direct side effects; configuration edits remain owned by the configuration workflow and are validated through the existing intended-config flow.

- `agent-flow uninstall`
  - purpose: uninstall an installation recorded as local mode without touching tracked project content.
  - inputs:
    - current local configuration.
    - optional explicit data-purge behavior, if implemented, must require a separate user-confirmed flag.
  - outputs:
    - removal of regenerable embedded assets, rendered prompts, generated override, local verification metadata, local configuration, and agent-flow-owned Git exclude entries.
    - preservation by default of `changes/` workflow history and intentional `.agent-flow/templates/` overrides.
  - errors:
    - installation is not recorded as local mode.
    - a removal target is tracked, ownership is ambiguous, or tracked/index state would change.
  - compatibility: no shared-installation uninstall behavior is introduced by this change.
  - side effects: removes only known local-mode generated outputs and owned exclude entries; never runs `git rm`, changes the index, or deletes preserved data by default.

- `.agent-flow/cli.sh agent status`
  - purpose: extend the existing machine-readable status without removing current project, path, brief, current-change, or gate fields.
  - inputs: current config, generated outputs, Git tracking/ignore state, working-tree state, and last-sync verification metadata.
  - outputs:
    - `installation_mode: "shared" | "local"`.
    - `agents_override: AgentsOverrideStatus`.
      - `source: string`.
      - `output: string`.
      - `source_exists: bool`.
      - `fresh: bool`.
      - `ignored: bool`.
      - `tracked: bool`.
    - `repository_clean: bool`, derived from Git's current status including untracked non-ignored files.
    - `last_sync_tracked_state_unchanged: bool?`, null when no local sync verification record exists.
    - `pyproject_integration: bool`.
    - `gitignore_management: bool`.
  - errors: status remains read-only and represents failed or unavailable checks as explicit false/null diagnostic values rather than mutating the installation.
  - compatibility: existing status fields remain available; shared installations receive mode-appropriate values.
  - side effects: none.

- `.agent-flow/cli.sh agent doctor`
  - purpose: extend existing setup diagnostics for local-mode composition, freshness, ignore, tracking, embedded CLI, and tracked-state guarantees.
  - inputs: current config, instruction source and output, required prompts, embedded CLI, Git exclude/tracking state, and last-sync verification metadata.
  - outputs:
    - existing validation result shape with precise errors and warnings for invalid path relationships, stale override content, missing outputs, tracked or non-ignored generated artifacts, unusable embedded CLI, or missing/failed last-sync safety verification.
    - a missing instruction source is a valid empty-source condition, not an error.
  - errors: Git or embedded-CLI checks that cannot establish the local safety contract make doctor unsuccessful with actionable remediation.
  - compatibility: shared-mode diagnostics retain their current meaning and gain no local-only failure requirements.
  - side effects: none.

### configuration

- `[installation]`
  - `mode: "shared" | "local" default "shared"`.
  - ownership: persisted in root `agent-flow.config`; configuration absence preserves current shared-installation behavior.

- `[instructions]`
  - `update_agents_md: bool default true`.
  - `agents_md_mode: "managed_block" | "generated_override" default "managed_block"`.
  - `agents_md_source_path: string default "AGENTS.md"`.
  - `agents_md_path: string default "AGENTS.md"`; local init sets `"AGENTS.override.md"`.
  - `implementation_prompt_path: string default "prompts/agent-flow-implement.md"`.
  - local-mode contract: `agents_md_mode = "generated_override"`, source and output must differ, and `update_agents_md = true`.
  - migration: absence of the new mode and source fields preserves the existing in-place managed-block behavior.

- `[integration]`
  - `update_pyproject: bool default true`; local init sets `false`.
  - `manage_gitignore: bool default true`; local init sets `false`.
  - `require_generated_files_ignored: bool default false`; local init sets `true`.
  - consumers: init, sync, status, doctor, and uninstall use these settings independently of `[git].enabled`.
  - compatibility: `[git].enabled` continues to control workflow branch mutation only.

- local-mode initialized values
  - `[installation].mode = "local"`.
  - `[instructions].update_agents_md = true`.
  - `[instructions].agents_md_mode = "generated_override"`.
  - `[instructions].agents_md_source_path = "AGENTS.md"`.
  - `[instructions].agents_md_path = "AGENTS.override.md"`.
  - `[integration].update_pyproject = false`.
  - `[integration].manage_gitignore = false`.
  - `[integration].require_generated_files_ignored = true`.
  - `[git].enabled = false`.

- worktree Git exclude ownership
  - location: resolve the active worktree's exclude path through Git rather than assuming `.git` is a directory.
  - default owned patterns:
    - `/.agent-flow/`.
    - `/agent-flow.config`.
    - `/prompts/agent-flow-*.md`.
    - `/changes/`.
    - `/AGENTS.override.md`.
  - behavior: manage an identifiable agent-flow-owned section, preserve unrelated and pre-existing exclude content, use Git `check-ignore` semantics for effective-ignore verification, and account for configured non-default output paths.
  - uninstall: remove only entries owned by agent-flow; do not remove an equivalent user-owned pattern outside the managed section.

- generated instruction composition
  - source: configured `agents_md_source_path`; missing means empty.
  - transformation: remove one well-formed legacy agent-flow managed block from source content before composition.
  - order:
    - cleaned source content.
    - configured local fragments when that future feature is enabled.
    - current generated agent-flow block.
  - output: configured `agents_md_path`, written atomically and only when bytes change.
  - validation: reject identical source/output paths and malformed legacy markers that cannot be removed without risking source-content loss.
  - prompt references: render the managed block from configured prompt paths rather than hard-coded default paths.

### observability

- local synchronization result
  - logs/output: identify local mode and report the embedded CLI, generated override, and verification outcome without printing full repository instructions.
  - failure detail: name each tracked, non-ignored, stale, unsafe, or unavailable target and give remediation appropriate to `.git/info/exclude` or the required manual cleanup commit.
  - verification record: store ignored local metadata sufficient for status and doctor to distinguish a successful unchanged-tracked-state sync from an absent or failed verification.
  - privacy/cardinality: do not emit instruction contents or arbitrary diff bodies; project-relative paths are sufficient.

- repository safety checks
  - tracked state: compare pre-sync and post-sync tracked working-tree and index state strongly enough to detect additional changes even when a path was already dirty before sync.
  - repository cleanliness: report actual current Git cleanliness separately from whether sync preserved the pre-existing tracked state.
  - generated artifact state: obtain tracking and ignore results from Git commands, not exact `.gitignore` text inspection.

### packaging

- local installation assets
  - dependencies: no new Python runtime dependency is required; a usable Git CLI/worktree becomes a local-mode prerequisite.
  - entrypoints/scripts: retain the `agent-flow` management entrypoint and `<project-root>/.agent-flow/cli.sh`; add the `init --local` option and local-only `uninstall` command without adding a host-project script.
  - generated assets: embedded zipapp, wrapper, prompts, normalized config, generated override, verification metadata, and workflow directories remain available but ignored in local mode.
  - compatibility constraints: the embedded artifact must contain all local-mode sync/status/doctor behavior and continue working without agent-flow installed in the downstream project environment.
  - release/backward compatibility: configurations without `[installation]` remain shared; shared install/sync behavior and existing CLI invocations remain compatible.

- template and prompt assets
  - generated prompts: continue rendering the six existing `agent-flow-*.md` prompts from package templates plus intentional overrides.
  - managed instruction block: prompt references come from resolved configuration paths.
  - configure prompt: describe local-mode fields, local safety validation, and the manual tracked-installation transition.
  - local fragments: configuration and composition support are deferred; current output has source content followed directly by the generated block.

### tests

- local init and sync subprocess scenarios
  - behavior under test: initialize and repeatedly synchronize a local installation in a throwaway Git repository while all generated outputs remain ignored/untracked and tracked/index state remains byte-for-byte equivalent to its pre-operation state.
  - fixture/fake boundary: create disposable Git projects and invoke public CLI commands by subprocess from those directories; use the thinnest stateful Git fake for failure classes that are impractical to construct.
  - command or gate expectation: focused and full Python gates run with `uv run --active`; edited Python files receive required Black and Ruff formatting/fixes.
  - material negative cases: tracked generated target, ineffective ignore rule, Git unavailable, dirty repository whose tracked diff is preserved, already-dirty tracked path whose content would otherwise be changed, malformed config, failed artifact build, and repeated no-op sync.

- generated instruction override scenarios
  - behavior under test: compose cleaned tracked instructions plus the configured generated block, use configured prompt paths, write atomically only on change, and refresh after source/config/template changes.
  - fixture/fake boundary: real temporary files with package templates or intentional test overrides; no Codex process.
  - command or gate expectation: validate the resulting local config and generated output through the embedded CLI where practical.
  - material negative cases: missing source treated as empty, source/output equality rejected, legacy managed block removed once, malformed markers rejected, stale output detected, and generated override tracked or not ignored.

- status and doctor scenarios
  - behavior under test: report the structured local-mode fields, actual repository cleanliness, last-sync preservation result, override freshness, artifact tracking/ignore state, prompt presence, and embedded CLI usability.
  - fixture/fake boundary: disposable repositories plus a dedicated fake around Git/subprocess checks for unavailable tools and command failures.
  - command or gate expectation: assert machine-readable JSON through `.agent-flow/cli.sh agent status` and `.agent-flow/cli.sh agent doctor`.
  - material negative cases: no verification record, stale source-derived override, missing prompt, tracked artifact, non-ignored artifact, broken embedded wrapper, and pre-existing unrelated repository dirt.

- configuration, compatibility, and launch scenarios
  - behavior under test: old configs default to shared mode; local init writes the specified mode/integration settings; shared sync retains current integration writes; configure prompt can guide a manual switch; launch commands neither sync nor block on staleness.
  - fixture/fake boundary: config files, prompt rendering, and the existing fake agent CLI adapter.
  - command or gate expectation: existing shared-install and launch tests continue to pass alongside focused local-mode tests.
  - material negative cases: `--local --no-agents-md`, local sync with tracked legacy outputs, and local settings that would enable tracked integration writes.

- uninstall scenarios
  - behavior under test: remove regenerable local outputs and owned exclude entries while preserving tracked files, unrelated exclude content, `changes/`, and intentional template overrides.
  - fixture/fake boundary: disposable Git projects with explicit owned, user-owned, generated, and preserved files.
  - command or gate expectation: invoke the management CLI by subprocess and verify post-uninstall Git state and filesystem ownership boundaries.
  - material negative cases: shared installation, tracked removal target, ambiguous ownership, partial missing installation, and explicit data purge absent.

## Context

Agent-flow currently has a management CLI and committed-style embedded CLI. `sync_project` builds and refreshes `.agent-flow/`, writes root `agent-flow.config`, creates workflow directories, renders prompts, ensures `changes/current/` appears literally in `.gitignore`, updates Python `[tool.agent-flow]` metadata, and optionally edits the configured `AGENTS.md`. Current configuration has `instructions.update_agents_md`, `instructions.agents_md_path`, and `git.enabled`, but no installation or independently controlled repository-integration settings.

The existing `agent doctor` checks config and prompt presence and warns when `changes/current/` is absent from `.gitignore`. Existing status reports project/workflow state and quality gates. Both are natural places to expose the stronger local-mode invariants without adding launch-time policy.

Official Codex discovery rules select at most one instruction file per directory, checking `<project-root>/AGENTS.override.md` before `AGENTS.md`, and load instructions once per run. The complete generated override is therefore necessary to keep repository guidance active, while synchronization timing can remain an explicit user responsibility.

The repository's test philosophy already requires CLI install/sync behavior to run against throwaway projects through subprocesses and places Git behind a dedicated outside-world boundary. Local mode extends that boundary from branch operations to ignore, tracking, and cleanliness inspection.

## Edge Cases

- A repository with no `AGENTS.md` produces an override containing only the generated agent-flow block and remains diagnostically healthy.
- A source `AGENTS.md` with a legacy well-formed managed block contributes all non-managed content exactly once; sync does not duplicate the block.
- A tracked `<project-root>/AGENTS.override.md`, config, prompt, workflow directory, or embedded artifact makes local sync fail with cleanup guidance because ignore rules cannot make a tracked file untracked.
- A broader local or global Git exclude rule is sufficient. Verification must not require the literal default entry or any tracked `.gitignore` change.
- Pre-existing tracked, staged, or untracked work does not inherently block local sync. Sync must preserve it and report actual repository cleanliness separately.
- A linked Git worktree may not have a root `.git/` directory; exclude-file discovery must use Git's resolved path.
- Re-running init/sync must not duplicate exclude entries, rewrite unchanged outputs, discard workflow state, or erase intentional templates.
- Changing the instruction source, generated block inputs, configured prompt paths, or local output paths makes freshness false until the user runs sync.
- Existing shared installations remain valid. Selecting local mode while generated outputs are still tracked fails and explains the manual cleanup and backup sequence rather than mutating Git state.
- If Git is absent or reports indeterminate tracking/ignore state, local init/sync/doctor cannot claim the safety contract and must fail precisely.
- Default uninstall remains safe when some generated files are already absent and must not broaden deletion to a directory containing preserved or unowned files.

## Behavioral Test Scenarios

- In a clean disposable Git repository with tracked project files, `agent-flow init --local --no-agent` creates the configured local installation, populates the clone-local exclude section, leaves all generated outputs untracked and effectively ignored, and leaves `git status` clean.
- In a repository with pre-existing tracked and untracked changes, local sync preserves the complete tracked/index state, introduces no visible generated files, reports `repository_clean: false`, and records `last_sync_tracked_state_unchanged: true`.
- Local sync refreshes `<project-root>/.agent-flow/agent-flow.pyz`, `<project-root>/.agent-flow/cli.sh`, all six rendered prompts, normalized config, and `<project-root>/AGENTS.override.md`, preserves workflow history and intentional template overrides, and is a write-level no-op when content is current.
- With tracked `AGENTS.md`, the generated override contains the cleaned source instructions followed by one current managed block. With no source file, the override contains only the managed block.
- A non-default implementation prompt path appears in the generated managed block after sync.
- A tracked or non-ignored generated target causes local init/sync to fail and name the target without editing `.gitignore`, `pyproject.toml`, tracked instructions, or Git index state.
- Shared-mode init/sync continues its current integration behavior when `[installation]` is absent or explicitly `"shared"`.
- Configure prompt guidance can select and validate the local settings and explains why an existing tracked installation still needs a manual cleanup commit.
- Configure, clarify, start, and implement retain current launch behavior when local assets are stale: they do not auto-sync or introduce a freshness refusal.
- Status emits existing workflow data plus the specified installation, override, cleanliness, integration, and last-sync fields. Doctor detects stale/unsafe local state while accepting a missing instruction source.
- Default local uninstall removes regenerable outputs and owned exclude entries, preserves `changes/` and intentional template overrides, and leaves tracked state unchanged.

## Non-Goals

- Do not automatically convert an existing tracked installation, run `git rm`, edit the Git index, or create the one-time cleanup commit.
- Do not add `skip-worktree`, `assume-unchanged`, or another mechanism that conceals tracked changes.
- Do not add agent-flow entries to tracked `.gitignore` or inspect it for exact text in local mode.
- Do not update tracked `AGENTS.md` or create agent-flow metadata in tracked `pyproject.toml` in local mode.
- Do not add automatic sync, stale-install launch refusal, or a combined `agent-flow codex` launcher; users remain responsible for synchronization timing.
- Do not implement `instructions.local_fragment_paths` yet.
- Do not install, manage, ignore, or uninstall a Codex skill as part of local mode; the existing shared-mode `install codex` capability remains unchanged.
- Do not add a new downstream-facing `Project.init` local-mode argument; the supported new installation contract is the management CLI.
- Do not share local briefs, workbooks, prompts, gates, or history with teammates, CI, hosted Codex, or another clone.
- Do not delete local workflow history or intentional template overrides during default uninstall.
- Do not redesign shared installation beyond the configuration compatibility needed to distinguish modes.

## Open Questions

None after clarification.

## Accepted Assumptions / Risks

- Accepted: local mode is opt-in and persisted explicitly; legacy configuration defaults to shared mode.
- Accepted: a missing instruction source is equivalent to empty source content, so no team instructions precede the generated block.
- Accepted: unrelated existing repository dirt may remain; the invariant is that agent-flow introduces no tracked/index change, while `repository_clean` reports actual Git cleanliness.
- Accepted: launch commands keep current behavior and do not enforce synchronization freshness.
- Accepted: configuration guidance may prepare local settings but cannot complete a transition while generated outputs remain tracked.
- Accepted: local uninstall preserves workflow data and intentional overrides unless a separate explicit purge is requested.
- Accepted: the new downstream-facing installation API is CLI-only.
- Risk: clone-local history is intentionally unavailable to collaborators and can be lost with the clone unless copied separately.
- Risk: allowing an empty instruction source means a repository without `AGENTS.md` receives only agent-flow guidance.
- Risk: user-owned synchronization timing can launch Codex with stale generated instructions; status and doctor expose this condition but do not prevent it.
- Risk: editing `.git/info/exclude` is inherently clone/worktree-specific and requires ownership markers plus Git-based resolution to uninstall safely.
- Risk: transition from tracked installation requires users to back up local workflow data and coordinate a cleanup commit before local init can satisfy its invariants.

## High-Level Implementation Notes

- Extend the config model, sparse persistence, validation, config help, and generated configuration prompts with installation, instruction-mode, and repository-integration fields. Keep legacy defaults behaviorally identical.
- Expand the Git outside-world interface with worktree exclude-path discovery, effective-ignore checks, tracked-file checks, repository cleanliness, and strong pre/post tracked/index snapshots. Use a stateful fake for failures and unusual Git layouts.
- Refactor sync into mode-aware integration steps so embedded refresh, prompt rendering, instruction output, pyproject integration, and ignore management are independently controlled instead of coupled to `git.enabled`.
- Preflight local targets before writes wherever possible. Reconcile an owned exclude section, then verify every resolved generated output with Git after synchronization.
- Reuse existing managed-block removal logic for source cleanup, but separate in-place block management from complete override composition. Use write-if-changed and same-directory atomic replacement for the generated override.
- Preserve `.agent-flow/templates/` through refresh and preserve all workflow directories. Keep the verification record under an ignored managed location.
- Update package prompt templates and their rendered project copies together where the CLI contract requires new configuration guidance or configured path references.
- Implement uninstall as an ownership-aware removal plan rather than recursive deletion of the full local layout.

## Acceptance Criteria

- `agent-flow init --local` creates a usable ignored embedded workflow, records explicit local mode, owns the required worktree exclude patterns, and leaves a previously clean repository clean.
- Local sync refreshes all regenerable agent-flow capabilities without modifying tracked files, staged state, or Git index entries and without losing local workflow state or intentional template overrides.
- Local sync never writes tracked `AGENTS.md`, `.gitignore`, `pyproject.toml`, or another tracked project file.
- Generated `<project-root>/AGENTS.override.md` deterministically contains cleaned source instructions when present followed by one current agent-flow block; a missing source yields only the generated block.
- Every resolved generated output is untracked and effectively ignored according to Git, with precise remediation when the invariant fails.
- Status and doctor expose local mode, override freshness, ignore/tracking state, actual repository cleanliness, embedded CLI/prompt health, and last-sync tracked-state preservation.
- Existing configure, clarify, start, and implement launch timing remains unchanged; no command auto-syncs or rejects staleness.
- Configuration guidance can select local mode while preserving the manual cleanup boundary for tracked installations.
- Default local uninstall removes only regenerable owned assets and exclude entries, preserves workflow history and intentional template overrides, and leaves tracked state unchanged.
- Configurations without the new fields and ordinary shared init/sync invocations remain backward compatible.
- Focused subprocess tests and the repository's required Python quality gates pass.

## Review Checklist

- Confirm local mode is a complete workflow installation rather than a reduced prompt-only setup.
- Confirm repository integration toggles are independent of branch-mutation configuration.
- Confirm present repository instructions survive override precedence and missing source is intentionally valid.
- Confirm Git verification uses actual tracking/ignore behavior and detects changes to paths that were already dirty.
- Confirm local writes and uninstall obey explicit ownership boundaries and avoid destructive recursive cleanup.
- Confirm shared mode and existing launch behavior remain compatible.
- Confirm test scenarios exercise installed assets through disposable Git repositories and dedicated outside-world fakes.
