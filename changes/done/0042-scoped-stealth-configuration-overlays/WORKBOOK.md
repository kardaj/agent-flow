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
### 2026-12-15T22:09:43+01:00 - implementation: Scoped stealth resolution and publication

<!-- agent-flow:structured-entry -->

Registered selection follows project, branch, checkout, local and execution. Sparse TOML patches and complete intended files use preview tokens. A local change never needs remote access. The shared path uses a fresh catalog clone. The first suite ran 1,634 cases with six failures. Updated prompt tests to preserve registered selection and changed comment-only assertions to check semantic freshness. Kept implementation workspace_changed detail including @configuration. Reverification started.

Scenario 1. Installed CLI mobile regression in test_overlays exercises the four guides, Testing heading, missing guide and both develop prompts. The workspace reference test exercises the same resolver across two workspaces.
Scenario 2. Scope order and execution ownership cover two checkouts, switching and another checkout rejecting the attempt. The workspace reference test verifies member isolation.
Scenario 3. Component rule replacement, explicit removal, list replacement, sibling preservation and clearing run through the installed CLI.
Scenario 4. Detached writes, missing execution, ambiguous member and corrupt local state are covered by the overlay and workspace tests. A competing edit invalidates approval.
Scenario 5. The mobile test selects embedded, forced stealth and explicit complete files. Invalid paths and checklist sections fail before writing.
Scenario 6. The evidence test checks affected versus unrelated changes. Gate record and stealth tests exercise identical semantic input with changed bytes. The same hash comparison applies when an override becomes redundant.
Scenario 7. A reference clone promotes against a disposable remote with an independently published guide after missing and inaccessible trunk failures. The test checks two workspace IDs, unchanged preview bytes, concurrent edits and approved retirement. Per-gate impact runs through the evidence test.

#### What Changed

Implemented layer selection, preview, publication and effective evidence.

#### Canonical And Brief Alignment

0042 requires feature isolation and offline resolution in all review contexts.

#### Tests And Verification

The scenario evidence above covers the initial suite. Six assertions needed reconciliation.

#### Surprises And Struggles

Explicit configuration in generated commands bypassed inherited overlays.

#### Workflow Learnings

Keep registered selection in all downstream commands.

#### Follow-Ups

Verify the revised semantics with the full suite.


### 2026-12-15T22:16:29+01:00 - implementation: 0042 verification

<!-- agent-flow:structured-entry -->

Required formatting, lint and mypy passed. Full suite passed with 1631 passed, 3 skipped and 33 warnings. Log /private/tmp/af42-verify3.log. Scenario coverage recorded in the preceding implementation entry.

#### What Changed

Adjusted command expectations and preserved workspace change details.

#### Canonical And Brief Alignment

Shared configuration remains portable and requires compatible trunk inputs.

#### Tests And Verification

Formatting, lint, mypy and 1,631 tests passed. Three tests skipped.

#### Surprises And Struggles

The workspace_changed report needs its changed files list.

#### Workflow Learnings

Check gate freshness and reason independently.

#### Follow-Ups

Request independent review.


### 2026-12-15T22:38:06+01:00 - review: Implementation review 1

<!-- agent-flow:structured-entry -->

01a27b90-930a-7452-86cd-1296ae8b373a reported needs work. Separate retirement approval, validate workbook sections, strengthen scenarios 1–7, resolve conflicting configuration guidance and include aliases in workspace impact. The historical 0041 link is outside scope.

#### Review

Iteration 1 by 01a27b90-930a-7452-86cd-1296ae8b373a reported needs work.

#### Findings

Separate retirement from sharing, complete workbook, expand scenario assertions, align prompts and docs, and resolve impact by project identity.

#### Scope Notes

Historical reference under done/0041 predates this work. No new reference blocker.


### 2026-12-15T22:40:01+01:00 - review-resolution: Review 1 remediation

<!-- agent-flow:structured-entry -->

Three focused regressions failed before correction in /private/tmp/af42-red.log. Registered project aliases now determine workspace and catalog matching. Retirement follows successful publication with a fresh preview and separate approval. Completed empty workbook sections. Revised contributor guidance, configuration prompt, contact surfaces and storage guide. Added installed CLI assertions for both workspaces, member-specific execution, four mobile guides, provenance, preserved bytes, gate impact and reopening.

#### Dispositions

Confirmed and corrected the approval, workbook, guidance and alias findings. Added coverage for every requested gap. Left the unrelated historical link unchanged.

#### Changes

scoped_config.py separates --retire from sharing and resolves the unique registered catalog entry. config_evidence.py includes all registered aliases. workflow.py and configure.md.j2 now support workspace previews. AGENTS.md, contact-surfaces.md and storage-modes.md explain selection and approval. test_overlays.py and test_workspaces.py cover the seven scenario groups.

#### Verification

All 13 focused tests passed after three failing regression cases. Ruff and mypy passed. Complete rerun recorded in /private/tmp/af42-verify4.log.


### 2026-12-15T23:04:02+01:00 - review: Implementation review 2

<!-- agent-flow:structured-entry -->

01a27bad-098c-7fe0-8c07-c5701a740eea blocked. Detached explicit execution rejected. Clarify approval and isolation guidance. Reference check timed out.

#### Review

Review 2 by 01a27bad-098c-7fe0-8c07-c5701a740eea was blocked after the suite passed 1,636 tests with three skips.

#### Findings

Execution overrides incorrectly depended on the branch. Clarify isolation and consent. The documentation reviewer timed out validating references.

