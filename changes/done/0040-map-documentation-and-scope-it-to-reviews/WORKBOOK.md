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
### 2026-12-12T08:35:54+01:00 - implementation: Documentation map and review integration

<!-- agent-flow:structured-entry -->

#### What Changed

The map resolves exact exceptions, matching globs, component scopes, exclusions, roles and labels. It projects labels into the existing canonical groups for alignment and testing. Configure remains an agent-authored migration with candidate validation and sync. The two review passes share a snapshot and the gate checks the saved combined verdict.

#### Canonical And Brief Alignment

The storage and component rules keep paths checkout-relative. Reviewer prompts use the shared rubric and preserve explicit checklist and lens settings.

#### Tests And Verification

Scenario coverage by brief order
- 1–2 and 6–7. Installed map and overlap tests in tests/test_reviews.py check exact precedence, conflict diagnostics, exclusions, component scope, changed document inclusion and routing selection. The testing checklist path is also visible in the local installed project map.
- 3–4 and 9. Installed documentation review scenarios exercise incoming broken headings, grouped gaps, clean and incomplete JSON and human reports, native failure and exit propagation. Reference checking is shared with both change review paths. The local validate docs run returned only advisory literals.
- 5, 8 and 10. The shared documentation rubric and rendered brief and implementation contexts separate authority, transitions and canonical homes. Unlabeled entries stay outside the canonical group projection. Model interpretation of partial rollouts is a prompt responsibility.
- 11–16. The scheduler selection scenario exercises parent, child, sibling, multiple plans, changed unmapped pages, loader examples and packaging omission. PR and local snapshot tests exercise the diff bridge. Draft, protocol, fixture, guide freshness and retirement judgments use the same role and evidence prompts. Fake providers test delivery and report handling rather than semantic judgment.
- 17–19. The standalone report tests cover uncovered families, broken references and a single configure handoff. The configure prompt covers candidate validation, scoped exceptions, repair verification and distinct owner decisions.
- 20–21. Existing component, alignment, design, storage and setup tests exercise the same review jobs and validation path. The combined provider tests verify two launches, readiness, provider failure, a stale checkout and gate rejection. Existing single-provider scenarios exercise the unaffected path.
Focused verification passed 11 documentation and combined-review cases and 8 manifest, help and PR publication cases. Ruff format --check passed (89 files), ruff check passed, mypy passed (56 files). Pytest passed 1472 with 3 skipped and 33 warnings. No dependency metadata changed.

#### Surprises And Struggles

The first run exposed outdated config-help expectations, the operator manifest and missing checkout metadata in the PR fake. Updated each and reran the suite.

#### Workflow Learnings

Use the project entry point to exercise the new commands. The separately installed CLI predates the map.

#### Follow-Ups

Await independent implementation review.


### 2026-12-12T08:59:05+01:00 - review: Independent review 1

<!-- agent-flow:structured-entry -->



#### Review

01a26932-2edc-7db2-bc9d-619f9b09c315, needs work from implementation and documentation.

#### Findings

Protect legacy and unmapped documents from transcript writes, preserve scan limitations and component scope, require passes for legacy and unconfigured workspace members. Extend map, migration, standalone, diff and gate coverage. Update the JSON guide, design input guidance and local map.

#### Scope Notes

Legacy compatibility remains required. Check migration using the same configure prompt and candidate workflow as a maintainer.


### 2026-12-12T09:16:37+01:00 - review-resolution: Review 1 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed all six regressions before repair. Legacy and unmapped log targets were overwritten, legacy and unconfigured-member gates could be recorded directly, a component gap lost its scope, and an unavailable scan disappeared. Added the requested standalone, map, migration, PR and implementation cases.

#### Changes

Protected the selected input set, retained limitations and scoped findings, checked effective gate context and inspected members without configuration. Updated JSON and design guidance. Migrated the repository using the configure instructions with a validated candidate, preserving group IDs and checklist, dropping the retired tests surface. The sync preview flagged unrelated historical gate rewrites, so the migration was verified directly. Use the project CLI because the installed older release rejects documentation.

#### Verification

Ruff formatting and lint passed, mypy passed on 56 files. Pytest passed 1488 with 3 skipped and 33 warnings. Six reproductions passed after repair. Installed prompt and migration tests cover embedded and stealth configs, repeated resolution, invalid candidates, design and checklist jobs. PR prompt and combined review tests cover changed headings, code-only loader and packaging changes. Map inspection found 139 entries and no unmapped paths. Local reference checks had no blockers.


### 2026-12-13T18:32:24+01:00 - review: Independent review 3

<!-- agent-flow:structured-entry -->



#### Review

Review 2 failed during provider routing. Retry 01a27067-7ce3-7212-92a2-3ad13983ea78 returned needs work.

#### Findings

Check packaging-only selection, source example discovery, pre-diff selection, clean gate rejection for non-ready assessments, unrelated historical links, multi-finding handoffs and test fixture helpers.

#### Scope Notes

Both passes used the same target. Reference check had no blocking findings.


### 2026-12-13T18:49:04+01:00 - review-resolution: Review 3 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced all three selection and discovery defects with failing tests. Addressed the remaining coverage and fixture requests.

#### Changes

Packaging manifests alone no longer select examples. Source examples are inventoried and proposed as usage examples. Pre-diff selection uses the named component in the objective. Added coverage for gate rejection, historical links and grouped configure handoffs, and consolidated test setup.

