---
id: 0042-guard-agent-finish-and-recover-merged-briefs
sequence: 42
slug: guard-agent-finish-and-recover-merged-briefs
status: done
created_at: 2026-12-15T22:10:11+01:00
started_at: 2026-12-15T22:24:52+01:00
finished_at: 2026-12-16T15:16:20+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - external_integrations
---
# Change Brief

## Request

Let implement-brief safely finish reviewed work, including a long-merged brief that still occupies the checkout. Preserve genuinely unfinished work and make switching briefs explicit.

## Desired Behavior

The implementation agent can finish a managed brief once independent review confirms the implementation and workbook and the work has been delivered. When a previous brief still occupies the checkout, the agent checks whether it can finish that brief before offering to set unfinished work aside.

### Establish readiness

Require the expected active managed brief, a valid contract with no open questions, a fresh ready brief review, and agreement between the canonical and active revisions. Respect embedded activation metadata and the existing stealth adoption rules. Route stale brief reviews through clarification. Stop on divergent scope or missing source instead of overwriting either copy.

Require an independent ready implementation review of the exact active target and current workspace, including the applicable documentation verdict. The reviewer must affirm that the workbook accounts for implementation, behavioral scenarios, verification results, required artifacts and dispositions of findings, with no unresolved actionable work. An empty workbook cannot qualify even where ordinary workbook creation is optional. This stricter requirement applies only to guarded completion.

The review command records machine-checkable evidence of the actual independent verdict, reviewer, target identity, revision, execution context, workspace fingerprint and substantive workbook and artifact evidence inspected. Require a matching fresh clean gate and review receipt. A caller-supplied reviewer ID, copied report, ad hoc review or old gate alone cannot establish sign-off. Reject changed inputs during review, superseding negative or interrupted reviews and stale evidence at finish. Preserve ordinary gate compatibility and the owner’s responsibility to record the gate.

Changes to implementation evidence, verification, scenario coverage, artifacts, findings or dispositions require renewed review. Routine watch and publication activity and a faithful summary of the ready review may follow sign-off without invalidating it. Any new actionable concern blocks completion until resolved and reviewed. Preserve the existing workspace fingerprint exclusions and check substantive evidence separately.

### Establish delivery

Use recorded publication and watch evidence or read-only provider confirmation tied to this brief’s implementation and repository. Confirm a merged PR covering the delivered work or publication of that work to the remote default branch. Account for all changed workspace members, excluding reference-only members. A branch name, local commit, unrelated merge, closed unmerged PR or clean diff proves nothing by itself. Later unrelated commits need not prevent completion. Require fresh review of current behavior and refuse if the implementation depends on undelivered changes.

A confirmed PR merge ends CI waiting immediately, including during historical recovery. Handle comments delivered with the merge and any check results or feedback already received. Do not wait for outstanding checks, require a checks-finished event or restart the watch to collect later results. Missing final CI results alone do not block finish or imply passing CI. For direct default-branch publication without a PR, retain the existing checks-finished and triage rule. Keep watching pending workspace members according to existing rules.

Once delivered, check eligibility, refresh missing review evidence and finish automatically if all other conditions hold. Respect stop and no-watch instructions. Local-only work stays active unless the user explicitly requests local completion of that brief. Only that request permits omitting delivery, with all review requirements intact.

### Recover before switching

When another eligible brief is requested, surface the current identity and recovery commands at activation conflict, before the implementation prompt would normally appear. Preserve the pending request and storage selector. Check the old brief first. For apparently delivered work, reconstruct missing evidence from trustworthy history, run needed verification and obtain fresh independent review whenever evidence is stale or absent, even with no diff. Record only what can be substantiated. Finish eligible work and retry the original activation with its usual prerequisites.

If recovery reveals unfinished implementation, report findings and ask whether to resume it or preserve it unfinished before switching. Do not edit the previous implementation on the strength of the new request. For uncertain delivery, unavailable evidence or blocked review, report the specific next step and retain focus. Use `--archive-current` only with explicit user authorization. Reusing the same active brief continues its workflow. Ad hoc objectives never finish or replace managed work.

## Critical Contact Surfaces

### public_api

An agent runs `agent-flow agent finish --check` for a read-only JSON assessment of the selected current work. Return the brief identity, eligibility, reasons and next actions, including when nothing is active. A completed assessment succeeds even when blocked. Command errors fail nonzero. The agent runs `agent-flow agent finish <brief>` with an explicit unambiguous managed reference. Support `--local-only` on either form solely for explicit local completion requests. It waives only delivery. Provide no force option. Recheck all conditions before mutation. On refusal return nonzero with actionable reasons and preserve the work.

