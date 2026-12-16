# Alignment review fixes

## Request

The user requested an architecture alignment review, explicitly approved running the read-only review through Codex with the five configured canonical documents and relevant source/tests, then said "go ahead" after receiving its six findings. Implement the confirmed corrections and verify them without changing Git state or the unrelated queued Xcode brief.

## Review context

The complete review is `changes/current/artifacts/architecture-alignment-20261108.report.json`, with provider transcript `changes/current/artifacts/architecture-alignment-20261108.transcript.log`. It reports four medium findings and two low findings: managed unfinished archives and nonselected stealth executions can be classified as ad hoc Markdown; structural report validation stops at its first violation; architecture tests inherit a host task-policy override; migration assertions reuse the production converter; human status omits component context; and valid workflow setup uses inline string surgery in tests.

## Intended result

Reproduce the behavioral findings through the installed CLI in disposable projects before fixing them. Preserve managed-target validation for archived paths and aliases. Supply all inspectable structural violations, plus independently checkable semantic violations, to the one report-repair attempt. Isolate the architecture policy environment in shared fixtures, use independent migration expectations, display declared component IDs/paths/flavors in order, and move the reported valid workflow edits into domain-named helpers or existing brief/config APIs. Keep command guidance consistent with the resulting behavior. Do not implement the unrelated Xcode brief or broaden this work to other architecture changes.

## Local verification

Pre-fix reproduction: `AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW=gpt-6-luna:low uv run --active pytest tests/test_stealth.py tests/test_monorepo.py tests/test_reviews.py tests/test_architecture_review.py -k 'unfinished_archived_snapshot or operator_status or all_inspectable or assess_each_flavor' --tb=short` produced 27 expected failures (four archived-path cases, four status cases, four repair cases, and 15 architecture-policy cases). Output: `alignment-fixes-before.log`. The test-only migration and setup findings were confirmed directly against their source and corrected without changing production behavior.

Formatting fixes initially caught a complexity violation in the report validator; extracting the assessment-outcome check resolved it. The required verification sequence passed in order, with exit status 0. Output and exit status: `alignment-fixes-verification.log` and `alignment-fixes-verification.exit`.

- `uv sync --python 3.12`: exempt because dependency metadata and the Python floor are unchanged.
- `uv run --active ruff format --check agent_flow tests`: passed, 54 files formatted.
- `uv run --active ruff check agent_flow tests`: passed.
- `uv run --active mypy agent_flow`: passed, 32 source files.
- `uv run --active pytest tests`: passed with `AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW=gpt-6-luna:low` deliberately set on the host; 1,088 passed, 3 skipped, 35 warnings in 828.64 seconds. This also verifies the corrected shared fixture removes the host override without suppressing scenarios that set explicit overrides.

The new archived-path scenarios verify both storage modes and symlink aliases, preserve current work and provider logs on rejection, and inspect the changed implementation/setup prompts through the installed CLI in both modes. Repair scenarios exercise both providers, successful and failed repair, malformed sibling fields, arrays and parents, independently checkable semantic errors, and single-project/composite testing and architecture reports. Status scenarios cover both storage modes with and without `--explain`. Migration checks preserve the pre-legacy versioned record as the expected value instead of calling the converter under test. `git diff --check` passed.

## Follow-up review

The fresh alignment invocation completed successfully with report status `needs work`: `alignment-fixes-review.report.json`, transcript `alignment-fixes-review.transcript.log`, exit status `alignment-fixes-review.exit`. It did not repeat the six original reported corrections. It identified further pre-existing concerns: a slash-concatenated document-ID collision in composite architecture reviews; synthetic ordinary Git scenarios; ambiguous applicability of paused/revision-mismatched execution restrictions to unrelated ad hoc objectives; additional renderer/converter-derived expectations; and further inline valid-configuration setup. These are recorded separately rather than expanding the authorized corrections. The new behavioral claim is based on static tracing and has not been reproduced in this task; the policy ambiguity requires a user contract decision before changing behavior.

The follow-up reviewer used older workbook verification entries and did not establish current check freshness. The current change's actual verification is recorded in this objective and the verification log above: all four required checks passed, including 1,088 tests with the host override set. The read-only review's runtime limitations do not replace those results or claim an implementation quality gate. No quality gate has been marked clean and no Git mutation was performed.

