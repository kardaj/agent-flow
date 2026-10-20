---
id: 0026-centralize-task-model-policy
sequence: 26
slug: centralize-task-model-policy
status: done
created_at: 2026-10-19T14:54:01+02:00
started_at: 2026-10-19T15:41:17+02:00
finished_at: 2026-10-20T11:21:18+02:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Move the task model and thinking policy out of `agent-flow.config` and into agent-flow itself, with Sol high and Luna xhigh as the default baseline. The next sync should remove the old settings. Allow environment controls for occasional replacements such as Luna high, Luna xhigh fast, Sol medium, and Astra high.

Clarifications from the user: this covers Codex reviews only; task overrides replace the complete default selection; legacy project values are ignored immediately and removed on sync; an omitted tier retains Codex's preference; overrides use `model:effort` or `model:effort:tier`. The user suggested omitting shared preset overrides because individual task overrides are sufficient, and explicitly rejected showing selected model or effort because it would pollute the output. This session produces a reviewed brief before implementation.

## Desired Behavior

Agent-flow owns the default Codex model and thinking policy, so a package upgrade applies it consistently across projects without copying settings into each repository. Operators can replace the complete selection for an individual review task through an environment variable, without editing project configuration.

The shipped defaults are `gpt-6-luna` with `xhigh` effort for brief, implementation, and alignment reviews, and `gpt-6.1-sol` with `high` effort for testing reviews. Owner launches and Claude review selection retain their existing behavior.

Each task has one optional environment override:

| Task | Variable | Example |
|---|---|---|
| Brief review | `AGENT_FLOW_CODEX_BRIEF_REVIEW` | `gpt-6-luna:high` |
| Implementation review | `AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW` | `gpt-6.1-sol:medium` |
| Alignment review | `AGENT_FLOW_CODEX_ALIGNMENT_REVIEW` | `gpt-6-luna:xhigh:fast` |
| Testing review | `AGENT_FLOW_CODEX_TESTING_REVIEW` | `gpt-6-astra:high` |

An override is a complete `model:effort[:tier]` selection. Both model and effort are required. Omitting the tier retains Codex's own service-tier preference; an explicit tier such as `fast` is passed to Codex. There are no family-wide or shared-preset environment overrides. An unset task variable selects the shipped default for that task. Overrides affect only the current process environment and are never persisted to project configuration.

Every entry point for a task uses the same resolved policy. Alignment's parent, native sub-agent defaults, and rendered delegation instructions agree on the selected model and effort. Testing reviews follow the same policy even in repositories without agent-flow configuration.

Routine human-facing agent-flow messages for Codex reviews omit model and effort announcements, including existing model/effort launch or progress details; review findings and actionable failures remain the focus. Existing machine-readable reviewer metadata retains its schema and records the resolved model and effort where those fields already exist. Native provider output and saved transcripts retain their existing unfiltered behavior, and explicit config help still documents the defaults and controls. No additional selection metadata or telemetry is introduced.

Legacy `[review.codex]` and `[alignment_review]` model/effort values no longer influence reviews as soon as the new package is used. `init` writes no such settings, and `sync` removes them from the selected config, deleting tables made empty by that cleanup. This applies to embedded and stealth storage. Unrelated configuration, provider selection, Claude settings, owner arguments, comments outside the removed settings, and source files outside the existing sync contract are preserved. A second sync is a no-op for already migrated config.

## Critical Contact Surfaces

### public_api

CLI users continue to run the existing brief, implementation, alignment, and testing review commands, including their agent aliases and explicit `--agent codex` selection. Reviews use the central default or the task override without agent-flow announcing the selected model or effort in routine human-facing messages. Provider selection flags, targets, native output transcripts, machine-readable reviewer schemas, read-only controls, exit propagation, and clean-gate recording retain their existing contracts. No new review command or per-call model flag is required.

An operator running `init` or `sync` sees no Codex model policy added to project config; sync removes legacy values in the selected store. Malformed TOML or invalid unrelated configuration is rejected before rewriting. Invalid overrides fail clearly before the provider launches, identifying the task variable and expected format. A provider-side rejection of a model or tier remains a provider failure and never silently changes the selection.

### configuration

