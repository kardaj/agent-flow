---
id: 0013-structured-contact-surface-validation
sequence: 13
slug: structured-contact-surface-validation
status: done
created_at: 2026-07-07T11:48:38+02:00
started_at: 2026-07-07T12:02:36+02:00
finished_at: 2026-07-08T11:20:17+02:00
branch: change/0013-structured-contact-surface-validation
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

Update the Critical Contact Surfaces workflow so persistence contracts can be written and validated as DBML, HTTP API contracts can be written and validated as API Blueprint, and the agent CLI can mechanically reject invalid structured payloads before a brief is considered ready.

## Desired Behavior

Change Briefs should keep `Critical Contact Surfaces` human-readable while making high-value schema contracts parser-checkable. Persistence surface payloads should be authored as DBML, API surface payloads should be authored as API Blueprint, and `.agent-flow/cli.sh agent validate brief <path>` should validate those payloads as part of the normal brief readiness check.

This matters because persistence schemas and HTTP API contracts are expensive places for agents to infer behavior from loose prose. The practical outcome is that a clarifier can still write a compact brief, but implementation agents receive database and endpoint contracts that have already passed a syntax-aware validator.

The Markdown wrapper remains the brief format. The `### persistence` subsection should use raw DBML as its subsection body, without YAML-style metadata or an additional fenced code block. The `### api` subsection should be authored as ordinary nested Markdown headings plus API Blueprint body text, without requiring API Blueprint metadata/front matter or a fenced code block in the human-facing document.

For persistence validation, the CLI should extract the `### persistence` subsection body into a temporary `.dbml` file and validate that artifact with the selected DBML parser. No persistence translation should be needed beyond trimming the Markdown subsection boundary and preserving the raw DBML content.

For API validation, the CLI should apply the same boundary pattern. It should extract the `### api` subsection, rebase embedded heading levels into a temporary `.apib` file, add parser boilerplate such as `FORMAT: 1A` only in the temp file when needed, and validate that translated artifact with the selected API Blueprint parser. Brief authors should see readable headings; validators should see valid DBML and API Blueprint.

The CLI should treat these structured formats as validation targets, not as generated implementation artifacts. It should report clear validation errors with the surface name and the parser/tool failure, while preserving existing brief validation behavior for briefs that do not touch `persistence` or `api`.

The research outcome should be captured in the implementation path: DBML has first-party JS tooling through `@dbml/cli` and `@dbml/core`, plus Python parser options such as `pydbml` and `lark-dbml`; API Blueprint's reference parser path is Drafter/API Elements, with Drafter CLI support for parsing and validity checks. The implementation may choose the smallest maintainable validator backend, but the user-visible CLI contract must not depend on silent best-effort validation.

Other contact surfaces may benefit from structured formats, but they should not be forced into this change unless they have a strong, readable, commonly understood format and a practical validator. Candidate future fits are OpenAPI or JSON Schema for reusable external payload schemas, AsyncAPI for evented integrations, TOML for configuration examples, Prometheus/OpenTelemetry naming checks for observability, and Gherkin only when acceptance scenarios genuinely need shared executable language. This change should document or preserve these as future considerations rather than expanding validation beyond DBML and API Blueprint.

## Critical Contact Surfaces

### public_api

- `.agent-flow/cli.sh agent validate brief <path>`
  - purpose: validate normal Change Brief structure plus structured contact-surface payloads for `persistence` and `api` when those surfaces are present in a brief.
  - inputs:
    - `path: string`: existing brief path, id, slug, or current marker resolved by existing brief resolution behavior.
    - brief content: Markdown with optional `### persistence` and `### api` subsections under `## Critical Contact Surfaces`.
  - outputs:
    - `ok: bool`: false when existing brief checks fail or a required structured payload is missing, ambiguous, unsupported, or parser-invalid.
    - `errors: ValidationMessage[]`: includes existing validation errors plus structured-surface validation errors.
    - `warnings: ValidationMessage[]`: preserves existing warnings and may include non-blocking guidance for candidate structured formats outside the enforced surfaces.
  - errors:
    - `structured_surface_payload_missing`: a touched/enabled `persistence` or `api` subsection lacks the required structured payload.
    - `structured_surface_payload_ambiguous`: a structured subsection has multiple candidate payloads or contract content outside the translation rules that makes the machine-validated payload unclear.
    - `structured_surface_translation_invalid`: the API subsection cannot be translated into a temp API Blueprint file because its heading structure violates the documented embedding rules.
    - `structured_surface_format_invalid`: the DBML payload or translated API Blueprint payload is not valid for the required format.
    - `structured_surface_validator_unavailable`: the configured or packaged validator required for the surface cannot run.
  - compatibility:
    - Existing validation result JSON shape remains backward compatible.
    - Briefs without `persistence` or `api` in frontmatter `contact_surfaces` and without those subsections continue to validate under existing rules.
    - Existing archive/done briefs are not rewritten or revalidated unless an existing command already chooses to validate them.
  - side effects: none; validation remains read-only.