#### Scope Notes

Standalone and workspace execution ownership must survive branch changes. Named branch and local selections remain unavailable while detached.


### 2026-12-15T23:04:28+01:00 - review-resolution: Review 2 remediation

<!-- agent-flow:structured-entry -->

Detached execution selection and documentation clarification.

#### Dispositions

Confirmed detached failure with a focused installed CLI test using two owned executions. Both guidance findings accepted. Repeated the reference check successfully.

#### Changes

overlays.py uses workspace, execution and checkout within the project for execution overrides. test_overlays.py verifies detached selection, isolation and branch recovery. Updated storage-modes.md and prompt-workflow-philosophy.md.

#### Verification

The regression failed with a named branch error in /private/tmp/af42-red2.log. The full agent-flow agent validate docs --base origin/main report at /private/tmp/af42-refs2.json contains 19 pre-existing findings, none introduced. Its only blocker is the unrelated archived 0041 link at line 38. Full suite rerun log at /private/tmp/af42-verify5.log.


### 2026-12-15T23:50:31+01:00 - review: Implementation review 4

<!-- agent-flow:structured-entry -->

Iteration 3 terminated without a verdict. Iteration 4 by 01a27bd1-3bcf-7431-82db-cf82e9b1fa9a needs work. Test invalid write paths, update migration guidance and reconcile gate reader compatibility.

#### Review

01a27bd1-3bcf-7431-82db-cf82e9b1fa9a reported needs work after 1637 tests passed and three skipped.

#### Findings

Add write-path assertions for invalid selections. Update configuration migration instructions and protect scoped evidence from file-only readers.

#### Scope Notes

The historical 0041 link is unchanged. Earlier approved plans describe their own migrations.


### 2026-12-15T23:50:56+01:00 - review-resolution: Reader compatibility and selection coverage

<!-- agent-flow:structured-entry -->

Preserve the version 2 envelope and prevent older readers from accepting new scoped brief gates.

#### Dispositions

Accepted both test gaps and the migration guidance findings. Reproduced the compatibility issue with a failing comparison against the earlier reader. Kept the version 2 encoding and made scoped hashes incompatible with the earlier file-only comparison without assuming deployment state.

#### Changes

workflow.py binds scoped brief evidence to settings. test_overlays.py and test_workspaces.py cover both write refusals and file-only readers. documentation-map.md, storage-modes.md and gate-records.md explain migration and how 0042 extends 0023 and 0027. Preserved original plan records.

#### Verification

Four focused tests passed with formatting, lint and mypy. Full verification log at /private/tmp/af42-verify6.log.


### 2026-12-16T00:16:31+01:00 - review: Implementation review 5

<!-- agent-flow:structured-entry -->

01a27bec-d5c1-72a3-99dc-7225546c2aaa needs work. Aggregate gate impact for multiple matching members. Clarify prompt and CLI help ownership.

#### Review

Iteration 5 by 01a27bec-d5c1-72a3-99dc-7225546c2aaa needs work after 1638 tests passed with 3 skips.

#### Findings

Multiple alias contexts can mask stale or unavailable evidence. Clarify single-page help ownership.

#### Scope Notes

0024 is a separate unstarted todo. 0027 scanner deployment and legacy reference findings are outside this objective.


### 2026-12-16T00:17:00+01:00 - review-resolution: Aggregate member evidence

<!-- agent-flow:structured-entry -->

Regression reproduced in both alias orders and for an unavailable sibling.

#### Dispositions

Confirmed both member orders failed the new CLI scenario before the change. Accepted the guidance clarification without implementing the separate help redesign.

#### Changes

config_evidence.py aggregates matching contexts with stale then unavailable priority. test_workspaces.py exercises both alias orders and inaccessible siblings. prompt-workflow-philosophy.md keeps sequencing in prompts.

#### Verification

Both new tests passed after correction. Formatting, lint and mypy passed. Complete rerun at /private/tmp/af42-verify7.log.


### 2026-12-16T00:42:27+01:00 - review: Implementation review 6

<!-- agent-flow:structured-entry -->

01a27c09-2617-7ee2-bc39-f615a52f7318 blocked. Strengthen evidence preservation, checkout isolation and partial retirement coverage. Clarify effective fingerprints. Deployment evidence is outside this non-rollout change.

#### Review

Iteration 6 by 01a27c09-2617-7ee2-bc39-f615a52f7318 blocked. 1640 tests passed with 3 skips.

#### Findings

Strengthen invalid selection and retirement tests. Clarify fingerprint wording and rollout boundaries.

#### Scope Notes

No implementation defect reported. Live rollout and global installation are explicitly excluded.


### 2026-12-16T00:43:15+01:00 - review-resolution: Strengthen scope verification

<!-- agent-flow:structured-entry -->

Scenario 4 now verifies gate bytes on all refused selections and same-branch checkout isolation. Scenario 7 checks partial retirement.

#### Dispositions

Added direct coverage for the requested gaps. The earlier ambiguous-member assertion already checked parent layers. The new one includes evidence and local bytes as well. Fleet adoption remains an operator prerequisite before deployment, outside local review.

#### Changes

tests/test_overlays.py and tests/test_workspaces.py cover both clones, failed writes with existing evidence, and separate retirement of one selected rule. docs/storage-modes.md and docs/gate-records.md explain semantic fingerprints and operational compatibility checks.

#### Verification

All four focused tests, format, lint and mypy passed. Complete rerun at /private/tmp/af42-verify8.log.


