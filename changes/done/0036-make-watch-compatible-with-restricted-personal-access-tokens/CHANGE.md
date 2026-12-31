---
id: 0036-make-watch-compatible-with-restricted-personal-access-tokens
sequence: 36
slug: make-watch-compatible-with-restricted-personal-access-tokens
status: done
created_at: 2026-11-13T11:13:38+01:00
started_at: 2026-11-13T12:06:46+01:00
finished_at: 2026-12-01T08:41:34+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - observability
  - external_integrations
---
# Change Brief

## Request

Make `agent-flow agent watch` usable with personal access tokens that cannot read individual check runs. Use the aggregate-query approach in the existing dotfiles helper as a reference. This is a separate change from completed brief 0035, whose default-branch and first-head behavior must be preserved.

## Desired Behavior

The external review watch reports when a pushed commit's checks have settled even when its GitHub credential cannot list individual check runs. Agents receive authoritative aggregate results and an explicit indication of whether individual check details are available, so restricted access cannot be mistaken for no CI or passing CI.

Use aggregate check and commit-status counts for completion on every supported repository. Individual check names, conclusions and URLs remain optional enrichment when permissions allow. The caller still runs `agent-flow agent watch` without options, using the installed authenticated `gh`; no organization-specific command, token handling, configuration or dotfiles dependency is introduced.

A `checks_finished` report requires no pending checks and two quiet minutes without an observed aggregate count or state change, as well as the existing minimum settling period after finding the head and any PR. Failed or cancelled checks do not end the wait while other checks remain pending. Re-read the aggregate snapshot before reporting and the branch head last; an observed changed snapshot or superseding push prevents reporting the earlier snapshot. Aggregate-only observation cannot identify reruns or replacements that happen entirely between reads and leave the same counts and states.

Preserve the existing one-minute polling, six-hour timeout, branch/PR selection, first-head rule, default-branch support, comment delivery, state storage, exit behavior and agent wake-up. Feature branches still require a PR. A default branch without a PR still produces `pull_request: null` and follows the existing feedback-loop ending rule. Confirmed zero checks still produces `checks_finished` after settling, explicitly meaning no CI ran.

## Critical Contact Surfaces

### public_api

CLI users and agents run the same optionless command and receive exactly one JSON summary. Introduce summary schema version 2 because completion and the interpretation of missing individual rows change. Preserve existing top-level fields and detailed `checks` row fields. Add the following response field:

- `check_summary`: array of per-repository objects on `checks_finished`; `null` on every other outcome. Each object contains:
  - `repository`: string, GitHub `owner/name` identifying the repository whose aggregate was read.
  - `state`: string or `null`, preserving the provider's combined rollup state independently of the counts. Recognized strings are `SUCCESS`, `FAILURE`, `ERROR`, `PENDING` and `EXPECTED`. It is `null` only for a missing rollup on a successfully resolved commit.
  - `total`: nonnegative integer, the total number of check runs and commit-status contexts in this repository's rollup.
  - `pending`: nonnegative integer, the sum of check-run and commit-status counts classified as pending below.
  - `failed`: nonnegative integer, the sum of check-run and commit-status counts classified as unsuccessful terminal results below, including cancellation.
  - `check_runs`: object mapping recognized uppercase check-run state names to nonnegative integer counts; absent states mean zero.
  - `commit_statuses`: object mapping recognized uppercase commit-status state names to nonnegative integer counts; absent states mean zero.
  - `details_available`: boolean; true when this repository's complete latest-only detail set was retrieved successfully, false when a positively identified optional-detail permission denial prevents complete latest-only details. This does not assert that detail-row counts equal aggregate counts.
  - `url`: string, the GitHub checks page URL for this repository and the reported head.

The count classifications follow the dotfiles helper:

| Source | Counts toward `pending` | Counts toward `failed` | Other terminal states |
| --- | --- | --- | --- |
| Check runs | `QUEUED`, `PENDING`, `IN_PROGRESS`, `WAITING` | `FAILURE`, `CANCELLED`, `TIMED_OUT`, `ACTION_REQUIRED`, `STALE`, `STARTUP_FAILURE` | `SUCCESS`, `NEUTRAL`, `SKIPPED`, `COMPLETED` |
| Commit statuses | `PENDING`, `EXPECTED` | `FAILURE`, `ERROR` | `SUCCESS` |

