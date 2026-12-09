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
### 2026-11-12T17:12:15+01:00 - implementation: Two-lens design review implemented

<!-- agent-flow:structured-entry -->

#### What Changed

Implemented brief 0034. Taste and alignment lenses run concurrently (ThreadPoolExecutor, adapters resolved on the main thread) on one inventory whose sha256 fingerprint of images and context files is rechecked after both lenses. The report is schema 2 with an aggregate status and per-lens reports. Each lens's references are validated against links extracted from its docs. Alignment families (`aligned`, `drift`, `unreferenced`, `unassessed`) carry source and backing-defect rules. `[design_review.taste]` and `[design_review.alignment]` doc buckets work at the root and on components. Per-lens transcripts are written to `<stem>.taste<suffix>` and `<stem>.alignment<suffix>`, verbose lines carry `[taste] `/`[alignment] ` prefixes, and `agent prompt design-review --lens` renders either lens. A provider start failure is written into the lens transcript.

Files: `agent_flow/models.py`, `config.py`, `design_review.py`, `cli.py`, [adapters/structured_review.py](../../../agent_flow/adapters/structured_review.py), [assets/templates/prompts/design-review.md.j2](../../../agent_flow/assets/templates/prompts/design-review.md.j2), `configure.md.j2`, `docs/design-review.md`, `docs/contact-surfaces.md`, `docs/harness-integration.md`, `docs/monorepos.md`, `tests/fakes.py`, `tests/test_design_review.py`, `tests/test_component_design_review.py`, new `tests/test_design_review_lenses.py`.

#### Canonical And Brief Alignment

Follows the brief's configuration, public_api, observability and external_integrations contracts. `docs/contact-surfaces.md`, `docs/monorepos.md` and `docs/harness-integration.md` were updated. `docs/design-review.md` now replaces the limitation rule for unreachable external design tools with the inaccessible-reference rule, documents both rubrics, the schema-2 report, `--lens` and the transcripts, and the loop stopping at `incomplete`, naming unreadable documents and inaccessible references. Non-goals were respected: no URL setting, no reference capture, no per-lens provider selection.

#### Tests And Verification

Behavioral Test Scenarios:
- Taste-only schema 2, alignment null, existing rules: tests/test_design_review.py and tests/test_component_design_review.py (updated).
- Concurrent launches, same inventory, per-lens docs/rubric/links: test_both_lenses_run_concurrently_on_one_capture_with_their_own_documents_and_rubric (barrier; embedded and stealth).
- Aggregate combinations: test_the_aggregate_is_satisfied_only_when_both_lenses_are.
- Reference link validation incl. other lens's docs, repair then fail: test_references_must_be_links_in_the_lens_documents, test_a_taste_lens_cannot_cite_a_link_only_alignment_documents_contain.
- Opened-reference authority accepted, inaccessible rejected; family rules: test_alignment_family_and_reference_rules (repair-then-fail mechanism exercised end to end by the reference tests).
- missing state / guidance conflict in alignment: test_alignment_follows_the_shared_finding_status_rules.
- unreferenced satisfied, unassessed incomplete: test_unreferenced_families_do_not_block_and_unassessed_families_make_the_lens_incomplete.
- Taste-only inaccessible shared link, JSON and human name URL and lens: test_an_inaccessible_shared_link_makes_an_existing_taste_only_review_incomplete_and_names_it.
- Documented loop stops at incomplete naming documents and references: docs/design-review.md#Design review loop.
- One lens nonzero, no partial report, both transcripts: test_a_failing_lens_fails_the_review_naming_it_and_keeps_both_transcripts.
- Image/context mutation; --no-capture recheck: test_an_inventory_change_during_review_fails_naming_the_file, test_no_capture_still_checks_the_inventory.
- Verbose prefixes: test_verbose_prefixes_each_lens_and_stdout_stays_json.
- Config errors root and component, missing alignment doc before capture: test_invalid_lens_tables_name_the_qualified_key, test_a_missing_lens_document_fails_before_capture, test_lens_documents_are_shared_once_and_absent_alignment_runs_taste_only.
- prompt --lens: test_prompt_renders_the_selected_lens, test_the_alignment_prompt_needs_alignment_documents.
- Component alignment, root taste only: test_a_component_with_alignment_runs_both_lenses_while_the_root_runs_taste.
- Operator human report: test_the_human_report_shows_the_aggregate_and_each_lens.
- Provider cannot start after the pre-flight check: test_a_provider_that_cannot_start_fails_naming_each_lens_and_keeps_both_transcripts. A missing provider command fails before capture: test_a_missing_provider_command_fails_before_capture.

CI: `ruff format --check`, `ruff check` and `mypy agent_flow` pass; `pytest tests` gives 1326 passed and 3 skipped before the review fixes, and is rerun after them.

#### Surprises And Struggles

Click's context is thread-local, so adapters are resolved before launching the lens threads. The fake provider needed per-PID temporary files and per-lens records to stay consistent when launched concurrently. A missing provider command is rejected by the shared review plan before capture, so no lens starts; only an exec failure after that check reaches the lens transcript path.

