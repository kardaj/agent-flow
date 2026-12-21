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

Pending CI and PR feedback. The implementation agent owns this handoff. After publishing, run agent-flow agent watch on the published head, inspect all checks and feedback, record triage and dispositions in this workbook and resolve confirmed in-scope findings with renewed verification and review. Guarded completion and archive must wait for settled results, feedback dispositions and confirmed delivery. This CLI change has no separate deployment or live pilot requirement.

## Workflow learnings

- Missing docs:
- Missing tests:
- Repeated ambiguity:
- Suggested project hook:
- Suggested prompt improvement:
### 2026-12-21T10:38:36+01:00 - decision: Scope and reviewer ownership

The existing implementation review launches three local assignments per changed repository. Correctness retains the ordinary sign-off identity. Verification owns any required documentation assessment. The workspace coordinator retains the workspace identity. Each managed assignment inherits implementation review selection. Local execution state records activation and observed PR bases. No review-time fetch, separate publication step or additional operator setting is required.


### 2026-12-21T10:52:26+01:00 - implementation: Whole-brief review and scenario verification

<!-- agent-flow:structured-entry -->

Implemented cumulative local discovery and parallel role assignments in the existing review command. Updated workflow, gate, workspace, configuration and testing guidance.

1. Direct CLI coverage in test_activation_and_pr_inventory checks the start commit, earlier work after PR creation, a subsequent fix, every prompt and local transport activity. Captured prompts are checked for distinct role obligations, unchanged consumers and requirements without edits. The instructions distinguish unrelated candidates. Model judgement remains unmeasured.
2. Direct CLI coverage in test_catch_up_review_target_changes follows a release target through advancement, retarget and closure. The activation journey also covers staged rename, deletion and untracked paths. test_direct_trunk_review_inventory verifies all three prompts preserve activation and cumulative committed paths through a direct trunk push, a retry and a later fix. test_legacy_inventory_without_start and test_independent_member_bases directly check unavailable activation history, blocked and ready fallback assessments, separate PR bases in one workspace, and local discovery. test_first_observed_closed selects the most recently updated of two matching terminal PRs on a reused branch and checks disclosure and activation fallback when a PR is initially seen closed. The legacy case commits a mapped guide, leaves a clean checkout and confirms that Verification receives the page. test_stealth_source_and_retarget tracks source under changes/current in stealth mode, verifies staleness from source edits and an equal-base retarget, and replays older provider observations. The retarget case verifies that an unchanged HEAD no longer preserves approval when the comparison base changes.
3. Direct embedded and stealth coverage in test_parallel_roles verifies overlapping assignments and a missing failure-path test blocking sign-off. The same cases omit one Architecture citation, verify that sibling citations cannot substitute for it, then restore coverage for a ready retry. Documentation prompt, repair, artifact and finish journeys exercise applicable evidence checks.
4. test_managed_reference_only_review checks that one coordinator assesses documentation and supplies a fresh gate when there are no changed members. Direct workspace coverage in test_managed_workspace_independent_checklists and test_guarded_workspace_finish_requires_every_changed_member checks six independent assignments, the coordinator, the concurrency bound, shared checklist sections, reference evidence and conflicting outcomes.
5. test_change_during_inventory adds a path during discovery and verifies stale rejection. test_partial_role_failure verifies retention of a peer finding without an output log. test_role_disagreement checks that a workbook or delivery conflict blocks approval and remains visible. Superseded, interrupted, malformed, incomplete receipt, stale checkout and failed workspace rerun scenarios exercise gate and finish protections through the CLI. test_failed_workspace_rerun_blocks_finish_and_publication now interrupts two active managed reviewers, verifies process group cleanup and queued role suppression, and separately rejects a malformed Architecture result before coordination.
6. test_managed_claude_sessions checks independent Claude launch settings and rejects session reuse before transcript modification. Both managed launch paths check custom implementation selection. Existing configuration, provider, standalone specialist and ad hoc review scenarios exercise shared validation and provider selection. The default is checked for all roles including the workspace coordinator. Both storage modes check the CLI checklist in each assigned prompt with default and custom selections.

Verification passed in CI order with uv run --active ruff format --check agent_flow tests, ruff check agent_flow tests, mypy agent_flow and pytest tests. The foreground suite passed 2214 tests with 3 skips and 33 warnings. The earlier background run inherited ignored SIGINT. Foreground execution verified cancellation. git diff --check passed.

#### What Changed

Added execution-local baseline discovery, parallel local reviewers, and receipt checks for ordinary and workspace reviews.

#### Canonical And Brief Alignment

The existing implementation step and provider setting cover every assignment. Verification handles documentation and the workspace coordinator retains integration ownership.

#### Tests And Verification

The initial foreground CI sequence passed with 2,214 tests, three skips and 33 warnings. Scenarios 1 through 6 are detailed above.

#### Surprises And Struggles

The shell ignored interrupts for background tests. Foreground execution verified cancellation. The first independent review identified an approval freshness gap when the destination changed.

#### Workflow Learnings

Exercise changes to local tracking refs independently of source edits and include structured workbook headings before review.

#### Follow-Ups

Resolve the first independent review findings below and repeat verification.


### 2026-12-21T11:08:18+01:00 - review: Iteration 1

<!-- agent-flow:structured-entry -->

Reviewer 01a29804-5081-7ba0-8437-d15014de9799 returned needs work. Findings include approval freshness after retarget, incomplete implementation workbook sections, conflicting workspace guidance, missing legacy and mixed-base coverage, missing default selections and checklist prompt assertions. The documentation assessment also flagged the pre-existing queued 0045 duplicate. No publication was expected at this stage.

#### Review

Iteration 1 returned needs work from 01a29804-5081-7ba0-8437-d15014de9799.

#### Findings

Correct baseline freshness, complete the workbook, reconcile guidance and cover unavailable history, mixed targets, defaults and checklist delivery.

#### Scope Notes

Queued brief 0045 concerns a separate prior task. Its non-goals apply to that task and do not constrain 0053. No lifecycle change is authorized for 0045.


### 2026-12-21T11:40:46+01:00 - review-resolution: Iteration 1 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the approval freshness, incomplete workbook, canonical guidance and test coverage findings. The queued 0045 brief is outside this change. Its prior constraint on changing implementation review defined the scope of documentation repair work only. The approved 0053 brief explicitly changes that review. The queued status was preserved.

#### Changes

The workflow fingerprint now includes the effective comparison base per member via review_scope.py. Receipt and gate checks both consume it. Publication records observed closures, including during push. Updated docs/contact-surfaces.md, docs/documentation-map.md, docs/gate-records.md and docs/workspaces.md to clarify role ownership. Filled the structured implementation and review sections. Added installed CLI regressions in tests/test_catch_up.py and tests/test_agent_finish.py for stale approval at unchanged HEAD, fallback evidence, mixed workspace PR targets, local-only discovery, checklist delivery and default selections.

#### Verification

The five focused gate and publication cases passed. In CI order, uv run --active ruff format --check agent_flow tests, uv run --active ruff check agent_flow tests, uv run --active mypy agent_flow and uv run --active pytest tests passed. The full suite reported 2,218 passed, 3 skipped and 33 warnings. git diff --check and workbook validation passed.


### 2026-12-21T11:59:39+01:00 - review: Iteration 2

<!-- agent-flow:structured-entry -->



#### Review

Iteration 2 received needs work from 01a29830-ab03-7500-bc05-d1a2621c5e9a. No implementation defects were confirmed.

#### Findings

Add direct trunk publication and retry evidence, prompt obligations, and managed interruption and malformed-output checks. Clarify unavailable comparisons and local discovery versus compliance checks.

#### Scope Notes

The active execution predates the new start record. This review used checkout and workbook evidence. The local discovery guarantee concerns the PR baseline. The brief explicitly preserves existing policy screens.


### 2026-12-21T12:15:34+01:00 - review-resolution: Iteration 2 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the direct trunk, role guidance and managed failure coverage gaps and both documentation findings. The approved brief preserves policy screens. Its local-only discovery rule applies to selecting the comparison base. No change to the approved contract or provider access was needed.

#### Changes

tests/test_catch_up.py now captures per-role inventories across direct publication, retry and subsequent work, checks distinct role guidance and shared obligations, interrupts active managed assignments and rejects malformed Architecture output. docs/documentation-map.md describes fallback to available evidence. docs/gate-records.md distinguishes local PR discovery from compliance and provider access and states when committed paths are available.

#### Verification

Eight focused CLI cases passed. The full CI sequence passed with 131 files formatted, clean Ruff checks, successful mypy checks across 79 source files and 2,221 tests passed, 3 skipped and 33 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T12:32:14+01:00 - review: Iteration 3

<!-- agent-flow:structured-entry -->



#### Review

Iteration 3 received needs work from 01a29850-8528-7fd3-8b46-1a3b83568f6b.

#### Findings

Require per-role single-repository instruction and checklist evidence. Preserve conflicting workbook and delivery assessments and reject sign-off when they disagree. Correct the documentation-map description.

#### Scope Notes

The current execution predates scope tracking. Validators passed and no delivery is confirmed yet.


### 2026-12-21T12:46:24+01:00 - review-resolution: Iteration 3 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the ordinary repository checklist, conflicting completion assessments and guidance findings. Each applicable obligation must receive an independent response from each role. Consistent optional workbook gaps still block guarded finish under the existing completion policy. Conflicting assessments block the review itself.

#### Changes

agent_flow/workspace_coverage.py and workspace_review.py share checklist construction and evidence validation. agent_flow/cli.py supplies instruction and checklist obligations to ordinary roles, includes the coverage and completion fields in the report, and rejects conflicting workbook or delivery results. docs/documentation-map.md describes the scope of each role. tests/test_agent_finish.py exercises one omitted citation with complete siblings, a successful retry and conflicting workbook or delivery evidence.

#### Verification

All nine targeted cases passed. The full CI sequence passed with clean formatting, Ruff and mypy checks and 2,223 tests passed, 3 skipped and 33 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T12:57:39+01:00 - review: Iteration 4

<!-- agent-flow:structured-entry -->



#### Review

Iteration 4 received needs work from 01a2986c-bcd9-7861-a1ec-c3b5a36ffa1b.

#### Findings

Require completion fields for managed Verification with documentation, test conflicting workbook and delivery evidence in that mode, and make deletion coverage explicit in gate guidance.

#### Scope Notes

The first conflict checks covered ordinary Architecture. Verification with documentation uses a separate assessment schema and must still participate in completion checks.


### 2026-12-21T13:14:14+01:00 - review-resolution: Iteration 4 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted all iteration 4 findings. Managed single-repository Verification must assess completion in addition to documentation. The deletion behavior already existed and required clearer guidance.

#### Changes

agent_flow/cli.py now requires workbook and delivery fields for every managed ordinary role and compares all three without skipping documentation assessments. The review prompt includes completion guidance for Verification. tests/test_agent_finish.py exercises conflicting workbook and delivery outcomes with documentation and checks the pending receipt and rejected gate. Updated test_delivery_journey.py and test_policies.py to supply complete managed assessments. docs/gate-records.md explicitly covers committed and pending deletions.

#### Verification

All 13 focused tests passed. Ruff formatting and lint checks and mypy passed. The full foreground suite passed 2,225 tests with 3 skips and 33 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T13:36:25+01:00 - review: Iteration 5

<!-- agent-flow:structured-entry -->



#### Review

Iteration 5 received needs work from 01a29886-332e-7f10-a98f-6148b2c76e45.

#### Findings

Align workflow exclusions, test the earlier defect and advisory finding together, exercise non-ready roles and workspace completion-field conflicts, and clarify which role owns reference evidence.

#### Scope Notes

The reviewer assumed workspace members receive completion fields. In workspace_review.run only the coordinator calls assess with managed enabled. Member assessments use strict schemas and must reject unexpected completion fields. Test this boundary explicitly.


### 2026-12-21T13:56:50+01:00 - review-resolution: Iteration 5 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the exclusion, reference guidance, earlier defect and role coverage findings. The workspace completion conflict claim was not reproduced. In workspace_review.run the member tasks use assess with managed=False. Only the coordinator receives completion fields. The new negative test supplies an otherwise valid ready Architecture result with workbook and delivery fields that conflict with the configured coordinator result. The strict schema rejects it before coordination and leaves completion pending. Member findings and inspection gaps continue to affect readiness.

#### Changes

