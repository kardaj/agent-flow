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
### 2026-12-17T11:52:42+01:00 - implementation: Validate documentation at the member checkout

<!-- agent-flow:structured-entry -->

Reproduced the exact scope diagnostic and blocked verdict with the installed CLI in a disposable mixed workspace before changing production code. The embedded control and both negative controls passed. In agent_flow/doc_refs.py reject only aggregate workspace mode. This keeps the original member paths, base, exclusions and execution overlay intact. The repository selection rules in docs/workspaces.md and the incomplete coverage rule in docs/documentation-map.md already describe the intended behavior. No CLI syntax, prompt or policy changes are needed.

Direct coverage in tests/test_workspaces.py uses real temporary repositories and StructuredReviewProvider. Scenarios 1 and 2 use the mixed and embedded rows of test_workspace_review_validates_each_guide_and_allows_signoff to check the three guide entries, catalog bases and workspace gate. Scenario 3 uses test_execution_guide_replaces_deleted_registration_only_for_its_owner to compare a replacement registration and reference findings across members and workspaces. Scenario 4 uses test_mixed_review_blocks_on_missing_member_base to verify the diagnostic and refused gate. Scenario 5 uses test_workspace_root_cannot_validate_docs to protect standalone validation. No live member repositories or providers are needed for these tests.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-12-17T12:26:40+01:00 - verification: All five regression scenarios and repository checks passed

Before the fix, the mixed case failed with the scope diagnostic for guides/api and combined blocked. The other three initial cases passed. After the fix, uv run --active ruff format --check agent_flow tests and uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed for 69 files. All five focused cases passed. uv run --active pytest tests completed with 1826 passed, 3 skipped and 33 warnings. git diff --check passed. Dependency metadata was unchanged.


### 2026-12-17T12:36:24+01:00 - activity: commit-and-publish (54fec399a4ec)

Started.

### 2026-12-17T12:36:27+01:00 - activity: commit-and-publish (54fec399a4ec)

Committed 2bdfe355a816369dadb50e02bbc77f5aafceff95 on workspace-stealth-bugfix: Fix documentation validation for stealth workspace members

### 2026-12-17T12:36:52+01:00 - activity: commit-and-publish (54fec399a4ec)

kardaj/agent-flow workspace-stealth-bugfix: checked origin/workspace-stealth-bugfix and kardaj/agent-flow/main.

### 2026-12-17T12:36:55+01:00 - activity: commit-and-publish (54fec399a4ec)

Pushed 2bdfe355a816369dadb50e02bbc77f5aafceff95 to origin/workspace-stealth-bugfix (kardaj/agent-flow).

### 2026-12-17T12:37:24+01:00 - activity: commit-and-publish (54fec399a4ec)

kardaj/agent-flow workspace-stealth-bugfix: created PR #18 https://github.com/kardaj/agent-flow/pull/18

### 2026-12-17T12:37:37+01:00 - activity: watch (d39b1698e53d)

Started.

### 2026-12-17T13:05:12+01:00 - activity: watch (d39b1698e53d)

kardaj/agent-flow workspace-stealth-bugfix: checks_finished, head 2bdfe355a816369dadb50e02bbc77f5aafceff95 PR #18.

### 2026-12-17T13:05:25+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->

Watch returned checks_finished for https://github.com/kardaj/agent-flow/pull/18 at 2bdfe355a816369dadb50e02bbc77f5aafceff95. Aggregate SUCCESS with two successful checks, zero failures and zero pending. Full details were available. Test and lint job 154272705930 passed and requires no action. Test and lint job 154272425052 passed and requires no action. No comments were reported. PR remains open.

#### Review

#### Findings

#### Scope Notes


### 2026-12-17T13:05:29+01:00 - activity: watch (e8faedff76c2)

Started.

### 2026-12-17T13:25:16+01:00 - activity: watch (e8faedff76c2)

kardaj/agent-flow workspace-stealth-bugfix: merged, head 2bdfe355a816369dadb50e02bbc77f5aafceff95 PR #18.

### 2026-12-17T13:25:28+01:00 - verification: PR 18 delivery confirmed

The terminal Agent Flow watch reported https://github.com/kardaj/agent-flow/pull/18 merged at head 2bdfe355a816369dadb50e02bbc77f5aafceff95 on 2026-12-17 at 12:25:16 UTC. No terminal comments. Both Test and lint jobs passed on this head as recorded in External review 1. The local branch matches the published head and the working tree is clean. The finish check requires fresh independent sign-off covering delivery.


### 2026-12-17T13:44:58+01:00 - verification: Post-merge verification on the delivered PR head

At 2bdfe355a816369dadb50e02bbc77f5aafceff95 with a clean checkout, the ordered managed uv checks passed. Ruff format checked 107 files, Ruff lint passed, mypy passed for 69 source files and pytest tests reported 1826 passed, 3 skipped and 33 warnings. No dependency metadata changed.


### 2026-12-17T13:52:29+01:00 - review: Delivery review 1

<!-- agent-flow:structured-entry -->

Reviewer 01a28408-e076-79b3-9fe5-c969b90991b1 returned needs work. The execution guide test appends a valid registration inline in violation of docs/testing.md Review Checklist. No behavioral gaps. Documentation review flagged three stale links and a missing maintained rollout plan in the 0042 archive. Commit 18073f9 archived 0042 before activation of this target. The 0046 implementation commit 2bdfe35 did not change those records. No PR feedback was received.

