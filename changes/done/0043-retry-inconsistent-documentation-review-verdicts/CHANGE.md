---
id: 0043-retry-inconsistent-documentation-review-verdicts
sequence: 43
slug: retry-inconsistent-documentation-review-verdicts
status: done
created_at: 2026-12-16T17:50:13+01:00
started_at: 2026-12-16T18:35:38+01:00
finished_at: 2026-12-21T10:04:23+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - observability
  - external_integrations
---
# Change Brief

## Request

Prevent the documentation pass in combined implementation review from sending an author back to edit files without identifying an actionable correction.

## Desired Behavior

Authors should see what needs fixing before publication or why the review could not finish. When the documentation reviewer contradicts its own findings, ask it to correct the report once using the evidence already gathered. Keep the implementation result for the same unchanged snapshot.

For a complete documentation inspection, require `ready` with zero findings and `needs work` with one or more actionable findings. Every finding must name the affected location, describe the current problem, cite evidence and specify a correction. Keep optional suggestions, unrelated issues and explicitly deferred release checks in the narrative. They do not count as findings.

An incomplete inspection blocks sign-off regardless of claimed readiness. Preserve any known findings and explain what remains unverified. A complete inspection claiming `blocked` is inconsistent. Never infer approval from empty findings or silently change an inconsistent verdict to ready.

## Critical Contact Surfaces

- `public_api` — Authors run `agent-flow agent review implementation` with the same target and output options. Show each actionable finding with all four details under Documentation, even when the narrative omits them. Preserve the final combined readiness and successful command exit for valid assessments including `needs work` and `blocked`. An unrepaired report exits nonzero with the failed pass, reason and guidance to retry combined review.
- `external_integrations` — Agents relying on the configured reviewer may wait for one additional documentation response. A timeout, unavailable provider or failed repair prevents sign-off. A provider execution failure alone does not trigger report repair.
- `observability` — Operators see a repair notice on stderr and can inspect the original and repair responses in the requested review log. A repeated violation identifies the inconsistent verdict or invalid finding.

## Context

In CreatineCoach PR #66 review 44, the implementation passed and documentation inspection was complete. The reviewer described generated references as nonblocking and placed outstanding release checks outside scope, yet returned `needs work`. Replaying that response through the current schema and assessment accepted it. The combined documentation response carries only prose, readiness and inspection status.

The independent passes and same-snapshot requirement in `docs/documentation-map.md` protect publication. The existing report repair prompt prohibits new investigation and invented evidence.

## Edge Cases

- Require an explicit findings array, including when empty. Missing fields, malformed entries, whitespace-only details or an empty narrative violate the contract. Apply the existing single repair allowance across all violations together.
- For an otherwise well-formed incomplete inspection, retain the existing immediate block without repairing the readiness mismatch. Local inspection gaps still override a valid ready response. Missing inspection status is malformed.
- Repair may recover a documented correction from the original evidence or return ready when that evidence supports a complete clean assessment. If evidence is insufficient, disclose the gap and block. Never invent work to justify the original verdict.

## Behavioral Test Scenarios

1. In a disposable project with changed guidance, return ready implementation and complete documentation describing only generated outputs and a deferred walkthrough, with empty findings and `needs work`. Verify one documentation repair receives the violation and original report. A corrected ready response yields ready, preserves both responses in the log and permits the normal gate mark. Count one primary call and two documentation calls.
2. Supply a real documentation discrepancy with all four details and `needs work`. Show the correction, skip repair and refuse gate marking. Repeat with a clean report containing only optional advice and verify ready without repair when the primary passes.
3. Exercise ready with findings, complete but blocked, missing findings, blank details, missing inspection and blank prose. Verify one repair each. A corrected actionable report still requires work. A second invalid response or provider failure during repair exits nonzero with diagnostics and cannot supply a usable combined receipt or managed completion sign-off.
4. Report incomplete inspection with claimed ready and confirm blocked without repair. Exercise a local scan gap, primary rejection, provider timeout and checkout drift during repair. Preserve each existing failure or non-ready result and deny sign-off even if the documentation reviewer otherwise clears the work.
5. Check the original primary response still works without a findings field, including when documentation review is unnecessary. Verify standalone documentation review retains its own response contract.

## Non-Goals

Leave primary implementation review, standalone assessments, other review types, publication policy and provider selection unchanged. Do not change the originating application, retire deferred checks, reclassify past reviews or automatically publish.

## Open Questions

None.

## Accepted Assumptions / Risks

Structured fields make omissions detectable. Reviewers remain responsible for factual accuracy, relevance and consistency with prose. Old combined documentation responses lacking findings require repair.

## High-Level Implementation Notes

Scope the strict findings schema and semantic validation to the combined documentation branch of `_implementation_pass` in `agent_flow/cli.py`. Use the shared `ReportViolations` and `_validated_review` path. Preserve snapshot checks, reviewer identity, repair metadata and gate freshness rules. Keep the non-standalone documentation prompt, repair instructions, CLI rendering and `docs/documentation-map.md` consistent.

Extend `StructuredReviewProvider` in `tests/fakes.py` to deliver distinct initial and repair responses for documentation independently of concurrent primary calls. Exercise real prompt rendering, validation, aggregation and gate commands through the installed CLI.

## Acceptance Criteria

- A regression test demonstrates the original unsupported verdict before the fix. Every accepted complete documentation verdict agrees with its validated findings and every required correction is visible.
- At most one documentation repair runs per combined invocation. Invalid or failed repair never authorizes publication. Both independent passes must still clear the same snapshot with complete coverage.
- Existing standalone and primary contracts remain compatible and repository verification passes.

## Review Checklist

Apply the Review Checklist in `docs/testing.md`. Verify provider calls, rendered prompts, CLI output, exit status, saved logs and gate eligibility in temporary projects without live services or the original application checkout.
