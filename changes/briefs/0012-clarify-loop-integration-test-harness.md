---
id: 0012-clarify-loop-integration-test-harness
sequence: 12
slug: clarify-loop-integration-test-harness
status: todo
created_at: 2026-07-07T11:19:29+02:00
started_at:
finished_at:
branch: change/0012-clarify-loop-integration-test-harness
project_flavor: python-lib
contact_surfaces:
  - packaging
---
# Change Brief

## Request

Replace the weakest prompt tests for clarification with integration-style tests that exercise clarify-loop outcomes in dummy projects instead of only checking that fixed strings appear in rendered prompts. The new tests should also protect specific prompt guidance, but they should do so through a scenario harness that verifies the guidance a fake clarify agent relies on and the workflow state it produces.

## Desired Behavior

Clarify prompt behavior should be tested through realistic repository situations, not only through mechanical substring assertions. A test should be able to create a disposable project, put agent-flow into a known state, run the real project-local CLI clarify command, and assert that the expected brief, gate, and recorded prompt effects happened.

The harness should make prompt guidance observable without invoking a real LLM. Each scenario should run a deterministic fake agent that receives the rendered prompt, verifies the guidance needed for that scenario is present, performs only the scripted clarify-loop action for the dummy project, and exits with a status that lets the test distinguish success from missing guidance or workflow failure.

The clarify harness should also prove the clarify prompt stays inside its lane. Clarification may create or update Change Briefs and related brief-review gate records, but it must not turn into implementation work that edits application source, tests, packaging metadata, or other non-brief project files.

This change is scoped to the clarify loop because that is where the current prompt tests are weakest. Implementation-loop tests, broad model evaluation, and real reviewer execution should remain out of scope for this pass.

## Critical Contact Surfaces

### Packaging

- A person installing or importing agent-flow after the harness is added gets the same runtime dependencies, CLI entrypoints, prompt assets, and public exports. The new test folder and fixtures do not appear as runtime package assets unless the package already includes tests. If they leak into the installed runtime package or add an install requirement, the package has changed unexpectedly and this compatibility promise fails.

## Context

The existing test suite already has good coverage for workflow state, prompt rendering, embedded CLI installation, and adapter launch mechanics. The weak area is prompt-loop behavior: many tests assert that a string appears in a rendered prompt, but they do not prove that a clarify session launched from a realistic project state would produce the workflow effects that the prompt is supposed to require.

The CLI has a useful seam for this. The embedded clarify command builds the rendered prompt, invokes the configured agent adapter, and passes the full prompt as an argument. Existing subprocess tests already use throwaway projects and fake executables, so a separate clarify-loop harness can extend that pattern without introducing real model calls or brittle prompt snapshot tests.

Recent prompt changes made the clarify loop responsible for re-reviewing pointed-at briefs and for fixing clear readability issues without unnecessary questions. Those are good candidates for effect-oriented tests because the setup and expected state transitions can be modeled with small dummy projects.

## Edge Cases

- The fake agent should not become a second implementation of the real prompt. It should model only the scenario-specific behavior needed to make a prompt contract observable.
- Scenario assertions may check for specific guidance cues, but the primary pass condition should include workflow effects such as changed brief content, gate freshness, prompt capture, and successful validation.
- The harness should tolerate prompt wording changes when the behavior contract remains visible, but it may intentionally check durable phrases for critical instructions such as pointed-at re-review and structural readability cleanup.
- Dummy project assets should be self-contained in the new test folder so future scenarios can be added without scattering fixtures through unrelated tests.
- Runtime-created project files, captures, and fake gate records should stay in pytest temporary directories and should not modify the repository checkout.
- The first implementation should avoid testing the implementation loop even though the same harness shape could later be reused for it.
- Brief-only boundary checks should compare file fingerprints for representative non-brief files instead of relying on Git state, because dummy projects may not be committed repositories.

## Behavioral Test Scenarios

- A dummy project has a valid pointed-at brief and a fresh `brief-review` gate; running `.agent-flow/cli.sh clarify <brief>` invokes the fake agent, the fake agent confirms the prompt requires a new independent review despite the fresh gate, and the scenario ends with a fresh gate recorded for the target hash.
- A dummy project has a brief fixture with duplicated narrative contract details and dense inline field shapes; running `.agent-flow/cli.sh clarify <brief>` invokes the fake agent, the fake agent confirms the prompt contains structural-fix guidance, rewrites the brief to the expected clearer shape, validates it, marks a clean gate, and the final gate status is fresh.
- A dummy project includes representative source, test, packaging, and config files; running `.agent-flow/cli.sh clarify <brief>` may update the target brief and brief-review gate, but the harness verifies all representative implementation files are unchanged.
- A harness self-test or controlled scenario gives the fake agent a prompt that lacks one required guidance cue while the fake agent still requires that cue; the fake agent fails with a clear captured reason, proving the harness would catch guidance regressions rather than merely command launch success.
- Existing narrow prompt-rendering tests continue to cover configured model, reasoning effort, and prompt path interpolation when those facts are cheaper to verify directly than through a full scenario.
- The fake clarify agent reports a missing brief path or failed scripted workflow command clearly; a successful adapter launch alone never passes a scenario.
- Building and installing the package after the harness is added leaves its runtime dependencies, CLI entrypoints, prompt assets, and public exports unchanged; test-only assets do not enter the installed runtime package unless existing packaging rules already include tests.