#### Workflow Learnings

- Missing docs: none.
- Missing tests: provider start failure for lens transcripts, which the first implementation review flagged.
- Repeated ambiguity: "fails to start" covers both the pre-flight command check and exec failure; the docs now distinguish them.
- Suggested project hook: none.
- Suggested prompt improvement: workbook append bodies should use the structured section headings directly.

#### Follow-Ups

None.


### 2026-11-12T17:21:21+01:00 - review: Implementation review 1: needs work

<!-- agent-flow:structured-entry -->

#### Review

The Codex implementation review (`gpt-6-luna`, xhigh), targeting [the active brief, now archived](CHANGE.md), returned `needs work`.

#### Findings

1. Blocking: the implementation entry's structured sections were empty, so `workbook validate` failed.
2. Blocking: when a provider cannot start, the lens transcripts under `-o` could be missing, and no test covered it.

#### Scope Notes

The review followed the explicit target. It found no canonical mismatch, and brief and artifacts validation passed. It did not rerun the tests.

### 2026-11-12T17:21:30+01:00 - review-resolution: Implementation review 1 resolved

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Workbook sections: accepted and fixed.
2. Provider cannot start: partly confirmed. A missing provider command is already rejected by the shared review plan before capture, so neither lens starts and no lens transcript is expected; this is now documented and tested. An exec failure after that check opened the transcript but left it empty; it now records the failure. Both lens transcripts remain, and the command names each failing lens.

#### Changes

- `agent_flow/adapters/structured_review.py`: on `FileNotFoundError` from `Popen`, write the failure to the transcript before raising.
- `docs/design-review.md`: a missing provider command is listed among the failures before capture.
- `tests/test_design_review_lenses.py`: `test_a_missing_provider_command_fails_before_capture` and `test_a_provider_that_cannot_start_fails_naming_each_lens_and_keeps_both_transcripts` (in-process, with `Popen` raising `FileNotFoundError`).
- The implementation workbook entry was restructured into its required sections.

#### Verification

`workbook validate` passes. The new tests pass; the cannot-start test fails without the transcript write. Full CI rerun: ruff format --check, ruff check, mypy agent_flow pass; pytest tests 1328 passed, 3 skipped.

### 2026-11-12T17:45:29+01:00 - review: Implementation review 2: needs work

<!-- agent-flow:structured-entry -->

#### Review

The Codex implementation review (`gpt-6-luna`, xhigh), targeting [the active brief, now archived](CHANGE.md), returned `needs work` with test gaps only.

#### Findings

1. Blocking test gap: invalid alignment family reports were tested only through `validate_report`, not through a provider run with repair and final failure.
2. Blocking test gap: no test checked that a lens transcript under `-o` includes its repair run.

#### Scope Notes

The review read all five canonical documents and found no mismatch. Brief, workbook and artifacts validation pass.


### 2026-11-12T17:45:29+01:00 - review-resolution: Implementation review 2 resolved

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Accepted: added provider-driven family-violation cases.
2. Accepted: the same test asserts that the repair run is appended to the alignment transcript, that the taste transcript is untouched, and that a new review starts its transcripts fresh.

#### Changes

- `tests/test_design_review_lenses.py`: `test_family_violations_get_one_repair_run_recorded_in_the_alignment_transcript` runs four cases (drift without a defect, aligned without a source, unassessed without an inaccessible reference, an inaccessible reference cited outside an unassessed family). Each is repaired and then fails, under `-o`.
- `tests/fakes.py`: `complete_lens` now serves reports starting from the lens's next launch instead of an absolute launch index, so a second review in one test gets its own sessions.

#### Verification

The 190 design-review tests pass, and `ruff format --check`, `ruff check` and `mypy agent_flow` pass. The full `pytest tests` run gives 1332 passed, 3 skipped.

### 2026-11-12T18:07:35+01:00 - review: Implementation review 3: needs work

<!-- agent-flow:structured-entry -->

#### Review

The Codex implementation review (`gpt-6-luna`, xhigh), targeting [the active brief, now archived](CHANGE.md), returned `needs work` with test gaps and one test-practice finding.

#### Findings

1. P2: the cannot-start test monkeypatched `subprocess.Popen`, contrary to `docs/testing.md`.
2. Blocking test gap: component lens subtables were not tested with absolute or escaping paths.
3. Blocking test gap: drift with a defect but no source was covered only by the direct validator test.
4. Blocking test gap: `prompt design-review --lens` was exercised only in embedded mode, while the checklist requires both storage modes.

#### Scope Notes

The review found no canonical mismatch. Brief, workbook and artifact validation pass.


### 2026-11-12T18:07:35+01:00 - review-resolution: Implementation review 3 resolved

<!-- agent-flow:structured-entry -->

#### Dispositions

All four were accepted and fixed.

#### Changes