Config authors no longer maintain Codex task model or thinking settings in `agent-flow.config`. Operators set one of the four task variables to a complete selection, or unset it to restore the shipped policy. Shared preset overrides and per-field task overrides are not supported. `agent-flow agent config help` and configuration-assistant prompts explain central ownership, the task defaults, the override syntax and variable names, and legacy cleanup.

Override syntax consists of exactly two or three non-empty colon-separated fields; surrounding whitespace is ignored. An empty variable, missing model or effort, empty explicit tier, or extra field is an error. Effort uses Codex's documented reasoning-effort values; there is no local model catalog or model/tier compatibility lookup. Syntactically valid selections are passed to Codex, which remains authoritative for account access and model/tier support.

### observability

The operator reading normal human-facing Codex review output sees findings and actionable diagnostics without agent-flow's model or effort announcements. Existing structured reviewer metadata remains available to machine consumers and reports resolved values without changing its schema. Format errors identify the responsible task variable before provider execution; provider failures and native transcripts retain their existing diagnostic behavior. Explicit configuration help documents the policy and controls.

### external_integrations

The operator relying on Codex receives streamed review findings for brief and implementation reviews, or a validated assessment rendered for the selected audience for alignment and testing reviews. Provider delays leave the review pending under the existing invocation behavior; no result or clean gate is fabricated while waiting. If the executable is missing, authentication fails, or the provider rejects the requested model or tier, the operator sees the existing failure diagnostics and exit status, with a transcript when requested. The command does not silently change the requested selection to produce a result.

## Context

`agent_flow/defaults.py` already defines shared model presets and workflow assignments. Brief and implementation reviews use `REVIEW`, alignment uses `ALIGNMENT_REVIEW`, and testing review uses `TESTING_REVIEW`. Luna is currently xhigh; the Sol preset is xhigh while testing review separately selects Sol high.

`config_from_data` currently honors project-level Codex review and alignment values. `sync_model_defaults` writes the shipped review and alignment values into the TOML document, and stealth registration also materializes them. Testing review already consumes its dedicated package policy without storing it in project configuration.

Canonical documentation currently describes materializing and honoring these values. This change intentionally replaces that policy; update `docs/contact-surfaces.md`, `docs/storage-modes.md`, `docs/testing-review.md`, relevant prompt-policy wording, config help, and setup prompts together. The existing contracts for independent review, read-only provider execution, strict unrelated config validation, installed-CLI usage, and stealth source-checkout isolation continue to apply.

## Edge Cases

- A task override does not affect other tasks, owner launches, or Claude reviews. Changing an environment value between separate CLI invocations changes the next invocation without sync or config edits.
- A task variable set to an empty or malformed value is an explicit error rather than an instruction to use the default. Unset the variable to restore the default.
- Omitting a tier does not inherit a tier from another task or force standard processing. Codex's own preference applies.
- Legacy values can use arbitrary model names and effort strings; their former choices must not survive as effective policy after upgrading. Invalid unrelated config must still prevent a destructive migration.
- Migration supports ordinary tables, quoted keys, dotted assignments, and inline tables. Preserve sibling provider/Claude settings and unrelated comments. Preserve bytes and timestamps when config is already migrated.
- Stealth cleanup affects the resolved external config and preserves the source checkout. Testing review without initialization creates no workflow files.
- Alignment delegation must use the same overridden model and effort as its parent; the canned prompt must not retain an obsolete project selection.

## Behavioral Test Scenarios

