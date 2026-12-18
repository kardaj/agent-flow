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
### 2026-12-17T23:10:30+01:00 - implementation: Managed implementation judgement

<!-- agent-flow:structured-entry -->



#### What Changed

Added a packaged judgement prompt and managed implementation instructions for fresh read-only host delegation, escalation, recording and reporting. The principles live in the child prompt. Updated the engineering principles reference and prompt policy.

#### Canonical And Brief Alignment

Brief 0048 preserves owner responsibility, ad hoc precedence, reserved decisions and independent gates. The owner appends ordinary substantive judgement entries through the resolved workbook command. No new provider launch, approval mechanism or storage path.

#### Tests And Verification

Four focused installed CLI tests passed in 40.66s. Scenario 1 ran the managed owner and separate child in embedded and stealth projects, checked ad hoc isolation with a managed brief active and exercised workspace prompts. Scenario 2 checked the rendered trigger, retry examples, scope and independent role. Scenario 3 recorded a choice, approved the workbook via the fake reviewer, resumed, then recorded an escalation and replacement and observed lost finish eligibility. Scenario 4 exercised a failed append and recovery and checked the escalation instructions. Scenario 5 ran the installed wheel outside the checkout, removed its child asset and observed a failed guidance command while implementation instructions remained available. Stealth evidence stayed external.

The tests simulate owner actions and verify instructions, including completion reporting. They do not measure a live model's decisions, actual host delegation or the fidelity of a generated summary. Formatting, lint and mypy passed. The first suite reported 1934 passed, 3 skipped, four previously reproduced workspace fixture failures and one new harness failure. After restoring the shared workflow, all five focused tests including the harness regression passed.

The full rerun passed formatting, lint and mypy. Pytest reported 1935 passed, 3 skipped and 4 failures. Both variants of test_workspace_review_validates_each_guide_and_allows_signoff, test_mixed_review_blocks_on_missing_member_base and test_execution_guide_replaces_deleted_registration_only_for_its_owner fail with the same invalid fake documentation assessment reproduced on unchanged 8ff5d57 before this work. The ready_workspace_provider fixture lacks coordinated review evidence. None of these cases exercises judgement. The suite remains red. No baseline failures were suppressed.

#### Surprises And Struggles

Extracted mode validation to keep prompt dispatch within the existing complexity limit. Ad hoc entry must preserve the rendered workflow prefix. The shared procedure explicitly forbids ad hoc consultation and managed workbook writes instead of omitting the section.

#### Workflow Learnings

Separating the child prompt allows the owner to keep working and escalate when guidance is missing.

#### Follow-Ups

Collect representative host outcomes during real implementation work. No live judgement was needed for this change.

### 2026-12-18T00:34:35+01:00 - review: Interrupted independent assessment

<!-- agent-flow:structured-entry -->

Reviewer thread 01a28640-0d0f-7010-b9b6-a77c6ca78775 stopped during verification without returning a verdict. Full local CI evidence for this snapshot is in /private/tmp/agent-flow-run.smMg0TGo/result.

#### Review

No final readiness or workbook approval. A fresh independent assessment is required.

#### Findings

No final findings returned. The last progress report observed the same four baseline failures.

#### Scope Notes

The interrupted run cannot establish a gate. The workspace fixture failures still prevent publication.

### 2026-12-18T00:48:55+01:00 - review: Round 2 verification and document roles

<!-- agent-flow:structured-entry -->



#### Review

Combined review 01a2865b-c914-7a23-af32-e3786e0d660c returned needs work.

#### Findings

Four pre-existing workspace fake responses block required verification. The engineering principles index and product philosophy are unmapped.

#### Scope Notes

Review found no judgement behavior defect. Archived 0042 broken links were classified as unrelated baseline findings. Only test inputs and assertions need adjustment for the workspace blocker.

### 2026-12-18T00:49:24+01:00 - review-resolution: Round 2 provider evidence and map

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both findings. The workspace tests used single-review reports and assumed the documentation map was still the last prompt line. Once the fake returned valid assessments, the blocked gate correctly refused approval using the current coordinated review message.

