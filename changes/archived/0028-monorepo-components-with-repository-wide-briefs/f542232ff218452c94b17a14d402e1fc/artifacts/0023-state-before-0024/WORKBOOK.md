---
agent_flow_cli_version: "0.1.0"
---
# Workbook

## Current understanding

## Decisions

## Files and areas inspected

## Implementation log

## Verification

## Follow-ups

## Workflow learnings

- Missing docs:
- Missing tests:
- Repeated ambiguity:
- Suggested project hook:
- Suggested prompt improvement:
### 2026-09-27T20:20:21+02:00 - implementation: Per-brief review records

<!-- agent-flow:structured-entry -->



#### What Changed

Queued brief reviews now use one record per brief under `changes/briefs/.gates/`, keyed by the brief file name. The gate commands select that record for a queued target and keep the current change's existing gate path for a current or omitted target. `start` requires the selected fresh record, moves it unchanged into the current change, and preserves the queued record if startup fails. A late failure rolls back new workflow files and the queued brief while keeping any completed Git branch result. `sync` migrates a legacy queued record without overwriting a newer one, maintains the `.gitignore` entry, and `doctor` reports missing ignore and orphaned record warnings. `agent config help` now names both managed ignore entries. The implementation fingerprint excludes `.gates` even when Git reports a record as tracked; an explicitly targeted queued record retains the separate target hash. The source sync rebuilt `.agent-flow/agent-flow.pyz`.

#### Canonical And Brief Alignment

Read the active 0023 brief, `docs/contact-surfaces.md`, `docs/testing.md`, `docs/prompt-workflow-philosophy.md`, the gate/start/sync code, and existing subprocess tests. The user chose filesystem rollback for late `start` failures, preserving existing Git branch side effects, explicit current-target status as stale until reviewed, and a fail-and-preserve collision rule. Independent brief review `01a0e415-95c0-7a53-a867-581601fcb842` reported `ready` with no findings, and its gate was fresh before start. The user authorized archiving completed 0022 and activating 0023 through the workflow API without Git branch mutation; both transitions are complete.

#### Tests And Verification

The focused subprocess suite uses disposable projects and the embedded local CLI. Scenario accounting follows the active brief's Behavioral Test Scenarios in order:

- 1. Two queued records remain fresh and A starts: `test_queued_reviews_stay_independent_and_started_record_moves`.
- 2. A's bytes move, B remains, and `agent status` is fresh: `test_queued_reviews_stay_independent_and_started_record_moves`.
- 3. Explicit current-target status is stale while omitted-target status stays fresh: `test_queued_reviews_stay_independent_and_started_record_moves`.
- 4. `finish` archives the moved record: `test_finish_archives_the_moved_brief_review_record`.
- 5. Marking the active brief writes the current gate: `test_queued_reviews_stay_independent_and_started_record_moves`.
- 6. Missing queued record prevents start: `test_missing_or_failed_start_keeps_queued_record`.
- 7. Git branch failure leaves the queued record intact: `test_missing_or_failed_start_keeps_queued_record`.
- 8. Late workbook failure rolls back files and brief, preserves the queued record and a fake Git branch result: `test_late_start_failure_rolls_back_current_files_and_queued_brief`.
- 9. Current record collision preserves both records and skips the branch step: `test_start_preserves_existing_current_gate_and_queued_gate`.
- 10. Editing A stales only A: `test_edit_invalidate_and_invalid_targets_are_scoped`.
- 11. `agent validate brief-review` reports two fresh briefs and only edited A stale: `test_edit_invalidate_and_invalid_targets_are_scoped`.
- 12. Targeted invalidation affects only A: `test_edit_invalidate_and_invalid_targets_are_scoped`.
- 13. Malicious frontmatter id cannot move the record outside `.gates`: `test_queued_record_name_comes_from_file_and_rejects_alias`.
- 14. Targets outside the accepted brief paths fail without a write: `test_edit_invalidate_and_invalid_targets_are_scoped` and `test_queued_record_name_comes_from_file_and_rejects_alias`.
- 15. Legacy migration is idempotent and permits start: `test_sync_migrates_only_unclaimed_queued_record_and_doctor_warns` and `test_start_succeeds_after_sync_migrates_legacy_record`.
- 16. Migration preserves an existing destination and the legacy record: `test_sync_migrates_only_unclaimed_queued_record_and_doctor_warns`.
- 17. Current-change and nonqueued legacy targets stay in place: `test_sync_leaves_legacy_record_for_current_or_nonqueued_target`.
- 18. Subprocess `init` and `sync` add the ignore entry, and doctor warns with `ok` true when management is off and the entry is missing: `test_cli_init_lists_queued_review_gate_in_gitignore` and `test_sync_migrates_only_unclaimed_queued_record_and_doctor_warns`.
- 19. Orphaned record warning names the record and keeps `ok` true: `test_sync_migrates_only_unclaimed_queued_record_and_doctor_warns`.
- 20. Marking a queued record with ignore management off leaves the implementation gate fresh: `test_brief_gate_files_do_not_stale_implementation_review`.
- 21. The same test's Git fake reports the record as tracked, and the implementation gate stays fresh: `test_brief_gate_files_do_not_stale_implementation_review`.
- 22. An implementation gate explicitly targeting the queued JSON stales with `target_changed` when that JSON is rewritten, preserving the separate target hash from 0022: `test_explicit_queued_record_target_stales_after_review_update`.
- 23. `agent config help` names both managed ignore entries: `test_sync_migrates_only_unclaimed_queued_record_and_doctor_warns`.

