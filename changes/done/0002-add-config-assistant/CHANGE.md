---
id: 0002-add-config-assistant
sequence: 2
slug: add-config-assistant
status: done
created_at: 2026-07-02T11:51:12+02:00
started_at: 2026-07-02T12:05:46+02:00
finished_at: 2026-07-02T15:39:00+02:00
branch: change/0002-add-config-assistant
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
Add an agent-flow configuration assistant feature that starts an agent session whose goal is to create or safely update `agent-flow.config`, then refresh generated workflow assets with sync.

## Current Behavior
The CLI can launch agent sessions for clarification and implementation using the configured harness behavior, and it can run `sync` to regenerate `.agent-flow/`, templates, prompts, embedded CLI files, metadata, and managed AGENTS.md instructions from `agent-flow.config`.

There is no dedicated `configure` flow for improving `agent-flow.config`. There is also no `agent validate config` command that compares an intended config against the existing config before edits are applied.

`init` currently writes an initial config from command options and default values without first launching an agent to understand the repository, ask the user clarifying questions about the repo, and produce a tailored initial config.

## Desired Behavior
Add a user-facing `configure` command available through both the installed package CLI and the embedded project CLI (`.agent-flow/cli.sh configure`).

Running `configure` starts an agent session with a configuration-specific prompt. The prompt tells the agent to read the current `agent-flow.config`, the project-local `.agent-flow/templates` guidance, rendered prompt/doc guidance, and relevant code when needed; propose focused configuration changes; validate intended edits before applying them; apply only valid edits; and run sync after successful application so templates and prompts are up to date.

The configure flow should use the same harness support scope and adapter selection behavior as the existing `clarify` and `implement` commands. If a configured harness is unsupported by the current implementation, the command should fail or report that limitation in the same style as nearby adapter launch behavior rather than silently falling back to a different harness.

Update `init` so first-time setup also uses an agent-assisted configuration flow. `init` should install enough bootstrap workflow files and a bootstrap/default config to launch a canned initialization prompt. That prompt should direct the agent to understand the repository, inspect available project files, ask the user only material questions about project type, desired workflow, docs, test commands, harness preferences, and contact surfaces, then create the initial `agent-flow.config` through the same intended-config validation and sync path. The result should be a tailored initial config rather than only the static defaults from command options.

`init` should still leave the repository in a usable initialized state when agent launch is disabled or unavailable, but it should make clear that the tailored agent-assisted configuration step did not run. Existing non-agent initialization options may remain as escape hatches if needed, but the default init experience should start the configuration assistant when the configured launch behavior permits it.

Add a read-only config validation command, `agent validate config`, that can check an intended config file against the current repository config before the assistant applies the change. The validator must parse and load the intended config, verify it is mechanically valid, verify it is an allowed config change, and report structured JSON through the agent command surface.

For existing initialized projects, changing the project type/flavor is not an allowed configure edit. The validator should reject an intended config whose `[project].flavor` differs from the existing config when validating in normal configure mode. During first-run init, the bootstrap/default config is provisional, so the init validation path may allow setting the initial project flavor once based on repo inspection and user answers. Other invalid TOML, unknown or invalid configured surface IDs, invalid adapter modes, invalid path-like config values, invalid numeric settings, or other malformed values that would break load/sync behavior should be reported before the file is applied.

## Context
Relevant existing areas include CLI command registration in `agent_flow/cli.py`, launch planning in `agent_flow/workflow.py`, config loading/writing in `agent_flow/config.py`, project facade behavior in `agent_flow/project.py`, adapter boundaries in `agent_flow/adapters/`, generated prompt templates under `agent_flow/assets/templates/prompts`, and workflow tests in `tests/test_workflow.py`.

The durable config contract is the root `agent-flow.config`; `.agent-flow/` is regenerable from config via sync. When changing CLI commands, keep `agent_flow/assets/templates` prompts in sync with rendered project prompts.

Because first-run init needs prompt and embedded CLI assets before a tailored config exists, the implementation may bootstrap from conservative defaults, then launch the init/configure agent to replace those defaults with a validated intended config and run sync.

## Edge Cases
If `agent-flow.config` is missing or invalid, `configure` should surface a clear error instead of launching a session with misleading context.

If `init` is run in a repository without an existing config, it should not require a pre-existing embedded CLI; it should bootstrap the local workflow enough to launch the canned initialization prompt.

If `init` is run where an `agent-flow.config` already exists, it should avoid overwriting the existing config without validation and should route the user toward `configure` or the same safe intended-config validation flow.

If the intended config file is invalid TOML, validation should fail without modifying the existing config.

If the intended config changes `[project].flavor` for an already initialized project, validation should fail because project type changes are out of scope for the configure assistant.

If first-run init chooses an initial project flavor different from the bootstrap default, validation may allow that one-time initial flavor selection and should still validate that the selected flavor is one of the supported project flavors.

If validation passes but sync fails, the command or prompt contract should make the failure visible; the feature should not claim the configuration update is complete.

If `workflow.start_launches_agent` disables agent launching, `configure` should follow the same enabled/disabled launch-plan behavior as clarify/implement.

If the selected harness executable is missing or exits nonzero, `configure` should report the adapter failure consistently with existing launch commands.

## Behavioral Test Scenarios
1. In a temporary initialized project, running `agent-flow configure` launches the configured agent adapter with a prompt containing configuration-assistant context and references to `agent-flow.config`, `.agent-flow/templates`, `agent validate config`, and sync.

