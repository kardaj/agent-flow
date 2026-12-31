---
id: 0043-scope-and-coordinate-workspace-implementation-reviews
sequence: 43
slug: scope-and-coordinate-workspace-implementation-reviews
status: done
created_at: 2026-12-16T09:05:57+01:00
started_at: 2026-12-16T09:53:47+01:00
finished_at: 2026-12-17T13:27:38+01:00
branch: review-scalability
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

Make workspace implementation review scale to a change like `account-preview` through scoped document inspection and independent repository reviewers behind a single gate. Deliver both together in agent-flow.

## Desired Behavior

An implementation agent requests one review and receives one actionable assessment of the whole change. Each changed repository gets a fresh reviewer with enough context to assess its own implementation and tests. An independent coordinator verifies how the pieces work together. Adding a reference repository should cost the work needed to verify the assumptions that depend on it.

### Plan and inspect relevant evidence

Before launching reviewers, agent-flow assigns coverage using the explicit target when supplied, otherwise the existing current-brief or ad hoc objective rules, member roles and relationships, affected components, contact surfaces, final changes including untracked files, and applicable document mappings, instructions and checklists. Preserve legacy authority and explicit review jobs. A diff alone cannot establish scope.

Account for each candidate by member, path, reason and required coverage. Use full reading for applicable general standards and documents whose rules apply throughout, selected passages for bounded contracts, context for supporting evidence to consult as needed, and justified exclusion for unrelated material. Cover all changed documentation passages and their consequences, including affected guidance on untouched pages. Include shared rules and follow dependencies across member boundaries. Do not exclude a source solely because it is large, unchanged or lacks a matching keyword. When scope is uncertain, broaden inspection or report the specific gap. Reviewers can expand assignments and must cite what they actually verified. Keep unrelated inventories and exhaustive reading instructions out of scoped prompts, including shared workspace guidance.

For selected documents explicitly marked as OpenAPI, use `openapi-tools-cli` against the local specification. Discover relevant paths and inspect operations, inherited security and parameters, requests, responses, schemas and applicable transitive references. Cover shared or global changes wherever they affect consumers. Record the operations, components and rules checked. Structured inspection satisfies the assigned coverage. A path listing alone does not. Unmarked files receive ordinary scope-aware review even if they contain OpenAPI.

### Divide responsibility

Launch one independent read-only reviewer per workspace member with role `changed`, including members with no visible diff. Give each the common objective, its local obligations, applicable member and component guidance, relevant sibling contracts and execution evidence. Verify production decisions, tests, local acceptance criteria and applicable canonical rules. Inspect siblings as needed. Preserve the existing conditional independent documentation pass as one workspace assignment focused on changed documents and affected guidance. Preserve mechanical documentation checks and missing-base diagnostics.

After collecting the required assessments, an independent coordinator reviews the shared target, reports and supporting evidence. It verifies all reference members against their impact notes, assumptions and actual dependencies, including members without configuration. It checks cross-repository compatibility, sibling-clone verification, end-to-end scenarios, landing order when relevant, shared acceptance criteria, workbook and artifact evidence, and coverage across assignments. It inspects source directly where needed without repeating complete local reviews. Every obligation needs an owner and evidence or an explicit gap.

Consolidate duplicates without losing distinct evidence or blocking findings. A blocker must identify the applicable requirement, concrete impact on this change, evidence and smallest correction. Include pre-existing problems that prevent acceptance or create a material unresolved contract conflict. Keep unrelated legacy issues and explicitly superseded plans advisory unless the target requires their maintenance. Do not make a speculative documentation concern a release condition.

### Decide readiness

Agent-flow enforces completeness independently of the coordinator's prose. Missing or incomplete required inspection blocks readiness. Otherwise any required assessment needing work prevents approval. Only complete, ready assessments including the coordinator on the same unchanged snapshot permit one ready result. The coordinator cannot waive a blocker. Preserve the separate mark-clean step and invalidate stale evidence across the entire workspace, including references.

## Critical Contact Surfaces

### public_api

The implementation agent continues to run `agent-flow agent --workspace <id> review implementation` with the existing target, provider override and output options. It receives one consolidated report with member-qualified evidence, one final readiness and one review agent ID from the coordinator for the existing gate commands on a completed review. No assignment management, extra commands or per-member signoffs. Preserve existing exit and error conventions. A failed launch, invalid assessment, missing required identity or stale snapshot cannot supply usable approval. The existing review prompt command must describe the scoped obligations consistently.

