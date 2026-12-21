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
### 2026-11-10T09:15:34+01:00 - implementation: Design review loop, capture hook and web-app architecture v2

<!-- agent-flow:structured-entry -->

Implemented `[design_review]` (capture argv, docs, themes, viewports with defaults and `[a-z][a-z0-9-]*` ids) and `[architecture_review] design_review` in config loading and config help. New `agent_flow/adapters/capture.py` (subprocess capture adapter with shared output sink and 20-line tail) and `agent_flow/design_review.py` (screenshots directory per storage mode, capture preparation with AGENT_FLOW_SCREENSHOTS_DIR / AGENT_FLOW_DESIGN_VARIANTS, inventory, prompt, report validation, human report). Commands: root `design-review` (operator-only, manifest deny list), `agent design-review`, `agent review design`, `agent prompt design-review`; `DESIGN_REVIEW` Codex policy with `AGENT_FLOW_CODEX_DESIGN_REVIEW`. Implementation workflow gains a Design Review Loop section for configured repositories whose active brief enables `ui`. `web-app-architecture` v2 adds item 20 with an enabled/disabled recommendation partial, `--no-design-review`, and validation of disabled references in single and monorepo reviews. Docs: new docs/design-review.md; architecture-review, contact-surfaces, harness-integration, storage-modes updated; setup reference and configure prompt updated.

Behavioral Test Scenarios (tests/test_design_review.py unless noted):
- Capture once from root, absolute embedded screenshots dir, exact non-default matrix, no source files, prompt inventory, human/JSON per-variant counts: test_design_review_should_capture_every_variant_once_and_review_every_image (all three entry points).
- Default variants / light-only: test_default_variants_apply_and_a_light_only_matrix_requires_only_light_directories.
- Emptied second capture, --no-capture with capture.ran false and missing-variant failure, loop never uses --no-capture: test_each_capture_starts_empty_and_no_capture_reviews_the_last_capture, test_rendered_implementation_loop_always_regenerates_screenshots.
- Capture nonzero / not on PATH / empty or missing variant / missing or directory doc fail before provider with design_review_failed or human diagnostic: test_capture_and_document_failures_stop_before_the_provider, test_in_process_capture_fake_models_missing_command_and_empty_variants.
- Undeclared directories excluded: asserted in the main capture test (ignored.png, notes.txt).
- Uninitialized / no [design_review]: test_design_review_requires_initialization_and_configuration.
- Invalid shapes, id grammar (/, .., uppercase, leading digit), colliding directories, component table, non-boolean switch: test_invalid_design_review_configuration_names_the_key, test_component_tables_and_non_boolean_architecture_switch_are_rejected, test_invalid_configuration_fails_the_command_with_the_key.
- Status precedence incl. unreadable document -> incomplete: test_status_precedence_is_reported.
- missing state / guidance conflict evidence rules: test_finding_evidence_rules.
- Invalid reports repair once then fail: test_invalid_reports_get_one_repair_then_fail.
- Task control unset/valid/empty/malformed and independence: test_design_review_task_control; tests/test_model_defaults.py.
- --verbose and -o (inside-repo and hard-link refusal): test_verbose_streams_and_output_saves_capture_then_transcript.
- Stealth under machine-local state, no checkout files; fixed-location capture fails in both modes: test_stealth_screenshots_live_in_machine_local_state, test_capture_writing_to_its_own_location_fails_with_missing_variants.
- Implementation prompt loop only for configured ui briefs, embedded and stealth, ordering and stop rules: test_implementation_prompt_includes_the_loop_only_for_configured_ui_briefs.
- agent prompt design-review without capture: test_prompt_renders_rubric_documents_variants_and_inventory_without_capture.
- Architecture v2 item 20 enabled/disabled by setting and flag, validation, monorepo, other flavors and testing review unchanged: tests/test_architecture_review.py test_web_app_prompt_should_recommend_design_review_unless_disabled, test_other_flavors_render_without_the_design_review_recommendation, test_disabled_design_review_item_must_be_not_applicable_and_unreferenced, test_disabled_design_review_accepts_a_not_applicable_item, test_monorepo_web_components_apply_the_disabled_recommendation.
- Rendered-prompt evidence: rendered `agent prompt design-review` in a throwaway embedded project with dashboard-web-like config (bun run contact-sheet, web/docs/DESIGN.md and BEHAVIORS.md, default 2x2 matrix, JOURNEYS.md context): lists all four variants with sizes and images, context file, both documents, the generic rubric without timestamp/Figma rules, finding kinds and final contract. Rendered web-app architecture prompt: `web-app-architecture v2`, item 20, checklist 1-20, enabled recommendation; with --no-design-review the only diff is the not-applicable instruction.

