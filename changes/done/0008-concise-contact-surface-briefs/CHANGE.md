---
id: 0008-concise-contact-surface-briefs
sequence: 8
slug: concise-contact-surface-briefs
status: done
created_at: 2026-07-03T14:16:29+02:00
started_at: 2026-07-03T14:30:38+02:00
finished_at: 2026-07-03T14:36:46+02:00
branch: change/0008-concise-contact-surface-briefs
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - tests
---
# Change Brief

## Request

Tune the contact-surface brief guidance added in `0007-contact-surface-contracts` so clarification agents produce concise, readable, idiomatic implementation briefs. The guidance should preserve implementation sufficiency while avoiding checklist-driven minutia in surfaces such as auth, permissions, and configuration.

## Desired Behavior

Clarify and review-brief prompts should frame contact-surface detail as a proportionality judgment: spend detail where ambiguity is expensive, and stay compact where the contract is simple or conventional.

Briefs should still put material implementation contracts under `Critical Contact Surfaces`, but they should not read like every surface is a form with mandatory boilerplate fields. Endpoint auth should usually be expressible as a concise `access:` bullet naming allowed principals and required permissions. Configuration should usually be expressible as compact bullets naming the setting or config surface plus the value/default/consumer details that materially affect implementation or deployment. Expanded auth/permissions or configuration subsections should be reserved for changes where those details are themselves behaviorally important.

The normal clarification loop should remain a single-clarifier loop with one independent brief-review gate per iteration. Multiple subagents may be used as a local prompt-calibration technique when changing the workflow prompts, but they should not become a required gate for ordinary brief clarification.

When the independent brief reviewer reports `ready`, the clarification owner must record a clean brief-review gate for the exact brief path and reviewer id, then verify the gate status is `QUALITY_GATE_FRESH` before saying `Clarification Complete`. The reviewer remains read-only and must not mark gate readiness itself.

The review-brief prompt should reject underspecified briefs and may flag over-specified briefs when repeated checklist labels obscure the material contract. A reviewer should not mark a brief `needs clarification` merely because a compact contact-surface bullet omits obvious denied principals, allowed values, consumers, migration notes, or bypasses that do not affect implementation, tests, operations, or compatibility.

## Critical Contact Surfaces

### Public API

- Generated `<project-root>/prompts/agent-flow-clarify.md`
  - purpose: guide clarification agents toward proportional, concise contact-surface contracts.
  - inputs: unchanged project config, enabled surfaces, canonical docs, current user request, and pointed-at brief.
  - outputs: unchanged prompt file path and response headings; prompt text now prefers compact contract bullets for simple auth/permissions/configuration cases and makes the final gate mark-clean/status check explicit.
  - errors: no new CLI errors.
  - compatibility: no command or prompt path changes; existing briefs remain readable.
  - side effects: future clarification sessions produce less boilerplate when detail is not material and leave ready briefs mechanically fresh.

- Generated `<project-root>/prompts/agent-flow-review-brief.md`
  - purpose: guide the read-only brief reviewer to evaluate both implementation sufficiency and scanability.
  - inputs: unchanged brief path and mechanical validation command.
  - outputs: unchanged `Brief Findings`, `Clarification Questions To Ask`, and `Readiness` headings.
  - errors: no new CLI errors.
  - compatibility: review readiness values remain `ready`, `needs clarification`, and `conflicted`.
  - side effects: future brief-review gates may flag both material underspecification and materially harmful over-specification.

### Packaging

- `agent_flow/assets/templates/prompts/clarify.md.j2`
  - dependencies: no new runtime or packaging dependencies.
  - entrypoints/scripts: consumed by existing prompt rendering and `.agent-flow/cli.sh sync`; no new CLI entrypoint.
  - contract: replace rigid auth/permissions/configuration checklist wording with proportional guidance that prefers compact bullets unless the details change behavior, tests, operations, or compatibility.
  - generated assets: refreshed `<project-root>/prompts/agent-flow-clarify.md` after `.agent-flow/cli.sh sync`.
  - compatibility constraints: preserve authoritative mechanics, enabled-surface rendering, notation guide, clarification-loop headings, reviewer read-only boundary, and the single independent brief-review gate requirement.
  - release/backward-compatibility expectations: prompt path and response headings remain unchanged; behavior changes only future clarification guidance.
  - side effects: future owner agents should call `agent gate mark-clean` and `agent gate status` after a ready review.

- `agent_flow/assets/templates/prompts/review-brief.md.j2`
  - dependencies: no new runtime or packaging dependencies.
  - entrypoints/scripts: consumed by existing prompt rendering and `.agent-flow/cli.sh sync`; no new CLI entrypoint.
  - contract: review touched surfaces for material sufficiency without requiring boilerplate labels for simple auth/permissions/configuration; allow over-specification findings when minutia makes the actionable contract harder to find.
  - generated assets: refreshed `<project-root>/prompts/agent-flow-review-brief.md` after `.agent-flow/cli.sh sync`.
  - compatibility constraints: preserve read-only gate rules, mechanical validation instruction, output headings, and readiness values.
  - release/backward-compatibility expectations: prompt path, output headings, and readiness values remain unchanged; stricter over-specification guidance affects future brief reviews only.
  - side effects: none beyond generated prompt text.

