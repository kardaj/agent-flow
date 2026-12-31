---
id: 0014-api-contact-surface-bullet-grammar
sequence: 14
slug: api-contact-surface-bullet-grammar
status: done
created_at: 2026-07-08T11:05:20+02:00
started_at: 2026-07-08T11:54:37+02:00
finished_at: 2026-07-08T14:06:06+02:00
branch: change/0014-api-contact-surface-bullet-grammar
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

Replace the API Blueprint-based `### api` Critical Contact Surface format with a strict bullet-style API contract grammar that is easier to scan, keeps data structures local to the endpoint where they first matter, and is validated entirely in Python by the agent-flow CLI.

## Desired Behavior

Change Brief authors should describe HTTP API contact surfaces with compact Markdown bullets instead of embedded API Blueprint. The new shape should make endpoint behavior, request bodies, response bodies, status codes, reusable payload types, and reusable enums easy to scan in place, so reviewers and implementation agents do not have to jump to a distant `Data Structures` section to understand a route.

This matters because real backend briefs such as Job Service data indexation can contain many endpoints and payload shapes. API Blueprint gives parser coverage, but it pushes reusable data structures into a separate format and location that works against the brief's current readability goals. The practical outcome is a local-first API contract that remains machine-checkable without requiring Drafter, API Elements, Node tooling, or a generated OpenAPI document.

The `### persistence` DBML behavior from the structured contact-surface work remains unchanged. Only the `### api` structured payload changes: API Blueprint is no longer accepted, and the CLI validates a purpose-built bullet grammar with a self-contained Python parser.

The grammar should be intentionally small. Top-level `### api` content is a bullet tree with exactly two spaces per nesting level. Top-level bullets are either a single root `notes:` block for API-wide conventions or endpoint bullets such as `- POST /data-locations`. Endpoint bullets may include only known sections such as `purpose`, `access`, `path`, `query`, `request`, `responses`, and `notes`. Arbitrary prose is allowed only under `notes:`.

Data structures are inline-first. Anonymous objects use `field:` with typed children. Anonymous arrays of objects use `field: []` with typed children. Reusable names are optional and introduced only where reuse is useful, such as `- 201: DataLocationResponse` with child fields or `- dataset_category_scope: DataLocationDatasetCategoryScope` with quoted enum members. Later references to a reusable type can use the type name without repeating the shape.

## Critical Contact Surfaces

### public_api

- `.agent-flow/cli.sh agent validate brief <path>`
  - purpose: validate normal Change Brief structure plus structured contact-surface payloads, using raw DBML for `persistence` and the new strict bullet grammar for `api`.
  - inputs:
    - `path: string`: existing brief path, id, slug, or current marker resolved by existing brief resolution behavior.
    - brief content: Markdown with optional structured `### persistence` and `### api` subsections under `## Critical Contact Surfaces`.
  - outputs:
    - `ok: bool`: false when existing brief checks fail or an `api` payload is missing, ambiguous, malformed, semantically invalid, or uses retired API Blueprint syntax.
    - `errors: ValidationMessage[]`: includes existing validation errors plus API bullet-grammar errors with stable codes and line locations when practical.
    - `warnings: ValidationMessage[]`: preserves existing validation warnings.
  - errors:
    - `structured_surface_payload_missing`: a touched/enabled structured subsection lacks required content.
    - `structured_surface_payload_ambiguous`: a structured subsection uses a fenced block, duplicate structured payloads, or another form that prevents a single authoritative parse.
    - `structured_surface_format_invalid`: an API payload violates lexical, indentation, bullet-tree, endpoint, field, response, type-reference, enum, or duplicate-definition rules.
    - `structured_surface_validator_unavailable`: remains available for DBML or future external validators, but the API bullet parser itself must not require an external executable or optional dependency.
  - compatibility:
    - API Blueprint under `### api` is no longer compatible and must fail validation.
    - Existing validation result JSON shape remains backward compatible.
    - Briefs without `api` in frontmatter `contact_surfaces` and without a `### api` subsection continue to validate under existing rules.
    - Archived or done briefs are not rewritten or revalidated unless an existing command already chooses to validate them.
  - side effects: none; validation remains read-only.

