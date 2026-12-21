---
id: 0050-luna-execution-feasibility-review-for-change-briefs
sequence: 50
slug: luna-execution-feasibility-review-for-change-briefs
status: todo
created_at: 2026-12-18T07:50:29+01:00
started_at: 2026-12-18T08:32:20+01:00
finished_at:
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Give every Change Brief an independent execution feasibility review during clarification. Catch validation requirements that depend on the very approval they block, and plan the fewest safe delivery phases.

## Desired Behavior

Before implementation starts, the author learns whether the team can actually reach every required approval. Two independent read-only reviewers assess the same brief in parallel. The general reviewer checks the existing behavioral, scope, testing and documentation contract. The feasibility reviewer concentrates on dependencies and evidence timing. The author receives both assessments and one decision through the existing brief gate.

Clarification and review share the actual agent-flow sequence. Implement and verify locally, obtain independent implementation approval, publish, then handle CI and feedback on the published revision. Fixes return through verification, independent review and publication. Before an operator deployment, complete the applicable PR checks and handoff. The operator owns deployments and production-activating merges. Collect live evidence after the action that produces it and before any further action it protects. Respect existing local-only, direct-push, merge and completion rules.

Read the entire brief, including scenarios and checklists. For each obligation, identify when its evidence first becomes available and which decision needs it. Trace dependencies across repositories and through intermediate steps. Flag a circular or impossible prerequisite, an unsafe intermediate state, a missing necessary boundary or a wait that delays independent work. Cite the conflicting requirements, explain the consequence and propose the smallest safe correction. Preserve every required check. Ask a focused question only if an unresolved material choice or production fact determines the answer.

Keep one feature brief. Start with one implementation effort and one deployment where applicable. Try combining adjacent releases and removing each wait independently. Retain a split only for a concrete dependency or safety reason. Ordered deployments can still allow concurrent development, local testing and PR validation. Ordinary changes need no rollout prose. Where sequencing matters, use the existing Rollout section to explain what breaks if releases are combined, what must wait and what evidence permits progress.

For managed briefs only, local acceptance defaults to evidence available before publication. Implementation owners and independent reviewers, including workspace members and the coordinator, check that later obligations are feasible, assigned to the right action and tracked in the workbook. Pending future proof alone cannot block local approval. Missing evidence already due, an unworkable plan or an omitted required handoff remains actionable. Keep outstanding checks visible for the responsible operator without claiming success.

The CLI owns reviewer selection, parallel launch, deadlines, failure handling and consolidation. The clarification agent invokes one review command per round, acts on the reported findings and single verdict, and uses the one returned approval ID when recording readiness. Its instructions require no knowledge of reviewer count, session management or verdict precedence.

## Critical Contact Surfaces

### public_api

An agent runs `agent-flow agent review brief --target <brief>` or `agent-flow agent gate review --gate brief-review --target <brief>` with the usual options. Both now present two labeled assessments and one authoritative readiness result in place of a single native stream. Both ready means `ready`. A `conflicted` assessment takes precedence over `needs clarification`, which takes precedence over `ready`. Preserve the existing clarification loop and show where each concern came from.

Only a successful pair supplies a usable review ID for the existing separate `gate mark-clean` step. A caller cannot mark a single assessment, mismatched target or stale pair clean. Gate status, brief-review validation, workflow status and activation agree about freshness. Existing single-review records remain readable but cannot authorize queued or active work. Explain how to review the same brief again and record the result without discarding in-progress work.

An implementation owner runs `agent-flow agent review implementation` or `agent-flow agent gate review --gate implementation-review` against the current change or an explicit `--target <path>`. For managed work, the report distinguishes missing evidence due now from later obligations recorded in the workbook. The owner sees which action each pending check protects. Missing due evidence or an unworkable handoff prevents signoff and produces an actionable finding. Future proof alone does not block local readiness. Ad hoc objectives keep their existing review rules even while another brief is active.

### packaging

Operators installing agent-flow from a wheel or source distribution receive the feasibility prompt and shared delivery guidance with the existing CLI. If a required prompt is missing, brief review identifies the affected role and missing asset and withholds approval. For shared stores, upgrade every reader and writer to a paired-review build before first use, following the existing gate compatibility rule. Older binaries cannot enforce joint approval. Mixed-version access is unsupported.

### configuration

Operators keep the existing provider selection and `--agent` override for both roles. Both Codex calls default to Luna/xhigh and honor the same complete `AGENT_FLOW_CODEX_BRIEF_REVIEW` selection. Invalid selections and arguments that resume, fork or select an existing session fail before launch or log modification. Claude retains its own settings and ignores Codex overrides.

### external_integrations

The brief author relies on the selected provider for separate general and feasibility assessments. Each has a one-hour limit regardless of provider or workspace settings. If either reviewer is unavailable, times out or returns an invalid or incomplete reply, the author sees which role failed, why and any available findings. Execution errors fail the command. Neither a partial review, a missing prompt nor changed review inputs can yield approval.

### observability

The operator can distinguish the general and feasibility assessments, their session identities and failures in the combined report or diagnostic and the optional `-o` transcript. If the transcript cannot be opened, the operator sees an error before launch. A write failure leaves the partial log available and prevents approval.