## Authorized follow-up corrections

After the follow-up report, the user said "go ahead", authorizing investigation and correction of its additional findings. The user explicitly decided that unrelated ad hoc requests remain allowed while selected managed work is paused or revision-mismatched, with the restrictions retained for implementation of that managed attempt. The user also explicitly allowed Git mutations only in disposable test repositories; Git access to the project repository remains read-only. The temporary repositories are local-only, use isolated Git identity/configuration and disabled hooks, and are removed by test teardown. No network Git operations are needed by the tests.

The architecture-authority collision and selected-execution restriction were reproduced through the installed CLI before implementation changes: ten failing cases across both storage modes, both owner/agent entry points, plain and Markdown objectives, and paused/changed-brief conditions. Evidence: `alignment-followups-before.log` (10 failed, 231 deselected). Architecture source collection now preserves all scoped authorities without combining their IDs into overwriteable dictionary keys. Launch preparation skips managed-attempt restrictions only for explicit ad hoc objectives. Canonical documentation and rendered prompt guidance state the user-selected rule, while managed calls retain their previous checks.

Ordinary shared Git scenarios now use actual disposable repositories, commits, branches, remotes, HEADs, indexes and linked worktrees. Positive submodule scenarios use real local submodules and nested indexes; synthetic subprocess output remains for named inspection faults and malformed/unrepresentable Git state. Migration and queued-gate scenarios also use real tracked files. Tests now observe literal prompt contracts and independent serialized-record/hash/freshness expectations instead of generating full expected output with the production renderer/converter. The additional valid configuration fragments were moved to domain-named setup helpers.

The first converted-CLI run (`alignment-followups-focused.log`) passed all 148 selected stealth/workflow scenarios and all 52 submodule scenarios, then stopped on an old aggregate fingerprint expectation based on the synthetic two-file inventory. The independent expected inventory now includes the embedded config and ignore files actually reported by Git. Migration scenarios also explicitly configure ignored build outputs and secrets instead of relying on omission from a fake file list. Required Ruff fixes and formatting passed; `git diff --check` passed.

The required complete sequence passed against the follow-up tree, in order, with exit status 0. Results: `alignment-followups-verification.log` and `alignment-followups-verification.exit`.

- `uv sync --python 3.12`: exempt because dependency metadata and the Python floor are unchanged.
- `uv run --active ruff format --check agent_flow tests`: passed, 55 files formatted.
- `uv run --active ruff check agent_flow tests`: passed.
- `uv run --active mypy agent_flow`: passed, 32 source files.
- `uv run --active pytest tests`: passed with the host architecture override deliberately set; 1,098 passed, 3 skipped, 35 warnings in 622.18 seconds.

This run includes the real Git branch, remote, HEAD, worktree, index, gitlink, submodule and migration scenarios; the two storage modes for canonical-ID collision; unrelated plain/Markdown objectives from both launch entry points while managed execution is restricted; and installed-CLI prompt assertions for both modes. No project Git state was mutated. A fresh independent alignment review is next; no clean gate or aligned conclusion is claimed yet.

## Completion of the authorized ad hoc policy

The next full alignment review (`alignment-followups-review.report.json`, transcript alongside it, exit status 0) reported eight findings. One identifies an incomplete consequence of the user-approved ad hoc rule: unrelated requests could launch but changed managed briefs still blocked their completion gates. That consequence remains in the authorized correction scope. The other seven findings are separate pre-existing concerns and are recorded below; they do not expand this change's implementation contract.

Faithful completion scenarios use the explicit original request to launch, then save its separate review objective in the workflow workspace. The three pre-fix scenarios failed on managed-gate overwrite for paused work or blocked gate marking for changed canonical/adopted briefs (`adhoc-completion-before.log`). An initial test wrongly expected paused work with an already-fresh managed gate to be unable to finish; that assumption was removed after inspecting the actual contract, with no production lifecycle change. The corrected test checks preservation of its paused state and existing managed gate.

