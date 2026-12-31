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
### 2026-09-27T16:10:04+02:00 - implementation: PennyBird migration readiness implementation

<!-- agent-flow:structured-entry -->



#### What Changed

Implemented the 0022 migration contract in the Git adapter, workflow/config/brief models, prompt templates, canonical prompt policy, and subprocess tests. The implementation gate now fingerprints Git-visible files and prompt overrides, records an independent active-brief hash, and explains stale or unfingerprintable state. Change paths are fixed under `changes/`; retired path settings warn without moving old files; app briefs require `Current Behavior`; visual moments are opt-in; workbook entries have kind-specific sections; and implementation/review prompts include the PennyBird completion and review rules. `sync` rebuilt `<project-root>/.agent-flow/agent-flow.pyz`. The completed 0021 change was archived through `finish` before 0022 started; start used the workflow API with branch creation disabled, so Git state was not mutated.

#### Canonical And Brief Alignment

Read the active 0022 brief, [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md), `docs/contact-surfaces.md`, `docs/testing.md`, the existing workflow and prompt sources, and queued brief 0016. The user chose actionable check/handle requests during ongoing implementation and separate target hashing even for excluded paths. Investigation-only requests remain read-only under `AGENTS.md`. The independent brief reviewer reported `ready` with no findings (id `01a0e32e-d3e1-7c50-8197-3c5b7f43e189`); its gate is fresh. The implementation stays within the six requested parts and leaves PennyBird's external history untouched.

#### Tests And Verification

`uv run --active pytest -q`: 369 passed, 54 warnings. `uv run --active pytest tests/test_migration_readiness.py -q`: 22 passed. Ruff check with `--fix` and Ruff format passed on all edited Python files with no further edits. `agent validate brief changes/current/CHANGE.md` and the clean brief gate passed. Scenario accounting below follows each subsection's order in the active brief; each is covered directly unless marked as the same executed code path.

- Gate freshness 1: tracked source change, changed-path list, and `agent status` mirror: `test_embedded_gate_tracks_workspace_and_ignores_generated_state`.
- Gate freshness 2: both fresh gate objects expose null reason and changes: implementation case in `test_embedded_gate_tracks_workspace_and_ignores_generated_state`, brief-review case in `test_embedded_fixed_layout_finish_does_not_move_old_history`; same `gate_status` result shape.
- Gate freshness 3: added untracked and removed tracked paths: `test_embedded_gate_tracks_workspace_and_ignores_generated_state`.
- Gate freshness 4: executable bit: `test_embedded_gate_tracks_executable_symlinks_overrides_and_old_records`.
- Gate freshness 5: ignored output, workbook, other current file, and sync rebuild stay fresh: `test_embedded_gate_tracks_workspace_and_ignores_generated_state`.
- Gate freshness 6: tracked ignored-pattern file remains fingerprinted: `test_embedded_gate_tracks_workspace_and_ignores_generated_state`.
- Gate freshness 7: ignored prompt override add is direct in `test_embedded_gate_tracks_executable_symlinks_overrides_and_old_records`; edit and remove use the same executed file hash and set-difference paths.
- Gate freshness 8: active brief target change: `test_embedded_gate_tracks_executable_symlinks_overrides_and_old_records`.
- Gate freshness 9: workbook, other current file, and CLI as explicit targets: `test_explicit_target_changes_stale_gate_even_when_workspace_excludes_it`.
- Gate freshness 10–11: fingerprinted target takes workspace precedence, while separately hashed active brief stales a source target: `test_embedded_gate_reports_workspace_change_for_fingerprinted_target`.
- Gate freshness 12: state transition in `agent status`: `test_embedded_gate_tracks_workspace_and_ignores_generated_state`.
- Gate freshness 13: `no_record` and `not_ready`: `test_embedded_gate_tracks_workspace_and_ignores_generated_state`.
- Gate freshness 14: Git failure before record and after a clean record: `test_embedded_gate_reports_git_failure_without_record` and `test_embedded_gate_reports_git_failure_after_clean_record`; non-repository and unavailable Git use the same adapter failure path.
- Gate freshness 15: unreadable file: `test_embedded_gate_reports_unreadable_fingerprinted_file`.
- Gate freshness 16: missing-target and directory symlinks: `test_embedded_gate_tracks_executable_symlinks_overrides_and_old_records`.
- Gate freshness 17: old record: `test_embedded_gate_tracks_executable_symlinks_overrides_and_old_records`.
- Layout 1: mixed-width queued files and three-digit output: `test_embedded_paths_numbering_and_retired_settings`.
- Layout 2–3: mixed-width archive folder and mixed-width brief identity validation: `test_embedded_numbering_reads_mixed_width_archive_folders`.
- Layout 4: old done directory ignored, new 0001 brief, and doctor warning: `test_embedded_fixed_layout_finish_does_not_move_old_history` plus `test_embedded_paths_numbering_and_retired_settings`.
- Layout 5: old queued and active directories ignored without touching old files: `test_embedded_retired_brief_and_current_paths_are_ignored`.
- Layout 6: finish archives under fixed done directory: `test_embedded_fixed_layout_finish_does_not_move_old_history`.
- Layout 7–9: retired-setting warnings, config validation/help, unchanged sync config, and configure/init-config guidance: `test_embedded_paths_numbering_and_retired_settings` and `test_embedded_prompts_keep_moments_optional_and_enforce_review_rules`.
- Briefs and prompts 1–2: app `Current Behavior` requirement and template position: `test_embedded_app_brief_requires_current_behavior`; python-lib stays on its unchanged required-slot path.
- Briefs and prompts 3–5: implementation and review rules across four flavors, Swift build and Xcode membership, and app UI contact wording: `test_embedded_prompts_keep_moments_optional_and_enforce_review_rules`.
- Visual moments 1: config help, validation, and sync persistence: `test_embedded_paths_numbering_and_retired_settings` and `test_embedded_visual_moments_and_workbook_sections` use the same config load/render path.
- Visual moments 2–3: absent and empty instruction remove guidance and requirements: `test_embedded_prompts_keep_moments_optional_and_enforce_review_rules` and `test_embedded_empty_visual_instruction_disables_moment_requirements`.
- Visual moments 4–5: configured capture and review guidance, including `review-brief` uniqueness and screenshot description: `test_embedded_visual_moments_and_workbook_sections`.
- Visual moments 6–8: duplicate/invalid/malformed slug, missing registration, and missing screenshot: `test_embedded_visual_moments_and_workbook_sections`; extra invalid spelling examples follow the same executed slug regex path.
- Workbook 1–3: section headings for all structured kinds, incomplete latest entries, filled entries, unstructured and legacy entries: `test_embedded_workbook_kinds_and_legacy_entry` and `test_embedded_visual_moments_and_workbook_sections`.