### 2026-12-16T01:06:01+01:00 - review: Implementation review 7

<!-- agent-flow:structured-entry -->

01a27c20-833d-7ac2-b06e-255ecb726cd1 needs work. Documentation ready. Identify affected checkout, branch, workspace member and execution per gate. Verify preservation after competing edit.

#### Review

Iteration 7 by 01a27c20-833d-7ac2-b06e-255ecb726cd1 needs work. Documentation ready. Full suite passed 1640 tests with 3 skips.

#### Findings

Preview lacked identifiable gate contexts. Assert preservation after rejected approval.

#### Scope Notes

Existing aggregate gate statuses remain part of the preview.


### 2026-12-16T01:06:41+01:00 - review-resolution: Identify affected gate contexts

<!-- agent-flow:structured-entry -->

Scenario 7 now identifies each checkout and protects evidence on conflicting approval.

#### Dispositions

Confirmed missing contexts with a failing installed CLI test. Accepted both requested test additions.

#### Changes

config_evidence.py records member identity and exposes each matching context and status. storage-modes.md describes the report. test_workspaces.py links status to the precise clone and verifies gate, project, checkout and local bytes after stale approval.

#### Verification

Formatting, lint, mypy and three focused promotion and alias tests passed. Full rerun log at /private/tmp/af42-verify9.log.


### 2026-12-16T01:35:32+01:00 - review: Implementation review 8

<!-- agent-flow:structured-entry -->

01a27c36-bf14-7031-bc7d-84aedb0c6761 needs work. Compare overlay bytes on remote failure. Document newly introduced agent options, examples and JSON fields on one page. Keep reader upgrade prerequisite open. Future 0043 follows existing design schema.

#### Review

Review 8 by 01a27c36-bf14-7031-bc7d-84aedb0c6761 needs work. Full suite passed 1640 tests with 3 skips.

#### Findings

Assert byte preservation during outage. Include complete new command reference. Preserve rollout conditions.

#### Scope Notes

The broader 0024 redesign remains a separate unstarted todo. 0043 follows the schema for configured design inputs.


### 2026-12-16T01:36:06+01:00 - review-resolution: Scoped reference and outage assertions

<!-- agent-flow:structured-entry -->

Deployment condition for 0042 remains open. Before enabling shared overlays verify every participating reader and writer as directed by docs/gate-records.md under Scoped reader compatibility. No rollout in this implementation.

#### Dispositions

Accepted byte preservation and scoped help coverage. Recorded the reader-upgrade condition in the active implementation workbook, preserving the approved brief and its original hash. No deployment claim. Optional design sections may be omitted and configured files must exist under the existing schema.

#### Changes

tests/test_workspaces.py compares all three layers on inaccessible trunk and missing guide. tests/test_overlays.py checks root and leaf agent help. cli.py and scoped_config.py share example and JSON reference details. prompt-workflow-philosophy.md specifies the rule for new commands.

#### Verification

The installed help test failed before implementation. Both focused tests passed after correction. Ruff and mypy passed. Complete rerun at /private/tmp/af42-verify10.log.


### 2026-12-16T02:01:10+01:00 - review: Implementation review 9

<!-- agent-flow:structured-entry -->

01a27c4f-7703-73d1-bd8a-15df755569ae blocked. Verify exact catalog membership, embedded selection and preview freshness, document upgrade and record full-suite results.

#### Review

Review 9 by 01a27c4f-7703-73d1-bd8a-15df755569ae blocked. Previous format check, lint, mypy and pytest passed with 1641 passed and 3 skipped. No dependency changes.

#### Findings

Check exact identity, embedded precedence, competing input changes, scoped reader instructions and suite evidence.

#### Scope Notes

Shared enablement remains outside this implementation. The active implementation plan retains the reader capability condition without changing independently approved brief text.


### 2026-12-16T02:02:32+01:00 - review-resolution: Verify scoped inputs and reader capability

<!-- agent-flow:structured-entry -->

Plan condition for scoped enablement remains open per docs/gate-records.md. No live migration or deployment is authorized.

#### Dispositions

Catalog substring defect disproved by both prefix cases and set membership. Added verified repository to preview. Reproduced embedded shadowing and stale approval after replacing a gate with identical impact. Corrected both.

#### Changes

scoped_config.py rejects shadowed member commands and rechecks impact under lock. config_evidence.py binds approval to input hashes. test_workspaces.py exercises standalone approval and both regressions. Updated configure prompt, workspace and documentation map guidance.

#### Verification

Three focused tests passed after correction. Full local verification for the reviewed revision passed, exit 0. No dependency metadata changed, so uv sync was inapplicable under AGENTS.md.

- `uv run --active ruff format --check agent_flow tests` passed, 97 files formatted.
- `uv run --active ruff check agent_flow tests` passed.
- `uv run --active mypy agent_flow` passed, 62 source files.
- `uv run --active pytest tests` passed, 1643 passed, 3 skipped, 33 warnings. Log at /private/tmp/af42-verify11.out.


### 2026-12-16T02:24:24+01:00 - review: Implementation review 10

<!-- agent-flow:structured-entry -->

01a27c66-92c9-7a20-a851-2f3bd4981142 needs work. Documentation ready. Correct launch scope and workspace help with installed CLI regressions.

#### Review

Review 10 by 01a27c66-92c9-7a20-a851-2f3bd4981142 needs work. Documentation ready.

#### Findings

Conflicting local examples for explicit scopes and incorrect workspace record in help.