agent_flow/review_scope.py, workflow.py, cli.py and workspace_review.py share exclusions for fingerprinting, inventory and managed documentation selection. docs/documentation-map.md assigns structured local reference checks to Verification. tests/test_agent_finish.py and tests/test_catch_up.py exercise workflow exclusions across storage modes, earlier actionable and unrelated advisory findings together, non-ready results from all roles and rejection of unexpected member completion fields.

#### Verification

The first focused run passed 14 cases and exposed a documentation discovery mismatch in the mixed workspace. Both affected cases passed after sharing the filter. Formatting, lint and type checks passed. The full foreground suite passed 2,228 tests with 3 skips and 33 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T14:13:40+01:00 - review: Iteration 6

<!-- agent-flow:structured-entry -->



#### Review

Iteration 6 received needs work from 01a298ad-3e93-7620-8245-4f6ada453db5.

#### Findings

Respect workspace member storage when filtering changes/current paths and demonstrate staleness after editing tracked member source. Clarify report headings and repair scope.

#### Scope Notes

The workspace policy reserves changes/ only for embedded members. Other members can use that directory for source.


### 2026-12-21T14:28:58+01:00 - review-resolution: Iteration 6 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the member storage exclusion and documentation findings. In a workspace only embedded members reserve their changes directory. Source under that name in an unconfigured or stealth member must be inventoried and bound to the gate.

#### Changes

agent_flow/review_scope.py and agent_flow/workflow.py share member-aware exclusions for discovery and fingerprinting. tests/test_catch_up.py tracks changes/current/rules.py in an unconfigured member, checks all three inventories and verifies that editing the file invalidates a fresh gate. docs/documentation-map.md distinguishes managed report headings and identifies the assessments retained through a Verification correction on the same snapshot.

#### Verification

The three focused workspace cases passed. Formatting, lint and type checks passed. The full foreground suite passed 2,229 tests with 3 skips and 33 warnings. git diff --check and workbook validation passed. The operator requested checkout-local review and gate operations. uv run --active resolves the executable to this checkout’s .venv/bin/agent-flow and imports the local agent_flow/cli.py.


### 2026-12-21T15:04:10+01:00 - review: Iteration 7

<!-- agent-flow:structured-entry -->



#### Review

Iteration 7 was blocked. The checkout-local CLI launched Correctness 01a298ca-b703-7070-9e77-f03c45b7478d, Architecture 01a298ca-b704-72b2-9f6e-9a6557d01518 and Verification 01a298ca-bb7f-7f00-a9a4-d73628ea1c67 independently.

#### Findings

Reject Claude continuation options, bind discovery to the starting snapshot, preserve mapped guidance without a base, disclose first-observed terminal PRs, move configuration setup into a helper and document pending handoffs. The transcript also showed ordinary roles being instructed to emit workspace expansion rows that their schema did not recognize.

#### Scope Notes

The local CLI correctly reported the legacy missing baseline, all 26 modified files and the untracked review_scope.py. No publication has occurred. The implementation receipt remained pending.


### 2026-12-21T15:37:04+01:00 - review-resolution: Iteration 7 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the session independence, discovery timing, missing history, terminal PR, workbook handoff and named setup findings. Ordinary repository coverage now specifies exactly the required instruction and checklist rows. Reviewers retain additional document evidence in the narrative. Missing required evidence remains blocking.

#### Changes

workflow.py rejects managed Claude continuation options before launch. cli.py captures the initial snapshot before discovery. documentation.py and workspace_review.py include mapped guidance when the comparison base is missing. review_scope.py records first-observed terminal destinations, discloses unavailable pre-closure evidence and keeps the fingerprint stable if no comparison base is gained. workspace_coverage.py separates ordinary evidence instructions from workspace expansion rules. Updated owner and reviewer prompts, docs/gate-records.md, docs/documentation-map.md, and the open CI and feedback handoff above. tests/test_agent_finish.py and tests/test_catch_up.py cover these paths and use named configuration helpers.

#### Verification

Ten targeted cases passed. The first full run exposed a false stale gate when only an old closed PR identity became available. Three publication and baseline regressions passed after correcting the fingerprint. Formatting, lint and type checks passed. The full foreground suite passed 2,234 tests with 3 skips and 38 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T15:57:00+01:00 - review: Iteration 8

<!-- agent-flow:structured-entry -->



#### Review

