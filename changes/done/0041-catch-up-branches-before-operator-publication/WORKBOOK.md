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
### 2026-12-11T17:51:32+01:00 - implementation: Human catch-up and publication

<!-- agent-flow:structured-entry -->



#### What Changed

The root catch-up and listed publisher share reconciliation with the agent commands. Operator branch protection, workspace selection, and legacy Git-configured publication remain at the command boundary.

#### Canonical And Brief Alignment

Protected release branches incorporate their own remote and their PR destination or catalog trunk. On trunk only the same-named remote branch is checked. An active brief requires fresh implementation review after either command advances a branch.

#### Tests And Verification

Installed-command scenarios exercise both callers with disposable Git repositories, a simulated GitHub endpoint and a resolver executable. Operator-specific scenarios cover protection overrides, published trunk advances, and unlisted repositories.

The rendered-prompt regression caught operator-only command examples in agent guidance. After correcting the wording, the focused regression passed. Formatting, lint and mypy passed, and the full suite reported 1,521 passed and three skipped.

#### Surprises And Struggles

The existing human workspace publisher attempts subsequent pushes after an ordinary member push failure. It can retain that behavior while halting remaining pushes when a remote races.

#### Workflow Learnings

The separate caller permissions belong in preflight. Branch integration and gate invalidation can operate on the selected targets through the same code.

#### Follow-Ups

Obtain independent implementation review against the active brief.


### 2026-12-11T22:18:29+01:00 - review: Independent implementation review 1

<!-- agent-flow:structured-entry -->



#### Review

Independent implementation review session `01a266f2-89b6-7eb2-9c9d-7bffe2bf993d` returned needs work.

#### Findings

The publisher fetched the PR base before integrating the remote counterpart. An installed-command reproduction confirmed that a GitHub outage left the local branch behind the fetched remote work. Reconciliation now completes the counterpart step before resolving the base. Regression cases cover operator and agent publication with failed PR lookup or a missing base branch.

#### Scope Notes

The reviewer reported one blocking finding. The fix preserves the shared integration and gate invalidation paths.

After the fix, all four new regression cases passed. Formatting, lint and mypy passed, and the full suite reported 1,525 passed and three skipped.


### 2026-12-11T22:32:43+01:00 - review: Independent implementation review 2

<!-- agent-flow:structured-entry -->



#### Review

Session `01a266fe-6676-7472-9a7d-d4965a19747a` identified a gap in installed-command coverage for catalog trunk selection.

#### Findings

Extended the existing no-PR scenario to both root commands. The scenario gives catalog trunk and GitHub's default branch separate commits, then checks the exact merge parents, file contents, review hold and remote branch state.

#### Scope Notes

This finding required test coverage only.

Both operator commands passed the catalog trunk scenario. Repository formatting, lint and mypy passed. The full suite reported 1,527 passed and three skipped.


### 2026-12-11T22:47:41+01:00 - review: Independent implementation review 3

<!-- agent-flow:structured-entry -->



#### Review

Session `01a2670b-992b-7370-87a5-3070789e0881` identified an explicit-target conflict and two coverage gaps.

#### Findings

Reproduced the resolver receiving the active brief instead of the explicit objective and restored explicit resolver input. Added installed-command coverage for dirty protected-branch refusal, stale review on forced publication, and rendered guidance in embedded and stealth modes.

#### Scope Notes

The operator confirmed that a human can publish after inspection. The agent requires another independent review round against the active brief. An explicit objective still guides conflict resolution. A human push leaves the invalidated gate stale.

Updated the active brief, documentation, rendered guidance and installed-command scenarios to reflect this decision. Formatting, lint and mypy passed. The full suite reported 1,528 passed and three skipped, including human retries and agent publication with a separate objective.


### 2026-12-12T07:47:50+01:00 - review: Independent implementation review 4

<!-- agent-flow:structured-entry -->



#### Review

Session `01a268fd-05fe-70e1-a249-3c6955d5e585` returned ready against the updated active brief, independently approved by session `01a268fa-f45d-7f82-96fd-39adc37db3f3`.

#### Findings

The reviewer reported no findings or test gaps. Brief, workbook and artifact validation passed.

#### Scope Notes

Publication on main belongs to the operator. If reconciliation advances the branch, agent publication requires fresh verification and independent review of the combined result.


### 2026-12-12T07:48:23+01:00 - activity: watch (83f62ad3bb4b)

Started.

### 2026-12-12T07:48:43+01:00 - activity: watch (83f62ad3bb4b)

kardaj/agent-flow main: Waiting for a push: local work is not in 134172a6f8b778611e45a8f3ee2f42f1f67332d0

### 2026-12-12T08:09:53+01:00 - activity: watch (83f62ad3bb4b)

kardaj/agent-flow main: checks_finished, head 64f84727eb159fd6b1a6b09c8952ca8bc71ee846.

### 2026-12-12T08:09:53+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->

#### Review

The watch returned `checks_finished` for the published main commit `64f84727eb159fd6b1a6b09c8952ca8bc71ee846`. GitHub reported success with one check, zero failures and zero pending checks. Full check details were available.

#### Findings

[Test and lint](https://github.com/kardaj/agent-flow/actions/runs/48943591145/job/150534080712) passed. No corrective action was needed.

#### Scope Notes

The push had no associated pull request or comments. Watching ended with the completed main branch checks.
