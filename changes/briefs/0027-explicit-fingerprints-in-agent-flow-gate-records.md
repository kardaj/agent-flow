---
id: 0027-explicit-fingerprints-in-agent-flow-gate-records
sequence: 27
slug: explicit-fingerprints-in-agent-flow-gate-records
status: todo
created_at: 2026-11-04T14:13:39+01:00
started_at: 2026-11-04T14:32:44+01:00
finished_at:
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - observability
---
# Change Brief

## Request

Replace generated gate records' filename-to-bare-digest entries with explicitly labelled fingerprints to eliminate confirmed secret-scanner false positives at the generator across repositories. Retain legacy-reader support and migrate existing evidence through the existing `sync` operation. This feature belongs to `kardaj/agent-flow`.

## Desired Behavior

Gate records identify fingerprints explicitly, so generated review evidence can pass secret scanning while real credentials remain detectable. Existing projects continue using their recorded reviews after upgrading, without mandatory immediate migration or weaker freshness checks.

New records use a versioned representation. The proposed version 2 layout wraps each SHA-256 entry in `workspace_files` with `{"sha256": "<unchanged digest>"}`. Stealth `@execution` and `@workflow` use the same SHA-256 representation; `@head` uses `{"git_commit": "<unchanged commit ID>"}`. The algorithm label describes the existing fingerprint algorithm, not a plain file-byte checksum. The existing regular-file, symlink, gitlink and aggregate input contracts remain authoritative. Finalize this layout only after verifying it against the pinned scanner described below; refine the explicit representation if necessary without scanner exceptions or evidence changes.

The upgraded reader accepts missing-version legacy records and supported versioned records, normalizes their fingerprint entries for comparison, and preserves existing freshness decisions and added/changed/removed diagnostics. Unknown schema versions, malformed JSON and invalid fingerprint shapes fail closed with a diagnostic identifying the record and problem. They can never satisfy a fresh review. Lifecycle-valid invalidated or incomplete records retain their existing meaning rather than being rejected merely for missing evidence that their state does not require.

Operators explicitly invoke ordinary `sync` to upgrade existing records automatically on a best-effort basis. Partial migration is nonfatal: sync reports what could not be converted, preserves usable legacy evidence, and leaves normal work available. Migration completion is never a prerequisite for workflow operations. `sync --dry-run` previews all sync changes without writing anything. Status, validation, discovery and review commands never silently migrate records. Migration changes serialization only: it cannot turn stale evidence fresh, approve work or refresh a review.

## Critical Contact Surfaces

### public_api

CLI users run `agent-flow agent sync [--dry-run]`, with existing storage options after `agent`; the operator-facing `agent-flow sync` exposes equivalent behavior with its existing storage-option placement. Sync performs the migration automatically alongside its existing maintenance. There is no separate gate migration command. Users see each discovered record's path, whether it would change/changed, is already current, or cannot be migrated, plus a summary. Migration failures produce visible warnings and an accurate partial result while sync continues independent work and exits successfully when its other maintenance succeeds. A partial batch never claims full migration success. Existing fatal configuration or maintenance errors retain their normal failure behavior; migration warnings alone do not become such errors. Existing successful sync information remains available. Dry-run reports prospective maintenance and migration outcomes with the same nonfatal migration-warning behavior and changes no bytes, directories or other state, including configuration cleanup and existing sync maintenance.

Scope is the selected project's supported storage locations, not a recursive search for arbitrary JSON. Embedded scope includes `changes/current/gates/`, `changes/briefs/.gates/`, `changes/done/<change>/gates/`, and `changes/archived/<brief>/<attempt>/gates/`. Stealth scope includes only the selected project's supported machine-local brief gates, checkout/branch gates and execution verification stores. All locally discoverable execution verification stores for that project are included, including completed/abandoned attempts, not only the active execution; migration does not select, rebind, resume or import their gates. Stealth has no supported gate archives in its external project store. Another project's storage and verification held only on another machine are outside scope. Escaping symlinks are rejected and reported without writing their targets.

