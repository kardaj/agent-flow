---
id: 0007-contact-surface-contracts
sequence: 7
slug: contact-surface-contracts
status: done
created_at: 2026-07-03T11:38:34+02:00
started_at: 2026-07-03T12:14:50+02:00
finished_at: 2026-07-03T13:48:20+02:00
branch: change/0007-contact-surface-contracts
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - tests
---
# Change Brief

## Request

Improve Change Brief generation and review so briefs use an explicit nested-bullet contract for touched contact surfaces. Remove `Current Behavior` as a required section, add `Critical Contact Surfaces` to the default brief shape, define the notation agents should use, and make the brief review gate enforce the decided shape.

## Current Behavior

Generated Change Briefs include `Current Behavior` as a required canonical slot for every project flavor. The default brief template does not include `Critical Contact Surfaces`, even though the validator recognizes that heading as a canonical slot.

Clarify and review-brief prompts list enabled contact surfaces, but they do not define a compact notation for resource contracts or require a concrete nested shape per touched surface. A clarification agent can satisfy the current prompt with prose-only endpoint/model descriptions, leaving implementation agents free to infer field names, types, foreign keys, endpoint request/response shapes, task execution behavior, and review expectations.

## Desired Behavior

Generated Change Briefs should focus on the requested behavior and the concrete contracts that constrain implementation. `Current Behavior` should no longer be required for any project flavor and should be removed from the default brief scaffold and fallback body. Existing briefs that still contain `Current Behavior` may remain valid if the section is present, but new briefs should not require it.

The default brief scaffold should include `Critical Contact Surfaces` after `Desired Behavior`. That section is the durable home for compact nested-bullet contracts for every enabled contact surface touched by the requested change. Narrative sections such as `Desired Behavior`, `Context`, and `Edge Cases` may explain behavior, but material API, persistence, background job, integration, configuration, observability, packaging, and test contracts should be expressed under `Critical Contact Surfaces`.

Clarify and review-brief prompts should inject a shared notation guide and surface-specific shape requirements. The notation should be explicit enough that agents understand field optionality, list types, enum literals, defaults, foreign keys, and write semantics without using JSON blocks.

The brief review gate should enforce the decided shape. A brief that touches a contact surface but does not include the required nested-bullet labels for that surface should be reported as `needs clarification`. A brief that includes the labels but leaves important semantics implicit should also be reported as `needs clarification`.

Notation:

- `field: Type` means required unless marked with `?`.
- `Type?` means nullable or optional, depending on persistence/API context.
- `Type[]` means list.
- `"a" | "b"` means enum literals.
- `default X` means server-side default unless explicitly marked client-provided.
- `fk A -> B.id on delete restrict` means database-level foreign key behavior.
- `readonly`, `server-set`, `client-set`, `derived`, and `immutable after ...` describe write semantics.

Surface contract shapes:

- `persistence`
  - each model/table item should use `- <ModelName> table <table_name>`.
  - required labels: `columns`, `foreign keys`, `constraints`, `indexes`, `lifecycle`.
  - columns should include type, nullability/optionality, defaults where material, and write semantics where material.
  - foreign keys should include target table/column and delete behavior when known or materially relevant.
- `api`
  - each endpoint item should use `- <METHOD> <path>`.
  - required labels: `purpose`, `auth`, `request`, `response`, `errors`, `side effects`.
  - request and response shapes should use bullets, not JSON examples, unless JSON is specifically necessary for clarity.
- `public_api`
  - each CLI/library item should use `- <callable_or_command>`.
  - required labels: `purpose`, `inputs`, `outputs`, `errors`, `compatibility`, `side effects`.
  - use the `api` endpoint shape instead when the public API is HTTP.
- `auth` and `permissions`
  - each rule group should identify principal types, required permissions, denied principal types, bypasses if any, and error behavior.
- `background_jobs`
  - each task item should use `- <task_name>`.
  - required labels: `trigger`, `queue`, `args`, `purpose`, `scheduling/idempotency`, `concurrency rule`, `transaction boundary`, `retry/backoff`, `cancellation`, `side effects`, `observability`.
  - Celery tasks fall under this surface.
- `external_integrations`
  - each integration item should identify the provider/client boundary, request/listing/pagination shape, response/metadata shape, failure classes, retries/timeouts if material, and test fake expectations.
- `configuration`
  - each setting or generated config item should identify location, type, default, allowed values, migration/backward-compatibility behavior, and who consumes it.
