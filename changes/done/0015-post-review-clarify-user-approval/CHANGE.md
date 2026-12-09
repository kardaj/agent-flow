---
id: 0015-post-review-clarify-user-approval
sequence: 15
slug: post-review-clarify-user-approval
status: done
created_at: 2026-07-08T18:09:09+02:00
started_at: 2026-07-08T18:28:47+02:00
finished_at: 2026-07-08T18:54:41+02:00
branch: change/0015-post-review-clarify-user-approval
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

Change the clarify loop so the clarification agent does not silently rewrite a brief around its own interpretation when material intent is ambiguous. The agent should ask the user understanding-level questions with recommended answers before making behavior-changing brief edits, including both initial request clarification and post-review material findings.

## Desired Behavior

The clarify owner must keep the user in control of the implementation contract before writing material assumptions into a brief. When the user's request or later reviewer feedback leaves behavior, scope, tests, assumptions, risks, compatibility, operational behavior, or contact surfaces materially ambiguous, the agent should ask concise understanding-level questions with recommended answers before making behavior-changing brief edits.

This matters because the clarify loop is supposed to turn vague intent into a shared contract, not let an agent, or an agent plus reviewer, converge on a contract the user never agreed to. The practical outcome is that the user can reply with explicit approval, such as agreeing with the recommended answers, and only then should the clarify agent update the brief and continue validation or the required review gate.

The questions should be about the meaning of the brief, not about specific line edits. For example, the agent should ask whether a reviewed ambiguity should be resolved by a recommended behavior or scope choice, not whether to insert a particular sentence at a particular location.

Purely mechanical drafting and cleanup remains allowed without another user round when it does not change behavior, scope, tests, contact surfaces, assumptions, risk, compatibility, or operational semantics. Examples include creating an initial brief from clear user intent, moving already-decided duplicated contract detail into `Critical Contact Surfaces`, expanding dense field shapes into nested bullets, or fixing formatting required by validators.

## Critical Contact Surfaces

### configuration

- `agent_flow/assets/templates/prompts/clarify.md.j2`
  - location: durable clarify owner prompt template that renders to project-local `<project-root>/prompts/agent-flow-clarify.md`.
  - behavior: update the clarification loop instructions so material ambiguity in the initial user request requires user-facing understanding questions with recommended answers before behavior-changing brief edits.
  - behavior: update the brief quality-gate loop instructions so material reviewer findings require user-facing understanding questions with recommended answers before behavior-changing brief edits.
  - approval contract: explicit user approval is interpreted by the clarify agent from the conversation; no fixed approval phrase is required.
  - response shape: unanswered clarification rounds should use `## Gap Review`, `## Clarifying Questions`, and `## Likely Brief Updates After Answers`; recommended answers should be attached to the relevant questions when the agent proposes an interpretation.
  - mechanical-cleanup exception: prompt may still allow clear-intent drafting and no-behavior-change structural or formatting fixes without asking another question.
  - compatibility: keep existing independent read-only reviewer requirements, configured canned prompt path, configured model/reasoning effort, validation commands, gate mark-clean flow, and `Clarification Complete` rules.

- `<project-root>/prompts/agent-flow-clarify.md`
  - location: generated project-local prompt refreshed by `agent-flow sync`.
  - behavior: after sync, rendered instructions match the durable template contract for user approval before behavior-changing edits from material ambiguity.
  - compatibility: remains derivable generated output; do not treat it as the durable source of prompt behavior.

### observability

- clarify-loop user messages
  - behavior: unanswered clarification rounds should continue using the existing response shape with `## Gap Review`, `## Clarifying Questions`, and `## Likely Brief Updates After Answers`.
  - behavior: recommended answers should be visible in the clarification questions so the user can approve all recommendations in one response or override individual answers.
  - behavior: `## Clarification Complete` remains reserved for a valid brief with a fresh ready `brief-review` gate.
  - compatibility: no new machine-readable status, telemetry, log, metric, or gate state is required.

### tests