Unknown provider states and inconsistent totals are errors, not additional terminal states. `total` equals the sum of all counts in both source maps. A missing rollup on a successfully resolved commit has empty maps and zero total/pending/failed counts. The combined `state` is reported separately, so consumers must not infer success solely from `failed == 0`; `checks_finished` means settling completed, not that CI passed.

`checks` contains only actually retrieved individual rows, retains the existing latest-run/latest-status behavior, and may be partial across repositories. A rerun replaces its earlier named row; historical attempts are not added to make details match aggregate totals. Aggregate counts preserve the provider's scope and may include superseded attempts absent from the latest-only rows. Such a scope difference is valid, leaves `details_available: true` when latest-only retrieval succeeded, and must not cause a retry, a watch failure or an indefinite wait merely to reconcile counts. Aggregates govern completion; latest-only rows support named-result triage. An empty `checks` list alone no longer means no CI ran. No synthetic named checks are created from counts. Consumers must inspect schema version, aggregates and detail availability. The machine-local previous-report format and comment cursors retain their existing compatibility; no prior-state migration or reset is required.

An outcome still exits zero even when checks failed; unavailable optional details alone does not fail the watch. Required-data failures continue to emit the versioned `watch_failed` error and exit nonzero. The error envelope follows the new summary schema version; its existing code and other fields are preserved.

### observability

The operator reading stderr sees the repository/head, aggregate known and pending counts, and an explicit explanation when named details are unavailable. Stdout and the Codex wake-up carry the same schema-2 summary, including failed counts and detail availability. Permission loss must remain distinguishable from zero checks and from a required-data error; credential values are never printed.

### external_integrations

An agent using a restricted GitHub credential receives check completion and aggregate failures without needing individual check-run access. Its credential must still read the watched repository, exact commit's aggregate results, and the existing branch, PR and comment sources needed for that watch. Repository access denial, authentication failure, rate limiting, malformed/partial aggregate responses and required-data unavailability remain visible watch failures. Only a positively identified permission denial for optional individual details permits an aggregate-only report. No blanket suppression of GitHub errors is permitted.

## Context

`GhGitHubAdapter.checks` currently requires REST `/commits/{sha}/check-runs` and combined commit statuses. `Watch._new_head` uses individual identities to notice late checks/reruns and waits for every returned row to finish. The existing report and implementation prompt interpret an empty `checks` list as no CI, so replacing the denied response with an empty list would violate that contract.

The dotfiles helper queries GraphQL `statusCheckRollup` state and context counts without requesting individual context nodes. It validates totals and states and waits for pending work even when failures already exist. It is specific to one organization and pull requests and treats zero checks as pending indefinitely; those constraints do not fit agent-flow's existing contract. GitHub exposes the rollup on `Commit`, allowing a query for an exact SHA without a PR: https://docs.github.com/en/graphql/reference/commits#object-statuscheckrollup.

Brief 0035 is now reflected in `docs/external-review.md`: the default branch can report without a PR, and a first watch adopts the existing remote head only if it already holds clean local work. This brief builds on that behavior.

## Edge Cases

- A failed check alongside queued, waiting or running work remains pending until all work finishes. Provider states meaning expected/pending work are not terminal. Terminal unsuccessful, neutral and skipped outcomes retain their distinct aggregate states; no unknown state silently counts as success or completion.
- Null rollup after the exact commit was successfully resolved, with no provider errors, represents zero checks. A missing/inaccessible commit, GraphQL errors or invalid/inconsistent counts do not represent zero checks.
- A state/count change restarts the quiet window even if the total is unchanged. A newly pending rerun delays reporting. A replacement or complete rerun with indistinguishable snapshots cannot be detected and is an accepted limitation.
- A push or a snapshot change during report collection defers completion; settling starts again for the new head or observed aggregate change. Comment cursors retain at-least-once delivery.
- For fork PRs, inspect the branch repository and PR repository as today. Keep aggregates and detail availability attributed to each repository; do not present a sum across repositories as a deduplicated global count. Either repository's pending work prevents completion. An error reading one required aggregate is not hidden by success in the other.
- Named detail access may be available in one repository and denied in another. Retain available latest-only rows and mark the other repository's details unavailable. Pagination must complete for a latest-only set to be available. Broader aggregate counts are not evidence that latest-only pagination is incomplete. Preserve final aggregate/head rechecks during detail collection without requiring the two sources to have matching row counts or state distributions.
- Comments, merge/close outcomes and timeout still work with restricted check-detail access. Their reports have `check_summary: null` and do not claim that checks were evaluated.
- Prior schema-1 local watch records remain usable for head/cursor tracking. New report consumers must recognize schema 2; changing the report must not change the previous-report storage contract.