- `observability`
  - each observable behavior should identify logs, metrics, progress/status fields, health checks, or alerts, including cardinality-sensitive labels where material.
- `packaging`
  - each packaging change should identify dependencies, entrypoints/scripts, generated assets, compatibility constraints, and release/backward-compatibility expectations.
- `tests`
  - each test group should identify behavior under test, fixture/fake boundary, command or gate expectation, and material negative cases.

## Context

This change is about the agent-flow harness itself: brief scaffolding, canonical slot validation, prompt templates, generated project prompts, and tests around brief creation/validation/rendering. It should keep the workflow lightweight; the goal is not to turn briefs into full PRDs, but to remove ambiguity where an implementation agent would otherwise invent contracts.

The current config help exposes surfaces as an extension point. The existing surface catalog already contains surfaces such as `persistence`, `background_jobs`, `external_integrations`, `auth`, and `permissions`, even though this repository's own enabled surfaces are narrower because `agent-flow` is a Python library.

## Edge Cases

- Existing briefs that contain `Current Behavior` should continue to validate if all other required sections are valid.
- New briefs generated after the change should not include `Current Behavior` in the default scaffold.
- Removing `current_behavior` from required slots should apply consistently to `swift-app`, `web-app`, `python-backend`, and `python-lib`.
- The validator should not reject a brief just because a project-enabled surface is not touched by the change.
- The review-brief prompt should distinguish project-enabled surfaces from touched surfaces and should enforce detailed shape only for touched surfaces.
- `api` should use the HTTP endpoint shape, while `public_api` should support a CLI/library shape for non-HTTP public surfaces.
- `auth` and `permissions` should be allowed to share a combined subsection when their rules are naturally inseparable.
- Mechanical validation should avoid pretending to prove semantic completeness; semantic enforcement belongs to the brief review agent.
- Markdown formatting must keep prose paragraphs and list items on single physical lines.

## Critical Contact Surfaces

### Public API

- `Project.new_change` and CLI `new`
  - purpose: generate Change Briefs using the updated default scaffold.
  - inputs: unchanged slug input from `Project.new_change(slug)` and `.agent-flow/cli.sh new <slug>`.
  - outputs: unchanged created brief object/path for the Python API and unchanged printed path for the CLI.
  - errors: unchanged slug/path/config validation behavior.
  - compatibility: generated brief content changes, but command shape does not.
  - side effects: creates one durable brief file under the configured briefs directory.

- `.agent-flow/cli.sh agent validate brief <path>`
  - purpose: validate briefs against updated canonical slots.
  - inputs: unchanged brief path argument.
  - outputs: JSON validation result with no missing-section error for absent `Current Behavior`; still reports missing required contract sections.
  - errors: unchanged path resolution and malformed frontmatter errors.
  - compatibility: existing briefs with `Current Behavior` remain acceptable.
  - side effects: none; read-only validation.

### Configuration

- `CANONICAL_SLOT_HEADINGS`
  - location: `agent_flow/flavors.py`.
  - type: `dict[str, tuple[str, ...]]`.
  - default: package-defined canonical heading aliases.
  - allowed values: existing slot keys plus aliases; `current_behavior` remains recognized as optional, `contact_surfaces` remains recognized through `Critical Contact Surfaces`.
  - migration/backward-compatibility: do not remove recognition of legacy `Current Behavior` headings.
  - consumers: brief section parsing and required-slot validation.

- `REQUIRED_SLOTS_BY_FLAVOR`
  - location: `agent_flow/flavors.py`.
  - type: `dict[str, tuple[str, ...]]`.
  - default: package-defined required canonical slots by flavor.
  - allowed values: canonical slot keys from `CANONICAL_SLOT_HEADINGS`.
  - migration/backward-compatibility: remove `current_behavior` from every flavor; add or require `contact_surfaces` if mechanical section presence is implemented without forcing empty boilerplate.
  - consumers: `agent_flow.brief._missing_required_slots`.

- [briefs/change.md.j2](../../../agent_flow/assets/templates/briefs/change.md.j2)
  - location: `agent_flow/assets/templates/briefs/change.md.j2`.
  - type: packaged Jinja Markdown template.
  - default: generated Change Brief body.
  - allowed values: Markdown section scaffold with flavor conditionals.
  - migration/backward-compatibility: remove `## Current Behavior`, add `## Critical Contact Surfaces` after `## Desired Behavior`, preserve existing flavor-specific sections such as `Copy`, `Design And Layout`, and `User Flows`.
  - consumers: `agent_flow.brief._render_brief_body`, `new_change`, CLI `new`.

