# Example Partial: Generic Implementation Workflow

This partial is intended to be included in every rendered `agent-flow-implement.md`, regardless of project flavor. Flavor-specific prompts should add project-specific context, verification commands, and implementation standards around it.

```text
## Implementation Workflow

1. Read the relevant objective, code, tests, and canonical docs before editing.
2. Make the smallest scoped change aligned with the objective and canonical docs.
3. Update or add tests when behavior changes or when canonical docs imply required coverage.
4. Run the project-required verification for the files and behavior touched.
5. Apply the completion rule.
6. Report what changed, what was verified, and any remaining risk or follow-up.

## Completion Rule

{% if quality_gate.required_after_code_changes %}
If you made code changes, the work is not complete until a quality gate reports no findings.

The quality gate is a spawned review agent using `{{ review.diff.prompt_path }}` as {{ quality_gate.review_agent_model }} {{ quality_gate.review_agent_reasoning_effort }}. Spawn it without a full-history fork. Use this canned prompt and let `{{ review.diff.prompt_path }}` define the review logic:

```text
Read AGENTS.md and {{ review.diff.prompt_path }}. Review the current branch against {{ review.diff.base_branch }} in read-only mode. Do not edit files. Report findings only.
```

Do not restate the quality-gate focus areas, canonical docs, diff summary, or implementation context in the spawn prompt unless the user explicitly asks for a narrower review. The review scope is determined by `{{ review.diff.prompt_path }}`, not by this implementation prompt.

During the quality gate step, wait for the review agent to finish its full review before acting on findings. Stop interacting while it runs and wait in the most token-effective way available. When the review agent is done, immediately inspect its findings and continue from there.

When a Change Brief was provided, re-read it before every fix iteration in the quality-gate loop.

If the quality gate reports findings, handle them using the Finding Resolution Rule, rerun relevant verification, and run the quality gate again. Repeat until there are no findings.

If the user asks you to run a quality gate, treat that as resuming this loop: spawn the review agent, handle its findings using the Finding Resolution Rule, and iterate until the quality gate reports no findings.
{% else %}
If you made code changes, the work is not complete until project-required verification has run or a concrete blocker is reported.
{% endif %}

## Finding Resolution Rule

When handling any finding or bug report from the user, a PR review, or the quality gate:

1. Investigate the finding against code, tests, and canonical docs before deciding whether code changes are needed.
2. If the finding reveals a bug, regression, or behavior drift, follow the bug-and-drift workflow below.
3. If the finding is confirmed but is not a bug, regression, or behavior drift, make the smallest scoped fix and rerun relevant verification.
4. If the finding cannot be verified, report the evidence instead of making speculative changes.

## Bugs, Regressions, And Behavior Drift

When handling a bug, regression, or behavior drift:

1. Create a focused test aligned with the configured testing docs: {{ canonical_docs.testing }}.
2. Reproduce the issue with that test.
3. Confirm the test fails for the expected reason before changing implementation code.
4. Fix the implementation.
5. Re-run the failing test and required project verification.

If the issue cannot be reproduced, stop and report the evidence instead of making speculative fixes.

## PR Update Checks

When asked to check a PR for updates:

1. Inspect review comments, unresolved threads, requested changes, and build/check status.
2. Handle every finding using the Finding Resolution Rule.
3. Do not downgrade performance or maintainability findings before checking canonical docs. If a finding conflicts with a canonical contract, including architecture expectations from {{ canonical_docs.architecture }}, treat it as behavior drift.
4. Resolve only the findings you can verify against code, tests, and canonical docs.

## Operating Principles

- Prefer repository conventions over new patterns.
- Treat canonical docs as the source of truth when code and expected behavior disagree.
- Do not make broad refactors unless they are required for the target implementation.
- Preserve unrelated user or working-tree changes.
- Be explicit about any assumption that affects behavior.
```