#### Review

#### Findings

#### Scope Notes


### 2026-12-17T14:07:56+01:00 - review-resolution: Delivery review 1 dispositions

<!-- agent-flow:structured-entry -->

Accepted the test checklist finding. In tests/test_workspaces.py, register_guide now creates normal documentation registrations for both the execution replacement test and the three-member fixture. This is setup refactoring only, with unchanged assertions and production behavior. Ruff check --fix and format, ordered Ruff format check, lint, mypy and the full pytest suite passed (1826 passed, 3 skipped, 33 warnings). git diff --check passed.

The three broken archive links and missing maintained 0042 transition plan are separate out-of-scope archive issues. Verified the paths in changes/done/0042-scoped-stealth-configuration-overlays/CHANGE.md line 81 and the absent PLAN.md. Both predate 0046 implementation at baseline 18073f9. No changes to those records or adoption claims. The scoped-reader rollout remains open pending evidence for every machine and automation environment. The test-only follow-up is local and is not included in merged PR 18.

#### Dispositions

Accepted the inline setup finding. The stale archive links and missing rollout plan belong to the separate 0042 archive commit and remain outside 0046.

#### Changes

Extracted register_guide in tests/test_workspaces.py and reused it for both setups. No production changes.

#### Verification

Ruff formatting and lint, mypy and git diff --check passed. The full suite passed with 1826 passed and 3 skipped.


### 2026-12-17T14:16:21+01:00 - review: Follow-up review 2

<!-- agent-flow:structured-entry -->

Reviewer 01a2841d-ecce-73a3-8017-463b59d7d2b3 returned needs work. Scenario 3 omitted a direct check of the infra reference member, and the previous resolution narrative left three structured sections empty. Confirmed both by inspection and agent-flow agent workbook validate. Documentation was ready and the earlier helper correction was accepted. No production defect reported.

#### Review

Iteration 2, reviewer 01a2841d-ecce-73a3-8017-463b59d7d2b3, needs work.

#### Findings

Check isolation for infra and complete the structured resolution sections.

#### Scope Notes

Only test coverage and workbook structure are affected. Documentation passed.


### 2026-12-17T14:30:37+01:00 - review-resolution: Follow-up review 2 dispositions

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted both the missing reference-member coverage and the incomplete workbook sections. Neither required a production change.

#### Changes

In tests/test_workspaces.py, the unchanged infra reference now has its own stealth registration. Scenario 3 checks the effective documentation map contains only its original guide and that infra stays out of the changed-member evidence. The API scan, library isolation and second workspace control remain covered. Filled the structured sections of Delivery review 1 dispositions in changes/current/WORKBOOK.md.

#### Verification

The focused execution guide test passed. Ruff formatting, lint, mypy, git diff --check and workbook validation passed. The full suite reported 1826 passed, 3 skipped and 33 warnings.


### 2026-12-17T14:42:58+01:00 - activity: commit-and-publish (9f1f65d893d6)

Started.

### 2026-12-17T14:43:09+01:00 - activity: commit-and-publish (9f1f65d893d6)

Committed a124cd2669a8b1c17962f93d6b389dd7592c0614 on workspace-stealth-bugfix: Test guide registration ownership across workspace members

### 2026-12-17T14:44:17+01:00 - activity: commit-and-publish (9f1f65d893d6)

kardaj/agent-flow workspace-stealth-bugfix: Merged kardaj/agent-flow/main (a5df0eef93e8a7ebf3a40466c0d595cca3829211) as 47a4ec8bffd9c857522a88d8f53d2ca34d17148e.. Review required.

### 2026-12-17T14:44:17+01:00 - activity: commit-and-publish (9f1f65d893d6)

kardaj/agent-flow workspace-stealth-bugfix: checked origin/workspace-stealth-bugfix and kardaj/agent-flow/main.

### 2026-12-17T14:44:17+01:00 - activity: commit-and-publish (9f1f65d893d6)

kardaj/agent-flow: still local at 47a4ec8bffd9c857522a88d8f53d2ca34d17148e.

### 2026-12-17T14:44:17+01:00 - activity: commit-and-publish (9f1f65d893d6)

Review required. Check the updated code and call agent commit-and-publish again when ready. Run verification and independent implementation review against the active brief first.

### 2026-12-17T15:56:46+01:00 - implementation: Adapt regression fixtures to coordinated workspace review

<!-- agent-flow:structured-entry -->

Catch-up merged main a5df0ee (PR 19) at 47a4ec8. The first merged-head suite failed four tests because the old fake responses lacked coordinated review coverage. With assignment evidence supplied, the focused run passed four cases and reproduced one outdated assertion. Sign-off was correctly denied, now with the coordinated receipt diagnostic. Updated tests/test_workspaces.py to model member and coordinator responses, provide documentation obligations, locate the evidence before the new coverage instructions and check the new gate diagnostic. Scenarios 1 and 2 retain per-repository and gate checks. Scenario 3 also checks readiness for the owner. Scenario 4 rules out missing or invalid coverage as the blocker. Scenario 5 needs no provider and remains unchanged. No production changes.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups

