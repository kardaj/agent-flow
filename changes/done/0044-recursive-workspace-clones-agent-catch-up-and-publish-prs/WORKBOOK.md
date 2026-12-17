---
agent_flow_cli_version: "0.2.0"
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
### 2026-12-15T16:49:19+01:00 - verification: First run and workspace retry correction

Formatting, lint and mypy passed. Both the focused run (16 passed) and full suite (1630 passed, 3 skipped) exposed the same failure in test_pr_denial_preserves_workspace_pushes_and_allows_retry. The retry printed the workspace alias api for an existing PR. Changed retry_pr in agent_flow/publication.py to use the catalog key example/api, as on first publication. Full verification restarted.


### 2026-12-15T16:58:07+01:00 - implementation: Recursive workspace initialization and agent PR follow-up

<!-- agent-flow:structured-entry -->

The shared clone now initializes pinned submodules recursively. Agent publication reports existing PRs or creates a regular PR with the latest commit subject and a list of commit subjects. The post-push PR step warns independently and can retry a verified published head. Updated command help, shared implementation prompt and workspace guide.

Direct coverage from the installed CLI suite:
1. test_create_and_add_pin_nested_submodules_for_both_roles and test_workspace_creation_records_roles_and_uses_each_remote_trunk cover pinned nested files, promotion edits, ordinary clones and branches.
2. test_missing_nested_dependency_rolls_back_workspace_operation checks create/add diagnostics, rollback and preservation.
3. test_agent_creates_one_pr_for_reviewed_commits_against_catalog_trunk checks a closed prior PR, non-default base, text, URL, SHA and repeat publication.
4. test_stacked_pr_merge_and_retry covers fork draft reuse. test_no_pr_for_empty_member_catch_up_rejected_push_or_operator covers trunk equality. test_pr_denial_preserves_workspace_pushes_and_allows_retry checks member identity and excludes the reference.
5. The denial test verifies retained pushes and recovery. test_uncertain_create_reconciles_without_duplicate covers a lost reply and concurrent creation.
6. test_lookup_failure_keeps_work_commit, test_fast_forward_invalidates_stealth_gate, stacked PR hold and rejected push/operator cases cover blocked heads and non-agent paths. test_implement_prompt_adds_external_feedback_after_the_completion_rule exercises both storage modes.

Ruff format check, Ruff lint and mypy passed. Full pytest rerun passed with 1631 passed, 3 skipped and 33 warnings. No dependency metadata changes. Git diff whitespace check passed.

#### What Changed

Added recursive workspace clones and agent-only PR creation and reporting.

#### Canonical And Brief Alignment

Kept workspace rollback and branch protections intact and synchronized the implementation prompt with the CLI.

#### Tests And Verification

All six scenarios are mapped above. Full verification passed after the workspace label fix.

#### Surprises And Struggles

Workspace aliases differ from catalog keys for retry output.

#### Workflow Learnings

Use the full repository identity when describing PRs.

#### Follow-Ups

Complete independent review and external feedback.


### 2026-12-15T17:01:08+01:00 - review: Implementation review 1

<!-- agent-flow:structured-entry -->

01a27a65-4f6c-7cc3-ac6c-6262221cfb0b, needs work. The snapshot preceded final verification evidence. Documentation review identified a recovery race when the PR head changes after creation. Historical illustrative documentation references are nonblocking.

#### Review

Iteration 1, 01a27a65-4f6c-7cc3-ac6c-6262221cfb0b, needs work.

#### Findings

Missing verification results and unverified PR head on recovery.

#### Scope Notes

No change to the watch event contract.


### 2026-12-15T17:11:59+01:00 - review-resolution: Review 1 resolution and final verification

<!-- agent-flow:structured-entry -->

The test_uncertain_create_warns_if_recovered_pr_head_advanced regression failed before the fix by reporting PR #42 for a different SHA. The GitHub fixture in tests/publication_gh.py models the mismatched head. agent_flow/publication.py now checks the PR SHA against the verified commit before reporting success, including retries, and warns without a duplicate write. tests/test_catch_up.py covers recovery and repeat invocation. Focused regression passed after the fix. Verification evidence for the earlier snapshot was added in the implementation entry. After this correction uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed. No dependency metadata changed. =========== 1632 passed, 3 skipped, 33 warnings in 583.89s (0:09:43) ===========

#### Dispositions

Confirmed the recovery race and recorded the missing results.

#### Changes