- `.agent-flow/cli.sh agent validate all`
  - purpose: include the new API bullet-grammar checks when validating durable todo briefs.
  - inputs: all current behavior plus each durable brief's structured contact-surface subsections.
  - outputs: aggregate `ValidationResult` with API grammar errors included in the same error list.
  - errors: same structured API error codes as `validate brief`.
  - compatibility: preserves existing duplicate-sequence and brief-level checks.
  - side effects: none.

### configuration

- API contact-surface authoring rules
  - location: durable package templates and generated project prompts, including `agent_flow/assets/templates/prompts/clarify.md.j2`, `agent_flow/assets/templates/prompts/review-brief.md.j2`, and synced `<project-root>/prompts/agent-flow-clarify.md` / `<project-root>/prompts/agent-flow-review-brief.md`.
  - format rules:
    - `### api` must contain strict Markdown bullets, not API Blueprint, not OpenAPI, not a fenced code block, and not arbitrary Markdown outside `notes:`.
    - Indentation must be exactly two spaces per nesting level; tabs are invalid; indentation may increase by only one level at a time; dedentation may return to any previous ancestor level.
    - Every nonblank line inside `### api` must be a bullet line.
    - Top-level bullets may be `- notes:` or endpoint bullets matching `- <METHOD> <path>`.
    - Supported methods are `GET`, `POST`, `PUT`, `PATCH`, and `DELETE`.
    - Endpoint child sections are limited to `purpose`, `access`, `path`, `query`, `request`, `responses`, and `notes`.
    - `purpose:` and `access:` are single-line scan targets.
    - `notes:` is the only arbitrary prose escape hatch and may appear at root, endpoint, request, response, or field level; nested bullets below `notes:` are ignored by type validation except for indentation and tab rules.
    - `request` may contain `body`, `headers`, and `notes`; headers are optional and should appear only when endpoint-specific or behaviorally material.
    - `responses` contains HTTP status bullets such as `- 200: DataLocationResponse`, `- 204: empty`, or `- 400: ErrorResponse`.
    - Shared or standard headers must not be repeated on every endpoint; document API-wide header conventions once in root `notes:` only when material to the change.
  - typed field rules:
    - `field: Type` means required unless the field name or type is marked optional/nullable.
    - `field?: Type` marks an optional field.
    - `Type?` marks nullable or optional, depending on API context.
    - `Type[]` marks an array of that type.
    - `field:` with children defines an anonymous object.
    - `field: []` with children defines an anonymous array of objects.
    - `field: TypeName` with field children defines reusable object type `TypeName`.
    - `field: TypeName` with quoted literal children defines reusable enum type `TypeName`.
    - `status: TypeName` with children defines reusable response object type `TypeName`.
    - Later `field: TypeName`, `field: TypeName[]`, or `status: TypeName` references the previously defined reusable type.
    - Duplicate reusable type definitions fail, even when the definition bodies match.
    - Unknown reusable type references fail.
    - Built-in scalar/container types are `string`, `integer`, `number`, `boolean`, `date`, `datetime`, `object`, `any`, `empty`, and their array forms where applicable.
    - Inline enum unions such as `"realtime" | "non_realtime"` remain valid for one-off enum fields.
    - Reusable enum definitions use quoted literal children, for example `dataset_category_scope: DataLocationDatasetCategoryScope` followed by `- "realtime"` and `- "non_realtime"`.
    - Field modifiers preserve the existing notation vocabulary, including `readonly`, `server-set`, `client-set`, `derived`, and `default X`.
  - parser ownership:
    - Implement the API grammar parser and semantic validator in a self-contained Python module, expected to be `agent_flow/api_surface.py` unless implementation evidence suggests a clearer name.
    - Do not add Lark, pyparsing, markdown-it-py, Drafter, API Elements, or a Node dependency for API grammar validation.
    - `agent_flow/structured_surfaces.py` should call the new parser rather than translating `### api` to a temporary `.apib` file.
  - migration behavior:
    - No automated migration of existing briefs is required.
    - Future clarify and review prompts must no longer instruct agents to write embedded API Blueprint in `### api`.
    - API Blueprint examples and validator references should be removed or explicitly marked as obsolete where they would otherwise guide new brief authors.