A further finish-then-start regression in `test_finish_archives_the_moved_brief_review_record` covers the current gate directory being absent after `finish`. The focused test failed with `FileNotFoundError` before the directory fix and passed after it. `uv run --active pytest -q`: 383 passed, 54 warnings. Ruff check with `--fix`, Ruff format, brief validation, workbook validation, artifact validation, and `git diff --check` passed.

#### Surprises And Struggles

The repository still had 0022 active, so the approved workflow transition archived it before starting 0023. The first real 0023 start hit a missing current gate directory left by `finish`; its rollback restored the queued brief and kept its review gate fresh. A disposable finish-then-start test reproduced the error, the directory creation fixed it, and the second start succeeded. Source `sync` rebuilt the local embedded artifact but printed a warning that the optional global `uv tool` refresh failed because of a tunnel error.

#### Workflow Learnings

The finish-then-start boundary matters because fresh project setup creates `changes/current/gates/`, while `finish` recreates only `changes/current/`. The workflow now creates the destination directory at the move and removes an empty directory on rollback if it created one. Per-brief records must stay outside the implementation fingerprint even if Git reports them as tracked.

#### Follow-Ups

No implementation follow-up. The optional global tool refresh can be retried when its tunnel is available; the repository-local CLI and embedded artifact are current.

### 2026-09-27T20:30:57+02:00 - review: Implementation review iteration 1

<!-- agent-flow:structured-entry -->



#### Review

Configured independent read-only implementation reviewer `01a0e41a-fa70-74a2-ad25-16febf831fd5` reported `needs work` in iteration 1.

#### Findings

Blocking test gaps: Scenario 9's current-record collision test does not assert that Git was never called; Scenario 14's invalid-target test does not assert that no files were written outside the queued-record directory. The reviewer reported no implementation defect.

#### Scope Notes

The reviewer labelled its decision not to rerun the suite `pre-existing-non-blocking`. It confirmed the brief, workbook, artifact, and diff checks, and that the embedded CLI and workflow modules match source. The owner recorded 383 full-suite tests and Ruff checks passing before this review.

### 2026-09-27T20:32:03+02:00 - review-resolution: Resolve iteration 1 test gaps

<!-- agent-flow:structured-entry -->



#### Dispositions

Both findings are valid test coverage gaps under active brief Scenarios 9 and 14. The code path already satisfies the contract, so no production edit is needed. The reviewer's scope note about not rerunning tests needs no code action.

#### Changes

In `tests/test_per_brief_review_records.py`, the collision test now supplies a fake Git executable that records every call and asserts the call log is absent. The invalid-target test snapshots every file path and byte content in the disposable project before and after all rejected `mark-clean` and `invalidate` commands, proving they wrote nothing anywhere in that project. No other file changed in this resolution besides this workbook entry.

#### Verification

