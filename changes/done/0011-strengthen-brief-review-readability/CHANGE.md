---
id: 0011-strengthen-brief-review-readability
sequence: 11
slug: strengthen-brief-review-readability
status: done
created_at: 2026-07-07T10:26:21+02:00
started_at: 2026-07-07T10:31:48+02:00
finished_at: 2026-07-07T11:14:38+02:00
branch: change/0011-strengthen-brief-review-readability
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

Strengthen Change Brief clarification and review so already-reviewed briefs can be re-run through the clarify loop and have readability defects flagged as fixable findings. In particular, the brief reviewer should reject duplicated contract detail in narrative sections and dense inline field lists under contact surfaces, even when a previous brief-review gate record is already fresh for that target.

## Desired Behavior

When a user explicitly runs clarification on a pointed-at brief, agent-flow should treat that as a request for a new review pass, not as permission to skip review because an older `brief-review` gate is fresh. The clarify loop should inspect the current brief, ask or accept only material assumptions, update the same brief when fixes are clear, and run the configured independent read-only reviewer before claiming completion.

The reviewer should make readability findings actionable. If `Desired Behavior`, `Context`, or `Edge Cases` restate request fields, response fields, table columns, task retry schedules, queue routing, or other contact-surface contracts already available under `Critical Contact Surfaces`, the reviewer should report `needs clarification` and ask the clarify agent to move that detail into the contact surface while preserving only the human-readable implication in narrative sections.

Contact-surface contracts should remain precise but easier to review. Multi-field shapes under labels such as `request`, `response`, `columns`, `args`, and similar contract keys should use nested bullets, with one field or logical object member per bullet. Array or object response fields should put member fields under the parent field, such as `data_partitions: DataPartition[]`, rather than repeating `each DataPartition includes ...` for every member. Dense inline comma-separated backtick lists should be treated as a review issue because they make types, optionality, write semantics, and object boundaries hard to scan.

Persistence contract guidance should avoid over-nesting simple column facts. A column bullet may inline type, required/nullability, default, single-column foreign key, single-column uniqueness/check, and a simple single-column index marker. Only multi-column or table-level rules belong under `constraints`, and API/write semantics such as `readonly`, `server-set`, or `immutable after create` should stay under API/public API behavior unless storage directly enforces them.

## Critical Contact Surfaces

### Public API

- `.agent-flow/cli.sh clarify <brief>`
  - purpose: run a pointed-at clarification loop that can improve an existing brief, including one with a previously fresh `brief-review` gate.
  - inputs: `brief: string` resolving to an existing change brief by path, id, or slug.
  - outputs: unchanged launch behavior and status text; the rendered clarification prompt now tells the agent to perform a new review pass when the user explicitly asks to clarify a pointed-at brief.
  - errors: unchanged path resolution and validation errors.
  - compatibility: do not change command arguments, adapter selection, readiness values, or gate status states.
  - side effects: may update the pointed-at brief during the clarify loop; if the independent reviewer returns `ready`, the loop overwrites or refreshes the `brief-review` gate record for the current target hash through the existing `mark-clean` flow.

- Generated `<project-root>/prompts/agent-flow-clarify.md`
  - purpose: instruct clarification agents how to fix readability defects and rerun review for pointed-at briefs.
  - inputs: current workflow state, pointed-at brief when present, configured review prompt path, enabled contact surfaces, and relevant code/docs.
  - outputs: same required response headings; additional guidance that a fresh gate record is evidence of a past review, not a reason to skip a user-requested clarification/re-review pass.
  - errors: if the configured independent reviewer, model, reasoning effort, or spawning mechanism is unavailable, still report a blocker and do not claim `Clarification Complete`.
  - compatibility: preserve existing `Clarification Complete`, `Remaining Clarifications`, and unanswered clarification headings.
  - side effects: future clarify loops move duplicated contract detail out of narrative sections and rewrite dense contact-surface field lists as nested bullets when those fixes are clear from existing brief content; persistence examples keep single-column storage facts on the relevant column bullet and reserve `constraints` for multi-column or table-level rules.

