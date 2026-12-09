---
id: 0018-external-host-work-store
sequence: 18
slug: external-host-work-store
status: done
created_at: 2026-08-10T09:20:06+02:00
started_at: 2026-08-10T09:46:36+02:00
finished_at: 2026-09-27T08:10:49+02:00
branch: change/0018-external-host-work-store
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

Add an external host work store so Change Briefs, active workspaces, workbooks, quality-gate records, artifacts, and completed archives can live outside repository checkouts. Multiple changes for the same logical repository must be able to remain active concurrently across separate checkouts while agent-flow continues to give each agent a simple, checkout-local command contract.

## Desired Behavior

Agent-flow should separate the repository's durable workflow contract from the mutable work produced while planning and implementing changes. `agent-flow.config`, generated prompts, and installed workflow assets remain associated with the checkout, while managed change content can live in a host-level work store shared by every checkout carrying the same stable project identity.

External storage should be an opt-in, backward-compatible workflow mode. Existing repositories continue using repository-local `changes/` paths until explicitly migrated. An external project namespace may contain many planned, active, and completed changes. Starting one change must no longer prevent another checkout of the same repository from starting a different change.

“Current change” becomes contextual rather than repository-global. Each checkout normally selects at most one active change, and each active change is normally bound to at most one checkout. Agent-flow resolves the selected change mechanically from an explicit change argument, a persisted checkout binding, or a unique active change matching the checkout's current Git branch. It should surface an actionable ambiguity only when those signals cannot produce one safe answer.

Agents should begin work with one machine-readable context command. In direct-access environments, that command returns usable absolute paths inside the external store. In brokered environments, agents use narrow CLI operations to read or update managed content without needing direct write access to the work root. The agent should not need to reason about storage layout, checkout discovery, or whether work is repository-local or external during ordinary work.

## Critical Contact Surfaces

### public_api

- `agent-flow work configure --root <path> --access <direct|brokered>`
  - purpose: configure the host-local external work root and the access contract agents should use on that host.
  - inputs:
    - `--root: Path`
    - `--access: "direct" | "brokered"`
  - outputs:
    - `config_path: Path`
    - `work_root: Path`
    - `access: "direct" | "brokered"`
  - errors: reject an empty, unsafe, unavailable, or non-directory root and report host configuration that cannot be created or updated.
  - compatibility: host configuration is optional for repository-backed projects; `AGENT_FLOW_WORK_ROOT` overrides the configured root for the current process.
  - side effects: atomically creates or updates host-local agent-flow configuration and initializes the external store schema when needed.

- `agent-flow work migrate --to external [--dry-run] [--prune-source]`
  - purpose: migrate the invoking repository's planned briefs, current workspace, gates, artifacts, and completed archives into its external project namespace.
  - inputs:
    - `--to: "external"`
    - `--dry-run: bool, default false`
    - `--prune-source: bool, default false`
  - outputs:
    - `project_id: String?`
    - `would_generate_project_id: bool`
    - `work_root: Path`
    - `planned: MigrationResult[]`
    - `active: MigrationResult[]`
    - `done: MigrationResult[]`
    - `config_updated: bool`
    - `source_pruned: bool`
  - errors: preflight and stop before changing configuration when the root is unavailable, content conflicts with a different external item, identifiers are invalid, source content cannot be validated, or migration cannot be completed atomically enough to remain recoverable.
  - compatibility: nonconflicting items may join an existing namespace; byte-equivalent or semantically equivalent migrated items are skipped idempotently, while differing content with the same change id is never overwritten.
  - side effects: a real migration generates and persists `project.id` when absent, copies and validates work before switching `workflow.work_store`, runs the normal config validation/sync path after success, retains repository-local source content by default, and removes source content only with explicit `--prune-source`; dry-run returns `project_id: null` and `would_generate_project_id: true` when the id is absent and does not generate, reserve, or persist an id.