Both focused subprocess tests passed (`2 passed`). `uv run --active pytest -q`: 383 passed, 54 warnings after the test changes. Required Ruff check with `--fix` and Ruff format passed with no edits; workbook validation and `git diff --check` passed.

### 2026-09-27T20:41:30+02:00 - review: Implementation review iteration 2

<!-- agent-flow:structured-entry -->



#### Review

Configured independent read-only implementation reviewer `01a0e425-f0bd-7031-85d2-8e89b000c860` reported `needs work` in iteration 2.

#### Findings

P2: when an implementation-review gate explicitly targets a queued brief review JSON record, marking that brief clean changes the explicitly targeted file and stales the implementation gate despite the workspace fingerprint exclusion. The reviewer also identified missing coverage for that exact target configuration.

#### Scope Notes

The reviewer labelled its decision not to rerun tests `pre-existing-non-blocking`, confirmed brief/workbook/artifact/diff checks, and treated the authorized 0022 archive as context rather than 0023 scope. Its finding concerns how the active brief's absolute wording interacts with the pre-existing separate target hash.

### 2026-09-27T20:55:18+02:00 - review-resolution: Resolve iteration 2 target-hash contract

<!-- agent-flow:structured-entry -->



#### Dispositions

The reviewer’s P2 observation reproduced, but the proposed interpretation of 0023’s absolute “never stale” wording conflicts with the existing 0022 contract: an explicitly targeted file is separately hashed even when excluded from the workspace fingerprint. Active 0023 also names changing the implementation gate beyond the `.gates` fingerprint exclusion as a non-goal. Preserve that established target-hash behavior and clarify 0023’s guarantee. The missing exact-target test is valid and now covered. A fresh brief review of the clarification found one additional configuration-help documentation gap, which is resolved in source and brief text. Independent active-brief reviewer `01a0e436-1e34-7672-9ad0-c6997cd2523e` then reported `ready` with no findings, and the current brief gate is fresh.

#### Changes

`tests/test_per_brief_review_records.py` now exercises an implementation gate explicitly targeting a queued JSON record; the test failed with `QUALITY_GATE_REQUIRED` under the old absolute expectation and now asserts `target_changed` and no workspace changes. `changes/current/CHANGE.md`, the matching queued 0023 brief, and `docs/prompt-workflow-philosophy.md` state the fingerprint exclusion and explicit-target exception together. `agent_flow/config.py` now describes both `changes/current/` and `changes/briefs/.gates/` in `agent config help`; the same subprocess test file verifies that wording after first failing against the old text. The brief now lists the `configuration` contact surface and scenario. Source sync rebuilt `.agent-flow/agent-flow.pyz`. No implementation-gate hashing code changed.

#### Verification

The explicit-target and config-help focused tests pass. `uv run --active pytest -q`: 384 passed, 54 warnings after these changes. Ruff check with `--fix` and Ruff format passed for the edited Python files. The active brief validates mechanically, the repository-local `agent config help` shows both paths, and the clean active-brief gate is fresh.

### 2026-09-27T21:05:25+02:00 - review: Implementation review iteration 3

<!-- agent-flow:structured-entry -->



#### Review

Configured independent read-only implementation reviewer `01a0e439-9a90-7863-a117-edc6fd429e33` reported `needs work` in iteration 3 and found no implementation defect or canonical mismatch.

#### Findings

Blocking test gaps: Scenario 6 does not assert that missing-record `start B` leaves B and the current brief unchanged; Scenario 12 does not assert that B still reports a fresh gate after A is invalidated.

#### Scope Notes

The reviewer labelled its decision not to rerun the suite `pre-existing-non-blocking`; it confirmed the active brief, workbook, artifact, and diff checks and noted the implementation gate remains `no_record` until a ready review is recorded.

### 2026-09-27T21:06:19+02:00 - review-resolution: Resolve iteration 3 scenario assertions

<!-- agent-flow:structured-entry -->



#### Dispositions

Both findings are valid test gaps under active brief Scenarios 6 and 12. The production behavior already matches the brief; no implementation code change is needed. The reviewer's note about not rerunning the suite requires no code action.

#### Changes