- Generated `<project-root>/prompts/agent-flow-review-brief.md`
  - purpose: make the independent read-only reviewer flag the readability issues described in this brief as material implementation-clarity findings.
  - inputs: unchanged target brief and mechanical validation command.
  - outputs:
    - `Brief Findings`: includes material findings for duplicated contract prose in narrative sections.
    - `Brief Findings`: includes material findings for dense inline multi-field `request`, `response`, `columns`, `args`, or equivalent shapes.
    - `Brief Findings`: includes material findings for hard-to-scan repeated object-member phrasing such as many sibling `each DataPartition includes ...` bullets when a nested parent-field shape would preserve the same contract more clearly.
    - `Brief Findings`: does not reject a persistence column bullet merely because it inlines simple single-column facts such as `owner_id: UUID, required, fk -> users.id on delete restrict, indexed`.
    - `Clarification Questions To Ask`: asks focused questions only when moving or restructuring detail would change behavior; otherwise recommends a fix the clarify agent can apply.
    - `Readiness`: `needs clarification` when either issue obscures the actionable contract.
  - errors: no new readiness values or CLI errors.
  - compatibility: preserve read-only reviewer rules and existing output headings.
  - side effects: none; reviewer remains read-only.

### Packaging

- `agent_flow/assets/templates/prompts/clarify.md.j2`
  - dependencies: no new runtime dependency.
  - entrypoints/scripts: consumed by `.agent-flow/cli.sh sync` and prompt rendering.
  - generated assets: refreshes project-local `<project-root>/prompts/agent-flow-clarify.md`.
  - compatibility constraints: preserve configured brief-review prompt path, independent reviewer requirements, gate mark-clean/status commands, and existing response headings.
  - release/backward-compatibility expectations: affects future clarify sessions only; existing briefs remain valid until re-reviewed or edited.

- `agent_flow/assets/templates/prompts/review-brief.md.j2`
  - dependencies: no new runtime dependency.
  - entrypoints/scripts: consumed by `.agent-flow/cli.sh sync` and prompt rendering.
  - generated assets: refreshes project-local `<project-root>/prompts/agent-flow-review-brief.md`.
  - compatibility constraints: preserve read-only review contract, readiness values, and output headings.
  - release/backward-compatibility expectations: stricter reviewer behavior applies when the review gate is next run; it does not invalidate gate records mechanically without a new review pass or target hash change.

### Configuration

- `[brief_review].prompt_path`
  - location: `agent-flow.config`.
  - type: project-relative path.
  - default: `<project-root>/prompts/agent-flow-review-brief.md`.
  - allowed values: existing supported prompt path values.
  - migration behavior: no config key or default changes.
  - ownership: durable prompt behavior remains in packaged templates and generated project prompts, not in ad hoc reviewer instructions.
  - consumers: `clarify` prompt text and independent brief-review gate.

### Tests

- prompt rendering tests
  - behavior under test: rendered clarify prompt says explicit pointed-at clarification must run a new review pass even if the previous `brief-review` gate is fresh.
  - behavior under test: rendered clarify prompt says duplicated contract details should be moved from narrative sections to `Critical Contact Surfaces` when the fix is clear from existing brief content.
  - behavior under test: rendered clarify prompt says persistence columns may inline simple single-column storage facts while multi-column or table-level rules belong under `constraints`.
  - fixture/fake boundary: initialize throwaway projects and inspect generated prompt text.
  - command or gate expectation: run focused tests through `uv run --active`.
  - material negative cases: prompt must not add new response headings, readiness values, or gate states.

- review prompt contract tests
  - behavior under test: rendered review-brief prompt tells reviewers to return `needs clarification` when narrative sections duplicate contact-surface contracts such as endpoint fields, response fields, table columns, queue routing, retry schedules, or test matrices.
  - behavior under test: rendered review-brief prompt tells reviewers to return `needs clarification` when multi-field `request`, `response`, `columns`, `args`, or equivalent contract shapes are compressed into dense inline comma-separated lists.
  - behavior under test: rendered review-brief prompt tells reviewers to prefer nested object-member bullets under array or object response fields over repeated sibling bullets such as `each DataPartition includes ...`.
  - behavior under test: rendered review-brief prompt tells reviewers not to reject persistence column bullets that inline simple single-column storage facts, including a single-column foreign key or index marker.
  - behavior under test: rendered review-brief prompt tells reviewers that API/write semantics such as `readonly`, `server-set`, and `immutable after create` belong outside persistence unless storage directly enforces them.
  - behavior under test: rendered review-brief prompt instructs reviewers to distinguish clear restructuring fixes from questions that require new user input.
  - fixture/fake boundary: assert rendered prompt text rather than spawning a model.
  - command or gate expectation: run focused tests through `uv run --active`.
  - material negative cases: review prompt must not ban all repetition, reject compact single-field bullets, require JSON examples, or weaken required contact-surface precision.