Updated agent_flow/publication.py, tests/publication_gh.py and tests/test_catch_up.py to check recovered heads and retries.

#### Verification

Focused regression failed before the fix and passed afterward. Ruff formatting, lint, mypy and full tests passed with 1632 passed, 3 skipped and 33 warnings.


### 2026-12-15T17:29:39+01:00 - review: Implementation review 2

<!-- agent-flow:structured-entry -->



#### Review

Iteration 2, 01a27a79-a4a8-7213-91e5-a882aa7a398c, needs work.

#### Findings

Clarify review requirements outside managed work, complete structured workbook entries, narrow active surfaces and document PR output and clone diagnostics.

#### Scope Notes

The generated frontmatter copied all configured surfaces. Only CLI and external integration contracts change.


### 2026-12-15T17:56:45+01:00 - review-resolution: Review 2 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed unreviewed PR creation on both standalone paths. The user restricted creation to active implementations. Existing push permissions remain unchanged. Corrected the incomplete workbook, generated surface list and guide omissions.

#### Changes

The active CHANGE.md now selects public_api and external_integrations and records the user decision. In agent_flow/publication.py only a fresh review for a managed brief or explicitly supplied ad hoc implementation permits creation. Updated CLI help, the shared implementation prompt, docs/workspaces.md and the prompt and publication tests. The guide specifies the complete PR output and underlying Git diagnostics.

#### Verification

Both parameterized standalone tests failed before the change and passed afterward, as did explicit reviewed ad hoc publication. The workspace denial and retry test now exercises the combined documentation and implementation review through StructuredReviewProvider and passed in isolation. Workbook and brief validation were rerun.


### 2026-12-15T18:06:58+01:00 - verification: Active implementation verification

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1635 passed, 3 skipped, 33 warnings in 574.83s (0:09:34) ===========


### 2026-12-15T18:18:04+01:00 - review: Implementation review 3

<!-- agent-flow:structured-entry -->



#### Review

Iteration 3, 01a27aab-f959-7103-9c96-fb2174df82a4, needs work.

#### Findings

Review asked for ad hoc precedence with a current brief, direct trunk-equivalent and reference workspace evidence, and a harness pointer.

#### Scope Notes

The explicit review target rule in docs/contact-surfaces.md describes review commands. The publication-specific rule in docs/workspaces.md and the existing catch-up regression govern pushes.


### 2026-12-15T18:18:53+01:00 - review-resolution: Review 3 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Preserved managed review precedence for publication per the existing contract and user restriction to active implementations. An explicit review still selects its own target. Confirmed and resolved the guide and scenario coverage gaps.

#### Changes

Clarified the active brief, docs/workspaces.md and implementation prompt. Added the Local clones pointer in docs/harness-integration.md. Extended tests/test_catch_up.py with mixed-target assertions and a reviewed workspace containing an empty commit, a changed member and a reference.

#### Verification

Verified the guide anchor exists. All three focused cases passed. The mixed-target test proves that ad hoc review alone cannot authorize publication with an active managed brief and the managed review permits PR creation. The workspace case confirms only the changed member receives a PR.


### 2026-12-15T18:25:16+01:00 - verification: Mixed-target and workspace verification

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1636 passed, 3 skipped, 33 warnings in 369.11s (0:06:09) ===========


### 2026-12-15T18:35:28+01:00 - review: Implementation review 4

<!-- agent-flow:structured-entry -->



#### Review

Iteration 4, 01a27abc-b923-7c23-83d3-c253189e30bc, needs work.

#### Findings

Retry warnings omitted selectors. The tracked brief needed the active implementation decision and renewed review.

#### Scope Notes

The user explicitly limited PR creation to active implementations. This intentionally revises the original plan.


### 2026-12-15T18:36:13+01:00 - review-resolution: Review 4 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both findings. Keep retry guidance independent of shell quoting and preserve the original invocation.

#### Changes

Updated agent_flow/publication.py and tests/test_catch_up.py. Synchronized the tracked 0042 plan with the active brief, including scenario 6 and the narrowed surface inventory.

#### Verification

Both explicit ad hoc and outside-workspace warning regressions failed on the previous bare command. The tracked and active plans are byte-identical and validate.


### 2026-12-15T18:45:05+01:00 - verification: Retry warning verification

Both new selector-warning assertions failed before the change and passed after it, including an invocation from outside the workspace. No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. 1636 passed, 3 skipped, 33 warnings. The refreshed brief review requested explicit verification-failure coverage. Publication.run reads the implementation review gate. The implementation prompt assigns local checks to the owner, with no second machine-readable check record.


