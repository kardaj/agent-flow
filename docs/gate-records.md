# Gate record compatibility and migration

Gate schema version 2 requires agent-flow **0.2.0 or later**. Commit `ecf5ae8baa829294707dd5a4de8e292611e9ed2e` introduced the compatible reader. For revision-based installs, verify that the selected revision includes this reader. Version 0.1.0 lacks schema 2 support. Upgrade every binary reading or writing shared workflow storage before allowing new-format gate writes or running sync. Upgraded readers continue accepting legacy records without requiring migration first.

## Brief review

Before sharing paired approvals, upgrade all readers and writers of that store to builds supporting paired brief review. This includes local CLI installations and automation. Schema 2 can carry the extra fields, but a reader that only checks single approvals cannot enforce this policy. Mixed-version access is unsupported. An upgraded reader rejects single approvals even if an older writer replaces an existing record.

A new review supersedes the previous attempt for that brief. While the reviews run or if they fail, the gate is pending. Joint readiness records both session identities and verdicts against one input snapshot with state `awaiting_mark`. The author runs `agent-flow agent gate mark-clean --gate brief-review --target <brief> --review-agent-id <combined-id> --readiness ready` and confirms `agent-flow agent gate status --gate brief-review --target <brief>` returns `QUALITY_GATE_FRESH`. Individual session IDs cannot authorize this step.

Earlier single approvals remain readable. A ready record without both assessments reports `combined_review_required`. Run `agent-flow agent review brief --target <brief>` again and record the new ID. Use the queued file before activation or the current Change Brief for an active change. Preserve the active workbook and source changes. For a changed external canonical brief follow the existing adoption procedure first. Archived evidence needs no rewrite.

With no target, brief gate status checks the active Change Brief. Embedded activation preserves the queued review record and sets `started_at` and `branch`. Status, resumption and guarded completion account for those two fields when checking a moved queued approval. Editing the brief body invalidates that approval. A review recorded directly against the active file checks its exact contents.

With or without an explicit current target, both checks report `QUALITY_GATE_FRESH` after activation alone and `target_changed` after a body edit.

## Implementation fingerprints

Review the final filesystem directly, including relevant untracked files. A clean gate never requires staging or committing. The workspace fingerprint includes tracked files and non-ignored untracked files outside `.agent-flow/`. Embedded checkouts also exclude `changes/current/` and `changes/briefs/.gates/`. Embedded queued review records stay excluded even if tracked or unignored. The active brief and explicit review target have separate hashes, so changing an explicitly targeted record still invalidates the gate.

For submodules, include the indexed gitlink and checkout state. An initialized checkout contributes HEAD and recursive fingerprints of tracked and non-ignored untracked files, including nested submodules. Absent and empty uninitialized directories have distinct states retaining the indexed commit. Inspection errors, malformed Git paths or output, unmerged gitlinks, symlink gitlink paths and nonempty uninitialized directories prevent a clean gate and preserve the previous record.

[Stealth records](storage-modes.md) remain machine-local and bind the selected execution, checkout HEAD and external configuration. Changes to the canonical brief require explicit reviewed adoption.

## Managed implementation scope

The implementation fingerprint includes the resolved comparison base per changed checkout. A new effective base or observed PR destination, including a terminal PR without a usable comparison commit, invalidates approval even if HEAD and the working tree remain unchanged.

At activation each changed repository records its HEAD in execution-local `review-scope.json` beside the gates directory. Until the CLI learns a PR destination during publication, catch-up or watch, this commit anchors the candidate inventory, including direct trunk work. When several PRs match a reused branch, an open PR takes priority. If all are closed, the most recently updated one supplies the observed destination. A known open PR uses the merge base of HEAD and the locally available target tip, including release targets. Observed retargets replace that destination. Older provider updates cannot overwrite a more recent observation. On observed merge or closure keep the last resolved comparison point. When the first observation is terminal, retain the destination and disclose the missing pre-closure base. Use the activation fallback because the current target may already contain the change. PR baseline discovery uses local Git data and previously observed destinations without fetching or querying GitHub. Configured compliance checks may separately query repository visibility, and reviewers retain their usual provider access. Missing history is disclosed and reviewers must block if local evidence cannot establish material coverage.

When a reliable base is available the inventory includes committed paths. It also lists staged and unstaged edits and nonignored untracked paths. Committed, staged and unstaged deletions remain listed in their respective sections so reviewers can inspect the removed content in local history. Renames expose both paths. In stealth checkouts, source paths under `changes/` remain reviewable because workflow state lives externally. Use the brief to investigate relevant earlier work and unchanged dependencies beyond this inventory. Each assignment checks the whole outcome afresh. Three ready assessments per changed member and any workspace coordination must agree on one snapshot. A blocked or incomplete result takes precedence over needs work. Provider failures cannot authorize a gate.

