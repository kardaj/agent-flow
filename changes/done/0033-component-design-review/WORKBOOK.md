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
### 2026-11-11T16:40:09+01:00 - implementation: Component design review and standalone loop

<!-- agent-flow:structured-entry -->

#### What Changed

- Configuration: `ComponentConfig.design_review`; `[components.<id>.design_review]` reuses the root parser with component-qualified keys, is accepted only on `web-app` components, and requires an ID matching `[A-Za-z0-9][A-Za-z0-9._-]*` (`agent_flow/config.py`, `agent_flow/models.py`). Config help documents both tables and the standalone loop.
- Design review core (`agent_flow/design_review.py`): a `Scope` (config, component, settings) drives document checks, inventory, capture preparation, prompt rendering and report validation. `select_scope` implements the selection rules and lists `root` / `--component <id>` choices on failure. Component screenshots live in `design-review/components/<id>/screenshots`; symlink containment checks cover every directory from `design-review` down.
- Unreadable images: each must be cited by a `defect`; only such a defect may cite it; `incomplete` now counts unreadable documents only. Invalid reports keep the single repair run.
- CLI (`agent_flow/cli.py`): `--component` on `design-review`, `agent design-review`, `agent review design` and `agent prompt design-review` (rejected for other prompts). Capture runs from the source root; the report gains `component`; the human report names the scope.
- Prompt: names the component and path and scopes judgment to it; defect definition covers unreadable images.
- Implementation workflow: removed `design_review_loop` context and the `## Design Review Loop` partial block (`agent_flow/workflow.py`, `implementation-workflow.md.j2`).
- Recommendation partial and configure prompt point at component tables.
- The [design review guide](../../../docs/design-review.md) covers component tables, screenshot directories, `--component` selection, the report’s `component` field, unreadable-image defects, and the standalone loop. Related guides cover [monorepos](../../../docs/monorepos.md), [storage modes](../../../docs/storage-modes.md), [contact surfaces](../../../docs/contact-surfaces.md), [harness integration](../../../docs/harness-integration.md), and [architecture review](../../../docs/architecture-review.md).

#### Canonical And Brief Alignment

Matches every brief decision: `web-app`-only component tables coexisting with the root, checkout-relative `capture`/`docs`, safe-ID rejection at config load, selection rules with failures before capture, per-component screenshots, `component` report field with `schema_version` 1, unreadable images as defects, `incomplete` only for documents, and no design review in the implementation workflow. Non-goals respected: no multi-scope runs, no loop prompt/skill/workbook records, no rubric or capture contract changes.

#### Tests And Verification

Behavioral Test Scenarios mapped (`tests/test_component_design_review.py` unless noted):
- Two web-app components, `--component web` capture from source root with web's variants/directory, `component: "web"`, other untouched: `test_a_component_review_captures_and_judges_only_that_component`.
- Root only, `component: null`: `test_design_review.py::test_design_review_should_capture_every_variant_once_and_review_every_image` (asserts `component is None`).
- No root + one component table auto-selects: `test_without_a_root_table_the_only_component_table_is_selected`.
- Root + component: root default, `--component web` selects component: `test_root_and_component_scopes_never_touch_each_others_screenshots`.
- Operator command and `agent review design` alias with human report naming the component: parametrized `test_a_component_review_captures_and_judges_only_that_component`.
- Two component tables without `--component`, unknown ID, component without table, `--component` without components, no table anywhere: `test_scope_selection_failures_list_the_scopes_before_capture` (asserts no capture, no launch, JSON and human errors).
- Unsafe IDs `..`, `a/b`, `.hidden` rejected; same IDs without a table load: `test_invalid_component_tables_fail_configuration_loading_naming_the_component`, `test_unsafe_ids_load_without_a_design_review_table`.
- `python-lib` table and component-qualified root validation cases: same parametrized test plus `test_an_invalid_component_table_fails_the_command`.
- Component docs listed and missing doc fails before capture: `test_a_component_review_captures...` (prompt lists `<project-root>/web/DESIGN.md`), `test_a_missing_component_document_fails_before_capture`.
- `agent prompt design-review --component web` without capture: `test_the_component_prompt_renders_its_scope_without_capture`.
- `--no-capture --component web`: `test_no_capture_reviews_only_the_components_existing_screenshots`.
- Scope isolation both ways: `test_root_and_component_scopes_never_touch_each_others_screenshots`.
- `missing state` kept, unreadable image defect needs work exit zero, without defect one repair then fail, unreadable document `incomplete`: `test_unreadable_images_are_defects_and_missing_states_keep_their_kind`; root repair case added to `test_design_review.py::test_invalid_reports_get_one_repair_then_fail`; validation rules in `test_findings_never_rest_on_unreadable_evidence`.
- Embedded and stealth component screenshot directories: embedded in the first test, stealth in `test_stealth_component_screenshots_live_in_machine_local_state`.
- Implementation prompt has no design review section in both modes: `test_design_review.py::test_implementation_prompt_has_no_design_review_step`.
- Monorepo architecture prompt recommendation and disabled form: `test_monorepo_architecture_prompt_points_the_recommendation_at_component_tables`.

Verification: ruff format --check, ruff check and mypy clean; full pytest 1272 passed, 3 skipped.

#### Surprises And Struggles

- Extracting `_component_design_review` was needed to keep `_components` under the C901 limit.
- Unsafe-ID keys produce odd-looking dotted keys (`components....design_review`); the message names the component explicitly.

#### Workflow Learnings

- Missing docs: none.
- Missing tests: none.
- Repeated ambiguity: none.
- Suggested project hook: none.
- Suggested prompt improvement: none.

#### Follow-Ups

- None.

### 2026-11-11T16:46:51+01:00 - review: Implementation review 1

<!-- agent-flow:structured-entry -->

#### Review

Reviewer session 01a1cb44-71e6-7b80-86ab-0016d0088489 (Codex), target changes/current/CHANGE.md. Readiness: ready.

#### Findings

No findings. No test gaps.

#### Scope Notes

Reviewer confirmed all five canonical documents were available and brief, workbook and artifact validation returned ok.
