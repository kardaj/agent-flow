---
id: 0049-adaptive-development-status
sequence: 49
slug: adaptive-development-status
status: todo
created_at: 2026-12-17T22:25:34+01:00
started_at:
finished_at:
branch:
project_flavor: python-lib
contact_surfaces:
  - public_api
  - observability
  - external_integrations
---
# Change Brief

## Request

Let me run status in any project and see how much has changed, which repositories are ready, what is happening now and what still blocks the change.

## Desired Behavior

Give operators one fast, offline view of development progress. In a standalone embedded or stealth project, show the repository directly. In a workspace, show a compact table of changed and reference repositories with totals for changed members. Keep the active change, brief and implementation gates, current review round and outstanding blockers easy to find in either view.

For each repository show the checked-out branch, comparison base, files changed, lines added and removed, and a separate indication of uncommitted work. Measure the net change since the branch diverged from its local base, including committed, staged, unstaged and nonignored untracked work. Show local commit and publication information from available refs. Identify last-known PR and CI observations as cached and indicate their age or observation time when known.

Show the latest independent assessment for each changed member, even one with a clean diff. Distinguish pending, reviewing, ready, needs work, blocked and stale. Identify reference members separately. Show required documentation and workspace coordination progress alongside the overall verdict. A standalone review has no coordination step. Keep a ready assessment distinct from a fresh recorded gate and from delivery or CI success.

Count one round per started implementation review attempt for the active managed change. Parallel assignments, the coordinator and internal retries belong to that same round. Retain participation, outcomes and available findings across rounds, including interrupted attempts. Show observable current activity, elapsed time and pending assignments. Associate blockers with their source and repository when known. Distinguish historical findings from current blockers.

## Critical Contact Surfaces

- `public_api` — Operators run `agent-flow status` with existing project selection, including from a member or with `--workspace <id>`. Add `--verbose` for file statistics, round history and detailed findings, and `--watch` to refresh the selected view until interrupted. Allow both together. Preserve `--explain` resolution information and existing selection errors. An unavailable metric is identified in the output without discarding other usable results.
- `public_api` — If project or workspace resolution fails fatally, `agent-flow agent status` exits nonzero, writes a diagnostic to stderr and leaves stdout empty. Once the scope resolves, an unavailable metric still permits a successful exit with one JSON object on stdout identifying unavailable values and retaining usable results. Preserve existing fields, types and meanings. Add the same summary and detail data with explicit availability, freshness and scope so consumers need no terminal parsing. Keep diagnostics off stdout. Document the additive fields and unavailable values.
- `observability` — Operators can distinguish a slow assignment from queued work, locate a blocker and see which results apply to the current snapshot. Label unknown, stale and incomplete evidence with its reason where available. Never infer a clean review, zero changes or successful delivery from absent data.
- `external_integrations` — Operators see cached GitHub PR and CI observations for the relevant repository and revision. Delayed or failed updates leave the last known observation labeled with its age or observation time when available. Missing observations appear as unknown. Status never waits for GitHub.

## Context

