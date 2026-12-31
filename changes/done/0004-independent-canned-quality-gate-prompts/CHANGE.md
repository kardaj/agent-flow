---
id: 0004-independent-canned-quality-gate-prompts
sequence: 4
slug: independent-canned-quality-gate-prompts
status: done
created_at: 2026-07-02T19:16:11+02:00
started_at: 2026-07-02T19:44:37+02:00
finished_at: 2026-07-02T21:04:51+02:00
branch: change/0004-independent-canned-quality-gate-prompts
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
Fix GitHub issue `https://github.com/kardaj/agent-flow/issues/4`: the clarify and implement loops must require an independent read-only quality-gate reviewer and must use the configured canned review prompt as the review contract instead of allowing self-review or ad hoc review instructions.

Also preserve the prompt-design philosophy already captured in [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md) by moving the relevant prompt workflow principles into a standalone durable document, so generated prompts can stay concise and point to shared policy instead of duplicating long rationale.

## Current Behavior
Generated clarify and implement prompts say a quality gate is required before completion, and CLI commands print gate reminders, but the owner-agent instructions are underspecified about how to run the gate.

For implementation, the prompt says to "run the configured read-only implementation review" when the gate is stale, but does not explicitly require spawning a separate review-only agent, using `review.diff.prompt_path` as the canned prompt, waiting for the reviewer, iterating on findings, or blocking when a reviewer cannot be run.

For clarification, the prompt says to "Run the read-only brief review gate" before reporting clarification complete, but does not explicitly require an independent review-only agent, does not name `brief_review.prompt_path` as the canned prompt source, and does not define how review findings feed back into another clarification/update cycle.

The rendered review prompts themselves are read-only and useful once invoked, but the owner-loop prompts leave enough room for agents to mark a gate clean after self-review or after a hand-written review scope. The issue examples show this happening in both implementation and clarification sessions.

The prompt philosophy in [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md) contains useful durable guidance, including keeping prompts composed from shared partials, pointing to mechanical commands instead of repeating fragile procedures, keeping rendered prompts visible under `prompts/`, and separating example/source prompts from overview text. That guidance is currently buried in a brainstorm artifact rather than available as a concise canonical project document.

## Desired Behavior
The generated clarify loop prompt must instruct the owner clarification agent that clarification completion requires a separate independent read-only brief-review agent using the configured canned brief review prompt path, currently `<project-root>/prompts/agent-flow-review-brief.md`, as the review contract, and the configured reviewer model and reasoning effort from `[quality_gate]`, currently `gpt-5.5` with high reasoning effort. The owner clarification agent must not substitute self-review, a lower-tier reviewer, or hand-written review instructions for the configured quality gate.

When the owner clarification agent believes the brief is ready, it must spawn or otherwise invoke the configured independent review-only agent with the canned brief review prompt, wait for the result, inspect the findings, and continue the clarification loop when the reviewer reports `needs clarification` or `conflicted`. Material review findings must be converted into focused clarification questions or explicit accepted assumptions before the brief can be updated and reviewed again.

The generated implement loop prompt must instruct the owner implementation agent that completion after any non-workbook change requires a separate independent read-only implementation-review agent using the configured canned implementation review prompt path, currently `<project-root>/prompts/agent-flow-review.md`, as the review contract, and the configured reviewer model and reasoning effort from `[quality_gate]`, currently `gpt-5.5` with high reasoning effort. The owner implementation agent must not substitute self-review, a lower-tier reviewer, or an ad hoc diff summary for the configured quality gate.

When the owner implementation agent reaches the quality-gate step, it must spawn or otherwise invoke the configured independent review-only agent with the canned implementation review prompt, wait for the result, investigate each finding against the brief/objective, code, tests, and canonical docs, fix valid findings, rerun relevant verification, and repeat the review/fix loop until the reviewer reports `ready` or a concrete blocker is reported.

The quality-gate reviewer must be read-only, must not edit files, must not implement fixes, must not mark the gate clean, and must not spawn additional agents. The owner agent remains responsible for acting on findings and recording a clean gate only after the independent reviewer reports `ready`.

If the configured review agent, configured model/effort, or agent spawning mechanism is unavailable when a required gate is stale, the owner loop must report a blocker and must not claim `Clarification Complete`, implementation completion, or gate freshness.