- `.agent-flow/cli.sh agent validate all`
  - purpose: include structured-surface checks when validating durable todo briefs.
  - inputs: all current behavior plus each durable brief's structured contact-surface subsections.
  - outputs: aggregate `ValidationResult` with structured-surface errors included in the same error list.
  - errors: same structured-surface error codes as `validate brief`.
  - compatibility: preserves existing duplicate-sequence and brief-level checks.
  - side effects: none.

### configuration

- Surface format extraction
  - location: durable behavior in package code and prompt templates, not project-local generated prompts only.
  - format rules:
    - `### persistence` under `## Critical Contact Surfaces` must contain raw DBML subsection content; the CLI copies the subsection body into a temp `.dbml` file for validation.
    - The `### persistence` subsection must not include nested Markdown bullets, explanatory prose outside DBML comments/notes, or a fenced `dbml` code block, because those would require a custom translation layer before DBML validation.
    - `### api` under `## Critical Contact Surfaces` must contain embedded API Blueprint Markdown, not a fenced `apib` block.
    - Inside `### api`, headings at `####`, `#####`, and `######` are API Blueprint headings; the CLI subtracts three heading levels when writing the temp `.apib` file, so `#### Group Users`, `##### /users`, and `###### GET` become `# Group Users`, `## /users`, and `### GET`.
    - The human-authored `### api` subsection should not require API Blueprint metadata/front matter such as `FORMAT: 1A`; the CLI may add that metadata only to the temp validation file.
    - API subsection prose, request/response examples, headers, attributes, and data structures are copied into the temp `.apib` after heading rebasing, preserving API Blueprint indentation semantics.
    - Optional explanatory prose may appear before or after the structured subsection, but not inside `### persistence` unless it is valid DBML comment/note syntax and not inside `### api` when it is not intended to be copied into the translated API Blueprint payload.
    - DBML lifecycle or operational notes that are part of the persistence contract should be expressed with DBML-supported notes/comments rather than parallel bullets.
    - API purpose, access/auth, request, response, errors, and side effects should be expressed in the embedded API Blueprint descriptions, resources/actions, request/response blocks, headers, attributes, or data structures rather than parallel bullets.
  - consumers: `agent validate brief`, `agent validate all`, rendered clarify prompt, rendered brief-review prompt, and any tests that assert prompt output.
  - migration behavior: no migration of existing brief files; future prompts guide agents to use the structured blocks when those surfaces are touched.

- Prompt/template guidance
  - location: `agent_flow/assets/templates/prompts/clarify.md.j2`, `agent_flow/assets/templates/prompts/review-brief.md.j2`, and rendered `<project-root>/prompts/agent-flow-clarify.md` / `<project-root>/prompts/agent-flow-review-brief.md` after sync.
  - behavior: prompt text should replace the current prose-only `persistence` and `api` contract shapes with structured-format guidance while keeping proportional-detail guidance for other surfaces.
  - compatibility: keep existing BLUF/readability guidance, independent read-only review gate requirements, and concise contact-surface proportionality rules.

### packaging

- Validator dependencies
  - DBML options researched:
    - first-party JS path: `@dbml/cli` / `@dbml/core`, with Node 18+ required by current DBML CLI docs.
    - Python path: `pydbml`, which parses DBML from strings/files and is published as a Python parser/builder; `lark-dbml` is another Python parser option with Pydantic validation claims.
  - API Blueprint options researched:
    - reference path: Drafter CLI/API Elements, which parses API Blueprint and can check blueprint validity.
    - JS path: Drafter bindings or drafter.js as documented by API Blueprint tooling.
  - dependency policy: prefer a packaged, reproducible validator path over assuming globally installed commands; if an external command is used, missing-tool behavior must be a blocking validation error with an actionable message.
  - compatibility constraints: preserve Python `>=3.11`; do not add a Node project unless the selected validator path makes that operationally necessary and the packaging/test contract covers it.

### observability