Iteration 8 was blocked. The local CLI launched Correctness 01a29908-fd54-7050-a845-acf89b1650dc, Architecture 01a29908-fd6d-7373-a829-792f9834526e and Verification 01a29909-02aa-77d0-a10c-4d66d9ce2bee.

#### Findings

Select the latest relevant terminal PR on a reused branch. Check managed workspace rerun invalidation and reference-only documentation aggregation. Verification returned approved but the other roles found gaps and the receipt correctly remained pending. The transcript showed ordinary root-file citations rejected by the workspace path rule.

#### Scope Notes

No delivery yet. The accepted publication handoff remains open. Verify the workspace reset claim through the full CLI path including _prepare_gate_review.


### 2026-12-21T16:12:32+01:00 - review-resolution: Iteration 8 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed reused-branch terminal selection and the empty documentation assignment set in a reference-only workspace. The stale workspace approval claim did not reproduce. cli._prepare_gate_review calls workflow.restart_workspace_review before launching assignments. It invalidates the gate before resetting documentation evidence. All nine cases of test_failed_workspace_rerun_blocks_finish_and_publication started with a fresh gate and confirmed a required gate and refused finish and publication after the rerun. No duplicate gate reset was added.

#### Changes

publication.py now applies the existing PR selector across matching open and terminal requests before recording a closure. review_scope.py retains the selected terminal identity. workspace_review.py assigns documentation to the sole coordinator for managed reference-only workspaces. workspace_coverage.py accepts repository-relative root file citations for ordinary reviews, retaining the workspace member path rule. tests/test_catch_up.py, tests/test_workspaces.py and tests/test_agent_finish.py verify the selection, coordinator-only review and citation paths. Updated docs/workspaces.md and docs/gate-records.md.

#### Verification

Fourteen focused cases passed initially. The reference-only fixture lacked a provider exit status. It passed after setting an explicit successful exit and confirmed a single coordinator launch and fresh gate. The full CI sequence passed with clean formatting, lint and mypy checks and 2,235 tests passed, 3 skipped and 33 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T16:25:39+01:00 - review: Iteration 9

<!-- agent-flow:structured-entry -->



#### Review

Iteration 9 was blocked. The local CLI launched Correctness 01a29929-8ea5-7c62-90c9-4c0720243e28, Architecture 01a29929-8ea8-7431-a781-4380b3161c8e and Verification 01a29929-9438-7920-b53b-a59ed57a7409.

#### Findings

Respect ordinary stealth checkout source paths, reject older observations, bind approval to PR destinations with equal merge bases and surface completed peer findings when another assignment fails.

#### Scope Notes

The three-role run inspected the legacy local inventory and accepted the pending feedback handoff. No publication is confirmed.


### 2026-12-21T16:42:31+01:00 - review-resolution: Iteration 9 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted all four findings. The workspace exclusion fix from iteration 8 needed the analogous ordinary stealth rule. Observed PR identity and destination are relevant even when the comparison commit does not change. An older provider update must not overwrite newer information. Partial results provide diagnostics only.

#### Changes

agent_flow/review_scope.py, workflow.py and cli.py share storage-aware exclusions. The fingerprint includes the observed PR identity and destination. The observation writer compares provider update times under the record lock. workspace_review.py retains attributed successful reports and documentation findings when a sibling fails. docs/gate-records.md documents the rules. tests/test_catch_up.py checks stealth source visibility and gate freshness, equal-base retargeting and delayed open and closed observations. tests/test_agent_finish.py verifies a successful peer finding remains visible without a transcript.

#### Verification

Ten targeted cases passed. Formatting, lint and mypy passed. The full foreground suite passed 2,237 tests with 3 skips and 38 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T17:06:05+01:00 - review: Iteration 10

<!-- agent-flow:structured-entry -->



#### Review

Iteration 10 was blocked. The local CLI launched Correctness 01a29944-f0ee-7303-848b-984bf7d6166f, Architecture 01a29944-f0ee-7301-a7ef-d6e5fd5b7bde and Verification 01a29944-f699-79d2-9fad-b90e7e2bd17f.

#### Findings

Bind terminal destinations even without any baseline, retain the independent reviewer direction for documentation-enabled Verification, and impose an ordinary per-call deadline.

#### Scope Notes