- `agent-flow agent context [--change <id>]`
  - purpose: return the repository, checkout, selected change, lifecycle state, access mode, and authoritative work locations or brokered operations in one machine-readable response.
  - inputs:
    - `--change: ChangeId?`
  - outputs:
    - `project: ProjectContext`
      - `id: String`
      - `name: String`
      - `storage: "repository" | "external"`
    - `checkout: CheckoutContext`
      - `id: String`
      - `root: Path`
      - `branch: String?`
    - `change: ChangeContext?`
      - `id: ChangeId`
      - `state: "planned" | "active" | "done"`
      - `branch: String?`
    - `access: AccessContext`
      - `mode: "direct" | "brokered"`
      - `paths: Object?`
      - `operations: Object?`
  - errors: report missing external configuration, unknown explicit changes, conflicting checkout bindings, or ambiguous active branch matches with the candidate ids and the command needed to select or bind one.
  - compatibility: repository-backed projects return the same effective current work through the new context shape; existing `agent status`, `agent paths`, and `agent current` remain available and derive their answers from the same context services.
  - side effects: registers the checkout in host state and may restore a missing binding only when exactly one active change matches the current branch.

- `agent-flow work bind <change> [--rebind]`
  - purpose: explicitly select an active change for the invoking checkout or move an existing active-change binding when automatic resolution is insufficient.
  - inputs:
    - `change: ChangeId`
    - `--rebind: bool, default false`
  - outputs:
    - `checkout_id: String`
    - `change_id: ChangeId`
    - `previous_checkout_id: String?`
  - errors: reject planned or completed changes, a second selected change for the checkout, or a change already bound to another checkout unless `--rebind` explicitly authorizes moving the binding.
  - compatibility: ordinary `start` creates the binding automatically, so this command is a recovery and orchestration surface rather than a required step in the normal flow.
  - side effects: atomically updates checkout binding metadata without writing a marker into the repository.

- existing change lifecycle and agent commands
  - purpose: make `new`, `clarify`, `start`, `implement`, `status`, `finish`, brief validation, workbook, artifact, and quality-gate operations work through the configured store and selected change.
  - inputs: commands that act on active work accept an optional `--change <id>`; omission uses contextual selection.
  - outputs: human-facing commands retain concise output and agent commands retain JSON, augmented with project id, checkout id, selected change id, lifecycle state, and authoritative logical or physical locations when relevant.
  - errors: fail without mutation when change selection is ambiguous, the requested transition is invalid, the checkout is already assigned incompatible work, or the selected store is unavailable.
  - compatibility: repository storage preserves existing command names and single-current behavior; `agent current` means the selected active change for the invoking checkout in external mode.
  - side effects: external `new` creates a planned change directory; external `start` transitions that directory to active and binds the checkout; external `finish` transitions only the selected active change to done and clears its binding.

- `agent-flow agent change show|export|update`
  - purpose: provide narrow brokered access to managed text when an agent cannot directly access the external root.
  - inputs:
    - `--change: ChangeId?`
    - `--file: "change" | "workbook"`
    - `--to: Path` for `export`
    - `--from: Path` for `update`
    - `--if-hash: String` for `update`
  - outputs:
    - `content: String` for `show`
    - `path: Path` and `hash: String` for `export`
    - `path: Path`, `previous_hash: String`, and `hash: String` for `update`
  - errors: reject unsupported logical files, paths outside the selected change, stale `--if-hash` revisions, invalid updated briefs, unavailable source or destination files, and symlink traversal outside managed roots.
  - compatibility: existing specialized workbook append, artifact registration, and gate commands remain preferred for their owned mutations.
  - side effects: exports to an explicitly supplied accessible path or atomically replaces one managed text file after revision and content validation.

### configuration

- `project.id`
  - location: committed `agent-flow.config` `[project]` table.
  - type: non-empty opaque stable identifier safe for use as a directory component.
  - behavior: identifies one logical repository across clones and worktrees; project name, checkout path, and Git remote are descriptive metadata rather than namespace keys.
  - requirement: mandatory when `workflow.work_store = "external"`; optional for legacy repository storage.
  - migration: generated once when migration enables external storage and then preserved by sync and sparse-config rendering.
  - compatibility: repositories copied as independent forks must choose a new id through the normal validated configuration workflow; conflicting observed origins for one id produce diagnostics but do not silently split the namespace.

- `workflow.work_store`
  - location: committed `agent-flow.config` `[workflow]` table.
  - type: `"repository" | "external"`, default `"repository"` for existing and newly initialized configurations in this change.
  - consumers: config loading, validation, sync, status, doctor, prompt rendering, every change lifecycle operation, and agent launch context.
  - compatibility: `briefs_dir`, `current_dir`, and `done_dir` continue to configure repository storage; external mode does not interpret them as external paths and validation rejects an ambiguous external configuration that attempts to use them as such.
  - side effects: external mode stops sync from creating mutable change directories or requiring a current-work `.gitignore` entry; sync does not remove pre-existing directories or ignore entries automatically.