#### Changes

Updated tests/test_workspaces.py to supply scoped assessments, extract documentation evidence before the coverage instructions and assert the current refusal diagnostic. No production workspace review changes. Registered docs/philosophy.md as a design standard and docs/engineering-principles.md as an unlabeled index in agent-flow.config.

#### Verification

All four previously failing installed cases passed together. Intended and applied config validation passed. The map shows both new roles and preserves the canonical prompt policy and testing checklist job. The clarify prompt contains the product philosophy mapping. Sync was previewed only because applying it would migrate unrelated tracked historical gates. The preview warned about the legacy 0005 archive file. Formatting, lint and type checks passed. Full suite passed with 1939 passed, 3 skipped and 33 warnings. The local CI log is /private/tmp/agent-flow-run.W3RB5Ikg/result. Git diff whitespace checks passed.

### 2026-12-18T01:26:13+01:00 - review: Round 3 traceability and host delegation

<!-- agent-flow:structured-entry -->



#### Review

Combined review 01a28681-b771-7552-809b-3c874533cc3a returned needs work.

#### Findings

The owner prompt test could miss removal of record fields and the completion reporting requirement. The harness guide described the absence of a separate session too broadly.

#### Scope Notes

Prior verification and map findings were resolved. The host owns delegation.

### 2026-12-18T01:26:13+01:00 - review-resolution: Round 3 test and guide corrections

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both findings against the rendered workflow and harness guide.

#### Changes

In tests/test_agent_finish.py the installed CLI test now checks the workbook command, every required field, failed attempts, recovery, linked outcomes and the full completion reporting instruction. In docs/harness-integration.md the guide distinguishes the CLI prompt from the host's read-only child.

#### Verification

Formatting, lint, type and whitespace checks passed. The full suite passed with 1939 tests passed, 3 skipped and 33 warnings. Local verification log at /private/tmp/agent-flow-run.29VNWOVb/result.

### 2026-12-18T01:53:42+01:00 - review: Round 4 prompt coverage

<!-- agent-flow:structured-entry -->



#### Review

Combined review 01a28681-b771-7552-809b-3c874533cc3a was followed by round 4 reviewer 01a2869e-992f-7640-ad42-3aa2cf0ee557. Implementation needs work. Documentation is ready.

#### Findings

The owner test did not require action without confirmation. The child test checked only the principles heading.

#### Scope Notes

Both instructions already exist. The gap concerns protection against accidental removal.

### 2026-12-18T01:53:42+01:00 - review-resolution: Round 4 decision and principles assertions

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed by comparing the assertions to both rendered prompt contracts.

#### Changes

Added installed CLI assertions for applying and verifying supported decisions without confirmation, escalation, prior decisions, child context and authority, and representative principles in tests/test_agent_finish.py. The installed wheel test in tests/test_release_artifact.py also checks substantive guidance.

#### Verification

Formatting, lint, type and whitespace checks passed. The full suite passed with 1939 tests passed, 3 skipped and 33 warnings. Local verification log at /private/tmp/agent-flow-run.MK2Beu4u/result.

### 2026-12-18T02:31:30+01:00 - review: Round 5 judgement identity and scope

<!-- agent-flow:structured-entry -->



#### Review

Combined review 01a286bc-dc59-73f2-ada5-5c0255eb3003 returned needs work. Implementation ready, documentation needs work.

#### Findings

The owner instructions allowed missing attribution for successful decisions. The canonical policy left isolation of the principles implicit.

#### Scope Notes

Successful consultations require an identity. Failed calls can lack one. The index points to the policy and packaged prompt.

### 2026-12-18T02:31:30+01:00 - review-resolution: Round 5 attribution and isolation

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both against the observability contract and acceptance criteria.

#### Changes

Updated implementation-workflow.md.j2 and docs/prompt-workflow-philosophy.md to require a child name or task label and any supplied provider or host ID for success. Made the exclusive child scope explicit in that policy. Updated tests/test_agent_finish.py to assert the two attribution cases and exercise a named recommendation.