### 2026-12-15T18:53:00+01:00 - decision: Verification ownership

The user confirmed that the agent must withhold publication and PR retries when checks fail or become stale, even with fresh review. Preserve the existing CLI review gate. No new verification store. Scenario 6 is exercised by the installed prompt test for both embedded and stealth modes.


### 2026-12-15T18:59:47+01:00 - verification: Final verification of local checks policy

Refreshed independent brief review 01a27ad6-39b9-7473-9aad-9a1e98caab0a ready with no findings, tracked and active 0042 identical. No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. 1636 passed, 3 skipped, 33 warnings. Embedded and stealth prompt tests now assert the failed or stale checks rule for both publication and PR retries.


### 2026-12-15T19:11:24+01:00 - review: Implementation review 5

<!-- agent-flow:structured-entry -->



#### Review

Iteration 5, 01a27adc-85b7-7753-ae98-d6d53377c391, needs work.

#### Findings

The implementation reviewer expected a completed documentation receipt during the combined review. The documentation reviewer identified overbroad reporting language.

#### Scope Notes

Both reviewers ran on the same invocation and neither found a code or test defect.


### 2026-12-15T19:11:24+01:00 - review-resolution: Review 5 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the guide issue. The missing completed receipt during review is expected. agent_flow/cli.py lines 1855–1860 reset the receipt to required before launching the combined review. Lines 1935–1937 and 1966–1984 check the snapshot and only write full evidence after both passes report ready. Gate marking checks that evidence later.

#### Changes

Corrected docs/workspaces.md to scope PR metadata to confirmed results, explain no-change branches and preserve original retry options. No gate machinery changed.

#### Verification

Compared the guide with the tested standalone, unchanged tree and workspace reporting paths. The combined review will run on the updated snapshot after repository verification.


### 2026-12-15T19:18:30+01:00 - verification: PR reporting guide verification

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1636 passed, 3 skipped, 33 warnings in 401.95s (0:06:41) ===========


### 2026-12-15T19:30:56+01:00 - review: Implementation review 6

<!-- agent-flow:structured-entry -->



#### Review

Iteration 6, 01a27aed-7442-7822-ab57-f1d96dbcd385, implementation ready, documentation needs work.

#### Findings

Define standalone publication explicitly in both the workspace guide and the brief.

#### Scope Notes

No implementation findings or test gaps.


### 2026-12-15T19:30:56+01:00 - review-resolution: Review 6 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Clarified the existing contract without changing eligibility.

#### Changes

The active and tracked 0042 briefs and docs/workspaces.md define standalone publication by the absence of both a managed brief and an explicit ad hoc target.

#### Verification

The CLI suite exercises both standalone push and retry, existing PR reporting and explicit reviewed ad hoc creation. Revalidate identical plans and rerun checks on the final wording.


### 2026-12-15T19:37:57+01:00 - verification: Standalone wording verification

Independent brief review 01a27af8-f222-7e01-be5c-b5558b1dd554 ready, no findings. Both copies match. No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. 1636 passed, 3 skipped, 33 warnings.


### 2026-12-15T19:52:23+01:00 - review: Implementation review 7

<!-- agent-flow:structured-entry -->



#### Review

Iteration 7, 01a27aff-607c-7d02-b1bf-5b0f74e51dc6, implementation needs work, documentation ready.

#### Findings

Check standalone publication with a stale review from a prior ad hoc objective.

#### Scope Notes

The approved scope preserves existing push protections. The pre-change Publication.run already requires freshness for any stored record on pending agent pushes.


### 2026-12-15T19:52:23+01:00 - review-resolution: Review 7 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed that omitting the target cannot bypass stale review on pending pushes. Keep this existing safeguard. Reproduced an introduced regression when no push was pending and no implementation target was supplied.

#### Changes

Restored standalone no-op behavior in agent_flow/publication.py. Added both paths in tests/test_catch_up.py and clarified existing push eligibility in docs/workspaces.md and the matching brief copies.

#### Verification

The stale pending case passed before the fix. The already-published case failed with review required. Both passed after the fix, with no PR writes. Formatting, lint and mypy passed.


### 2026-12-15T19:58:49+01:00 - verification: Standalone retry verification

