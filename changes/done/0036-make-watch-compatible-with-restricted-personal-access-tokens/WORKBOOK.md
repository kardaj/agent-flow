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
### 2026-11-13T12:16:07+01:00 - implementation: Aggregate watch implementation and live PAT boundary

<!-- agent-flow:structured-entry -->

Implemented exact-SHA GraphQL snapshots independently of optional latest-only named detail reads. Schema-2 summaries distinguish aggregate counts, missing details and no CI; persisted head/cursor records remain schema 1. Polling now resets its two-minute quiet period on observed aggregate state/count changes and rechecks aggregate snapshots before the head. Updated the agent feedback prompt and canonical watch documentation. Live read-only verification on a specific commit in a private repository succeeded through the new adapter: state SUCCESS, total 2, pending 0, failed 0; individual check-run access returned Resource not accessible by personal access token (HTTP 403), while one status row remained accessible and details_available was false. No credentials were read, overridden or persisted by agent-flow. Required formatting, lint and mypy passed; focused regression verification is running before the full suite.

#### What Changed

Added aggregate snapshots, optional latest-only detail retrieval, schema-2 reporting, settling changes, fakes, regressions and documentation described above.

#### Canonical And Brief Alignment

Follows brief 0036 and the updated external-review contract while preserving brief 0035 lifecycle and schema-1 local head/cursor state.

#### Tests And Verification

Initial formatter, lint and type checks passed. Live verification with the restricted token passed as recorded above; subsequent entries record complete regression and installed-CLI results.

#### Surprises And Struggles

The restricted token permits aggregate reads and commit statuses while denying individual check runs, so accessible status rows must survive that permission denial.

#### Workflow Learnings

Pass the intended repository explicitly for routed GraphQL authentication and distinguish optional-detail permission denial from other errors.

#### Follow-Ups

Complete the focused/full regression runs and independent review, recorded by later entries.


### 2026-11-13T12:32:53+01:00 - implementation: Verification and complete behavioral-scenario accounting

<!-- agent-flow:structured-entry -->

Required local verification completed in order on the implementation: dependency sync not applicable because no dependency metadata changed; uv run --active ruff format --check agent_flow tests passed (65 files); uv run --active ruff check agent_flow tests passed; uv run --active mypy agent_flow passed (38 files); uv run --active pytest tests passed (1418 passed, 3 skipped, 33 warnings, 853.17 seconds). Full log: /private/tmp/agent-flow-0036-implementation-tests.log. The earlier focused watch run passed 114 tests; the full run also included subsequent pagination and malformed-field cases.