1. In disposable projects, invoke each review task without overrides and assert its actual provider arguments match the shipped Luna xhigh or Sol high assignment. Where structured reviewer metadata already exists, assert it records the resolved model and effort. Cover uninitialized testing review as well as initialized projects.
2. Set a complete override for each task and verify only that task changes. Exercise `gpt-6-luna:high`, `gpt-6-luna:xhigh:fast`, `gpt-6.1-sol:medium`, and `gpt-6-astra:high`. A later invocation with the variable unset returns to the shipped default, and config bytes remain unchanged throughout.
3. Invoke alignment with an override and verify parent arguments, native sub-agent model/effort defaults, rendered delegation instructions, and reviewer metadata agree. Verify service-tier handling through the provider arguments without forcing a tier when omitted.
4. Supply empty and malformed task values and prove a clear variable-specific error occurs before provider launch and before modifying protected input or existing transcript files. Verify an unsupported model/tier reported by the provider propagates without fallback.
5. Start with legacy per-project Codex policy and invoke reviews before sync; the package policy or task override wins. Run sync in embedded and stealth fixtures and verify removal across supported TOML forms, preservation of unrelated settings/comments, and no stealth source-checkout edits. Repeat sync and compare config bytes and timestamps.
6. Initialize both storage modes and prove no Codex policy is written, including while task overrides are set. Reject malformed TOML and invalid unrelated config without rewriting it.
7. Prove owner launches and explicitly selected Claude reviews retain their current arguments and behavior despite Codex task variables. Exercise the existing human and agent review entry points, including explicit Codex selection, without changing review permissions, transcript handling, or gate rules.
8. Inspect config help and rendered setup prompts through the installed CLI in disposable embedded and stealth projects. They describe the same defaults, four task variables, complete-selection syntax, and migration behavior.
9. Exercise all four Codex reviews and prove agent-flow's routine human-facing launch/progress messages do not announce model or effort, with or without overrides. Preserve findings, actionable errors, existing machine-readable metadata, and the existing unfiltered provider-output/transcript contract. Do not assert that raw native provider text can never mention its own model.

## Non-Goals

Changing Claude models, owner-session models, task assignments beyond the four named reviews, provider authentication, review prompts' substantive checklists, review result schemas, gate freshness rules, storage layouts, or Git state. Do not add shared-preset overrides, persistent user model settings, per-repository replacements, partial field inheritance, fallback models, or a new configuration file.

## Open Questions

None. The user resolved the independent review's output question by rejecting model and effort announcements.

## Accepted Assumptions / Risks

The user approved Codex-review-only scope, complete task replacement, immediate disregard of legacy project values, sync cleanup, and preserving Codex's tier preference when no tier is supplied. The colon-separated syntax comes directly from the user's examples. The user also approved the `AGENT_FLOW_CODEX_*` namespace to make the provider scope explicit. Routine human-facing output must not announce the selected model or effort; existing structured metadata and unfiltered provider transcripts preserve their compatibility contracts.

Model and fast-tier availability depend on Codex and the operator's account. The wrapper can validate selection syntax but cannot guarantee provider support. Package upgrades intentionally change effective default policy immediately; retained legacy values no longer pin a project's behavior.

## High-Level Implementation Notes

Keep task assignments and baseline selections in one central package policy. Resolve environment input at a clear process-environment boundary, and share parsing and resolution across actual invocations and prompt rendering. Keep overrides out of durable project configuration.

Replace sync's materialization behavior with removal of the legacy keys while preserving the TOML document's unrelated content. Inspect stealth registration and init as well as ordinary sync. Use the existing Codex argument builder for the selected model, effort, and optional service tier, retaining wrapper-owned argument protection. An explicit fast tier uses Codex's supported service-tier setting. Preserve existing no-retry and no-fallback behavior.

Test against throwaway CLI projects and compact stateful provider/Git fakes following `docs/testing.md`; do not use live providers as regression fixtures. Pay particular attention to removing dotted TOML keys without damaging sibling settings.

## Acceptance Criteria

- All four Codex review tasks use the central shipped assignments without reading effective model or effort policy from project configuration.
- Each task accepts one complete `model:effort[:tier]` environment override; selections remain isolated by task and apply consistently to task aliases, prompts, existing structured metadata, and alignment delegation.
- Missing tier preserves Codex's preference; explicit fast is passed through; invalid selection syntax fails clearly before launch, and provider rejections propagate without substitution.
- Upgrading immediately ignores legacy Codex model/effort choices; init writes none; the next sync removes existing choices in either storage mode while preserving unrelated content. Repeat sync does not rewrite already clean config.
- Routine human-facing Codex review messages omit model and effort announcements. Findings and failures remain visible; existing structured reviewer schemas and native output/transcript behavior are preserved.
- Claude review and owner-launch behavior, review permissions, and gate recording remain unchanged.
- Documentation, config help, setup prompts, and CLI-level scenarios agree on the new policy. Required repository verification passes during implementation.

## Review Checklist

- Confirm the chosen default assignments and task-only override semantics match the user's answers.
- Check that no material precedence, parsing, migration, provider failure, or storage behavior is left for an implementation agent to invent.
- Check the changed contract against canonical docs, treating the stated policy replacement as intentional and preserving unrelated requirements.
- Check coverage against each behavioral scenario and `docs/testing.md` before implementation is accepted.
