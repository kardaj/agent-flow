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
### 2026-12-11T14:02:48+01:00 - implementation: Catch up eligible branches before publishing

<!-- agent-flow:structured-entry -->

Implemented local and workspace reconciliation, staged-work protection, resolver isolation, activity reporting, gate invalidation and guarded publication retries. Installed CLI scenarios in tests/test_catch_up.py cover staged plus unstaged/untracked work, stacked and fork PRs, lookup outage and ambiguity, missing base, first and repeated publication, clean and conflicting divergence, best-judgment resolution, base conflict after fast-forward, failed second step and recovery, content-identical merge and fresh gate retry, competing push, and a clean workspace member holding all pushes. tests/test_workspaces.py exercises catalog and remote preflight, a later ineligible workspace member, reference scope and successful multi-member publication. Formatting, lint and mypy passed. Full suite: 1477 passed, 3 skipped. Provider and hosting interactions used controlled stand-ins with real Git in temporary repositories.

#### What Changed

Added local reconciliation and invoked it from agent publication.

#### Canonical And Brief Alignment

Both commands use the catalog preflight and workspace scope. A retained catch-up holds pushes and invalidates the applicable implementation gate.

#### Tests And Verification

The scenario mapping above covers all behavioral test families. Formatting, lint and mypy passed and the first full suite passed 1477 tests with 3 skips.

#### Surprises And Struggles

An ordinary work commit can leave partial staged edits in the checkout. The command keeps that commit local and lists the remaining paths.

#### Workflow Learnings

A disposable merge worktree preserves the last completed local step if the resolver fails.

#### Follow-Ups

Address the independent reviewer’s findings and rerun verification.


### 2026-12-11T14:30:17+01:00 - review: Independent implementation review 1

<!-- agent-flow:structured-entry -->

Reviewer 01a26532-f908-7ec2-a31b-956c8999fc79 returned needs work. Confirmed incomplete workbook sections, missing unpublished member head on hold, insufficient failure detail in activity, and coverage gaps for fast-forward gate invalidation in stealth, standalone branch preflight, workspace push ordering and rendered prompts.

#### Review

Iteration 1, reviewer 01a26532-f908-7ec2-a31b-956c8999fc79, needs work.

#### Findings

Incomplete workbook sections, missing pending member SHA on hold, missing failure reasons in activity, and the four test gaps summarized above.

#### Scope Notes

The reviewer inspected all configured canonical documents and relied on the recorded full-suite result.


### 2026-12-11T14:36:30+01:00 - review-resolution: Resolve independent review 1 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed and addressed all three findings and all four test gaps. The original workbook validator reported six empty headings. Three focused regression cases demonstrated the missing journal detail and missing workspace member head before the fixes.

#### Changes

Filled the implementation and review workbook sections. Updated publication.py to identify outstanding local heads and the failing operation, and reconciliation.py to expose a journal-safe resolver failure. Added installed-CLI tests for stealth fast-forward invalidation, preflight refusal on both commands, completed local phases before any workspace push, activity failure details and retained member heads. Added assertions against both embedded and stealth rendered implementation prompts.

#### Verification

Workbook validation, Ruff formatting, lint and mypy passed. The full suite passed with 1489 tests, 3 skipped and 33 warnings. The reporting regression cases now pass in that suite.


### 2026-12-11T14:47:16+01:00 - review: Independent implementation review 2

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a26551-fc3d-7680-95c6-aeb90314a18b returned needs work.

#### Findings

An unacknowledged modify/delete or binary conflict could be staged after provider success. A later rejected workspace push omitted the member and failed step from activity. Both were reproduced through the installed entry point.

#### Scope Notes

The brief, workbook and registered artifacts passed validation. The findings affect the local resolution contract and partial publication reporting.


### 2026-12-11T14:54:01+01:00 - review-resolution: Resolve independent review 2 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both defects with failing installed-CLI tests, then fixed both.

#### Changes

The reconciliation adapter validates explicit keep/delete decisions against the original unmerged paths and the resulting files before staging. Publication reports the member, commit and destination of a failed push. Added a modify/delete regression covering an omitted decision and an explicitly retained file, and a workspace test where the first push succeeds and the second is rejected.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1491 tests, 3 skipped and 33 warnings.


### 2026-12-11T15:04:51+01:00 - review: Independent implementation review 3

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a26561-fe85-73f2-a4e5-fbbb2feabc37 returned needs work.

#### Findings

Make rerunning repository checks explicit in the owner prompt. Add a later-member workspace push race and verify that failed workspace preflight preserves local heads, indexes, fetched state and remote branches.

#### Scope Notes

The active brief governed the review. Brief, workbook and artifact validation passed.


### 2026-12-11T15:10:10+01:00 - review-resolution: Resolve independent review 3 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the ambiguous instruction through failing assertions in both rendered prompt modes. Addressed the two workspace coverage gaps.

#### Changes

Updated the shared implementation prompt to require rerunning repository checks on the resulting local head before independent review. Added an installed-CLI test that races a later member after the first push succeeds and checks both remote heads, the local merge parents and the hold message. The preflight tests now compare every writable member’s HEAD, index, fetched state and remote branches and check for transport activity.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1492 tests, 3 skipped and 33 warnings.


### 2026-12-11T15:21:07+01:00 - review: Independent implementation review 4

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a26570-c1bc-7e42-a579-06c3836cbdd5 returned needs work.

#### Findings

The generic reconciliation message described a fast-forward to an existing remote commit as local unpublished work. The fast-forward scenario needs to distinguish review state from publication state.

#### Scope Notes

The reviewer found no other issues and confirmed brief, workbook and artifact validation.