Selected stealth attempts now give separate explicit ad hoc objectives separate local implementation-gate records. Status, marking and invalidation use the same target identity; managed revision restrictions remain on the managed contract. The managed record and execution are preserved, and an ad hoc record cannot supply the managed attempt's finish gate. Migration already discovers these local JSON records through its existing wildcard. No gate-record schema or lifecycle transition changed. Storage guidance and the shared implementation prompt document the behavior; prompt assertions cover both storage modes.

The four focused completion scenarios passed (`adhoc-completion-focused.log`, 4 passed, 148 deselected). The required complete verification passed again, in order, with exit status 0: `adhoc-completion-verification.log` and `adhoc-completion-verification.exit`.

- `uv sync --python 3.12`: exempt because dependency metadata and the Python floor are unchanged.
- `uv run --active ruff format --check agent_flow tests`: passed, 55 files formatted.
- `uv run --active ruff check agent_flow tests`: passed.
- `uv run --active mypy agent_flow`: passed, 32 source files.
- `uv run --active pytest tests`: passed with the host architecture override deliberately set; 1,102 passed, 3 skipped, 35 warnings in 558.41 seconds.

An independent implementation review against this objective will verify the authorized corrections; a whole-repository aligned verdict is not claimed. The unrelated active brief's gate will not be replaced by this ad hoc work's review result.

## Separately reported concerns

The latest full alignment report's seven other findings remain outside the authorized corrections: symlink review-target content freshness (high); stealth root-instruction scope (medium); configured-provider selection for practice reviews (medium); successful filesystem CLI scenarios using CliRunner (medium); ordinary gate setup calling internal workflow functions (medium); one initialization expectation using the production defaults helper (low); and home-init repetition comparing timestamps without bytes (low). These findings were based on source inspection, with live prompt rendering blocked in the reviewer's read-only environment; this task has not reproduced or changed those separate claims. Keep them separate in reporting and future decisions. The implementation reviewer should assess this objective and its authorized corrections, without adopting those new findings as additional requirements.

## Final review launch status

Automatic approval review initially rejected the independent implementation-review launch, requiring explicit user authorization to send this saved objective file to Codex in addition to the previously approved canonical documents and source/tests. The user explicitly approved that payload on November 13. The read-only implementation review then ran successfully: `alignment-fixes-implementation-review.log`, native transcript `alignment-fixes-implementation-review.transcript.log`, exit status `alignment-fixes-implementation-review.exit` (0). Its readiness was `needs work`, with one in-scope finding and its associated regression gap; no clean gate was recorded.

## Implementation review correction: semantic checks alongside malformed siblings

The independent reviewer found that structural invalidity anywhere in a collection suppressed semantic rules that depend only on other fields or valid sibling entries. This directly concerns the originally authorized one-shot repair contract, so its correction remains in scope. Ten faithful installed-CLI reproductions failed before the correction (`report-sibling-validation-before.log`): four provider/repair combinations for a document-inventory mismatch alongside malformed coverage evidence; four component/kind/mode combinations for a valid sibling's incorrect status beside a malformed component; and two practice-kind cases with independent checklist/documentation errors inside otherwise malformed objects.

Validation now keeps one structural violation inventory and evaluates semantic rules through scoped field projections and item contexts. Invalid parent structures are not traversed. Inventory checks use their identifying fields, valid rows retain their local checks, and metadata defects do not hide checklist, documentation or enforcement errors. Outcome validation considers the outcomes compatible with known facts instead of converting unknown fields into a false completion claim. Cross-area and cross-component checks run only when the references they require are known. The report schema, one-repair limit, provider selection and transport behavior are unchanged.

The expanded focused check passed 63 cases (`report-sibling-validation-focused.log`, 379 deselected), including malformed area metadata, a malformed shared area with an independent component, and positive/negative cases distinguishing established incompleteness from unknown evidence. The required full format/lint/type/test sequence is running against the final refinement: `report-sibling-validation-verification.log` and `report-sibling-validation-verification.exit`. Dependency metadata and the Python floor remain unchanged, so dependency sync is exempt. After these checks, repeat the independent implementation review against this same authorized objective. The seven separately reported concerns remain outside this correction.

