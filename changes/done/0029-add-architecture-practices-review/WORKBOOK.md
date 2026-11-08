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
### 2026-11-08T08:44:49+01:00 - implementation: Add architecture practices review

<!-- agent-flow:structured-entry -->



#### What Changed

- agent_flow/practice_review.py (replaces agent_flow/testing_review.py): a `PracticeKind` (name, standards, sizes, area field, area noun, enforcement, test-checklist use) parameterizes the shared selection (`review_config`), schema, prompt rendering, validation and human rendering. `TESTING` and `ARCHITECTURE` kinds; `KINDS` maps command names to kinds. Enforcement schema and validation (unique IDs, tool/rule/verification path, nonempty valid item references, repository-relative targets) are shared between version 1 and version 2.
- agent_flow/monorepo_review.py: every function takes the kind; architecture uses `responsibilities`, per-scope `enforcement` with source-qualified references resolved against items inventoried in the same scope, architecture standards, and excludes testing checklists from its sources. The prompt receives registered `canonical_docs` per scope.
- agent_flow/cli.py: root `architecture-review`, `agent architecture-review` and the `agent review architecture` alias via a shared option decorator; `_run_practice_review(kind, ...)` replaces `_run_testing_review`; `agent prompt --flavor` accepts both review prompts. Error code `architecture_review_failed` for agent JSON; human diagnostic for the root command.
- agent_flow/workflow.py: `architecture-review` prompt name, `practice_review_plan(config, mode, agent)`, Claude `--json-schema` guard covers architecture. agent_flow/defaults.py: `ARCHITECTURE_REVIEW = SOL` and `AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW`.
- Templates: standards/partials/architecture-core.md.j2 (twelve core items, once) included by five flavor standards (python-lib 16, python-backend 21, swift-app 19, web-app 19, typescript-backend 17 items, each v1 with a Repository Guide); prompts/architecture-review.md.j2 and prompts/monorepo-architecture-review.md.j2; partials/setup-reference.md.j2 lists the new control and default.
- tool-manifest.toml: `architecture-review` added to the operator-only root commands.
- Docs: new docs/architecture-review.md; docs/contact-surfaces.md (entry, repair sentence, policy table), docs/harness-integration.md, docs/monorepos.md (architecture composite section), docs/testing-review.md (task-control count wording).
- Tests: new tests/test_architecture_review.py; tests/test_task_policy.py adds ARCHITECTURE to every task matrix; tests/test_model_defaults.py and tests/test_workflow.py account for the new task and prompt.

#### Canonical And Brief Alignment

- Brief implementation note "generalize, do not copy": one module and one monorepo module serve both kinds; testing-review strings, labels, schema field order, prompts and error code are unchanged (existing testing suites pass without edits).
- Shared core exists once (Jinja include); overlays carry only flavor rules; approved rules present: application role not folder, capability port naming without `Port`, Combine-free Domain/Application with Observation, readiness-polling ban with clock-driven timer exception, ORM-as-domain as a recorded decision, typescript-backend derived from python-backend and runtime-neutral.
- Read-only and separate from adoption: prompts forbid edits, configuration changes and installing/running checks; `canonical_docs` registration is only recommended in proposals (single-project prompt lists registered documents or states none; monorepo prompt lists them per scope). Validation does not enforce registration wording, since it cannot tell which proposal is the architecture document; this is prompt-level guidance.
- Root `architecture-review` is operator-only (manifest deny rule), consistent with docs/harness-integration.md.
- No new agent-flow.config settings (brief non-goal).

#### Tests And Verification