- `_fallback_brief_body`
  - location: `agent_flow/brief.py`.
  - type: Python string fallback template.
  - default: fallback body when packaged/local template rendering is unavailable.
  - allowed values: Markdown section scaffold matching the durable template shape.
  - migration/backward-compatibility: remove `## Current Behavior` and include `## Critical Contact Surfaces`.
  - consumers: `agent_flow.brief._render_brief_body`.

### Packaging

- `agent_flow/assets/templates/prompts/clarify.md.j2`
  - dependencies: no new runtime dependency expected.
  - entrypoints/scripts: consumed by `.agent-flow/cli.sh sync` and prompt rendering.
  - generated assets: renders project-local `<project-root>/prompts/agent-flow-clarify.md`.
  - compatibility constraints: preserve existing authoritative mechanics and response section headings.
  - release/backward-compatibility: new prompt text changes future agent behavior only; existing briefs remain readable.
  - change: inject notation guide and instruct clarification agents to add nested-bullet contracts for touched enabled surfaces.

- `agent_flow/assets/templates/prompts/review-brief.md.j2`
  - dependencies: no new runtime dependency expected.
  - entrypoints/scripts: consumed by `.agent-flow/cli.sh sync` and prompt rendering.
  - generated assets: renders project-local `<project-root>/prompts/agent-flow-review-brief.md`.
  - compatibility constraints: preserve existing output headings `Brief Findings`, `Clarification Questions To Ask`, and `Readiness`.
  - release/backward-compatibility: stricter review expectations apply to future brief gates.
  - change: inject notation guide and require `needs clarification` when touched surfaces lack required labels or leave material semantics implicit.

- Generated `<project-root>/prompts/agent-flow-clarify.md` and `<project-root>/prompts/agent-flow-review-brief.md`
  - dependencies: generated from packaged templates and project config.
  - entrypoints/scripts: `.agent-flow/cli.sh sync`.
  - generated assets: project-local prompt Markdown files under `prompts/`.
  - compatibility constraints: generated files should not be hand-edited as durable source.
  - release/backward-compatibility: sync should preserve existing project config and generated prompt locations.
  - change: refreshed by `.agent-flow/cli.sh sync` after durable templates/config are updated.

### Tests

- brief generation tests
  - behavior: new generated brief includes `Critical Contact Surfaces` and omits `Current Behavior`.
  - fixture/fake boundary: use throwaway project directories through subprocess/CLI where practical.
  - command/gate expectation: run through `uv run --active` test command selected for the touched test module.
  - material negative cases: generated scaffold must not include `## Current Behavior`.

- brief validation tests
  - behavior: brief without `Current Behavior` validates when other required sections are present.
  - behavior: existing-style brief with `Current Behavior` remains valid.
  - behavior: missing `Critical Contact Surfaces` is rejected if mechanical section presence is implemented.
  - fixture/fake boundary: use temporary brief files and the real validator.
  - command/gate expectation: run through `uv run --active` test command selected for the touched test module.
  - material negative cases: missing required canonical slots still fail; unknown surfaces continue to warn rather than hard-fail.

- prompt rendering tests
  - behavior: clarify and review-brief prompts include notation and surface-specific required labels.
  - behavior: generated prompts reflect configured enabled surfaces.
  - fixture/fake boundary: use temporary project config/rendering paths or existing rendering fakes.
  - command/gate expectation: run through `uv run --active` test command selected for the touched test module.
  - material negative cases: prompts must not omit reviewer readiness/output headings while adding notation text.

- review prompt contract tests
  - behavior: review-brief instructions tell the reviewer to return `needs clarification` for missing touched-surface shape.
  - behavior: review-brief instructions cover persistence columns/FKs/constraints/indexes/lifecycle and background job Celery execution labels.
  - fixture/fake boundary: assert rendered prompt text rather than spawning a model.
  - command/gate expectation: run through `uv run --active` test command selected for the touched test module.
  - material negative cases: public API CLI/library shape and HTTP API endpoint shape are both documented distinctly.

## Behavioral Test Scenarios