#### Verification

28 focused tests passed. Formatting, lint and mypy passed. The full suite passed with 1,493 tests passed and 3 skipped.


### 2026-12-13T19:03:54+01:00 - review: Independent review 4

<!-- agent-flow:structured-entry -->



#### Review

Iteration 4, 01a27086-0e19-75a0-ab22-d31f56d1d0a0, needs work.

#### Findings

Replace legacy alignment guidance, verify label authority, exclusions and the configure repair cycle, and correct provider and workspace documentation.

#### Scope Notes

Both reviewers assessed the active brief. The two advisory literal references are intentional examples or generated paths.


### 2026-12-14T08:35:35+01:00 - review-resolution: Review 4 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the alignment diagnostic in four failing cases. Accepted the three coverage gaps and both documentation findings.

#### Changes

Updated agent_flow/workflow.py to explain repository and component labels. Added authority, exclusion and configure repair scenarios to tests/test_reviews.py and updated tests/test_monorepo_review.py to check the component guidance. Corrected parallel review behavior in docs/contact-surfaces.md and member selection in docs/workspaces.md.

#### Verification

Five focused cases passed. The first full run exposed one legacy monorepo assertion, which passed after the update. Formatting, lint and mypy passed and the full rerun passed with 1,495 tests passed and 3 skipped. No blocking documentation references.


### 2026-12-14T08:48:33+01:00 - review: Independent review 5

<!-- agent-flow:structured-entry -->



#### Review

Iteration 5, 01a2737a-adc9-7a51-94e1-41a27b362b8d, needs work.

#### Findings

Check partial provider coverage, name valid configuration setup helpers and clarify map settings in configure and contact surfaces.

#### Scope Notes

Reviewers inspected the target and tests. The read-only provider could not run local validation.


### 2026-12-14T08:56:19+01:00 - review-resolution: Review 5 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced incomplete handoffs for both migration and uncategorized findings. Accepted the named helper and current configuration guidance requests.

#### Changes

agent_flow/documentation.py retains inventory coverage and attaches provider advice by location. tests/test_reviews.py exercises both partial reports and uses named configuration helpers. agent_flow/assets/templates/prompts/configure.md.j2 and docs/contact-surfaces.md describe scoped maps and labels.

#### Verification

Five focused tests passed. Confirmed repository and component examples in the rendered configure prompt and legacy input only in migration guidance. Formatting, lint and mypy passed. Full suite passed with 1,497 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T09:15:01+01:00 - review: Independent review 6

<!-- agent-flow:structured-entry -->



#### Review

Iteration 6, 01a2738d-a8ad-7142-83e4-d26692b76366, needs work.

#### Findings

Preserve registered plan labels in configure, use shared review temporary storage, extract valid migration setup, test map selection and errors, document PR inputs.

#### Scope Notes

Both reviewers assessed the mapped guidance and active brief. Local reference checks had no blocking findings.


### 2026-12-14T09:29:08+01:00 - review-resolution: Review 6 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed contradictory plan migration instructions with failing tests in both storage modes. Accepted the temporary directory, setup helper, map contract and PR guidance findings.

#### Changes

Updated configure.md.j2 to keep existing plan labels. tests/test_gate_records.py names the legacy and migrated setup and exercises the scoped plan. tests/test_reviews.py verifies sibling inventory, selection reasons and invalid paths. agent_flow/cli.py uses review_temp_root for combined review staging. docs/external-review.md explains PR selection and incoming links.

#### Verification

All nine focused cases passed including loader, packaging and incoming links. Formatting, lint and mypy passed. The full suite passed with 1,497 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T09:50:10+01:00 - review: Independent review 7

<!-- agent-flow:structured-entry -->



#### Review

Iteration 7, 01a273ab-a9b8-78d3-81ea-b3b32b214264, needs work.

#### Findings

Exercise local scan errors, missing executables, rollout decisions and shared prompt guidance. Document lifecycle and pre-migration compatibility.

#### Scope Notes

No blocking reference findings. Reviewers identified coverage and guidance gaps.


### 2026-12-14T10:00:43+01:00 - review-resolution: Review 7 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the three test gaps and both documentation requests.

#### Changes

tests/test_reviews.py now exercises incomplete scans retaining confirmed findings, unavailable executables, both rendered review prompts and a partial rollout report with a fake provider. Expanded partials/documentation.md.j2 for moved guidance and adoption evidence. docs/documentation-map.md describes lifecycle inference, signoff and legacy compatibility.

#### Verification

Six focused cases passed. Formatting, lint and mypy passed. Full suite passed with 1,500 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T10:17:00+01:00 - review: Independent review 8

<!-- agent-flow:structured-entry -->



#### Review

Iteration 8, 01a273c8-a507-7550-8906-c39e713188b5, needs work.

#### Findings

Require a structured completeness signal before combined readiness, include scoped plans before workspace diffs, and correct the single-repository alignment prerequisite.

#### Scope Notes

The review identified gate safety and workspace selection gaps. No reference blockers.


### 2026-12-14T10:27:21+01:00 - review-resolution: Review 8 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed missing inspection metadata was accepted and named workspace plans were absent. Accepted the alignment guidance correction.

#### Changes

cli.py and documentation-review.md.j2 require a structured inspection result and block incomplete assessments. documentation.py and workflow.py select workspace plans and shared guidance before a diff. Updated contact-surfaces.md and documentation-map.md, plus regression cases in test_reviews.py, test_workspaces.py and fakes.py.

