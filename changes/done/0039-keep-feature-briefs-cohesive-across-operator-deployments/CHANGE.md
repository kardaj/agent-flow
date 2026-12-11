---
id: 0039-keep-feature-briefs-cohesive-across-operator-deployments
sequence: 39
slug: keep-feature-briefs-cohesive-across-operator-deployments
status: done
created_at: 2026-12-11T10:08:18+01:00
started_at: 2026-12-11T10:38:14+01:00
finished_at: 2026-12-11T13:47:28+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
---
# Change Brief

## Request

Teach brief authors and reviewers to keep a feature together across repositories and operator deployments.

## Desired Behavior

Plan the fewest deployments that can safely deliver the full feature. One brief can cover several repositories, PRs and releases. An ordinary single-deployment brief can pass review without a rollout section or a defense of its deployment count.

When a plan proposes multiple deployments or an operator handoff, the author explains what requires each boundary. The reviewer tries combining adjacent releases and removing proposed waits. A material finding identifies what could proceed together, or which intermediate release would be unsafe. Where the rationale depends on an unknown production constraint, ask for that fact.

For each genuine wait, identify the specific action that depends on the operator and the evidence that allows it to resume. Continue independent implementation and validation. Place live checks after the deployment that makes them possible. Each revision handed to the operator for release must be covered by independent implementation signoff and the existing PR validation loop, including CI, comment triage, fixes and renewed review of affected work. Operator ownership includes a merge that itself activates production.

## Critical Contact Surfaces

- `public_api` — Authors invoking `agent-flow agent clarify` receive planning guidance. The reviewer invoked by `agent-flow agent review brief --target <brief>` receives the complementary challenge. An unjustified split, circular prerequisite or unsafe combination that affects execution is reported through the existing brief findings and readiness verdict.

## Context

Workspace members share a brief, workbook and implementation gate. Several PRs can contribute to one feature. The existing external review loop already handles feedback on published branches.

## Edge Cases

A release-order dependency can constrain an activating merge while both PRs proceed through review. A production measurement needed to choose behavior can constrain the decision itself. Record a genuine handoff and its outstanding evidence in ordinary workbook prose during execution.

## Behavioral Test Scenarios

- A feature can ship safely in one deployment. The rendered guidance lets the author use the ordinary brief and the reviewer accept it without extra rollout paperwork.
- A new search API must go live before its client. The contract is available locally. The guidance supports preparing and validating both PRs together and flags a plan that postpones client development until the API deploys. If merging activates the client, the operator holds that merge.
- A reporting change measures event lateness before a team selects an aggregation window. The reviewer accepts the measurement as a prerequisite for choosing the window, flags a proposal to pick it without evidence, and challenges a plan that also blocks independent reporting UI work. Publishing the measurement change can proceed before the readings exist.

## Non-Goals

Deployment automation, new handoff states, per-deployment gate records, partial workspace publication, and changes to execution completion or brief closure are outside scope.

## Open Questions

None.

## Accepted Assumptions / Risks

These are instructions for judgment. Prompt tests establish what guidance reaches the author and reviewer. An individual review still depends on the facts supplied about the release.

## High-Level Implementation Notes

Update the clarify and review-brief prompt sources and corresponding canonical prompt guidance. Exercise the rendered prompts through existing CLI test patterns for repository and workspace contexts. Keep repository-specific deployment examples in scenarios. Preserve existing workspace-wide gate and publication semantics when describing which independent work can proceed.

## Acceptance Criteria

Both rendered prompts support the three scenarios above. Review challenges unnecessary releases and unnecessary pauses independently, preserves justified ordering, and distinguishes local publication readiness from downstream production evidence. The plan leaves deployment with the operator and uses existing signoff and PR validation for every released revision.

## Review Checklist

Check that a reviewer can name what breaks if a boundary is removed and what work is still possible while waiting. Confirm the instructions apply conditionally and preserve the ordinary single-deployment workflow.