- Validation messages
  - behavior: structured validation failures include surface id, expected format, parser/tool name when known, and a concise failure detail.
  - location reporting: include the brief path and, when practical, the line number of the DBML parser failure, embedded API heading, or API parser failure.
  - cardinality: do not include full payload bodies in error messages.

### tests

- Brief validation unit coverage
  - behavior under test: `validate_brief` accepts a brief with raw DBML content under `### persistence` and an embedded API Blueprint `### api` subsection that translates to a valid temp `.apib`.
  - fixture/fake boundary: use small inline brief files in temporary project directories; use a thin validator fake or adapter boundary if external tools are involved.
  - command or gate expectation: call validation through production code and at least one CLI subprocess path matching `.agent-flow/cli.sh agent validate brief <path>`.
  - material negative cases: missing persistence subsection body, Markdown bullets in the persistence subsection, fenced DBML in the persistence subsection, invalid DBML syntax, invalid embedded API heading structure, invalid translated API Blueprint syntax, and validator unavailable.

- Prompt rendering coverage
  - behavior under test: rendered clarify and brief-review prompts instruct agents/reviewers to require raw DBML subsection content for `persistence` and embedded heading-based API Blueprint for `api`.
  - fixture/fake boundary: render prompts from package templates in a mock project whose enabled surfaces include `api` and `persistence`.
  - command or gate expectation: use existing render/sync paths rather than editing generated prompts directly.
  - material negative cases: prompt still implies prose-only table/endpoint bullet contracts as the authoritative form for `persistence` or `api`, tells authors to wrap the persistence section in a fenced `dbml` block, or tells authors to wrap the API section in a fenced `apib` block.

- Backward compatibility coverage
  - behavior under test: briefs that do not touch `persistence` or `api` preserve current validation results.
  - fixture/fake boundary: use current python-lib-style brief fixtures and existing surface lists.
  - command or gate expectation: existing `validate all` behavior still aggregates errors/warnings.
  - material negative cases: a python-lib brief with only `public_api`, `packaging`, `configuration`, `observability`, and `tests` should not fail because it lacks persistence or API structured sections.

## Context

`agent_flow/flavors.py` already models `persistence` and `api` as canonical contact surfaces for backend/web/app flavors, even though this repository's own `agent-flow.config` currently enables `public_api`, `packaging`, `configuration`, `observability`, and `tests` for the python-lib flavor. Existing brief validation checks frontmatter identity, required canonical sections, known surface ids, and empty contract sections; it does not parse contact-surface payloads.

Recent prompt changes made `Critical Contact Surfaces` the durable place for material implementation contracts and improved readability by moving dense field lists out of narrative sections. This request extends that direction: for two high-risk surfaces, the contract should become both readable and mechanically parseable.

The available canonical docs emphasize mechanical CLI validation over repeated prompt prose, durable behavior in package code/templates rather than generated prompt edits, and tests through throwaway project directories and subprocess-style CLI interactions.

## Edge Cases

- A brief may include `persistence` in frontmatter but no `### persistence` subsection; this should fail validation once the brief is meant to be ready.
- A `### persistence` subsection may include Markdown bullets, prose outside DBML comments/notes, or a fenced DBML block; this should fail as ambiguous because the persistence subsection is supposed to be copied directly into a temp `.dbml` file.
- A `### api` subsection may mix brief-only notes with embedded API Blueprint content; this should fail as ambiguous unless the notes are outside the structured API subsection or clearly translate into API Blueprint descriptions.
- A `### api` subsection may include headings shallower than `####` or deeper than `######`; this should fail translation because the heading cannot be safely rebased into the temporary API Blueprint file.
- API Blueprint can represent descriptions and data structures, but not every implementation concern maps to a first-class syntax node; contract details that matter for implementation should still live inside the API Blueprint payload as descriptions or attributes.
- DBML can represent table/column/index/ref structure directly, while lifecycle notes may need DBML notes/comments; validators should only enforce syntax, not semantic completeness beyond what the brief reviewer judges.
- Validator tool output may use payload-relative line numbers; implementation should map to brief lines when practical but may otherwise identify the surface and subsection where validation started.

## Behavioral Test Scenarios

