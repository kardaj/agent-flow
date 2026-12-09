---
id: 0009-bluf-readable-briefs
sequence: 9
slug: bluf-readable-briefs
status: done
created_at: 2026-07-03T16:53:39+02:00
started_at: 2026-07-03T17:06:16+02:00
finished_at: 2026-07-03T17:17:59+02:00
branch: change/0009-bluf-readable-briefs
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - tests
---
# Change Brief

## Request

Make Change Brief guidance and review stricter about human readability. A brief should lead with a plain-English bottom line in `Desired Behavior`, grounded in the project's concepts, then use `Critical Contact Surfaces` for the implementation contracts an agent must not invent. The review agent should treat needless repetition and hard-to-scan writing as quality issues when they make the requested change harder to understand or implement.

## Desired Behavior

Briefs should be understandable to a human before they become detailed contracts. The first sentences of `Desired Behavior` should be BLUF-style plain English: state what changes, why it matters in the project, and the practical outcome before moving into supporting detail.

`Critical Contact Surfaces` should remain the durable place for material contracts about public APIs, packaging, configuration, observability, tests, and other enabled surfaces. It is acceptable for contact-surface bullets to repeat a key fact when the expected contract shape needs that fact in context. The same explanation should not be scattered across many narrative sections and then repeated again under contact surfaces without adding implementation-contract value.

The brief review prompt should keep rejecting underspecified briefs, but it should also ask the reviewer to flag briefs whose repetition, checklist phrasing, or duplicated narrative makes the actionable contract difficult to find. This is a readability and implementation-clarity judgment, not a mechanical word-count, section-count, or anti-repetition rule.

## Critical Contact Surfaces

### Public API

- Generated `<project-root>/prompts/agent-flow-clarify.md`
  - purpose: guide clarification agents to write BLUF-style, human-readable briefs before contact-surface contract detail.
  - inputs: unchanged user request, pointed-at brief when present, workflow state, canonical docs, enabled contact surfaces, and relevant code/tests.
  - outputs: unchanged prompt path and response headings; prompt text now says `Desired Behavior` should begin with plain-English bottom-line sentences grounded in project concepts.
  - errors: no new CLI errors.
  - compatibility: no command shape, prompt path, or response heading changes.
  - side effects: future clarification sessions should produce briefs with less scattered explanation and clearer separation between narrative and contracts.

- Generated `<project-root>/prompts/agent-flow-review-brief.md`
  - purpose: guide the independent read-only reviewer to evaluate readability, brevity, and repetition as part of implementation clarity.
  - inputs: unchanged brief path and mechanical validation command.
  - outputs: unchanged `Brief Findings`, `Clarification Questions To Ask`, and `Readiness` headings; findings may now cite hard-to-scan repetition when it obscures the material contract.
  - errors: no new CLI errors.
  - compatibility: readiness values remain `ready`, `needs clarification`, and `conflicted`.
  - side effects: future review gates can reject briefs that bury the bottom line or scatter duplicated explanation across sections.

### Packaging

- `agent_flow/assets/templates/prompts/clarify.md.j2`
  - dependencies: no new runtime or packaging dependencies.
  - entrypoints/scripts: consumed by existing prompt rendering and `.agent-flow/cli.sh sync`; no new CLI entrypoint.
  - generated assets: refreshed `<project-root>/prompts/agent-flow-clarify.md` after sync.
  - compatibility constraints: preserve authoritative mechanics, contact-surface notation, clarification-loop headings, and the configured independent brief-review gate.
  - release/backward-compatibility expectations: generated prompt wording changes future clarification behavior only; existing briefs remain readable.
  - contract: add guidance that the first sentences of `Desired Behavior` should be BLUF-style plain English and that narrative sections should explain the change without duplicating contact-surface contract detail.

- `agent_flow/assets/templates/prompts/review-brief.md.j2`
  - dependencies: no new runtime or packaging dependencies.
  - entrypoints/scripts: consumed by existing prompt rendering and `.agent-flow/cli.sh sync`; no new CLI entrypoint.
  - generated assets: refreshed `<project-root>/prompts/agent-flow-review-brief.md` after sync.
  - compatibility constraints: preserve read-only reviewer rules, mechanical validation instruction, output headings, and readiness values.
  - release/backward-compatibility expectations: stricter readability review applies to future brief gates only.
  - contract: instruct reviewers to flag material repetition, duplicated narrative, and missing BLUF when those issues make the change or contact-surface contract hard to understand.

### Tests

- prompt rendering tests
  - behavior: rendered clarify prompt says `Desired Behavior` should start with BLUF-style plain-English sentences grounded in project concepts.
  - behavior: rendered clarify prompt says `Critical Contact Surfaces` should carry implementation contracts rather than repeated narrative.
  - fixture/fake boundary: initialize throwaway projects and inspect generated prompt text.
  - command/gate expectation: run focused tests through `uv run --active`.
  - material negative cases: prompt must not add a new required `Bottom Line` section or change the existing response headings.

- review prompt contract tests
  - behavior: rendered review-brief prompt tells reviewers to evaluate brevity, repetition, and scanability when they affect implementation clarity.
  - behavior: rendered review-brief prompt allows repetition inside contact-surface bullets when the expected contract shape needs the fact in context.
  - behavior: rendered review-brief prompt still rejects missing or materially underspecified touched surfaces.
  - fixture/fake boundary: assert rendered prompt text rather than spawning a model.
  - command/gate expectation: run focused tests through `uv run --active`.
  - material negative cases: review prompt must not introduce a mechanical word-count threshold, ban all repetition, or weaken contact-surface sufficiency requirements.