#### Verification

13 focused cases passed including incomplete inspection, missing metadata, gate rejection and named workspace prompts. Formatting, lint and mypy passed. Full suite passed with 1,503 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T10:37:39+01:00 - review: Independent review 9

<!-- agent-flow:structured-entry -->



#### Review

Iteration 9, 01a273e0-ef6a-7273-b604-fbebd2aa6d24, needs work.

#### Findings

Check a missing comparison base with a clean committed checkout, refresh monorepo terminology and explain cross-directory selection.

#### Scope Notes

The implementation finding concerns the local fallback to HEAD when the configured trunk is unavailable.


### 2026-12-14T10:46:53+01:00 - review-resolution: Review 9 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the missing comparison base skipped documentation review for a clean committed checkout. Accepted both guidance fixes.

#### Changes

agent_flow/documentation.py retains the missing base and scan limitations. agent_flow/cli.py blocks combined approval on inspection gaps. tests/test_workspaces.py and tests/test_reviews.py verify that both cases prevent clean marks. Updated docs/monorepos.md and docs/documentation-map.md for scoped labels and cross-directory selection.

#### Verification

Focused checks passed for missing base, failed scan, nested READMEs and migration selection. Formatting, lint and mypy passed. Full suite passed with 1,505 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T11:02:41+01:00 - review: Independent review 10

<!-- agent-flow:structured-entry -->



#### Review

Iteration 10, 01a273f2-cd00-77f2-8598-a37b7dfd3d59, needs work.

#### Findings

Check checklist-only paths in filtered maps, classify AGENTS.md as contributor guidance and clarify standalone review gate credit.

#### Scope Notes

Reviewers agreed the local reference evidence contained no blockers.


### 2026-12-14T11:10:52+01:00 - review-resolution: Review 10 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced missing checklist-only entries. Accepted contributor standing guidance and standalone gate-credit clarification.

#### Changes

agent_flow/documentation.py selects unmapped jobs within scope. tests/test_reviews.py verifies the Northport checklist, sibling exclusion and clean standalone gate rejection. Added contributor_workflow to AGENTS.md in agent-flow.config and clarified standalone review in docs/documentation-map.md.

#### Verification

Four focused tests passed. Candidate and saved config validated. Confirmed AGENTS.md selection and historical record omission. Sync preview identified 42 unrelated historical migrations and one discovery error, so historical records remain unchanged. Formatting, lint and mypy passed. Full suite passed with 1,507 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T11:25:22+01:00 - review: Independent review 11

<!-- agent-flow:structured-entry -->



#### Review

Iteration 11, 01a27408-c260-77b2-b8e0-cbe6bed8484c, needs work.

#### Findings

Check code-only changes in unconfigured members and document standalone prerequisites. Verify identical globs and scope independence directly.

#### Scope Notes

The migration scenario already exercises identical glob resolution and shared paths. Add a direct map CLI case to cover the filtered result.


### 2026-12-14T11:32:23+01:00 - review-resolution: Review 11 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced skipped documentation review for code-only changes in unconfigured members with and without a README. Accepted the standalone setup clarification and added direct map coverage.

#### Changes

agent_flow/documentation.py supplies local candidates for changed unconfigured members and agent_flow/cli.py reports the limitation. tests/test_workspaces.py exercises both cases. tests/test_reviews.py verifies overlapping globs and scope independence. docs/documentation-map.md describes standalone prerequisites.

#### Verification

Three focused cases passed. Formatting, lint and mypy passed. Full suite passed with 1,510 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T11:46:32+01:00 - review: Independent review 12

<!-- agent-flow:structured-entry -->



#### Review

Iteration 12, 01a2741c-764b-7691-8013-9c43d24c4fef, needs work.

#### Findings

Exercise missing exact paths and replacement discovery through the CLI. Correct component setup and local reference guidance.

#### Scope Notes

Both reviewers identified the distinction between paths that must exist during setup and exact registrations retained for reporting.


### 2026-12-14T11:51:59+01:00 - review-resolution: Review 12 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Accepted the moved-guide test gap and both reference guidance corrections.

#### Changes

tests/test_reviews.py verifies that moved guide and plan registrations remain visible, the exact missing target blocks validation, globs and exclusions are skipped and the review distinguishes a replacement from the old path. docs/monorepos.md and docs/storage-modes.md distinguish configuration errors and missing-file findings.

#### Verification

Three focused checks passed. Formatting, lint and mypy passed. Full suite passed with 1,512 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T12:07:03+01:00 - review: Independent review 13

<!-- agent-flow:structured-entry -->



#### Review

Iteration 13, 01a2742e-69b2-7252-b32f-7ea2075bf829, needs work.

#### Findings

Check component scope and exact TOML key location when an earlier occurrence names the same path. Clarify external adoption evidence before compatibility retirement.

#### Scope Notes

The moved-file test covered the target but did not check the actual key line independently.


### 2026-12-14T12:13:12+01:00 - review-resolution: Review 13 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced the wrong line with an earlier comment and an exclusion in another scope. Confirmed the review used repository scope for component targets. Accepted the adoption evidence guidance.

#### Changes

