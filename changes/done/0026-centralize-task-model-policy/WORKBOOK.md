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
### 2026-10-19T15:55:38+02:00 - verification: Initial verification and baseline triage

Initial required checks: Ruff formatting, lint, and mypy passed. Full pytest ran and failed: 49 failed, 662 passed, 2 optional provider checks skipped (changes/current/verification.log). Most failures were stale diagnostic assertions, two invented root review aliases in the new test matrix, a comment-append API misuse in migration, and a lost dotted-key context in legacy validation; these have been corrected. Four oversized-name tests also reproduce against a read-only committed HEAD snapshot: 4 failed, 12 passed, 120 deselected (changes/current/baseline-oversized.log). That separate issue is awaiting user scope authorization. Focused policy/provider verification is being rerun. No ready gate is claimed.


### 2026-10-19T15:57:19+02:00 - verification: Policy regressions pass; preserve migration comments

Focused installed-CLI policy/provider verification passed: 269 tests (changes/current/policy-tests.log). It covers default and overridden arguments, aliases, legacy disregard before sync, task isolation, delegated alignment arguments and rendered instructions, existing JSON metadata, invalid inputs before transcript modification, provider failures without retry/fallback, Claude/owner isolation, and uninitialized testing review. Added and reproduced failing regressions for comments attached to removed table headers and inline parent tables, then preserved those comments on cleanup. Already empty policy tables now retain bytes and timestamps. The unrelated baseline oversized-name issue remains pending user authorization.


### 2026-10-19T16:03:26+02:00 - implementation: Central Codex task policy and scenario evidence

<!-- agent-flow:structured-entry -->

Implemented central Codex review defaults and complete task environment selections in defaults.py, consumed by all provider plans and alignment prompt rendering. Legacy project values are ignored immediately. Sync removes only legacy model/effort keys and tables made empty by cleanup, preserving sibling settings and standalone/header/container comments, including dotted and inline TOML. Init writes no policy, task overrides never persist, omitted tier leaves Codex preference intact, and explicit tiers use service_tier. Routine Codex startup messages omit model/effort while existing JSON reviewer metadata and native transcripts keep their contracts. Updated canonical docs, config help, setup/delegation prompts, source config via agent sync, and installed-CLI tests.

Behavioral Test Scenario accounting, in brief order:
1. Direct: test_task_aliases_use_central_defaults_complete_overrides_and_unset_restoration records native arguments for every existing alias and existing metadata; test_uninitialized_assessment_uses_sol_high_and_leaves_repository_unchanged covers testing review before init.
2. Direct: task alias matrix sets each complete override, isolates other tasks with malformed variables, unsets to restore defaults, and compares config bytes. All four examples are exercised.
3. Direct: alignment matrix asserts parent model/effort/tier, native child defaults, rendered CLI delegation instructions, and existing reviewer metadata agree; omitted tiers produce no service_tier argument.
4. Direct: malformed-value matrix covers empty, whitespace, missing fields, empty tier, unknown effort and extra fields before provider launch or transcript/config modification. test_provider_rejection_propagates_once_without_selection_fallback records one native invocation, provider exit 29, selected arguments and complete transcript.
5. Direct: legacy project values are present before every task invocation. test_sync_removes_legacy_policy_preserving_siblings_comments_and_clean_timestamps covers both modes and ordinary, quoted, dotted and inline forms, source isolation, unrelated settings/comments and repeat bytes/timestamps.
6. Direct: test_initialization_never_persists_codex_task_policy covers both modes under task overrides. test_invalid_unrelated_config_prevents_policy_cleanup covers malformed TOML, unknown unrelated keys and invalid Claude effort without rewriting; existing init preservation/refusal tests cover existing configs.
7. Direct: Claude/owner malformed-environment cases and existing review permission, transcript, failure and gate scenarios preserve provider behavior. Matrix covers installed agent aliases and human alignment/testing commands with explicit Codex.
8. Direct: test_configuration_help_and_setup_prompts_explain_the_same_task_policy uses installed config help and configure/init-config prompts in both modes.
9. Direct: task matrix rejects wrapper model=/effort= announcements with and without overrides. test_native_model_and_effort_text_remains_unfiltered_in_gate_output_and_transcript and existing structured/native transcript tests preserve native text, findings, failures and machine metadata.