The first full sequence stopped at mypy, before tests, because a loop reused a local name first for a validation context and then for a string scope ID. That naming conflict is corrected. The required sequence restarted in order; current results are `report-sibling-validation-verification-2.log` and `report-sibling-validation-verification-2.exit`.

The restarted required sequence passed, in order, with exit status 0:

- `uv sync --python 3.12`: exempt because dependency metadata and the Python floor are unchanged.
- `uv run --active ruff format --check agent_flow tests`: passed, 55 files formatted.
- `uv run --active ruff check agent_flow tests`: passed.
- `uv run --active mypy agent_flow`: passed, 32 source files.
- `uv run --active pytest tests`: passed with the host architecture override deliberately set; 1,124 passed, 3 skipped, 35 warnings in 427.02 seconds.

No source change followed this successful run. The next independent implementation review uses this same user-approved objective and records its result in `alignment-fixes-implementation-review-2.log` and the companion native transcript/exit files.

## Implementation review 2: independently known scalar mismatches

The second independent implementation review completed with exit status 0 and readiness `needs work`. Its compound finding named two cases: a wrong checklist path beside a malformed section, and a wrong selected practice flavor beside malformed standard metadata. The first was confirmed through the installed CLI; the second was not reproduced as a missing violation.

- Checklist path/section: confirmed in both directions and both providers. A scalar mismatch with configured metadata is now checked independently of the other scalar's shape. The existing combined diagnostic preserves both actual values, explicitly identifying a missing field when appropriate.
- Selected practice flavor/standard: not reproduced. The practice schema already uses singleton enums for the selected flavor, standard ID and standard version. Six attempted combinations all supplied the wrong fields to repair as located structural violations (`report.flavor`, `report.standard.id` or `report.standard.version`), alongside each malformed sibling. No violation was omitted; the attempted test expected an additional redundant generic diagnostic. Those six test cases were removed and the selection-validation code was restored. No behavioral change or permanent fixture is retained for that claim.
- Audit of the same coupled-comparison pattern confirmed four component-standard and four rule-reference cases across testing and architecture reviews. Those schema fields permit multiple scalar values, so their configured-value mismatch is a separate semantic violation. Each known standard ID/version and source/item error now survives a malformed sibling. Unknown values are never treated as evidence of mismatch.

The initial probe log (`report-field-independence-before.log`) contains 18 failed assertions: 12 confirmed missing semantic violations and six expectations of redundant diagnostics. The focused follow-up (`report-field-independence-focused.log`) had 75 passing retained cases and six failed duplicate-diagnostic expectations before those unconfirmed cases were removed. Required verification is now running against the retained corrections: `report-field-independence-verification.log` and `report-field-independence-verification.exit`. Dependency metadata remains unchanged; dependency sync is exempt. A new independent review should verify the confirmed correction and this evidence-based disposition, without requiring duplicate diagnostics for singleton-enum violations already supplied to repair.

The required verification of these retained corrections passed in order with exit status 0 (`report-field-independence-verification.log` and `.exit`):

- `uv sync --python 3.12`: exempt; dependency metadata and the Python floor are unchanged.
- `uv run --active ruff format --check agent_flow tests`: passed, 55 files formatted.
- `uv run --active ruff check agent_flow tests`: passed.
- `uv run --active mypy agent_flow`: passed, 32 source files.
- `uv run --active pytest tests`: passed with the host architecture override deliberately set; 1,136 passed, 3 skipped, 35 warnings in 416.40 seconds.

No source edits followed that successful run. The next independent review records its result in `alignment-fixes-implementation-review-3.log` and companion transcript/exit files.

## Implementation review 3: canonical Markdown eligibility

The third implementation review completed with exit status 0 and readiness `needs work`, with no code findings or test gaps. Its sole low-severity finding was a documentation omission: the two canonical descriptions of ordinary Markdown eligibility listed brief/current/archive stores without explicitly listing the full stealth execution store, although the implemented restriction and prompts already covered it. `docs/contact-surfaces.md` and `docs/storage-modes.md` now explicitly exclude stealth execution workspaces and state that snapshots remain managed even when nonselected, with retry through the canonical brief. The ordinary request file's separate ad hoc behavior remains explicit. No production code or tests changed for this clarification.