agent_flow/doc_refs.py distinguishes repeated keys by parsed scope and carries scope into findings. agent_flow/documentation.py retains it in the standalone report. tests/test_reviews.py verifies the exact line and component. Updated docs/documentation-map.md and the shared documentation prompt for available and missing adoption evidence.

#### Verification

13 focused cases passed including the reference checker, component moves, rollout report and both prompt contracts. Formatting, lint and mypy passed. Full suite passed with 1,512 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T12:29:00+01:00 - review: Independent review 14

<!-- agent-flow:structured-entry -->



#### Review

Iteration 14, 01a27441-d347-76c1-aa4c-362ddf326874, needs work.

#### Findings

Check uninspected paths absent from the inventory and show individual exclusions with matching rules in the human report.

#### Scope Notes

Documentation pass ready. Implementation flagged two standalone reporting issues.


### 2026-12-14T12:34:41+01:00 - review-resolution: Review 14 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced false clean status for an uninspected path absent from inventory and the lack of exclusion details in human output.

#### Changes

agent_flow/documentation.py retains uninspected paths as limitations except for intentional exclusions, and prints excluded paths with scope and matching rule. tests/test_reviews.py verifies inventory and external paths, exclusions and human output.

#### Verification

Five focused tests passed. Formatting, lint and mypy passed. Full suite passed with 1,514 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T12:46:13+01:00 - review: Independent review 15

<!-- agent-flow:structured-entry -->



#### Review

Iteration 15, 01a27455-7e1f-7a41-adef-ab6bfd342667, needs work.

#### Findings

Check that selected examples and plans reach the PR adapter document input as well as the prompt evidence.

#### Scope Notes

Documentation pass ready. The implementation finding concerns the document list supplied to the review action.


### 2026-12-14T12:52:09+01:00 - review-resolution: Review 15 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the PR adapter received only labeled policy guidance despite selecting a usage example and rollout plan.

#### Changes

agent_flow/pr_review.py passes selected readable mapped files and checklist context to the documentation job and distinguishes authority in the prompt. tests/test_pr_review.py checks the actual job inputs and unchanged architecture inputs.

#### Verification

Four focused cases passed including the loader and packaging changes. Formatting, lint and mypy passed. Full suite passed with 1,514 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T13:33:39+01:00 - review: Independent review 16

<!-- agent-flow:structured-entry -->



#### Review

Iteration 16, 01a27465-8163-7352-a030-a53f15274a30, needs work.

#### Findings

Check shared-path migration evidence, scope leakage for a repeated file, and checkout-relative map paths in stealth guidance.

#### Scope Notes

Reviewers identified selection issues in the map and rendered prompts.


### 2026-12-14T13:40:18+01:00 - review-resolution: Review 16 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced sibling label leakage and missing shared-path migrations. Accepted the checkout-relative guidance corrections.

#### Changes

agent_flow/components.py and workflow.py filter canonical groups by scope and path. documentation.py follows explicit shared paths and relative links in component guidance. tests/test_reviews.py verifies both selection and the rendered prompt. Updated storage-modes.md and contact-surfaces.md and tested rollout and example paths in tests/test_gate_records.py.

#### Verification

Seven focused cases passed including both storage modes. Formatting, lint and mypy passed. Full suite passed with 1,515 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T14:01:29+01:00 - review: Independent review 17

<!-- agent-flow:structured-entry -->



#### Review

Iteration 17, 01a27491-9fbf-76a3-8eed-cfd28bac631e, needs work.

#### Findings

Protect the combined receipt, exclude embedded workflow paths from member maps, test workspace staleness and Luna arguments, and document serialized scope and migration grouping.

#### Scope Notes

The brief explicitly requires one migration finding for an unmigrated repository. Preserve affected scopes inside that finding and one configure invocation.


### 2026-12-14T14:08:22+01:00 - review-resolution: Review 17 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced overwritten receipts, workspace workflow records in review and multiple migration findings for one configuration. Followed the brief’s one migration finding per repository with scoped paths.

#### Changes

Updated cli.py, workspace_context.py, documentation.py and doc_refs.py for receipt protection, member filtering and grouped migrations. Clarified serialized scopes and migration grouping in documentation-map.md and documentation-review.md.j2. tests/fakes.py, test_reviews.py and test_workspaces.py cover both standalone commands, scoped migration, Luna arguments, private records and sibling edits.

#### Verification

Ten focused cases passed. Formatting, lint and mypy passed. Full suite passed with 1,520 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T14:22:17+01:00 - review: Independent review 18

<!-- agent-flow:structured-entry -->



#### Review

Iteration 18, 01a274ab-5373-7093-af78-51dcbc66fb05, needs work.

#### Findings

Check hidden documentation and traversal failures when the repository has no Git checkout.

#### Scope Notes

Documentation pass ready. The implementation finding concerns the local filesystem fallback.


### 2026-12-14T14:27:45+01:00 - review-resolution: Review 18 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced missing hidden pages and false clean coverage for an unreadable directory without Git.

#### Changes

doc_refs.py discovers project dot directories and reports traversal errors. documentation.py and cli.py retain inspection gaps in map and standalone output. Added installed CLI regressions in tests/test_reviews.py and documented the fallback in docs/documentation-map.md.

#### Verification

Nine focused tests passed. Formatting, lint and mypy passed. Full suite passed with 1,522 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T14:39:43+01:00 - review: Independent review 19

<!-- agent-flow:structured-entry -->



#### Review