Behavioral Test Scenarios:
1. Each entry point × each flavor, uninitialized, fake provider; prompt contains core and overlay at expected id/version; report in human and JSON form: covered directly by test_architecture_review_should_assess_each_flavor_read_only_without_initialization (3 commands × 5 flavors) and test_architecture_prompt_should_compose_the_shared_core_with_only_its_flavor_overlay (5 flavors); approved rule text by test_architecture_standards_should_carry_the_approved_flavor_rules.
2. Missing flavor and unsupported flavor fail before launch: covered directly by test_missing_or_unsupported_flavor_should_fail_before_launch (missing, explicit swift-lib, configured python-cli × 3 commands; JSON code for agent, human diagnostic and empty stdout for root; supported list; no launch; no file changes).
3. Initialized project uses configured flavor; monorepo rejects --flavor; composite prompt and v2 report cover shared and every component with scoped enforcement, cross-component checks in shared, swift-lib missing-standard limitation: covered directly by test_initialized_project_should_use_its_configured_flavor, test_monorepo_should_reject_single_flavor_overrides_before_launch, test_monorepo_should_return_a_composite_report_with_scoped_enforcement (embedded/stealth × 3 commands) and the 'undisclosed missing standard' case.
4. Status precedence with gaps, conflicts, suggestions, documentation and enforcement: covered directly by test_valid_reports_should_order_gaps_then_incomplete_coverage_then_satisfied.
5. Invalid reports repair once then fail (agent JSON code, root human diagnostic): covered directly by test_invalid_reports_should_fail_after_one_repair (wrong version, testing standard, missing item, needs work without finding, finding unknown area/item, enforcement unknown item/no items/escaping target, testing-shaped areas, missing enforcement × agent and root) and test_monorepo_should_reject_unresolved_scoped_references (finding and enforcement with unresolved item or source, enforcement referencing another scope, omitted standard, undisclosed missing standard, missing scoped enforcement); successful repair by test_inconsistent_report_should_be_repaired_once_with_its_violations.
6. AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW unset/valid/empty/malformed, passed to Codex, independent of testing control: covered directly by the ARCHITECTURE rows of tests/test_task_policy.py (aliases with override and unset restoration while other task variables are invalid, nine malformed values failing before launch or transcript change, provider rejection propagation, Claude ignoring malformed Codex variables); config help default by tests/test_model_defaults.py.
7. Unregistered architecture document gets a registration recommendation, registered does not, monorepo per scope, configuration unchanged: covered by test_prompt_should_recommend_registering_an_unregistered_architecture_document and test_monorepo_prompt_should_list_registered_documents_per_scope at the prompt boundary; the provider's actual proposal content is not deterministic (see scenario 10).
8. Transcript protection and no file changes: covered directly by test_transcripts_should_not_overwrite_the_reviewed_project (source, hardlink), test_transcript_and_verbose_mode_should_keep_machine_stdout_clean, plus snapshot assertions throughout.
9. Existing testing-review scenarios unchanged: tests/test_testing_review.py and tests/test_monorepo_review.py pass without modification.
10. Rendered prompts per flavor recorded and reviewed: changes/current/evidence/architecture-review-prompts.md (registered artifact). Reviewed: core appears once per prompt, overlays numbered 13 onward to the declared size, no testing or other-flavor content, response contract item ranges match.

Verification: ruff format --check, ruff check, mypy agent_flow, pytest tests all pass (1066 passed, 3 skipped). uv sync skipped: no dependency metadata changed.

#### Surprises And Struggles

- Jinja's trailing-newline stripping plus trim_blocks removed the blank line between the included core and the overlay heading; the partial ends with an extra newline.
- Testing review includes configured test checklists as monorepo sources; architecture must not, so the kind carries that flag and a checklist-free document grouping.

#### Workflow Learnings

- `agent-flow finish` (operator) is the only way to complete an active change; agents can only archive it unfinished.

#### Follow-Ups

- Templates for swift-app, web-app and python-backend whose ARCHITECTURE.md and boundary checks satisfy these standards, and aligning the kardaj-hq CI audit prompt (brief non-goals, listed there as possible follow-ups).


### 2026-11-08T09:04:40+01:00 - review: Implementation review iteration 1

<!-- agent-flow:structured-entry -->



#### Review

Gate iteration 1, review-agent 01a1ba29-0db2-75f2-9a69-adec761db091, readiness: needs work.

#### Findings

1. High: the architecture prompt entry point is not verified in stealth mode (docs/testing.md requires prompt checks in both modes).
2. High: the root `architecture-review` command's monorepo `--flavor` rejection is untested (the rejection test iterated only agent spellings).

#### Scope Notes

Both findings concern test coverage introduced by this change; validators returned ok.

### 2026-11-08T09:16:41+01:00 - review-resolution: Resolve implementation review iteration 1

<!-- agent-flow:structured-entry -->



#### Dispositions

1. Stealth prompt coverage: valid. Added test_architecture_prompt_should_render_in_stealth_mode_without_changing_any_state (swift-app, typescript-backend) invoking `agent prompt architecture-review` from a registered stealth workspace, asserting the source path, standard, overlay, single core and an unchanged workspace. The evidence file now notes which tests cover embedded, stealth and monorepo rendering.
2. Root monorepo `--flavor` rejection: valid. test_monorepo_should_reject_single_flavor_overrides_before_launch now iterates all three review spellings plus the prompt entry point.

#### Changes

- tests/test_architecture_review.py
- changes/current/evidence/architecture-review-prompts.md
- changes/current/WORKBOOK.md

#### Verification

New tests pass (3). Full CI sequence: ruff format --check, ruff check, mypy agent_flow, pytest tests (1068 passed, 3 skipped).

### 2026-11-08T09:23:50+01:00 - review: Implementation review iteration 2

<!-- agent-flow:structured-entry -->



#### Review

Gate iteration 2, review-agent 01a1ba3b-3c68-7953-9832-064a4f3208d7, readiness: ready.

#### Findings

No findings.

#### Scope Notes

No scope notes.