The prior legacy exception preserved a gate across discovery of terminal metadata. That exception conflicted with the later decision to bind destination identity. The pending feedback handoff remains accepted.


### 2026-12-21T17:20:03+01:00 - review-resolution: Iteration 10 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted all three findings. Destination identity is part of review scope even for first-observed terminal PRs with no activation or previous comparison commit. The earlier legacy exception is superseded. Documentation-enabled Verification must receive the independence direction. A stalled provider needs a per-call deadline.

#### Changes

review_scope.py binds terminal identity without a base and retains the frozen comparison only for the same destination. tests/test_catch_up.py checks invalidation at identical HEAD, including a terminal destination change and publication retry. review.md.j2 now supplies the independent assignment direction to all managed roles. cli.py sets the one-hour single-repository deadline. tests/test_agent_finish.py verifies the documentation prompt and injects short timers to check stalled reviewer attribution, cleanup and invalidation. Updated docs/gate-records.md and docs/contact-surfaces.md.

#### Verification

Six focused tests passed. Formatting, lint and type checks passed. The full foreground suite passed 2,238 tests with 3 skips and 33 warnings. Workbook validation and git diff --check passed.


### 2026-12-21T17:39:34+01:00 - review: Iteration 11

<!-- agent-flow:structured-entry -->



#### Review

Iteration 11 was blocked. The local CLI launched Correctness 01a29967-6482-7e42-9f72-8106c98ae562, Architecture 01a29967-6482-7a10-b731-0fbbf64abd44 and Verification 01a29967-6bd5-7ad0-b56f-1fdd26046c7f.

#### Findings

Add direct embedded activation coverage, preserve PR discovery before a failed integration-base fetch and reuse the per-member path inventory in documentation selection.

#### Scope Notes

Verification approved the workbook. The other roles identified gaps, so the combined result withheld sign-off.


### 2026-12-21T17:55:59+01:00 - review-resolution: Iteration 11 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted all three findings. An open PR's destination matters even when fetching its target fails. Managed documentation selection can reuse the review inventory. Embedded activation needed direct coverage.

#### Changes

Record the discovered PR before fetching and refresh its target on success. Use the prepared committed, staged, unstaged and untracked paths for managed documentation selection in ordinary and workspace reviews. Added separate regressions for embedded activation and failed target fetches.

#### Verification

Both targeted regressions passed. Formatting, lint, type checks and git diff --check passed. The full suite passed with 2240 passed, 3 skipped and 33 warnings.


### 2026-12-21T18:15:23+01:00 - review: Iteration 12

<!-- agent-flow:structured-entry -->



#### Review

Iteration 12 was blocked. The local CLI launched Correctness 01a29988-3333-7691-a8dc-7e040e685cda, Architecture 01a29988-3332-7ac0-8368-e1450ee4d5e5 and Verification 01a29988-35d8-77d3-94d2-58384629caaf.

#### Findings

Correctness identified concurrent PR observations during embedded activation. Verification requested a watch-first terminal observation regression and matching guidance.

#### Scope Notes

Architecture approved. The consolidated review withheld sign-off on the conflicting workbook assessments and incomplete verification evidence.


### 2026-12-21T18:19:39+01:00 - review-resolution: Iteration 12 resolutions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted both findings. The embedded observer completed despite a held activation lock before the fix. Watch already retained the resolved comparison point on merge, but that path needed direct coverage and documentation.

#### Changes

Embedded PR observation takes the activation lock before checking the active brief and then uses the existing scope lock. External activation publishes its binding after the baseline is saved. Added a concurrent observation regression that verifies both records survive and an earlier gate becomes stale. Added an installed watch regression with a subsequent inventory check and updated docs/gate-records.md to include watch.

#### Verification

Both targeted tests, formatting, lint, type checks and git diff --check passed. The full suite completed with 2,242 passed, 3 skipped and 38 warnings in 12 minutes 52 seconds. The operator requested no further review rounds. No new review or gate approval was performed as part of this verification.


### 2026-12-21T18:20:06+01:00 - activity: commit-and-publish (7196974eaf32)

Started.

### 2026-12-21T18:20:12+01:00 - activity: commit-and-publish (7196974eaf32)

kardaj/agent-flow: committed Add parallel managed implementation reviews (c49c33da7afb494bdbccfdf7219303b82a6ed140 on multi-facetted-review).