## Context

Recent completed changes improved brief structure in two steps. `0007-contact-surface-contracts` established `Critical Contact Surfaces` as the durable place for nested implementation contracts. `0009-bluf-readable-briefs` made `Desired Behavior` responsible for the plain-English bottom line and asked reviewers to flag repetition when it obscures implementation clarity.

The `pipeline-ctl` data indexation brief shows the remaining gap. Its narrative `Desired Behavior` is readable in isolation but repeats detailed request fields, response fields, storage-template parsing rules, stream-resolution rules, job metadata, and scheduling behavior that also belongs in contact surfaces. Some contact-surface labels also compress long field lists into inline entries, which technically carries detail but is hard to review and easy to misread.

The workflow already uses hash-based gate freshness for the target file. That freshness remains useful for start/implementation gating, but it should not prevent a user-requested clarification pass from asking a stronger reviewer to reassess an already-reviewed brief under newer readability expectations.

## Edge Cases

- Necessary repetition is still allowed when a contact-surface bullet needs a key fact in context; the problem is duplicated contract prose in narrative sections where removing it would not lose the reader's understanding.
- Compact inline values remain acceptable for simple scalar contracts; the nested-bullet requirement applies to multi-field shapes where several fields, object members, or column definitions are listed together.
- Object and array response contracts should nest member fields under the parent field when that makes the shape clearer; repeated `each <Object> includes ...` bullets are acceptable only for a small number of members or when nesting would hide an important behavioral distinction.
- Persistence column bullets may inline simple single-column facts such as type, required/nullability, default, single-column foreign key, single-column unique/check, and simple single-column `indexed`; this is not the dense multi-field shape problem.
- Persistence `constraints` should be reserved for multi-column or table-level rules, while `indexes` should be reserved for multi-column, partial, expression, named, or operationally material indexes.
- API/write semantics such as `readonly`, `server-set`, and `immutable after create` should not be documented as storage semantics unless the persistence layer directly enforces them.
- A reviewer should not ask the user a question when the correct fix is purely structural, such as moving copied field lists from `Desired Behavior` into `api.request` or expanding an inline `columns` list into nested bullets.
- A previous `QUALITY_GATE_FRESH` record remains valid until the target changes or a new review is intentionally run; this change does not introduce automatic invalidation of old gates.
- Re-reviewing a brief and then editing it should make the old gate stale through the existing target-hash behavior until a new `ready` review is marked clean.
- The reviewer remains read-only and must not edit the brief or mark gates.

## Behavioral Test Scenarios

- A generated clarify prompt tells agents that explicit pointed-at clarification should run the independent brief reviewer even if `.agent-flow/cli.sh agent gate status --gate brief-review --target <brief>` currently reports `QUALITY_GATE_FRESH`.
- A generated review-brief prompt tells reviewers to flag duplicated request/response field lists in `Desired Behavior` when equivalent detail belongs under `Critical Contact Surfaces`.
- A generated review-brief prompt tells reviewers to flag duplicated table columns, task retry/backoff schedules, queue routing, and test matrices outside `Critical Contact Surfaces` when those details obscure the authoritative contract.
- A generated review-brief prompt tells reviewers to flag dense inline multi-field `request`, `response`, `columns`, and `args` entries and ask for nested bullets.
- A generated review-brief prompt tells reviewers to prefer a nested shape such as `data_partitions: DataPartition[]` with child field bullets over long repeated sibling lines such as `each DataPartition includes ...`.
- A generated review-brief prompt still allows compact single-field bullets and necessary repetition inside contact surfaces.
- A generated clarify prompt allows a persistence column line such as `owner_id: UUID, required, fk -> users.id on delete restrict, indexed` rather than forcing the foreign key, required marker, and simple index marker into separate table-level sections.
- A generated review-brief prompt says single-column foreign keys and constraints belong with the relevant column, while only multi-column or table-level constraints belong under `constraints`.
- A generated review-brief prompt says API/write semantics such as `immutable after create` belong under API/public API behavior unless storage directly enforces them.
- A generated review-brief prompt still returns `ready` for briefs that have a BLUF narrative, precise nested contact-surface contracts, and no material ambiguity.
- The clarify prompt continues to require the configured independent read-only reviewer running the configured model and reasoning effort before claiming `Clarification Complete`.
- Gate freshness continues to be hash-based; editing a brief after review requires a new clean gate before `start`.

