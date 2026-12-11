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
### 2026-12-11T10:43:39+01:00 - implementation: Deployment guidance in brief authoring and review

<!-- agent-flow:structured-entry -->

The embedded and stealth CLI rendering tests directly cover all three brief scenarios. They check that ordinary releases need no rollout section, ordered releases can proceed through implementation and PR validation together with activating merges held by the operator, and evidence-dependent decisions wait for live observations while independent work continues. The workspace CLI test verifies shared feature scope and existing signoff guidance in both prompts. The shared partial and canonical prompt policy describe the author and reviewer responsibilities. Ruff formatting and lint passed, mypy passed, and pytest reported 1463 passed, 3 skipped and 33 warnings.

#### What Changed

Added shared deployment guidance to the author and reviewer prompts, updated the canonical prompt policy and added rendered-prompt assertions.

#### Canonical And Brief Alignment

The guidance treats each feature as one brief and retains operator ownership, independent signoff and PR validation for each release.

#### Tests And Verification

The test results and three scenario dispositions are recorded above. The first independent review identified two additional clauses to assert.

#### Surprises And Struggles

The first workbook append put the summary before the required sections. The workbook validator identified the empty headings.

#### Workflow Learnings

Fill the generated sections after appending and validate the workbook before requesting independent review.

#### Follow-Ups

Verify the two additional assertions and resubmit for independent review.


### 2026-12-11T10:48:58+01:00 - review: Independent review 1

<!-- agent-flow:structured-entry -->

#### Review
Reviewer 01a2647c-a3df-7170-aa2b-f543022b01f4 returned needs work.
#### Findings
Six implementation workbook sections were empty. Prompt tests missed the deployment-count justification and missing production fact clauses.
#### Scope Notes
Both findings concern this change. Brief and artifacts passed validation.


### 2026-12-11T10:54:11+01:00 - review-resolution: Independent review 1 resolution

<!-- agent-flow:structured-entry -->



#### Dispositions

Both findings were confirmed and resolved.

#### Changes

Filled the implementation sections in this workbook. Extended tests/test_workflow.py to check the single-deployment justification exemption and the reviewer's request for a missing production fact.

#### Verification

Workbook validation passed after the repair. Ruff formatting, lint and mypy passed. Pytest reported 1,463 passed, 3 skipped and 33 warnings.


### 2026-12-11T10:59:13+01:00 - review: Independent review 2

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a26486-6606-74b3-869b-2906d16db418 returned ready.

#### Findings

No findings or test gaps.

#### Scope Notes

Reviewed the active brief and all six canonical documents. Brief, workbook and artifact validation passed.


### 2026-12-11T10:59:22+01:00 - activity: watch (312c49a0639a)

Started.

### 2026-12-11T10:59:40+01:00 - activity: watch (312c49a0639a)

kardaj/agent-flow main: Waiting for a push: local work is not in bc1b52b299ef4dac5eb5f8c97b1f917b54877db0

### 2026-12-11T11:03:33+01:00 - activity: watch (312c49a0639a)

Failed (WatchError); see command output.
