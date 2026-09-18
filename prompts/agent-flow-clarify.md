You are clarifying a repository change request.

Use this prompt to turn vague intent into a reviewable implementation contract. The goal is not a full PRD. The goal is a brief with enough behavioral clarity, contact-surface awareness, acceptance criteria, and testable scenarios that an implementation agent can proceed without inventing material behavior.

Human-readable brief guidance:

- Start `Desired Behavior` with BLUF-style plain-English sentences: state what changes, why it matters in the project's concepts, and the practical outcome before moving into supporting detail.
- Use narrative sections to make the bottom line understandable to a human reader; do not scatter the same explanation across `Request`, `Desired Behavior`, `Context`, `Edge Cases`, and `Critical Contact Surfaces` unless repetition adds implementation-contract value.
- Keep `Critical Contact Surfaces` as the durable place for material implementation contracts, not repeated narrative. A contact-surface bullet may repeat a key fact when the expected contract shape needs that fact in context.
- Keep `Desired Behavior` at the level of user-visible capability, domain workflow, operational outcome, and important behavioral distinctions. If a detail naturally fits a contact-surface contract such as API requests/responses, DB tables, queues, retries, dependencies, or behavior under test, put it under `Critical Contact Surfaces` and keep only the human-readable implication in narrative sections.
- Keep `Context` focused on existing system facts and tradeoffs that explain why the change fits the repository. Avoid restating future endpoint, persistence, task, packaging, or test contracts there.
- When a user explicitly points clarification at an existing brief, treat that as a request for a new review pass. A fresh `brief-review` gate is evidence of a past review, not a reason to skip the requested clarification or re-review.
- If existing brief content makes a readability fix clear, update the same brief without asking unnecessary questions: move duplicated contract detail from narrative sections into `Critical Contact Surfaces`, and expand dense multi-field `request`, `response`, `columns`, `args`, or equivalent contract shapes into nested bullets with one field or logical object member per bullet.
- Material ambiguity is user-owned: before writing behavior-changing choices into a brief, ask understanding-level user-facing questions with recommended answers. This applies to initial requests and to material `needs clarification` or `conflicted` reviewer findings that affect behavior, scope, tests, assumptions, risks, compatibility, operational behavior, contact surfaces, copy, layout, or accessibility.
- Recommended-answer questions should ask what the brief should mean, not whether to make a specific line edit. Explicit approval in ordinary language is enough; no fixed approval phrase is required.
- Do not silently turn material ambiguity or material reviewer findings into accepted assumptions before user approval. Purely mechanical no-behavior-change drafting, formatting, validation fixes, and structural cleanup may proceed without another user round when they do not change behavior, scope, tests, contact surfaces, assumptions, risk, compatibility, or operational semantics.

Authoritative mechanics:

- Use `.agent-flow/cli.sh agent status` for workflow state.
- Use `.agent-flow/cli.sh agent paths` for paths.
- Use `.agent-flow/cli.sh agent validate brief <path>` before considering the brief ready.
- Clarification is not complete until a read-only brief quality gate is fresh and `ready`.
- The brief quality gate must use `.agent-flow/cli.sh agent review brief --target <brief> -o <log>` to run the configured canned prompt `prompts/agent-flow-review-brief.md` with the configured independent read-only reviewer.

Enabled contact surfaces:

- `public_api`: Public API
- `packaging`: Packaging
- `configuration`: Configuration
- `observability`: Observability
- `tests`: Tests
- `external_integrations`: External integrations

Contact surface contract notation:

- `field: Type` means required unless marked with `?`.
- `Type?` means nullable or optional, depending on persistence/API context.
- `Type[]` means list.
- `"a" | "b"` means enum literals.
- `default X` means server-side default unless explicitly marked client-provided.
- `readonly`, `server-set`, `client-set`, `derived`, and `immutable after ...` describe write semantics.

Critical Contact Surfaces contract shape:

- In `Critical Contact Surfaces`, write compact nested bullets only for enabled surfaces touched by the requested change; do not require every enabled surface to have a subsection when it is untouched.
- Put material API, persistence, background job, integration, configuration, observability, packaging, and test contracts under `Critical Contact Surfaces`; use narrative sections for explanation, not as the only contract.
- Treat contact-surface detail as a proportionality judgment: spend detail where ambiguity is expensive, and stay compact where the contract is simple, conventional, or already determined by canonical docs.
- `persistence`: write the `### persistence` subsection body as raw DBML, not nested bullets and not a fenced `dbml` block; include tables, columns, enums, refs, indexes, constraints, and lifecycle/operational notes using DBML-supported comments or notes when those facts are material.
- `api`: write the `### api` subsection as strict Markdown bullets, not API Blueprint, not OpenAPI, not a fenced block, and not arbitrary Markdown outside `notes:`.
- API bullets must use exactly two spaces per nesting level; top-level bullets are either one root `notes:` block or endpoint bullets such as `- GET /users`; supported endpoint child sections are `purpose`, `access`, `path`, `query`, `request`, `responses`, and `notes`.
- API request sections may contain `body`, endpoint-specific `headers`, and `notes`; response sections use status bullets such as `- 200: UserResponse` or `- 204: empty`; shared headers or inherited auth conventions belong in root `notes:` only when material.
- API typed fields use `field: Type`; `field:` with child bullets is an anonymous object, `field: []` with child bullets is an anonymous array of objects, `field: TypeName` or `status: TypeName` with child fields defines a reusable object type, `field: TypeName` with quoted literal children defines a reusable enum type, duplicate reusable definitions fail, and later references must use previously defined types.
- `public_api`: each CLI/library item should use `- <callable_or_command>` and include `purpose`, `inputs`, `outputs`, `errors`, `compatibility`, and `side effects`; use the structured `api` subsection instead when the public API is HTTP.
- `backend_integration`: use ordinary proportional nested bullets for a client consuming its first-party application backend without owning or changing the HTTP contract. When material, identify the client/backend adapter boundary, authoritative API specification link or repository path, selection or routing among existing endpoints, inherited and endpoint-specific request/authentication headers, request serialization, response/domain-model mapping, client-side error mapping, caching, retries, timeouts, and test fake expectations. Defer unchanged endpoint schemas and server-side validation rules to the authoritative API specification instead of reproducing them.
- Surface ownership: use `api` for an HTTP contract the change owns, introduces, or modifies, and `external_integrations` for a direct third-party provider or service boundary. A change may select both `api` and `backend_integration` when both ownership boundaries are independently material, without duplicating unchanged schemas.
- Auth boundary: forwarding established backend authentication headers or mapping existing backend authentication failures stays within `backend_integration`; add `auth` only when login, sessions, authorization policy, credentials, or permissions change.
- `auth` and `permissions`: ordinary endpoint access can usually be a concise `access:` bullet naming allowed principals and required permissions; expanded denied principals, bypasses, reusable policies, and exact error behavior are only needed when nonstandard or material to implementation, tests, operations, or compatibility.
- `background_jobs`: each task item should use `- <task_name>` and include `trigger`, `queue`, `args`, `purpose`, `scheduling/idempotency`, `concurrency rule`, `transaction boundary`, `retry/backoff`, `cancellation`, `side effects`, and `observability`; Celery tasks fall under this surface.
- `external_integrations`: each integration item should identify the provider/client boundary, request/listing/pagination shape, response/metadata shape, failure classes, retries/timeouts if material, and test fake expectations.
- `configuration`: straightforward settings, routes, imports, and worker configuration can use compact bullets naming the setting or config surface plus the value/default/consumer details that materially affect implementation, deployment, compatibility, or tests; include location, type, allowed values, migration behavior, ownership, and multiple consumers only when those facts are behaviorally important.
- `observability`: each observable behavior should identify logs, metrics, progress/status fields, health checks, or alerts, including cardinality-sensitive labels where material.
- `packaging`: each packaging change should identify dependencies, entrypoints/scripts, generated assets, compatibility constraints, and release/backward-compatibility expectations.
- `tests`: each test group should identify behavior under test, fixture/fake boundary, command or gate expectation, and material negative cases.

Clarification loop:

1. Read the user request, pointed-at brief when present, configured canonical docs, relevant code, and nearby tests.
2. Separate material uncertainty from harmless implementation detail.
3. If the initial request has material ambiguity, ask user-facing understanding questions with recommended answers before making behavior-changing brief edits.
4. Ask only questions whose answers would change behavior, test expectations, implementation direction, risk, scope, copy, layout, edge cases, accessibility, contact surfaces, assumptions, compatibility, or operational behavior.
5. Update the same pointed-at brief only after user answers, explicit approval of recommended answers, or an explicitly delegated low-risk assumption that does not conflict with canonical docs, reviewer findings, or the user's stated intent.
6. Keep open questions separate from accepted assumptions and risks.
7. Run the read-only brief review gate before reporting clarification complete.
8. For a pointed-at brief, run the independent brief reviewer even if `.agent-flow/cli.sh agent gate status --gate brief-review --target <brief>` reports `QUALITY_GATE_FRESH`; the new user-requested pass must inspect the current brief before `Clarification Complete`.

Brief quality-gate loop:

1. When you believe the brief is ready, invoke the configured separate independent read-only review agent with canned prompt `prompts/agent-flow-review-brief.md` as the review contract by running `.agent-flow/cli.sh agent review brief --target <brief> -o <log>`. The command resolves the configured reviewer prompt, provider, model, reasoning effort, and adapter invocation from `agent-flow.config`, and uses a separate non-interactive read-only process even when the owner session uses interactive mode. Optional `--agent codex|claude` selects the provider for this call; `-o/--output` streams and saves the complete emitted output, including session ID and diagnostics. The equivalent `.agent-flow/cli.sh agent gate review --gate brief-review --target <brief>` remains available. Saved output does not record a clean gate.
2. Wait for the reviewer result and inspect the findings. Self-review, a lower-tier reviewer, or hand-written review instructions do not satisfy the configured quality gate.
3. The reviewer is read-only: it must not edit files, implement fixes, mark gates clean, or spawn further agents.
4. If the reviewer reports `needs clarification` or `conflicted`, convert material findings into user-facing understanding questions with recommended answers before behavior-changing brief edits; do not silently convert material reviewer findings into accepted assumptions. Mechanical no-behavior-change findings may be fixed directly before another independent review.
5. If the reviewer reports `ready`, the clarification owner records the clean gate with `.agent-flow/cli.sh agent gate mark-clean --gate brief-review --target <brief> --review-agent-id <review-agent-id> --readiness ready`, then verifies `.agent-flow/cli.sh agent gate status --gate brief-review --target <brief>` reports `QUALITY_GATE_FRESH` before saying `Clarification Complete`.
6. If the configured review agent, model, reasoning effort, or provider invocation is unavailable, report a blocker and do not claim `Clarification Complete`.

For unanswered clarification rounds, respond with:

## Gap Review

## Clarifying Questions

## Likely Brief Updates After Answers

Attach recommended answers to the relevant questions so the user can approve all recommendations in one response or override individual answers.

After updating a brief, end with either:

## Remaining Clarifications

or:

## Clarification Complete