## Context

Recent changes moved briefs toward explicit contact-surface contracts. `0007-contact-surface-contracts` added the nested contract shape so implementation agents do not invent API, packaging, configuration, or test behavior. `0008-concise-contact-surface-briefs` corrected the tendency for those contracts to become rigid checklists, especially for auth and configuration.

This change tunes the next layer: the brief should first communicate the change clearly to a human reader. Contact surfaces should then capture the compact implementation contract. The goal is not to remove detail, but to keep the bottom line visible and avoid repeating the same explanation across `Request`, `Desired Behavior`, `Context`, `Edge Cases`, and `Critical Contact Surfaces`.

## Edge Cases

- Contact-surface bullets may repeat a fact from the narrative when the fact is needed to make the contract self-contained.
- A brief should not fail review merely because a term appears in more than one section.
- A brief should fail review when duplicated prose or checklist labels make it hard to identify the requested behavior, accepted assumptions, or implementation contract.
- Persistence-heavy, API-heavy, or background-job-heavy changes may still need detailed contact-surface bullets; brevity must not hide field shapes, error behavior, idempotency, concurrency, or test expectations.
- The implementation should not add a new `Bottom Line` section to the default brief scaffold unless required by existing validation; the BLUF requirement belongs in how `Desired Behavior` is written.
- The reviewer remains read-only and should not edit, rewrite, mark gates clean, or spawn further agents.
- Generated prompt files should be refreshed through `.agent-flow/cli.sh sync`; durable changes belong in packaged templates or supported configuration hooks.

## Behavioral Test Scenarios

- Rendering the clarify prompt says a brief should lead with BLUF-style plain-English `Desired Behavior` sentences.
- Rendering the clarify prompt says the plain-English bottom line should be grounded in project concepts and explain the practical outcome.
- Rendering the clarify prompt says `Critical Contact Surfaces` should focus on implementation contracts rather than scattered narrative repetition.
- Rendering the clarify prompt preserves the existing output headings for unanswered clarification rounds and updated briefs.
- Rendering the review-brief prompt tells reviewers to flag repetition or duplicated narrative when it obscures the actionable contract.
- Rendering the review-brief prompt says repetition inside contact-surface bullets is acceptable when needed by the expected contract shape.
- Rendering the review-brief prompt continues to say materially underspecified touched surfaces require `needs clarification`.
- Rendering the review-brief prompt does not add word-count, bullet-count, or section-count thresholds.
- Syncing project prompts after template changes refreshes generated prompt files with the new BLUF/readability guidance.

## Non-Goals

- Do not add a new required `Bottom Line` section to the brief template.
- Do not remove `Critical Contact Surfaces`.
- Do not make briefs prose-only or weaken contact-surface contract requirements.
- Do not ban all repetition.
- Do not implement mechanical readability scoring, word-count thresholds, or duplicate-text detection.
- Do not change readiness values, review output headings, or the independent read-only gate mechanics.
- Do not hand-edit generated prompt files as the durable source.

## Open Questions

None.

## Accepted Assumptions / Risks

- `Desired Behavior` is the right place for the bottom line; adding a new section would create more structure without improving scanability.
- The reviewer can judge harmful repetition without a mechanical threshold.
- Some repetition is useful when a contact-surface bullet needs to be self-contained.
- Readability findings should stay tied to implementation clarity; purely stylistic preferences should not block a brief.
- This change affects future prompt behavior and does not require migrating completed briefs.

## High-Level Implementation Notes

- Update `agent_flow/assets/templates/prompts/clarify.md.j2` and `agent_flow/assets/templates/prompts/review-brief.md.j2`.
- Preserve the existing contact-surface notation and proportionality guidance from `0007` and `0008`.
- Add concise BLUF guidance near the top of the clarification prompt, before the detailed contact-surface contract shape.
- Add review guidance that readability, brevity, and repetition are material when they affect implementation clarity or hide the actionable contract.
- Run `.agent-flow/cli.sh sync` after durable template changes.
- Update focused prompt rendering tests in `tests/test_workflow.py`.
- Run `uv run --active black` and `uv run --active ruff check --fix` after Python edits.

## Acceptance Criteria

- Clarify prompt guidance says `Desired Behavior` should begin with BLUF-style plain-English sentences.
- Clarify prompt guidance says the bottom line should be grounded in project concepts and describe the practical outcome.
- Clarify prompt guidance keeps `Critical Contact Surfaces` as the place for material implementation contracts.
- Clarify prompt guidance discourages scattering the same explanation across many sections.
- Review-brief prompt guidance tells reviewers to evaluate brevity, repetition, and scanability when they affect implementation clarity.
- Review-brief prompt guidance allows necessary repetition inside contact-surface bullets.
- Review-brief prompt guidance still rejects materially underspecified touched surfaces.
- No new brief section, readiness value, review output heading, prompt path, or CLI command is introduced.
- Generated prompt files are refreshed through `.agent-flow/cli.sh sync`.
- Focused tests and required formatting/linting pass.

## Review Checklist

- The brief-writing guidance makes the human-readable bottom line easier to find.
- The review guidance can catch harmful repetition without banning useful contract repetition.
- Contact-surface precision remains intact for high-risk surfaces.
- The change preserves the existing independent read-only brief-review gate mechanics.
- The implementation stays scoped to prompt templates, generated prompts, and focused tests.