The current operator view prints project, brief count, current ID and two gates. Agent JSON includes workspace membership. [Coordinated review](../../docs/workspaces.md#coordinated-implementation-review) assesses changed members and conditionally documentation before coordination. [Standalone reviews](../../docs/contact-surfaces.md) can run an independent documentation pass alongside implementation. The [completion receipt](../../docs/gate-records.md) binds evidence to an attempt and snapshot, but does not supply a round history. Some reviewer findings are available only in narrative reports.

## Edge Cases

- Use each repository's locally available catalog trunk or local remote default for uncatalogued projects. Name the comparison used. If a reliable branch comparison is impossible, distinguish working-tree information from unavailable branch totals. Never silently substitute HEAD for a missing trunk. Exclude upstream-only changes. Count each changed file once across index and working tree. Binary changes contribute files without invented line counts. Mark partial totals. Respect existing workflow-path exclusions, including member-specific treatment of `changes/`.
- Without an active managed change, still report available Git and delivery facts. Keep ad hoc reviews, earlier executions and different targets out of the active round count. Older records without history remain usable. Do not invent rounds from workbook headings.
- Bind results to the reviewed inputs and use existing freshness rules. Mark an assessment stale when those inputs change, including relevant source, HEAD, reference member or target changes. Keep earlier results identifiable in history. A late result from an earlier attempt cannot replace the current one.
- For started work without a completion event, report reviewing only while the original owning process is confirmed alive. Report interrupted as soon as its exit is confirmed, including when a different process has reused its ID. Report unknown when liveness or identity cannot be established. Elapsed time alone never changes these states. Keep process activity separate from assessment freshness.
- Report available facts during partial failures. A failed provider, missing result or malformed history cannot confer readiness. Retain existing hard failures for invalid workspace or project resolution. Distinguish an old PR or CI observation for another head from evidence for the current one.
- Refresh only local observations in watch mode. Stopping status leaves reviews and publication running. Status never fetches, contacts hosted services, launches providers, writes workflow state or changes approval. Keep the compact view independent of full transcript scans.

## Behavioral Test Scenarios

1. Run installed operator and agent commands in disposable embedded and stealth repositories, then from a workspace root, a member and an explicit workspace selector. Compare equivalent facts, existing JSON keys and `--explain` information. Select a member explicitly as a standalone project and verify scope isolation.
   - Invoke `agent-flow agent status` with an invalid project configuration and separately with an unknown workspace ID. For each fatal resolution failure assert nonzero exit, a diagnostic on stderr and empty stdout. In a valid workspace with one missing base ref, assert exit zero and exactly one parseable JSON object on stdout identifying the unavailable comparison and retaining the other members' metrics.
2. Use distinct member trunks and a base that advanced after branching. Combine a local commit, staged and unstaged edits to the same file, a deletion, untracked text, ignored files and a binary file. Assert exact net file and text totals, dirty indication, verbose paths and workflow exclusions. Give a reference member a nonzero diff. Verify human and JSON workspace totals both sum only changed members and exclude the reference. Remove a base ref and check partial results.
3. Control a standalone review with and without a documentation pass. Observe one round during parallel work. Complete it with a named blocker, correct the source and verify stale evidence. After a second round confirms resolution, check that the finding remains attached to round one in history and disappears from current blockers in human and JSON views. Compare the ready verdict before and after gate recording.
4. Pause workspace assignments at different stages. Verify pending, running and completed members, elapsed time, documentation and coordinator states. A local ready verdict alongside a sibling blocker cannot approve the workspace. Exercise a clean changed member, reference edit, timeout, interruption and late completion. Verify no double counting or false readiness.
5. Exercise a fresh project, legacy receipt, ad hoc target during managed work, resumed execution, different active change and corrupt progress data. Confirm separation of histories, explicit unknowns and unchanged authoritative records.
6. Observe a published head and cached PR and CI outcomes, then advance locally and disconnect the remote. Verify branch, commit and cached-state distinctions. With controlled time, exercise multiple watch refreshes including verbose detail and interruption. Assert no remote calls, provider launches by status, new source files, gate changes or cancellation of the observed operation.
7. Simulate a long-running review with no completion event. Advance the clock while its owner stays alive and verify reviewing. Make identity checks unavailable and verify unknown. Simulate abrupt exit, restart status and verify interrupted immediately, including after process ID reuse. Start a new attempt and check that the interrupted round remains in history. Change the reviewed inputs after a completed assessment and verify stale. Check both human and JSON observations using deterministic process and clock fakes.

## Non-Goals

No changes to review scheduling, provider selection, gate semantics, publication, conflict resolution or hosted CI monitoring. No new readiness gate, live network refresh or inference of private agent activity.

## Open Questions

None.

## Accepted Assumptions / Risks

Offline delivery evidence can lag the remote. Existing installations may have no historical observations. A narrative finding can be shown with its source without promising an exact count or inferring that it was resolved. File statistics and gate freshness answer different questions.

## High-Level Implementation Notes

Build both presentations from common status data. Reuse scoped Git and resolved workflow paths. Capture progress at existing review and delivery boundaries, including failures, with stable attempt identity. Store embedded current-work evidence under `changes/current/`. For stealth and workspace executions use machine-local verification storage outside source checkouts. Keep operational evidence out of reviewed inputs and portable briefs. Keep readers safe during concurrent updates. Store only the reporting evidence needed, excluding credentials and raw provider transcripts.

Use the installed CLI, controlled Git projects, existing stateful provider and hosted-service fakes, and deterministic clocks for timing boundaries. Update operator and agent help, affected prompt guidance and documentation for workspace and standalone use, including how to interpret a base, round, cached result and readiness.

## Acceptance Criteria

- The compact view identifies scope, net changes, review progress, blockers and delivery evidence without verbose output. Verbose and watch options work independently and together.
- Human and machine reports agree in standalone and workspace contexts. Automation retains the existing JSON contract.
- Review history survives separate invocations and scopes each result to the correct change and attempt. Status reads remain offline and leave workflow state and gate freshness unchanged.

## Review Checklist

- Compare a single-repository run and a multi-member run across the same stages. Check missing evidence, changing snapshots, concurrent writes and interrupted assignments.
- Verify diff arithmetic, reference handling, historical isolation, cache provenance, CLI compatibility and absence of status side effects in both storage modes.
