# Testing

This project tests workflow behavior at the same boundary users and agents exercise it. Prefer focused tests that create disposable project directories, run the CLI or project API through those directories, and assert the files, outputs, and state transitions that make up the workflow contract.

## Tooling

- Run Python tooling through `uv run --active`; do not call `python`, `pytest`, `ruff`, or `pip` directly.
- For edited Python files, run `uv run --active ruff check --fix` and `uv run --active ruff format`.
- Prefer focused test commands for the touched module or scenario while iterating, then use the relevant quality gate before claiming implementation complete.

## CLI And Workflow Tests

- Test CLI behavior through subprocess calls from mock throwaway project directories when the behavior involves installed assets, rendered prompts, wrappers, config discovery, gates, workbooks, or project-local state.
- Assert user-visible workflow outcomes: created files, preserved files, rendered prompt text, status JSON, gate state, command exit behavior, and project-local metadata.
- For sync, init, install, and migration behavior, assert the target project filesystem contract rather than only internal helper return values.
- When idempotency matters, capture byte content or content hashes for the managed outputs and verify repeated commands do not rewrite files whose effective content is unchanged.
- Keep fixture projects small and explicit so test failures explain the workflow rule being protected.

## Outside-World Boundaries

- Treat Git, network calls, clocks, package indexes, subprocesses, hosted services, and filesystems outside the workflow contract as outside-world dependencies.
- Put each outside-world concern behind a small interface that describes the behavior the application needs.
- Production code should use concrete adapters for those interfaces; tests should use the thinnest useful stateful fake that replaces side effects with in-memory behavior.
- Share safe logic between real adapters and fakes, and keep the split at the side-effect boundary so tests exercise the same parsing, decisions, validation, and state transitions as production code whenever practical.
- Extend fakes to model relevant external conditions such as missing tools, command failures, stale metadata, bad responses, unavailable services, corrupt artifacts, and timeout-like outcomes.

## Templates, Prompts, And Generated Assets

- Durable behavior belongs in config, package templates, project docs, or production code; prompts are rendered on demand and are verification targets, not the durable source of prompt behavior.
- When a change touches package prompt templates, verify the model-facing prompt text the CLI serves with `.agent-flow/cli.sh agent prompt <mode>`, not a file written into the project.
- For project-local template overrides, test the distinction between intentional overrides and package-owned defaults.

## Test Shape

- State the behavior under test in terms of the project contract, not only implementation functions.
- Name the fixture or fake boundary when the test substitutes outside-world behavior.
- Include material negative cases when they protect against plausible regressions, such as stale metadata, corrupt artifacts, missing config, unchanged version with changed source, or repeated commands dirtying generated files.
- Avoid broad monkeypatching when a compact fake or helper seam can express the condition more clearly.
- Keep tests executable documentation: a future maintainer should be able to read the setup and assertions to understand the workflow rule.