- Creating a new brief through the CLI produces a scaffold with `Request`, `Desired Behavior`, `Critical Contact Surfaces`, flavor-specific sections, `Edge Cases`, `Behavioral Test Scenarios`, `Non-Goals`, `Open Questions`, `Accepted Assumptions / Risks`, `High-Level Implementation Notes`, `Acceptance Criteria`, and `Review Checklist`, with no `Current Behavior`.
- Validating a complete brief that omits `Current Behavior` succeeds.
- Validating a complete legacy-style brief that includes `Current Behavior` succeeds.
- Validating a brief that omits `Critical Contact Surfaces` fails if the implementation makes the section mechanically required.
- Rendering clarify prompts includes the notation guide and tells the clarification agent to write nested-bullet contracts for touched surfaces.
- Rendering review-brief prompts includes the notation guide and tells the reviewer to return `needs clarification` when a touched surface lacks the decided shape.
- The review-brief prompt requires persistence contracts to include table/model name, column types, nullability, defaults where material, FKs, constraints, indexes, and lifecycle/write rules.
- The review-brief prompt requires API contracts to include endpoint purpose, auth, request shape, response shape, errors, and side effects.
- The review-brief prompt requires background job contracts to include task trigger, queue, args, scheduling/idempotency, concurrency rule, transaction boundary, retry/backoff, cancellation, side effects, and observability.
- Syncing project prompts after template/config changes refreshes generated prompts without requiring manual edits to generated prompt files.

## Non-Goals

- Do not implement semantic parsing that proves every field type, FK, endpoint error, or Celery execution rule is complete.
- Do not require JSON request/response examples in briefs.
- Do not turn Change Briefs into full PRDs.
- Do not remove support for reading or validating existing briefs that contain `Current Behavior`.
- Do not make every project-enabled surface require a detailed section when the specific change does not touch that surface.

## Open Questions

None.

## Accepted Assumptions / Risks

- Mechanical validation may enforce section presence and obvious labels, but the independent brief review agent remains responsible for semantic completeness.
- `Current Behavior` can remain a recognized optional heading even after it stops being required or generated.
- `Critical Contact Surfaces` should be required mechanically only if the implementation can do so without forcing empty boilerplate for tiny changes; otherwise the review prompt should enforce it for touched surfaces.
- The chosen notation is intentionally Markdown-native and does not require JSON blocks.
- `public_api` needs a CLI/library contract shape distinct from HTTP `api`; HTTP public endpoints should still use the `api` endpoint shape.

## High-Level Implementation Notes

- Update `agent_flow/assets/templates/briefs/change.md.j2` and `_fallback_brief_body`.
- Update `REQUIRED_SLOTS_BY_FLAVOR` to remove `current_behavior` for all flavors.
- Consider adding `contact_surfaces` to required slots for all flavors, or add a focused validator warning/error for missing `Critical Contact Surfaces`.
- Add shared template text for the notation guide if practical, or duplicate concise wording in clarify and review-brief prompt templates.
- Update `agent_flow/assets/templates/prompts/clarify.md.j2` to instruct agents to populate touched-surface contracts using the notation and shapes.
- Update `agent_flow/assets/templates/prompts/review-brief.md.j2` to make missing or underspecified touched-surface contracts a `needs clarification` finding.
- Keep generated project prompt files in sync with template changes.
- Add focused tests around brief generation, validation, and prompt rendering.
- Run `uv run --active black` and `uv run --active ruff check --fix` after Python edits.
- Run `.agent-flow/cli.sh sync` after durable template/config changes.

## Acceptance Criteria

- New generated briefs no longer include `Current Behavior`.
- `Current Behavior` is no longer a required canonical slot for any supported flavor.
- Generated briefs include `Critical Contact Surfaces`.
- Clarify prompts define the notation and require nested-bullet contracts for touched surfaces.
- Review-brief prompts define the notation and require `needs clarification` for missing or materially underspecified touched-surface contracts.
- Persistence contract expectations include column types, nullability/optionality, defaults where material, foreign keys, constraints, indexes, and lifecycle/write rules.
- API contract expectations include endpoint purpose, auth, request shape, response shape, errors, and side effects.
- Background job contract expectations explicitly cover Celery task execution semantics, including trigger, queue, args, scheduling/idempotency, concurrency, transaction boundary, retry/backoff, cancellation, side effects, and observability.
- Existing briefs with `Current Behavior` continue to validate unless they fail another rule.
- Focused tests and the project-required Python quality gate pass.

## Review Checklist

- The default brief scaffold matches the new shape.
- The fallback brief body matches the packaged template shape.
- Required-slot validation no longer depends on `Current Behavior`.
- The notation guide is present in clarify and review-brief prompts.
- The review-brief prompt clearly enforces the surface shapes through `needs clarification`.
- Tests cover both new and legacy brief shapes.