Iteration 19, 01a274bd-0697-7423-b747-44a2d6beb046, needs work.

#### Findings

Check objective-based member selection in legacy-only component configurations during clarification and brief review.

#### Scope Notes

Documentation pass ready. The current before-diff selection scenario uses the new map only.


### 2026-12-14T14:45:00+01:00 - review-resolution: Review 19 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed legacy-only component prompts retained a sibling migration despite the objective naming routing.

#### Changes

agent_flow/workflow.py enables selection for legacy registrations as well as documentation maps. tests/test_reviews.py runs the installed clarification and brief review commands with both formats, shared guidance and sibling plans.

#### Verification

Six focused cases passed. Formatting, lint and mypy passed. Full suite passed with 1,523 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T14:58:06+01:00 - review: Independent review 20

<!-- agent-flow:structured-entry -->



#### Review

Iteration 20, 01a274cc-e0a7-7be3-96e7-b69b2e5a6944, needs work.

#### Findings

Distinguish migration conditions from temporary implementation plans in the standing policies and documentation coherence prompt.

#### Scope Notes

Implementation ready, no test gaps. Documentation needs work. No consumer retirement is being proposed.


### 2026-12-14T15:02:58+01:00 - review-resolution: Review 20 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the existing durability guidance treated all active plans as temporary task records.

#### Changes

Updated docs/prompt-workflow-philosophy.md, docs/contact-surfaces.md and review-docs.md.j2 to keep transition conditions in migration plans, delivered behavior in maintained references and task progress in briefs or workbooks. tests/test_alignment_roles.py covers both storage modes.

#### Verification

Four focused cases passed including the partial rollout and rendered coherence prompt. Formatting, lint and mypy passed. Full suite passed with 1,523 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T15:22:48+01:00 - review: Independent review 21

<!-- agent-flow:structured-entry -->



#### Review

Iteration 21, 01a274dd-49d5-7ee0-9c42-d805a002e614, needs work.

#### Findings

Update the PR input description in docs/external-review.md to cover mapped context and the checklist.

#### Scope Notes

Implementation ready, no findings or test gaps. Documentation requested a passage edit only.


### 2026-12-14T15:27:58+01:00 - review-resolution: Review 21 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the PR overview understated the inputs to the documentation reviewer.

#### Changes

Updated docs/external-review.md to describe documents selected for the diff, the optional checklist and the role of unlabeled plans and examples.

#### Verification

All four PR selection cases passed. Formatting, lint and mypy passed. Full suite passed with 1,523 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T15:40:38+01:00 - review: Independent review 22

<!-- agent-flow:structured-entry -->



#### Review

Iteration 22, 01a274f4-2828-77c0-8f9e-312bd5c4d2e7, needs work.

#### Findings

Check conditional launch for unrelated code changes in repositories with root guidance.

#### Scope Notes

Documentation ready. The current packaging-only negative test does not cover unrelated code with repository-wide candidates.


### 2026-12-14T15:52:49+01:00 - review-resolution: Review 22 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Reproduced unnecessary documentation passes for unrelated source and packaging changes with repository-level guidance.

#### Changes

agent_flow/documentation.py distinguishes implementation evidence from broad candidates using changed documents, module scope, path references, module names and inspection gaps. Updated docs/documentation-map.md and tests/test_reviews.py.

#### Verification

21 focused cases passed including single-pass negatives, module READMEs, source references, examples and gate failures. Formatting, lint and mypy passed. Full suite passed with 1,526 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T16:08:15+01:00 - review: Independent review 23

<!-- agent-flow:structured-entry -->



#### Review

Iteration 23, 01a2750a-e96c-7a82-a6f9-1e9959abe9d0, needs work.

#### Findings

Specify the architecture label in the architecture review guide’s registration instruction.

#### Scope Notes

Implementation ready with no findings or test gaps. The documentation reviewer requested one passage change, with no mapping repair.


### 2026-12-14T16:18:22+01:00 - review-resolution: Review 23 fixes

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the architecture guide omitted the recommended label for a new registration.

#### Changes

docs/architecture-review.md now names the architecture label for root and component registration and explains unlabeled context.

#### Verification

Four focused tests passed for both architecture prompts and alignment authority. Formatting, lint and mypy passed. Full suite passed with 1,526 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T16:32:29+01:00 - review: Independent review 24

<!-- agent-flow:structured-entry -->



#### Review

Iteration 24, 01a27522-5042-73a1-b3b7-b563584f4690, needs work.

#### Findings

Verify the claim that an unrelated code change permits overwriting a glob-mapped guide via the implementation transcript. Add coverage for the single-reviewer protection boundary.

#### Scope Notes

Documentation ready. The implementation reviewer assumed map keys remain literal patterns. The loader calls resolve before constructing the project configuration.


### 2026-12-14T16:42:10+01:00 - review-resolution: Review 24 verification

<!-- agent-flow:structured-entry -->



#### Dispositions

The overwrite claim did not reproduce. The separate coverage gap was confirmed. resolve expands the glob into concrete map keys before _review_inputs reads them.

#### Changes

Added installed-CLI coverage in tests/test_reviews.py. With only unrelated_task.py changed, the command rejected docs/guide.md before provider launch and preserved its bytes. The same command accepted review.log and passed the guide to the single reviewer. Production code unchanged.

#### Verification

Five focused tests passed. Formatting, lint and mypy passed. Full suite passed with 1,527 passed and 3 skipped. No blocking reference findings.