## Context

The shared deployment guidance already challenges unnecessary releases. The general review covers many other concerns. In one authentication change, a reviewer asked for PR checks before local approval allowed publication. In a data publication change, live pilot evidence depended on deploying an isolated dataset first. The same issue can arise even when a brief has no explicit rollout section.

## Edge Cases

An unchanged ordinary brief still receives both reviews. A later unsuccessful attempt cannot be paired with an earlier success. A changed brief needs a new pair even if one reviewer finished before the edit. A ready review alone does not record a fresh gate.

## Behavioral Test Scenarios

- Configure a provider to resume or select a session. Verify rejection before either launch and preservation of the prior transcript. On an upgraded reader verify that a single approval remains insufficient even if a legacy writer replaces a paired record in the same store. Do not rely on an older reader to enforce the policy.

- Review an explicit ad hoc objective while a different managed brief is active. Verify the owner and reviewers receive no new managed evidence requirements and the unrelated workbook remains unchanged.

- Inspect the rendered clarification prompt. Follow its single review invocation through a revision and a successful retry using only the reported findings, verdict and approval ID. Verify that neither reviewer delegation nor reconciliation is assigned to the caller.
- In a throwaway managed change, record a pending post-deployment pilot in the workbook with the responsible operator and the wider rollout it blocks. With local checks satisfied, verify the local review can be ready and the workbook and report still show the pilot as outstanding. Simulate deployment without a result and verify the obligation remains open. Supply a successful pilot result, record its evidence through the workbook workflow and verify that the updated handoff clears that wait while preserving the original entry.

- Hold either provider response in turn. Observe both launches before releasing the held response, separate role instructions, the same target and no premature approval. Verify both command paths, default and overridden provider policy, combined output, transcript and the separate mark and freshness checks.
- Set `AGENT_FLOW_WORKSPACE_REVIEW_TIMEOUT_SECONDS` to 60 in a workspace. Stagger the two launches with a controlled clock and provider. Verify neither expires at 60 seconds and the later reviewer still has time when the earlier one reaches its hour. Stall each role in turn while the other completes. At exactly one hour from the stalled role’s launch, verify termination, a diagnostic naming the role, preservation of the completed assessment and failure without approval.
- Exercise both orders of mixed verdicts, a conflict, an unavailable reviewer, a malformed reply, a missing prompt, transcript errors and a mid-review edit. Confirm role-specific diagnostics where applicable and rejection of partial, stale or mixed evidence. Retry successfully.
- Load formerly fresh single-review records for queued and active briefs. Verify that status and consumers require re-review, then recover with a combined review without losing workbook or implementation state. Check per-brief isolation, activation and the corresponding embedded, stealth and workspace paths.
- Inspect rendered instructions and exercise representative findings with controlled provider replies. A checklist demanding PR CI before publication moves that obligation before handoff. A pilot requiring deployed resources remains mandatory before expansion. A real prerequisite such as compatible reader permissions stays before activation. A missing local regression still blocks local approval.
- Contrast independently testable siblings with a consumer that genuinely requires a deployed producer to decide its contract. Only the dependent decision waits. An ordinary local change needs no new section. Check owner, single-repository, member and coordinator guidance for the same distinctions.

## Non-Goals

No separate public gate, deployment automation, mandatory phase template, new provider setting, incremental review cache or change to delivery and guarded completion requirements. Ad hoc implementation and review remain unchanged.

## Open Questions

None.

## Accepted Assumptions / Risks

Every brief incurs a second provider call. Upgrading requires re-review of existing single approvals. Independent assessments can disagree and a controlled provider can prove orchestration but cannot guarantee model judgment.

## High-Level Implementation Notes

Preserve complete role-attributed transcripts and existing output path protections. Drain both sessions on write failure and preserve a nonzero provider exit status ahead of a logging error.

Measure each fixed one-hour deadline from that provider process’s own launch. Stop the timed-out session on expiry. Keep workspace implementation timeout policy separate.

Share lifecycle guidance across the packaged clarification, review and implementation prompts. Keep the feasibility assessment in a separate context with a focused canned prompt. Reuse existing provider boundaries, same-snapshot review patterns and resolved workflow storage. Bind both identities and results to the reviewed target and applicable configuration. Preserve archive readability and leave stealth source checkouts untouched.

Update the documented single-review contract, prompt guidance, gate compatibility and recovery instructions together. Use installed CLI tests in throwaway projects and controlled provider executables at the process boundary. Verify prompt content separately from provider responses. No live credentials, CI runs or deployments are needed for regression tests.

## Acceptance Criteria

- Every brief review combines two independent assessments of the same inputs. Only joint readiness followed by explicit recording authorizes a fresh gate.
- Authors can identify and correct unreachable gates and unnecessary waits without introducing extra phases for ordinary changes.
- Implementation review enforces evidence when due and carries later obligations forward through the existing handoff.

## Review Checklist

- Trace a circular prerequisite from clarification through local review and operator handoff. Confirm the obligation survives at the correct stage.
- Check both provider paths, failure recovery, old approvals and consistency of gate consumers against the documented CLI behavior.