- The cannot-start test now configures `[adapters.codex] command` as an absolute path to a script whose interpreter does not exist, so the installed CLI hits a real `FileNotFoundError` when spawning, without any monkeypatch. With a bare command name, `Popen` searches `PATH` past ENOENT, which is why an earlier attempt that replaced the fake on `PATH` did not fail to start.
- `test_invalid_lens_tables_name_the_qualified_key` adds `components.web.design_review.alignment.docs` (absolute) and `components.web.design_review.taste.docs` (escaping).
- `test_family_violations_get_one_repair_run_recorded_in_the_alignment_transcript` adds `drift-without-source`.
- `test_prompt_renders_the_selected_lens` runs in embedded and stealth modes and checks the alignment docs and links.

#### Verification

The 64 lens tests pass, and `ruff format --check`, `ruff check` and `mypy agent_flow` pass. The full `pytest tests` run gives 1336 passed, 3 skipped.

### 2026-11-12T18:30:07+01:00 - review: Implementation review 4: needs work

<!-- agent-flow:structured-entry -->

#### Review

The Codex implementation review (`gpt-6-luna`, xhigh), targeting [the active brief, now archived](CHANGE.md), returned `needs work`.

#### Findings

1. P2: link extraction excluded parentheses, so `[Library](https://example.com/Foo_(bar))` was recorded as `https://example.com/Foo`. The reviewer's exact URL was then rejected, contrary to the brief's exact-link rule.
2. Blocking test gap: no test covered a valid URL containing balanced parentheses.

#### Scope Notes

The review read the explicit target and the full diff, including the untracked test file. Brief, workbook and artifacts validation pass.


### 2026-11-12T18:30:07+01:00 - review-resolution: Implementation review 4 resolved

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Confirmed and fixed.
2. Accepted: regression tests added.

#### Changes

- `agent_flow/design_review.py`: `LINK` accepts balanced parenthesis groups inside a URL, so `Foo_(bar)` and `Button_(component)?node-id=1-2` are kept whole. An unbalanced closing parenthesis, such as the end of a Markdown link or a prose aside, still ends the URL, and trailing punctuation is still stripped.
- `tests/test_design_review_lenses.py`: `test_document_links_keep_balanced_parentheses_and_drop_surrounding_punctuation` covers Markdown links, autolinks, asides, bold, code and query strings. `test_a_reference_url_with_balanced_parentheses_is_accepted_exactly` runs end to end: the prompt lists the exact URL and the opened reference is accepted without repair.

#### Verification

The 196 design-review tests pass, and `ruff format --check`, `ruff check` and `mypy agent_flow` pass. The full `pytest tests` run gives 1338 passed, 3 skipped.

### 2026-11-12T18:51:02+01:00 - review: Implementation review 5: needs work

<!-- agent-flow:structured-entry -->

#### Review

The Codex implementation review (`gpt-6-luna`, xhigh), targeting [the active brief, now archived](CHANGE.md), returned `needs work`.

#### Findings

1. P2: each lens prompt rescanned the screenshots directory, and the final check covered only the originally inventoried files. A file added between the two prompt renders could reach one lens and escape detection.
2. P2: link extraction stripped trailing `_` and other punctuation even from Markdown link destinations, so `[x](https://example.com/file_)` became `.../file`.
3. Blocking test gaps for both.

#### Scope Notes

The review read the explicit target, the final tracked and untracked changes and the canonical documents. Validation passes.


### 2026-11-12T18:51:02+01:00 - review-resolution: Implementation review 5 resolved

<!-- agent-flow:structured-entry -->

#### Dispositions

All findings were confirmed and fixed.

#### Changes

- `agent_flow/design_review.py`: `render_prompt` accepts the captured inventory, and the CLI renders both lens prompts from it. `require_unchanged(scope, before)` takes a fresh inventory and compares membership as well as digests, so added, removed and changed images or context files fail the review by name. `document_links` takes Markdown link destinations and `<...>` autolinks exactly; only bare URLs drop trailing punctuation (`.,;:!?*_~`), as GitHub's autolink extension does.
- `agent_flow/cli.py`: passes the inventory to `render_prompt` and the scope to `require_unchanged`.
- `tests/test_design_review_lenses.py`: `test_a_file_added_during_review_fails_and_both_lenses_saw_one_inventory` covers a context file and an image. The link-extraction test covers exact destinations ending in `_` and `.`, a titled link, an angle autolink, emphasis and a bare URL.

#### Verification

The 198 design-review tests pass, and `ruff format --check`, `ruff check` and `mypy agent_flow` pass. The full `pytest tests` run gives 1340 passed, 3 skipped. `docs/design-review.md` states that both lenses use one inventory and that appearing or disappearing files fail the review.

### 2026-11-12T19:10:11+01:00 - review: Implementation review 6: ready

<!-- agent-flow:structured-entry -->

#### Review

The Codex implementation review (`gpt-6-luna`, xhigh), targeting [the active brief, now archived](CHANGE.md), returned `ready`.

#### Findings

No findings and no test gaps.

#### Scope Notes

The review read the explicit target, the final diff including the untracked test file, the workbook and all five canonical documents. Brief, workbook and artifact validation pass.
