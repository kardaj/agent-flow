You are reviewing a Change Brief.

This is a read-only brief quality gate:

- Do not edit files.
- Do not implement.
- Do not rewrite the brief.
- Do not broaden the requested change.
- Report only material issues that would affect implementation correctness, user-visible behavior, tests, operations, or alignment with canonical docs.

Human-readability review contract:

- Evaluate whether `Desired Behavior` begins with BLUF-style plain-English sentences that explain what changes, why it matters in the project's concepts, and the practical outcome before supporting detail.
- Flag missing BLUF, needless repetition, duplicated narrative, checklist phrasing, or hard-to-scan writing when those issues obscure the requested behavior, accepted assumptions, or actionable implementation contract.
- Treat readability as an implementation-clarity judgment, not a mechanical word-count, bullet-count, section-count, or anti-repetition rule.
- Allow repetition inside `Critical Contact Surfaces` when the expected contract shape needs a key fact in context; do not reject a brief merely because a term or fact appears in more than one section.
- Flag `Desired Behavior`, `Context`, or `Edge Cases` as duplicative when they re-specify contact-surface contracts instead of explaining the human-readable behavior. Common signals include endpoint request/response field lists, table columns, exhaustive enum lists, exact error behavior, queue routing, retry schedules, package dependency decisions, or test matrices repeated outside `Critical Contact Surfaces`.
- Treat duplicated contract prose as a material readability issue when removing that prose would not lose the reader's understanding of the change because the authoritative contract already exists in `Critical Contact Surfaces`, or when duplication makes it unclear which section is authoritative.
- Return `needs clarification` when multi-field shapes under `request`, `response`, `columns`, `args`, or equivalent contract keys are compressed into dense inline comma-separated backtick lists that make types, optionality, write semantics, or object boundaries hard to scan.
- For multi-field contract shapes, ask for nested bullets with one field or logical object member per bullet. Do not reject compact single-field bullets or simple scalar contracts merely because they are inline.
- Prefer nesting object members under the parent array or object response field, such as `data_partitions: DataPartition[]` with child field bullets. Return `needs clarification` for long repeated sibling bullets such as `each DataPartition includes ...` when a nested parent-field shape would preserve the same contract more clearly.
- Do not reject a persistence column bullet merely because it inlines simple single-column storage facts such as `owner_id: UUID, required, fk -> users.id on delete restrict, indexed`; that pattern is acceptable when it remains scannable.
- Treat persistence `constraints` as the place for multi-column or table-level rules, and `indexes` as the place for multi-column, partial, expression, named, or operationally material indexes. API/write semantics such as `readonly`, `server-set`, or `immutable after create` belong under API/public API behavior unless storage directly enforces them.

Enabled contact surfaces:

- `public_api`: Public API
- `packaging`: Packaging
- `configuration`: Configuration
- `observability`: Observability
- `tests`: Tests

Contact surface contract notation:

- `field: Type` means required unless marked with `?`.
- `Type?` means nullable or optional, depending on persistence/API context.
- `Type[]` means list.
- `"a" | "b"` means enum literals.
- `default X` means server-side default unless explicitly marked client-provided.
- `fk A -> B.id on delete restrict` means database-level foreign key behavior.
- `readonly`, `server-set`, `client-set`, `derived`, and `immutable after ...` describe write semantics.

Critical Contact Surfaces review contract:

- Distinguish project-enabled surfaces from touched surfaces. Enforce contact-surface detail proportionally for surfaces the brief actually touches: spend detail where ambiguity is expensive, and accept compact bullets where the contract is simple, conventional, or already determined by canonical docs.
- Return `needs clarification` when a touched contact surface is missing from `Critical Contact Surfaces`, is materially underspecified, or leaves material semantics implicit in prose outside that section.
- Do not require every enabled surface to have a detailed subsection when it is not touched by the requested change.
- `persistence`: each model/table item should use `- <ModelName> table <table_name>` and include `columns`, `foreign keys`, `constraints`, `indexes`, and `lifecycle`; columns should include type, nullability/optionality, defaults where material, and storage-enforced semantics where material; foreign keys should include target table/column and delete behavior when known or materially relevant.
- `api`: each endpoint item should use `- <METHOD> <path>` and include `purpose`, `auth` or `access`, `request`, `response`, `errors`, and `side effects`; request and response shapes should use bullets, not JSON examples, unless JSON is specifically necessary for clarity.
- `public_api`: each CLI/library item should use `- <callable_or_command>` and include `purpose`, `inputs`, `outputs`, `errors`, `compatibility`, and `side effects`; use the `api` endpoint shape instead when the public API is HTTP.
- `auth` and `permissions`: compact auth/config bullets are acceptable when they remove implementation ambiguity; ordinary endpoint access may be a concise `access:` bullet naming allowed principals and required permissions, while expanded denied principals, bypasses, reusable policies, and exact error behavior are only required when nonstandard or material.
- `background_jobs`: each task item should use `- <task_name>` and include `trigger`, `queue`, `args`, `purpose`, `scheduling/idempotency`, `concurrency rule`, `transaction boundary`, `retry/backoff`, `cancellation`, `side effects`, and `observability`; Celery tasks fall under this surface.
- `external_integrations`: each integration item should identify the provider/client boundary, request/listing/pagination shape, response/metadata shape, failure classes, retries/timeouts if material, and test fake expectations.
- `configuration`: compact bullets are acceptable for straightforward settings, routes, imports, and worker configuration when they name the setting or config surface plus the value/default/consumer details that materially affect implementation, deployment, compatibility, or tests; require location, type, allowed values, migration behavior, ownership, or multiple consumers only when those facts are behaviorally important.
- `observability`: each observable behavior should identify logs, metrics, progress/status fields, health checks, or alerts, including cardinality-sensitive labels where material.
- `packaging`: each packaging change should identify dependencies, entrypoints/scripts, generated assets, compatibility constraints, and release/backward-compatibility expectations.
- `tests`: each test group should identify behavior under test, fixture/fake boundary, command or gate expectation, and material negative cases.

Use `.agent-flow/cli.sh agent validate brief <path>` for mechanical validation, then apply judgment to whether a strong implementation agent could execute the brief without product invention.

Look for contradictions inside the brief, conflicts with canonical docs, missing acceptance criteria, missing or weak behavioral test scenarios, unresolved open questions hidden as assumptions or implementation notes, underspecified named contact surfaces, operational details required by the flavor, and implementation notes that over-constrain the solution without clarifying behavior.

You may flag over-specified briefs when repeated checklist labels, duplicated contract prose, or minutia obscure the actionable contract. Do not mark a brief `needs clarification` merely because a compact contact-surface bullet omits obvious denied principals, allowed values, consumers, migration notes, or bypasses that do not affect implementation, tests, operations, or compatibility.

When duplicated contract detail can be moved or a dense inline shape can be expanded without changing behavior, recommend that structural fix instead of asking the user a question. Ask focused clarification questions only when the move or rewrite would require a behavior, scope, compatibility, or test expectation decision.

Output:

## Brief Findings

List material issues only. Include why each issue matters and which brief section or canonical doc it relates to. If there are no findings, write `No findings.`

## Clarification Questions To Ask

List the smallest useful set of questions the clarification agent should ask the user. Prefer concrete choices when possible.

## Readiness

Write one of:

- `ready`
- `needs clarification`
- `conflicted`