## Behavioral Test Scenarios

- An installed-CLI watch using a fake restricted credential whose individual check reads are permission-denied reports settled aggregate results, explicit unavailable details, no invented check rows and exit zero; prove completion does not depend on the denied operation.
- A credential with individual access gets aggregate-driven completion plus the existing named detail rows. A mixed-access fork gets per-repository availability and only genuinely retrieved rows.
- Exercise both a feature branch with a PR and a default branch without one; preserve the first-head clean/dirty/divergent cases, feature-branch PR wait and the feedback-loop ending rule.
- Mixed failure and pending states wait for the remaining work; cancellation is visible as unsuccessful; neutral/skipped outcomes remain distinguishable. Expected, queued and waiting work cannot cause early completion.
- A settled aggregate containing failed or cancelled checks and no pending work produces schema-2 `checks_finished`, preserves the unsuccessful counts and provider state, exits zero and advances the previous-report head/cursor. Exercise this with and without permission to retrieve named details; a failed CI result must not become a `watch_failed` command error.
- Verify each approved pending/failed/other-terminal classification and the explicit aggregate member names and types. The source maps retain distinct provider states, absent states count as zero, and a confirmed empty aggregate cannot be confused with unavailable details.
- A count increase, a state change without a count change, an observed rerun and a late check during final collection each delay completion. A replacement whose aggregate snapshots are identical is treated according to the documented observation limit, without claiming identity detection.
- A rerun has a superseded failed attempt and a successful latest attempt. The provider's settled aggregate includes both attempts while latest-only details contain only the successful replacement. After aggregate settling, the watch reports `checks_finished` with exit zero, preserves the broader counts, returns only the latest named row with `details_available: true`, and advances the previous-report state without waiting for count equality. This scenario models a possible provider scope difference; it does not assume that every GitHub rollup includes historical attempts.
- A second push during polling or final collection produces results only for the newest head. Check that queries/results are bound to the exact SHA and the intended repository route.
- Zero contexts and a null rollup on a resolved commit both yield the explicit no-CI result after settling. Missing commit/repository, GraphQL errors with partial data, invalid totals, invalid states, authentication errors, rate limits and required permission denials yield `watch_failed`, no successful report and no previous-report advancement.
- Genuine optional-detail permission denial degrades explicitly; authentication, throttling, transport, malformed-detail responses and unrelated errors are not disguised as missing permission. An aggregate change observed during detail collection is refreshed before reporting, while a stable difference caused by latest-only detail scope is accepted.
- Preserve PR comments, merge/close, timeout, branch switches, fork lookup, persistent cursor/head tracking and Codex wake-up, including loading schema-1 prior records. Verify schema-2 aggregates and detail availability in stdout and the queued wake-up.
- Render the implementation prompt through the installed CLI in throwaway embedded and stealth projects. It uses aggregate counts to distinguish no CI from unavailable details and failures, directs triage of retrieved detail rows, and never treats missing detail as evidence that nothing is actionable.

## Non-Goals

- Implementing changes during clarification, changing the dotfiles helper or adding it as a runtime dependency.
- Supporting other hosts, adding CLI switches, settings or token management, requiring broader token permissions, or changing the installed `gh` authentication route.
- Replacing unavailable names with invented checks, fetching logs/annotations through newly privileged APIs, or guaranteeing visibility of events that leave no observable aggregate change between polls.
- Changing default-branch/PR lifecycle decisions, first-head selection, comment semantics, storage locations, poll interval, overall timeout or wake-up mechanism.

## Open Questions

None after the three clarification rounds. Live verification of the exact-commit aggregate query with the restricted PAT remains implementation evidence to obtain, not an assumed successful test.

## Accepted Assumptions / Risks

