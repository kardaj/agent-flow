---
id: 0016-address-valid-in-scope-pr-findings
sequence: 16
slug: address-valid-in-scope-pr-findings
status: todo
created_at: 2026-07-09T10:07:29+02:00
started_at:
finished_at:
branch: change/0016-address-valid-in-scope-pr-findings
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

Tighten the implementation-loop guidance so agents do not stop after merely summarizing valid actionable PR review findings. When the user asks the implementation agent to inspect, check, triage, handle, or address PR comments or reviewer findings, the agent should investigate them and then resolve confirmed valid in-scope findings unless the user explicitly requested read-only reporting.

## Desired Behavior

Implementation-loop requests about PR comments and reviewer findings should behave like finding-resolution work, not passive inventory. The agent should inspect the relevant PR feedback, classify each finding, verify it against the active brief or objective, current code, tests, and canonical docs, then make the smallest scoped fix for findings that are both valid and in scope.

This matters because PR-review comments are part of the same implementation feedback loop as quality-gate findings and user-reported bugs. A response that says “yes, these should be addressed” but leaves valid in-scope comments unfixed forces the user to restate the obvious next step and breaks the expected implementation loop.

The guidance should stay intent-based rather than optimized for one phrase such as “check PR comments.” If the user's wording reasonably asks the implementation agent to inspect or handle review feedback during implementation work, the default path is investigate, decide, fix valid in-scope findings, verify, and report. Read-only behavior is still available when the user explicitly asks only for a status report, summary, inventory, or no edits.

Scope remains bounded by the active Change Brief or ad hoc objective. Valid findings that would broaden the brief, perform unrelated cleanup, change behavior outside the current objective, or require a larger refactor should not be silently applied. The agent should surface those as out-of-scope or scope-expanding and ask the user before changing code.

## Critical Contact Surfaces

### Configuration

- `agent_flow/assets/templates/partials/implementation-workflow.md.j2`
  - purpose: shared source for implementation-loop guidance rendered into project prompts.
  - behavior: update finding-resolution guidance so PR/reviewer finding requests are treated as actionable implementation work when the finding is confirmed valid and in scope.
  - behavior: distinguish explicit read-only requests from implementation requests that ask the agent to inspect or handle review findings.
  - behavior: require user confirmation before addressing a valid finding that is outside the active brief/objective or would materially broaden scope.
  - compatibility: preserve current PR discovery behavior, current quality-gate loop mechanics, current prompt paths, and current review-agent requirements.
  - side effects: future generated implementation prompts instruct agents to continue from validated PR/reviewer findings into fixes and verification instead of stopping at a summary.

- `prompts/agent-flow-implement.md`
  - purpose: generated model-facing implementation prompt for this repository.
  - generation: refresh through `.agent-flow/cli.sh sync`; do not hand-edit generated prompt output.
  - compatibility: keep the prompt concise and aligned with `docs/prompt-workflow-philosophy.md`; avoid duplicating reviewer-specific policy that already belongs in repository instructions such as `AGENTS.md`.

### Packaging

- package template assets
  - dependencies: no new runtime dependency.
  - entrypoints/scripts: no CLI command, argument, or adapter launch behavior changes.
  - generated assets: rendered prompts are regenerated from durable template/configuration sources.
  - compatibility constraints: package data must continue to include the updated template asset wherever existing prompt templates are packaged.
  - release/backward-compatibility expectations: existing projects keep the same public workflow commands and can receive the updated prompt text through the normal sync flow.

### Tests

- rendered implementation prompt behavior
  - behavior under test: the generated implementation prompt tells agents handling PR/reviewer findings to investigate, validate against scope and canonical sources, fix confirmed valid in-scope findings, verify, and report.
  - fixture/fake boundary: render or sync prompts using existing workflow test helpers rather than invoking a real GitHub PR or model.
  - command or gate expectation: focused tests run through `uv run --active`; edited Python test files are formatted and linted with `uv run --active black` and `uv run --active ruff check --fix`.
  - material negative cases: the prompt should not imply that agents must edit on explicit read-only requests, nor that valid out-of-scope findings can be applied without user confirmation.

- prompt philosophy alignment
  - behavior under test: tests should protect the type of request and decision path, not the exact phrase “check PR comments.”
  - fixture/fake boundary: assert durable guidance cues or rendered prompt structure only where needed to prevent regression; avoid broad snapshot tests.
  - command or gate expectation: existing prompt rendering or sync tests remain the preferred boundary unless an implementation-loop harness already exists.
  - material negative cases: avoid tests that pass solely because one literal user phrase appears while the prompt no longer communicates the general finding-resolution behavior.

## Context

`prompts/agent-flow-implement.md` already has a `Finding Resolution Rule` for findings from the user, a PR review, or the quality gate. It requires investigation before deciding whether code changes are needed, and it requires the smallest scoped fix when a finding is confirmed. In practice, an implementation agent can still interpret a user request such as “check PR comments” as read-only triage, summarize unresolved valid comments, and stop before making the valid in-scope fixes.