Independent brief review 01a27b0d-409d-7e40-9f16-310ad31d854c ready with no findings, active and tracked briefs identical. No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. 1638 passed, 3 skipped, 33 warnings.


### 2026-12-15T20:11:28+01:00 - review: Implementation review 8

<!-- agent-flow:structured-entry -->



#### Review

Iteration 8, 01a27b12-7aa1-7611-8581-98d01c5a16cb, documentation ready, implementation needs work.

#### Findings

The reviewer believed the submodule tests persisted protocol.file.allow in the developer’s Git configuration.

#### Scope Notes

Only tests calling nested_dependency were implicated.


### 2026-12-15T20:11:28+01:00 - review-resolution: Review 8 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Not reproduced. Both callers use workspace_root, which depends on operator, which requests isolated_git_config (tests/test_workspaces.py lines 36, 437, 488 and 507). tests/conftest.py lines 58–70 redirects GIT_CONFIG_GLOBAL to a TemporaryDirectory and restores the environment after each case. The global option therefore selects that disposable file.

#### Changes

Added this investigation and verification evidence to the workbook only. No code or fixture change for the unconfirmed claim.

#### Verification

Ran uv run --active pytest -n 0 --no-cov --setup-show tests/test_workspaces.py -k 'nested_submodules or missing_nested_dependency'. All four cases passed with isolated_git_config setup and teardown for each. The user Git config files were unchanged before and after the run. Trace in /private/tmp/implement42.sm3daX/isolation.log. The last full run remains 1638 passed and 3 skipped.


### 2026-12-15T20:23:59+01:00 - review: Implementation review 9

<!-- agent-flow:structured-entry -->



#### Review

Iteration 9, 01a27b1e-80a4-7e81-a211-40074b122db3, implementation ready, documentation needs work.

#### Findings

The external review procedure omitted the PR warning handoff before watch.

#### Scope Notes

No implementation findings or test gaps.


### 2026-12-15T20:23:59+01:00 - review-resolution: Review 9 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the procedure did not cover a successful push with an unconfirmed PR.

#### Changes

Updated docs/external-review.md to inspect publication output, surface PR warnings before watch and link to retry guidance.

#### Verification

Verified the Commit and publish heading and compared the workflow text with the rendered prompt assertions and missing PR timeout behavior.


### 2026-12-15T20:30:56+01:00 - verification: External review guide verification

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1638 passed, 3 skipped, 33 warnings in 397.63s (0:06:37) ===========


### 2026-12-15T20:43:18+01:00 - review: Implementation review 10

<!-- agent-flow:structured-entry -->



#### Review

Iteration 10, 01a27b2f-d95c-7321-b61c-f3b4bec514f8, documentation ready, implementation needs work.

#### Findings

A queued brief with a fresh review was reported to permit PR creation when passed as --target.

#### Scope Notes

The publication entry point validates the activity target before constructing Publication.


### 2026-12-15T20:43:18+01:00 - review-resolution: Review 10 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Not reproduced. agent_flow/cli.py _publication evaluates activity_destination before constructing Publication. agent_flow/activity.py lines 25–32 resolve the target and require it under the current workflow directory. Queued and archived brief paths fail before the publisher runs.

#### Changes

Recorded evidence only. Removed the disposable probe in accordance with the user instruction against retaining fixtures for unconfirmed claims.

#### Verification

Ran a temporary installed-CLI pytest scenario with the feature fixture, embedded init, new queued brief, no current CHANGE.md, a local change commit and a combined StructuredReviewProvider review of the queued file. Marked and asserted QUALITY_GATE_FRESH for that file. Running agent commit-and-publish --target with the queued path exited nonzero with “the ad hoc activity target must be a file in the resolved workflow workspace”. Asserted no transport events and no PR write attempts. One probe passed. No change to reviewed source, tests or guides since the 1638 passing run.


### 2026-12-15T20:56:13+01:00 - review: Implementation review 11

<!-- agent-flow:structured-entry -->



#### Review

Iteration 11, 01a27b3c-10b6-7413-8618-6778f5ae395c, implementation needs work, documentation ready.

#### Findings

The initial PR destination could disappear during push and leave no fallback trunk tip.

#### Scope Notes

Exercise both integrated and advanced catalog trunks without changing local history after push.


### 2026-12-15T20:56:13+01:00 - review-resolution: Review 11 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both missing fallback and imprecise warning using a post-receive hook that closes a stacked PR.

#### Changes