If a workspace implementation rerun fails, is interrupted or returns anything other than `ready`, invalidate the previous approval for that workspace and target even on an identical snapshot. This includes provider outages. Gate status must show that fresh review is required. Reject reuse of the earlier reviewer ID or receipt for `mark-clean`, and block `finish` and gate-dependent agent publication until a new ready review is recorded. Preserve existing operator publication rules.

### configuration

Authors can add `format = "openapi"` alongside a required role and optional label in root or component documentation rules, including globs. Preserve it in resolved documentation map entries and selected evidence. It grants no authority and changes no selection by itself. Omission preserves existing configuration. Reject other values, invalid types, format on exclusions and conflicting overlapping formats under existing validation rules. Exact mappings replace globs. No content or filename inference and no mandatory migration.

Configured changed members must agree on the review provider unless `--agent` selects one for the entire invocation. The override changes only the provider. Its command, arguments, model and reasoning effort must agree across configured changed members. Reject conflicts before launching any reviewer. Reference members do not select the provider. Use workspace defaults when no changed member is configured. Preserve the dedicated Codex documentation policy.

Each assignment, including the coordinator, has a one-hour deadline from process launch. Operators may override it with `AGENT_FLOW_WORKSPACE_REVIEW_TIMEOUT_SECONDS`, a positive whole number of seconds within the platform timeout limit. Reject invalid values before provider launch with a diagnostic naming the setting. Stop and reap timed-out providers, report the affected scope and withhold approval.

### packaging

Users installing agent-flow through the existing distribution receive the scoped reviewer and coordinator prompts with the package. No separate installation is required to run an unmarked project. If a required prompt is missing, review fails with a diagnostic identifying the missing asset and no approval.

### external_integrations

The operator's configured review provider, model and reasoning policies and existing provider override apply to the independent calls. Run at most two assignments concurrently per invocation. A slow assignment delays signoff. Surface provider failures or timeouts with the affected scope. Provider failures prevent approval. Never switch providers automatically.

### observability

An operator reading the existing output log can identify each assignment, its scope, coverage, findings and failures, including incomplete work. Preserve complete available reviewer output, keep concurrent reports distinguishable and retain existing output path protections. The implementation agent acts on one consolidated result.

## Context

Workspace reviews currently supply all configured authorities to one implementation reviewer. The conditional documentation pass already selects affected evidence. In `account-preview`, two implementation members share a workspace with three references. One reference member's two specifications total 20,323 lines. Rounds 22–24 reported incomplete mandatory reading. Round 24 also questioned a linked historical plan whose maintenance obligation was uncertain. Existing documentation mappings can identify a behavior reference without specifying how to read it.

## Edge Cases

- Identical relative paths in different clones must retain separate ownership. Missing member guidance must be disclosed. Inspect available evidence and distinguish absent optional context from an unverifiable required contract.
- A reference without local edits can still depend on a changed contract. Verify both sides even when local reviewers agree. Respect reference read-only status and existing exclusions for member workflow files.
- Preserve the existing distinction between an unavailable comparison base and a verified empty diff. Never treat missing discovery evidence as an empty successful review.
- Changes during any assignment or before marking clean, including changes to the target, member configuration or a reference checkout, must not allow stale approval. A failed rerun must not yield a new clean receipt.

## Behavioral Test Scenarios