#### Scope Notes

Applies to assistant launch and workspace help. Explicit complete files keep their procedure.


### 2026-12-16T02:25:16+01:00 - review-resolution: Render the selected configuration target

<!-- agent-flow:structured-entry -->

Scope and member travel with configure launch. Help names each registered member target.

#### Dispositions

Reproduced three non-local launch contradictions and one workspace help failure.

#### Changes

cli.py and workflow.py carry the selected scope and member into configure.md.j2 and setup-reference.md.j2. tests/test_overlays.py checks provider invocations and tests/test_workspaces.py checks member-specific help.

#### Verification

All six focused cases passed after correction. Ruff and mypy passed. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1647 passed and three skipped. Log at /private/tmp/af42-verify12.out.


### 2026-12-16T02:46:59+01:00 - review: Implementation review 11

<!-- agent-flow:structured-entry -->

01a27c7a-4e05-7452-bf15-088266767cea needs work. Remove raw-file repair direction for registered scopes, cover glob replacement, improve trunk diagnostics and retain deployment prerequisite in implementation plan.

#### Review

Review 11 by 01a27c7a-4e05-7452-bf15-088266767cea needs work.

#### Findings

Scope repair guidance, test glob behavior, expand diagnostic and document reader transition.

#### Scope Notes

The rollout condition stays open in the separate 0042 transition plan beside the active brief.


### 2026-12-16T02:47:52+01:00 - review-resolution: Scope repair instructions and trunk diagnostics

<!-- agent-flow:structured-entry -->

See changes/current/PLAN.md for the open scoped-reader transition and evidence required before rollout.

#### Dispositions

Both prompt and diagnostic regressions failed before correction. Glob behavior passed without a production change.

#### Changes

configure.md.j2 separates overlay and complete-file repair. scoped_config.py identifies source context, destination trunk and remedy. test_overlays.py and test_workspaces.py cover both and exact/glob precedence. PLAN.md records per-machine evidence requirements.

#### Verification

All three focused cases passed. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1648 passed and three skipped. Log at /private/tmp/af42-verify13.out.


### 2026-12-16T03:11:12+01:00 - review: Implementation review 12

<!-- agent-flow:structured-entry -->

01a27c8f-29d7-72b1-8138-325ac8b2d9ea needs work. Empty sparse tables must preserve inherited entries. Clarify failure atomicity.

#### Review

Review 12 by 01a27c8f-29d7-72b1-8138-325ac8b2d9ea needs work.

#### Findings

Check empty sparse tables and failed validation preservation.

#### Scope Notes

Rollout remains open in PLAN.md.


### 2026-12-16T03:11:31+01:00 - review-resolution: Empty table inheritance

<!-- agent-flow:structured-entry -->

Preserve complete-file parsing and explicit deletion. Empty sparse tables contribute no settings.

#### Dispositions

Confirmed three spurious table updates with a failing installed CLI test. Accepted the documentation clarification.

#### Changes

overlays.py and scoped_config.py omit empty sparse tables while preserving documentation rule validation and complete configurations. test_overlays.py checks explicit removal and inherited siblings. storage-modes.md explains the guarantees.

#### Verification

Focused regression passed after correction. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1649 passed and three skipped. Log at /private/tmp/af42-verify14.out.


### 2026-12-16T03:34:02+01:00 - review: Implementation review 13

<!-- agent-flow:structured-entry -->

01a27ca4-9a7b-7173-ae00-6375416e3a54 needs work. No implementation findings. Documentation ready. Assert concrete layer and selective sharing diffs.

#### Review

Review 13 by 01a27ca4-9a7b-7173-ae00-6375416e3a54 needs work. Documentation ready.

#### Findings

Assert exact non-empty diffs and narrower layer exclusion.

#### Scope Notes

No implementation defect reported. Rollout remains open.


### 2026-12-16T03:34:19+01:00 - review-resolution: Assert exact preview payloads

<!-- agent-flow:structured-entry -->

Direct CLI coverage of layer differences, removal and selective promotion.

#### Dispositions

Accepted the missing coverage and verified existing behavior without production changes.

#### Changes

tests/test_overlays.py checks each selected overlay, list replacement and removal. tests/test_workspaces.py checks exact --only selection and retirement keys.

#### Verification

Three expanded CLI tests passed. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1649 passed and three skipped. Log at /private/tmp/af42-verify15.out.


### 2026-12-16T03:56:06+01:00 - review: Implementation review 14

<!-- agent-flow:structured-entry -->

01a27cb9-9015-7520-95cd-7143ebbe1e3d implementation ready, documentation blocked on scanner and rollout evidence.

#### Review

Review 14 by 01a27cb9-9015-7520-95cd-7143ebbe1e3d reported implementation ready, documentation blocked.

#### Findings

No code or test gaps. Reviewer requested pinned Betterleaks evidence and adoption status.

#### Scope Notes

0042 is a local implementation. 0043 must share the same release. The user prohibits deployment and reinstalling the global CLI.


### 2026-12-16T03:56:06+01:00 - review-resolution: Pinned scanner acceptance

<!-- agent-flow:structured-entry -->

Pinned fixture acceptance executed. Shared enablement deferred per the user instruction against deployment.

#### Dispositions

Executed the real pinned scanner acceptance. Kept deployment blocked pending a future inventory. Fleet adoption cannot be claimed from local checks, and no live rollout was requested.

#### Changes