#### Verification

Formatting, lint, type and whitespace checks passed. Full suite passed with 1939 tests passed, 3 skipped and 33 warnings. Local verification log at /private/tmp/agent-flow-run.KYRu0yHa/result.

### 2026-12-18T03:00:07+01:00 - activity: commit-and-publish (14f7011e30ef)

Started.

### 2026-12-18T03:00:13+01:00 - activity: commit-and-publish (14f7011e30ef)

Committed 8664ba951bb965a2e018c383cd64b8ada328bec7 on more-tweaks: Add independent judgement guidance for managed implementation

### 2026-12-18T03:00:36+01:00 - activity: commit-and-publish (14f7011e30ef)

kardaj/agent-flow more-tweaks: checked origin/more-tweaks and kardaj/agent-flow/main.

### 2026-12-18T03:00:39+01:00 - activity: commit-and-publish (14f7011e30ef)

Pushed 8664ba951bb965a2e018c383cd64b8ada328bec7 to origin/more-tweaks (kardaj/agent-flow).

### 2026-12-18T03:01:05+01:00 - activity: commit-and-publish (14f7011e30ef)

kardaj/agent-flow more-tweaks: created PR #20 https://github.com/kardaj/agent-flow/pull/20

### 2026-12-18T03:01:26+01:00 - activity: watch (57cb5b3e8acb)

Started.

### 2026-12-18T03:35:14+01:00 - activity: watch (57cb5b3e8acb)

kardaj/agent-flow more-tweaks: checks_finished, head 8664ba951bb965a2e018c383cd64b8ada328bec7 PR #20.

### 2026-12-18T03:35:44+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->



#### Review

Watch returned checks_finished for kardaj/agent-flow PR #20, branch more-tweaks, head 8664ba951bb965a2e018c383cd64b8ada328bec7. Aggregate SUCCESS, two successful checks, zero failures or pending results. Full details available.

#### Findings

- [Test and lint, run 50205911547](https://github.com/kardaj/agent-flow/actions/runs/50205911547/job/154838208023) passed. No action.
- [Test and lint, run 50205842405](https://github.com/kardaj/agent-flow/actions/runs/50205842405/job/154837993004) passed. No action.

#### Scope Notes

No comments were reported. The PR remained open at the end of this watch.

### 2026-12-18T03:36:08+01:00 - activity: watch (e0b795f70caa)

Started.

### 2026-12-18T06:46:48+01:00 - activity: watch (e0b795f70caa)

kardaj/agent-flow more-tweaks: merged, head 8664ba951bb965a2e018c383cd64b8ada328bec7 PR #20.

### 2026-12-18T06:47:06+01:00 - review: External review 2

<!-- agent-flow:structured-entry -->



#### Review

The terminal watch confirmed [PR #20](https://github.com/kardaj/agent-flow/pull/20) merged for kardaj/agent-flow on branch more-tweaks at head 8664ba951bb965a2e018c383cd64b8ada328bec7. Local HEAD matches the published and merged PR head.

#### Findings

No new comments or check results arrived on merge. Both named checks passed in External review 1 for the same head. No further code changes were needed.

#### Scope Notes

The initial delivery assessment requires fresh independent sign-off covering the final workbook and delivery evidence. The ordinary implementation gate remains fresh. The active brief validated without warnings.

Post-merge verification passed formatting, lint, mypy and the full suite with 1939 passed, 3 skipped and 33 warnings. Log at /private/tmp/agent-flow-run.Zopj5BAD/result. The checkout is now clean on main at 84bfc0d8560005e52bea237c89337a77c81c3e10, identical to origin/main. This merge commit has the published more-tweaks head 8664ba951bb965a2e018c383cd64b8ada328bec7 as its second parent. Both commits have tree 2e80314dd8efb7f11947cafe2383a20dcda88ab9. The delivery is kardaj/agent-flow PR #20 on more-tweaks at that published head.