### 2026-12-21T18:21:15+01:00 - activity: commit-and-publish (7196974eaf32)

kardaj/agent-flow/multi-facetted-review: GitHub could not establish the PR destination. Completed local steps retained. Check the command diagnostic and retry.

### 2026-12-21T18:21:15+01:00 - activity: commit-and-publish (7196974eaf32)

/Volumes/ExtSSD/Projects/kardaj/agent-flow multi-facetted-review: catch-up failed; completed local steps retained.

### 2026-12-21T18:21:15+01:00 - activity: commit-and-publish (7196974eaf32)

Failed (RuntimeError); see command output.

### 2026-12-21T18:22:05+01:00 - activity: commit-and-publish (90e4d704ec8f)

Started.

### 2026-12-21T18:22:11+01:00 - activity: commit-and-publish (90e4d704ec8f)

kardaj/agent-flow: committed Add design simplicity and invariants guidance (c607d9d0d7bf2147ecbbcd5b9ae4c62fedcc5ddd on multi-facetted-review).

### 2026-12-21T18:23:24+01:00 - activity: commit-and-publish (90e4d704ec8f)

kardaj/agent-flow/multi-facetted-review: GitHub could not establish the PR destination. Completed local steps retained. Check the command diagnostic and retry.

### 2026-12-21T18:23:24+01:00 - activity: commit-and-publish (90e4d704ec8f)

/Volumes/ExtSSD/Projects/kardaj/agent-flow multi-facetted-review: catch-up failed; completed local steps retained.

### 2026-12-21T18:23:24+01:00 - activity: commit-and-publish (90e4d704ec8f)

Failed (RuntimeError); see command output.

### 2026-12-21T18:23:49+01:00 - activity: commit-and-publish (4ec7c4e57a90)

Started.

### 2026-12-21T18:27:31+01:00 - activity: commit-and-publish (4ec7c4e57a90)

kardaj/agent-flow/multi-facetted-review: GitHub could not establish the PR destination. Completed local steps retained. Check the command diagnostic and retry.

### 2026-12-21T18:27:31+01:00 - activity: commit-and-publish (4ec7c4e57a90)

/Volumes/ExtSSD/Projects/kardaj/agent-flow multi-facetted-review: catch-up failed; completed local steps retained.

### 2026-12-21T18:27:31+01:00 - activity: commit-and-publish (4ec7c4e57a90)

Failed (RuntimeError); see command output.

### 2026-12-21T18:27:35+01:00 - activity: commit-and-publish (8e26c6add2c4)

Started.

### 2026-12-21T18:31:13+01:00 - activity: commit-and-publish (8e26c6add2c4)

kardaj/agent-flow/multi-facetted-review: GitHub could not establish the PR destination. Completed local steps retained. Check the command diagnostic and retry.

### 2026-12-21T18:31:13+01:00 - activity: commit-and-publish (8e26c6add2c4)

/Volumes/ExtSSD/Projects/kardaj/agent-flow multi-facetted-review: catch-up failed; completed local steps retained.

### 2026-12-21T18:31:13+01:00 - activity: commit-and-publish (8e26c6add2c4)

Failed (RuntimeError); see command output.

### 2026-12-21T18:33:21+01:00 - activity: commit-and-publish (87401e909542)

Started.

### 2026-12-21T18:33:55+01:00 - activity: commit-and-publish (87401e909542)

kardaj/agent-flow multi-facetted-review: Merged kardaj/agent-flow/main (fafc55262c6a7091d09782f6d766d893346d2c9f) as e16b477782d678cfc0f051ac051512b5b0e31ab6.. Review required.

### 2026-12-21T18:33:55+01:00 - activity: commit-and-publish (87401e909542)

kardaj/agent-flow multi-facetted-review: checked origin/multi-facetted-review and kardaj/agent-flow/main.

### 2026-12-21T18:33:55+01:00 - activity: commit-and-publish (87401e909542)

kardaj/agent-flow: still local at e16b477782d678cfc0f051ac051512b5b0e31ab6.

### 2026-12-21T18:33:55+01:00 - activity: commit-and-publish (87401e909542)

Review required. Check the updated code and call agent-flow commit-and-publish again when ready.
