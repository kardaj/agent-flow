---
id: 0053-review-the-whole-brief-with-parallel-local-reviewers
sequence: 53
slug: review-the-whole-brief-with-parallel-local-reviewers
status: done
created_at: 2026-12-21T09:07:03+01:00
started_at: 2026-12-21T10:04:50+01:00
finished_at: 2026-12-21T18:33:31+01:00
branch: multi-facetted-review
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Make the existing implementation review better at finding omissions and defects across a whole managed brief, including work committed before the latest fix. Keep review local and economical without adding a pre-publication phase.

## Desired Behavior

One implementation review covers the whole active brief on every iteration. Three independent read-only reviewers examine each changed repository from different perspectives. The caller receives one consolidated verdict and uses the existing gate.

The brief defines the intended outcome. Agent-flow supplies a cumulative inventory of candidate changes and distinguishes the latest edits and prior dispositions where available. Each reviewer investigates the current repository, including unchanged consumers, dependencies and missing behavior. A reviewer must be able to find a missing requirement with no corresponding edit or a defect in an earlier commit after a later unrelated fix. Prior approvals provide context and never narrow the assignment.

- **Correctness** traces behavioral scenarios from entry point to observable result. Challenge negative paths, competing writers, cancellation and ordering where relevant. Check whether regression tests would detect the failure.
- **Architecture** traces ownership, lifetime, dependency direction and actual costs across affected workflows. Check equivalent callers for the same problem, such as a second path loading full histories for a single fact. Justify actionable findings with concrete consequences and consider simpler existing alternatives.
- **Documentation and verification** checks the approved commitments against behavior, test evidence, applicable checklists, workbook, required artifacts and canonical guidance. Carry out the existing documentation assessment within this assignment when applicable. Always verify the commitments, even if no documentation changed.

Use the same assignments in a managed workspace. Each of N changed members gets all three, even when clean or unconfigured. Run independent assignments in parallel within resource limits, preserving the existing workspace concurrency bound. The existing coordinator then checks shared acceptance, reference assumptions, integration contracts, execution evidence and landing order. Reference members remain available for investigation without their own trio. This gives three assignments for one ordinary repository and 3N + 1 for a workspace, with no extra supervisor.

## Critical Contact Surfaces

- **configuration** — For managed Codex implementation reviews, operators select all three roles with `AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW` (`model:effort[:tier]`, default `gpt-6-luna:xhigh`). This applies in every changed member and continues to apply to the workspace coordinator. The third role uses this selection even when assessing documentation, replacing the dedicated Luna exception within managed review. The architecture role ignores the standalone architecture setting. Preserve existing validation, including failure before launch or transcript modification for malformed values. Standalone documentation review keeps its dedicated Luna policy. Claude selection is unchanged.
- **public_api** — Agents use the existing implementation review and equivalent gate review entry points with the same target, provider and output options. Return one report with attributed findings, one readiness and the existing review ID interface. Retain the primary implementation identity for single-repository sign-off and the coordinator identity for workspaces. A failed or partial review cannot authorize a clean gate or finish.
- **observability** — Operators can identify each role and member, inventory basis and limitations, findings, verification gaps and failures in the report and requested review log. Preserve available diagnostics even when another assignment fails. Keep existing final readiness and reviewer ID markers parseable.
- **external_integrations** — Operators see the selected provider’s assessments and supporting evidence in the consolidated report. Readiness waits for all required results. If a provider is unavailable, times out, is interrupted or returns an invalid assessment, the operator sees which assignment failed and cannot sign off.

## Context

A historical review of four PRs found 76 of 92 later priority comments attached to lines unchanged since the previous sampled head. Anchor age alone cannot establish defect age. In one case a reviewed optimization covered manual reminders while LinkedIn write validation still loaded full histories. In another, service tests passed while onboarding waited for a suspended Restore despite an independent grant.

Single-repository review currently combines an implementation assessment with a conditional documentation pass. Workspaces already distribute implementation work by changed member, share a conditional documentation pass and coordinate the result. The current gate binds approval to reviewed inputs.

## Edge Cases

- At activation, record each changed repository’s HEAD commit once for that execution. Until a PR is known, compare the current checkout against that commit. Keep using it for direct-to-trunk work. Earlier commits are outside this initial inventory, but reviewers still follow the brief into relevant pre-existing code. A clean tree never limits the assignment to the latest commit.
- When existing publication or catch-up operations create or discover a PR for that member and branch, retain its identity and actual target repository and branch, including release targets. For each subsequent review of an open PR, compute the merge base of the current member HEAD and the latest locally known target tip. Use that merge base for the cumulative inventory. Refresh the target when existing operations observe a retarget. Preserve the activation commit across publication, catch-up and retries. Once closure or merge is observed, retain the last resolved PR baseline for remaining verification so a merged target cannot erase the change.
- Include committed changes from the selected baseline through the current checkout, staged and unstaged edits, relevant untracked files, renames and deletions. Preserve existing workflow-state and ignore exclusions. Distinguish unrelated branch work from brief obligations. Show the selected baseline and its source per member. Review itself never fetches or queries GitHub.
- For legacy executions, missing commits, rewritten history or an unavailable PR merge base, disclose the gap, use the retained activation commit where usable and supplement with local history, workbook and repository evidence. Never silently assume trunk is the PR target. Block only when a material requirement cannot be assessed. Unrelated debt stays advisory.
- Use the existing readiness precedence. A blocked or incomplete required assessment prevents approval, actionable changes require work, and only complete ready assessments can yield ready. Preserve conflicting evidence and all material findings across roles. A ready majority cannot override a gap. A coordinator cannot rescue a failed prerequisite.
- Preserve existing target resolution, policy screens, provider compatibility checks, deadlines, cancellation and stale-snapshot protections. All assessments must concern the same target and reviewed state. A failed, superseded or stale attempt cannot reuse an earlier success.