agent_flow/publication.py revalidates the remote and fetches catalog trunk when the original PR disappears. Creation requires that trunk is already an ancestor of the published head. Otherwise warn and preserve both heads. Updated docs/workspaces.md and tests/test_catch_up.py.

#### Verification

Both test_pr_closed_during_push_requires_integrated_trunk cases failed before the fix and passed afterward. The tests verify retained local and remote commits, correct fallback base and no PR write when trunk requires integration.


### 2026-12-15T21:02:36+01:00 - verification: Closed PR recovery verification

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1640 passed, 3 skipped, 33 warnings in 320.88s (0:05:20) ===========


### 2026-12-15T21:16:36+01:00 - review: Implementation review 12

<!-- agent-flow:structured-entry -->



#### Review

Iteration 12, 01a27b4c-c589-7401-ba8f-9d988c6b3dcd, needs work.

#### Findings

Nested stashes and private branch or tag history can be lost when a parent appears clean. Check the stale review window after a PR write denial.

#### Scope Notes

The existing workspace deletion protections must continue to apply to recursively initialized members.


### 2026-12-15T21:16:36+01:00 - review-resolution: Review 12 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed all three nested history cases. The stale PR retry was blocked correctly, and the denial scenario now verifies that directly.

#### Changes

agent_flow/adapters/git.py recursively checks indexed submodule checkouts during local work inspection. Unverifiable nested state prevents ordinary deletion and automatic collection. Documented this in docs/workspaces.md. Updated tests/test_workspaces.py and tests/test_catch_up.py.

#### Verification

Before the fix, gc --apply considered all three nested history cases collectable. Afterward the tests showed clean workspaces were collectable first, then unsafe for both collection and deletion with a nested stash, unpublished branch or tag. All four focused cases including stale PR retry passed. The separate deinitialized checkout test also passed.


### 2026-12-15T21:28:41+01:00 - verification: Nested checkout protection verification

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1644 passed, 3 skipped, 33 warnings in 576.92s (0:09:36) ===========


### 2026-12-15T21:40:35+01:00 - review: Implementation review 13

<!-- agent-flow:structured-entry -->



#### Review

Iteration 13, 01a27b64-a594-7c03-bf8c-a4d937ae790b, implementation ready, documentation needs work.

#### Findings

Document and test PR warnings and results in publication activity.

#### Scope Notes

Existing logging behavior is visible to operators and merits observability coverage.


### 2026-12-15T21:40:35+01:00 - review-resolution: Review 13 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed that the existing activity log carries PR results and warnings. Documented that contract.

#### Changes

Updated the active and tracked briefs and docs/external-review.md. Extended the managed workspace and ad hoc denial scenarios in tests/test_catch_up.py.

#### Verification

The two scenarios now compare the actual CLI warning with persisted activity and assert the confirmed PR number and URL.


### 2026-12-15T21:48:12+01:00 - verification: Publication activity checks

Both managed and ad hoc persistence assertions passed, including denial warnings and confirmed PR links. No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. 1644 passed, 3 skipped, 33 warnings. Brief review requested clarification of normal skipped output versus warnings.


### 2026-12-15T21:49:42+01:00 - decision: PR skip output

The user chose to keep current output. No extra warning for normal skips. Preserve existing status and blocking diagnostics. Warn with retry guidance on failed or uncertain PR operations.


### 2026-12-15T22:02:00+01:00 - verification: Confirmed skip behavior verification

Independent brief review 01a27b77-ec7f-7c51-8a53-b5488ac77264 ready. The additional test reminders are directly covered by test_pr_closed_during_push_requires_integrated_trunk (both integrated and advanced trunk) and test_implement_prompt_adds_external_feedback_after_the_completion_rule (reporting, warnings and already-published retry in embedded and stealth). Both brief copies match. No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. 1644 passed, 3 skipped, 33 warnings.


### 2026-12-15T22:17:48+01:00 - review: Implementation review 14

<!-- agent-flow:structured-entry -->



#### Review

Iteration 14, 01a27b83-50da-7ce3-bd4b-9617d4152144, implementation ready, documentation needs work.

#### Findings

Clarify that the publisher checks review freshness while the agent runs and records local checks.

#### Scope Notes

No implementation findings or test gaps.


### 2026-12-15T22:17:48+01:00 - review-resolution: Review 14 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed potential confusion with the terminology for machine-local verification state.

#### Changes

Updated docs/workspaces.md to distinguish review enforcement from local check evidence and link to the testing checklist.

#### Verification