`tests/test_per_brief_review_records.py` now snapshots B's queued brief before a missing-record start attempt and asserts it, A's review record, and the absence of a current brief afterward. The targeted invalidation test now asserts B's gate still reports `QUALITY_GATE_FRESH` after invalidating A. The successful A-start test also asserts B's review record bytes are untouched and that reviewing the current brief makes explicit current-target status fresh. The config test asserts disabled management leaves `.gitignore` byte-for-byte unchanged during `sync`. This workbook entry records the disposition.

#### Verification

The two finding-specific subprocess tests plus the A-start and disabled-management tests passed (`5 passed`). `uv run --active pytest -q`: 384 passed, 54 warnings on the final edited files. Ruff check with `--fix` and Ruff format passed with no edits; workbook, artifact, and diff checks passed.

### 2026-09-27T21:20:29+02:00 - review: Implementation review iteration 4

<!-- agent-flow:structured-entry -->



#### Review

Configured independent read-only implementation reviewer `01a0e44b-178d-7ee3-9032-3c2ebeee74a8` reported `needs work` in iteration 4 and found no runtime defect.

#### Findings

Blocking test gap: Scenario 18 asserts the new ignore entry after `Project.init` and subprocess `sync`, but does not invoke `agent-flow init` through a subprocess in a fresh project and assert the entry there. The existing CLI init test lacks this assertion.

#### Scope Notes

The reviewer treated the authorized 0022 archive as context, left the implementation gate unchanged under its read-only contract, and confirmed the brief, workbook, artifact, and diff checks. It did not rerun the owner-reported 384-test suite.

### 2026-09-27T21:22:41+02:00 - review-resolution: Resolve iteration 4 init coverage

<!-- agent-flow:structured-entry -->



#### Dispositions

The finding is a valid subprocess coverage gap under active brief Scenario 18 and `docs/testing.md`. The implementation already adds the ignore entry during `init`, so no production fix is needed. The reviewer's read-only scope notes require no action.

#### Changes

`tests/test_per_brief_review_records.py` now launches the source `agent-flow init` command as a subprocess from a disposable project directory using the managed test interpreter, disables agent launch and AGENTS.md mutation, and asserts that `.gitignore` contains both `changes/current/` and `changes/briefs/.gates/`. The implementation workbook's Scenario 18 mapping now names this test alongside the embedded subprocess `sync` test.

#### Verification

The focused subprocess init test passed (`1 passed`). `uv run --active pytest -q`: 385 passed, 54 warnings after the new test. Ruff check with `--fix` and Ruff format passed with no edits; workbook, artifact, and diff checks passed.

### 2026-09-27T21:31:29+02:00 - review: Implementation review iteration 5

<!-- agent-flow:structured-entry -->



#### Review

Configured independent read-only implementation reviewer `01a0e454-b26f-7343-835e-69f8723dc8ab` reported `ready` in iteration 5.

#### Findings

No findings. No test gaps.

#### Scope Notes

The reviewer labelled the missing clean implementation record and its decision not to rerun tests or Ruff `pre-existing-non-blocking`. It inspected the scenario-mapped subprocess tests, confirmed the workbook records 385 passing tests and Ruff, and validated the brief, workbook, artifacts, and diff. It left gate records unchanged under its read-only instructions.

### 2026-10-01T20:52:26+02:00 - implementation: Brief 0024 contract and scope

<!-- agent-flow:structured-entry -->

#### What Changed

Invocation explicitly targets changes/briefs/0024-agent-help-single-page-reference.md; current metadata still identifies completed prior scope 0023. Read both briefs and validated 0024 successfully. Implement 0024 without changing branches or current change metadata. Preserve existing files and use an explicit 0024 target for the independent implementation review. Scope: generated single-page command help, leaf help metadata, removal of three duplicate commands, brief id/slug gate-status lookup, canonical docs, and subprocess coverage.

#### Canonical And Brief Alignment

Explicit invocation contract is brief 0024; current 0023 metadata is preserved.

#### Tests And Verification

Brief 0024 validates with no errors or warnings; implementation verification follows.

#### Surprises And Struggles

Current metadata names 0023 while this user request explicitly targets 0024.

#### Workflow Learnings

Use the explicit 0024 review target; preserve existing current-change files and Git state.

#### Follow-Ups