- host work-store configuration
  - location: `$XDG_CONFIG_HOME/agent-flow/config.toml`, falling back to `~/.config/agent-flow/config.toml` when `XDG_CONFIG_HOME` is unset.
  - fields:
    - `work_store.root: Path?`
    - `work_store.access: "direct" | "brokered", default "brokered"`
  - root resolution: `AGENT_FLOW_WORK_ROOT` first, configured `work_store.root` second, `$XDG_DATA_HOME/agent-flow/work` third, and `~/.local/share/agent-flow/work` when `XDG_DATA_HOME` is unset.
  - ownership: host-local and never written into project configuration, generated prompts, or repository files.
  - compatibility: repository storage does not require host configuration.

- external work-store schema version 1
  - root: `<work-root>/repositories/<project-id>/`.
  - project metadata: `project.json` records schema version, project id/name, known checkout metadata, and observed Git origins for diagnostics.
  - lifecycle collections: `planned/<change-id>/`, `active/<change-id>/`, and `done/<change-id>/` each contain the change's `CHANGE.md` and owned auxiliary files.
  - checkout bindings: `checkouts/<checkout-id>.json` records the canonical checkout root, selected active change, current or last-observed branch, and timestamps without placing a pointer in the checkout.
  - concurrency: per-project lifecycle and sequence mutations use bounded inter-process locking; managed writes use atomic replacement; lock timeout and inconsistent-state failures are reported without guessing or silently bypassing the store.
  - safety: ids and logical relative paths are validated, and writes reject resolved destinations or symlink traversal outside the selected project/change root.

### observability

- external work-store diagnostics
  - status: human and JSON status identify storage mode, project id, work root, access mode, invoking checkout, selected change, and all active changes for the project.
  - doctor: reports missing project identity, unavailable or unsafe roots, unsupported schema versions, invalid lifecycle placement, stale or conflicting checkout bindings, duplicate active branch matches, and origin conflicts.
  - migration: dry-run and real migration report every planned action, skip, conflict, validation failure, and retained source path without logging brief contents.
  - cardinality: diagnostics use project/change/checkout identifiers locally; this change introduces no remote metrics or telemetry.

### packaging

- embedded and installed CLI assets
  - dependencies: prefer the standard library and do not add a runtime dependency solely for host paths, identifiers, locking, or atomic writes unless repository-supported platforms cannot be handled correctly without one.
  - entrypoints/scripts: the packaged `agent-flow` entrypoint and generated `<project-root>/.agent-flow/cli.sh` expose the same external-store and agent subcommands.
  - generated assets: prompt templates and rendered prompts use `agent context` and selected-change commands instead of hard-coded `<project-root>/changes/current/CHANGE.md` instructions.
  - compatibility constraints: embedded zipapp packaging must include every new module and continue working without a source checkout or project virtual environment.
  - release/backward-compatibility expectations: repository-backed projects and existing command names remain usable; the external format carries an explicit schema version for future migration.

### tests

- work-store domain behavior
  - behavior under test: project grouping, lifecycle transitions, contextual selection, checkout binding and rebinding, per-change gates/artifacts/workbooks, sequence allocation, conflicts, and recoverable migration decisions.
  - fixture/fake boundary: define a compact stateful `WorkStore` fake and dedicated checkout/Git identity fake; keep parsing, validation, selection, and transition logic shared with production outside-world adapters where practical.
  - command or gate expectation: focused tests and the full project suite run through `uv run --active`; edited Python files pass `uv run --active ruff check --fix` and `uv run --active ruff format`.
  - material negative cases: ambiguous branch matches, two checkouts competing for one change, one checkout competing for two changes, lock failure, unsupported schema, invalid ids, stale revision hashes, unsafe symlinks, unavailable roots, partial migration failure, and conflicting same-id content.

- external-store CLI integration
  - behavior under test: two or more throwaway checkouts carrying the same project id discover one shared project namespace while maintaining separate active-change bindings.
  - fixture/fake boundary: create mock repositories and an external work root under temporary test directories; invoke installed or embedded CLI subprocesses from each checkout as users and agents do.
  - command or gate expectation: cover human and JSON commands, direct and brokered access contracts, prompt rendering, sync, doctor, dry-run migration, real migration, and idempotent retry.
  - material negative cases: no direct dependency on the developer's home configuration, live Git remotes, clocks, package indexes, or external filesystems; injected adapters or controlled environment variables provide every outside-world condition.