2. In a temporary initialized project, `.agent-flow/cli.sh configure` is available and behaves like the top-level command for launching the configure session.

3. In a temporary uninitialized project, running `agent-flow init` bootstraps the local workflow and launches the configured agent adapter with an initialization prompt focused on understanding the repository, asking material questions, creating an intended initial config, validating it, applying it, and running sync.

4. If the configured agent launch is disabled or unavailable during `init`, the command still leaves a usable default initialized workflow and reports that the agent-assisted tailoring step did not run.

5. Running `agent validate config --intended <path>` with valid TOML that preserves `[project].flavor` returns JSON with `ok: true`.

6. Running `agent validate config --intended <path>` with invalid TOML returns JSON with `ok: false` and an actionable validation error, without modifying `agent-flow.config`.

7. Running `agent validate config --intended <path>` in normal configure mode with a different `[project].flavor` returns JSON with `ok: false` and an error explaining that project type changes are not valid configure edits.

8. Running first-run init validation for an intended initial config may accept a supported project flavor that differs from the bootstrap default, while still rejecting unsupported flavor values.

9. Running `agent validate config --intended <path>` with an invalid surface ID or invalid adapter mode returns JSON with `ok: false` and identifies the invalid field.

10. Sync renders new configure/init configuration prompts from `agent_flow/assets/templates/prompts/` and the generated prompt files remain in sync with the asset templates.

11. Tests cover the validation/apply/sync contract without requiring a real Codex or Claude process by using the existing fake agent CLI boundary.

## Non-Goals
Do not implement a broad interactive settings wizard or a full PRD generator.

Do not allow the configure assistant to change the project flavor/type for an existing initialized project in this change.

Do not require a real external Codex or Claude executable in tests.

Do not move durable configuration into `.agent-flow/`; `agent-flow.config` remains the committed source of truth.

Do not require configure to start a managed change, create a branch, or create a workbook.

Do not require init to infer every configuration value without user input; the init assistant is expected to ask material questions when repo inspection is insufficient.

## Open Questions
None.

## Accepted Assumptions / Risks
The configure assistant may edit `agent-flow.config` directly, provided the intended version is validated before replacing the current file and sync is run after a successful edit.

The init assistant may follow the same apply path after bootstrap: produce an intended config, validate it against the bootstrap/current config, replace the config only if validation passes, then run sync.

The implementation can choose the safest local mechanism for staging an intended config before replacement, such as a temporary file passed to `agent validate config --intended <path>`.

The exact validation coverage can be pragmatic and focused on fields the current code understands, but it must catch invalid TOML, project flavor changes for existing initialized projects, unsupported initial flavors for init, invalid surfaces, invalid adapter modes, invalid numeric settings, and path values that would break the configured project paths.

Claude support is expected only to the same extent as existing clarify/implement harness support; this change does not require inventing a broader Claude integration beyond that surface.

Because sync rewrites generated workflow assets, tests should assert durable config preservation and generated prompt updates rather than exact incidental ordering of unrelated generated files.

Static defaults remain acceptable as the bootstrap state, but not as the complete happy-path init experience when an agent can be launched.

## High-Level Implementation Notes
Likely changes include adding `configure` to the CLI and embedded CLI, updating `init` to launch an initialization/configuration agent after bootstrap, adding configure/init configuration prompts to the prompt names/rendering pipeline, adding `agent validate config --intended <path>`, adding a config validation helper in or near `agent_flow/config.py`, adding launch prompt context modes for configuration and initialization, and extending tests around launch, validation, bootstrap, and sync behavior.

The configure/init prompts should be generated from `agent_flow/assets/templates/prompts/*.md.j2` and copied into `.agent-flow/templates/prompts/` by sync like the existing prompts.

The validator should return the existing `ValidationResult` shape so agent commands remain consistent with other validation commands.

## Acceptance Criteria
`agent-flow configure` and `.agent-flow/cli.sh configure` exist and launch the configured agent harness using the same launch support scope as clarify/implement.

`agent-flow init` bootstraps enough workflow state to launch an agent-assisted initialization prompt by default, and that prompt guides the agent to inspect the repo, ask material questions, create an intended initial config, validate it, apply it, and run sync.

If init cannot launch the agent, it leaves a usable default initialization and clearly reports that tailored configuration did not run.

The configure launch prompt gives the agent enough concrete instructions to inspect current config guidance, validate an intended config before applying it, apply only valid config edits, and run sync after success.

`agent validate config --intended <path>` returns structured JSON and rejects invalid TOML, project flavor changes for existing initialized projects, unsupported initial project flavors, invalid surfaces, invalid adapter modes, invalid numeric settings, and invalid path-like values without modifying the current config.

Sync renders configuration-assistant prompt files and keeps the corresponding asset templates available under `.agent-flow/templates/prompts/`.

Focused tests exercise the new CLI command, embedded CLI registration, init bootstrap/launch behavior, config validation success and failure modes, prompt rendering, and sync behavior.

Python formatting and linting pass using `uv run --active black` and `uv run --active ruff check --fix`, and the focused workflow tests pass using `uv run --active`.

## Review Checklist
Verify the config assistant cannot mark itself complete without validating the intended config and running sync.

Verify init does not rely only on static defaults when an agent launch is available.

Verify validation is read-only for failed intended configs.

Verify the feature respects the existing durable-config design: committed config at `agent-flow.config`, regenerable assets under `.agent-flow/`.

Verify tests use temporary projects and fake adapters rather than mutating external tools or user-level harness state.
