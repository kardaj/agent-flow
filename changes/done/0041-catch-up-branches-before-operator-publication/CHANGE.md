---
id: 0041-catch-up-branches-before-operator-publication
sequence: 41
slug: catch-up-branches-before-operator-publication
status: done
created_at: 2026-12-11T17:14:06+01:00
started_at: 2026-12-11T17:46:19+01:00
finished_at: 2026-12-12T07:48:56+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - observability
  - external_integrations
---
# Change Brief

## Request

Bring the local reconciliation workflow from brief 0040 to the human-facing commands. Add `agent-flow catch-up` and integrate it into `agent-flow commit-and-publish` for catalog-listed repositories.

## Desired Behavior

An operator can bring a clean branch up to date locally, or commit pending work and publish through one command. When reconciliation advances the branch, the operator gets a chance to inspect the exact result before anything further is pushed. A clean checkout with existing unpublished commits can go straight through the same publication path.

On every listed non-trunk branch, first reconcile its remote counterpart, then incorporate the open PR’s destination branch and repository. Use catalog trunk when lookup confirms there is no open PR. This rule also applies to protected release branches once the operator supplies `--force`. On catalog trunk itself, reconcile only its remote counterpart. Apply 0040’s fast-forward, merge, resolver, failure recovery and push-race behavior. Standalone catch-up always ends locally.

If either reconciliation step advances HEAD, hold all pending pushes for this invocation. Running the human publisher again after inspection authorizes publication. The retry fetches again and holds again if more work must be incorporated. During an active managed implementation, invalidate the implementation gate on every retained advance, including a fast-forward or a content-identical merge. Require repository checks and fresh independent review of the combined result against the active brief before the agent can push it. Human publication after inspection leaves the gate stale. An explicit agent target guides resolution while the active brief governs agent publication.

## Critical Contact Surfaces

- Public API. Operators run `agent-flow catch-up [--force]` or `agent-flow commit-and-publish [--force]` with the existing checkout and workspace selection. Catch-up requires a clean index and worktree. Publication preserves the staged selection, or stages eligible work when the index is empty. Remaining edits after a staged commit stop reconciliation and publication, with the work commit and remaining files preserved. On a clean listed branch the operator sees whether the existing head was pushed, already published, or held for review.
- External integrations. Operators rely on GitHub for feature-branch PR destination selection and on the configured Codex resolver from 0040 for divergent feature histories and base conflicts. Failed or ambiguous lookup stops reconciliation. The resolver applies its best judgment to competing intentions and explains its decision. An operational failure preserves completed local steps and identifies where to resume.
- Observability. The operator sees which repository, branch and commit advanced, which remote heads already contain the result, which heads remain local, and the next action. After partial workspace failure, report completed pushes, retained local progress, the failed member and the applicable review instructions.

## Context

The root commands are operator entry points. The existing single-checkout publisher stops on an empty diff, while the workspace publisher can already retry existing local commits. Brief 0040 introduced the agent reconciliation path, disposable merge worktrees and review holds. The catalog also distinguishes the operator’s legacy unlisted Git-configured push from a listed same-named branch push. See [workspace publication](../../../docs/workspaces.md).

## Edge Cases

- Listed repositories with `agent_commit = false` allow human operations. Trunk and protected branches require the operator’s existing `--force` protection override. Listed publication retains its remote and same-named branch checks, and pushes without rewriting remote history.

- In a workspace, preflight all writable members, including clean members with nothing to publish. Skip references. Finish the local phase across members before the first push. One retained advance holds pending pushes for all members. If a later push races after an earlier push succeeded, reconcile the competing head, report the earlier push and hold the remaining work for inspection.
- An absent remote feature branch is valid for first publication. A PR lookup error or inaccessible base cannot stand in for confirmed absence of a PR. On trunk, a remote fast-forward can require review even when the new local head is already published.
- Outside a workspace, preserve the existing unlisted `commit-and-publish` path when the catalog is missing or omits the repository, including existing empty-diff behavior and Git’s configured remote and refspecs. Explicit `catch-up` in that situation explains that it requires a catalog entry and stops before Git writes. A missing workspace member entry remains a workspace preflight failure.

## Behavioral Test Scenarios

- Run both installed root commands on a listed repository with agent commits disabled. Verify human access, protection refusal before writes, and the scope of `--force`. Exercise protected trunk with a remote advance, verify it is reconciled once and that the resulting hold identifies the head already on the remote.
- Exercise both commands on a protected non-trunk release branch whose remote counterpart and catalog trunk have advanced independently. With `--force` and no PR, verify both tips are incorporated in order and publication is held. With an open PR targeting a different branch, verify its destination supplies the second tip and trunk-only changes stay out.
- Exercise first publication, clean checkout with unpublished commits, and already-published head. Verify standalone catch-up never pushes. Partially stage a file alongside untracked work and verify the publisher keeps the staged commit local, identifies remaining paths, and explains when to retry.
- Select a stacked PR or fork destination, and catalog trunk when no PR exists and GitHub’s default differs. Verify exact merge parents. Exercise divergent remote feature history, a base conflict, lookup failure and resolver failure through the shared reconciliation path.
- Outside a brief, verify a retained advance holds the first push and a stable second invocation pushes the existing reviewed-by-the-operator head. Advance the remote again on retry, including a push race, and verify another reconciliation and hold.
- During implementation, verify a human catch-up invalidates the gate even for a content-identical merge. Verify the agent needs fresh review against the active brief, even with an explicit objective. Verify a human retry can publish after inspection and leaves the gate stale, including on protected branches with `--force`. Cover embedded and stealth gate storage.
- Exercise workspace preflight refusal, dirty state remaining after a staged commit, and catch-up in a clean member while a sibling is ready to publish. Verify reference members are skipped, all local phases precede pushes, and partial success or failure identifies the affected heads and resume steps.
- Run the root commands with a missing catalog and with an unlisted repository. Verify the explicit catch-up diagnostic and legacy publisher behavior, including a configured refspec and a clean checkout. Preserve existing operator and agent regression coverage.

## Non-Goals

Changes to standalone `agent-flow commit`, resolver policy, agent authorization rules and the legacy unlisted publication mode are outside this brief.

## Open Questions

None outstanding.

## Accepted Assumptions / Risks

The human’s second invocation is the acknowledgment of inspection. A later remote advance can require another round. Workspace publication can partially succeed when a remote changes after the local phase.

## High-Level Implementation Notes

Reuse 0040’s reconciliation, progress reporting and gate handling. Keep authorization at the command boundary so operator protection overrides cannot reach the agent entry points. Update root help, canonical publication documentation and any affected rendered workflow guidance. Exercise the installed commands in disposable repositories using the existing controlled GitHub and resolver fixtures.

## Acceptance Criteria

A human can catch up locally or publish eligible existing work in a listed checkout or workspace. Branch selection, retained local work, failure recovery and review holds follow 0040. A stable retry publishes only when the applicable authorization and review requirements are satisfied. Existing unlisted operator workflows keep their documented behavior.

## Review Checklist

Check the distinction between human inspection and managed independent review, enforcement across both publishers, trunk-only reconciliation, workspace partial outcomes, and compatibility for unlisted repositories and protected branches.