Compared the passage with Publication.run, the shared implementation prompt and docs/testing.md Review Checklist.


### 2026-12-15T22:34:39+01:00 - verification: Publisher verification guidance

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1644 passed, 3 skipped, 33 warnings in 992.72s (0:16:32) ===========


### 2026-12-15T22:47:10+01:00 - review: Implementation review 15

<!-- agent-flow:structured-entry -->



#### Review

Iteration 15, 01a27ba1-0cd0-7371-b4c6-fa67a2ac5377, implementation ready, documentation needs work.

#### Findings

Clarify fallback ancestry versus identical trees and recovery after write failures. Repair the explicit incoming link from the archived operator publication brief.

#### Scope Notes

Only the broken workspace guide link changes in the 0041 archive.


### 2026-12-15T22:47:10+01:00 - review-resolution: Review 15 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the guide needed more precise wording and reproduced one blocking explicit reference with agent validate docs.

#### Changes

Updated docs/workspaces.md and corrected the relative link from changes/done/0041-catch-up-branches-before-operator-publication/CHANGE.md.

#### Verification

Compared fallback and recovery wording against the closure, unchanged tree, permission and lost-response tests. Reran the documentation validator.


### 2026-12-15T22:57:25+01:00 - verification: Workspace guide reference and fallback verification

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1644 passed, 3 skipped, 33 warnings in 592.92s (0:09:52) ===========


### 2026-12-15T23:09:07+01:00 - review: Implementation review 16

<!-- agent-flow:structured-entry -->



#### Review

Iteration 16, 01a27bb5-e663-7543-8149-15ac467072d9, implementation ready, documentation needs work.

#### Findings

Distinguish PR metadata preservation from the normal head update after a push.

#### Scope Notes

No implementation findings or test gaps.


### 2026-12-15T23:09:07+01:00 - review-resolution: Review 16 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Corrected the overbroad description of existing PR reuse.

#### Changes

docs/workspaces.md now names the preserved fields and explains that pushing new commits updates the head.

#### Verification

Compared the wording with the stacked draft and fork tests, which check the published head and absence of edits to the existing PR.


### 2026-12-15T23:19:57+01:00 - verification: Existing PR metadata guidance

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests all passed in order. =========== 1644 passed, 3 skipped, 33 warnings in 638.45s (0:10:38) ===========


### 2026-12-15T23:39:39+01:00 - review: Implementation review 17

<!-- agent-flow:structured-entry -->



#### Review

Iteration 17, 01a27bd1-469a-7063-995f-9e24312d3304, implementation ready, documentation needs work.

#### Findings

The updated command help omitted commit and catch-up steps.

#### Scope Notes

No code or test gaps. Earlier interrupted run did not return a verdict.


### 2026-12-15T23:39:39+01:00 - review-resolution: Review 17 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the omission in the checkout.

#### Changes

Restored the core operations and retained the PR eligibility rule in agent_flow/cli.py.

#### Verification

Verified uv run --active agent-flow agent commit-and-publish --help shows commit, catch-up, publication, existing PR reporting and the active implementation review requirement.


### 2026-12-15T23:46:01+01:00 - verification: Verification run 24

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests passed in order. =========== 1644 passed, 3 skipped, 33 warnings in 348.63s (0:05:48) ===========


### 2026-12-15T23:59:14+01:00 - review: Implementation review 18

<!-- agent-flow:structured-entry -->



#### Review

Iteration 18, 01a27be2-5fbc-73b0-b036-354be0b050bc, implementation needs work, documentation ready.

#### Findings

Stale review after committing pending stealth work, stale review on an already-published identical tree and activity I/O failure coverage.

#### Scope Notes

Preserve review protection on pending pushes and skip PRs for unchanged content.


### 2026-12-15T23:59:14+01:00 - review-resolution: Review 18 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced both code findings. Existing test_agent_publishes_only_resolved_scope with log_failure=True injects FailingActivityFile, asserts the warning and push output and checks remote results.

#### Changes

Updated agent_flow/publication.py to check freshness against the post-commit state and skip tree-equivalent PR retries. Updated tests/test_catch_up.py, workspace guidance and the implementation prompt.

#### Verification

The two new tests failed before the fix. All seven focused cases passed afterward including the installed stealth CLI, reviewed workspace publication and deterministic log failure.


### 2026-12-16T00:08:08+01:00 - verification: Verification run 25

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests passed in order. =========== 1646 passed, 3 skipped, 33 warnings in 415.15s (0:06:55) ===========