Verification: ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1175 passed, 3 skipped.

#### What Changed

Added `[design_review]` and `[architecture_review]` config, the capture adapter, `agent_flow/design_review.py`, the `design-review` command family with the `DESIGN_REVIEW` Codex policy, the implementation-workflow Design Review Loop for configured `ui` briefs, and `web-app-architecture` v2 item 20 with `--no-design-review` and disabled-reference validation (single and monorepo). Added docs/design-review.md and updated architecture-review, contact-surfaces, harness-integration and storage-modes docs, setup reference and configure prompt; `design-review` joined the manifest operator-only deny list.

#### Canonical And Brief Alignment

Matches the brief's public_api, configuration, observability, external_integrations and packaging surfaces. Embedded screenshots live under the ignored `changes/current/design-review/screenshots`; stealth uses machine-local state, so the checkout gains no files. The rubric is generic; project rules come only from configured docs. CLI prompts in `agent_flow/assets/templates` were kept in sync with the new commands per AGENTS.md.

#### Tests And Verification

Every Behavioral Test Scenario is mapped to tests above. Local verification (AGENTS.md order): `uv run --active ruff format --check agent_flow tests` clean, `ruff check` clean, `mypy agent_flow` clean, `pytest tests` 1175 passed, 3 skipped. Rendered `agent prompt design-review` (dashboard-web-like config) and `web-app` architecture prompts with and without `--no-design-review` reviewed as evidence.

#### Surprises And Struggles

`uv run` initially failed on the sandbox network allowlist for pypi.org; reran with those domains allowed. One edit script ran with bare `/usr/bin/python3`, against the user's `uv run --active` rule. Existing tests that render every prompt needed `[design_review]` config or exclusion, and architecture tests needed version-aware expectations.

#### Workflow Learnings

- Missing docs: none.
- Missing tests: none beyond those added.
- Repeated ambiguity: none.
- Suggested project hook: none.
- Suggested prompt improvement: the implementation workbook entry body could mention that structured sections must be filled before validation.

#### Follow-Ups

- Resolved by user decision: Codex reaches the shared machine-local state directory through its local home install config, as Claude does through --add-dir.


### 2026-11-10T09:29:23+01:00 - review: Implementation review iteration 1

<!-- agent-flow:structured-entry -->

Codex implementation reviewer (session 01a1c486-ea0f-7c83-b290-f4bbb4432b7a, log outside repo): needs work. (1) High: stealth screenshots under machine-local state may not be readable by the default Codex reviewer, which gets no extra directory while Claude gets --add-dir. (2) Blocking: workbook validation fails, the implementation entry's structured sections are empty. Test gaps: stealth review does not prove Codex image access; design-review prompt only tested in embedded mode; structured Tests And Verification section empty.

#### Review

Independent Codex implementation review, iteration 1, status needs work.

#### Findings

1. High: stealth screenshots may be unreadable by Codex (Claude gets --add-dir, Codex gets nothing). 2. Blocking: workbook structured sections empty. Test gaps: Codex image access in stealth; design-review prompt only tested in embedded mode; structured verification record missing.

#### Scope Notes

All five canonical docs reviewed; brief and artifacts validation passed; no artifact registry required.


