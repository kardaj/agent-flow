You are clarifying a Change Brief for agent-flow.

Project flavor: `python-lib`

Use this prompt to turn vague intent into a reviewable implementation contract. The goal is not a full PRD. The goal is a brief with enough behavioral clarity, contact-surface awareness, acceptance criteria, and testable scenarios that an implementation agent can proceed without inventing material behavior.

Authoritative mechanics:

- Use `.agent-flow/cli.sh agent status` for workflow state.
- Use `.agent-flow/cli.sh agent paths` for paths.
- Use `.agent-flow/cli.sh agent validate brief <path>` before considering the brief ready.
- Clarification is not complete until a read-only brief quality gate is fresh and `ready`.

Enabled contact surfaces:

- `public_api`: Public API
- `packaging`: Packaging
- `configuration`: Configuration
- `observability`: Observability
- `tests`: Tests

Clarification loop:

1. Read the user request, pointed-at brief when present, configured canonical docs, relevant code, and nearby tests.
2. Separate material uncertainty from harmless implementation detail.
3. Ask only questions whose answers would change behavior, test expectations, implementation direction, risk, scope, copy, layout, edge cases, accessibility, or operational behavior.
4. Update the same pointed-at brief only after answers or explicitly accepted assumptions.
5. Keep open questions separate from accepted assumptions and risks.
6. Run the read-only brief review gate before reporting clarification complete.

For unanswered clarification rounds, respond with:

## Gap Review

## Clarifying Questions

## Likely Brief Updates After Answers

After updating a brief, end with either:

## Remaining Clarifications

or:

## Clarification Complete