### 2026-12-16T00:19:01+01:00 - review: Implementation review 19

<!-- agent-flow:structured-entry -->



#### Review

Iteration 19, 01a27bf6-a068-7e43-9366-35ef1bbd3107, implementation ready, documentation needs work.

#### Findings

Add an ad hoc target pointer to publication guidance.

#### Scope Notes

No implementation findings or test gaps.


### 2026-12-16T00:19:02+01:00 - review-resolution: Review 19 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the missing pointer. The original implementation request and the reviewed publication copy serve different purposes.

#### Changes

Linked the workspace guide to storage modes and the external workflow and distinguished the publication copy.

#### Verification

Checked the target headings and compared activity_destination with the published CLI examples.


### 2026-12-16T00:29:38+01:00 - verification: Verification run 26

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests passed in order. =========== 1646 passed, 3 skipped, 33 warnings in 616.51s (0:10:16) ===========


### 2026-12-16T00:43:09+01:00 - review: Implementation review 20

<!-- agent-flow:structured-entry -->



#### Review

Iteration 20, 01a27c0a-4eb8-7191-ae21-ec935ee066e0, needs work.

#### Findings

Check fixture isolation and missing write assertions. Align watch setup, activity status and blocking preflight guidance.

#### Scope Notes

The isolation report repeats iteration 8 and the fixture chain has not changed.


### 2026-12-16T00:43:09+01:00 - review-resolution: Review 20 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the assertion and documentation gaps. The Git setting is already isolated. tests/conftest.py isolated_git_config sets GIT_CONFIG_GLOBAL to a temporary file before the operator and workspace_root fixtures run. Iteration 8 verified this with fixture tracing and unchanged user Git files. No changes for that claim.

#### Changes

tests/test_catch_up.py asserts no PR POST during failed preflight. Updated docs/contact-surfaces.md, docs/external-review.md and docs/workspaces.md.

#### Verification

All eight installed CLI lookup failure variants passed. Documentation validation and diff whitespace checks passed.


### 2026-12-16T00:54:38+01:00 - verification: Verification run 27

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests passed in order. =========== 1646 passed, 3 skipped, 33 warnings in 626.54s (0:10:26) ===========


### 2026-12-16T01:06:57+01:00 - review: Implementation review 21

<!-- agent-flow:structured-entry -->



#### Review

Iteration 21, 01a27c21-3571-7921-bed9-d74e4f4372d8, implementation ready, documentation needs work.

#### Findings

The command summary understated PR creation.

#### Scope Notes

No implementation findings or test gaps.


### 2026-12-16T01:06:57+01:00 - review-resolution: Review 21 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Clarified both summary and long help while retaining commit and reconciliation behavior.

#### Changes

Updated agent_flow/cli.py to describe conditional PR creation, reporting and warnings.

#### Verification

Verified both agent --help and agent commit-and-publish --help via uv run --active agent-flow in the project environment.


### 2026-12-16T01:18:27+01:00 - verification: Verification run 28

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests passed in order. =========== 1646 passed, 3 skipped, 33 warnings in 671.90s (0:11:11) ===========


### 2026-12-16T01:31:07+01:00 - review: Implementation review 22

<!-- agent-flow:structured-entry -->



#### Review

Iteration 22, 01a27c37-01cf-75c3-a441-f347ac290d57, implementation ready, documentation needs work.

#### Findings

Document and exercise a failed trunk refresh when a PR closes during push.

#### Scope Notes

No code change needed.


### 2026-12-16T01:31:07+01:00 - review-resolution: Review 22 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the coverage and guide gap.

#### Changes

Updated docs/workspaces.md and the post-receive scenario in tests/test_catch_up.py to cover loss of read access after the push.

#### Verification

All three closure cases passed. The unavailable trunk case verifies the retained commit on the remote, unchanged local head, warning, retry guidance and absence of PR writes.


### 2026-12-16T01:41:37+01:00 - verification: Verification run 29

No dependency metadata changed. uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests passed in order. =========== 1647 passed, 3 skipped, 33 warnings in 588.79s (0:09:48) ===========


### 2026-12-16T01:52:45+01:00 - review: Implementation review 23

<!-- agent-flow:structured-entry -->



#### Review

Iteration 23, reviewer 01a27c4c-3db7-7960-ac4f-7c26ffd76f06. Implementation and documentation both returned ready.