### 2026-11-10T09:33:31+01:00 - review-resolution: Implementation review iteration 1 resolution

<!-- agent-flow:structured-entry -->

Finding 2 and the workbook verification gap: filled every structured section of the implementation and review entries; agent-flow agent workbook validate now reports ok. Prompt test gap: test_prompt_renders_rubric_documents_variants_and_inventory_without_capture now runs through the installed CLI in embedded and stealth modes and asserts the resolved screenshots directory and an unchanged checkout. Finding 1 (Codex access to stealth screenshots): not reproduced. Attempting it faithfully with codex sandbox macos failed inside this agent's Seatbelt (sandbox_apply: Operation not permitted), so the real Codex read policy could not be exercised. Codex's --add-dir grants write access, which a read-only reviewer must not get; existing stealth brief and implementation reviews already rely on Codex's read-only sandbox to read external stealth paths without extra flags. No code change for this claim: the stealth test now asserts the provider prompt names the absolute external directory and every image is reviewed, docs/design-review.md states the access behavior and that unopenable images are reported unreadable (keeping the report incomplete), and a real-provider check is recorded as a follow-up for the user. Re-verified: ruff format/check, mypy clean; pytest tests 1176 passed, 3 skipped.

#### Dispositions

- Finding 1 (Codex stealth image access): not reproduced; the agent sandbox blocks Codex's nested Seatbelt. No code change; documented the behavior and recorded a real-provider follow-up.
- Finding 2 (workbook sections): fixed.
- Test gap, prompt in both modes: fixed.
- Test gap, Codex image access: test strengthened to what agent-flow controls (prompt names the external directory); provider access left to the follow-up.
- Test gap, verification record: fixed.

#### Changes

tests/test_design_review.py (prompt test parametrized over embedded and stealth; stealth review asserts directory in prompt and every image reviewed); docs/design-review.md (stealth provider access paragraph); WORKBOOK.md structured sections.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1176 passed, 3 skipped; agent-flow agent workbook validate ok.


### 2026-11-10T09:49:18+01:00 - review: Implementation review iteration 2

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1c497-8690-75a1-bdc7-0470cd890813: needs work.

#### Review

Independent Codex implementation review, iteration 2 (session 01a1c497-8690-75a1-bdc7-0470cd890813), status needs work.

#### Findings

1. High: an explicit ad hoc implementation inherited the active brief's design review loop (workflow.py read surfaces from current CHANGE.md regardless of target).
2. High: the validator accepted material findings citing screenshots or documents the report marked unreadable.
3. Medium: authority matching used a bare prefix, accepting `"docs/DESIGN.md-forged#Tokens"`.
4. Low: two tests edited brief frontmatter inline instead of through a named helper.
Test gaps: ad hoc prompt with an active ui brief; unreadable-evidence findings; prefix-sharing authority.

#### Scope Notes

Findings concern the changed design-review workflow, validator and tests. Brief, workbook and artifacts validators returned ok.


### 2026-11-10T09:49:18+01:00 - review-resolution: Implementation review iteration 2 resolution

<!-- agent-flow:structured-entry -->

All four findings confirmed and fixed with regression tests.

#### Dispositions

- 1 confirmed, fixed: `render_prompt(..., ad_hoc=)` suppresses the loop, and `_launch_prompt` passes it when the target is an explicit objective without a brief.
- 2 confirmed, fixed: `_validate_readable_evidence` rejects findings citing unreadable screenshots or resting on an unreadable configured document; the reviewer prompt states the rule.
- 3 confirmed, fixed: `authority_document` requires the exact configured path followed by a section separator.
- 4 fixed: `DesignWorld.reviewed_brief` helper used by both tests.

#### Changes

agent_flow/workflow.py, agent_flow/cli.py, agent_flow/design_review.py, prompts/design-review.md.j2, docs/design-review.md, tests/test_design_review.py (test_ad_hoc_objective_does_not_inherit_the_active_ui_brief_loop, test_findings_never_rest_on_unreadable_evidence, prefix-sharing authority cases in test_finding_evidence_rules, reviewed_brief helper).

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1184 passed, 3 skipped.


