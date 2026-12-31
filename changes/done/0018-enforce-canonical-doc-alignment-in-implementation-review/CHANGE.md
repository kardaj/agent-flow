---
id: 0018-enforce-canonical-doc-alignment-in-implementation-review
sequence: 18
slug: enforce-canonical-doc-alignment-in-implementation-review
status: done
created_at: 2026-07-23T17:07:50+02:00
started_at: 2026-07-23T17:12:36+02:00
finished_at: 2026-07-23T17:33:26+02:00
branch: change/0018-enforce-canonical-doc-alignment-in-implementation-review
project_flavor: python-lib
contact_surfaces:
  - packaging
  - configuration
  - tests
---
# Change Brief

## Request

Strengthen the implementation quality-gate prompt so an independent reviewer receives an explicit inventory of the canonical documents configured by the project, reads those documents, and focuses on whether the final change aligns with both the active Change Brief or objective and the applicable canonical rules.

## Desired Behavior

Implementation review should make canonical-document alignment a deliberate review pass rather than one item in a broad list of inputs. The rendered review prompt should name the configured canonical-document paths so the reviewer does not have to infer or rediscover them, and it should require the reviewer to read every listed document that exists before declaring the change ready.

This matters because repositories invest in canonical documents to define architecture, behavior, testing, workflow, and other durable constraints. Merely mentioning “canonical docs” in a general review instruction is too easy to overlook, allowing structurally valid-looking changes to pass despite violating explicit repository rules.

The practical outcome is that a clean implementation review means the reviewer compared the final workspace change with the brief or objective and the applicable rules in the configured canonical documents. Material misalignment, including a conflict between the brief and a canonical rule, must be reported as `needs work` rather than silently resolved or accepted.

Findings about canonical alignment should be actionable and traceable. Each such finding should identify the canonical document and applicable rule or section, explain the mismatch, and point to the conflicting implementation location. A clean review should remain concise and need not include a verbose per-document compliance report.

## Critical Contact Surfaces

### configuration

- `agent_flow.config` canonical document inventory
  - purpose: remain the durable project-owned source of canonical-document groups and project-relative paths.
  - inputs: every configured `canonical_docs.<id>.paths` entry from the effective configuration.
  - consumer: the rendered implementation-review prompt.
  - behavior: preserve configured group identifiers and paths in a readable reviewer inventory; support multiple groups and multiple paths per group.
  - compatibility: do not add a new required configuration field, change canonical-document validation, or require projects to migrate existing configuration.

- `agent_flow/assets/templates/prompts/review.md.j2`
  - purpose: remain the durable package source for the implementation-review contract.
  - behavior: render the effective canonical-document inventory into the prompt and instruct the reviewer to read every listed document that exists.
  - behavior: require a focused alignment comparison between the final workspace change, the active brief or objective, and applicable canonical rules.
  - behavior: require canonical-alignment findings to cite the document and rule or section, explain the mismatch, and identify the conflicting implementation location.
  - behavior: prohibit `ready` when a material canonical mismatch or unresolved brief-to-canonical-doc conflict exists.
  - compatibility: preserve the read-only reviewer role, current readiness vocabulary, enabled-surface rendering, test-review checklist behavior, and configured review prompt path.

- `<project-root>/prompts/agent-flow-review.md`
  - purpose: remain the visible generated implementation-review prompt for this repository.
  - generation: refresh through `.agent-flow/cli.sh sync`; do not edit the generated prompt directly.
  - compatibility: keep the rendered prompt concise and directly actionable in accordance with [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md).

### packaging

- package prompt template assets
  - dependencies: no new runtime dependency.
  - entrypoints/scripts: no new CLI command, argument, or adapter behavior.
  - generated assets: the updated implementation-review template remains included in package data and renders through the existing sync flow.
  - compatibility constraints: projects with custom canonical-document groups or multiple paths must receive their own effective inventory; existing project-local template override behavior remains unchanged.
  - release/backward-compatibility expectations: existing workflow commands and configuration remain valid.

### tests

- canonical-document inventory rendering
  - behavior under test: syncing a disposable project renders configured canonical-document group identifiers and every configured path into its implementation-review prompt.
  - fixture/fake boundary: use a mock throwaway project and existing sync/render helpers; create small canonical documents inside the fixture instead of reading host-project files.
  - command or gate expectation: run focused tests through `uv run --active`; apply required Black and Ruff formatting/linting to edited Python files.
  - material negative cases: multiple paths in one group and custom groups must not be omitted, collapsed, or replaced with only the default paths.

- canonical-alignment review contract
  - behavior under test: the rendered prompt requires reading every listed document that exists, comparing applicable rules with the final change and brief or objective, and returning `needs work` for material misalignment or unresolved contract conflict.
  - fixture/fake boundary: assert the rendered model-facing contract through disposable-project prompt output; do not invoke a real model.
  - command or gate expectation: keep assertions focused on durable behavioral clauses and rendered inventory values rather than snapshotting the entire prompt.
  - material negative cases: the prompt must not permit a clean review that skipped an existing listed document, silently chose between conflicting contracts, or reported an alignment finding without traceable canonical and implementation locations.

## Context

The current package review template tells the reviewer to assess the final workspace against “the brief or objective, canonical docs, tests, artifacts, workbook, and current diff.” It does not render the `canonical_docs` data already present in the prompt context, list any configured paths, or describe an explicit canonical-alignment pass.