- A python-backend fixture brief with `api` and `persistence` contact surfaces contains raw DBML under `### persistence`, such as `Table users { ... }` and `Enum membership_role { ... }`, plus an embedded `### api` section using `#### Group Users`, `##### /users`, and `###### GET`; `agent validate brief` validates the DBML section, translates the API section, and returns `ok: true` with no structured-surface errors.
- The same fixture with malformed DBML returns `ok: false` and a `structured_surface_format_invalid` error naming `persistence`.
- The same fixture with malformed embedded API Blueprint body text returns `ok: false` and a `structured_surface_format_invalid` error naming `api`.
- A fixture with `### api` headings that cannot be rebased into API Blueprint returns `ok: false` and a `structured_surface_translation_invalid` error naming `api`.
- A fixture with a fenced `dbml` block or Markdown bullets in `### persistence` returns `structured_surface_payload_ambiguous`.
- A fixture with `### api` fenced as `json` returns `structured_surface_payload_missing`, `structured_surface_payload_ambiguous`, or another precise structured-surface error rather than passing.
- A python-lib fixture that does not list or include `persistence` or `api` preserves existing validation behavior.
- Rendered clarify/review-brief prompts for a backend-flavored project tell agents that persistence payloads must be raw DBML subsection content and API payloads must be embedded API Blueprint headings translated by the CLI, and no longer present prose-only table/endpoint bullet shapes as the authoritative contract for those surfaces.

## Non-Goals

- Do not replace the overall Change Brief Markdown format.
- Do not require every enabled contact surface to use a structured external language.
- Do not generate database migrations, OpenAPI specs, server code, clients, docs sites, or diagrams from the structured payloads.
- Do not migrate archived `changes/done/**` briefs.
- Do not make validation depend on a globally installed tool without a blocking, actionable missing-validator error.

## Open Questions

None.

## Accepted Assumptions / Risks

- Accepted assumption: the Markdown subsection wrapper is allowed; the machine-validated persistence payload is the raw DBML body inside `### persistence`, while the machine-validated API payload is the translated temp `.apib` produced from the nested heading content inside `### api`.
- Accepted assumption: API Blueprint metadata/front matter should not be required in the brief content because the CLI can synthesize parser-only boilerplate in the temp validation file.
- Accepted assumption: DBML and API Blueprint syntax validation is required, but semantic completeness remains the responsibility of the independent brief reviewer and implementation review.
- Accepted assumption: the implementation may choose between Python dependencies, JS packages invoked through a controlled adapter, or an external command adapter as long as CLI behavior is deterministic and missing validators fail loudly.
- Risk: API Blueprint tooling is mature but less common in modern Python packaging than OpenAPI tooling; choosing Drafter may add an external native/toolchain dependency unless a suitable packaged parser path is used.
- Risk: DBML may not encode all lifecycle semantics as strictly as the existing prose guidance; notes/comments may be needed for lifecycle details that validators cannot understand.

## High-Level Implementation Notes

- Add a small structured-surface extraction/validation layer behind `validate_brief` rather than embedding parser calls directly in CLI command handlers.
- Keep parser/tool invocation behind narrow adapters so tests can use compact fakes for success, syntax failure, and unavailable-tool behavior.
- Consider DBML validator candidates in this order unless implementation evidence says otherwise: Python parser dependency for packaging simplicity, first-party `@dbml/core` for highest spec alignment, external `dbml2sql` only if missing-tool errors are clear.
- Consider API Blueprint validator candidates in this order unless implementation evidence says otherwise: heading-rebase translator plus Drafter CLI/API Elements adapter with explicit availability handling, JS Drafter binding if packaging can remain reproducible, or a maintained parser library if one proves adequate.
- Update package prompt templates, then sync/render generated prompts so local `prompts/` reflect the durable template behavior.

## Acceptance Criteria

- `.agent-flow/cli.sh agent validate brief <path>` validates raw DBML payloads under `### persistence` and translated embedded API Blueprint payloads under `### api`.
- Invalid or ambiguous structured payloads produce blocking `ValidationMessage` errors with stable error codes and useful surface-specific messages.
- Briefs that do not touch `persistence` or `api` keep their existing validation behavior.
- Rendered clarify and brief-review prompts tell agents/reviewers to use raw DBML for persistence and embedded heading-based API Blueprint for API contact-surface payloads.
- Tests cover valid, invalid, ambiguous persistence Markdown/fenced-block usage, invalid API heading translation, missing-validator, and non-touched-surface behavior through the same CLI/workflow boundary users exercise.

## Review Checklist

- DBML and API Blueprint validation behavior is implemented in the agent CLI path, not only in prompts.
- Validator dependencies or external commands are explicit, reproducible, and tested for unavailable-tool behavior.
- Prompt templates and rendered prompts stay in sync.
- Validation errors are precise enough for a clarifier to fix the relevant structured subsection.
- The change does not force structured formats onto unrelated contact surfaces.