### 2026-12-14T16:57:08+01:00 - review: Independent review 25

<!-- agent-flow:structured-entry -->



#### Review

Iteration 25, 01a27538-1b32-7620-b115-f6d15ce5c33a, needs work.

#### Findings

Check unreadable tracked directories in Git-backed discovery. Qualify repository-scope context and relevant reference failures in the map guide.

#### Scope Notes

The earlier traversal test exercises the no-Git fallback only.


### 2026-12-14T17:05:05+01:00 - review-resolution: Git-backed discovery and review scope

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed that an unreadable tracked directory aborted the CLI on Python 3.12. Confirmed the review guide overstated repository guidance and reference triggers.

#### Changes

Updated agent_flow/doc_refs.py and agent_flow/documentation.py to report inspection errors and retain readable results. Extended tests/test_reviews.py to cover tracked and untracked traversal failures. Clarified configured scope and relevant failures in docs/documentation-map.md.

#### Verification

The tracked regression failed before the fix. Nine focused cases passed afterwards. Formatting, lint and mypy passed, 1,528 tests passed and 3 skipped. No blocking documentation references.


### 2026-12-14T17:18:53+01:00 - review: Independent review 26

<!-- agent-flow:structured-entry -->



#### Review

Iteration 26, 01a2754d-15c9-72a1-ac36-85a2a830e84a, ready.

#### Findings

No findings. No test gaps.

#### Scope Notes

Implementation and documentation both ready. The documentation reviewer checked the applicable guidance and confirmed that advisory literals were examples. The implementation reviewer relied on the recorded full suite.


### 2026-12-14T17:19:29+01:00 - activity: watch (24cbea6fb1bf)

Started.

### 2026-12-14T17:19:48+01:00 - activity: watch (24cbea6fb1bf)

kardaj/agent-flow more-structured-docs: Waiting for a push: local work is not in 2b0b6193c57f0469374a471030b9e28ef55aee97

### 2026-12-14T17:22:28+01:00 - activity: commit-and-publish (c67d53653ec8)

Started.

### 2026-12-14T17:22:28+01:00 - activity: commit-and-publish (c67d53653ec8)

Checkout: kardaj/agent-flow on more-structured-docs.

### 2026-12-14T17:22:36+01:00 - activity: commit-and-publish (c67d53653ec8)

Committed 4e54215cc66f8b9877d0a2bb8b7838cad5361f65. Pushing to origin.

### 2026-12-14T17:22:39+01:00 - activity: commit-and-publish (c67d53653ec8)

Pushed 4e54215cc66f8b9877d0a2bb8b7838cad5361f65 to origin/more-structured-docs.

### 2026-12-14T23:20:27+01:00 - activity: watch (24cbea6fb1bf)

kardaj/agent-flow more-structured-docs: timed_out, head unknown.

### 2026-12-15T12:10:20+01:00 - implementation: Primary authority and scoped behavior sources

<!-- agent-flow:structured-entry -->



#### What Changed

Replaced the draft array with a single optional primary label. Updated the repository map, validation, JSON, prompts and guidance. Legacy groups remain readable in rules with their jobs and standing. Configure resolves repeated registrations from evidence and holds an ambiguous replacement for a grouped owner decision.

#### Canonical And Brief Alignment

Feature references and guides own behavior. AGENTS.md retains canonical standing for unique contributor instructions. The specialist architecture prompts and assessment remain unchanged. The authoring commands supply scoped candidates and tell the author to stop before edits if a required source is missing. The reader still sees only the frozen material.

#### Tests And Verification

Scenarios by active brief line. Lines 109–116 use installed map, overlap, exclusions, reference evidence, report and authority tests in test_reviews.py. Lines 118–125 use architecture prompt equality, change and alignment prompt inputs, validation, gate migration and both behavior author commands. Role interpretation, conflicting prescriptions, source ownership, missing pointers and grouped decisions are reviewer or author instructions, tested through the same rendered contracts with disposable checkouts and fake providers. Lines 127–135 retain rollout, reporting, objective, module, shared migration, fixture and setup coverage from the original implementation entry. Lines 136–142 use example and PR range tests, repair and coverage scenarios, both storage modes, combined verdict, stale snapshot, delay and timeout tests. Focused runs covered the new CLI work. Full repository checks launched after formatting and lint. Map inspection returned 139 entries without gaps and validate docs found no blocking issue.

#### Surprises And Struggles

The old configure prompt instructed authors to copy group IDs. Replaced that instruction after focused tests exposed it. The combined receipt records a pending obligation before either pass completes. Delay tests verify the pending state rather than treating an existing file as credit.

#### Workflow Learnings

Registration order must remain independent of classification in architecture prompts. Tests compare rendered output with only the primary authority changed, for both repository and component configurations.

#### Follow-Ups

Formatting, lint and mypy passed. The full suite passed with 1,540 passed and 3 skipped. Obtain independent combined review before publication.


### 2026-12-15T12:34:43+01:00 - review: Amended brief review 1

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 27, 01a2796b-13dd-7271-aa81-7ffaab74791e, needs work.

#### Findings

Check role-only paths against published architecture discovery. Include legacy sources in the behavior author’s candidates and classify the harness guide by the supported interface it owns.

#### Scope Notes

The user explicitly retained standalone architecture review for repository and monorepo scopes. Test continuity against the published registration semantics.


