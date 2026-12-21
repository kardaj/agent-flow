---
id: 0052-make-tests-faster-and-more-faithful-with-shared-fixtures
sequence: 52
slug: make-tests-faster-and-more-faithful-with-shared-fixtures
status: done
created_at: 2026-12-20T11:04:56+01:00
started_at: 2026-12-20T11:22:20+01:00
finished_at: 2026-12-21T10:27:24+01:00
branch: refactoring-tests
project_flavor: python-lib
contact_surfaces:
  - public_api
---
# Change Brief

## Request

Bring the tests in this repository closer to the testing philosophy agent-flow recommends to others. Improve the fidelity of fakes, workflow coverage, reliability and runtime. Reduce redundant scenarios where possible. Keep these improvements together in one Change Brief.

## Desired Behavior

Maintainers can run a faster suite that catches failures across real workflow transitions. A test describes the starting conditions, what a caller does and what changed in the checkout and the outside world. Shared fixtures handle the mechanics and give every scenario isolated state.

Audit the whole suite and migrate the identified problem areas. Keep distinct failures independently diagnosable. Exercise shared decisions directly and spend installed CLI scenarios on behavior that depends on the command, storage, transport or interaction between them. Remove repeated expensive scenarios when the remaining tests can detect the same regressions.

Follow one publication through review feedback, merge and completion using the same local repositories and simulated hosting state. Contributors can reliably reproduce a failed launch, interruption, partial write or ambiguous remote outcome and check what survives and whether retry is safe.

## Critical Contact Surfaces

### public_api

When a maintainer runs `agent-flow agent review implementation --target <path>` against a change to this repository's tests, the reviewer applies the updated Review Checklist in docs/testing.md. A changed scenario that repeats costly setup without protecting a distinct failure, leaks test state or relies on an unrealistic fake can produce a finding explaining the risk and a smaller faithful check. A necessary storage or transport interaction remains valid. Findings use the existing report and can block readiness under the existing rules. The same guidance applies to PR reviews here. Command syntax, report format and other repositories' standards stay unchanged.

## Context

The bundled Python library testing standard and docs/testing.md favor small independent worlds, installed CLI workflows, shared controls for external failures and separate probes of checkout and external state. Tests currently combine real local Git, a Git executable embedded in WorkflowWorkspace, publication_gh.py and FakeGitHub. Catch-up and catalog tests import infrastructure from test_workspaces.py. Provider scenarios manipulate event files, pipes and timeouts directly.

Two local observations concern the test harness. Closing PR 42 with FakeGitHub changed both repositories when each had a PR 42. Two independent runs named Test and lint were visible on PR 25, while the fake collapsed same-name runs into a single success when given a failure followed by a success. These observations establish no production defect.

At 8a23e5c, pytest collected 2,059 cases. Two malformed-gate CLI cases took over three seconds together in a sample where 45 direct argument cases took a fraction of that time. The workspace interruption check has intermittently exceeded its four-second process wait under parallel load and passed in isolation. These observations motivate fresh measurements and do not establish a performance baseline or the cause of the timeout.

## Edge Cases

- Two repositories can both have PR 42. A retry of one check and independent push and PR checks with identical names have different identities. Aggregate history and latest details can differ, and details can be unavailable.
- A remote can accept a push or create a PR before the client sees an error. A branch can advance between review and publication. A second checkout can see new external state while its local evidence is stale.
- A provider can exit while descendants hold pipes open. A nonzero exit, an expired deadline and caller cancellation can have different cleanup effects even if the command fails in each case.
- A shared seed, working directory, environment, clock, mutable response or subprocess surviving teardown can contaminate another test. Parallel workers must remain independent.

## Behavioral Test Scenarios

- Start two isolated projects from the same Git seed. Change a file, stage it, commit and advance a local remote in one. Check the other project's files, refs, index and remote remain unchanged. Within one project let two clones diverge. Exercise catch-up and a rejected push through the installed command and inspect actual local and remote refs and preserved work.
- Publish eligible reviewed work in a disposable project. Simulate PR creation succeeding remotely with the reply lost. Retry and verify a single PR for the pushed head and no redundant push. Drive checks, feedback, merge and guarded completion from the resulting records without recreating the branch or PR between commands. Check recovery after local watch evidence is missing, including an edited comment that still needs disposition.
- Give two workspace members the same PR number. Merge only one, inspect both PRs and verify that the other member still prevents workspace completion. Deliver the second and verify completion once all required evidence is present.
- Give one head two independent same-name checks, one failed and one successful. Verify both are visible through the production adapter. Retry only the failed check and verify the other remains visible. Cover distinct aggregate and latest results, denied detail access and delayed visibility with controlled time.
- Wait for two real provider subprocesses to report readiness, then interrupt the CLI with work outstanding. Verify workers and descendants are gone, queued work did not launch, no usable approval survives and retry can succeed. Separately exercise a real deadline, malformed output, missing session ID, unavailable executable and nonzero exit through shared provider controls. Keep the scenarios for genuine process behavior distinct from replayed provider responses.
- Exercise failed writes and concurrent replacement during gate or completion updates. Check preserved bytes, absence of false success and safe retry. Reuse checks over short sequences for read-only preservation, repeated sync, relevant input changes, failed re-review and blocked publication or finish. Include stealth source cleanliness and independent checkout state.
- Preserve the existing installed CLI regression `test_workspace_review_validates_each_guide_and_allows_signoff` in both all-embedded and mixed workspaces. In the mixed case validate directly in the stealth API checkout. Check each member's guide and reference base, absence of the repository-scope error, a ready combined review and a fresh implementation gate.
- For gate evidence, cover malformed values and precise rejection reasons directly. Retain installed checks for diagnostics, partial migration and byte preservation in both storage modes, including storage-specific digest rules. For shared component guidance, distinguish linked from unrelated sources and preserve each source type and any real storage interaction. For failed workspace reviews, distinguish provider failures from the downstream enforcement of stale approval.