#### Surprises And Struggles

The initial active change was completed 0021, so `finish` archived it before 0022 could start. Repeated brief reviews exposed ambiguous PR authority and target exclusion semantics; the user resolved those decisions. The managed `uv` wrapper intermittently rejected the first offline sync attempt on a PyPI allowlist check; immediate retries succeeded without host execution. An initial prompt assertion used different wording than the rendered rule; the assertion was corrected and the focused suite passed.

#### Workflow Learnings

Brief review caught behavior conflicts that mechanical validation could not, including the queued 0016 PR policy. Explicit target hashing and active brief hashing need separate coverage because both can sit outside the workspace fingerprint. The managed workbook can document direct and same-path scenario coverage without adding fixtures for every wording variant.

#### Follow-Ups

None for 0022. PennyBird's repository migration remains a separate change, as the brief specifies.

### 2026-09-27T16:23:53+02:00 - review: Implementation review iteration 1

<!-- agent-flow:structured-entry -->



#### Review

Configured read-only implementation reviewer `01a0e337-9583-7862-8f87-4842f558cd09` reported `needs work` in iteration 1.

#### Findings

P2: an executable-bit-only change to an excluded explicit target such as `<project-root>/.agent-flow/cli.sh` can leave the implementation gate fresh because the separate target hash currently uses content-only `hash_file()`. The reviewer also identified missing regression coverage for that case.

#### Scope Notes

The reviewer labelled its decision not to rerun the suite `pre-existing-non-blocking`; the workbook records 369 full-suite and 22 focused tests passing before this finding. Brief, workbook, and artifact validators passed during review. No other actionable scope notes were reported.

### 2026-09-27T16:29:10+02:00 - review-resolution: Resolve iteration 1 target mode finding

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the P2 finding against active brief part 1 and its file-hash contract. A focused subprocess test first failed with `reason: null` after changing only the executable bit of an excluded explicit target. The missing test gap is resolved by that regression test and an active-brief mode case. The reviewer's note about not rerunning the suite required no code action.

#### Changes

`agent_flow/workflow.py` now hashes implementation-gate targets and the active brief through the content, executable-bit, and symlink-aware file path used by the workspace fingerprint; brief-review target hashing stays unchanged. `tests/test_migration_readiness.py` adds an excluded embedded-CLI target mode regression and active-brief mode coverage. `sync` rebuilt `<project-root>/.agent-flow/agent-flow.pyz`.

#### Verification

The new excluded-target test failed before the fix and passed after it. `uv run --active pytest tests/test_migration_readiness.py -q`: 23 passed. `uv run --active pytest -q`: 370 passed, 54 warnings. Required Ruff check with `--fix` and Ruff format passed on the edited Python files. A new independent implementation review is required before marking the gate clean.

