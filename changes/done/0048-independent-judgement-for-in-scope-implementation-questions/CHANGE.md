---
id: 0048-independent-judgement-for-in-scope-implementation-questions
sequence: 48
slug: independent-judgement-for-in-scope-implementation-questions
status: done
created_at: 2026-12-17T22:13:47+01:00
started_at: 2026-12-17T23:06:57+01:00
finished_at: 2026-12-18T08:32:02+01:00
branch: more-tweaks
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - observability
  - external_integrations
---
# Change Brief

## Request

When an implementer would stop to ask me to choose between valid engineering approaches, get an independent recommendation and act on it. Let me see every judgement afterwards.

## Desired Behavior

Keep an approved Change Brief moving when the objective is clear but a consequential engineering tradeoff would interrupt implementation. The owner handles routine choices directly. Only the implementation owner of an active managed brief seeks independent judgement, including while resolving confirmed in-scope review findings.

First check the brief, prior decisions, applicable rules, code, tests and documentation. If the evidence settles the question, follow it. If several approaches satisfy the same approved behavior and the owner would otherwise ask the operator, consult a fresh, read-only Judgement Agent. Give it the question, constraints, relevant evidence and access to the brief, prior judgements and [Engineering Principles](../../../docs/engineering-principles.md). It weighs alternatives independently, explains its recommendation and identifies any decision outside its authority. It cannot edit, delegate, approve work or change a gate.

The owner checks that the recommendation respects the contract, records it, proceeds without waiting for confirmation and verifies the result. For example, choosing a retry delay within an agreed deadline can be delegated when the delay is an internal detail. Deciding whether a failed write may be retried at all when duplicate effects are possible is a product guarantee for the operator. Defaults and architectural choices follow the same distinction.

Ask the operator directly about product behavior left open by the brief, contradictory requirements, scope changes and actions requiring explicit approval. If independent judgement fails, is inconclusive or cannot be reconciled with the contract, explain the alternatives and give the owner's recommendation with the question. Keep independent work moving while the affected decision waits.

## Critical Contact Surfaces

- `public_api` — Operators start `agent-flow implement <brief>` as usual. Owners using `agent-flow agent implement <brief>` or `agent-flow agent prompt implement` receive the same decision guidance. Existing activation failures and approval requirements remain in force. Rendering instructions alone never starts a consultation.
- `external_integrations` — The operator relies on an independent agent for a reasoned choice. While that agent works, the owner can continue unrelated steps. Unavailable delegation, provider failure or an unusable answer leads to a question for the operator with the reason and recommendation.
- `observability` — The operator can inspect a dedicated `judgement` entry in the active workbook for every consultation. Include the question, alternatives, agent identity, decision and rationale. For failed or unresolved calls record the outcome, any available identity and the escalation. Record the eventual resolution. List every judgement and its outcome in the completion report, including any superseded decision.
- `packaging` — Operators using an installed distribution in another project receive the same judgement guidance without a source checkout of agent-flow. If the principles cannot be supplied, disclose the missing guidance and escalate the affected question.

## Context

The [implementation workflow](../../../agent_flow/assets/templates/partials/implementation-workflow.md.j2) already separates managed and ad hoc work, requires a disposition for PR comments and reserves unsettled behavior for the user. The workbook travels with the change and substantive edits affect sign-off. [Workflow policy](../../../docs/prompt-authoring.md#preserve-independent-review) separates the owner from independent reviewers.

## Edge Cases

- A PR suggestion cannot establish new scope. Preserve the existing investigation, disposition and authorization rules. Judgement can inform how to implement an already authorized fix.
- Read prior entries on resume. Follow an applicable decision unless new evidence changes the tradeoff. Preserve the earlier entry and explain any replacement. A user correction takes precedence within the approved scope.
- If recording fails, disclose the failure and preserve the decision for recovery. Do not claim a complete history or finish with missing evidence. Apply normal review freshness rules to later workbook updates.

## Behavioral Test Scenarios

1. Exercise installed prompts in disposable embedded, stealth and workspace projects. Check the managed-only trigger, fresh read-only role and escalation boundary. Verify clarification, ad hoc work, brief review and implementation review do not initiate consultations or receive the principles as general guidance.
2. Contrast a routine convention, an unresolved internal retry delay and a change to duplicate-write guarantees. Only the second calls for independent judgement. Exercise the same distinction during review resolution and verify the normal reviewer still determines readiness.
3. Exercise a successful choice, resume with the same evidence, then supply a changed constraint. Check the workbook retains the original rationale and any replacement. Verify the completion summary accounts for both and that later substantive entries invalidate prior sign-off as usual.
4. Cover unavailable delegation, an inconclusive answer, a recommendation exceeding authority, conflicting requirements and an explicit approval boundary. Verify the operator receives a focused question and recommendation, with no silent self-approval. Exercise a failed workbook write and recovery.
5. From an installed package outside the source checkout verify judgement guidance is available and remains scoped to the independent role. Check the missing-guidance path. Verify stealth records stay outside the source project.

## Non-Goals

No autonomy modes, timers, additional quality gate, changes to clarification or review responsibilities, general injection of principles, or delegation of publication and other explicit approvals. No separate decision store or changes to conflict resolution.

## Open Questions

None.

## Accepted Assumptions / Risks

Independent judgement adds latency and can still be wrong. The owner remains responsible for checking the choice, testing the result and presenting the evidence for independent review. An operator may still be interrupted when delegation is unavailable.

## High-Level Implementation Notes

Keep the trigger in the shared implementation workflow. Isolate the child instructions and principles from the owner's general guidance. Use the existing resolved workbook and `workbook append --kind judgement` path. Update the principles' current maintainer-only description and relevant workflow guidance when implementing this exception.

Use installed CLI tests for rendered responsibilities and persisted outcomes. For provider interactions controlled by agent-flow, exercise success and failure with a stateful fake at the provider boundary. For behavior delegated to the host, distinguish testing the supplied instructions from observing a real agent follow them. Document representative execution evidence and its limits.

## Acceptance Criteria

- An eligible engineering choice can proceed after a supported independent recommendation without operator confirmation. Reserved decisions still reach the operator.
- Each consultation is attributable and traceable through the workbook and completion summary. No judgement grants sign-off.
- The only new use of Engineering Principles is by the Judgement Agent during managed implementation. Existing storage, clarification and review boundaries hold.

## Review Checklist

- Compare rendered owner and reviewer instructions, including PR follow-up and ad hoc precedence when another brief is active.
- Trace a successful consultation and a failed one from evidence through workbook and reporting. Check independence, authority, recovery and gate freshness.
