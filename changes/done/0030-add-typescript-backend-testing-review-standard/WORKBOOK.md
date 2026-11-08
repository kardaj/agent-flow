---
agent_flow_cli_version: "0.2.0"
---
# Workbook

## Current understanding

## Decisions

## Files and areas inspected

## Implementation log

## Verification

## Follow-ups

## Workflow learnings

- Missing docs:
- Missing tests:
- Repeated ambiguity:
- Suggested project hook:
- Suggested prompt improvement:
### 2026-11-08T07:30:28+01:00 - implementation: Add typescript-backend-testing v1 standard

<!-- agent-flow:structured-entry -->

#### What Changed

- agent_flow/assets/templates/standards/typescript-backend-testing.md.j2: fourteen items adapted from python-backend-testing v1, neutral about runtime, framework and runner; describe/when/it naming with existing equivalent conventions accepted; binding-injecting harness; no hand-written SQL, ORM internals or direct binding writes in world building; module mocking and global fetch/timer/Date patching only as justified exceptions; local emulators count as real infrastructure for adapter contracts; contract validation against published OpenAPI or shared schemas, with not-applicable allowed for services without external clients; type checking in the verification path. Repository Guide section mirrors python-backend.
- agent_flow/testing_review.py: registered typescript-backend -> typescript-backend-testing v1 with 14 items (single-project and monorepo use the same registry).
- docs/testing-review.md, docs/contact-surfaces.md, docs/harness-integration.md: flavor lists, standard description and derivation note.
- tests/test_testing_review.py: typescript-backend added to prompt, wrong-size report and standards tables; new entry-point test (all three commands, explicit and configured flavor, source unchanged) and rejection test (missing item, python-backend id, wrong version).
- tests/test_monorepo_review.py: the server component (typescript-backend) in the shared fixture now carries the bundled standard with full item accounting instead of a missing-standard limitation; shared_failure only propagates to referencing components; typescript-backend added to the component-standard parametrization; new invalid fault 'omitted typescript-backend standard'. sdk (swift-lib) and cli (python-cli) still cover the missing-standard path.

#### Canonical And Brief Alignment

- Follows the per-standard pattern of the python-backend, swift-app and web-app additions: one self-contained template plus a registry entry; no changes to other standards or their versions (brief non-goal).
- docs/testing-review.md records the derivation from python-backend and the absence of a reference repository, matching the brief's accepted assumptions; docs/contact-surfaces.md and docs/harness-integration.md flavor lists stay in sync (AGENTS.md: keep CLI guidance in sync).
- Monorepo behavior follows docs/monorepos.md: a component with a bundled standard must list it and account for every item; components without one keep the missing-standard limitation.

#### Tests And Verification

Behavioral Test Scenarios:
1. Each entry point with --flavor typescript-backend, prompt contains v1 checklist with 14 items, valid report accepted in human and JSON form: covered directly by test_typescript_backend_should_review_against_its_standard_without_changing_source (3 commands x explicit/configured) and test_prompt_contains_bundled_standard_and_assessment_contract_without_creating_files[typescript-backend] (uninitialized/embedded/stealth).
2. Reject missing item / python-backend-testing id / wrong version: covered directly by test_typescript_backend_should_reject_a_report_for_another_standard (3 cases) and test_report_sized_for_another_standard_fails_with_json_error[typescript-backend-16].
3. Initialized typescript-backend project without --flavor selects the standard: covered directly by the initialized parametrization of the entry-point test.
4. Monorepo typescript-backend component requires the standard and validates without a missing-standard limitation, others still require one: covered directly by test_testing_review_should_apply_the_actual_component_standard_with_complete_item_accounting[typescript-backend-*], the updated shared fixture used across tests/test_monorepo_review.py (sdk/cli keep missing-standard limitations), and the new 'omitted typescript-backend standard' invalid fault.
5. Existing flavors and the unsupported-flavor diagnostic for swift-lib/python-cli still pass: existing-flavor behavior covered by the unchanged suite; the diagnostic is covered directly by test_unsupported_flavor_should_fail_before_launch_and_list_supported_flavors (swift-lib and python-cli, explicit and configured), which also asserts the supported list includes typescript-backend (added after implementation-review iteration 1).
6. Rendered prompt review recorded as evidence: changes/current/evidence/typescript-backend-testing-prompt.md (registered artifact), reviewed: 14 numbered items, correct standard id/version and item range in the response contract, no Python-specific naming.

Verification: ruff format --check, ruff check, mypy agent_flow, pytest tests (967 passed, 3 skipped) before review iteration 1; rerun after resolution recorded in the review-resolution entry. uv sync skipped: no dependency metadata changed.

#### Surprises And Struggles

- The shared monorepo fixture used typescript-backend as the example of a component without a standard. Giving it the standard while it referenced the shared area would have required the shared area to account for all fourteen component items, so the server component now has local-only coverage and shared_failure propagates only to referencing components.
- uv could not reach PyPI inside the default sandbox; commands needed explicit network allowance.

#### Workflow Learnings

- Rendered-prompt evidence belongs under changes/current/ (registered as an artifact) in embedded mode, not in an external scratch directory.

#### Follow-Ups

- None for this brief.


### 2026-11-08T07:37:25+01:00 - review: Implementation review iteration 1

<!-- agent-flow:structured-entry -->

#### Review

Gate iteration 1, review-agent 01a1b9d9-f758-7a60-9d83-4ab793350921, readiness: needs work.

#### Findings

1. High: the implementation workbook entry failed validation (empty structured sections).
2. High: the python-cli unsupported-flavor diagnostic and the supported-flavor list were not covered.
3. Medium: rendered-prompt evidence was stored outside changes/current/ in embedded mode.

#### Scope Notes

No scope notes.

### 2026-11-08T07:48:03+01:00 - review-resolution: Resolve implementation review iteration 1

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Workbook entry failed validation: valid. The implementation entry's content now sits in its structured sections (What Changed, Canonical And Brief Alignment, Tests And Verification, Surprises And Struggles, Workflow Learnings, Follow-Ups).
2. Missing unsupported-flavor coverage: valid. Added test_unsupported_flavor_should_fail_before_launch_and_list_supported_flavors in tests/test_testing_review.py for swift-lib and python-cli, explicit and configured, asserting the diagnostic, the supported list including typescript-backend, no provider launch and an unchanged source.
3. Evidence outside changes/current/: valid. Moved the rendered prompt to changes/current/evidence/typescript-backend-testing-prompt.md, registered it with `agent artifacts add`, and updated the workbook reference.

#### Changes

- tests/test_testing_review.py
- changes/current/WORKBOOK.md
- changes/current/evidence/typescript-backend-testing-prompt.md and changes/current/artifacts.json

#### Verification

The new tests passed (6). Full CI sequence: ruff format --check, ruff check, mypy agent_flow, pytest tests (971 passed, 3 skipped). `agent workbook validate` reports ok.

### 2026-11-08T07:52:03+01:00 - review: Implementation review iteration 2

<!-- agent-flow:structured-entry -->

#### Review

Gate iteration 2, review-agent 01a1b9ea-2db6-7cd3-a558-414be65fccf5, readiness: ready.

#### Findings

No findings.

#### Scope Notes

No scope notes.