## Non-Goals

No product behavior changes, wholesale conversion to one fixture, general Git or filesystem emulator, live service dependency, scheduled mutation job, mandatory new testing framework or numerical test-count target. Keep the existing separate provider compatibility check. Report newly discovered product defects separately for a scope decision.

## Open Questions

None.

## Accepted Assumptions / Risks

The approved scope is a suite-wide audit with targeted migrations. Specialized fakes can remain when they protect a distinct contract. Total case count may grow as cheap checks and new regressions replace expensive repetitions. A speedup must be demonstrated without a fixed percentage. Machine load, cache warmth and scheduling can distort timings. Report inconclusive results and repeat comparable measurements before claiming improvement.

## High-Level Implementation Notes

- First characterize the current revision. Record suite areas, shared dependencies, setup and call durations, worker utilization or idle tails, expensive parameter combinations, known flakes and the behavior each candidate for removal protects. Record fake discrepancies against local Git, existing sanitized observations and production adapters before correcting them. No live access is needed.
- Move reused setup and probes out of test modules into composable support modules. Migrate cross-module fixture imports in workspace, catch-up, catalog, storage and review tests. Initialize only the requested dependencies. Use disposable real Git and bare local remotes for ordinary Git behavior. Benchmark immutable per-worker seeds with private writable copies. Narrow fake Git to useful faults or conditions too costly to create faithfully and document exceptions.
- The installed mixed-workspace regression described by 0046-fix-stealth-member-validation-in-workspace-reviews already landed in 2bdfe35. Keep the installed regression in `tests/test_workspaces.py` and its shared helpers in `tests/support_workspaces.py`. Migrate callers and helpers together. Completion of 0052 is independent of the status of 0046.
- Share repository, ref, PR, check and comment state across publication, watch and finish. Connect hosted refs to local remote state. Scope PR mutations to the repository and model check identity separately from display names. Keep specialized transports thin, including review-thread operations where applicable. Test adapters against independent fixtures and observations rather than copying workflow decisions into the fake.
- Centralize provider events, readiness, release, termination, command capture and fault injection. Move recurring file, Git transport, clock and provider controls out of scenarios. Keep real process and filesystem boundaries where consequential. Use explicit synchronization and bounded cleanup. A watchdog guards against hangs. Preserve actual product deadlines and investigate the existing cancellation timeout before changing any wait.
- Compare loadscope, load and worksteal on comparable workloads. Change scheduling only with repeatable evidence of benefit and preserved isolation. Keep routine CI offline with respect to the simulated systems. Follow repository verification and dependency rules.
- Update docs/testing.md and its Review Checklist with the scenario selection rule, fake fidelity, harness reuse, isolation and measurement guidance. Include a repeatable local recipe for targeted mutation checks in disposable copies. Establish a passing control, introduce one fault at a time, identify the intended failing assertion and discard the copy. Keep broken variants out of the committed suite.

## Acceptance Criteria

- The implementation workbook accounts for all test areas, records migrated and retained cases with reasons, and maps removed scenarios to surviving checks. Show fewer expensive end-to-end repetitions with counts of scenarios and corresponding work such as CLI launches or repository creation. Moving cases into loops does not qualify.
- Shared fixtures and focused contract tests exercise the scenarios above, including both reproduced GitHub discrepancies. Demonstrate the continuous delivery journey through installed commands. Repeat interruption and isolation cases alone and under parallel load without leaked state, missed cancellation or retries masking failures.
- Demonstrate a repeatable full-suite wall-time improvement. Record baseline and final revisions or working changes, commands, environment, worker count, scheduling, coverage settings, cache conditions, timings and outcomes. Compare repeated passing runs on the same host under similar load with the same verification scope. Report individual times and medians, explain differences in case counts and record failed runs separately. Investigate noisy or contradictory evidence. Keep coverage instrumentation and required checks enabled for the comparison.
- Demonstrate locally that the retained tests catch representative faults in approval invalidation, scope selection, persistence and provider failure handling. Record the mutation and the specific failing test for each, then verify the unchanged suite passes. No live agents, credentials or remote writes are required for these tests.
- The configured checklist distinguishes a redundant matrix row from a necessary interaction. Verify the guidance by inspection against one example of each. Repository verification passes and existing installed CLI, embedded and stealth coverage remains meaningful.

## Review Checklist

- Trace a remote write through the next command's read. Check that the test cannot repair incorrect state between actions or derive its expectation from the decision under test.
- Inspect one removed matrix dimension, one retained interaction and one injected failure. Check the surviving assertions would fail for the intended reason and the fake can represent the external condition.
- Compare timing evidence and test scope. Check for weaker assertions, silent skips, hidden retries, shared writable state and dependence on test order or machine speed.