## Behavioral Test Scenarios

1. In a disposable repository, activate on a branch containing a relevant earlier commit and an unrelated edit. Before a PR exists, verify that the inventory starts at activation and excludes earlier committed work. Check reviewer guidance still covers unchanged callers and missing requirements. Commit a feature, publish using a local test remote and fake PR service, then commit a fix elsewhere. With a clean tree, verify all three roles now see the cumulative changes from the PR target’s merge base, including both earlier branch edits as candidates. Preserve the original activation commit. A scripted assessment distinguishes the unrelated edit from an earlier defect.
2. Exercise an existing PR discovered during catch-up against a release branch, an updated target after a base merge, an observed retarget and a merged or closed PR. Verify the selected commit at each review, including the frozen baseline after closure. Test direct-to-trunk retries, mixed workspace members with different bases, pending staged, unstaged, untracked, renamed and deleted paths, and an older execution with unavailable history. Assert no review-time hosted lookup or fetch, disclosed fallback with adequate evidence and a blocked material gap when evidence is insufficient.
3. In disposable embedded and stealth Python library projects with no documentation obligation, check that the verification assignment receives the applicable CLI test checklist. Script a missing failure-path test finding from that role and ready results from the others. Prove independent parallel launches, one combined report retaining the finding and no sign-off. Require visual evidence only where the reviewed project or component mandates it. With mapped documentation, require existing page evidence and correction rules. A fresh ready run supports ordinary mark-clean and finish checks.
4. In a workspace with two changed members and a reference, expect six assignments and one coordinator within the concurrency bound. Include a clean member, root and component checklists sharing a file, reference-only evidence and a cross-member incompatibility. Omit a required checklist citation from one role while both siblings supply it. Verify the omission prevents approval. Separately show that complete member results cannot override a coordinator finding.
5. Mark a successful managed review clean and confirm eligibility with all other requirements met. Rerun on the same snapshot with one provider failure or supported timeout. Inspect gate status and verify that guarded finish cannot reuse the previous sign-off. Retry successfully and mark the fresh review clean to restore eligibility. Also exercise a non-ready result from each role, conflicting verdicts, malformed output, cancellation and a changed snapshot while work is queued or running. Verify attribution, no partial approval and coordinator suppression on prerequisite failure.
6. With and without documentation obligations, capture provider arguments for all three roles in ordinary and workspace reviews. Verify the default and a non-default implementation model, effort and tier across every role and the workspace coordinator, even with a different standalone architecture setting. Check invalid selection fails before launch or log modification. Verify standalone documentation and architecture policies, Claude overrides, incompatible workspace settings and ad hoc target isolation. Invocation, publication and finish require no new operator step.

## Non-Goals

No standalone pre-publication review, extra gate, new operator configuration, automatic publishing, live evaluation service or changes to PR automation, ad hoc objectives, brief review or standalone specialist commands.

## Open Questions

None.

## Accepted Assumptions / Risks

Parallel roles increase provider work per attempt. Use existing economical review selections and compact shared discovery evidence. Fewer iterations and lower total cost are hypotheses. Passing deterministic tests establishes orchestration and coverage obligations, not model accuracy.

## High-Level Implementation Notes

Discover changes locally without a hosted PR, GitHub request or remote refresh. Only the selected provider needs its usual access. Give each role an independent session and preserve the existing workspace coordinator.

Update the managed review policy in docs/documentation-map.md, docs/workspaces.md and docs/contact-surfaces.md together with affected configuration help and prompts. Preserve the existing task selection format and defaults without adding a setting.

The three perspectives share the existing workspace evidence duties in docs/workspaces.md under Coordinated implementation review. Each local reviewer independently accounts for the member’s repository and component instructions and applies every relevant checklist to each new or edited test scenario. Preserve separate evidence by member, scope, path and section, including the required explanation and line citations or justified inapplicability. Another role’s evidence cannot fill a gap. The coordinator retains reference-member duties.

Reuse the implementation review launcher, workspace assignment scheduler, prompt partials and receipt checks. Compute discovery evidence once per member and attempt. Keep the start record scoped to the execution in the resolved storage mode. Preserve existing review evidence obligations, including member-specific instructions, applicable test checklists, documentation inspection and workbook approval. Let the correctness role supply the primary single-repository review, with the combined result requiring all roles. Retain existing documentation proof when applicable and bind the complete set of member results to workspace approval.

Use installed CLI journeys in disposable projects and the structured provider fake for controlled results, launch overlap, failures and mutation during review. Exercise real local discovery with fixture histories. Verify semantic prompt obligations without pinning incidental wording. Update affected workflow, gate, workspace and testing guidance alongside rendered prompts.

## Acceptance Criteria

- Each member’s reported baseline follows activation, observed PR destination and closure independently. Committing or publishing a fix cannot reset review scope to that fix.
- Every managed implementation attempt assigns all three perspectives across the complete brief and current local state, including retries after commits. The same role contracts apply to each changed workspace member.
- The existing invocation produces one attributable result. Only complete, fresh independent approval supports the existing gate and guarded completion. No extra publication step or hosted discovery is required.
- Deterministic CLI tests cover the scenarios above, preserve storage and provider boundaries and pass repository verification.

## Review Checklist

- Check that earlier commits, omissions and unchanged consumers remain discoverable after a small fix.
- Check that role assignments preserve required evidence and that one failure or changed input cannot be hidden by another result.
- Check equivalent single-repository and workspace behavior, economical provider selection, compatibility and the absence of an additional review phase.