Generated prompts and project-local rendered prompts must stay in sync through durable config/templates and `.agent-flow/cli.sh sync`; generated prompt files must not be edited as the durable source of the behavior.

Create a standalone durable prompt workflow philosophy document at [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md), extracted from the relevant sections of [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md). The document should be concise and should capture the principles needed by future prompt/config work: keep prompts simple, use shared partials and flavor-specific additions, prefer mechanical CLI commands over repeated procedural detail, keep generated prompts visible but derivable, and keep canned review prompts as the review authority.

The generated owner-loop prompts may link to this document or name it as policy context, but they must still contain the short mandatory operational rules needed to prevent self-review: independent reviewer, canned prompt path, wait for result, iterate on findings, and block on unavailable review capability.

## Context
This project is a Python library whose workflow behavior is primarily encoded in durable config, package templates under `agent_flow/assets/templates`, and synced project prompts under `prompts/`.

Relevant existing config fields include `[brief_review].prompt_path`, `[review.diff].prompt_path`, `[quality_gate].review_agent_model`, `[quality_gate].review_agent_reasoning_effort`, `quality_gate.mode`, and `quality_gate.on_unavailable`. The default config already names `gpt-5.5` with high reasoning effort and an `on_unavailable = "block"` policy for quality gates.

The current rendered prompts are `<project-root>/prompts/agent-flow-clarify.md`, `<project-root>/prompts/agent-flow-implement.md`, `<project-root>/prompts/agent-flow-review-brief.md`, and `<project-root>/prompts/agent-flow-review.md`. The source templates are `agent_flow/assets/templates/prompts/clarify.md.j2`, `agent_flow/assets/templates/prompts/implement.md.j2`, `agent_flow/assets/templates/prompts/review-brief.md.j2`, `agent_flow/assets/templates/prompts/review.md.j2`, and shared implementation workflow partials.

The managed `AGENTS.md` rule says requests to change quality gates, prompts, or project knowledge are configuration work: inspect `.agent-flow/cli.sh agent config help`, update durable hooks in `agent-flow.config` when needed, validate intended config, and run `.agent-flow/cli.sh sync`. This change should preserve that rule and keep generated prompts derivable from durable configuration/templates.

Relevant tests are in `tests/test_workflow.py`, especially prompt rendering, config help, CLI launch prompt, gate status, and gate record behavior.

Prompt-philosophy source material is in [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md), especially the sections covering prompt generation, clarify prompt contract, brief quality gate prompt contract, implementation prompt contract, and implementation quality gate prompt contract. The implementation should not require agents to depend on `brainstorm/` as the durable source for future workflow policy.

## Edge Cases
If a user explicitly asks the owner loop to "run a quality gate" after previous work, the generated implement and clarify prompts should treat that as resuming the same independent review/fix loop, not as permission to self-review or only inspect `.agent-flow/cli.sh agent gate status`.

If a brief or implementation changes after a clean gate record, existing gate freshness behavior must still require a fresh review against the current target hash before completion.

If the independent reviewer reports `ready` with no findings, the owner agent may record the clean gate with the appropriate gate name and target. The reviewer itself must not be instructed to run `agent gate mark-clean`.

If the independent reviewer reports findings that are invalid, already addressed, out of scope, or blocked, the owner agent must record the evidence in its response or workbook as appropriate rather than making speculative changes.

If configured prompt paths are customized away from the defaults, generated owner-loop prompts should refer to the configured paths from `agent-flow.config` rather than hard-coding only the default paths.

If configured quality-gate model or reasoning effort values are customized away from the defaults, generated owner-loop prompts should refer to the configured values from `agent-flow.config` rather than hard-coding only `gpt-5.5` high.

If the active agent runtime cannot literally spawn sub-agents but has another configured independent review-agent mechanism, the prompt may describe this as "spawn or otherwise invoke the configured independent read-only review agent"; it must still preserve independence, read-only behavior, canned-prompt use, and blocking on unavailability.

If the standalone prompt philosophy document and generated prompts disagree, the short mandatory behavior in the generated owner-loop prompts should remain the model-facing completion rule. The standalone document is durable policy and rationale, not a replacement for the necessary operational instructions inside the prompts.