- The user approved all four recommendations on 2026-11-13: aggregate-based completion everywhere with optional details; a versioned report change exposing counts and detail availability; two quiet minutes based on observed aggregate count/state changes with the rerun observation limit; and preservation of settled zero-check behavior and the existing PR/default-branch lifecycle.
- In the second round on 2026-11-13, the user approved the explicit aggregate fields/types and the dotfiles helper's pending/failed/other-terminal classifications, including cancellation as unsuccessful and command exit zero for settled failed checks.
- In the third round on 2026-11-13, the user approved preserving latest-only named details even when aggregate counts have a broader scope. Successful complete latest-only retrieval makes details available without count equality; aggregates remain authoritative for waiting.
- Restricted PAT support is permission-specific, not a claim that every PAT can access every required resource. The implementation must verify the actual restricted-token exact-commit query before claiming live compatibility.
- The earlier read-only investigation could not verify live access because the `gh` credential wrapper failed with `Keychain secret could not be stored`. Do not substitute fake coverage for live verification, bypass credential routing, or persist credentials to work around that failure.
- Version 2 deliberately requires report consumers to account for unavailable individual details. Count-only failures may require an agent/operator to obtain accessible evidence before diagnosing a specific defect; unavailable details are not a successful triage.

## High-Level Implementation Notes

- Introduce a small aggregate snapshot abstraction at the existing GitHub boundary, separate from optional detailed check rows. Use an exact-SHA `Commit.statusCheckRollup` query through installed `gh api graphql`, requesting counts/state without individual check nodes. Set repository context explicitly for routed authentication, as the dotfiles helper does with `GH_REPO`; do not override `GH_TOKEN`/`GITHUB_TOKEN` or read credentials directly.
- Keep per-repository snapshots separate through polling, validation and reporting. Validate commit identity, GraphQL errors, recognized states, nonnegative integer counts and agreement between totals and state counts before using a snapshot.
- Replace identity-based completion bookkeeping with aggregate snapshot comparison for the approved completion rule. Keep the current latest-only filtering for named details; do not add historical attempts or require aggregate/detail count equality. Optional enrichment never becomes the sole completion signal; positively identified detail permission denials must not disable other required reads. Preserve final snapshot/head rechecks.
- Update `docs/external-review.md`, related watch descriptions in `docs/contact-surfaces.md` and [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md), and `agent_flow/assets/templates/partials/implementation-workflow.md.j2` together. State schema compatibility, no-CI versus unavailable details, and the observation limit. Keep existing lifecycle instructions intact.
- Extend the compact stateful fake `gh` boundary with aggregate reads and repository-specific detail permission conditions, then exercise real query construction, parsing, validation and rendered prompts through the installed CLI. Use fake time for settling; do not contact hosted services in regression tests.

## Acceptance Criteria

- A restricted credential that can read required resources completes both PR and default-branch watches without individual check-run permission; an unrestricted credential retains optional named details.
- All completion decisions use valid exact-head aggregate snapshots, respect pending work and two observed quiet minutes, and reject observed late changes or superseded heads before reporting.
- Schema-2 output explicitly distinguishes zero checks, aggregate failures and unavailable/partial details, preserves existing detailed row fields, and agrees with the agent wake-up. Existing local head/cursor records remain readable.
- Only positively identified optional-detail permission denials degrade; required-data and other provider failures remain nonzero `watch_failed` errors without successful state advancement.
- Existing lifecycle, comments, timeout and storage behavior remain intact. Documentation and installed prompts describe the new report and its limitations without misclassifying missing detail as no CI or success.
- Run the repository's required per-change checks in order, stopping at the first failure; obtain and record focused live verification with the restricted token separately from fake-based regression coverage, or explicitly report an environment blocker without claiming live verification.

## Review Checklist

- No code path requires individual check-run access merely to wait for aggregate completion, and no organization-specific dependency or token override was introduced.
- A nonempty aggregate with no named rows cannot be reported or triaged as no CI, and an aggregate failure is not hidden by missing detail.
- The final report corresponds to one validated current head; fork results and unavailable details remain attributed to their repositories.
- Unknown states, inconsistent counts and partial/error responses fail visibly. Missing rollup is treated as no checks only after successful commit resolution.
- The documented settling rule matches observable aggregate behavior rather than promising individual run-identity detection.
- Schema-1 stored watch records, PR/default-branch lifecycle and embedded/stealth prompt behavior are covered, with no unrelated implementation in this brief.