## Evidence for guarded completion

Follow the [guarded completion procedure](storage-modes.md#guarded-agent-completion) to assess and close an active brief. Embedded guarded completion preserves the active gate records in `changes/done/<brief-id>/gates/`, including `brief-review.json` and `implementation-review.json`. The done archive also retains the completion receipt and the supporting documentation pass when present.

Managed implementation review starts a new attempt in `completion.json` beside the active gates directory. Embedded mode keeps it in `changes/current/` and guarded finish copies it to `changes/done/<brief-id>/`. In stealth and workspace modes the receipt stays in machine-local execution state. A failed, interrupted or superseded attempt cannot supply sign-off. The command records a ready independent verdict after checking the final inputs and any [required documentation pass](documentation-map.md#reviews) on the same snapshot. The owner still marks the implementation gate clean with that reviewer ID. Legacy gates remain readable and require a new independent review before guarded completion. The gate command also enforces [applicable review policies](storage-modes.md#opt-into-compliance) before recording sign-off.

The receipt binds the target, active revision, execution, workspace, artifacts and substantive workbook evidence. For an active workspace brief, the coordinator supplies the workbook approval and delivery evidence, and the coordinated verdict retains the verification assignments and documentation evidence when that pass is required. The coordinator ID binds both the completion receipt and the implementation gate. Embedded activation can supply the start time and branch after the queued review. Even an optional workbook needs an implementation entry and independent approval for agent finish. The exact “Ready sign-off” acknowledgement is excluded only as the last substantive entry. See the [external review workflow](external-review.md#workflow) for feedback and triage.

## Representation

A missing `schema_version` identifies the legacy representation. Other version values are unsupported and fail closed. Legacy workspace entries are strings:

```json
{
  "workspace_files": {
    "example_service/api.py": "<existing fingerprint>"
  }
}
```

New writes use version 2 and algorithm-labelled entries:

```json
{
  "schema_version": 2,
  "workspace_files": {
    "example_service/api.py": {"sha256": "<same existing fingerprint>"},
    "vendor/submodule": {"sha256": "<existing gitlink fingerprint>"},
    "@execution": {"sha256": "<existing execution fingerprint>"},
    "@workflow": {"sha256": "<existing prompt fingerprint>"},
    "@head": {"git_commit": "<existing Git commit ID>"}
  }
}
```

The placeholders above describe values, not valid digests. SHA-256 values are 64 lowercase hexadecimal characters. Git identities use the existing Git object-ID contract (40 or 64 lowercase hexadecimal characters, excluding the all-zero identity). `@execution`, `@workflow` and `@head` retain their existing stealth meanings; embedded files bearing those names remain ordinary SHA-256 file fingerprints. Each version 2 entry has exactly its documented label; a Git identity is never labelled SHA-256, even when it has 64 characters. Top-level fields such as `target_hash`, `active_brief_hash` and `workspace_fingerprint` retain their existing representations. Duplicate JSON members, non-standard constants such as `NaN`/`Infinity`, non-finite numbers, and excessive nesting (64 container levels or more) are rejected with a record diagnostic rather than aborting status or migration.

The `sha256` label identifies the algorithm, not a plain file-byte checksum. Regular-file fingerprints hash the user-executable flag (`b"1"` or `b"0"`), a NUL byte and contents. Symlinks hash link text with the same executable-state prefix. Gitlinks preserve their indexed commit, initialized/uninitialized state, initialized checkout HEAD and recursive child fingerprints. Workspace aggregation still uses the original ordered path and raw-value inputs, including stealth metadata. Encoding a record does not recompute or alter these inputs or any digest.

Invalidated records can remain as small as `{"schema_version": 2, "gate": "implementation-review", "readiness": "invalidated", "reason": "withdrawn", "recorded_at": "<original time>"}`. Incomplete records keep missing evidence missing. Neither versioning nor migration makes such a record ready. Readers validate fields that are present and normalize entries before freshness comparison and added/changed/removed diagnostics. Unsupported versions report `record_schema_unsupported`; malformed evidence reports `record_invalid` with record-path and problem details. Neither result is a fresh review. Valid non-ready and incomplete records retain their normal `not_ready` or `record_outdated` meaning.

## Operator procedure

1. Upgrade all readers and writers sharing storage to at least 0.2.0. A migration is optional for continued use of legacy reviews, but new gate writes already use version 2.
2. Preview the selected project's entire sync operation with `agent-flow agent sync --dry-run`. Storage selection remains after `agent`, for example `agent-flow agent --home ~/work --mode stealth sync --dry-run`. Operator root syntax remains `agent-flow sync --dry-run` with root storage options before the command.
3. Run the same command without `--dry-run`. Sync performs its normal maintenance and automatically migrates supported gate records on a best-effort basis. It prints each record outcome and totals. Partial conversion produces warnings, not a migration-induced nonzero exit status or a workflow prerequisite. Other fatal sync errors still fail normally.
4. Inspect warnings and retry sync when convenient. Each record replacement is atomic, retains permissions and checks that evidence has not changed during conversion. Upgraded gate writers and migration coordinate with a native lock on the stable parent directory, held across the comparison and replacement; migration skips a busy directory with a warning. These locks create no workflow artifacts and dry-run does not acquire them. Direct file edits and older binaries do not participate in that protocol, which is another reason to upgrade all writers first. An interrupted run leaves each record original or fully converted; repeated sync leaves current record bytes untouched. No review evidence is recalculated to make a failed or stale review pass.

Dry-run performs no writes, creates no directories and does not alter configuration, ignore entries, retired installation files or queued-gate locations. It previews that existing maintenance as well as gate conversion. Discovery and read/write failures are reported explicitly; an inaccessible subtree has unknown coverage rather than an invented record count. No-record projects need no special repair. A partial migration leaves usable legacy reviews available, and unrelated work can continue. A malformed record still cannot satisfy its affected gate; that is the ordinary evidence rule, not a global migration blocker.

Embedded discovery is bounded to `changes/current/gates/*.json`, `changes/briefs/.gates/*.json`, `changes/done/*/gates/*.json` and `changes/archived/*/*/gates/*.json`. It does not search saved JSON/log artifacts. Stealth discovery stays in the selected project's machine-local state: `brief-gates/*.json`, `executions/*/gates/*.json` and `checkouts/*/*/gates/*.json`, including records for completed or abandoned attempts. It neither selects those executions nor imports their verification. Stealth has no supported gate archive in the external work repository; portable artifacts, other projects and verification available only on other machines remain untouched. Symlinks escaping these storage boundaries are rejected and reported.

Conversion preserves all original review evidence, including reviewer identity, time, readiness/invalidation fields, target and target digest, active-brief digest, workspace entries, aggregate fingerprint and unrelated fields. It does not approve work, change brief/execution status, move historical records or mutate Git. Existing sync maintenance, including its older queued-brief relocation rule, still applies independently.

Historical gate files can themselves be fingerprinted by a later review. Migrating those files legitimately changes the later review's workspace and can make it stale. Sync preserves that later review's original evidence and lets normal freshness diagnostics report the change. Do not silently refresh it to avoid the stale result.

`Project.sync()` keeps returning the same `Project`, including after partial gate conversion. Partial migration emits `agent_flow.gate_records.GateMigrationWarning`; its `report.entries` provides each path, outcome and reason, and `report.totals` separates migrated, current, failed and discovery-failed counts. Capture this warning to inspect failures. No migration-specific exception or completion flag blocks further operations. Existing fatal sync exceptions retain their behavior.

## Scoped reader compatibility

Version 2 describes the record encoding. Mixed readers with and without scoped configuration support are incompatible for registered stealth projects.

Registered stealth records, including workspace member records, use the same queued paths and version 2 encoding. They include `configuration_contexts` with the effective settings hash and local context per member. Scoped brief `target_hash` binds the brief digest to the ordered effective hashes so file-only readers reject it. A scoped reader requires a fresh review for earlier registered records without comparable evidence. Sync cannot supply that evidence. Embedded and explicit complete-file briefs retain file-only hashes.

Registered stealth gates compare effective settings. A changed effective value reports `configuration_changed` for brief reviews and `workspace_changed` with an `@configuration` entry for implementation reviews. Moving the same values between layers or editing an unrelated checkout leaves the hash unchanged. Configuration previews estimate the effect on local records as stale, unaffected or unavailable. Records without comparable context and inaccessible checkouts have unavailable impact. The full gate check still verifies its target and any implementation evidence.

## Scanner acceptance

The [fixture metadata](../tests/fixtures/gate-records/provenance.json) records the scanner version, configuration checksum and expected baseline. The [fixture](../tests/fixtures/gate-records/fingerprints.json) uses anonymized paths and preserves the 20 original fingerprint values. Historical gate records retain their original digests after the scanner configuration was renamed to `betterleaks.toml`. The archived records document earlier reviews and do not certify the edited files.

Run the real scanner acceptance test with `BETTERLEAKS_BIN=/absolute/path/to/betterleaks uv run --active pytest tests/test_gate_scanner.py`; the binary must report exactly 1.8.1. Without that explicit prerequisite the test skips with a reason; a fake scanner cannot satisfy this proof. The test reproduces 18 `generic-api-key` and two `new-relic-user-api-id` findings on legacy evidence, checks zero on converted evidence, and verifies both rules still detect the same non-secret fingerprint values placed in credential contexts elsewhere in gate JSON and ordinary code/config files. It enables no provider validation, exclusions, inline ignores or rule weakening. Scanner installation is not a runtime prerequisite for agent-flow.