### 2026-09-27T16:38:53+02:00 - review: Implementation review iteration 2

<!-- agent-flow:structured-entry -->



#### Review

Configured read-only implementation reviewer `01a0e345-7bb0-7433-aaf5-b55725cf0d7e` reported `needs work` in iteration 2.

#### Findings

P2: the workspace hash currently treats owner, group, or other execute bits as an executable change. Git stores the regular-file executable mode from the owner execute bit, and the brief says other permission bits are ignored. The reviewer also found no regression for a group- or other-only execute change.

#### Scope Notes

The reviewer labelled its decision not to rerun tests `pre-existing-non-blocking`; it confirmed brief, workbook, and artifact validation and found no other material mismatch with the three configured canonical docs.

### 2026-09-27T16:43:10+02:00 - review-resolution: Resolve iteration 2 Git mode finding

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the P2 finding against the active brief's rule that other permission bits are ignored and Git's `ce_permissions` helper, which uses owner execute bit `0100`. The focused subprocess test first failed because `0644 → 0655` made the gate required despite unchanged owner execute state. The missing regression gap is resolved. The reviewer's non-blocking note about not rerunning tests needed no implementation action.

#### Changes

`agent_flow/workflow.py` now hashes only the owner execute bit for regular files, matching Git's executable mode. `tests/test_migration_readiness.py` checks that group/other-only execute changes keep the gate fresh and a later owner-execute change makes it required. `sync` rebuilt `<project-root>/.agent-flow/agent-flow.pyz`.

#### Verification

The focused test failed before the fix and passed after it. `uv run --active pytest tests/test_migration_readiness.py -q`: 23 passed. `uv run --active pytest -q`: 370 passed, 54 warnings. Required Ruff check with `--fix` and Ruff format passed on edited Python files. A new independent implementation review is required before marking the gate clean.

### 2026-09-27T16:55:19+02:00 - review: Implementation review iteration 3

<!-- agent-flow:structured-entry -->



#### Review

Configured read-only implementation reviewer `01a0e352-5c5c-7051-859b-e0646a50d9fa` reported `needs work` in iteration 3.

#### Findings

P2: brief-review records now serialize relative targets as absolute paths, violating the brief-review compatibility contract. P2: an unreadable nested `.agent-flow/templates/` directory can be silently skipped by `os.walk`, allowing an incomplete fingerprint. Blocking test gaps: configured `clarify` guidance and visual-moments config validation/preservation lack direct assertions; relative target serialization and traversal failure lack regression tests.

#### Scope Notes

The reviewer labelled the completed 0021 archive `pre-existing-non-blocking` context. It found no other active-scope issue; all configured canonical docs were available, and brief, workbook, and artifact validation passed.

### 2026-09-27T17:00:34+02:00 - review-resolution: Resolve iteration 3 compatibility and coverage findings

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both P2 findings against the active brief and old `mark_gate_clean` behavior. The relative brief-review target test failed because the record stored an absolute path; the unreadable nested-template test failed because `os.walk` silently skipped the directory and status reported `workspace_changed`. Both tests pass after the fixes. Confirmed the configured visual-moments test gaps and added direct assertions for `clarify`, intended-config validation, and sync preservation. The completed 0021 archive is context only.

#### Changes

`agent_flow/workflow.py` now preserves the original target spelling in gate records while resolving a separate path for hashing, and raises template-tree walk errors so mark-clean cannot record an incomplete fingerprint. `tests/test_migration_readiness.py` adds both regressions and the configured visual-moments assertions. `sync` rebuilt `<project-root>/.agent-flow/agent-flow.pyz`.

#### Verification

Both defect tests failed before the fixes and passed afterward. `uv run --active pytest tests/test_migration_readiness.py -q`: 25 passed. `uv run --active pytest -q`: 372 passed, 54 warnings. Required Ruff check with `--fix` and Ruff format passed on edited Python files. A new independent implementation review is required before marking the gate clean.

### 2026-09-27T17:08:33+02:00 - review: Implementation review iteration 4 ready

<!-- agent-flow:structured-entry -->



#### Review

Configured independent read-only implementation reviewer `01a0e362-5695-7bc0-92fc-2aa77cdeaccb` reported `ready` in iteration 4 after inspecting the active brief, final filesystem state, tests, workbook, artifacts, rendered prompts, and configured canonical docs.

#### Findings

No findings. No test gaps.

#### Scope Notes

`pre-existing-non-blocking`: the implementation gate had `no_record` before this read-only review, as expected; the reviewer did not write a record. Active brief, workbook, and artifact validators and `git diff --check` passed. The workbook records 372 full-suite and 25 focused tests passing with Ruff checks.