Behavioral Test Scenario accounting (all numbered in brief order):
1. Restricted-token settled reports, absent named rows, zero exit and queued schema-2 summary: test_restricted_tokens_report_aggregate_results_and_queue_the_same_summary covers the production watch and real gh/git/codex subprocess boundary with an injected fake Clock; a direct installed-entry-point acceptance check with real settling time is running separately in a disposable project, with output /private/tmp/agent-flow-0036-installed-watch-check.log.
2. Unrestricted named details and mixed-access forks: test_finished_checks_report_the_head_pull_request_every_check_and_every_comment_kind and test_a_fork_preserves_per_repository_counts_and_mixed_detail_permissions passed.
3. PR/default-branch lifecycle and first-head clean/dirty/divergent cases: restricted-token parameter cases, default-branch tests, test_a_first_watch_waits_for_a_push_when_the_remote_head_lacks_the_local_work, branch-switch tests, feature-branch timeout and embedded/stealth prompt tests passed.
4. Mixed failed/pending, cancellation and terminal distinctions: test_a_failure_does_not_finish_while_other_aggregate_work_is_pending and all pending/terminal provider-state parameter cases passed.
5. Settled unsuccessful CI is checks_finished/exit zero, not watch_failed, with state advancement: restricted-token success/failure/cancelled cases and unrestricted default-branch/terminal-state tests passed; default-branch and restricted cases assert persisted head/schema.
6. Explicit aggregate fields/types and approved state classification: exact JSON assertions in first report/default-branch/restricted-token tests, all state parameter cases and zero-count cases passed.
7. Count/state changes, observed reruns, late final-collection checks and indistinguishable replacements: existing late-check/rerun tests updated for aggregate quiet windows and test_an_unobservable_replacement_does_not_restart_aggregate_settling passed.
8. Historical aggregate scope differing from latest-only rows: test_latest_details_can_be_complete_when_aggregate_counts_include_superseded_attempts passed; the successful latest row is available without count equality.
9. Superseding pushes and exact commit/repository routing: second-push, final-collection and final-GraphQL-read tests passed; restricted-token and mixed-fork tests assert explicit routed repositories, including an inherited wrong GH_REPO override.
10. Zero contexts/null rollup versus invalid/partial responses and provider failures: zero-count/null-rollup cases, all invalid aggregate conditions through installed CLI, required aggregate denial and existing authentication/rate-limit tests passed without state advancement on errors.
11. Optional permission downgrade versus genuine errors and collection races: optional-detail error parameter cases, malformed detail-field cases, required aggregate denial, late-check collection and historical-scope tests passed. Latest details pagination is separately covered with 101 distinct check rows.
12. Existing comments, merge/close, timeout, branch switches, fork lookup, head/cursor records and wake-up: existing scenario tests passed. Persisted records explicitly remain schema 1, next watches consume them, and restricted-token wake-up payloads match schema-2 stdout.
13. Installed prompt rendering in disposable embedded and stealth projects: test_implement_prompt_adds_external_feedback_after_the_completion_rule passed with assertions for schema-2 counts, latest-only rows, access limitations and no-CI distinctions.

Live provider verification is complete separately from fake regression coverage: the new GhGitHubAdapter queried the same commit in the private repository and returned total 2 / pending 0 / failed 0 / state SUCCESS, details_available false and one accessible commit-status row. The individual check-run endpoint returned its explicit PAT permission denial. No environment blocker remains.

#### What Changed

Completed the implementation and the scenario mapping above, including pagination and malformed-detail validation coverage.

#### Canonical And Brief Alignment

All thirteen Behavioral Test Scenarios are accounted for above against brief 0036; no behavior or scope decision was changed during implementation.

#### Tests And Verification

All required per-change steps passed as recorded above: formatting, lint, mypy and 1418 passed/3 skipped tests. Dependency sync was not required. Live exact-commit verification with the restricted token also passed; the direct installed-CLI check is finalized by the later acceptance entry.

#### Surprises And Struggles

Named detail scope may differ from provider aggregates; the implementation preserves latest-only rows without imposing count equality.

#### Workflow Learnings

Aggregate snapshots must be normalized for zero-count states and re-read after optional enrichment to retain observed-race protection.

#### Follow-Ups

The remaining direct installed-CLI acceptance and independent review are recorded by subsequent entries; no brief scope is deferred.


### 2026-11-13T12:33:52+01:00 - verification: Installed CLI supplemental check driver correction

The first supplemental installed-entry-point run failed before reaching GitHub because macOS TemporaryDirectory returned a /var alias while fake Git resolves its current directory to /private/var. This was a throwaway driver path mismatch, not a production failure. Re-ran the same check with Path(directory).resolve() and a test-prefixed Codex thread identity; no project source files changed. Corrected run log: /private/tmp/agent-flow-0036-installed-watch-check-2.log. Existing full-suite verification remains valid.


### 2026-11-13T12:35:40+01:00 - implementation: Installed-entry-point restricted-PAT acceptance passed

<!-- agent-flow:structured-entry -->