### Tests

- prompt rendering tests
  - behavior: rendered clarify and review-brief prompts include a proportionality rule for contact-surface detail.
  - behavior: rendered clarify prompt instructs the owner agent to mark the brief-review gate clean after a ready independent review, then verify freshness.
  - fixture/fake boundary: initialize throwaway projects and inspect generated prompt text.
  - command/gate expectation: run focused tests through `uv run --active`.
  - material negative cases: prompts must not require expanded denied principals, bypasses, or full configuration metadata for straightforward cases.

- review prompt contract tests
  - behavior: review prompt still rejects missing or materially underspecified touched surfaces.
  - behavior: review prompt allows compact auth/config bullets when they remove implementation ambiguity.
  - behavior: review prompt can identify over-specification when repeated labels obscure material behavior.
  - fixture/fake boundary: assert rendered prompt text rather than spawning a model.
  - command/gate expectation: run focused tests through `uv run --active`.
  - material negative cases: existing output headings and readiness values remain unchanged.

- optional local prompt-calibration exercise
  - behavior: when tuning this prompt manually, compare old and new prompt outputs with multiple clarifier/reviewer/readability subagents to confirm concise briefs remain implementable.
  - fixture/fake boundary: use representative sample requests, including simple endpoint auth, simple Celery routing/config, persistence-heavy schema changes, and mixed API/background-job changes.
  - command/gate expectation: this is an implementation aid, not a required test or normal clarification gate.
  - material negative cases: do not make multiple review agents mandatory for every clarification loop.

- gate freshness recording tests
  - behavior: rendered clarify prompt makes the owner responsible for recording a clean gate with `brief-review`, the exact target brief, reviewer id, and `ready` readiness after an independent reviewer returns ready.
  - behavior: rendered clarify prompt tells the owner to check `agent gate status` for `QUALITY_GATE_FRESH` before reporting `Clarification Complete`.
  - fixture/fake boundary: assert rendered prompt text; existing workflow tests already cover hash-based gate freshness mechanics.
  - command/gate expectation: run focused tests through `uv run --active`.
  - material negative cases: reviewer prompt must remain read-only and must not instruct the reviewer to mark gates clean.

## Context

The previous contact-surface-contracts change made briefs more explicit, but its auth/permissions and configuration wording encourages long nested checklists even when a concise sentence would carry the whole contract. Examples from downstream usage showed sections such as `auth / permissions` enumerating allowed principals, denied principals, bypasses, and error behavior for every endpoint group, and configuration sections repeating `location`, `type`, `default`, `allowed values`, `migration/backward-compatibility behavior`, and `consumers` for straightforward Celery routing and setting changes.

That verbosity undermines the goal of the brief: a senior implementation agent should be able to scan the contract quickly and see the decisions it must not invent. The prompt should continue to require precision for high-risk surfaces such as API request/response shapes, persistence schemas, background job execution semantics, and external integration failure behavior. It should stop implying that every auth or configuration detail needs a full mini-spec when project defaults or the local context make the omitted details obvious.

## Edge Cases

- Auth changes that introduce a new principal type, bypass, reusable policy, permission model, or nonstandard error behavior still need expanded detail.
- Configuration changes that affect deployment, backward compatibility, migration, runtime ownership, or multiple consumers still need enough detail to implement safely.
- API request/response shapes, persistence columns/foreign keys/constraints/indexes/lifecycle, and background job trigger/queue/idempotency/concurrency/transaction/retry/cancellation behavior should remain detailed when touched.
- A brief should not be penalized for compact auth or configuration bullets when those bullets state the allowed access, required permission, key value/default, and material operational constraint.
- A brief should still fail review if compact wording hides material ambiguity.
- Multiple subagents used for prompt calibration should not change the normal clarification-loop contract or the configured quality-gate requirement.
- A ready reviewer result alone is not a fresh gate; the owner must record and verify freshness against the current brief hash.
- If the brief changes after a ready review or after `mark-clean`, the gate must become stale and the owner must rerun review before claiming completion.
- Generated prompt files should be refreshed through `.agent-flow/cli.sh sync`; durable changes belong in packaged templates or supported configuration hooks, not hand edits to generated prompts.

## Behavioral Test Scenarios