Review owners keep using existing gate-write commands and receive supported versioned records. Gate-status, discovery, validation and review callers can consume legacy and new records; malformed or unsupported evidence produces a clear required/error result for the affected gate rather than fresh success or an unexplained traceback. Unrelated gates and operations are not blocked by migration warnings, and valid unmigrated legacy records retain their normal freshness behavior. Library callers receive the same preservation guarantees: `Project.sync()` returns the same `Project` after successful or partially successful migration and emits inspectable warnings describing failed record paths, outcomes and reasons, with an accurate summary of converted, current and failed records. It does not raise a migration exception for partial conversion. Other existing fatal sync errors retain their exception behavior. No global migration-complete flag or mandatory repair step gates ordinary work.

### packaging

Operators install the upgraded agent-flow before reading or writing versioned records. Delivery documentation must identify the minimum supporting release version, 0.2.0. The user approved documenting that the compatible Git revision is assigned when this change is committed/released; an exact commit identifier is not required to complete this uncommitted implementation under read-only Git access. Do not invent a revision or assume an older build is compatible merely from its development version string. Upgrade every reader/writer sharing workflow storage before new writes or sync migration. Older binaries are not assumed compatible with the new format. Existing legacy evidence remains readable by the upgraded binary without requiring sync first. Scanner availability is a verification prerequisite, not a runtime dependency for gate reads, writes or sync.

### observability

An operator reading gate status can distinguish unsupported/malformed evidence from ordinary stale, incomplete or invalidated reviews and still sees the normal added/changed/removed details for valid records. Sync reports paths, outcomes, failure reasons and totals, including partial failures and dry-run results. When historical gate edits stale another review, normal freshness diagnostics expose that fact; migration never hides it by replacing that review's evidence.

## Context