Behavioral Test Scenario 1 is now also covered directly by an executed installed agent-flow agent watch subprocess in a disposable canonical-path project, with fake Git/GitHub and the real production clock. The run settled in approximately 121 seconds, emitted exactly one schema-2 checks_finished report for the intended head, total 1/pending 0/failed 1/state FAILURE/details_available false, no invented named rows, and exit code zero. Captured report: /private/tmp/agent-flow-0036-installed-watch-check-2.log. The temporary project was deleted automatically. All brief scenarios are now covered by executed checks, including the full 1418-passing-test suite and live restricted-token adapter verification; no scope remains deferred.

#### What Changed

Completed direct installed-entry-point acceptance with restricted fake GitHub permissions and production settling time. No project source files changed during this supplemental verification.

#### Canonical And Brief Alignment

Directly satisfies Behavioral Test Scenario 1 in addition to the executed fake-Clock regression path. Completion and report semantics match brief 0036; settled failed CI exits zero with unavailable details explicit.

#### Tests And Verification

Installed CLI acceptance passed with exit zero and schema-2 checks_finished after approximately 121 seconds, as recorded above. Required full-suite verification remains 1418 passed/3 skipped, with formatting/lint/type checks and live verification using a restricted PAT passed.

#### Surprises And Struggles

The initial driver needed a canonical temporary path because macOS /var aliases differ from resolved /private/var fixture keys. Resolving the driver path fixed this without a production change.

#### Workflow Learnings

Use canonical temporary fixture roots when exercising installed subprocesses against the stateful Git fake.

#### Follow-Ups

Independent implementation review is running. No implementation requirement or verification remains deferred.


### 2026-11-13T12:42:56+01:00 - review: Implementation gate iteration 1 ready

<!-- agent-flow:structured-entry -->

Independent implementation reviewer 01a1d4b1-2281-7c10-9c29-33f2cb6c0f55 reported ready with no findings and no test gaps. Complete output: /private/tmp/agent-flow-0036-implementation-review-1.log. The reviewer inspected the final workspace against changes/current/CHANGE.md, all five configured canonical documents, executed verification evidence, and the latest validated workbook. No scope changes were requested.

#### Review

Iteration 1: reviewer 01a1d4b1-2281-7c10-9c29-33f2cb6c0f55, readiness ready. The final filesystem and verification evidence were reviewed; no production or test changes are required.

#### Findings

No findings. No test gaps. All thirteen Behavioral Test Scenarios have executed coverage, including the supplemental installed-CLI acceptance and live restricted-PAT check.

#### Scope Notes

No scope expansion. The active brief is the implementation contract; the separate queued brief-review record adds no requirements. Brief, workbook and artifact validation pass. The queued brief metadata changes came only from managed activation.


### 2026-11-13T15:14:38+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->

Watch report: checks_finished on main at 4db72b7481ea719e35b26dee5d4cce749d483d9b, pull_request null, Test and lint successful, no comments. GitHub run 43437688097 was verified completed/success for exactly that head via read-only gh API. The checkout is clean at that pushed commit. Separate installation observation: the background watch used the installed agent-flow package with SCHEMA_VERSION = 1; its direct_url.json points to commit 40e497949fe019714d76fdc7aaa0c8bb4199ccac. The reviewed repository implementation has SCHEMA_VERSION = 2. This explains the old payload and is not a source regression. Refreshing the installed tool is outside this brief implementation pass; no machine installation or source changes were made. With no PR, no comments and successful CI, the external feedback loop ends instead of watching again.

#### Review

External review 1: pushed head 4db72b7481ea719e35b26dee5d4cce749d483d9b. Test and lint passed; the GitHub Actions run is completed/success for this exact commit. There are no PR comments to disposition and no failing checks to fix.

#### Findings

No actionable source findings. The schema-1 watch payload is explained by the older installed tool revision, not by the reviewed schema-2 workspace implementation. The installed CLI needs refreshing before subsequent watches use the new behavior.

#### Scope Notes

The default branch has no PR and the successful report leaves nothing actionable in this implementation, so this watching cycle stops. Installation refresh is a separate operational action; no code, tests, installation state or Git state were changed during this triage.