#### Findings

No findings or test gaps.

#### Scope Notes

The reviewer checked the active brief, workspace changes, canonical documentation and testing checklist. The three nonblocking reference matches describe examples or generated output.


### 2026-12-16T01:53:30+01:00 - activity: commit-and-publish (21b51e6e1bb5)

Started.

### 2026-12-16T01:53:35+01:00 - activity: commit-and-publish (21b51e6e1bb5)

Committed e6242e3d311bb78406ab0fbcd782031071fef78f on small-tweaks: Add recursive submodules and reviewed PR publishing

### 2026-12-16T01:53:52+01:00 - activity: commit-and-publish (21b51e6e1bb5)

kardaj/agent-flow small-tweaks: Merged kardaj/agent-flow/main (b0f8c7583900a975bb380782666564f41843e078) as 2a2ad3e441c25a90f383d93b4e81b943ce65c5da.. Review required.

### 2026-12-16T01:53:52+01:00 - activity: commit-and-publish (21b51e6e1bb5)

kardaj/agent-flow small-tweaks: checked origin/small-tweaks and kardaj/agent-flow/main.

### 2026-12-16T01:53:52+01:00 - activity: commit-and-publish (21b51e6e1bb5)

kardaj/agent-flow: still local at 2a2ad3e441c25a90f383d93b4e81b943ce65c5da.

### 2026-12-16T01:53:52+01:00 - activity: commit-and-publish (21b51e6e1bb5)

Review required. Check the updated code and call agent commit-and-publish again when ready. Run verification and independent implementation review against the active brief first.

### 2026-12-16T02:00:27+01:00 - verification: Verification run 30

Publication committed e6242e3 and incorporated main b0f8c75 as 2a2ad3e before pushing. No dependency metadata changed. Ruff format check, Ruff check, mypy and pytest passed in order on the merged head. =========== 1650 passed, 3 skipped, 33 warnings in 360.63s (0:06:00) ===========


### 2026-12-16T02:15:19+01:00 - review: Implementation review 24

<!-- agent-flow:structured-entry -->



#### Review

Iteration 24, reviewer 01a27c5d-7573-7630-9262-953e4b57c34e. Both implementation and documentation reviews returned ready for merged commit 2a2ad3e.

#### Findings

No findings or test gaps.

#### Scope Notes

The reviewer confirmed coverage of all six brief scenarios after catch-up with main.


### 2026-12-16T02:15:34+01:00 - activity: commit-and-publish (2656ac980513)

Started.

### 2026-12-16T02:15:56+01:00 - activity: commit-and-publish (2656ac980513)

kardaj/agent-flow small-tweaks: checked origin/small-tweaks and kardaj/agent-flow/main.

### 2026-12-16T02:15:59+01:00 - activity: commit-and-publish (2656ac980513)

Pushed 2a2ad3e441c25a90f383d93b4e81b943ce65c5da to origin/small-tweaks (kardaj/agent-flow).

### 2026-12-16T02:16:25+01:00 - activity: commit-and-publish (2656ac980513)

kardaj/agent-flow small-tweaks: created PR #14 https://github.com/kardaj/agent-flow/pull/14

### 2026-12-16T02:16:39+01:00 - activity: watch (23867ec96210)

Started.

### 2026-12-16T02:39:29+01:00 - activity: watch (23867ec96210)

kardaj/agent-flow small-tweaks: checks_finished, head 2a2ad3e441c25a90f383d93b4e81b943ce65c5da PR #14.

### 2026-12-16T02:39:34+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->



#### Review

The watch returned checks_finished for [PR #14](https://github.com/kardaj/agent-flow/pull/14) at 2a2ad3e. Both checks succeeded, with full details available and none pending or failed.

#### Findings

[Test and lint job 153065178661](https://github.com/kardaj/agent-flow/actions/runs/49691232347/job/153065178661) passed and requires no action. [Test and lint job 153064943932](https://github.com/kardaj/agent-flow/actions/runs/49691164124/job/153064943932) also passed and requires no action. No comments arrived.

#### Scope Notes

The PR remains open. Continue watching the same head without code changes.


### 2026-12-16T02:39:50+01:00 - activity: watch (e50b1ed4432f)

Started.

### 2026-12-16T06:44:29+01:00 - activity: watch (e50b1ed4432f)

kardaj/agent-flow small-tweaks: merged, head 2a2ad3e441c25a90f383d93b4e81b943ce65c5da PR #14.