## Behavioral Test Scenarios
1. Rendering prompts for a default project produces a clarify prompt that instructs the clarification owner to use `<project-root>/prompts/agent-flow-review-brief.md` as the canned brief-review prompt, invoke a separate independent read-only review agent, wait for its result, and avoid self-review before `Clarification Complete`.

2. Rendering prompts for a default project produces an implement prompt that instructs the implementation owner to use `<project-root>/prompts/agent-flow-review.md` as the canned implementation-review prompt, invoke a separate independent read-only review agent, wait for its result, and avoid self-review before completion after non-workbook edits.

3. Rendering prompts for a project with customized `[brief_review].prompt_path` and `[review.diff].prompt_path` includes those configured paths in the owner-loop instructions instead of only the defaults.

4. Rendering prompts for a default project produces clarify and implement prompts that require the independent reviewer to run as the configured `quality_gate.review_agent_model` and `quality_gate.review_agent_reasoning_effort`, defaulting to `gpt-5.5` high.

5. Rendering prompts for a project with customized `[quality_gate].review_agent_model` and `[quality_gate].review_agent_reasoning_effort` includes those configured values in both clarify and implement owner-loop instructions.

6. The generated owner-loop instructions say reviewer agents are read-only and must not edit files, implement fixes, mark gates clean, or spawn further agents.

7. The generated clarify instructions say review findings that are not `ready` feed back into clarification questions, accepted assumptions, brief updates, and another review iteration before completion.

8. The generated implement instructions say review findings feed into investigation, scoped fixes when valid, relevant verification, and another review iteration before completion.

9. The generated owner-loop instructions say unavailable required review-agent capability, including unavailable configured model/effort, blocks completion rather than allowing a stale gate, self-review, a lower-tier reviewer, or a marked-clean record without independent review.

10. CLI launch prompt tests for `clarify` and `implement` continue to pass while also preserving the new independent canned-review quality-gate instructions in the launched prompt body.

11. The package templates and rendered project prompts remain synchronized after `.agent-flow/cli.sh sync`; tests verify the durable template source or sync result, not only a hand-edited generated prompt.

12. The implementation creates [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) by extracting the relevant prompt workflow principles from [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md), and the new document is concise enough to serve as durable policy rather than another long brainstorm dump.

13. Generated prompt templates or config help reference the standalone prompt workflow philosophy document where useful, while keeping the mandatory quality-gate instructions short and directly actionable.

## Non-Goals
Do not build a full autonomous multi-agent orchestration engine in this change. The scope is the workflow contract exposed through config/templates/rendered prompts and existing launch/gate mechanics.

Do not change the read-only reviewer output formats unless necessary to make the owner-loop instructions unambiguous.

Do not remove or bypass existing mechanical gate freshness checks, target hashing, or `agent gate mark-clean` behavior.

Do not make quality gates optional for clarify completion or implementation completion after non-workbook edits.

Do not edit generated prompts directly as the durable fix. Update package templates and sync-rendered outputs.

Do not move the entire [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md) file into docs or make generated prompts depend on reading a large brainstorm document.

Do not remove the short mandatory quality-gate instructions from generated prompts in favor of only linking to external documentation.

## Open Questions
None.

## Accepted Assumptions / Risks
Accepted assumption: issue 4 is asking for generated owner-loop prompt behavior that reliably directs agents to use an independent reviewer and canned review prompt, not for the CLI to implement a new built-in sub-agent scheduler.

Accepted assumption: `brief_review.prompt_path` is the authoritative canned prompt path for the brief review gate, and `review.diff.prompt_path` is the authoritative canned prompt path for the implementation review gate.

Accepted assumption: `quality_gate.review_agent_model` and `quality_gate.review_agent_reasoning_effort` are mandatory quality-gate invocation settings for both brief-review and implementation-review gates. The exact syntax for spawning a sub-agent is adapter/runtime dependent, but the generated owner-loop prompts must make the configured model and effort non-optional.

Accepted assumption: `quality_gate.on_unavailable = "block"` applies when the configured model or reasoning effort cannot be used, not only when no review-agent mechanism exists.

Accepted assumption: the standalone prompt philosophy document should be [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) because the repository does not currently have a docs directory and this path makes the document purpose explicit.

Accepted assumption: the standalone document should summarize and link back to [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md) as source context, but should become the durable reference for future prompt/config work.

