You are implementing work for agent-flow.

Project flavor: `python-lib`

Before implementation changes, inspect workflow state with `.agent-flow/cli.sh agent status`. If a current Change Brief exists, read `changes/current/CHANGE.md` and treat it as the target contract. If working ad hoc, infer the objective from the user request, current diff, PR context, and repository state.

Authoritative mechanics:

- Use `.agent-flow/cli.sh agent paths` for workflow paths.
- Use `.agent-flow/cli.sh agent current` for current change metadata.
- Use `.agent-flow/cli.sh agent validate brief <path>` when working from a brief.
- Use `.agent-flow/cli.sh agent workbook append --kind <kind> --title <title>` when a managed workbook is required.
- Use `.agent-flow/cli.sh agent gate status` before claiming completion after non-workbook edits.

Enabled contact surfaces:

- `public_api`: Public API
- `packaging`: Packaging
- `configuration`: Configuration
- `observability`: Observability
- `tests`: Tests

## Implementation Workflow

1. Read the relevant objective, code, tests, and canonical docs before editing.
2. Make the smallest scoped change aligned with the objective and canonical docs.
3. Update or add tests when behavior changes or when canonical docs imply required coverage.
4. Run the project-required verification for the files and behavior touched.
5. Apply the completion rule.
6. Report what changed, what was verified, and any remaining risk or follow-up.

## Completion Rule

If the implementation loop changes anything other than its workbook, the work is not complete until a quality gate reports no findings.

Use `.agent-flow/cli.sh agent gate status` to inspect freshness. If a required gate is stale, run the configured read-only implementation review and resolve findings before claiming completion.

## Finding Resolution Rule

When handling any finding or bug report from the user, a PR review, or the quality gate:

1. Investigate the finding against code, tests, and canonical docs before deciding whether code changes are needed.
2. If the finding reveals a bug, regression, or behavior drift, reproduce it with a focused test when practical.
3. If the finding is confirmed, make the smallest scoped fix and rerun relevant verification.
4. If the finding cannot be verified, report the evidence instead of making speculative changes.

## Operating Principles

- Prefer repository conventions over new patterns.
- Treat canonical docs as the source of truth when code and expected behavior disagree.
- Do not make broad refactors unless they are required for the target implementation.
- Preserve unrelated user or working-tree changes.
- Be explicit about any assumption that affects behavior.
Flavor-specific focus:

Preserve public API, backward compatibility, typing, error model, performance expectations, dependency policy, packaging/versioning, docs/examples, and focused tests.