### 2026-12-15T12:40:09+01:00 - review-resolution: Amended brief review 1 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed missing legacy candidates and the harness guide’s ownership of supported commands. The reported architecture regression did not reproduce against 4e54215. Its groups() supplies only canonical registrations to registered_documents(). The owner explicitly retained standalone review discovery. Additional role-only paths remain discoverable as context during source inspection.

#### Changes

In agent_flow/documentation.py and the behaviors prompt, include scoped legacy registrations and their rules. Mark docs/harness-integration.md as behavior in agent-flow.config. Clarify legacy selection and canonical registration in docs/documentation-map.md. Exercise both author commands and architecture prompt continuity in tests/test_behaviors.py and tests/test_reviews.py.

#### Verification

A valid legacy fixture failed to supply cancellation.md before the fix. Four focused cases passed afterwards including both architecture scopes. Map inspection confirmed the harness label. Formatting, lint and mypy passed. Full suite passed with 1,541 passed and 3 skipped. No blocking reference errors.


### 2026-12-15T12:57:41+01:00 - review: Amended brief review 2

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 28, 01a27980-d017-73a1-a247-96b34b5675a5, needs work.

#### Findings

Verify whether a mixed exclusion can confer testing authority. Cover invalid mixed rules and valid exclusions. Clarify legacy standing in alignment and architecture documentation and distinguish the earlier component configuration in plan 0028.

#### Scope Notes

Standalone architecture procedure and the older plan’s lifecycle remain unchanged.


### 2026-12-15T13:05:42+01:00 - review-resolution: Amended brief review 2 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Mixed exclusions did not reproduce. The existing allowed-key check rejects exclude alongside role or label. Confirmed the missing regression coverage and ambiguous legacy wording.

#### Changes

Added installed-CLI checks in tests/test_reviews.py for invalid mixed exclusions and an exact exclusion overriding a testing glob without granting alignment authority. Clarified legacy standing in docs/contact-surfaces.md and docs/architecture-review.md. Added a migration note to 0028 without changing its requirements or status.

#### Verification

Ten focused tests passed. Brief 0028 validation and reference checks passed. Formatting, lint and mypy passed. Full suite passed with 1,543 passed and 3 skipped.


### 2026-12-15T13:23:05+01:00 - review: Amended brief review 3

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 29, 01a27998-3651-7db1-95f4-f4af70227412, needs work. Documentation ready.

#### Findings

Exercise scalar testing authority without a checklist through both installed diff review modes and remove inline workflow-file string surgery from the architecture continuity test.

#### Scope Notes

Review found test coverage and setup issues only. No product defect identified.


### 2026-12-15T13:28:02+01:00 - review-resolution: Amended brief review 3 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both the fixture setup issue and the coverage gap. No production behavior changes were needed.

#### Changes

In tests/test_reviews.py, register_sdk_behavior edits the selected scope structurally with tomlkit. In tests/test_pr_review.py, installed local preview and PR publication cases now use a scalar testing label without a checklist, retain legacy cases, and verify the test-design pass receives the guide.

#### Verification

Four focused tests passed. Formatting, lint and mypy passed. Full suite passed with 1,544 passed and 3 skipped. No blocking reference errors.


### 2026-12-15T13:42:15+01:00 - review: Amended brief review 4

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 30, 01a279ac-a5a2-7641-a68e-e0d4be69297b, needs work.

#### Findings

Cover behavior prompt delivery in both storage modes. Verify whether same-scope legacy and map entries can silently coexist. Correct the direct setup example in 0028.

#### Scope Notes

The mixed-scope diagnostic in resolve needs an installed CLI check before concluding that data can be lost.


### 2026-12-15T13:47:46+01:00 - review-resolution: Amended brief review 4 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed missing installed prompt coverage and the stale example. Silent loss did not reproduce. resolve rejects legacy groups and a documentation table together within one scope, while independent scopes remain supported.

#### Changes

Expanded tests/test_behaviors.py and tests/test_gate_records.py to verify rendered prompts in both storage modes. Added root and component checks for distinct and overlapping mixed registrations in tests/test_reviews.py. Clarified the restriction in docs/documentation-map.md and updated the 0028 component example.

#### Verification

Ten focused cases passed. Brief 0028, workbook and reference validation passed. Formatting, lint and mypy passed. Full suite passed with 1,550 passed and 3 skipped.


### 2026-12-15T14:06:29+01:00 - review: Amended brief review 5

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 31, 01a279be-b496-7e93-b124-b288fff0856e, needs work. Documentation ready.

#### Findings

Test successful completion after a delay in either required pass and attempt to record the gate while the other pass is pending.

#### Scope Notes

The existing delay test only released the fake with a timeout. No production defect reported.


### 2026-12-15T14:11:13+01:00 - review-resolution: Amended brief review 5 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed a coverage gap for delayed success and gate attempts during review. No production changes required.

#### Changes

Extended tests/test_reviews.py to hold either pass and attempt gate approval while pending. Verify no early verdict, successful approval and freshness after both passes succeed, and rejection after either timeout.

#### Verification

All four focused cases passed. Formatting, lint and mypy passed. Full suite passed with 1,552 passed and 3 skipped. No blocking reference errors.


### 2026-12-15T14:24:43+01:00 - review: Amended brief review 6

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 32, 01a279d4-3577-7fe0-b239-247040bfeea6, needs work. Documentation ready.