Added sanitized scanner results and fixture provenance to changes/current/PLAN.md. Betterleaks 1.8.1 archive verified against the repository SHA-256. Fixture hash 68906706b55f14b61acfb1c39b0a2711cc2cfaed2ad61760d71ccbe73b13d0de. Configuration hash a951f678deef4a858143812b5481eafbe2be27c00b038028a30e280b608024b1.

#### Verification

uv run --active pytest tests/test_gate_scanner.py -n 0 --no-cov passed with BETTERLEAKS_BIN and GATE_SCANNER_EVIDENCE set. 20 legacy findings, zero versioned, both credential controls detected. Sanitized report in /private/tmp/af42-scanner.aF3G5P/evidence. No implementation changes since full verification. Ruff format check, lint and mypy passed. pytest passed 1649 with 3 skips including the scanner now run separately. No dependency metadata changes.


### 2026-12-16T04:15:18+01:00 - review: Implementation review 15

<!-- agent-flow:structured-entry -->

01a27cc7-9a55-7452-bf15-088266767cea needs work. Check review refusal for invalid overlays and verify project imports on catalog trunk.

#### Review

Review 15 by 01a27cc7-9a55-7452-bf15-088266767cea needs work.

#### Findings

Guard shared import and exercise actual provider review refusal.

#### Scope Notes

The catalog-trunk guarantee applies to complete-file import even with --force. Rollout remains deferred.


### 2026-12-16T04:16:05+01:00 - review-resolution: Verify complete imports and actual review refusal

<!-- agent-flow:structured-entry -->

Protect the portable configuration from feature-only imports and verify provider isolation.

#### Dispositions

Confirmed feature-only import succeeded before the fix. Actual review refusal already worked and now has direct tests.

#### Changes

config_transfer.py verifies imports in isolation. trunk.py and scoped_config.py share exact catalog selection. Updated CLI, setup prompt and storage guide. Moved transfer coverage from test_stealth.py to test_workspaces.py to use disposable remotes. test_overlays.py checks brief and implementation review refusal, gate bytes and provider log.

#### Verification

Three focused tests passed. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1650 passed and three skipped. Log at /private/tmp/af42-verify16.out.


### 2026-12-16T04:38:15+01:00 - review: Implementation review 16

<!-- agent-flow:structured-entry -->

Member sandbox grants

#### Review

Review 16 by 01a27ce0-b67c-7f31-8713-69a00cdbffa1 needs work. Documentation ready.

#### Findings

Workspace member configure provider lacked access to member stores and launch coverage.

#### Scope Notes

Fleet upgrade and existing documentation advisory remain outside local scope.


### 2026-12-16T04:39:22+01:00 - review-resolution: Selected member access

<!-- agent-flow:structured-entry -->

Use the resolved member paths in the owner launch.

#### Dispositions

Confirmed through installed agent configure with a recording provider. Only workspace directories were granted before the fix.

#### Changes

cli.py prepares resolved member directories. workflow.py includes the deduplicated grants. test_workspaces.py checks configuration and state access and excludes the sibling configuration.

#### Verification

The focused regression failed before the fix and passed afterward. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1651 passed and three skipped. Log at /private/tmp/af42-verify17.out.


### 2026-12-16T04:59:13+01:00 - review: Implementation review 17

<!-- agent-flow:structured-entry -->

Current behavior and capability checks

#### Review

Review 17 by 01a27cf4-6e38-73e2-aee3-9761102c2591 found implementation ready. Documentation needs work.

#### Findings

Gate reference included history and a procedure.

#### Scope Notes

Reader adoption is a separate rollout condition.


### 2026-12-16T04:59:26+01:00 - review-resolution: Separate the guide from the gate reference

<!-- agent-flow:structured-entry -->

Preserve the compatibility contract.

#### Dispositions

Confirmed by inspecting the passage against documentation roles. This is a prose correction with no runtime defect.

#### Changes

Moved the capability check to the storage guide. The gate reference retains current evidence behavior without the migration chronology.

#### Verification

Checked the scope, sync limitation and file-only behavior in the edited reference. git diff --check passed. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1651 passed and three skipped. Log at /private/tmp/af42-verify18.out.


### 2026-12-16T05:19:30+01:00 - review: Implementation review 18

<!-- agent-flow:structured-entry -->

Late trunk change, member isolation and legacy migration

#### Review

Review 18 by 01a27d06-bf03-7921-884e-783c55065622 needs work.

#### Findings

Late trunk changes, invalid sibling overlays during configure and missing migration guidance.

#### Scope Notes

Fleet capability verification remains outside the local change.


### 2026-12-16T05:20:36+01:00 - review-resolution: Verify the pinned snapshot under lock and isolate selected launches

<!-- agent-flow:structured-entry -->

Address both implementation findings and the migration instructions.

#### Dispositions

Reproduced all three gaps through installed CLI tests before fixing. A remote can still advance after the final observation because no lock spans the remote and local files.

#### Changes

scoped_config rechecks catalog and snapshot under lock before persistence. cli and workspace_context filter explicit member launches only. documentation diagnostics, configure prompt and storage guide explain legacy migration. Added coverage in test_workspaces.

#### Verification

All three focused regressions passed, including compatible project migration followed by an isolated local guide. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1653 passed and three skipped. Log at /private/tmp/af42-verify19.out.


### 2026-12-16T05:41:54+01:00 - review: Implementation review 19

<!-- agent-flow:structured-entry -->

Checklist diagnostics and migration obligations

#### Review