On success report the completed identity, delivery or local basis, archive or execution location, closure and remaining changes. Embedded mode archives as done, removes the matching queued source and clears current. Stealth and workspace mode complete the bound execution and close its exact canonical revision together, retaining history and clones. Leave Git unchanged and report embedded archive changes for later publication. Existing operator finish, close, library behavior and authorized unfinished archival remain available.

Agents invoking `agent-flow agent implement <brief>` see recovery guidance on conflict and retry after successful completion. Agents running `agent-flow agent review implementation` receive the independent verdict and reviewer identity as today, with matching evidence saved for guarded finish on success. Report evidence recording failures and prevent completion.

### external_integrations

The implementing agent sees which repository and PR or default-branch publication establishes delivery and which members still need evidence. If provider access fails or returns ambiguous or incomplete results without sufficient saved evidence, identify the affected repository and leave completion blocked. A failed or unavailable independent reviewer cannot grant readiness.

## Context

Activation conflicts occur before the session receives the implementation prompt. The existing message offers unfinished archival. The external review loop hands closure to the operator. Embedded finish removes current work without checking review, while stealth separates execution completion from canonical closure. Current workbook validation can accept an empty workbook and ordinary workspace hashing excludes embedded current files.

## Edge Cases

Recheck identity and revision under the workflow’s mutation protection. A replaced binding, changed source, conflicting archive or concurrent finish cannot consume another attempt. On write failures preserve recoverable state and report any partial progress with a safe retry path. Never mark the next brief active after failed closure or duplicate a completed archive on retry.

## Behavioral Test Scenarios

1. Run `--check` with no current work, a blocked brief and a fully eligible brief. Assert unchanged state, JSON identity (absent when inactive), eligibility, reasons and next actions, zero exit even when blocked and nonzero for command errors. Attempt finish with a mismatched reference or change focus or evidence after assessment and verify refusal without loss.
2. With valid delivery, vary open questions, stale brief review, divergent canonical content and changed adoption. Require correction and reviewed adoption where applicable. Normal activation metadata permits completion.
3. Exercise empty and incomplete workbooks, an old clean gate without a receipt, a supplied reviewer ID, a same-content ad hoc target, failed documentation review and interrupted or negative re-review. None permits finish. A real independent ready result paired with the matching gate does.
4. Change code during review, edit verification or artifact evidence afterward and add an unresolved finding. Each blocks finish. Append routine activity and the ready summary alone and retain eligibility.
5. Merge a PR before checks settle with no checks-finished event. Verify terminal comments and previously received feedback are handled, then finish eligible work immediately with no further CI wait or watch. Outstanding actionable findings still block closure. For a direct default-branch push verify checks finish and are triaged first. Cover an unmerged close, unrelated merge, undelivered implementation edits and missing provider evidence. Verify a stopped watch stays stopped and a no-watch request never starts one. Local-only work remains active by default. Explicit local completion succeeds when only delivery is missing and still rejects stale review.
6. Request a second brief with an old merged brief active, later unrelated changes and an empty diff. Recover evidence and review current behavior, finish and retry activation. Repeat with missing behavior or insufficient evidence and preserve focus without code edits. Exercise explicitly authorized unfinished archival, same-brief reuse and ad hoc isolation.
7. Verify embedded archive contents and pending Git changes, stealth closure with no source writes and a workspace with mixed delivery outcomes. Require every changed member before closing, retain clones and history, and exercise an interrupted closure and retry. Confirm existing operator and library calls retain their behavior.

## Non-Goals

No automatic commit, push or merge from finish, no changes to operator escape hatches, no bulk reclassification of old work and no replacement of independent review with a workbook parser.

## Open Questions

None.

## Accepted Assumptions / Risks

Historical work may need another review even after a merge. The user accepts this cost and approved explicit local completion, asking before resuming old work, combined agent closure in external storage and leaving archive publication separate.

## High-Level Implementation Notes

Share eligibility logic between assessment and execution. Keep evidence scoped to resolved workflow paths, machine-local where required. Preserve gate record compatibility and avoid silently upgrading legacy evidence. Use the existing review, publication, watch, Git and provider boundaries. Extend stateful fakes for history, delivery, reviewer outcomes and failures. Run installed CLI scenarios in temporary projects and inspect rendered prompts. No live credentials are needed for regression coverage.

Update agent help, command policy where needed, activation errors and rendered implementation and review prompts together. Align the external review, prompt philosophy, gate records, storage and workspace guides with guarded agent completion and the retained operator workflow.

## Acceptance Criteria

Both entry points, normal delivery and recovery before switching, converge on the same guarded command. Every refusal identifies what remains to be done. Successful closure preserves reviewed evidence and leaves Git publication separate. The repository verification sequence passes.

## Review Checklist

Trace a normal merge and a historical recovery through the installed agent surface. Check target and evidence binding, feedback handling, stale and missing evidence, storage isolation, failure recovery, prompt accuracy and operator compatibility.
