---
id: 0046-fix-stealth-member-validation-in-workspace-reviews
sequence: 46
slug: fix-stealth-member-validation-in-workspace-reviews
status: done
created_at: 2026-12-17T11:38:36+01:00
started_at: 2026-12-17T11:47:05+01:00
finished_at: 2026-12-18T12:06:14+01:00
branch: workspace-stealth-bugfix
project_flavor: python-lib
contact_surfaces:
  - public_api
---
# Change Brief

## Request

Fix the false documentation blocker in Agent Flow that stopped the technician dashboard review when two modified repositories used embedded configuration and a third used stealth.

## Desired Behavior

Authors can review a workspace as one change even when its members store configuration differently. Validate each member’s documentation against its own checkout, comparison base and effective configuration. Keep the workspace brief, execution and combined sign-off intact.

An affected stealth member must contribute its documentation evidence just like an embedded member. Apply any matching execution overlay only to its owner. A real inspection gap in any affected member still blocks the whole review, even when both reviewers report readiness.

## Critical Contact Surfaces

- `public_api` — Authors run `agent-flow agent review implementation --target <workspace-brief>` from the workspace. With complete coverage and two ready assessments, the command ends in `ready` and authors can record the workspace gate normally. Incomplete coverage still reports the affected member and reason under Documentation and ends in `blocked`, preventing sign-off. Both valid verdicts retain exit code zero.

## Context

On revision `5679940`, a disposable three-member review with ready provider responses returned `blocked` only in the mixed case. Direct validation in the stealth checkout passed. The combined report included `documentation validation is repository-scoped; select a member checkout`.

[Workspace selection](../../../docs/workspaces.md#clarify-and-implement) permits implementation review across repositories and requires a selected repository for standalone documentation inspection. [Documentation review](../../../docs/documentation-map.md) treats incomplete inspection as a blocker. Here the validator mistakes a member carrying workspace identity for the workspace root.

## Edge Cases

Keep rejecting standalone documentation validation at the aggregate workspace root. Explicit repository selection from a member checkout must continue to work. A ready provider response cannot compensate for missing evidence or an unavailable comparison base.

## Behavioral Test Scenarios

1. Create a temporary workspace with three writable repositories. Modify a mapped guide in each. Configure two embedded and one stealth. Confirm direct `agent-flow agent --mode stealth validate docs` succeeds in the stealth clone. Supply ready implementation and complete, ready documentation responses. Reproduce the false block before the fix. Afterward verify that the documentation prompt includes evidence from all three checkouts, the scope error is absent, the combined verdict is ready and the workspace implementation gate can be marked clean.
2. With the same changes and all three members embedded, expect the same complete review and ready verdict.
3. Give the stealth member an execution-specific documentation registration. Verify its evidence reflects that registration only for the owning member and execution. Check the effective reference scan as well as document selection so ignoring the overlay cannot pass.
4. In a mixed workspace, make a changed member’s catalog base unavailable. With the same ready responses, verify that the report identifies the member and missing base, the combined verdict is blocked and marking the gate clean fails.
5. Run `agent-flow agent --workspace <id> validate docs` against the aggregate workspace. Expect a nonzero exit and guidance to select a member checkout.

## Non-Goals

No changes to the reference service export, member repositories, configuration formats, provider protocol, gate policy or standalone workspace command support.

## Open Questions

None.

## Accepted Assumptions / Risks

Dropping workspace or execution identity could hide the error while silently reviewing the wrong configuration. Skipping validation could also yield a misleading ready verdict.

## High-Level Implementation Notes

`documentation.review_context` already iterates members. Trace `references` into `doc_refs.validate_docs` and distinguish aggregate workspace paths from repository paths by their mode. Preserve the member paths from `overlays.member_paths`, layered resolution described in [storage modes](../../../docs/storage-modes.md), and the member’s workflow-file exclusions. Keep the existing handling of inspection gaps.

Exercise the installed CLI regression in `tests/test_workspaces.py` using temporary projects, shared workspace helpers from `tests/support_workspaces.py` and `StructuredReviewProvider` at the provider boundary. Exercise real configuration resolution, evidence collection and verdict handling without live services.

## Acceptance Criteria

- Mixed and embedded workspaces with complete, ready reviews can record a fresh gate for the workspace target.
- Evidence reflects each member’s effective configuration without cross-member or cross-execution leakage.
- Real incomplete inspections prevent sign-off and standalone repository scope remains enforced.

## Review Checklist

- Verify the regression fails for the reported diagnostic before the fix and proves the stealth scan ran afterward.
- Apply the [testing checklist](../../../docs/testing.md#review-checklist) and run the ordered checks in [AGENTS.md](../../../AGENTS.md).