Review 19 by 01a27d1a-1c36-7b71-9733-73a03da76a98 needs work.

#### Findings

Missing direct heading error coverage and test-design activation guidance.

#### Scope Notes

Archived 0041 link is unchanged and unrelated.


### 2026-12-16T05:43:06+01:00 - review-resolution: Verify heading ownership and retained jobs

<!-- agent-flow:structured-entry -->

Add installed CLI assertions and link the migration rule.

#### Dispositions

Confirmed both gaps by inspection. The installed command already reports the project, checkout, branch, owner, path, heading and remedy. No runtime change required.

#### Changes

test_overlays.py checks that diagnostic and all saved bytes. test_workspaces.py exercises testing label, checklist and taste inputs through migration. The storage guide links the map procedure and explicitly preserves activation.

#### Verification

Both focused tests passed with a Markdown input on disposable trunk. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1654 passed and three skipped. Log at /private/tmp/af42-verify20.out.


### 2026-12-16T06:00:59+01:00 - review: Implementation review 20

<!-- agent-flow:structured-entry -->

Saved member choices and trunk movement during replacement

#### Review

Review 20 by 01a27d2e-c6c4-76d2-b4b0-91a91bb5b0e7 needs work. Documentation ready.

#### Findings

Selected member preferences appeared as defaults. A remote advance during replacement could escape detection.

#### Scope Notes

Addressed by implementation without relaxing the concurrency contract.


### 2026-12-16T06:02:08+01:00 - review-resolution: Protect both sides of replacement

<!-- agent-flow:structured-entry -->

Use the selected member's preference sources and detect movement spanning the write.

#### Dispositions

Both installed regressions failed before the fix. The post-write observation covers changes spanning replacement. A remote advance after publication remains independent.

#### Changes

workspace_context and configure prompt preserve explicit sources. Snapshot.publish checks before and after the write under lock and conditionally restores prior bytes. Added installed tests including a competing edit and updated the storage guide.

#### Verification

Three focused tests passed. The additional competing edit case runs in full verification. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1656 passed and three skipped. Log at /private/tmp/af42-verify21.out.


### 2026-12-16T06:22:13+01:00 - review: Implementation review 21

<!-- agent-flow:structured-entry -->

Default provenance in effective configuration

#### Review

Review 21 by 01a27d40-4f4f-71f3-9373-083bf8404944 needs work. Documentation ready.

#### Findings

Effective inspection omitted runtime defaults and provenance.

#### Scope Notes

Fleet rollout remains open.


### 2026-12-16T06:23:29+01:00 - review-resolution: Explain defaults and compare resolved inputs

<!-- agent-flow:structured-entry -->

Use typed defaults without materializing them in overlays.

#### Dispositions

Reproduced missing workflow.sequence_digits in installed CLI. Runtime defaults should compare equal to explicit identical values.

#### Changes

overlays.runtime_values supplies typed values to show, gate hashes and preview impact. Sparse diff and writes retain saved inputs. Updated help, storage guide and overlay tests.

#### Verification

Both focused cases passed including an unchanged default and a removal exposing the fallback. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1657 passed and three skipped. Log at /private/tmp/af42-verify22.out.


### 2026-12-16T06:45:44+01:00 - review: Implementation review 22

<!-- agent-flow:structured-entry -->

Missing map entries and migration coverage

#### Review

Review 22 by 01a27d53-d4b5-7e61-909b-4be514c30c73 needs work.

#### Findings

Inherited missing mappings, missing-guide review command coverage, related plans and transition evidence.

#### Scope Notes

Preserve the approved brief. Record the transition checklist in its execution PLAN.md. No live upgrade.


### 2026-12-16T06:47:02+01:00 - review-resolution: Respect exact map inventory and document transition checks

<!-- agent-flow:structured-entry -->

Use existing monorepo rules for inherited maps.

#### Dispositions

Reproduced unrelated overlay rejection. The monorepo contract distinguishes inherited map inventory from required jobs and overlay-owned paths. Both actual reviews already reject missing local guides.

#### Changes

Applied source-aware validation in overlays, scoped_config and config_evidence. Added installed tests, storage guidance and the 0023, 0024, 0027, 0028, 0040 and 0043 review inventory and transition conditions to PLAN.md.

#### Verification

Both focused cases passed including actual provider refusal and unchanged review evidence. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1658 passed and three skipped. Log at /private/tmp/af42-verify23.out.


### 2026-12-16T07:14:20+01:00 - review: Implementation review 23

<!-- agent-flow:structured-entry -->

Stealth normalization, rollback evidence and rollout condition

#### Review

Review 23 by 01a27d6d-9e80-7a43-ab64-1401d89e71dd needs work.

#### Findings

Disabled integration settings, post-write proof and rollout condition.

#### Scope Notes

Recorded rollout risk in canonical 0042 and its matching embedded copy. External adoption remains open.


### 2026-12-16T07:15:45+01:00 - review-resolution: Verify rollback and normalize disabled settings

<!-- agent-flow:structured-entry -->

Preserve stealth integration policy across all readers.

#### Dispositions

Confirmed disabled settings could appear enabled. The fourth observation already occurs after replacement. Capturing the file during that observation demonstrates timing directly.

#### Changes

Shared stealth_settings now governs member and standalone settings and comparison. Added installed tests for both gates and direct proof that rollback protects narrower layers, gates and newer edits. Updated storage guidance.

#### Verification

All four focused tests passed. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1659 passed and three skipped. Log at /private/tmp/af42-verify24.out.