### 2026-11-10T10:00:48+01:00 - review: Implementation review iteration 3

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1c4a5-f7b7-72a3-88f2-33ba859151d8: needs work.

#### Review

Independent Codex implementation review, iteration 3 (session 01a1c4a5-f7b7-72a3-88f2-33ba859151d8), status needs work; no test gaps.

#### Findings

1. Medium: docs/contact-surfaces.md said agent-flow never retries or prepares evidence and listed only alignment, testing and architecture reviews for report repair, conflicting with design review's screenshot capture and one-run repair.

#### Scope Notes

Stealth Codex screenshot access remains an unverified follow-up recorded in the workbook. Brief, workbook and artifacts validation passed.


### 2026-11-10T10:00:48+01:00 - review-resolution: Implementation review iteration 3 resolution

<!-- agent-flow:structured-entry -->

Finding confirmed and fixed in canonical docs.

#### Dispositions

- 1 confirmed, fixed: the provider contract now says agent-flow never retries a launch, that the one report repair applies to structured practice and design reviews, and that design review screenshot capture is the only evidence it prepares; the repair paragraph names design reviews.

#### Changes

docs/contact-surfaces.md.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1184 passed, 3 skipped.


### 2026-11-10T10:15:47+01:00 - review: Implementation review iteration 4

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1c4b0-5b4b-7131-af25-d5aa99eb52b2: needs work.

#### Review

Independent Codex implementation review, iteration 4 (session 01a1c4b0-5b4b-7131-af25-d5aa99eb52b2), status needs work.

#### Findings

1. Blocking: no design-review test exercised Claude selection or its stealth screenshot grant; live Codex image access remains unverified.
2. Blocking: no test asserted the config help and configure prompt text for both tables, and the changed architecture prompt lacked stealth-mode coverage.

#### Scope Notes

Explicit target matches the active brief; all canonical docs read; brief, workbook and artifact validators passed.


### 2026-11-10T10:15:47+01:00 - review-resolution: Implementation review iteration 4 resolution

<!-- agent-flow:structured-entry -->

Coverage added; live provider image access explicitly bounded.

#### Dispositions

- 1 fixed for what agent-flow controls: test_claude_reviewer_uses_its_selection_and_is_granted_external_screenshots (both modes) asserts the review.claude model, plan permission mode, `--add-dir` for the stealth screenshots directory only, and the directory in the prompt. Live Codex image access is explicitly bounded rather than resolved: it cannot run in this agent sandbox, agent-flow passes no Codex directory flag because Codex `--add-dir` grants write access, docs/design-review.md states this and that unopenable images keep the report `incomplete`, and a real-provider check stays a user follow-up.
- 2 fixed: test_config_help_and_configure_prompt_document_both_tables and test_architecture_prompt_applies_the_design_review_switch_in_both_storage_modes, each in embedded and stealth.

#### Changes

tests/test_design_review.py (three new parametrized tests).

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1190 passed, 3 skipped.


### 2026-11-10T10:36:06+01:00 - review: Implementation review iteration 5

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1c4be-018b-7561-93ff-be21c00070a7: needs work.

#### Review

Independent Codex implementation review, iteration 5 (session 01a1c4be-018b-7561-93ff-be21c00070a7), status needs work.

#### Findings

1. High: capture cleanup checked only the `screenshots` leaf for a symlink, so a symlinked `design-review` parent could redirect rmtree and writes outside agent-flow storage.
2. Medium: `design_review.docs` accepted non-Markdown paths.
3. Medium: contact-surfaces Codex policy said four task controls and omitted `AGENT_FLOW_CODEX_DESIGN_REVIEW`.
Test gaps: duplicate screenshot/document report entries; symlinked parent; live Codex stealth image access.

#### Scope Notes

Explicit target matches the active brief; validators passed.


### 2026-11-10T10:36:06+01:00 - review-resolution: Implementation review iteration 5 resolution