#### Findings

Verify the same reference changing primary authority in the installed implementation and PR review prompts.

#### Scope Notes

Existing tests compared alignment and standalone architecture prompts only.


### 2026-12-15T14:30:42+01:00 - review-resolution: Amended brief review 6 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed missing regression coverage for the change-review authority transition. No production changes required.

#### Changes

Tests in tests/test_reviews.py check exact authority before and after the change through alignment and implementation prompts for both scopes, with identical architecture prompts. Tests in tests/test_pr_review.py exercise both labels on the same reference through installed PR diff review with a fake provider.

#### Verification

Five focused tests passed. Formatting, lint and mypy passed. Full suite passed with 1,553 passed and 3 skipped. No blocking reference errors.


### 2026-12-15T14:45:49+01:00 - review: Amended brief review 7

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 33, 01a279e6-08fb-7033-9ea1-4655bc014f12, needs work.

#### Findings

Exercise first-time behavior generation without an existing reference or registered behavior sources. Link the harness guide to source selection and identify the current provider assignments from the historical discussion.

#### Scope Notes

The existing fixture always created behavior pages. No product failure reported.


### 2026-12-15T14:51:13+01:00 - review-resolution: Amended brief review 7 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the existing behavior fixture always supplied pages. Added coverage for empty projects and clarified both documentation pointers.

#### Changes

In tests/test_behaviors.py, separate author setup from existing reference pages. Exercise first-time generation through both commands and the installed prompt with a fake provider in both storage modes. Link docs/harness-integration.md and docs/documentation-map-discussion.md to the maintained guidance.

#### Verification

All 18 behavior tests passed. Formatting, lint and mypy passed. Full suite passed with 1,555 passed and 3 skipped. No blocking reference errors.


### 2026-12-15T15:08:22+01:00 - review: Amended brief review 8

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 34, 01a279f8-d1e0-72b3-ad3b-0c0d9b852797, needs work.

#### Findings

Distinguish needs-sorting from missing inspection, missing guidance and inaccurate content in provider reporting. Document intended contract revisions during clarification and brief review. Correct plural label wording in the storage guide.

#### Scope Notes

The category is already supported. The missing coverage concerns the provider contract and report output.


### 2026-12-15T15:13:33+01:00 - review-resolution: Amended brief review 8 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the coverage gap and both guide omissions. No production changes required.

#### Changes

Added installed-CLI report tests in tests/test_reviews.py for inspected ambiguity alongside missing guidance and inaccurate content, with and without incomplete inspection. Checked both clarification and brief review prompts. Updated docs/documentation-map.md and docs/storage-modes.md.

#### Verification

Four focused tests passed. Formatting, lint and mypy passed. Full suite passed with 1,557 passed and 3 skipped. No blocking reference errors.


### 2026-12-15T15:24:10+01:00 - review: Amended brief review 9

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 35, 01a27a0d-46d9-7013-bd9c-ef8fc6ffc74d, needs work.

#### Findings

Disambiguate registered guidance in 0040 in light of the explicit owner decision to preserve standalone architecture discovery. Remove generic external evidence instructions from the documentation coherence child.

#### Scope Notes

The published architecture implementation uses configured canonical paths only and retains separate source discovery. Role-only registrations were never canonical.


### 2026-12-15T15:33:45+01:00 - review-resolution: Amended brief review 9 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Clarified that standalone architecture inputs retain every canonical path regardless of primary label, preserving the published discovery behavior requested by the owner. Confirmed conflicting evidence instructions in the alignment documentation child.

#### Changes

Clarified 0040 in both copies and verified fresh brief approval from 01a27a17-d4ac-71c2-bcf0-4ae39ad58ee0. Updated workflow.py and review-docs.md.j2 to supply canonical metadata with document-only instructions. Extended tests/test_gate_records.py to verify direct and embedded prompts.

#### Verification

Both storage modes reproduced the instruction conflict before the fix. Three focused tests passed afterwards. Formatting, lint and mypy passed. Full suite passed with 1,557 passed and 3 skipped. No blocking reference errors.


### 2026-12-15T15:50:15+01:00 - review: Amended brief review 10

<!-- agent-flow:structured-entry -->



#### Review

Implementation iteration 36, combined review 01a27a1f-c2f5-7071-b09d-2a61ec9c577c, ready.

#### Findings

Both implementation and documentation reviewers reported ready. No findings or test gaps.

#### Scope Notes

All 139 map entries resolved. Advisory behavior output paths are intentional. AGENTS.md retains unique standards. Standalone architecture review keeps its existing inputs.


### 2026-12-15T15:50:58+01:00 - activity: commit-and-publish (1bd7b60c245e)

Started.

### 2026-12-15T15:51:00+01:00 - activity: commit-and-publish (1bd7b60c245e)

Checkout: kardaj/agent-flow on more-structured-docs.

### 2026-12-15T15:51:17+01:00 - activity: commit-and-publish (1bd7b60c245e)

Committed 3f72707ec0223d10a4a784f491c09fa1f41fcf57. Pushing to origin.

### 2026-12-15T15:51:22+01:00 - activity: commit-and-publish (1bd7b60c245e)

Pushed 3f72707ec0223d10a4a784f491c09fa1f41fcf57 to origin/more-structured-docs.

### 2026-12-15T15:51:43+01:00 - activity: watch (67ba88493c82)

Started.
