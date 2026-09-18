You are implementing a repository change.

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
- `external_integrations`: External integrations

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

Implementation quality-gate loop:

1. Invoke the configured separate independent read-only review agent with canned prompt `prompts/agent-flow-review.md` as the review contract by running `.agent-flow/cli.sh agent review implementation -o <log>`. The command resolves the configured reviewer prompt, provider, model, reasoning effort, and adapter invocation from `agent-flow.config`, and uses a separate non-interactive read-only process even when the owner session uses interactive mode. Optional `--agent codex|claude` selects the provider for this call; `-o/--output` streams and saves the complete emitted output, including session ID and diagnostics. The equivalent `.agent-flow/cli.sh agent gate review --gate implementation-review` remains available. Saved output does not record a clean gate; after `ready`, the owner separately uses `.agent-flow/cli.sh agent gate mark-clean --gate implementation-review --target <path> --review-agent-id <id>` and verifies freshness.
2. Wait for the reviewer result. Self-review, a lower-tier reviewer, or an ad hoc diff summary does not satisfy the configured quality gate.
3. The reviewer is read-only: it must not edit files, implement fixes, mark gates clean, or spawn further agents.
4. For managed work, immediately append a summarized `review` workbook entry with the gate iteration, review-agent id, readiness, actionable findings or `No findings`, and material scope notes. Do not paste the full review transcript.
5. Before resolving each review/fix iteration, re-read the active Change Brief or objective and use that fresh contract when investigating findings.
6. Investigate each finding against the freshly read brief or objective, code, tests, and canonical docs. Fix valid findings with the smallest scoped change, rerun relevant verification, then append a `review-resolution` workbook entry mapping each finding to its disposition, implementation action, changed files, and verification evidence; repeat the independent review/fix loop until the reviewer reports `ready`.
7. If a finding is invalid, already addressed, out of scope, or blocked, record the evidence in the resolution entry rather than making speculative changes.
8. If the configured review agent, model, reasoning effort, or provider invocation is unavailable, report a blocker and do not claim implementation completion or gate freshness.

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
Repository-specific focus:

Preserve public API, backward compatibility, typing, error model, performance expectations, dependency policy, packaging/versioning, docs/examples, and focused tests.