The durable prompt source is the shared implementation-workflow partial, not the rendered prompt file. `docs/prompt-workflow-philosophy.md` says generated prompts should stay simple and directly actionable, with durable behavior in templates/configuration and generated prompts refreshed through sync. The brief therefore asks for a concise behavioral correction in the shared implementation prompt guidance rather than a long PR-comment-specific procedure.

Repository-specific reviewer policies, such as how to treat noisy automated review comments, already live in `AGENTS.md` and should remain there. This change should not duplicate those policies in the implementation prompt.

## Edge Cases

- If the user explicitly asks for a read-only summary, status check, inventory, or says not to edit, the agent should inspect and report without making changes.
- If a PR comment is valid but outside the active brief/objective or would broaden the change, the agent should ask the user before applying it.
- If a PR comment is invalid, already addressed, contradicted by canonical docs, stale against current code, or blocked by missing access, the agent should report the evidence instead of editing.
- If no active brief exists, the agent should use the ad hoc objective inferred from the user request, current diff, PR context, and repository state, as the implementation prompt already says.
- The default PR/comment discovery behavior should remain unchanged; this change is about what the implementation agent does after it has found and validated comments.

## Behavioral Test Scenarios

- A generated implementation prompt communicates that implementation-loop requests to inspect or handle PR/reviewer findings should resolve confirmed valid in-scope findings, not stop at a summary.
- A generated implementation prompt distinguishes explicit read-only PR-comment requests from ordinary implementation-loop review-feedback requests.
- A generated implementation prompt requires user confirmation before applying valid findings that would broaden the active brief/objective or perform unrelated cleanup.
- Prompt tests cover the request type and decision path without relying on the exact literal phrase “check PR comments.”
- The generated prompt remains concise and does not duplicate repository-specific reviewer policy from `AGENTS.md`.

## Non-Goals

- Do not change GitHub API usage, PR discovery, branch resolution, or comment-fetching mechanics.
- Do not add a new CLI command, argument, adapter, or workflow mode.
- Do not require agents to edit code when the user explicitly requested read-only inspection.
- Do not authorize implementation agents to resolve out-of-scope findings without user confirmation.
- Do not duplicate automated-reviewer-specific policy from `AGENTS.md` in the implementation prompt.
- Do not build a real GitHub integration test for this prompt-only behavior unless an existing fake boundary makes it cheap and deterministic.

## Open Questions

None.

## Accepted Assumptions / Risks

- The user's intent can be inferred from the request type rather than one exact phrase; examples may help the model, but the prompt should describe the general review-feedback workflow.
- Existing PR discovery behavior is acceptable and should not be made more detailed or prescriptive by this change.
- A valid finding outside the active brief/objective is materially different from a valid in-scope cleanup; the former needs user confirmation before code changes.
- Prompt-rendering tests are sufficient for this behavior unless nearby test infrastructure already provides a stronger implementation-loop fake.
- There is a small risk that stronger default action guidance causes an agent to edit after an ambiguous status request; explicit read-only/status wording in the prompt should mitigate that risk.

## High-Level Implementation Notes

- Update the shared implementation-workflow template partial and run `.agent-flow/cli.sh sync` so `prompts/agent-flow-implement.md` is regenerated.
- Keep the added prompt text short and operational, consistent with `docs/prompt-workflow-philosophy.md`.
- Add or adjust focused tests near existing prompt rendering tests to protect the behavior without introducing brittle prompt snapshots.
- Run `.agent-flow/cli.sh agent validate config --intended <path>` only if the implementation changes `agent-flow.config`; otherwise the durable prompt source is the template partial.
- Run focused tests with `uv run --active` and apply required Python formatting/linting for edited test files.

## Acceptance Criteria

- The generated implementation prompt tells agents that implementation-loop requests about PR comments or reviewer findings should proceed from inspection into fixing confirmed valid in-scope findings.
- The generated implementation prompt preserves explicit read-only reporting as a separate path.
- The generated implementation prompt requires user confirmation for valid findings that are outside the active brief/objective or would broaden scope.
- The prompt update does not change CLI behavior, PR discovery behavior, quality-gate mechanics, or public workflow commands.
- Tests cover the generalized request type and decision path without keying only on the exact phrase “check PR comments.”
- Focused tests and required formatting/linting pass.

## Review Checklist

- The brief treats PR/reviewer comments as finding-resolution work in the implementation loop.
- The scope boundary is clear for valid but out-of-scope findings.
- Explicit read-only requests remain read-only.
- Prompt philosophy is respected: concise operational guidance, durable template source, generated prompt refreshed by sync.
- Tests guard behavior without overfitting to one user phrase.