- Brief review scoping rules
  - location: durable package templates and generated project prompts, especially `agent_flow/assets/templates/prompts/review-brief.md.j2` and synced `<project-root>/prompts/agent-flow-review-brief.md`.
  - behavior:
    - Brief-review contradiction detection should focus on contradictions inside the brief, contradictions against configured canonical docs, and contradictions among contact surfaces the brief actually touches.
    - Current structured-surface authoring rules should be enforced only when the brief includes that contact surface in frontmatter or contains that structured subsection under `## Critical Contact Surfaces`.
    - A brief that changes workflow rules for a future contact surface should be reviewed through the surfaces it actually touches, such as `public_api`, `configuration`, `packaging`, `observability`, and `tests`, not as though it already contained that future structured surface.
    - For this change, the brief does not have an `api` contact surface; it changes prompt and validator behavior that future briefs with an `api` surface will use.
    - Reviewers should still flag a workflow-rule change when the proposed future rule is internally inconsistent, underspecified, untestable, incompatible with canonical docs, or missing touched-surface contracts needed for implementation.

### packaging

- API validator dependencies
  - dependency policy: no new parser dependency is expected for API validation; the parser is hand-rolled Python in package code.
  - removal/avoidance: API validation must not require `drafter`, API Elements, Node, npm/bun packages, or network-installed tooling.
  - dependency cleanup: remove any declared Drafter, API Blueprint validator, or API Blueprint validation installer dependency that is only used for `api` structured-surface validation.
  - compatibility constraints: preserve Python `>=3.11`; keep `pydbml` or the selected DBML path for persistence validation unchanged unless implementation discovers an existing packaging conflict.
  - release expectation: downstream projects that use `agent-flow sync` receive the new prompt guidance and CLI validation behavior from package templates/code.

### observability

- API grammar validation messages
  - behavior: validation failures identify the `api` surface, the grammar rule that failed, and a concise actionable detail.
  - location reporting: include the brief path and line number for indentation errors, malformed endpoint bullets, malformed field lines, unknown endpoint sections, invalid response statuses, duplicate type definitions, unknown type references, and invalid enum definitions when practical.
  - cardinality: do not include full endpoint payloads or whole parsed trees in error messages.
  - examples:
    - `api structured payload invalid: indentation must use exactly two spaces per level`
    - `api structured payload invalid: unknown endpoint section "side effects"; use notes for prose`
    - `api structured payload invalid: unknown type reference DataLocationResponse`
    - `api structured payload invalid: duplicate type definition ErrorResponse`

### tests

- API bullet parser unit coverage
  - behavior under test: the self-contained parser builds a bullet tree only for valid two-space-indented bullet input and rejects malformed indentation before semantic validation.
  - fixture/fake boundary: use in-memory `### api` payload strings and assert returned errors include stable codes/messages and source line numbers.
  - command or gate expectation: unit tests may call the parser directly, but at least one integration path must run through brief validation.
  - material negative cases: tabs, four-space nesting, indentation jumps, nonbullet lines, malformed endpoint bullets, unsupported methods, unknown top-level bullets, duplicate root `notes:`, and blank or empty API payloads.

- API semantic validation coverage
  - behavior under test: valid endpoint contracts parse and validate, including root `notes:`, endpoint `purpose` and `access`, `path`, `query`, `request.body`, optional `request.headers`, `responses`, anonymous nested objects, anonymous arrays with `field: []`, reusable response objects, reusable object types, reusable enum types, inline enum unions, scalar arrays, and field modifiers.
  - fixture/fake boundary: use small direct parser fixtures plus a Job Service-like fixture with `DataLocationResponse`, `DataLocationListResponse`, `ErrorResponse`, `DataLocationDatasetCategoryScope`, and `DataLocationDateTimezone`.
  - command or gate expectation: `validate_brief` reports `ok: true` for a python-backend fixture containing raw DBML and the new API bullet grammar.
  - material negative cases: API Blueprint headings, fenced API content, unknown endpoint child sections such as `side effects`, invalid response status, response with invalid type syntax, unknown reusable type reference, duplicate reusable type definition, enum definition with unquoted members, field prose outside `notes:`, and repeated standard headers when represented as endpoint-specific contract only if the grammar makes that detectable.