Verification: required uv run --active ruff format --check agent_flow tests passed (44 files), ruff check passed, mypy agent_flow passed (29 source files). uv sync omitted because dependency metadata is unchanged. Final full uv run --active pytest tests: 719 passed, 2 optional real-provider checks skipped, 4 failed in 311.10s; changes/current/verification-2.log and verification-2.exit (1). All four failures are the pre-existing 300-character clarify-name error in embedded/stealth mode through human/agent entry points, faithfully reproduced against committed HEAD (changes/current/baseline-oversized.log). This separate issue awaits user scope authorization; it is not marked not applicable or treated as a passing check. Focused policy/provider suite: 269 passed. Final migration suite: 24 passed. git diff --check passed. Independent implementation review remains required; no completion or clean gate is claimed. Prior 0025 archival changes are user-owned and preserved; queued brief lifecycle edits are workflow-owned.

#### What Changed

Central Codex task defaults and complete environment selections now drive review invocations and alignment delegation. Legacy settings are ignored and removed by sync. Init, output, docs, help, setup prompts and source config follow the new policy; details and all nine scenario mappings are above.

#### Canonical And Brief Alignment

The active contract is changes/current/CHANGE.md (0026). Updated the contact-surface, storage, testing-review and prompt-workflow docs for the intentional policy replacement. Owner launches, Claude selection, read-only permissions, native transcripts, reviewer schemas and gate rules retain their contracts.

#### Tests And Verification

Required format, lint and mypy checks passed. Full suite: 719 passed, 2 optional skips, 4 confirmed baseline failures, with evidence in verification-2.log. Focused policy/provider tests: 269 passed; final migration tests: 24 passed. Dependency metadata is unchanged, so uv sync is not required. The full-suite failure remains a completion blocker.

#### Surprises And Struggles

TOML dotted assignments require fresh table views after each deletion. Empty-table cleanup also needed explicit preservation of standalone, header and inline-container comments. Focused failing regressions reproduced those conditions before their fixes. The unrelated oversized-name failures reproduce on committed HEAD.

#### Workflow Learnings

Keep environment resolution task-local and reuse the same selection for native invocation and delegation instructions. Exercise migration through installed CLI projects in both modes, and verify untouched bytes and timestamps after cleanup.

#### Follow-Ups

Completion remains blocked on the four baseline failures pending user scope authorization. Independent review iteration 1 also requires completing workbook sections; that correction is being made now. No brief implementation scope is deferred or marked not applicable.

### 2026-10-19T16:08:23+02:00 - review: Implementation review iteration 1: needs work

<!-- agent-flow:structured-entry -->

Iteration 1; independent reviewer 01a15479-7998-7c91-a5af-3e6963ddfede; readiness needs work. F1/P1: four baseline oversized-name failures block required full-suite verification despite being unrelated to the policy change. F2/P2: required implementation workbook sections are empty. No additional policy defects, missing scenario coverage, or material canonical-document conflicts were found. Brief and artifact validation passed. Prior 0025 user archival changes remain outside the policy implementation.

#### Review

Iteration 1, reviewer 01a15479-7998-7c91-a5af-3e6963ddfede, returned needs work. Complete transcript: implementation-review-1.log.

#### Findings

F1: required full suite fails four pre-existing oversized-name cases. F2: required workbook sections are empty. No additional policy defect or scenario gap was reported.

#### Scope Notes

F1 is outside the policy change and awaits user authorization. F2 is introduced by the current workbook and is being corrected. All canonical docs were reviewed without material conflicts.

### 2026-10-19T16:08:38+02:00 - review-resolution: Resolve workbook completeness and retain baseline blocker

<!-- agent-flow:structured-entry -->

F1 is verified but outside the active policy scope: the committed baseline reproduces the same four failures. It remains blocked pending user authorization and has not been fixed or waived. F2 is valid and resolved by filling every required implementation and review section in WORKBOOK.md with concrete change, contract, scenario, verification and blocker evidence. Production code is unchanged after review. Existing verification evidence remains valid; no clean gate is recorded.

#### Dispositions

F1: confirmed baseline failure, outside scope, blocked pending user authorization. F2: valid, resolved by completing required workbook sections.