### 2026-12-16T07:36:28+01:00 - review: Implementation review 24

<!-- agent-flow:structured-entry -->

Inject the trunk Git boundary

#### Review

Review 24 by 01a27d83-eafd-7753-aaf8-d007cd2bc346 needs work. Documentation ready.

#### Findings

Direct Git construction and a call-order-dependent race fake.

#### Scope Notes

Testing boundary correction, no behavior defect alleged.


### 2026-12-16T07:37:50+01:00 - review-resolution: Inject catalog Git operations

<!-- agent-flow:structured-entry -->

Replace subprocess call counting with stateful remote movement.

#### Dispositions

Confirmed by inspection. The old script counted ls-remote invocations. The new fake observes a prepared clone or actual replacement.

#### Changes

TrunkGit and CatalogGit isolate resolution, clone and checkout inspection. CliAdapters supplies the dependency. MovingTrunk in tests/fakes.py models movement and competing edits. Ordinary previews and normal publication still run through installed CLI.

#### Verification

Three focused cases passed including post-write restoration and concurrent writer preservation. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1659 passed and three skipped. Log at /private/tmp/af42-verify25.out.


### 2026-12-16T08:07:54+01:00 - review: Implementation review 25

<!-- agent-flow:structured-entry -->

Reference checkout invocation

#### Review

Review 25 by 01a27da2-3c16-7980-a054-e1d264573d67 documentation ready. Implementation test gap.

#### Findings

Both prompts were exercised from roots only.

#### Scope Notes

No implementation defect reported.


### 2026-12-16T08:08:18+01:00 - review-resolution: Run both prompts from the reference checkout

<!-- agent-flow:structured-entry -->

Exercise implicit discovery and explicit workspace selection on develop.

#### Dispositions

Confirmed coverage gap by inspection. Installed commands from the reference checkout work.

#### Changes

Extended test_mobile_reference_on_develop_needs_no_feature_files for both prompt modes in infra on develop with and without explicit workspace selection.

#### Verification

Focused installed CLI test passed. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1659 passed and three skipped. Log at /private/tmp/af42-verify26.out.


### 2026-12-16T08:26:25+01:00 - review: Implementation review 26

<!-- agent-flow:structured-entry -->

Check removal provenance and documentation inspection

#### Review

Review 26 by 01a27db4-0eaa-7cd0-a024-6264d0e3ebef blocked.

#### Findings

Claimed removal hid fallback. Coverage missing. Documentation inspection incomplete due to rollout evidence.

#### Scope Notes

The user excludes deployment. Fleet inventory and old review renewal stay open as release prerequisites, outside the local implementation.


### 2026-12-16T08:26:53+01:00 - review-resolution: Prove removal and default provenance

<!-- agent-flow:structured-entry -->

Check both provenance records in the installed result.

#### Dispositions

Runtime claim disproved. Layers.resolve calls values.pop on removal and retains the source separately. Both expected rows were present in installed output.

#### Changes

Extended the existing sparse table coverage in test_overlays to assert the exact removal and fallback pair. No production change.

#### Verification

Two focused cases passed including the new assertion. Full local verification passed. Dependency metadata unchanged, so uv sync did not apply. uv run --active ruff format --check agent_flow tests passed. uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed. uv run --active pytest tests passed with 1659 passed and three skipped. Log at /private/tmp/af42-verify27.out.


### 2026-12-16T08:47:59+01:00 - review: Implementation review 27

<!-- agent-flow:structured-entry -->

Combined implementation and documentation ready.

#### Review

Review 27 by 01a27dc4-ced7-7e23-a815-b50b79437848 ready.

#### Findings

No findings or blocking test gaps.

#### Scope Notes

Fleet rollout remains open. The conditional behavior reference is advisory.


### 2026-12-17T01:42:11+01:00 - implementation: Post-merge verification for 0042 and 0043

<!-- agent-flow:structured-entry -->

Combined branch verification after catch-up at cf60fa4.

#### What Changed

The merge retained both configure selection and managed author prompt arguments. The archived 0040 link now resolves. The unrelated trunk brief with the same sequence was renumbered 0044. Catalog integration and its separate verification history are recorded in catalog-configuration-workbook.md.

#### Canonical And Brief Alignment

The scoped scenario coverage recorded earlier remains applicable. The second approved objective uses the shared project layer, leaving narrower scopes and local evidence intact. The operator confirmed per-command --home . and default selection on omission.

#### Tests And Verification

Verification 32 in /private/tmp/af43-verify32.out passed Ruff format, lint, mypy and 1753 tests with 3 skipped and 33 warnings. No dependency metadata changes. The pending git diff HEAD SHA-256 is da8c5fca380e776c50890ceb6fee9f90d507cd869ae66c6f95808d003174697d. Documentation validation against main passed.

#### Surprises And Struggles

The embedded workflow has a single managed slot. 0043 used an explicit objective alongside 0042 and received independent combined readiness from 01a28164-9d3d-7080-88e4-e0d2571a2aed. Its gate was recorded and verified fresh.

#### Workflow Learnings

Catch-up requires a fresh managed review even after the separate objective passed. Both brief gates are fresh.

#### Follow-Ups

Renew the active implementation gate. Fleet rollout remains open. No live migration or deployment.


### 2026-12-17T02:03:10+01:00 - review: Implementation review 28

<!-- agent-flow:structured-entry -->

Combined post-merge implementation and documentation review ready.

#### Review

Review 28 by 01a28173-31b4-7a61-98f5-bd0e3ccac225 returned ready.