- Workflow and prompt coverage
  - behavior under test: rendered clarify and brief-review prompts instruct agents/reviewers to use the bullet grammar for `api`, raw DBML for `persistence`, and `notes:` as the only arbitrary prose escape hatch inside API payloads; brief-review prompt guidance scopes current structured-surface enforcement to actually touched surfaces and does not treat a future workflow-rule change as conflicting merely because it changes a current prompt default.
  - fixture/fake boundary: render prompts from package templates in mock projects whose enabled surfaces include `api` and `persistence`.
  - command or gate expectation: use existing render/sync paths; include at least one `.agent-flow/cli.sh agent validate brief <path>` subprocess-style assertion from a throwaway project.
  - material negative cases: prompts still instruct authors to use API Blueprint, mention Drafter as required for API validation, allow arbitrary prose outside `notes:`, or omit the exact two-space indentation rule.

## Context

The structured contact-surface work established parser-checkable payloads for high-risk contract sections. Its API direction used embedded API Blueprint and Drafter-style validation, while persistence used raw DBML. The new follow-up narrows the API format around the actual brief-authoring need: readable, local, compact endpoint contracts that can be validated without external tooling.

Job Service's data indexation brief is the motivating stress case. It contains a useful API contract but places large `Data Structures` definitions after the endpoints, which makes reviewers jump away from the first endpoint that needs a type. The proposed inline-first grammar keeps named types optional and local: authors name only the shapes they intend to reuse.

The repository's durable testing guidance favors workflow tests through throwaway project directories and compact fakes at outside-world boundaries. Because the API grammar has no outside-world parser dependency, most coverage can be ordinary Python unit tests plus focused CLI/workflow integration tests.

Configured canonical docs `<project-root>/ARCHITECTURE.md` and `<project-root>/docs/behaviors.md` were not present when this brief was clarified on July 8, 2026. Available docs were `docs/testing.md` and [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md).

## Edge Cases

- API Blueprint syntax under `### api`, including `#### Group`, `##### /path`, `###### GET`, `+ Request`, `+ Response`, or `#### Data Structures`, should fail as invalid bullet grammar rather than being translated or passed to Drafter.
- A valid Markdown list using four spaces per nesting level should fail because the API DSL requires exactly two spaces per nesting level.
- A field named type may be defined by response children, object field children, array item children, or quoted enum children; the validator should distinguish these by child shape and fail mixed child shapes outside `notes:`.
- `notes:` children may contain arbitrary nested bullets and text-like bullet content; type names and fields mentioned inside `notes:` do not define or reference reusable types.
- Shared headers and inherited JSON/auth behavior should be represented once in root `notes:` only when material; endpoint-level `headers:` should stay optional and endpoint-specific.
- `field: []` without children is invalid because anonymous array item shape is unknown; scalar arrays should use `field: string[]` or another explicit scalar array type.
- `204: empty` should not require child fields and should fail if body fields are supplied unless the implementation finds a clear reason to allow response notes only.
- Duplicate type definitions should fail even when identical, because allowing equality checks makes author intent and validator behavior harder to reason about.
- A type reference before its definition should fail unless it is defined earlier within the same response/request block in a way the implementation can prove without lookahead ambiguity; prefer definition before later reuse.

## Behavioral Test Scenarios

- A python-backend fixture brief with `api` and `persistence` contact surfaces contains raw DBML under `### persistence` and an API `### api` section with root `notes:`, `POST /data-locations`, `PUT /data-locations/{data_location_id}`, inline `DataLocationResponse`, inline reusable enums for `DataLocationDatasetCategoryScope` and `DataLocationDateTimezone`, anonymous `data:` objects, `data: []` list responses, and reused `ErrorResponse`; `agent validate brief` returns `ok: true`.
- The same fixture with API Blueprint headings and `+ Response` lines under `### api` returns `ok: false` with a `structured_surface_format_invalid` error naming `api`.
- A fixture with four-space indentation under `### api` returns `ok: false` with a line-specific indentation error.
- A fixture with `side effects:` as an endpoint child returns `ok: false` and points authors to `notes:` for prose.
- A fixture with `DataLocationResponse` reused before any definition returns `ok: false` with an unknown type reference error.
- A fixture with `ErrorResponse` defined twice returns `ok: false` with a duplicate type definition error.
- A fixture with enum members written as unquoted bullets under `DataLocationDatasetCategoryScope` returns `ok: false`.
- A python-lib fixture that does not list or include `api` or `persistence` preserves existing validation behavior.
- Rendered clarify/review-brief prompts for a backend-flavored mock project no longer mention API Blueprint as the `api` format and include the strict two-space bullet grammar expectations.