- rendered clarify prompt tests
  - behavior under test: default prompt rendering tells the clarify owner that material ambiguity in the initial request must become user-facing questions with recommended answers before behavior-changing brief edits.
  - behavior under test: default prompt rendering tells the clarify owner that material `needs clarification` or `conflicted` reviewer findings must be converted into user-facing questions with recommended answers before behavior-changing brief edits.
  - fixture/fake boundary: use existing prompt-rendering tests for prompt text that is cheaper to assert directly than through an integration scenario.
  - command or gate expectation: run through the normal `uv run --active` test command used by the repository.
  - material negative cases: the rendered prompt must not allow the owner to silently convert material ambiguity or material reviewer findings into accepted assumptions and edit the brief without user approval.

- pointed-at or future clarify-loop harness scenarios
  - behavior under test: when an initial request leaves material ambiguity, the fake clarify owner must stop with user questions and recommended answers before editing the brief around its own invented behavior.
  - behavior under test: when a fake brief reviewer reports material ambiguity, the fake clarify owner must stop with user questions and recommended answers before editing the brief.
  - fixture/fake boundary: if the `0012` clarify-loop harness exists when this is implemented, add the scenario there; otherwise, keep focused coverage in existing prompt tests without creating a second harness prematurely.
  - command or gate expectation: when covered through the harness, the scenario should exercise `.agent-flow/cli.sh clarify ...` in a dummy project and assert the brief is unchanged until simulated explicit user approval is provided.
  - material negative cases: a scenario should fail if the fake clarify owner edits the brief immediately after material ambiguity or material review findings without an approval step.

## Context

The current clarify prompt tells the agent to ask only questions whose answers would change behavior, test expectations, implementation direction, risk, scope, copy, layout, edge cases, accessibility, or operational behavior. That is the right filter, but the prompt should also make clear that the agent must ask those material questions before writing invented behavior into the brief.

The current clarify prompt also requires a separate independent read-only brief reviewer and says material review findings feed back into clarification questions, accepted assumptions, brief updates, and another review. That improved review rigor, but it leaves room for the clarify owner to treat reviewer feedback as permission to decide the user's intent and edit the brief.

The repository's prompt workflow philosophy separates owner-agent and reviewer-agent responsibilities. This change tightens the owner side: the reviewer can identify ambiguity, but the clarify owner should bring material understanding choices back to the user before changing the contract.

The existing brief-review prompt already tells reviewers to recommend structural fixes instead of asking user questions when duplicated detail can be moved or dense shapes can be expanded without changing behavior. This change preserves that efficient path for mechanical cleanup while preventing material post-review assumptions from being silently written into the brief.

## Edge Cases

- If the initial user request is clear enough to draft a brief without inventing material behavior, the clarify owner may create or update the brief before review.
- If the initial user request requires choosing behavior, scope, test expectations, compatibility, contact surfaces, assumptions, risks, copy, layout, accessibility, or operational behavior, the clarify owner must ask the user before editing the brief around that choice.
- If the reviewer reports only no-behavior-change readability or formatting issues, the clarify owner may fix the brief directly, validate it, and rerun the review gate.
- If a reviewer finding implies a behavior, scope, test, compatibility, contact-surface, assumption, risk, copy, layout, accessibility, or operational decision, the clarify owner must ask the user before editing.
- If the user explicitly approves the recommended answers in ordinary language, the clarify owner may update the brief according to those answers without requiring a magic phrase.
- If the user partially approves and partially corrects the recommendations, the clarify owner should update only the agreed understanding and ask any remaining material questions.
- If a requested post-review edit conflicts with canonical docs or existing system facts, the clarify owner should surface the conflict in the question instead of hiding it as an accepted assumption.
- If a user explicitly asks the agent to make the decision for them, the clarify owner may record that as an accepted assumption only when the decision is low risk and does not contradict reviewer findings, canonical docs, or the user's stated intent.

## Behavioral Test Scenarios