## Context

Agent-flow currently combines repository-owned assets and mutable workflow work inside one `ProjectPaths` model. Briefs, the single current workspace, completed archives, gate records, and the artifact registry are all resolved below the checkout root. Sync creates all of those directories and ensures `changes/current/` is ignored by Git.

The lifecycle is consequently singleton-shaped: `start_change` refuses to start when `<project-root>/changes/current/CHANGE.md` exists, copies the selected brief into that directory, and `finish_change` archives and clears that one directory. Brief lookup, sequence allocation, workbook operations, gate records, artifacts, status, and doctor all consume the same global paths. Planned brief review records also share the current gate directory, so the path model does not naturally isolate multiple independently reviewed planned or active changes.

Generated implementation guidance currently tells agents to read `<project-root>/changes/current/CHANGE.md`, even though it also advertises machine-readable path/current commands. Moving work outside the checkout therefore requires changing the authoritative CLI/context abstraction, not only accepting absolute or parent-relative values for `briefs_dir`, `current_dir`, and `done_dir`.

The repository design philosophy treats `agent-flow.config` as the durable contract from which local workflow installation can be restored and keeps `.agent-flow/` regenerable. A committed stable project id and host-local store selection preserve that split: checkouts share identity through configuration while their mutable work and checkout bindings remain derivable host state.

## Edge Cases

- External mode without a valid `project.id` fails configuration validation and does not fall back to a project name, directory name, or remote URL.
- A project id seen with different normalized Git origins remains one namespace but produces an explicit fork/copy warning with guidance to assign a new id when the repositories are logically independent.
- Moving or deleting a checkout may leave stale host registration. Doctor reports it; a new canonical path receives a new checkout id and can explicitly rebind active work. Stale records never make an active change available to two checkouts silently.
- Git-disabled projects still receive checkout registration and explicit bindings; branch-based recovery is simply unavailable.
- A detached HEAD, missing Git CLI, absent remote, or Git inspection failure must not make ordinary explicit or persisted selection unusable.
- If an explicit `--change`, persisted checkout binding, and current branch disagree, the explicit argument wins for that invocation but no persisted binding is overwritten without a valid bind/rebind transition.
- If multiple active changes share the observed branch or no unique match exists, context reports ambiguity instead of choosing by modification time, sequence, or directory order.
- Starting a second change in one checkout fails until the first is finished or explicitly rebound elsewhere; active changes in other checkouts do not block the start.
- Concurrent `new` calls for one project allocate distinct monotonically increasing sequence numbers or return a clear lock/timeout failure without producing duplicate ids or partial directories.
- Gate records, workbooks, artifact registries, and artifact archives for one planned or active change cannot affect freshness or completion checks for another change.
- Migration into an existing namespace skips equivalent items, adds nonconflicting items, and fails on differing same-id content without overwriting either side.
- A failed migration leaves repository configuration pointing at its original backend and leaves source content intact. A retry after correcting the failure is safe.
- `--dry-run` performs discovery and validation but does not create project ids, host configuration, external directories, bindings, config changes, or source deletions.
- A dry-run without an existing project id returns `project_id: null` and `would_generate_project_id: true`; a later real migration generates the authoritative id and may therefore use a namespace that was not knowable during dry-run.
- `--prune-source` removes only source items confirmed present and valid in the external store. It never removes `agent-flow.config`, generated prompts, `.agent-flow`, `AGENTS.md`, or unrelated `changes/` content.
- A missing, read-only, unsupported-version, corrupt, or unsafe external root is visible as an environment/store failure. Agent-flow must not silently create repository-local work in external mode.
- Direct access assumes the agent sandbox has been configured to read/write the work root. Brokered access remains usable without telling the model to bypass a failed direct access attempt.
- Brokered updates reject stale hashes so two agents cannot silently overwrite the same brief. Direct filesystem editing is documented as a single-writer-per-change contract.
- Project renames do not move or split work because `project.id` is authoritative; display metadata is refreshed without changing the namespace.

## Behavioral Test Scenarios

- A legacy repository without `workflow.work_store` continues creating and completing changes under its configured repository paths with existing public commands.
- Enabling external mode without a project id fails validation; a successful migration assigns an id, updates validated durable configuration, syncs generated assets, and leaves source work intact by default.
- A migration dry-run on a legacy repository without a project id reports `project_id: null` and `would_generate_project_id: true` without changing configuration or reserving an id.
- Two independent checkout paths containing the same project id list the same planned and active changes, while `agent context` returns each checkout's separately bound active change.
- Starting feature A in checkout A and feature B in checkout B succeeds concurrently; starting feature C in either occupied checkout fails without affecting A or B.
- `agent context` resolves an explicit change first, a persisted checkout binding second, and a unique current-branch match third; an ambiguous branch match returns candidate ids and bind guidance.
- Finishing feature A moves only A to `done`, preserves A's workbook/gates/artifacts, clears checkout A's binding, and leaves feature B active and fresh in checkout B.
- Reviewing two planned briefs records separate brief-review gates, and editing one brief invalidates only its own matching gate hash.
- Parallel brief creation through CLI subprocesses produces distinct ids and complete valid files under the shared external namespace.
- A brokered agent exports a brief, updates it with the returned hash, and receives a new hash; a second update using the stale original hash is rejected without content loss.
- Direct context returns authoritative absolute paths; brokered context returns logical managed files and CLI operations and does not instruct the agent to edit inaccessible paths.
- Migrating identical repository-local work from a second checkout is idempotent; differing content for an existing id is reported as a conflict and neither copy is overwritten.
- Migration failure before configuration switch leaves the repository backend active and is safe to retry; successful `--prune-source` removes only verified migrated work.
- Sync in external mode renders prompts that begin with `agent context`, does not recreate mutable change directories, and does not add or remove `.gitignore` entries for current work.
- The embedded CLI installed by sync can resolve the host work store and execute context, lifecycle, validation, gate, workbook, artifact, and brokered file operations without importing from the source checkout.
- Doctor reports stale checkout paths, conflicting origins, unsafe roots, unsupported schemas, invalid binding references, and ambiguous active branch matches with stable machine-readable error codes.

## Non-Goals

- Do not synchronize work stores across multiple hosts, cloud services, or network peers in this change; version 1 supports concurrent processes sharing one host filesystem.
- Do not make a normalized Git remote, repository directory name, or root commit the authoritative repository identity.
- Do not permit more than one selected active change per checkout or silently bind one active change to multiple checkouts.
- Do not introduce symlinks or pointer files inside checkouts as the source of truth for external work.
- Do not expose an unrestricted CLI filesystem read/write proxy; brokered operations remain scoped to managed change content and validated artifacts.
- Do not remove repository-local work automatically when enabling external mode or during ordinary sync.
- Do not make external storage the default for all repositories in this change.
- Do not redesign Change Brief content, frontmatter status values, contact-surface grammar, quality-gate policy, or Git branch naming beyond what contextual multi-change storage requires.
- Do not add remote telemetry, a daemon, a database service, or an always-running coordination process.

## Open Questions

None.

## Accepted Assumptions / Risks

- The user approved the external host-store architecture, stable committed project identity, contextual current-change semantics, direct-or-brokered access, and backward-compatible staged rollout described during design discussion.
- One active change has one owning checkout binding at a time, but multiple agent sessions may operate in that same checkout and therefore share the binding.
- The filesystem remains the human-readable source of truth. Metadata files and locks coordinate discovery and mutation; no SQLite index is required for version 1.
- Store lifecycle state is determined by placement under `planned`, `active`, or `done`; existing brief frontmatter status compatibility is preserved rather than introducing a new `active` frontmatter value.
- Host configuration follows XDG-style paths on every supported platform to avoid a new platform-directory dependency. Users may choose any visible work root with the configuration command or environment override.
- Direct mode cannot prevent an external editor from bypassing optimistic concurrency. The single-writer-per-change rule and exclusive checkout binding are the intended protection; brokered updates additionally enforce revision hashes.
- A committed project id is intentionally stronger than remote heuristics. A separately maintained fork copied from a configured repository must deliberately assign a new id, and doctor warnings reduce accidental namespace sharing.
- Inter-process locking and atomic replacement semantics may vary across filesystems. The implementation should define and test the supported local-filesystem contract and fail visibly on unsupported behavior rather than claiming multi-host guarantees.
- Migration is intentionally conservative and may require manual conflict resolution when two checkouts contain divergent work with the same id.

## High-Level Implementation Notes

- Split checkout-owned paths from mutable work locations. Introduce domain models for repository context, checkout context, change identity/state, and one selected `ChangeWorkspace` rather than adding more nullable fields to the singleton `ProjectPaths` model.
- Put the external filesystem behind a small `WorkStore` interface with a concrete file adapter and a compact stateful fake. Keep selection, lifecycle validation, hashing, migration decisions, and status shaping outside the side-effect adapter where practical.
- Introduce a dedicated checkout/Git identity boundary. Canonical checkout paths and observed branch/remotes are adapter data; committed `project.id` is the grouping contract.
- Route brief creation/resolution, sequence allocation, status/current, start/finish, workbook, gates, artifacts, validation, doctor, and agent launch planning through work-store and selected-workspace services.
- Preserve repository storage as an implementation of the same domain operations where practical, while keeping its existing single-current compatibility constraint.
- Store each planned brief in its own directory so its brief-review record travels with it when the directory transitions to active and later done.
- Use safe per-project locking for allocation and lifecycle transitions and atomic writes for metadata and managed text. Ensure failed transitions leave a state that doctor can diagnose and migration can retry.
- Update package prompt templates first, then regenerate rendered prompts through sync. Prompts should call `agent context` and follow its access contract instead of describing external path discovery or checkout-selection rules.
- Implement migration as discover/preflight/plan/copy/validate/configure/sync/prune phases. Persist enough structured results to explain failures, but do not create a separate migration journal unless atomic operations and idempotent discovery are insufficient.
- Keep command output machine-readable under `agent` commands, assign stable error codes to new diagnostics, and avoid leaking managed brief contents into logs or migration summaries.
- Update config help, sparse config persistence, initialization/migration behavior, embedded zipapp composition, generated CLI assets, docs, and focused examples together.

## Acceptance Criteria

- A configured external work store holds planned, active, and completed change content outside every repository checkout under a stable committed project namespace.
- Multiple changes for one project can be active simultaneously when bound to separate checkouts, while each checkout and active change retain an exclusive normal binding.
- `agent-flow agent context` mechanically identifies the invoking project, checkout, selected change, lifecycle state, and direct paths or brokered operations without requiring the agent to inspect storage configuration.
- Explicit selection, persisted checkout binding, and unique branch recovery follow the documented precedence, and ambiguous selection never chooses silently.
- All existing brief, lifecycle, validation, workbook, artifact, gate, status, doctor, and launch behavior operates on the selected change and remains compatible in repository mode.
- Planned and active changes have isolated workbooks, artifact registries, artifacts, and gate records; freshness or finishing one change cannot affect another.
- Direct-access agents can use returned external paths, and brokered agents can safely show/export/update managed text and use specialized mutation commands without unrestricted host filesystem access.
- External mutations are path-safe, use atomic managed writes, enforce per-project lifecycle/sequence locking, and report unavailable or inconsistent stores without falling back to the checkout.
- Host-specific roots and access modes stay out of committed repository configuration; committed `project.id` and `workflow.work_store` remain sufficient durable repository policy.
- Migration supports dry-run, idempotent equivalent content, conflict detection without overwrite, recoverable failure, source retention by default, and explicit verified pruning.
- Sync and generated prompts no longer assume `<project-root>/changes/current/CHANGE.md` in external mode and do not recreate or newly gitignore mutable repository work directories.
- Production outside-world boundaries have compact fakes, and subprocess integration tests prove two throwaway checkouts share one project namespace with independent active work.
- The embedded CLI includes and exercises the new functionality, focused and full tests pass, and all edited Python and Markdown files satisfy repository formatting requirements.

## Review Checklist

- The design moves mutable work out of the repository rather than merely accepting parent-relative path settings.
- Stable project identity groups clones and worktrees without depending on checkout paths or remotes.
- Multiple active changes and contextual current-change semantics are explicit and mechanically resolvable.
- Checkout and change binding cardinality, precedence, ambiguity, and recovery behavior are testable.
- Direct and brokered agent access both have complete, safe command contracts.
- Per-change gates, workbooks, artifacts, and archives remain isolated through lifecycle transitions.
- Host-local configuration and committed project configuration have a clear ownership boundary.
- Migration is backward-compatible, idempotent where safe, conservative on conflicts, and non-destructive by default.
- Prompt and embedded-CLI changes preserve the goal of removing storage and execution decisions from agent cognition.
- External filesystem, Git/checkout discovery, locking, clocks, and migration failures are represented through dedicated interfaces and fakes.