## Non-Goals

- Do not change the overall Change Brief Markdown format.
- Do not change the raw DBML `### persistence` contract except as needed to keep shared structured-surface validation plumbing coherent.
- Do not generate OpenAPI, API Blueprint, API clients, server code, docs sites, diagrams, or JSON Schema from the API bullet grammar.
- Do not add a general Markdown parser, Lark grammar, pyparsing grammar, Drafter wrapper, or Node-based API validator for this DSL.
- Do not migrate archived, done, or third-party briefs automatically.
- Do not require endpoint headers in ordinary briefs when headers are inherited, standard, or unrelated to the change.

## Open Questions

None.

## Accepted Assumptions / Risks

- Accepted assumption: API Blueprint support for `### api` is intentionally removed rather than kept as a compatibility mode.
- Accepted assumption: the parser is hand-rolled Python, heavily tested, and self-contained in its own module.
- Accepted assumption: named reusable types are optional; authors should name only shapes they expect to reference again.
- Accepted assumption: `notes:` is the only arbitrary prose escape hatch inside `### api`.
- Accepted assumption: exact two-space indentation is part of the user-visible format contract, even though broader Markdown allows other indentation widths.
- Accepted assumption: semantic completeness remains the responsibility of the independent brief reviewer; the parser enforces structure, references, and notation but does not prove business-rule completeness.
- Risk: a custom DSL can drift if prompt guidance, parser behavior, and tests are not kept together; this change should make the grammar contract explicit and cover it with parser and prompt tests.
- Risk: strict indentation may surprise authors who expect generic Markdown behavior; error messages need to be direct enough to make fixes obvious.

## High-Level Implementation Notes

- Add `agent_flow/api_surface.py` for the API bullet-tree parser, semantic validator, reusable type symbol table, and API-specific validation messages.
- Keep the parser implementation line-oriented: parse indentation and `- ` bullets into nodes first, then run semantic validation over the tree.
- Keep grammar regexes small and explicit for endpoint lines, status lines, field lines, header lines, enum literals, built-in types, named types, modifiers, and inline enum unions.
- Integrate through `agent_flow/structured_surfaces.py` so `validate_brief` continues to own structured-surface validation dispatch.
- Remove the API Blueprint heading-rebase translator and Drafter invocation path for API validation.
- Update package prompt templates first, then sync/render generated prompts so local `prompts/` reflect durable template behavior.
- Keep API parser errors compact and line-specific; do not return raw parse trees in validation output.

## Acceptance Criteria

- `.agent-flow/cli.sh agent validate brief <path>` validates `### api` with the new strict bullet grammar and rejects API Blueprint syntax.
- API validation is implemented entirely in Python with no external API parser command and no new parser dependency.
- `### api` parser validation enforces exact two-space indentation, bullet-only content, root `notes:`, endpoint structure, typed request/response fields, reusable object definitions, reusable enum definitions, duplicate definition failures, and unknown reference failures.
- Existing DBML `### persistence` validation continues to work.
- Briefs that do not touch `api` preserve existing validation behavior.
- Rendered clarify and brief-review prompts document the new API grammar and no longer instruct agents to use API Blueprint for `### api`.
- Rendered brief-review prompts scope structured-surface format enforcement to surfaces the reviewed brief actually touches, while still requiring future workflow-rule changes to be internally consistent, testable, and covered by the relevant touched surfaces.
- Tests cover parser unit behavior, semantic validation behavior, prompt rendering, and at least one CLI/workflow validation path through a throwaway project.

## Review Checklist

- API Blueprint and Drafter are fully removed from the API contact-surface contract and validation path.
- The API grammar examples keep reusable data structures local to the first endpoint that defines them.
- The parser is self-contained, readable, and isolated from generic Markdown parsing concerns.
- Error messages give authors enough line-specific context to fix indentation, grammar, and type-reference problems.
- Prompt templates and rendered prompts stay in sync.
- The change does not force structured formats onto unrelated contact surfaces or require headers where inherited conventions are enough.