## Non-Goals

- Do not implement automatic semantic parsing or duplicate-text detection for brief contents.
- Do not add new gate states, readiness values, CLI arguments, or response headings.
- Do not mechanically invalidate existing fresh gate records across projects.
- Do not require JSON examples for request or response shapes.
- Do not ban all repetition between narrative and contact surfaces.
- Do not weaken the requirement that touched contact surfaces include enough material contract detail for implementation.

## Open Questions

None.

## Accepted Assumptions / Risks

- Prompt-level reviewer guidance is the right enforcement boundary; mechanical validation should continue to check structure and leave semantic readability judgments to the independent reviewer.
- A user who explicitly runs clarification on a pointed-at brief expects the brief to be reassessed, even if a previous gate is fresh.
- Dense inline field lists are a reviewability problem for multi-field contracts, but compact inline scalar values can remain acceptable.
- Long repeated object-member phrasing is a reviewability problem even when each line contains only one field, because the parent object boundary becomes harder to scan than a nested shape.
- Single-column persistence facts are more reviewable next to the column they constrain than in separate table-level sections, as long as the column line remains scannable.
- Strengthening the reviewer may cause some previously accepted briefs to receive `needs clarification` if they are re-reviewed.

## High-Level Implementation Notes

- Update `agent_flow/assets/templates/prompts/clarify.md.j2` with explicit re-review guidance for pointed-at briefs and structural-fix guidance for duplicated contract detail.
- Update `agent_flow/assets/templates/prompts/clarify.md.j2` and `agent_flow/assets/templates/prompts/review-brief.md.j2` with persistence-column guidance: keep simple single-column storage facts on the column bullet, reserve `constraints` for multi-column/table-level constraints, and keep API/write semantics out of persistence unless storage enforces them.
- Update `agent_flow/assets/templates/prompts/review-brief.md.j2` to make duplicated contract prose and dense inline multi-field shapes material `needs clarification` findings without rejecting compact single-column persistence bullets.
- Update `agent_flow/assets/templates/prompts/review-brief.md.j2` to prefer nested object-member response shapes over long repeated `each <Object> includes ...` sibling bullets.
- Refresh generated prompts through `.agent-flow/cli.sh sync`.
- Update focused prompt rendering tests in `tests/test_workflow.py`.
- Keep changes scoped to prompt templates, generated prompts, and tests unless implementation discovers a small CLI wording adjustment is necessary.
- Run `uv run --active black` and `uv run --active ruff check --fix` after Python test edits.

## Acceptance Criteria

- Clarify prompt guidance says explicit clarification of a pointed-at brief should run a new independent review even when a previous brief-review gate is fresh.
- Clarify prompt guidance tells agents to fix clear structural readability issues without asking unnecessary questions.
- Review-brief prompt guidance returns `needs clarification` for duplicated contact-surface contracts in narrative sections when the authoritative contract already exists or should exist under `Critical Contact Surfaces`.
- Review-brief prompt guidance returns `needs clarification` for dense inline multi-field `request`, `response`, `columns`, `args`, or equivalent shapes.
- Review-brief prompt guidance asks for nested bullets with one field or logical object member per bullet for multi-field shapes.
- Review-brief prompt guidance prefers nested object-member bullets under parent array or object response fields over long repeated `each <Object> includes ...` sibling bullets.
- Review-brief prompt guidance preserves allowance for necessary repetition, compact scalar contracts, and proportional contact-surface detail.
- Clarify and review-brief prompt guidance allow simple single-column persistence facts to remain on the column bullet, including single-column foreign keys and simple index markers.
- Clarify and review-brief prompt guidance reserve persistence `constraints` for multi-column or table-level rules and keep API/write semantics outside persistence unless storage directly enforces them.
- No new gate states, readiness values, CLI arguments, or output headings are introduced.
- Generated prompt files are refreshed through `.agent-flow/cli.sh sync`.
- Focused tests and required formatting/linting pass.

## Review Checklist

- The clarify loop can revisit and improve an already-reviewed brief on explicit user request.
- The reviewer can flag the two observed `pipeline-ctl` issues as material findings.
- The fix path is clear: move duplicated contract detail into contact surfaces and expand multi-field inline lists into nested bullets.
- Contact-surface precision remains intact; the change improves scanability without making briefs prose-only.
- Gate freshness remains hash-based and compatible with existing `start` gating.