#### Findings

No findings or test gaps.

#### Scope Notes

The combined diff matches verification 32 and 0043 review 01a28164-9d3d-7080-88e4-e0d2571a2aed. Shared deployment remains open pending adoption evidence.


### 2026-12-17T02:55:53+01:00 - implementation: Verification after main ee99e59

<!-- agent-flow:structured-entry -->

Reviewed the integration at 18cc4588f643a795af74941207886cecfae2cdf0.

#### What Changed

Catch-up combined scoped help with guarded finish, retained both sets of workspace tests and merged the gate and harness guides. The incoming documentation review follow-up now uses 0045 to preserve the approved 0043 sequence.

#### Canonical And Brief Alignment

The earlier 0042 scenario inventory still applies. The catalog slice received its own post-merge implementation and documentation review 01a281a7-437d-72e1-b5b1-6bf55958562e, ready without findings.

#### Tests And Verification

Verification 33 at /private/tmp/af43-verify33.out passed Ruff format, lint, mypy and 1821 tests with 3 skipped and 33 warnings. No dependency metadata changes. The working tree is clean. Documentation validation against ee99e59, both brief gates, artifacts and workbook passed.

#### Surprises And Struggles

The incoming guarded-finish archive already uses historical sequence 0042. The active target is 0042-scoped-stealth-configuration-overlays.

#### Workflow Learnings

The repository-local CLI includes the merged workflow and supports independent review receipts. No global installation was changed.

#### Follow-Ups

Review the managed target before retrying joint publication. Shared rollout remains open pending adoption evidence.


### 2026-12-17T03:09:32+01:00 - review: Implementation review 29

<!-- agent-flow:structured-entry -->

Post-merge review identified one test gap.

#### Review

Review 29 by 01a281b6-da98-77f0-9da8-bd499d4f00e9 returned needs work.

#### Findings

The approved local scoped write did not assert preservation of the source tree. No observed source mutation.

#### Scope Notes

Documentation ready. Registration and discovery coverage does not exercise overlay approval.


### 2026-12-17T03:20:17+01:00 - review-resolution: Review 29 source isolation coverage

<!-- agent-flow:structured-entry -->

Closed the approved-write test gap.

#### Dispositions

Accepted the coverage gap. No production change was needed.

#### Changes

tests/test_overlays.py checks that the approved local target is under machine-local state, the disposable source still contains only source.txt, and its original bytes remain unchanged after branch, checkout and local writes.

#### Verification

Verification 34 on 18cc458 with pending git diff HEAD SHA-256 6015ea85959de0df326b350018a7cf64883d7befc65a55dac3eb87f023e418b5 passed Ruff formatting, lint, mypy and 1821 tests with 3 skipped and 33 warnings. See /private/tmp/af42-verify34.out. No dependency changes. The 0043 implementation and documentation are unchanged since their independent review on 18cc458.


### 2026-12-17T06:13:38+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->

Verified delivery of both approved changes through PR 17.

#### Review

GitHub confirmed [kardaj/agent-flow PR 17](https://github.com/kardaj/agent-flow/pull/17) merged at 2026-12-17T05:10:34Z as 5679940a2ba0e81b68eb5ec7c2535df46c67b6ef. The published branch config-and-stealth at a54e144bf8fe50954970c6b4dda249d8647abe6b matches the clean checkout. See the publication and watch history beside catalog-configuration.md.

#### Findings

The checks_finished watch reported 2 successful checks, no failures or pending results and full details. The [push job](https://github.com/kardaj/agent-flow/actions/runs/49959661959/job/153991521659) and [PR job](https://github.com/kardaj/agent-flow/actions/runs/49959726835/job/153991741469) each passed formatting, lint, types and tests. The scheduled provider flag check did not apply. Both watch results had empty comment lists and GitHub reported no reviews or comments. No actionable feedback.

#### Scope Notes

Terminal watch returned merged for the same SHA with no new check summary. Local 0042 review 30 by 01a281cd-0c6b-7412-be3e-9eddc7ac1646 passed before delivery. The earlier separate 0043 review by 01a281a7-437d-72e1-b5b1-6bf55958562e passed before the final 0042 test-only change. The work is merged and fleet rollout remains open.


### 2026-12-17T06:38:56+01:00 - implementation: Delivery verification

<!-- agent-flow:structured-entry -->

Verified the exact published head after merge with no pending git changes.

#### What Changed

No source, test or documentation changes. The active 0042 copy is byte-identical to the canonical scoped overlays brief.

#### Canonical And Brief Alignment

Original scenario coverage remains applicable. The separate 0043 delivery is included in PR 17. Its operator clarification allows temporary unlisted homes with --home . and uses the configured default on omission.

#### Tests And Verification

Verification 35 on a54e144bf8fe50954970c6b4dda249d8647abe6b passed Ruff format check, Ruff lint, mypy and 1821 tests with 3 skipped and 33 warnings. Log /private/tmp/af42-verify35.out. Dependency metadata unchanged. Documentation and brief validation passed.

#### Surprises And Struggles

The active copy retained an older brief gate after the 0040 archive link was updated, despite a fresh canonical gate. The earlier local receipt predated delivery.

#### Workflow Learnings

Use the full scoped brief ID to distinguish the archived guarded-finish work. Review the active copy and refresh independent delivery evidence.

#### Follow-Ups

Finish only the eligible managed brief. No publication of archive changes. Fleet adoption and deployment remain outside this task.