The request reports 20 Betterleaks comments on [PipelineCTL PR 119](https://github.com/qucit/pipeline-ctl/pull/119), commit `fa1995edf303931b9097b5aad76732fb8f9d7038`, against [changes/done/0016-application-inventory-read-access/gates/implementation-review.json](https://github.com/qucit/pipeline-ctl/blob/fa1995edf303931b9097b5aad76732fb8f9d7038/changes/done/0016-application-inventory-read-access/gates/implementation-review.json): 18 `generic-api-key` findings and two `new-relic-user-api-id` findings. All reported lines are entries in `workspace_files`. The investigation recomputed all 20 values as non-secret agent-flow fingerprints. Credential-like path labels, including [infra/newrelic.ini](https://github.com/qucit/pipeline-ctl/blob/fa1995edf303931b9097b5aad76732fb8f9d7038/infra/newrelic.ini) and [pipeline_ctl/api.py](https://github.com/qucit/pipeline-ctl/blob/fa1995edf303931b9097b5aad76732fb8f9d7038/pipeline_ctl/api.py), precede high-entropy strings in the current JSON.

The generating installation was revision `112dd4f3fab20f0a42e616c683486a84d05c4045`; relevant code is [workflow.py at that revision](https://github.com/kardaj/agent-flow/blob/112dd4f3fab20f0a42e616c683486a84d05c4045/agent_flow/workflow.py). Sanitized investigation data is reported at `<originating-checkout>/.cache/pr-119-betterleaks-triage.json` in the originating checkout; PR scanner comments are the durable external evidence. These are supplied investigation facts, not a claim that this clarification has reproduced the scanner run.

Qucit's shared scanner uses Betterleaks 1.8.1 with the [qucit-actions configuration](https://github.com/qucit/qucit-actions/blob/master/.github/actions/secret-scan/betterleaks.toml), inheriting detection rules. Repository-local configuration is not consulted. Broad hexadecimal or generated-directory exclusions could suppress real credentials, and per-line ignores would track changing generated artifacts.

Current implementation-review fingerprints include tracked and non-ignored untracked files with documented workflow exclusions. Regular files hash executable state, a NUL byte and contents; symlinks hash link text with executable state. Gitlinks have a distinct recursive identity/state contract. Stealth evidence additionally binds execution context, HEAD, workflow prompts and external configuration. Stealth verification is machine-local even though portable execution artifacts are external. Completed embedded gates and unfinished archived attempts can be fingerprinted by a later review.

## Edge Cases

- A ready record missing evidence required for freshness remains incomplete/outdated and cannot become fresh merely by receiving a schema version. Valid invalidated records need no invented target or workspace fields.
- Migration of valid legacy lifecycle records adds the supported schema version and wraps only fingerprint entries already present. It preserves absent fields. Invalid existing entries remain malformed, unchanged and reported, even in a non-ready record; an unknown schema version never becomes fresh.
- Preserve valid existing evidence and unrelated fields. Do not recompute hashes from today's files or interpret `@head` as SHA-256, including where Git object IDs have the same length as a SHA-256 digest.
- A malformed, unreadable, unsupported or unsafe record remains unchanged and does not prevent independent valid records from being processed and accurately reported. Discovery or replacement failures are migration warnings, including a failed subtree whose records cannot be enumerated; do not claim full coverage or fabricate record counts for that subtree. Atomic per-record replacement ensures interruption leaves each record either original or fully converted. Retry safely completes remaining work; already current records are byte-for-byte no-ops. Normal work can continue before retry; only an affected invalid review remains unable to satisfy its gate under existing fail-closed rules.
- Migrating historical artifacts may invalidate reviews that fingerprinted those artifacts. This legitimate workspace change differs from serialization normalization of a record's own evidence and must follow existing freshness rules.
- A project with no records remains usable; dry-run and migration do not create fake gate evidence. Discovery remains bounded to supported locations even when unrelated JSON files resemble records.

## Behavioral Test Scenarios

1. Reconstruct sanitized legacy fixtures using the actual 20 non-secret fingerprints and representative original filenames. With Betterleaks 1.8.1 and the shared configuration, reproduce 18 `generic-api-key` and two `new-relic-user-api-id` findings. Scan their migrated representation under the same unmodified rules and show all 20 disappear. Record scanner version, configuration revision/content identity, invocation, sanitized results and fixture provenance. If evidence cannot be obtained or the baseline cannot be reproduced, report the blocker rather than claiming this acceptance check passed.
2. Scan known synthetic credentials in other gate fields, code/configuration outside workflow storage, and ordinary 64-character credential-shaped values under credential labels. They remain detectable under the same scanner configuration, including applicable vendor rules. Use no live credentials or provider validation requests. Follow the repository's `test-` mock-credential convention without changing the original fingerprint values or manufacturing an undetectable negative control.
3. For equivalent legacy and versioned evidence in an unchanged workspace, assert identical fresh states, per-entry values and aggregate fingerprints. Independently change file contents, executable bit, symlink target, add/remove files, and compare identical stale reasons and added/changed/removed diagnostics. Assert separately that target changes and active-brief changes preserve existing decisions.
4. Exercise gitlinks with indexed commit changes, checkout HEAD changes, nested content changes, initialized and absent/empty uninitialized states; preserve current rejection of invalid/unfingerprintable states. Verify serialization does not change the gitlink digest or aggregate input contract.
5. In stealth mode, compare legacy/new decisions for `@execution`, `@workflow`, `@head`, external configuration and active-brief revision changes. Show Git commit identities are typed distinctly, values and aggregates are preserved, and cross-execution/checkout freshness is not transferred.
6. Populate current, queued-brief, done and archived embedded gate locations plus unrelated JSON, another project and escaping symlinks. Dry-run reports bounded planned work and changes no filesystem state, including existing sync cleanup. Real sync converts valid supported records only, reports rejected paths/failures, preserves unrelated data and existing maintenance behavior, and a second sync makes no changes to already current gate bytes.
7. Populate stealth local brief, multiple checkout/branch and multiple execution gate stores, including completed/abandoned attempts. Sync reaches all supported discoverable local project records without changing selection, owners, bindings, execution/brief statuses, portable execution contents or the source checkout. JSON outside these supported gate stores, including any saved gate copies in the external project store, remains untouched. Remote-machine records remain outside scope and this limitation is documented.
8. Compare every original review-evidence field before and after conversion: review identity, recorded time, readiness/invalidation fields, target, target digest, active-brief digest, workspace entries and aggregate fingerprint. Check ready, stale, invalidated and lifecycle-valid incomplete records. A stale legacy record evaluated against a changed workspace remains stale after conversion; no absent evidence is fabricated.
9. Supply malformed JSON, unknown versions, non-object maps, wrong entry types/labels, invalid SHA-256 and Git commit shapes, and invalid metadata representations. Readers fail closed with useful diagnostics for affected gates; sync preserves each bad record's bytes, processes independent valid records and exits successfully with visible warnings and an accurate partial-failure summary when other maintenance succeeds. Supported non-ready records retain their normal lifecycle meaning. Exercise library sync with a partial batch: it returns the same `Project`, emits inspectable record outcomes and totals as warnings, and raises no migration exception. An actual configuration/maintenance failure still fails normally.
10. Interrupt or fail replacement before and between records using a controlled filesystem boundary. Each affected file remains entirely original or converted, no original evidence is lost, and resumption is safe. Verify a write failure is never counted as migrated. Read-only commands preserve legacy record bytes.
11. Review B fingerprints historical review A. Sync converts A while preserving B's original aggregate and evidence; B becomes stale through normal workspace diagnostics rather than being silently refreshed. Contrast this with a record whose workspace is unchanged by migration, which retains its prior freshness decision.
12. Fail conversion of a valid legacy record while converting another, and fail enumeration of one supported subtree. Verify warnings distinguish known record failures from incomplete discovery, normal sync maintenance continues, no global completion claim appears, valid legacy gates remain readable/fresh when their evidence still matches, and unrelated brief review/implementation operations remain available without first repairing or rerunning migration. Preserve ordinary staleness caused by converted historical files and fail-closed handling of an actually malformed affected gate.

## Non-Goals

- Change hashing algorithms, inputs, workspace exclusions or review decisions; approve or re-review work; change brief/execution lifecycle state; move records between current/done/archived.
- Change PipelineCTL application behavior, application credentials, Qucit scanner policy or repository scanner configuration; rotate credentials for these fingerprint findings.
- Add scanner exclusions, inline allow comments, `.gitleaksignore` entries, whole-directory skips, broad hexadecimal ignores, altered fingerprint test prefixes or weakened vendor rules.
- Rewrite Git history or mutate Git refs, index, working tree through Git commands, remotes, submodules or bindings. File migration does not stage or commit its changes.
- Migrate arbitrary saved JSON/logs outside supported gate-record locations, transfer verification from other machines, or require the scanner during ordinary agent-flow use.

## Open Questions

None. The exact serialized representation is subject to the mandatory pinned-scanner proof rather than assumed effective. A failed proof blocks delivery until an explicit representation satisfying the same preservation contracts is verified.

## Accepted Assumptions / Risks

- The user approved project-wide locally discoverable migration scope, rejection of escaping symlinks, and versioning valid invalidated/incomplete records without invented evidence.
- The user's later direction supersedes the separate migration-command proposal: ordinary sync owns automatic migration, and sync dry-run previews all maintenance without side effects.
- The user confirmed that historical gate migration covers embedded done/archived records and supported machine-local stealth records for completed/abandoned attempts; unsupported external stealth gate copies are outside scope.
- The user approved minimum reader 0.2.0 with the compatible Git revision assigned at commit/release, allowing this uncommitted implementation to complete without Git mutation or an invented commit identifier.
- The user's best-effort direction supersedes the earlier nonzero migration-failure proposal: partial migration emits warnings, preserves continued work and does not introduce a CLI failure, library exception or global readiness prerequisite. Existing review freshness and fail-closed requirements still apply independently to each gate.
- The source fixtures and shared scanner configuration must be obtained and pinned during implementation; they are not bundled or verified by this clarification. Acquisition failures must remain visible in delivery evidence.
- Historical workflow files can affect later fingerprints. Operators sharing storage must upgrade all participating binaries before new-format writes or migration, and may need genuine new reviews after historical artifacts change.

## High-Level Implementation Notes

Use shared record validation/normalization for readers, writers and sync migration so legacy strings and typed entries produce the same semantic comparison values. Keep serialization separate from `_hash_workspace_path`, `_hash_gitlink`, `_workspace_fingerprint` and aggregate inputs. Keep top-level evidence fields unchanged except the explicit schema version; a scanner-driven representation refinement must still preserve every existing evidence value and contract.

Build bounded discovery from resolved workflow paths and documented storage layouts. Reuse existing storage safety checks; add only the narrow filesystem and migration reporting boundaries needed to test per-record atomic replacement, interruption and failure without monkeypatching application internals. Stealth enumeration must not depend on activating completed executions. Keep runtime operations independent of scanner availability.

Integrate planning into sync so dry-run covers existing cleanup, configuration normalization, directory/ignore maintenance and prior queued-brief record migration as well as this conversion. Preserve existing library return contracts and expose accurate failure outcomes as nonfatal migration warnings. Catch migration-specific discovery/read/conversion/write failures at their boundary so independent records and normal sync maintenance continue; do not swallow unrelated fatal sync errors or user interruption. Keep `agent_flow/assets/templates` prompts and CLI help in sync with changed commands. Update canonical storage/contact-surface/prompt documentation where enduring contracts change; store one-off scanner transcripts and regression results as change evidence.

Test behavior through the installed CLI in disposable projects per `docs/testing.md`. Use thin filesystem/process fakes at actual side-effect boundaries for faults; use actual pinned scanner runs for acceptance rather than a fake scanner as proof. Expected digests/aggregates must be independent of the production helper under test. Any unavailable acceptance prerequisite is reported explicitly, not silently passed.

## Acceptance Criteria

- A versioned explicit representation is proven to remove all 20 reproduced findings under Betterleaks 1.8.1 with the shared unweakened configuration, while synthetic credential controls remain detected. Delivery explicitly states whether this end-to-end verification passed and includes sanitized before/after results.
- Upgraded readers accept existing records without mandatory migration, reject unknown or malformed evidence clearly, and preserve freshness, lifecycle states and diagnostics for all scenarios above. New gate writes use the verified format.
- Ordinary sync automatically migrates supported project records with atomic per-record writes, exact evidence preservation, idempotence, safe resumption, bounded scope, no state/record relocation, and honest nonfatal partial-failure warnings. Partial migration never becomes a repository-wide work blocker; valid legacy records remain usable. Sync dry-run has zero filesystem side effects for the entire sync operation.
- Delivery includes compatibility/migration regression results and representative legacy/new regular-file, gitlink, stealth and lifecycle records, with minimum reader 0.2.0, the approved pending-revision notice, shared-storage upgrade order, migration commands and historical-artifact staleness guidance in operator docs.
- Required per-change checks pass in CI order: `uv run --active ruff format --check agent_flow tests`, `uv run --active ruff check agent_flow tests`, `uv run --active mypy agent_flow`, `uv run --active pytest tests`. Run `uv sync --python 3.12` first only if dependency metadata changes. Apply required formatting to edited Python files before checks.

## Review Checklist

- Does the evidence reproduce the exact baseline findings and prove scanner effectiveness without weakening credential detection?
- Are hashes, aggregates, review evidence, freshness semantics and lifecycle meanings preserved, including stealth metadata and gitlinks?
- Does sync dry-run avoid all writes, and do discovery, atomic conversion, failures and retries honor the approved storage scope?
- Can operators identify compatible binaries, upgrade in a safe order, migrate through sync and understand legitimate historical-artifact staleness?
