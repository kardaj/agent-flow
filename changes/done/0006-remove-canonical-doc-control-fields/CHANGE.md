---
id: 0006-remove-canonical-doc-control-fields
sequence: 6
slug: remove-canonical-doc-control-fields
status: done
created_at: 2026-07-02T20:35:00+02:00
started_at: 2026-07-02T21:16:43+02:00
finished_at: 2026-07-02T21:30:39+02:00
branch: change/0006-remove-canonical-doc-control-fields
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - tests
---
# Change Brief

## Request
Remove the per-document `inject_into` and `optional` settings from the supported `[canonical_docs.<id>]` configuration shape. Issue reference: https://github.com/kardaj/agent-flow/issues/3.

## Current Behavior
`default_config_dict` includes default canonical docs with `paths`, `inject_into`, and `optional` fields.

`agent config help` documents `canonical_docs.<id>` as a hook that can inject project knowledge into selected agent prompts, and lists `inject_into` plus `optional` as supported fields.

Config validation accepts and validates `canonical_docs.<id>.inject_into` as a list of prompt modes, rejects unknown modes, and validates `canonical_docs.<id>.optional` as a boolean.

Sync preserves custom canonical-doc entries containing these fields in `agent-flow.config`.

The rendered prompt templates currently receive `canonical_docs` in their rendering context, but the default prompt templates do not render per-doc `inject_into` or `optional` behavior into prompt text.

## Desired Behavior
The durable public configuration shape for each `[canonical_docs.<id>]` entry should be reduced to `paths = [...]`.

Generated default config, sparse config output, examples, help text, and rendered workflow guidance should no longer tell users to configure `inject_into` or `optional` for canonical docs.

Canonical docs should remain a configuration mechanism for declaring project documentation paths that agents should inspect when relevant to the workflow prompt they are following.

Validation should continue to validate canonical doc ids as TOML tables and `paths` as safe project-relative string lists. Validation should stop advertising or requiring per-doc prompt-mode selection and per-doc optionality.

Existing configs that still contain `inject_into` or `optional` should not break sync or validation solely because those legacy keys are present. The implementation should treat them as ignored legacy fields and should omit them from newly generated sparse config when rewriting from effective defaults, unless preserving unrelated user-authored config requires retaining unknown keys by the existing config preservation rules.

## Context
The issue asks whether this config block can be safely removed:

```toml
inject_into = ["clarify", "review-brief", "implement", "review"]
optional = true
```

The motivating example shows several canonical docs that all repeat the same `inject_into` list and only vary `optional` for one required authorization document. This makes normal configuration noisy and suggests behavior that the current prompt templates do not actually implement.

The current project design treats `agent-flow.config` as the durable committed contract and generated prompts as the operational agent instructions. Removing unused or misleading config surface area fits that model.

## Edge Cases
Existing repositories may already have `inject_into` and `optional` under `canonical_docs.<id>`. These legacy fields should be tolerated so an existing repo can run validation and sync without first hand-editing config.

Existing repositories may rely on `optional = false` as documentation of a required canonical doc. Since missing canonical doc files are not currently enforced by config validation, this change should not silently introduce new required-doc validation behavior.

Unknown keys under `canonical_docs.<id>` may currently be preserved by broad config merging. This change should avoid turning the removal into a broad unknown-key policy unless doing so is already part of the local config architecture.

Prompt rendering should continue to work for all configured modes: `clarify`, `review-brief`, `implement`, `review`, `configure`, and `init-config`.

## Behavioral Test Scenarios
1. A freshly initialized project writes `agent-flow.config` without default `canonical_docs.<id>.inject_into` or `canonical_docs.<id>.optional` values.

2. `agent config help` describes `canonical_docs.<id>` with `paths` only and does not list `inject_into`, `optional`, or prompt-mode-specific injection behavior.

3. `agent validate config --intended <path>` accepts a config whose canonical docs contain only safe project-relative `paths`.

4. `agent validate config --intended <path>` still rejects invalid canonical doc `paths`, such as absolute paths, `..`, non-lists, or non-string list items.

5. `agent validate config --intended <path>` does not reject an otherwise valid existing config solely because a canonical doc table still contains legacy `inject_into` or `optional` keys.

6. Sync preserves a working repository with legacy `inject_into` and `optional` fields without changing prompt rendering behavior or failing validation.

7. Tests that previously expected `canonical_doc_mode_invalid` or boolean validation for canonical-doc `optional` are updated or removed to match the reduced config contract.

## Non-Goals
Do not implement a new canonical-doc required-file checker.

Do not implement prompt-mode-specific canonical-doc injection as part of this change.

Do not remove the `[canonical_docs]` feature or the `paths` field.

Do not change the `test_review.checklist_section` behavior; its use of the word optional is unrelated.

Do not change contact surfaces, quality gate configuration, review prompt configuration, or adapter configuration.

## Open Questions
None.

## Accepted Assumptions / Risks
Accepted: `inject_into` and `optional` are not part of the desired user-facing canonical-doc config contract.

Accepted: all configured canonical doc paths are general project knowledge for agents to inspect according to the rendered prompt instructions, not mode-scoped prompt inputs.

Accepted: legacy `optional = false` should not become a new required-document enforcement rule because current validation does not enforce canonical doc file existence.

Accepted: legacy `inject_into` and `optional` should be tolerated for compatibility, but new generated help/defaults should not encourage their use.

Risk: if any downstream repository treated `optional = false` as a meaningful human convention, removing it from generated guidance may require that repository to document required docs elsewhere.

Risk: broad config preservation may keep legacy keys in an existing `agent-flow.config` even after sync. That is acceptable if they are ignored and no longer generated for new/default config.

## High-Level Implementation Notes
Likely changes are concentrated in `agent_flow/config.py` and nearby workflow tests.

Remove `inject_into` and `optional` from canonical-doc defaults and config help. Keep path validation through `_validate_canonical_doc_paths`.

Retire `_CANONICAL_DOC_MODES` and `_validate_canonical_doc_modes` unless another supported config field still needs them.

Adjust tests that assert preservation or rejection of canonical-doc `inject_into` and `optional`. Add compatibility coverage proving legacy fields do not fail validation or sync.

If sparse config behavior still preserves user-authored canonical-doc tables verbatim, document that as legacy tolerance rather than forcing a config rewrite that may discard unknown user data.

## Acceptance Criteria
Newly generated or default `agent-flow.config` content does not include `canonical_docs.<id>.inject_into` or `canonical_docs.<id>.optional`.

Machine-readable config help lists only `paths` for `canonical_docs.<id>` and no longer describes per-prompt injection or optional missing-doc behavior.

Canonical doc path validation remains in place.

Legacy `inject_into` and `optional` keys under canonical docs are ignored or tolerated and do not by themselves make validation or sync fail.

Rendered prompts and sync behavior remain otherwise unchanged.

Focused tests cover new/default config output, help output, valid path-only canonical docs, invalid paths, legacy-key tolerance, and removal or update of obsolete mode/boolean validation expectations.

## Review Checklist
Confirm this change reduces only the canonical-doc configuration surface and does not remove canonical doc path support.

Confirm existing repositories with legacy canonical-doc keys can still validate and sync.

Confirm the implementation does not add unrequested required-doc file checks.

Confirm generated user-facing guidance no longer tells users to configure `inject_into` or `optional` for canonical docs.

Confirm tests exercise the behavior through temporary project configs and CLI validation, not only direct helper calls.
