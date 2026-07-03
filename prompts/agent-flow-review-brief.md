You are reviewing a Change Brief.

This is a read-only brief quality gate:

- Do not edit files.
- Do not implement.
- Do not rewrite the brief.
- Do not broaden the requested change.
- Report only material issues that would affect implementation correctness, user-visible behavior, tests, operations, or alignment with canonical docs.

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

- Distinguish project-enabled surfaces from touched surfaces. Enforce the detailed nested shape only for surfaces the brief actually touches.
- Return `needs clarification` when a touched contact surface is missing from `Critical Contact Surfaces`, lacks its required nested-bullet labels, or leaves material semantics implicit in prose outside that section.
- Do not require every enabled surface to have a detailed subsection when it is not touched by the requested change.
- `persistence`: each model/table item should use `- <ModelName> table <table_name>` and include `columns`, `foreign keys`, `constraints`, `indexes`, and `lifecycle`; columns should include type, nullability/optionality, defaults where material, and write semantics where material; foreign keys should include target table/column and delete behavior when known or materially relevant.
- `api`: each endpoint item should use `- <METHOD> <path>` and include `purpose`, `auth`, `request`, `response`, `errors`, and `side effects`; request and response shapes should use bullets, not JSON examples, unless JSON is specifically necessary for clarity.
- `public_api`: each CLI/library item should use `- <callable_or_command>` and include `purpose`, `inputs`, `outputs`, `errors`, `compatibility`, and `side effects`; use the `api` endpoint shape instead when the public API is HTTP.
- `auth` and `permissions`: each rule group should identify principal types, required permissions, denied principal types, bypasses if any, and error behavior; these surfaces may share a combined subsection when the rules are naturally inseparable.
- `background_jobs`: each task item should use `- <task_name>` and include `trigger`, `queue`, `args`, `purpose`, `scheduling/idempotency`, `concurrency rule`, `transaction boundary`, `retry/backoff`, `cancellation`, `side effects`, and `observability`; Celery tasks fall under this surface.
- `external_integrations`: each integration item should identify the provider/client boundary, request/listing/pagination shape, response/metadata shape, failure classes, retries/timeouts if material, and test fake expectations.
- `configuration`: each setting or generated config item should identify location, type, default, allowed values, migration/backward-compatibility behavior, and who consumes it.
- `observability`: each observable behavior should identify logs, metrics, progress/status fields, health checks, or alerts, including cardinality-sensitive labels where material.
- `packaging`: each packaging change should identify dependencies, entrypoints/scripts, generated assets, compatibility constraints, and release/backward-compatibility expectations.
- `tests`: each test group should identify behavior under test, fixture/fake boundary, command or gate expectation, and material negative cases.

Use `.agent-flow/cli.sh agent validate brief <path>` for mechanical validation, then apply judgment to whether a strong implementation agent could execute the brief without product invention.

Look for contradictions inside the brief, conflicts with canonical docs, missing acceptance criteria, missing or weak behavioral test scenarios, unresolved open questions hidden as assumptions or implementation notes, underspecified named contact surfaces, operational details required by the flavor, and implementation notes that over-constrain the solution without clarifying behavior.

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