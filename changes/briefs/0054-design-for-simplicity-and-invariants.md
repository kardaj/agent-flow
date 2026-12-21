---
id: 0054-design-for-simplicity-and-invariants
sequence: 54
slug: design-for-simplicity-and-invariants
status: todo
created_at: 2026-12-21T18:20:37+01:00
started_at: 2026-12-21T18:38:40+01:00
finished_at:
branch: multi-facetted-review
project_flavor: python-lib
contact_surfaces:
  - public_api
---
# Change Brief

## Request

Teach the existing managed agent-flow roles to simplify designs by identifying what must remain true, especially across retries, concurrent changes and partial failure. Give agents a chance to avoid unnecessary complexity before they build it and again when responding to findings.

## Desired Behavior

Agents should look for a design that rules out failures by construction. A repeated request should be safe when it represents the same intended effect. Related writes should succeed or fail together when the storage system can guarantee it. Reviewers should be able to explain which failure a simpler design prevents and which guarantees it preserves.

Share concise design principles across managed clarification, execution feasibility, implementation, Judgement, Architecture and Correctness. Identify the authoritative facts, derive values where practical, and minimize independent mutable state. Prefer representations and constraints that make invalid combinations impossible. Retain history when it carries information that cannot be reconstructed. Compare designs by the failure cases, coordination and recovery work they require and the guarantees they provide. Keep straightforward changes lightweight.

- Clarification asks what must hold and preserves explicit user constraints. Leave implementation choices open when the outcome suffices.
- The existing execution feasibility reviewer challenges a prescribed mechanism only when it creates a material risk or unnecessary obligation. Explain the consequence and suggest the smallest safe change to the contract.
- During implementation and fixes, reconsider the underlying representation before adding another state, flag, retry or compensating action. For one logical database mutation, such as a POST or PUT, prefer one transaction covering the related writes when supported.
- Judgement compares alternatives under the same constraints, including which failure states each design eliminates. Keep the existing trigger. Consult only when several engineering choices meet the approved contract and the implementation agent would otherwise interrupt the operator. Keep decision authority, escalation and recording unchanged.
- Architecture follows ownership, sources of truth and recovery costs. A simplification finding needs a concrete consequence and a credible simpler approach that preserves the approved behavior.
- Correctness checks the invariant against relevant repeated, concurrent, interrupted or reordered operations and observable partial results. Identify a plausible failing sequence and the regression test that would catch it.

## Critical Contact Surfaces

- **public_api** — Operators use the existing `agent-flow agent clarify`, `implement`, `prompt`, and `review` commands with the same arguments and receive guidance suited to each role. They see the same review identities, report shape and gate outcomes. Existing prompt asset failures remain visible. Missing principles do not authorize a substitute Judgement decision.

## Context

The packaged principles currently reach only the Judgement Agent. Normal implementation choices often never reach consultation. The 0053 implementation repeatedly revisited how to preserve PR observations across retries, closure and competing updates. The local review roles introduced by 0053 provide a place to evaluate the design and challenge its assumptions independently.

## Edge Cases

- A duplicate delivery of the same request and a second intentional action may look similar. Preserve the domain’s identity and retry semantics. A preference for idempotency grants no permission to replay an uncertain write.
- A database transaction cannot roll back a call to a remote service. Identify the external boundary, uncertainty and recovery requirement. Preserve justified coordination or durable state.
- A preference for fewer states cannot override audit, ordering, recovery, performance, compatibility or product requirements. Aesthetic preferences alone cannot justify withholding readiness.

## Behavioral Test Scenarios

1. Clarify a request to avoid duplicate reservations that suggests an extra status flag. Check the owner prompt separates outcomes from mechanisms and the existing feasibility assignment tests material cost without prescribing a design. The general reviewer retains its current role.
2. In an ordinary managed implementation and a workspace, capture the owner and Judgement prompts. For a database-backed POST with related writes, check the instructions address one logical transaction, safe retries, distinct intentional operations and effects beyond the database. Verify that responding to a finding prompts reconsideration of the design. Rendering prompts alone causes no consultation or workbook write.
3. Exercise managed implementation review in a repository and across changed workspace members with a reference. Capture the actual independent prompts. Verify Architecture challenges redundant state with consequences and a safe alternative, while Correctness probes an interrupted write and a concurrent retry. Preserve Verification, coordinator, session counts, model selection, attribution and single verdict.
4. Check guidance against a legitimate durable event history and an external effect after a database commit. Verify that the prompts preserve required evidence and reject unsupported atomicity assumptions. A simpler-looking alternative that loses recovery information is insufficient.
5. Check role isolation, repeated rendering and the installed package. Explicit ad hoc requests remain outside this guidance even with an active brief. General brief review, Verification, workspace coordination and standalone specialist prompts retain their existing remit. The Judgement role remains exclusive to the independent child. No additional reviewer, configuration, gate, required evidence or launch is introduced.

## Non-Goals

No changes to 0053 orchestration, database code, provider integrations, release policy or approval authority. No mandatory architecture report, scoring system or blanket restrictions on state machines.

## Open Questions

None.

## Accepted Assumptions / Risks

Prompt tests establish delivery of the guidance. They cannot establish better design decisions or fewer review rounds.

## High-Level Implementation Notes

Keep the common design guidance separate from the independent role and consultation instructions. Existing guidance on delegation, elapsed time and permissions stays with its current recipients. Supply concise role-specific applications of the common principles, once per intended prompt. Update the Judgement-only distribution policy in docs/engineering-principles.md and docs/prompt-workflow-philosophy.md alongside affected prompt and review guidance. Use existing prompt composition probes, installed CLI journeys in disposable projects and structured fake providers. Check semantic content, placement, multiplicity and exclusion at the actual assignment boundary. Preserve optional Judgement failure behavior and existing validation for required prompts.

## Acceptance Criteria

- The appropriate existing roles receive the shared principles and their own responsibilities at the point of decision, including managed workspace assignments.
- Simplicity guidance protects required outcomes and distinguishes local atomicity from end-to-end effects.
- Existing orchestration, approval boundaries and operator workload remain intact. Relevant deterministic tests and repository checks pass.

## Review Checklist

- Can the guidance eliminate a failure mode without adding a required process step?
- Does it preserve deliberate repeated actions, necessary history and acknowledged external uncertainty?
- Do reviewers keep preference-only suggestions advisory?
- Do the rendered prompts preserve role isolation and the existing reviewer count?