The effective prompt context already includes `canonical_docs`, populated from the merged project configuration. The change can therefore strengthen the default review contract without introducing a discovery command or a new configuration schema.

[docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) establishes that canned review prompts are the review authority, rendered prompts should remain concise, and durable behavior belongs in package templates and configuration rather than hand-edited generated files. `docs/testing.md` requires prompt-template changes to be verified through disposable project rendering or sync behavior and through the visible rendered output.

## Edge Cases

- A canonical group may contain multiple paths, and a project may configure multiple groups; every configured path should appear in the inventory.
- A configured canonical path may not exist in a particular project. The prompt should distinguish an unavailable path from an existing document the reviewer skipped, disclose the unavailable path in `Scope Notes`, and avoid claiming it was reviewed. This change does not introduce new required/optional configuration semantics or make missing paths a new configuration-validation error.
- A canonical document may be present but have no rules applicable to the changed area. The reviewer should still read it but need not manufacture a finding or verbose attestation.
- If the brief or objective conflicts with an applicable canonical rule, the reviewer should report the conflict as `needs work`, cite both sides, and leave resolution to the implementation owner rather than selecting a contract silently.
- If implementation follows the brief but violates a canonical rule, brief compliance alone is insufficient for `ready`.
- Project-local review template overrides continue to own their rendered behavior; the package default should not overwrite an intentional override.

## Behavioral Test Scenarios

- A disposable project with several canonical groups and multiple paths syncs a review prompt that lists every configured group and path.
- The rendered review prompt requires the reviewer to read every listed canonical document that exists before returning `ready`.
- The rendered review prompt directs the reviewer to compare applicable canonical rules with the final workspace change and active brief or objective.
- The rendered review prompt makes a material canonical mismatch or unresolved brief-to-document conflict incompatible with `ready`.
- The rendered review prompt requires alignment findings to identify the canonical document and rule or section, explain the mismatch, and point to the conflicting implementation location.
- A configured path that is unavailable must be disclosed without being falsely described as reviewed, while existing configuration validation and optionality behavior remain unchanged.
- Existing enabled-surface output, test-review checklist rendering, readiness values, and project-local template override behavior continue to work.

## Non-Goals

- Do not change quality-gate freshness or fingerprint the code diff, workspace, canonical documents, configuration, or prompt.
- Do not add a canonical-document listing CLI command; render the existing effective inventory directly into the review prompt.
- Do not change how canonical documents are configured, validated, created, or migrated.
- Do not add required/optional semantics for missing canonical paths.
- Do not require a verbose compliance matrix or per-document attestation when no findings exist.
- Do not change the brief-review prompt or implementation-owner prompt except for generated effects already produced by the normal sync process.
- Do not attempt to mechanically interpret arbitrary prose rules or replace independent model review with static architecture checks.

## Open Questions

None.

## Accepted Assumptions / Risks

- Explicitly listing canonical paths and requiring a focused alignment pass improves reviewer reliability but cannot guarantee that a model interprets every prose rule correctly.
- A concise inventory plus traceable finding requirements is preferable to a large generated checklist that duplicates document contents and can become stale.
- Existing canonical-path availability and validation behavior is preserved; unavailable paths are disclosed by the reviewer rather than converted into a new configuration failure.
- The current effective prompt context is the appropriate source for the inventory, so a separate CLI discovery command is unnecessary.
- Gate freshness remains a separate concern: this change improves what a review checks when invoked but does not guarantee reinvocation after later workspace changes.

## High-Level Implementation Notes

- Update the package-owned `review.md.j2` template to render `canonical_docs` using the existing prompt context.
- Keep the inventory readable for multiple groups and paths and keep the accompanying review instructions short and operational.
- Run `.agent-flow/cli.sh sync` to regenerate `<project-root>/prompts/agent-flow-review.md`; do not hand-edit the generated prompt.
- Add focused disposable-project tests near the existing review-prompt rendering tests.
- Run the relevant `uv run --active` test command and apply `uv run --active black` plus `uv run --active ruff check --fix` for edited Python files.

## Acceptance Criteria

- The generated implementation-review prompt explicitly lists every effective `canonical_docs.<id>.paths` group and path.
- The prompt requires the reviewer to read every listed document that exists and focus on alignment between applicable canonical rules, the final workspace change, and the active brief or objective.
- The prompt does not allow `ready` when a material canonical mismatch or unresolved brief-to-canonical-doc conflict exists.
- Canonical-alignment findings must identify the canonical document and rule or section, explain why the implementation conflicts, and identify the conflicting implementation location.
- Missing configured paths are disclosed without being falsely claimed as reviewed, and this change does not alter canonical-document configuration validation or introduce new required/optional semantics.
- The package template is the durable source, the repository’s visible review prompt is regenerated through sync, and package/custom-template behavior remains compatible.
- Focused disposable-project tests cover custom groups, multiple paths, the alignment contract, and preservation of existing review-prompt behavior.
- Required focused tests, formatting, linting, brief validation, and implementation quality review pass.

## Review Checklist

- The brief makes canonical-document inspection explicit rather than relying on the phrase “canonical docs.”
- The rendered inventory comes from effective configuration and covers every group and path.
- Review readiness is incompatible with material canonical misalignment or unresolved contract conflict.
- Findings are traceable to both the canonical rule and implementation location.
- Generated prompts remain derived from package templates and normal sync.
- Gate freshness, configuration-schema changes, and a new CLI command remain out of scope.