## Non-Goals

- Do not run a real Codex, Claude, OpenAI, or other model process from these tests.
- Do not add implementation-loop integration tests in this change.
- Do not allow clarify-loop integration scenarios to implement requested product behavior or modify non-brief project files.
- Do not build semantic natural-language evaluation, prompt scoring, or snapshot approval tests.
- Do not change clarify CLI arguments, adapter semantics, gate state names, readiness values, or production workflow behavior solely to make the tests easier.
- Do not move existing unrelated test fixtures into the new harness folder.

## Open Questions

None.

## Accepted Assumptions / Risks

- A deterministic fake agent is sufficient for repository tests because the goal is to verify the project prompt contract and workflow boundaries, not model quality.
- It is acceptable for critical prompt guidance to be asserted by durable cues inside fake-agent scenarios when those cues are tied to observable workflow effects.
- The initial harness should prioritize a small number of high-signal clarify scenarios over broad coverage of every prompt paragraph.
- Isolating harness assets under a new test folder is more maintainable than adding more prompt-loop fixtures to the already large `tests/test_workflow.py`.
- The fake agent boundary may need careful naming and comments so future contributors do not mistake it for an LLM simulator.
- Missing-guidance negative coverage should be tested by withholding a cue from a controlled prompt or invocation while keeping that cue in the fake-agent expectation.
- The representative file-fingerprint boundary is enough for this harness; it does not need to exhaustively prove that every possible repository file outside brief workflow paths is immutable.

## High-Level Implementation Notes

- Add a new test folder such as `tests/clarify_loop_harness/` for the harness, scenario fixtures, fake agent scripts, and clarify-loop integration tests.
- Use existing Python, pytest, subprocess, and agent-flow test utilities where practical. Let the normal `uv run --active` test command discover the new tests, and create dummy project files, fake scripts, prompt captures, and gate records under pytest temporary directories.
- Prefer subprocess calls against the embedded `<project-root>/.agent-flow/cli.sh` from dummy project roots so installed assets, rendered prompts, adapter config, and gate files are exercised as users and agents see them.
- Reuse existing project initialization and gate helper APIs where they keep the harness compact, but keep scenario assets and expected fixture files inside the new folder.
- Configure the dummy project adapter through project config or `PATH` so the clarify command launches the fake agent without requiring real external tools.
- Make the fake agent deterministic and scenario-driven: it records the complete rendered prompt, edits only declared dummy project files, and creates a clean gate only after the required guidance and brief effects are observed. Check representative source, test, packaging, and config file fingerprints to enforce the brief-only boundary.
- Keep low-level substring checks only for rendering or interpolation that the integration scenarios cannot localize cheaply. Use a controlled missing-guidance prompt for the harness self-test, without mutating production templates.
- Keep or trim existing prompt substring tests based on whether the new integration scenarios make them redundant.
- Run focused tests with `uv run --active` and apply `uv run --active black` plus `uv run --active ruff check --fix` for edited Python files.

## Acceptance Criteria

- A new clarify-loop integration harness folder exists and contains all reusable harness assets for these tests.
- At least one integration test runs `.agent-flow/cli.sh clarify <brief>` in a throwaway project and verifies specific pointed-at re-review prompt guidance plus the resulting fresh `brief-review` gate.
- At least one integration test runs `.agent-flow/cli.sh clarify <brief>` in a throwaway project and verifies structural readability prompt guidance plus the resulting brief rewrite, validation, and fresh gate.
- At least one integration test verifies that a clarify-loop scenario does not modify representative implementation files outside allowed brief workflow paths.
- The fake agent records the rendered prompt and fails clearly when required scenario guidance is missing.
- The tests do not call real model CLIs or network services.
- Existing public CLI behavior and gate semantics are unchanged.
- Focused tests and required formatting/linting pass.

## Review Checklist

- The tests exercise clarify-loop outcomes, not only rendered text.
- Specific prompt guidance is protected where it materially drives a scenario.
- The harness is isolated in a new test folder with its assets and fixtures.
- The fake agent remains deterministic and bounded to declared scenario behavior.
- Clarify-loop tests guard against implementation-style file edits.
- The scope excludes implementation-loop integration tests for this pass.