<!-- agent-flow:structured-entry -->

Three findings and two test gaps fixed; live Codex access remains bounded.

#### Dispositions

- 1 confirmed, fixed: `_check_contained` refuses a symlinked `design-review` or `screenshots` directory and a resolved path outside the storage base before cleanup; test_capture_refuses_symlinked_screenshot_storage_without_deleting_the_target (both links, both modes) proves the outside target survives and nothing launches.
- 2 confirmed, fixed: config loading requires `.md`/`.markdown` docs; non-Markdown case added; the directory-document scenario now uses `<project-root>/docs/folder.md`.
- 3 confirmed, fixed: policy text and table list the design review default and variable.
- Duplicates: report cases repeating a screenshot and a document now trigger repair then failure.
- Live Codex image access: still explicitly bounded (cannot run here; documented; user follow-up).

#### Changes

agent_flow/design_review.py, agent_flow/config.py, docs/contact-surfaces.md, docs/design-review.md, tests/test_design_review.py.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1197 passed, 3 skipped.


### 2026-11-10T10:47:30+01:00 - review: Implementation review iteration 6

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1c4d0-9c79-74e2-9e3f-de83e2820398: needs work.

#### Review

Independent Codex implementation review, iteration 6 (session 01a1c4d0-9c79-74e2-9e3f-de83e2820398), status needs work.

#### Findings

1. Medium: default Codex access to stealth screenshots is unverified; Claude gets --add-dir, Codex gets nothing.
2. Medium: `_capture` raised the transcript write error before checking the capture exit status, dropping the required command, status and final output lines.
Test gaps: live Codex stealth image access; nonzero capture combined with a transcript write failure.

#### Scope Notes

Validators passed; all canonical docs reviewed.


### 2026-11-10T10:47:30+01:00 - review-resolution: Implementation review iteration 6 resolution

<!-- agent-flow:structured-entry -->

Capture diagnostic fixed; Codex stealth access escalated to the user.

#### Dispositions

- 2 confirmed, fixed: the capture failure diagnostic is raised first and carries the transcript error; FakeCapture now models a transcript write failure and the in-process test covers both combined and transcript-only failures.
- 1 not resolved (third report): it cannot be verified inside this agent sandbox, and granting Codex `--add-dir` would grant write access. It needs a user decision: run a live check, accept the documented bound, or choose an access mechanism. Per the workflow, the implementation gate is not marked until the user decides.

#### Changes

agent_flow/cli.py, tests/fakes.py, tests/test_design_review.py.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1197 passed, 3 skipped.


### 2026-11-10T10:49:12+01:00 - decision: Codex access to stealth screenshots

User decision (2026-11-10): Codex has access to the shared machine-local state directory the same way Claude does; it is handled by the local home install config for Codex. No code change; docs/design-review.md now points to the provider home contract. This closes the recurring review finding on unverified Codex stealth image access.


### 2026-11-10T10:58:34+01:00 - review: Implementation review iteration 7

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1c4df-f4c5-71c1-9a7e-3e55ac948d11: ready.

#### Review

Independent Codex implementation review, iteration 7 (session 01a1c4df-f4c5-71c1-9a7e-3e55ac948d11), status ready.

#### Findings

No findings. No test gaps.

#### Scope Notes

Live Codex stealth image access was not exercised; the workbook records the user's decision that local Codex home configuration grants it. All canonical docs read; validators passed.


### 2026-11-11T10:21:33+01:00 - review: Implementation review iteration 8

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1c9e3-f327-7d32-9d64-65ccb10eed54: ready.

#### Review

Independent Codex implementation review, iteration 8 (session 01a1c9e3-f327-7d32-9d64-65ccb10eed54), status ready.

#### Findings

No findings. No test gaps.

#### Scope Notes

Rerun because the gate went stale when the unrelated brief changes/briefs/0032-watch-external-review-feedback.md was added; no implementation file changed since iteration 7.

#### Review

#### Findings

#### Scope Notes