Required verification is running after that documentation change: `alignment-doc-clarification-verification.log` and `alignment-doc-clarification-verification.exit`. Dependency sync remains exempt because dependency metadata and the Python floor are unchanged. After this sequence, repeat the independent implementation review against the same objective.

The documentation-change verification passed in order with exit status 0:

- `uv sync --python 3.12`: exempt; dependency metadata and the Python floor are unchanged.
- `uv run --active ruff format --check agent_flow tests`: passed, 55 files formatted.
- `uv run --active ruff check agent_flow tests`: passed.
- `uv run --active mypy agent_flow`: passed, 32 source files.
- `uv run --active pytest tests`: passed with the host architecture override deliberately set; 1,136 passed, 3 skipped, 35 warnings in 423.13 seconds.

The next independent implementation review records its result in `alignment-fixes-implementation-review-4.log` and companion transcript/exit files. No source or canonical-document edits followed the successful verification above.

## Implementation review 4: source-owner-specific partial linkage

The fourth independent implementation review completed with exit status 0 and readiness `needs work`. Its in-scope finding was confirmed: malformed linkage in an unrelated component suppressed a known package-source authorization violation. The pre-fix installed-CLI probe had four failures and four passing owner-uncertainty controls (`shared-source-linkage-before.log`). An expanded identity/ownership probe also exposed four cases where an unrelated malformed identity still suppressed the violation (`shared-source-linkage-identity-before.log`, 4 failed and 28 passed before the final correction).

Shared-source validation now determines authority from configured source ownership and each owner's reported linkage. Repository-wide sources remain available directly. Known unlinked owners cannot gain authorization from an unrelated malformed row. Missing owner identities and malformed actual-owner linkage remain uncertain; if several components own a source, any linked or still-uncertain owner can authorize it after repair. Such uncertainty prevents an unsupported scope rejection, while its structural/inventory violations are still reported. The rule and report schema are unchanged; only independently checkable violations are added to the existing one-shot repair request.

The regression matrix covers both storage modes and practice kinds, malformed identities and linkage, actual versus unrelated owners, and multiple owners. The expanded focused repair/validator check is recorded in `shared-source-linkage-focused.log`. Required verification and another independent review remain pending; the seven separately reported concerns stay outside scope.

The expanded focused check passed: 107 tests, 379 deselected in 40.87 seconds. The required full sequence is running in order, with output and exit status in `shared-source-linkage-verification.log` and `shared-source-linkage-verification.exit`. Dependency metadata and the Python floor remain unchanged; dependency sync is exempt.

The full required sequence passed in order with exit status 0:

- `uv sync --python 3.12`: exempt; dependency metadata and the Python floor are unchanged.
- `uv run --active ruff format --check agent_flow tests`: passed, 55 files formatted.
- `uv run --active ruff check agent_flow tests`: passed.
- `uv run --active mypy agent_flow`: passed, 32 source files.
- `uv run --active pytest tests`: passed with the host architecture override deliberately set; 1,168 passed, 3 skipped, 35 warnings in 442.42 seconds.

No source changes followed that run. Repeat the independent implementation review against this same objective; its result goes in `alignment-fixes-implementation-review-5.log` and companion transcript/exit files.

## Final independent review outcome

The fifth independent implementation review completed with exit status 0 and readiness `ready`: no findings and no test gaps. Result: `alignment-fixes-implementation-review-5.log`; native transcript: `alignment-fixes-implementation-review-5.transcript.log`; exit status: `alignment-fixes-implementation-review-5.exit`. The reviewer read all five configured canonical documents, used this explicit objective as the contract, and verified the recorded required checks and artifact validation. The unrelated current managed brief/workbook and queued Xcode brief were excluded from the correction contract.

The authorized corrections are complete. Latest required verification remains the successful `shared-source-linkage-verification.log` run: formatting, lint, mypy, and 1,168 passed / 3 skipped. No production source, test or canonical-document edits followed that run. The independent readiness result is recorded here without replacing the unrelated managed change's implementation-gate record or changing Git state. The seven concerns listed under Separately Reported Concerns remain outside this change; no whole-repository `aligned` claim is made.