Risk: Prompt-only enforcement cannot technically prevent a noncompliant external model from self-reviewing. The implementation should make the contract explicit and testable in rendered prompts, while mechanical freshness remains enforced by existing gate records.

Risk: Overly verbose owner prompts can encourage agents to restate review scope instead of delegating to the canned prompt. The implementation should tell owner agents to let the canned prompt define the review focus and avoid duplicating the full review checklist in the spawn instruction.

Risk: Moving philosophy into a standalone document could make prompts too indirect if the generated prompt only links to policy. The implementation must keep the minimum non-negotiable quality-gate mechanics directly in the model-facing owner prompts.

## High-Level Implementation Notes
Update durable prompt templates, likely `agent_flow/assets/templates/prompts/clarify.md.j2` and `agent_flow/assets/templates/partials/implementation-workflow.md.j2`, to add explicit independent quality-gate loop mechanics.

Expose configured prompt paths and quality-gate settings in the prompt rendering context if they are not already available to templates. Prefer existing config keys over new configuration unless a missing field is necessary for this behavior. The owner-loop prompts must render configured model and reasoning effort values for both gates, not just the canned prompt paths.

Consider adding a small shared quality-gate prompt partial if it reduces duplication between clarify and implement without obscuring their different finding-resolution loops.

Add [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) as the durable home for the prompt principles now embedded in [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md). Keep it short and structured around principles an implementation agent can apply when editing prompt templates or config.

Consider adding the new document to relevant durable config or generated help surfaces if that is the existing way project knowledge is exposed, but do not make this change depend on a broad canonical-doc redesign.

Keep `agent_flow/assets/templates` and rendered `prompts/agent-flow-*.md` synchronized, consistent with the project maintenance rule.

Add focused tests in `tests/test_workflow.py` that render prompts from throwaway projects and assert the presence of the independent-review, canned-prompt, read-only, no-self-review, wait, iterate, and block-on-unavailable instructions.

Use durable config validation and `.agent-flow/cli.sh sync` for any config/template synchronization required by this change.

## Acceptance Criteria
Clarify owner-loop prompts explicitly require an independent read-only brief-review agent using the configured canned brief review prompt path, configured model, and configured reasoning effort before reporting `Clarification Complete`.

Implement owner-loop prompts explicitly require an independent read-only implementation-review agent using the configured canned implementation review prompt path, configured model, and configured reasoning effort before completion after non-workbook edits.

Owner-loop prompts explicitly disallow self-review, lower-tier reviewers, or ad hoc replacement review instructions as a substitute for the required configured quality gate.

Owner-loop prompts instruct the owner agent to wait for the reviewer result and iterate on findings until `ready` or a concrete blocker.

Reviewer-agent boundaries are explicit: read-only, no file edits, no implementation, no gate marking, and no further agent spawning.

Unavailable required independent review capability, including unavailable configured model/effort, blocks completion and must be reported as a blocker.

Customized configured review prompt paths are reflected in rendered owner-loop prompts.

Customized configured reviewer model and reasoning effort are reflected in rendered owner-loop prompts.

Package templates and synced rendered prompts include the new behavior without requiring generated prompt customization.

Focused tests cover prompt rendering and CLI launch prompt behavior for both clarify and implement loops.

The repository contains a standalone prompt workflow philosophy document extracted from [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md), and future prompt/config changes can cite that document instead of relying on brainstorm notes.

Generated prompts remain concise: they include mandatory quality-gate mechanics directly and avoid duplicating long prompt-philosophy rationale.

## Review Checklist
Verify the implementation prompt and clarify prompt both mention the configured canned review prompt path.

Verify the implementation prompt and clarify prompt both mention the configured reviewer model and reasoning effort.

Verify the owner-loop prompts distinguish the owner agent from the independent read-only reviewer.

Verify the prompts prevent self-review or lower-tier reviewer substitution from satisfying the quality gate.

Verify reviewer agents are not instructed to mark gates clean.

Verify `.agent-flow/cli.sh sync` leaves rendered prompts aligned with package templates.

Verify the new standalone prompt philosophy document is not just a wholesale copy of [brainstorm/CLARIFIED.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/brainstorm/CLARIFIED.md).

Verify generated prompts still contain the mandatory quality-gate instructions even if they link to the standalone philosophy document.
