---
id: 0040-catch-up-branches-before-agent-publication
sequence: 40
slug: catch-up-branches-before-agent-publication
status: done
created_at: 2026-12-11T11:38:34+01:00
started_at: 2026-12-11T13:47:55+01:00
finished_at: 2026-12-11T17:46:17+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Add `agent-flow agent catch-up` for local reconciliation and make `agent-flow agent commit-and-publish` use it after committing pending work and before pushing. Use the existing catalog permission and branch restrictions for both commands.

## Desired Behavior

Bring the current branch up to date while preserving work from both sides. Reconcile the remote feature branch first, then incorporate the open pull request's destination into the resulting head. When the branch has no open pull request, use the repository's catalog trunk. An ambiguous or failed lookup stops the operation.

Fast-forward a feature branch that is simply behind its remote. When the two feature histories diverge, use Codex with `gpt-6.2-sol` at medium effort to reconcile both sides, including cleanly merging histories. For the integration base, skip an ancestor already incorporated, otherwise create a local two-parent merge commit and invoke the resolver for conflicts. Agent-flow owns Git writes. When intentions conflict, the resolver uses the brief when available, documented contracts, tests and both branch histories to choose and apply its best judgment. Even when the evidence is inconclusive, it completes the local resolution autonomously, preserves compatible work from both sides and explains the choice and its tradeoff for review.

Standalone catch-up requires a clean index and worktree and ends locally. Publication commits pending changes when present and can publish existing local commits from a clean checkout. If catch-up changes the local head, withhold publication for this invocation. In an implementation workflow, invalidate the applicable gate even for a content-identical merge and require checks and fresh independent review of the combined result. Outside a brief, identify what was incorporated and ask the caller to check the updated code and invoke publication again. A retry fetches again. If another writer advances the remote between fetch and push, reconcile that advance under the same review rule.

## Critical Contact Surfaces

- Public API. An agent calls `agent catch-up` for local work or `agent commit-and-publish` to publish, using existing storage and workspace selection and the same optional review target. Output distinguishes an up-to-date branch, a local change requiring review, a successful push, an already-published head and a failed operation. A review hold explicitly says which commits remain local and how to resume.
- Configuration. Catalog authors grant both operations with the existing default-enabled `agent_commit` setting on listed repositories. Disabling it blocks both before Git writes. Existing catalog validation, branch protection, remote identity checks and absence of an agent force override apply.
- External integrations. The publishing agent relies on GitHub to identify the open PR for the exact head repository and branch, including the destination repository for fork PRs. It relies on Codex to reconcile divergent feature histories and resolve merge conflicts. On success the caller sees which branches were incorporated locally and which head needs review. While GitHub or Codex is delayed, the caller waits and publication stays on hold. If GitHub cannot establish the base, the caller receives the lookup error and keeps all completed local work. If Codex is unavailable or its run fails to produce a usable resolution, the caller sees the affected member and failed step, with the checkout restored to the last completed local step.
- Observability. The caller and activity-log reader can identify the member, selected refs, local progress, withheld or completed pushes, failure reason and next action, including after a partially successful workspace run.

## Context

The agent publisher already supports publishing existing local commits. Its catalog preflight restricts writable branches and destinations. Implementation review can bind a managed brief or an explicit ad hoc objective. A single-repository embedded gate fingerprints files, so identical file contents can survive a history change. Workspace implementations share one gate.

## Edge Cases

- When the caller has staged changes, publication commits exactly the staged contents. If unstaged edits or non-ignored untracked files remain after the commit, keep the commit local and stop before catch-up or push. Tell the caller which work remains and to retry once the checkout is clean. In a workspace this holds publication for every member.
- Both commands preflight and check every writable workspace member, including clean members with nothing to publish. Skip reference members. Complete the local phase across the workspace before the first push. Any retained catch-up holds all pending pushes for one shared review. Report any pushes already completed if a later racing push fails.