### 2026-12-11T15:30:14+01:00 - review-resolution: Resolve independent review 4 finding

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the misleading fast-forward status with a failing installed-CLI regression.

#### Changes

Updated publication.py to report the review requirement and identify an already-published head by SHA and remote branch. The stealth fast-forward scenario verifies both statements and rejects messages describing that head as unpublished.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1492 tests, 3 skipped and 33 warnings.


### 2026-12-11T15:41:17+01:00 - review: Independent implementation review 5

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a26583-243b-7252-ad4c-623b81a274cc returned needs work.

#### Findings

Add direct installed-CLI coverage for a staged commit leaving other work in a later workspace member while an earlier member already has unpublished work.

#### Scope Notes

The finding concerns coverage. The prior tests demonstrated staged selection in a single repository and workspace holds after remote reconciliation separately.


### 2026-12-11T15:47:58+01:00 - review-resolution: Resolve independent review 5 coverage gap

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed and addressed the missing workspace partial-staging scenario.

#### Changes

Added an installed-CLI test in tests/test_catch_up.py with unpublished work in the first member and staged, unstaged and untracked work in the second. It checks the resulting local commits, preserved files, absence of transport events and unchanged remote refs.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1493 tests, 3 skipped and 33 warnings.


### 2026-12-11T16:02:31+01:00 - review: Independent implementation review 6

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a26593-5c8e-70d0-ac85-9ed4f683fa2e returned needs work.

#### Findings

Preserve pending-head and resume instructions after a later local step fails. Respect the configured Codex executable and arguments for resolution. Check both local commits at the first push boundary. Installed-CLI regression tests reproduced the missing hold and ignored configured wrapper.

#### Scope Notes

The brief, workbook and artifact validations passed. The findings concern partial reconciliation, provider configuration and publication ordering.


### 2026-12-11T16:09:57+01:00 - review-resolution: Resolve independent review 6 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed both defects through failing installed-CLI tests. Added coverage for both local commits at the first push boundary.

#### Changes

Publication records progress after each retained reconciliation and prints the review hold when a later local step fails. The resolver uses the configured Codex command and arguments, resolves relative executables against the source checkout and protects wrapper-owned invocation options. Tests cover a configured wrapper, partial workspace failure in output and activity, and workspace commit ordering.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1494 tests, 3 skipped and 33 warnings.


### 2026-12-11T16:21:33+01:00 - review: Independent implementation review 7

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a265a7-7b18-7683-ae08-d25222e138f2 returned needs work.

#### Findings

Strengthen lookup failure tests with an advanced trunk, verify the complete parent list, and distinguish an inaccessible existing PR base from a missing branch.

#### Scope Notes

The finding concerns test evidence. The brief, workbook and artifact validations passed.


### 2026-12-11T16:26:23+01:00 - review-resolution: Resolve independent review 7 coverage gap

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the original tests did not distinguish an absent branch from a denied fetch or prove that the local work commit had exactly one parent.

#### Changes

Advanced trunk before each failure scenario, checked the complete parent list and verified the upstream-only file stayed absent locally. Added an existing fork PR base with denied read access and verified both the attempted fetch and its diagnostic.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1495 tests, 3 skipped and 33 warnings.


### 2026-12-11T16:38:24+01:00 - review: Independent implementation review 8

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a265b6-8ff0-7d21-b192-d589818d3414 returned needs work.

#### Findings

Confirmed with a failing regression that the workspace activity log did not classify a hook rejection. Add direct coverage for catalog trunk differing from the GitHub default and for a second competing push during retry.

#### Scope Notes

All six canonical documents were reviewed. Brief, workbook and artifact validations passed.


### 2026-12-11T16:43:34+01:00 - review-resolution: Resolve independent review 8 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the missing hook-rejection reason with a failing installed-CLI regression. Addressed both remaining coverage requests.

#### Changes

The Git writer classifies push failures for the durable activity log while keeping raw diagnostics separate. Tests verify a hook rejection is identified without recording private hook output, catalog trunk wins when GitHub’s default differs, and a second competing push during retry is reconciled and held for review.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1496 tests, 3 skipped and 33 warnings.


### 2026-12-11T16:53:58+01:00 - review: Independent implementation review 9

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a265c6-4c92-7b61-bb4c-36bef88e1e91 returned needs work for two test gaps.

#### Findings

Assert the retained fast-forward and follow-up review instructions in both output and activity when the second reconciliation fails. Assert the retry instructions when staged work leaves edits in single-repository and workspace publication.

#### Scope Notes

The reviewer reported no implementation findings.


### 2026-12-11T16:58:51+01:00 - review-resolution: Resolve independent review 9 coverage gaps

<!-- agent-flow:structured-entry -->



#### Dispositions

Addressed both missing assertions in existing installed-CLI scenarios.

#### Changes

The failed second reconciliation test checks the exact retained fast-forward and review instructions in command output and activity. Both partial-staging tests require the diagnostic to explain that the caller should clean the remaining work before retrying.

#### Verification

Formatting, lint and mypy passed. The full suite passed with 1496 tests, 3 skipped and 33 warnings.


### 2026-12-11T17:07:58+01:00 - review: Independent implementation review 10

<!-- agent-flow:structured-entry -->



#### Review

Reviewer 01a265d4-4a49-7f11-8327-a16519c3da62 returned ready for the active brief.

#### Findings

No findings or test gaps.

#### Scope Notes

All six configured canonical documents were reviewed. Brief, workbook and artifact validation passed.


### 2026-12-11T17:08:22+01:00 - activity: watch (689f2ca4b3db)

Started.

### 2026-12-11T17:08:38+01:00 - activity: watch (689f2ca4b3db)

Failed (WatchError); see command output.