#### Changes

Only WORKBOOK.md changed after review; implementation and review entries now contain the required structured sections. No production code or tests were changed to address the separate baseline issue.

#### Verification

Workbook validation and diff whitespace validation are run after this entry. The existing full suite remains 719 passed, 2 skipped, 4 baseline failures. Format, lint and type checks passed for the reviewed code; required test failure and ready review remain unresolved.

### 2026-10-19T16:17:50+02:00 - verification: User authorized baseline oversized-name correction

The user explicitly authorized the focused separate-issue fix after implementation review iteration 1. Existing installed-CLI regressions already fail faithfully for 300-character names through human and agent clarify in both storage modes, including against committed HEAD (baseline-oversized.log). The planned fix treats ENAMETOOLONG from the initial candidate path probe as no direct file match, allowing existing brief-name validation to report the intended 64-character limit. Other filesystem errors continue to propagate. This authorization extends the active implementation scope without changing the policy brief requirements.


### 2026-10-19T16:18:34+02:00 - review-resolution: Authorized oversized-name correction passes focused regressions

<!-- agent-flow:structured-entry -->

F1: user-authorized separate issue, valid and fixed in agent_flow/brief.py. The initial direct-path existence probe now treats only errno.ENAMETOOLONG as no direct match, so existing name validation emits the portable 64-character limit; all other OSError conditions propagate. The four previously failing installed-CLI cases plus 12 adjacent oversized-name cases pass (16 passed, 120 deselected; oversized-fixed.log). Required Ruff format check, Ruff lint and mypy passed. F2: required workbook sections are populated and validation passed. The full suite is running in verification-3.log; a fresh independent review remains required.

#### Dispositions

F1 is valid and fixed under explicit user authorization. F2 is valid and resolved; workbook validation passes.

#### Changes

agent_flow/brief.py now handles only the oversized-path probe condition before existing name validation. WORKBOOK.md records the authorization, correction, and regression evidence.

#### Verification

Existing oversized-name regressions: 16 passed, 120 deselected. Required format, lint, and mypy checks passed; full suite running in verification-3.log. No ready review or fresh clean gate is claimed yet.

### 2026-10-19T16:24:08+02:00 - verification: All required verification passed after authorized correction

Final required verification is successful: uv run --active ruff format --check agent_flow tests (44 files), uv run --active ruff check agent_flow tests, and uv run --active mypy agent_flow (29 source files) passed after the authorized brief-path fix. uv run --active pytest tests passed: 723 passed, 2 optional real-provider contract checks skipped, 33 warnings in 330.33s; verification-3.log and verification-3.exit (0). uv sync was not required because dependency metadata is unchanged. Workbook validation and git diff --check passed. All nine brief scenarios remain covered as mapped in the implementation entry; the four formerly failing baseline cases pass within the full suite and the 16-case focused regression run. F1 and F2 from review iteration 1 are resolved; no implementation scope is deferred. Final independent review remains required before gate recording.


### 2026-10-19T16:27:28+02:00 - review: Implementation review iteration 2: ready

<!-- agent-flow:structured-entry -->

Iteration 2; independent reviewer 01a1548c-6d31-78e1-bff2-2e5219893035; readiness ready. No findings. No test gaps. All configured canonical documents and final scenario coverage were reviewed. Brief, workbook, and artifact validation passed. Final required verification: formatting, lint, and mypy passed; full suite 723 passed and 2 optional real-provider checks skipped, exit 0. The reviewer excluded prior 0025 archival and queued-brief lifecycle edits from the explicit policy target. Full transcript: implementation-review-2.log. The user-authorized oversized-name correction and completed workbook resolve iteration 1 blockers.

#### Review

Iteration 2 returned ready; reviewer 01a1548c-6d31-78e1-bff2-2e5219893035. No remaining required work was reported.

#### Findings

No findings. No test gaps. Both iteration 1 blockers are resolved and verified.

#### Scope Notes

All configured canonical docs and the explicit active target were reviewed. The separate oversized-name fix was authorized by the user and passed its regressions and the full suite. User-owned 0025 archival changes and queued-brief lifecycle edits were excluded. No unfinished scope or follow-up is deferred.