- An absent remote feature branch is normal for first publication. Fetch the integration base using the verified repository identity and evaluate whether it is already included before creating the remote feature branch.
- If an operational failure prevents completing the merge, restore the checkout to the last completed local step. Retain the initial work commit and any completed first reconciliation. Report the affected paths, failed step and cause. A retained catch-up still requires review.
- A push rejection due to a competing writer triggers fresh reconciliation. Authentication, authorization, transport and branch-rule failures are reported with completed work preserved. Never force-push.

## Behavioral Test Scenarios

- Give divergent feature histories compatible textual edits that prescribe opposite behavior for the same input. With inconclusive evidence, verify the resolver chooses and applies a coherent outcome without waiting for input, preserves independent changes on both sides, and reports its rationale. Verify the two-parent commit stays local for review.
- Simulate a GitHub outage during PR lookup after the work commit succeeds. Verify the caller receives the lookup error, keeps the completed commit and neither merges trunk nor pushes.
- Partially stage a tracked file and leave a new file untracked. Run `agent commit-and-publish` and verify the local commit contains only the staged hunk, the unstaged edit and untracked file remain intact, and no fetch, merge or push occurred. Verify the output identifies the remaining work and explains when to retry.
- Run both commands against an unlisted repository, a repository with agent commits disabled, trunk, another protected branch and a mismatched remote. Verify each refusal occurs before Git writes. Repeat with an eligible first workspace member and an ineligible later member. Assert neither member was staged, committed, fetched, merged or pushed.
- Give a clean writable member remote changes while another member is ready to push. Verify both commands inspect both members, skip references and hold all pending pushes when the clean member catches up. For a successful workspace publication, verify every writable member finishes its local phase before the first push.

- Exercise a stacked PR targeting a nontrunk branch, a fork PR, confirmed absence of a PR, an ambiguous PR and an inaccessible base. Assert exact fetched parents and failure before any incorrect merge or push.
- Cover first publication, existing unpublished commits with a clean tree, and an already-published head. Verify standalone catch-up never pushes, and blocks dirty state without absorbing or discarding it.
- Exercise feature fast-forward, feature divergence with and without textual conflicts, a base-only conflict, and a feature reconciliation that already includes the base. Verify resolver selection, preservation of independent work from both sides, merge parents and invocation counts.
- Fail the second reconciliation after the first succeeds. Verify rollback of only the incomplete step, clear diagnostics, retained progress and repeatable recovery.
- Verify a content-identical merge and a fast-forward both require review. In managed work, an immediate rerun cannot push until checks and independent review renew the gate. Outside a brief, assert the hold message and successful explicit retry with a stable base. Advance the remote again on retry and exercise a push race.

## Non-Goals

Operator commands, force overrides, rebasing, opening or merging PRs on GitHub, and changes to the brief-review gate are outside this change.

## Open Questions

None outstanding.

## Accepted Assumptions / Risks

The resolver’s best judgment can be wrong when the evidence supports mutually exclusive behaviors. The caller can inspect its stated choice and both parents during post-merge review. Earlier completed local work is the recovery point if the current resolution fails.

## High-Level Implementation Notes

Share reconciliation between the two agent entry points. Keep Git mutation in agent-flow and give the resolver the two histories and the worktree access needed to produce the resolution. Use the existing Git, provider, review-target, storage and activity boundaries. Exercise real CLI entry points with throwaway projects and deterministic external collaborators. Update the rendered implementation and external-review instructions, command help and canonical documentation together.

## Acceptance Criteria

An eligible caller can catch up locally or publish through the same reconciliation behavior. Every retained catch-up that changes HEAD yields a review hold, including when a later step fails. A verified no-op preserves review freshness. Publish can reuse a reviewed local head. A managed retry enforces renewed review for the same target even if the merge changed only history.

## Review Checklist

Verify branch selection, catalog permissions, both sides of conflict resolution, retry behavior, gate freshness in embedded and stealth storage, and the message a caller sees when publication is withheld.