Complete brief 0024, verification, and independent review.

### 2026-10-01T21:06:23+02:00 - implementation: Brief 0024 implementation and scenario coverage

<!-- agent-flow:structured-entry -->


#### What Changed

Added cli_help.py with a command-tree-generated single-page reference, shared leaf argument/option rendering, preserved example lines, and untruncated group descriptions. Added descriptions, help, examples, JSON keys, and defaults across agent commands. Removed agent gate review, agent alignment-review, and agent validate brief-review; retained review brief/implementation/alignment and the human alignment-review command. Gate status resolves queued/current brief ids or slugs only for brief-review, with existing paths first and active current metadata ahead of its remaining queued source. Updated canonical help guidance and contact-surface command names; ported removed-command tests. Existing package prompts already use the kept commands, so no prompt sequencing or templates changed.

#### Canonical And Brief Alignment

The explicit user invocation targets brief 0024; the existing current metadata names 0023. This entry records the user-authorized 0024 contract and review target while preserving prior workflow state. The explicit user scope takes precedence over generic prompt assumptions about current metadata. Brief 0024 validates with no errors or warnings.

#### Tests And Verification

Behavioral scenarios 1-4 and 7 are covered directly by test_single_page_matches_every_leaf_and_enforces_help_contract for both installed and source CLI entrypoints, including all option/argument entries, descriptions, examples, exact leaf/page equality, prompt modes, removal, and JSON help. Scenario 5 is covered directly by test_group_listings_keep_full_descriptions. Scenario 6 by test_json_keys_match_actual_active_change_outputs. Scenario 9 by test_current_without_change_documents_empty_object. Scenarios 8, 10, and 11 by test_status_resolves_only_queued_and_current_briefs_and_prefers_paths, also covering active ids/slugs, path collisions, and other-gate path-only behavior. Scenario 12 by test_duplicate_commands_are_removed. Scenario 13 by the executed provider-fake test_reviews tests for brief/implementation and alignment (Codex and Claude), preserving JSON and transcript contracts. Focused help tests pass: 9; migrated alignment error tests pass: 12. Full suite is running; Ruff lint and format checks pass. Mypy reports two pre-existing workflow.py errors at lines 638-639; checking git show HEAD:agent_flow/workflow.py independently reproduces the same errors, with no new errors in edited production files. No scenario is unfinished or marked not applicable.

#### Surprises And Struggles

Start retains a queued source brief after moving its review record, so current metadata must take precedence for id/slug lookup. A focused test exposed this and passes after the fix. A focused failing rendered-help assertion reproduced duplicate argument entries in Options; options now render only Click options. Disposable tests use a Git file-inventory fake, not repository mutation.

#### Workflow Learnings

Source sync refreshed the local embedded CLI. Its optional global-tool refresh failed with a tunnel error; local sync completed successfully. No Git mutation occurred.

#### Follow-Ups

No unfinished 0024 scope. Independent implementation review remains required.

### 2026-10-01T21:06:46+02:00 - implementation: Brief 0024 final verification

<!-- agent-flow:structured-entry -->

#### What Changed

Completed the brief 0024 command-help and cleanup scope.

#### Canonical And Brief Alignment

Canonical CLI-help guidance and kept contact-surface commands match brief 0024.

#### Tests And Verification

Full suite passed: uv run --active pytest tests -n 4 -q reported 470 passed, 1 skipped. After final argument/help rendering corrections, all 9 focused subprocess help tests passed again. Ruff lint and format checks passed; only the two reproduced baseline mypy errors remain. Final source sync refreshed local assets but its optional global refresh encountered blocked pypi.org outbound access, after a prior tunnel-error warning. The local embedded CLI remains available and is the review entrypoint.

#### Surprises And Struggles

Two baseline mypy errors were reproduced independently from the committed workflow.py.

#### Workflow Learnings

The local embedded CLI refreshed; optional global refresh remains unavailable due to outbound access.

#### Follow-Ups

No unfinished brief 0024 implementation scope; independent review must finish before gate recording.


### 2026-10-01T21:19:34+02:00 - review: Brief 0024 implementation review iteration 1

<!-- agent-flow:structured-entry -->



#### Review

#### Findings

#### Scope Notes