1. Exercise an installed CLI in a temporary workspace with two changed members and three references. Capture independent provider inputs and results. Verify two local assessments, a conditional documentation assessment, a final coordinator and at most two concurrent calls. Check one report, one coordinator identity and successful mark-clean and freshness for the same target.
2. Model distinct caller and viewed IDs, local ownership versus authentication ID, an unmodified sibling consumer and two future UI assumptions. Require focused reference evidence and applicable sibling tests. A consumer incompatibility caught only by the coordinator prevents readiness despite locally ready results. An unrelated endpoint or historical plan cannot create a mandatory full read.
3. Exercise marked and unmarked specs, selected and excluded components, shared security changes, transitive and recursive references and a missing tool. Check bounded instructions only for selected marked documents, fallback evidence and blocking incomplete coverage. Verify root and component map output, exact overrides, invalid formats, exclusions, conflicting globs and legacy configurations.
4. Exercise a workspace without a documentation trigger, one with an unconfigured member, an explicit target overriding unrelated current work, untracked source, changed guidance and missing base. Check assignments and limitations, including no duplicate documentation pass. Include a changed member with a clean checkout and no diff against its base. Assert it still receives a local reviewer.
5. Supply duplicate findings, a material pre-existing conflict, an unrelated advisory and a ready coordinator despite a local blocker. Verify consolidation, blocker precedence and refusal to mark clean. Repeat with incomplete inspection, missing or malformed responses, timeout and missing identity. Verify actionable diagnostics and protected logs. After a ready review, repeat on the same snapshot with a provider launch failure and separately a nonzero exit. Verify neither failure launches another provider. Neither failure may issue a new ready receipt or allow the previous receipt to authorize a new mark-clean.
6. Mutate a reference or target during review and after approval before recording. Verify stale rejection with and without a documentation pass. Preserve existing embedded workflow exclusions, stealth isolation, single-repository review flow and exhaustive alignment coverage.

7. Start each case with a recorded fresh workspace implementation gate. Rerun on the same target and snapshot with a launch failure, nonzero exit, interruption, timeout, blocked inspection or `needs work`. Verify non-fresh status, rejection of the old approval, and refusal to finish or publish through the agent. Verify recovery only after a new ready review and successful mark-clean. Exercise both presence and absence of the documentation pass.

8. Verify provider selection across assignments, including a provider override, conflicting providers and mismatched settings. Confirm reference settings cannot override changed-member policy. Exercise an invalid deadline and a stalled provider with a short deadline. Check that invalid configuration prevents launch and that a timeout leaves no running reviewer or usable approval.

## Non-Goals

Cross-round reuse, incremental invalidation, automatic retries, splitting large individual repositories further, mandatory reviewers per reference, changes to the OpenAPI tool or external project configs, and changes to standalone alignment, brief review or single-repository orchestration. Do not modify or certify the motivating workspace.

## Open Questions

None.

## Accepted Assumptions / Risks

The provider-free scenarios verify assignment scope, prompt content, orchestration and gate enforcement. They do not establish equivalent live model quality. Evaluate the configured model on a representative workload before making that claim.

Two concurrent assignments bound provider load but can increase elapsed time. Each run starts fresh. Existing maps benefit from scoping immediately and require explicit opt-in for specialized inspection.

## High-Level Implementation Notes

Keep scheduling, snapshot checks and verdict enforcement in agent-flow. Use the existing configured provider adapters, separate canned read-only prompts, structured assessment validation and machine-local gate evidence. No reviewer spawns agents, edits files or marks gates. Keep test doubles at the provider boundary. Update configuration help, documentation map, `docs/contact-surfaces.md`, workspace and prompt guidance together. Preserve full workspace fingerprinting independently of reading scope. Only selected marked specifications trigger CLI guidance. Disclose fallback inspection and block signoff on unresolved required evidence. In the canned guidance make the approved exception to CLI use explicit. Start with the managed CLI. If reference expansion fails, try `--no-resolve-refs` and trace dependencies manually. Permit equivalent targeted inspection only when the tool is unavailable or insufficient and the applicable runtime instructions permit it. If inspection is prohibited and required coverage remains unresolved, report the gap.

## Acceptance Criteria

- A two-implementation, three-reference workspace can pass with complete scoped evidence and no exhaustive read of unrelated reference material. Each changed member receives a separate review context.
- Applicable OpenAPI contracts can be verified precisely with the approved fallback. Existing unmarked projects gain no tooling dependency.
- One invocation and one existing gate lifecycle cover every required assessment. Incomplete, conflicting, failed or stale evidence cannot be converted into a clean gate.
- The documented test scenarios pass through the repository's verification workflow without live providers or access to the motivating workspace.
- `docs/contact-surfaces.md` describes the shipped workspace review flow, including consolidated readiness and provider failures.

## Review Checklist

- Trace each shared obligation to evidence, including cross-member behavior that local approvals alone cannot prove.
- Check every rendered prompt for accidental full-inventory requirements and misplaced tooling guidance.
- Verify provider isolation, concurrency, diagnostics, consolidated readiness, identity binding and stale gate protection.