- Rendering the clarify prompt describes proportional contact-surface detail and says to spend detail where ambiguity is expensive.
- Rendering the clarify prompt says endpoint auth can usually be a concise `access:` bullet naming allowed principals and required permissions.
- Rendering the clarify prompt says expanded denied principals, bypasses, and exact error behavior are only needed when nonstandard or material.
- Rendering the clarify prompt says configuration contracts should name the setting/config surface plus value/default/consumer details only when those facts materially affect implementation, deployment, compatibility, or tests.
- Rendering the clarify prompt preserves the existing clarification loop: one independent read-only brief-review gate per iteration.
- Rendering the clarify prompt says that after the independent reviewer returns `ready`, the owner agent records the clean `brief-review` gate for the target brief and reviewer id.
- Rendering the clarify prompt says the owner must verify `agent gate status` reports `QUALITY_GATE_FRESH` before `Clarification Complete`.
- Rendering the review-brief prompt continues to say the reviewer must not edit files, implement fixes, mark gates clean, or spawn further agents.
- Rendering the review-brief prompt says compact auth/config bullets are acceptable when they remove implementation ambiguity.
- Rendering the review-brief prompt still says missing or materially underspecified touched surfaces require `needs clarification`.
- Rendering the review-brief prompt allows findings for over-specification when repeated checklist labels obscure the actionable contract.
- Syncing project prompts after template changes refreshes generated prompt files with the new proportionality guidance.

## Non-Goals

- Do not remove `Critical Contact Surfaces`.
- Do not make briefs vague or prose-only.
- Do not weaken precision requirements for materially complex API, persistence, background job, or external integration contracts.
- Do not add a mandatory multi-agent A/B evaluation step to the ordinary clarification loop.
- Do not let the read-only reviewer mark gate readiness or mutate workflow state.
- Do not implement semantic parsing that scores verbosity or readability mechanically.
- Do not hand-edit generated prompt files as the durable source.

## Open Questions

None.

## Accepted Assumptions / Risks

- Concision is valuable only when it preserves the decisions an implementation agent must not invent.
- The review agent can apply judgment to over-specification without a mechanical word-count or bullet-depth threshold.
- The prompt should use examples or compact wording rather than a new configuration schema for verbosity policy.
- Local multi-agent prompt calibration is useful for validating this tuning, but making it mandatory would slow normal workflow without enough benefit.
- Gate freshness is the owner agent's responsibility because the owner can ensure the ready review applies to the final brief path and current target hash.
- Prompt-template packaging changes use existing rendering and sync paths, add no dependencies, and preserve generated prompt paths/headings for compatibility.

## High-Level Implementation Notes

- Update `agent_flow/assets/templates/prompts/clarify.md.j2` and `agent_flow/assets/templates/prompts/review-brief.md.j2`.
- Keep the existing contact-surface notation guide.
- Replace the current rigid `auth`/`permissions` rule with guidance that prefers concise endpoint-level `access:` bullets for ordinary cases and expanded subsections only for material or nonstandard policy behavior.
- Replace the current rigid `configuration` rule with guidance that names material config facts without requiring every label for straightforward settings.
- Add review guidance that both underspecified and over-specified briefs can be findings when they affect implementation correctness or scanability.
- Add clarify-loop guidance that after a ready review the owner records the gate with `.agent-flow/cli.sh agent gate mark-clean --gate brief-review --target <brief> --review-agent-id <review-agent-id> --readiness ready`, then verifies `.agent-flow/cli.sh agent gate status --gate brief-review --target <brief>` reports `QUALITY_GATE_FRESH`.
- Preserve the review-brief prompt's read-only rule: the reviewer reports readiness but does not mark gates clean.
- Run `.agent-flow/cli.sh sync` after durable template changes.
- Update focused prompt rendering tests in `tests/test_workflow.py`.
- Run `uv run --active black` and `uv run --active ruff check --fix` after Python edits.

## Acceptance Criteria

- Clarify prompt guidance explicitly prioritizes concise, readable, proportional contact-surface contracts.
- Clarify prompt guidance allows concise endpoint `access:` bullets for ordinary auth/permission rules.
- Clarify prompt guidance allows compact configuration bullets for straightforward settings, routes, imports, and worker configuration.
- Review-brief prompt guidance does not require full auth/config checklist labels when compact wording is sufficient.
- Review-brief prompt guidance still requires `needs clarification` for materially underspecified touched surfaces.
- Review-brief prompt guidance can flag harmful over-specification that obscures the material contract.
- The ordinary clarify loop still requires one independent read-only brief-review gate per iteration, not multiple review agents.
- The clarify prompt makes the owner responsible for recording and verifying a fresh gate after the independent reviewer reports `ready`.
- The review-brief prompt keeps reviewers read-only and does not ask them to record freshness.
- Generated prompt files are refreshed through `.agent-flow/cli.sh sync`.
- Focused tests and required formatting/linting pass.

## Review Checklist

- The prompt changes preserve implementation sufficiency.
- The prompt changes make auth/permissions and configuration contracts more concise for ordinary cases.
- High-risk surfaces still have enough required detail to prevent implementation invention.
- The normal clarify quality-gate loop remains unchanged.
- The final freshness step is explicit and remains owned by the clarifier, not the reviewer.
- Optional multi-agent calibration is documented only as a prompt-tuning aid.