- A rendered default clarify prompt includes instructions that material ambiguity in the initial request requires user-facing understanding questions with recommended answers before behavior-changing brief edits.
- A rendered default clarify prompt includes instructions that material `needs clarification` or `conflicted` brief-review findings require user-facing understanding questions with recommended answers before behavior-changing brief edits.
- A rendered default clarify prompt preserves the exception for clear-intent drafting and no-behavior-change mechanical cleanup.
- A rendered default clarify prompt no longer suggests that material ambiguity or material review findings can be turned directly into accepted assumptions and brief edits without user approval.
- In a harness-backed scenario when available, an initial request contains a material ambiguity; the clarify loop presents recommended-answer questions and leaves the brief unchanged until simulated explicit approval arrives.
- In a harness-backed scenario when available, a fake reviewer returns a material ambiguity; the clarify loop presents recommended-answer questions and leaves the brief unchanged until simulated explicit approval arrives.
- In a harness-backed scenario when available, simulated explicit approval of all recommended answers lets the fake clarify owner update the brief, validate it, rerun the independent brief review, and record a fresh ready gate.

## Non-Goals

- Do not change the brief-reviewer's read-only role; reviewers still must not edit files, implement fixes, mark gates clean, or spawn agents.
- Do not add new gate names, readiness values, state files, or CLI commands.
- Do not require a fixed approval phrase such as "yes" or "use the recommended answers"; the clarify agent should understand explicit approval from the conversation.
- Do not require user approval for purely mechanical no-behavior-change formatting or structural cleanup.
- Do not require user approval before drafting from a clear request that does not require invented material behavior.
- Do not require a full semantic natural-language evaluator for approval detection.
- Do not change implementation-loop review behavior in this brief.

## Open Questions

None.

## Accepted Assumptions / Risks

- The clarify agent is expected to understand explicit user approval from natural language, so the prompt should describe the approval contract rather than define a rigid phrase parser.
- Recommended answers reduce user friction because the user can approve all proposed understanding choices at once, while still preserving the opportunity to correct the contract before edits.
- The existing `## Gap Review`, `## Clarifying Questions`, and `## Likely Brief Updates After Answers` response shape is a good fit for both initial material clarification and post-review clarification rounds.
- Some boundary calls between mechanical cleanup and material behavior change require judgment; tests should focus on clearly material findings and clearly mechanical exceptions.
- If the `0012` clarify-loop integration harness has not landed when this change is implemented, prompt-rendering tests are acceptable initial coverage, with harness coverage added when the harness exists.

## High-Level Implementation Notes

- Update `agent_flow/assets/templates/prompts/clarify.md.j2`, then run `.agent-flow/cli.sh sync` so the generated `<project-root>/prompts/agent-flow-clarify.md` stays in sync.
- Adjust existing prompt rendering tests around the initial clarification and brief quality-gate loops, especially tests that currently expect material findings to become "focused clarification questions or explicit accepted assumptions."
- Prefer a concise prompt rule that makes the control boundary obvious: material ambiguity goes to the user as understanding questions with recommended answers before behavior-changing edits.
- Keep the existing mechanical validation and gate commands unchanged.
- Run focused tests with `uv run --active`; if Python files are edited, also run `uv run --active black` and `uv run --active ruff check --fix`.

## Acceptance Criteria

- The clarify owner prompt template requires user-facing understanding questions with recommended answers before behavior-changing brief edits when the initial request has material ambiguity.
- The clarify owner prompt template requires user-facing understanding questions with recommended answers before behavior-changing brief edits after material `needs clarification` or `conflicted` brief-review findings.
- The rendered project prompt includes the same user-approval requirement after sync.
- The prompt preserves the ability to draft from clear user intent and perform no-behavior-change mechanical cleanup without unnecessary user questions.
- The prompt no longer permits material ambiguity or material reviewer findings to be silently converted into accepted assumptions before editing the brief.
- Tests cover the new approval rule for initial material ambiguity, the post-review approval rule, and the mechanical-cleanup exception.
- Existing independent reviewer, validation, gate freshness, and `Clarification Complete` mechanics remain unchanged.

## Review Checklist

- User control is explicit for material ambiguity in the initial request and for material reviewer findings.
- Recommended answers are required with user-facing questions.
- Mechanical cleanup remains efficient when no behavior changes.
- Contact-surface contracts identify prompt template, generated prompt, user-visible response shape, and tests.
- The change is scoped to clarify-loop behavior, not implementation review or reviewer responsibilities.
