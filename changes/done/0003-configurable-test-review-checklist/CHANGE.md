---
id: 0003-configurable-test-review-checklist
sequence: 3
slug: configurable-test-review-checklist
status: done
created_at: 2026-07-02T15:59:23+02:00
started_at: 2026-07-02T16:10:21+02:00
finished_at: 2026-07-02T16:19:53+02:00
branch: change/0003-configurable-test-review-checklist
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
Add durable `agent-flow.config` support for an optional test review checklist that implementation quality gates can apply when reviewing new or edited test scenarios during a change review.

## Current Behavior
Repositories can register canonical testing documentation through `canonical_docs`, and generated prompts can tell agents to align with those docs. A repository cannot currently express a specific per-test-scenario review checklist in config. Repositories that want this behavior must customize generated or local review prompts with hard-coded instructions such as applying a named checklist section from `docs/testing.md` to each new or edited test.

## Desired Behavior
Support a top-level `[test_review]` config table. The table is optional. When absent, existing canonical-doc alignment remains the only testing policy injected into review prompts.

When `[test_review]` is present, it must support either a standalone checklist file:

```toml
[test_review]
checklist_path = "docs/test-scenario-checklist.md"
```

or a section inside a file:

```toml
[test_review]
checklist_path = "docs/testing.md"
checklist_section = "Test Scenario Quality Checklist"
```

Use structured TOML keys for section references. Do not overload path strings with inline notation such as `docs/testing.md### Test Scenario Quality Checklist`.

Generated implementation review prompts must instruct the read-only implementation quality gate to apply the configured checklist to every new or edited test scenario in the reviewed change. The scope is fixed to new or edited test scenarios during implementation review; do not add an `apply_to` setting for this initial feature.

## Context
This request comes from GitHub issue `https://github.com/kardaj/agent-flow/issues/2`. The current config extension point for project knowledge is `canonical_docs`, but this policy is more specific than general documentation injection: it names review behavior for each modified test scenario. The implementation should keep durable policy in `agent-flow.config` and generated prompt templates, not in generated prompts edited by hand.

Relevant areas likely include `agent_flow/config.py` config loading, sparse writing, validation, and help output; `agent_flow/workflow.py` prompt context; `agent_flow/assets/templates/prompts/review.md.j2`; synced project-local templates and rendered prompts; and `tests/test_workflow.py`.

## Edge Cases
If `[test_review]` is absent, rendered prompts and validation should behave as they do today.

If `[test_review]` is present, `checklist_path` is required, must be a safe non-empty project-relative path, and must point to an existing file during config validation.

If `checklist_section` is present, it must be a non-empty string and config validation must verify that the configured section exists as a Markdown heading in the target file, using heading text rather than a path-fragment syntax.

When validation fails because a section is missing, the validation result must include a specific error code and message that names both the configured `checklist_section` value and the `checklist_path` file so a user or configuration agent can repair the table without guessing.

If `checklist_section` is absent, the whole checklist file is the checklist.

If the configured file is missing, validation should fail. The optional nature of the checklist is expressed by omitting `[test_review]`.

Existing `canonical_docs` entries and injection behavior must remain backward compatible.

## Behavioral Test Scenarios
1. Config validation accepts `[test_review]` with an existing `checklist_path` and no section, and rendered implementation review prompts reference the checklist file and instruct reviewers to apply it to each new or edited test scenario.

2. Config validation accepts `[test_review]` with an existing `checklist_path` plus `checklist_section`, and rendered implementation review prompts reference both the file and the section name.

3. Config validation rejects `[test_review]` when `checklist_path` is missing, empty, absolute, contains `..`, or points to a missing file.

4. Config validation rejects `[test_review]` when `checklist_section` is present but empty or does not match a Markdown heading in the configured file.

5. Config validation output for a missing checklist section includes the missing section name, the checklist file path, and a stable error code suitable for agent handling.

6. A repository with no `[test_review]` config continues to render review prompts without checklist-specific instructions and retains existing `canonical_docs` behavior.

7. `agent config help` describes the `[test_review]` extension point and its fields.

## Non-Goals
Do not add configurable `apply_to` behavior; the checklist always applies to new or edited test scenarios during implementation review.

Do not require repositories to configure a test checklist. General testing-doc alignment remains sufficient when no checklist is configured.

Do not edit generated prompts directly as the durable solution. Update config handling, package templates, and sync-rendered outputs instead.

Do not redesign `canonical_docs` or require checklist configuration to live under `canonical_docs`.

## Open Questions
None.

## Accepted Assumptions / Risks
Accepted assumption: the top-level `[test_review]` table is the desired config shape for this feature.

Accepted assumption: section references should use `checklist_path` plus `checklist_section` rather than a custom path-fragment string.

Accepted assumption: if `[test_review]` is configured, a missing checklist file is a configuration error. Repositories express optionality by omitting `[test_review]`.

Risk: Markdown section detection can be implemented narrowly by heading text. If duplicate headings exist, the implementation should either treat the first matching heading as sufficient or reject duplicates; this choice should be covered by tests if implemented.

Risk: sync and prompt rendering currently load config and render prompts without the same intended-config validation flow. This feature should not allow `.agent-flow/cli.sh sync`, prompt rendering, or related generated-output paths to silently produce review prompts from an invalid configured checklist reference.

## High-Level Implementation Notes
Extend config parsing and validation with a small `test_review` policy surface. Preserve unknown config behavior where appropriate, but make this table a documented extension point in `agent config help`.

Expose the resolved raw `test_review` config in prompt rendering context and update the packaged implementation review template so synced projects receive the instruction. Keep `agent_flow/assets/templates` prompts and rendered prompts in sync per repo maintenance guidance.

Use existing config path validation helpers where possible. For Markdown section validation, prefer a simple heading parser over ad hoc substring matching so heading level does not matter and prose mentions do not count as sections.

Ensure config validation is applied, or equivalent checks are shared, anywhere configured checklist data is consumed to render generated review prompts. In particular, `.agent-flow/cli.sh sync` and prompt-rendering entry points should fail clearly or report validation errors if `[test_review]` points at a missing file or missing section; they should not silently render checklist instructions that cannot be backed by the configured source.

## Acceptance Criteria
Config validation accepts a checklist defined as a standalone file or as a named section inside a Markdown file.

Config validation fails when `[test_review]` is present with an invalid or missing `checklist_path`.

Config validation fails when `[test_review].checklist_section` does not exist as a Markdown heading in the configured file.

Config validation failure output for a missing checklist section identifies the missing section and file path clearly enough for a user or agent to fix the config.

Sync and prompt rendering do not silently succeed with an invalid configured checklist path or section.

Generated implementation review prompts include an instruction to apply the configured checklist to each new or edited test scenario.

Repos without `[test_review]` keep existing `canonical_docs` behavior and do not receive checklist-specific review prompt text.

The feature works through durable config and synced templates without requiring generated prompt customization.

## Review Checklist
Verify the generated implementation review prompt, not just the package template.

Verify config validation failure messages are specific enough for a configuration agent to repair the table.

Verify tests cover both whole-file and section-in-file checklist forms.
