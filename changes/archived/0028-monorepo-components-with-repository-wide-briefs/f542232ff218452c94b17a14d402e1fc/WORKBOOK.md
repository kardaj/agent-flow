# Change Workbook

Brief: 0024-agent-help-single-page-reference

### 2026-10-01T20:52:26+02:00 - implementation: Brief 0024 contract and scope

<!-- agent-flow:structured-entry -->

#### What Changed

Invocation explicitly targets changes/briefs/0024-agent-help-single-page-reference.md; current metadata still identifies completed prior scope 0023. Read both briefs and validated 0024 successfully. Implement 0024 without changing branches or current change metadata. Preserve existing files and use an explicit 0024 target for the independent implementation review. Scope: generated single-page command help, leaf help metadata, removal of three duplicate commands, brief id/slug gate-status lookup, canonical docs, and subprocess coverage.

#### Canonical And Brief Alignment

Explicit invocation contract is brief 0024; current 0023 metadata is preserved.

#### Tests And Verification

Brief 0024 validates with no errors or warnings; implementation verification follows.

#### Surprises And Struggles

Current metadata names 0023 while this user request explicitly targets 0024.

#### Workflow Learnings

Use the explicit 0024 review target; preserve existing current-change files and Git state.

#### Follow-Ups

Complete brief 0024, verification, and independent review.

### 2026-10-01T21:06:23+02:00 - implementation: Brief 0024 implementation and scenario coverage

<!-- agent-flow:structured-entry -->


#### What Changed

Added cli_help.py with a command-tree-generated single-page reference, shared leaf argument/option rendering, preserved example lines, and untruncated group descriptions. Added descriptions, help, examples, JSON keys, and defaults across agent commands. Removed agent gate review, agent alignment-review, and agent validate brief-review; retained review brief/implementation/alignment and the human alignment-review command. Gate status resolves queued/current brief ids or slugs only for brief-review, with existing paths first and active current metadata ahead of its remaining queued source. Updated canonical help guidance and contact-surface command names; ported removed-command tests. Existing package prompts already use the kept commands, so no prompt sequencing or templates changed.

#### Canonical And Brief Alignment

The explicit user invocation targets brief 0024; the existing current metadata names 0023. This entry records the user-authorized 0024 contract and review target while preserving prior workflow state. The explicit user scope takes precedence over generic prompt assumptions about current metadata. Brief 0024 validates with no errors or warnings.

#### Tests And Verification

Behavioral scenarios 1-4 and 7 are covered directly by test_single_page_matches_every_leaf_and_enforces_help_contract for both installed and source CLI entrypoints, including all option/argument entries, descriptions, examples, exact leaf/page equality, prompt modes, removal, and JSON help. Scenario 5 is covered directly by test_group_listings_keep_full_descriptions. Scenario 6 by test_json_keys_match_actual_active_change_outputs. Scenario 9 by test_current_without_change_documents_empty_object. Scenarios 8, 10, and 11 by test_status_resolves_only_queued_and_current_briefs_and_prefers_paths, also covering active ids/slugs, path collisions, and other-gate path-only behavior. Scenario 12 by test_duplicate_commands_are_removed. Scenario 13 by the executed provider-fake test_reviews tests for brief/implementation and alignment (Codex and Claude), preserving JSON and transcript contracts. Focused help tests pass: 9; migrated alignment error tests pass: 12. Full suite is running; Ruff lint and format checks pass. Mypy reports two pre-existing workflow.py errors at lines 638-639; checking git show HEAD:agent_flow/workflow.py independently reproduces the same errors, with no new errors in edited production files. No scenario is unfinished or marked not applicable.

#### Surprises And Struggles

Start retains a queued source brief after moving its review record, so current metadata must take precedence for id/slug lookup. A focused test exposed this and passes after the fix. A focused failing rendered-help assertion reproduced duplicate argument entries in Options; options now render only Click options. Disposable tests use a Git file-inventory fake, not repository mutation.

#### Workflow Learnings

Source sync refreshed the local embedded CLI. Its optional global-tool refresh failed with a tunnel error; local sync completed successfully. No Git mutation occurred.

#### Follow-Ups

No unfinished 0024 scope. Independent implementation review remains required.

### 2026-10-01T21:06:46+02:00 - implementation: Brief 0024 final verification

<!-- agent-flow:structured-entry -->

#### What Changed

Completed the brief 0024 command-help and cleanup scope.

#### Canonical And Brief Alignment

Canonical CLI-help guidance and kept contact-surface commands match brief 0024.

#### Tests And Verification

Full suite passed: uv run --active pytest tests -n 4 -q reported 470 passed, 1 skipped. After final argument/help rendering corrections, all 9 focused subprocess help tests passed again. Ruff lint and format checks passed; only the two reproduced baseline mypy errors remain. Final source sync refreshed local assets but its optional global refresh encountered blocked pypi.org outbound access, after a prior tunnel-error warning. The local embedded CLI remains available and is the review entrypoint.

#### Surprises And Struggles

Two baseline mypy errors were reproduced independently from the committed workflow.py.

#### Workflow Learnings

The local embedded CLI refreshed; optional global refresh remains unavailable due to outbound access.

#### Follow-Ups

No unfinished brief 0024 implementation scope; independent review must finish before gate recording.


### 2026-10-01T21:19:34+02:00 - review: Brief 0024 implementation review iteration 1

<!-- agent-flow:structured-entry -->



#### Review

Iteration 1: configured independent read-only Codex reviewer 01a0f8dc-ae8a-7661-a07b-e5e1868db384 (gpt-6-luna, xhigh) reported needs work.

#### Findings

F1: active workflow metadata identifies 0023, conflicting with the user-authorized 0024 command removal. F2: positive coverage for removed validate brief-review is absent under the old 0023 contract. F3: the help guard skips group arguments/options, so future group parameters could lack help or be omitted from the page.

#### Scope Notes

Reviewer treated 0023 as active, read all configured canonical documents, and confirmed brief/workbook/artifact validation. Its workspace_changed gate note is pre-existing and non-blocking. F3 is a valid future-coverage gap. Preserved the prior 0023 state at changes/current/artifacts/0023-state-before-0024 and activated an exact copy of approved 0024 locally; Git and queued briefs are unchanged. The prior review transcript is /private/tmp/agent-flow-0024-review-01a0f8dc.log.


### 2026-10-01T21:22:46+02:00 - review-resolution: Resolve brief 0024 review iteration 1

<!-- agent-flow:structured-entry -->



#### Dispositions

Re-read the full approved 0024 contract after activating it locally. F1 is a valid workflow-state inconsistency, resolved by preserving the exact previous 0023 CHANGE.md, WORKBOOK.md, and gates in changes/current/artifacts/0023-state-before-0024, then copying the approved 0024 brief and its reviewed evidence into current state. No contract wording or Git state changed. F2 is not a 0024 test gap: active 0024 explicitly requires removing validate brief-review, and the replacement freshness and removal tests satisfy that contract. F3 is valid: group parameter help and single-page inclusion must be guarded. Separately, a nested-caller file/id collision reproduced a path-precedence regression within the explicit 0024 edge-case contract; this is not claimed as a reviewer finding.

#### Changes

cli_help.py now shares argument/option rendering between groups and leaves and includes parameter-bearing group help on the single page; current groups without custom parameters keep their layouts. test_agent_help.py checks parameters before skipping groups, checks root group parameters, and exercises a representative future root option and nested group option/argument extension through a subprocess loading installed assets. The focused extension test failed on the missing agent config section before the fix. A nested-caller path collision test also failed (fresh queued record instead of raw-path fallback); cli.py now preserves existing caller-relative paths before id/slug resolution. Earlier workbook entries describing preserved current metadata are historical; 0024 is now the current contract. Git branch remains unchanged under read-only Git policy.

#### Verification

All 10 focused help tests pass on the final renderer and caller-path fix. The nested-caller regression test failed before its fix. The final full suite passed: `uv run --active pytest tests -n 4 -q` reported 471 passed, 1 skipped, and 54 warnings. Ruff check and format checks pass for all production and test files. Baseline mypy errors remain unchanged. Active brief and workbook validation pass, and the approved brief-review evidence is fresh for current 0024. Source sync refreshed the local embedded CLI; optional global refresh still warns about a tunnel error. Review transcripts live outside the workspace to prevent self-reading of growing logs.

### 2026-10-01T21:34:26+02:00 - review: Brief 0024 implementation review iteration 2

<!-- agent-flow:structured-entry -->



#### Review

Iteration 2: configured independent read-only Codex reviewer 01a0f8ee-596f-7f20-8cd0-d3107e4a9de8 (gpt-6-luna, xhigh) reported ready.

#### Findings

No findings. No test gaps.

#### Scope Notes

Reviewer read every configured canonical document and confirmed canonical alignment and brief/workbook/artifact validation. The unchanged external global executable is pre-existing and non-blocking because its optional refresh failed; source and local embedded CLI include the reviewed change. Gate awaits owner recording. Transcript: /private/tmp/agent-flow-0024-implementation-review-2.log. Before recording, the owner independently reproduced a remaining in-scope unmatched-target bug: CHANGE incorrectly resolves through the current filename stem while its absolute raw path reports target_changed. This is separate from the reviewer result and requires a small fix and another review.


### 2026-10-01T21:35:31+02:00 - review-resolution: Resolve final unmatched-target regression

<!-- agent-flow:structured-entry -->



#### Dispositions

Re-read the full active 0024 brief. The owner-discovered CHANGE alias is a confirmed in-scope bug under the exact rule that unmatched values remain raw paths. It is independent of the clean iteration-2 review result. A live read-only CLI reproduction returned fresh for CHANGE but target_changed for its absolute raw path. A focused subprocess regression assertion then failed before the fix, after marking the current brief fresh so the two resolutions produce different results.

#### Changes

cli.py now matches only actual brief id and slug, removing the current filename stem alias. test_agent_help.py asserts that CHANGE and missing-brief retain raw-path behavior while a real current id remains fresh. No other command behavior, output shape, or brief wording changed.

#### Verification

Pre-fix focused test failed with QUALITY_GATE_FRESH instead of QUALITY_GATE_REQUIRED for CHANGE. On the final one-condition fix, all 10 focused help tests pass, and `uv run --active pytest tests -n 4 -q` reports 471 passed, 1 skipped, and 54 warnings. Ruff check and format checks pass across production and tests, as does git diff --check. Mypy reports only the two independently reproduced baseline workflow.py errors. Source sync refreshed the local embedded CLI, and live CHANGE status now reports target_changed as the raw-path contract requires. The third configured independent review is running; its result is required before gate recording.

### 2026-10-01T21:43:53+02:00 - review: Brief 0024 implementation review iteration 3

<!-- agent-flow:structured-entry -->



#### Review

Iteration 3: configured independent read-only Codex reviewer 01a0f8f7-0351-7790-a51f-a11842ffc8ec (gpt-6-luna, xhigh) reported ready on the final implementation. Transcript: /private/tmp/agent-flow-0024-implementation-review-3.log.

#### Findings

No findings. No test gaps. Final verification: 471 passed, 1 skipped; all 10 focused help tests and full Ruff lint/format checks pass.

#### Scope Notes

Reviewer inspected repository source and the local embedded CLI. The optional global uv tool refresh failure is pre-existing and non-blocking; no code changes are required for that environment limitation. The two independently reproduced baseline mypy errors remain outside this change. Current contract is approved 0024, with prior 0023 state preserved under changes/current/artifacts/0023-state-before-0024 and Git unchanged. Owner may now record the implementation gate and verify freshness.


### 2026-10-09T07:20:11+02:00 - implementation: One-time implementation launch confirmation

<!-- agent-flow:structured-entry -->

#### What Changed

Ad hoc user request: explicit implement now explains workflow.start_launches_agent=false and asks for a one-time selected-provider launch, default No. Configuration stays unchanged. Missing commands fail clearly. Other launches retain existing behavior. Scope and evidence: changes/current/implement-launch-objective.txt. Preserve historical 0024 brief and metadata; this user request is separate.

#### Canonical And Brief Alignment

Updated docs/contact-surfaces.md and configure/init-config package prompts to document the confirmed launch behavior. Testing follows docs/testing.md and uses subprocesses through embedded CLI assets in disposable projects with tiny provider executables as side-effect fakes.

#### Tests And Verification

Pre-fix reproducer: seven failing subprocess cases and one passing enabled-launch control; disabled configuration emitted JSON without offering a launch. Scenario coverage includes Yes/No/default, brief/adhoc prompt delivery, saved config preservation, explicit provider, missing executable with automatic launch on/off, EOF, unchanged clarify behavior, and served configuration prompt wording. All eight initial focused cases passed after the fix; extended checks and full suite are running.

#### Surprises And Struggles

Installed agent-flow includes stealth support absent from this source revision; its identical disabled-launch predicate confirms the reported cause. This patch targets shared launch behavior in this checkout. The installed global tool is not changed by these edits. Numeric-only brief resolution is a separate observation and is unchanged.

#### Workflow Learnings

Use an explicit current-work objective target for review of this ad hoc request instead of treating the historical help brief as current user scope.

#### Follow-Ups

Finish test verification and the configured independent review before claiming completion.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-09T07:20:53+02:00 - review: Implementation launch review blocked before execution

<!-- agent-flow:structured-entry -->

#### Review

The required configured independent implementation review was attempted via uv run --active agent-flow agent review implementation --target changes/current/implement-launch-objective.txt -o changes/current/implement-launch-review.log. The sandbox attempt exited 1 before reviewing because its in-process app-server client could not initialize (operation not permitted). A host-access retry was rejected by automatic approval review: the reviewer may send repository and implementation content to the configured external Codex app-server without explicit user authorization of that payload and destination. No workaround or further external attempt was made. No clean gate is recorded.

#### Findings

No reviewer findings are available; review has not run. Eleven focused subprocess tests pass, Ruff lint/format pass, and git diff --check passes. Full suite is running with process alarm aa4e08ba-878f-4050-b0eb-9569b649f901 and artifacts changes/current/implement-launch-tests.log and implement-launch-tests.exit.

#### Scope Notes

The code change is reviewable locally. Explicit permission is needed to send the relevant repository source, tests, documentation, and objective to the configured Codex review service (gpt-6-luna, xhigh). Historical current brief and metadata remain intact.

#### Readiness

blocked: configured independent review could not start and the host retry requires explicit authorization.

#### Review

#### Findings

#### Scope Notes


### 2026-10-09T07:22:24+02:00 - review: Independent review blocked by old embedded discovery

<!-- agent-flow:structured-entry -->

#### Review

Iteration 1, reviewer 01a11f1b-d4b9-73e0-9c0b-7447f7f890fe, configured Codex gpt-6-luna xhigh. User explicitly authorized external review and host access. The reviewer process exited 0 but its verdict is blocked, not ready. Transcript: changes/current/implement-launch-review.log.

#### Findings

Blocking environment finding: the reviewer invoked .agent-flow/cli.sh agent discover and the embedded CLI returned No such command discover. Per the current user-level instructions, it stopped rather than working around a discovery error. No implementation review or canonical-alignment review occurred. No clean gate is recorded.

#### Scope Notes

Pre-existing-blocking: embedded installation predates the discovery command supported by the installed global CLI. User AGENTS instructions reserve root lifecycle commands (including sync) for the operator. Do not fix this by changing launch UX source, bypassing discovery, or invoking operator-only sync from the agent. An operator refresh is required before another review attempt.

Verification completed: full suite exited 0 with 478 passed, 1 skipped, 54 warnings in 137.82 seconds. Eleven focused launch/prompt subprocess tests passed separately, including three added after the full-suite collection. Ruff lint and format checks and git diff --check pass.

#### Readiness

blocked solely on the required independent review, which could not begin due to the old embedded CLI.

#### Review

#### Findings

#### Scope Notes


### 2026-10-09T08:08:00+02:00 - implementation: Resolve launch-prompt conflicts against remote main

<!-- agent-flow:structured-entry -->

#### What Changed

Resolved the two textual conflicts during rebase of commit 3f852ed onto remote main 4944b49: agent_flow/assets/templates/prompts/configure.md.j2 and init-config.md.j2. Each resolved file preserves stage 2 (main) byte-for-byte except for adding the one-time implementation launch guidance exactly once. Retained main's resolved external config paths, agent_cli command routing, shared model policy, and stealth-safe temporary/config sync instructions.

#### Canonical And Brief Alignment

Latest user request explicitly asks for remote-main conflict resolution. This is separate from the historical current help brief. No source behavior was broadened. Resolved prompts match docs/storage-modes.md and existing launch UX. Git access remains read-only; no staging or rebase continuation was attempted.

#### Tests And Verification

Read-only stage-2 comparison passed for both templates; no conflict markers remain in agent_flow, tests, or docs; git diff --check passes. Configuration/init prompt tests: 19 passed, 159 deselected. Launch, stealth, and model-default test run is pending under process alarm ff5014de-bc36-4382-8783-b852a6fc1b72; logs and status are changes/current/merge-resolution-tests.log and merge-resolution-tests.exit.

#### Surprises And Struggles

Git reports an interactive rebase of main onto origin/main 4944b49, with only the launch-confirmation commit being replayed. Dependency synchronization for the merged lockfile required approved PyPI network access. Git still reports UU until the operator stages the resolved files.

#### Workflow Learnings

Resolve template conflicts by retaining main's storage-aware mechanics and inserting only the new behavior sentence.

#### Follow-Ups

Finish the pending focused checks; operator stages the two templates and continues the rebase. Independent review remains blocked by the existing obsolete embedded discovery command until an operator refreshes it; no clean gate is claimed.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-09T08:24:06+02:00 - implementation: Personal provider environment defaults

<!-- agent-flow:structured-entry -->

Ad hoc user-approved objective: changes/current/provider-home-objective.txt supersedes unrelated historical brief 0024. Added personal provider env defaults to owner and all review subprocesses; inherited values win; environment-only settings work; home init preserves existing settings/comments and rejects malformed input before writes. Added disposable embedded and stealth subprocess coverage for provider isolation, all launch paths, inherited empty/nonempty values, malformed settings, home preservation and idempotency. Ruff passes; focused checks passed; full suite running. Independent configured implementation review follows.

#### What Changed

Added user-level provider env defaults across owner, streamed-review and structured-review subprocesses. home init now preserves user settings and comments. Follow-on user scope removes start and all Git mutation support, with implement activating and reusing reviewed briefs.

#### Canonical And Brief Alignment

The user-approved ad hoc objective in provider-home-objective.txt supersedes unrelated historical brief 0024. Disposable CLI tests and shared outside-world boundaries follow docs/testing.md. Storage, provider and launch contracts are documented in canonical docs.

#### Tests And Verification

Ruff and initial focused provider-home checks passed. Earlier full suite completed 615 passed, 13 failed, 1 skipped; all failures invoked the start command removed by concurrent follow-on scope. Final verification will run against the completed combined change.

#### Surprises And Struggles

Sync refreshed the stale embedded CLI. The optional global reinstall initially hit sandbox network restrictions. The reviewer identified missing rendered prompt/privacy and in-process nonmutation tests; these are now added.

#### Workflow Learnings

Populate the structured sections emitted by workbook append after using --body. Run final verification and review on a stable workspace after scope changes.

#### Follow-Ups

Finish activation tests, full final verification, independent review and clean-gate recording. No branch mutation or personal-settings edits are authorized or needed.


### 2026-10-09T08:30:57+02:00 - review: Provider homes: first independent review

<!-- agent-flow:structured-entry -->

Iteration 1; reviewer 01a11f55-8946-73f3-8cbd-1201f306269f; readiness needs work. Findings: incomplete owner workbook sections and full-suite results pending. Test gaps: rendered configure/init-config provider-home guidance; disabled launch-plan privacy; parent environment nonmutation checked at wrong process boundary. No production defect found. Full suite subsequently ended 615 passed, 13 failed, 1 skipped; failures arose because the new user-approved start removal changed source during this earlier run. Expanded activation scope now requires fresh final verification and review. All actionable findings are accepted and will be resolved before completion.

#### Review

Iteration 1, reviewer 01a11f55-8946-73f3-8cbd-1201f306269f, needs work. Full transcript: provider-home-review.log.

#### Findings

Accepted all findings: empty structured workbook sections, missing final suite evidence, rendered configuration prompt guidance, launch-plan privacy and parent-process environment nonmutation coverage. Tests and workbook sections are being corrected; no production defect was reported.

#### Scope Notes

The initial review covered provider homes only; later user authorization folds activation into implement and removes branch mutations. A new configured review will cover the combined final objective.

### 2026-10-09 - review-resolution: Provider homes and implementation activation

<!-- agent-flow:structured-entry -->

#### Dispositions

Accepted every iteration-1 finding from reviewer 01a11f55-8946-73f3-8cbd-1201f306269f. Filled the owner implementation and review sections. Added CLI-served prompt assertions, disabled-plan privacy coverage, and a runner-boundary test that inspects the launching process environment during and after adapter invocation. The remaining verification finding requires a completed fresh suite and review, which are pending. No production bug was reported, so a pre-fix bug reproducer was not applicable to these coverage/documentation gaps.

#### Changes

The approved follow-on scope replaces start with activation through implement and Project.implement, removes all Git mutation adapter code, leaves legacy Git configuration readable but inert, and avoids proposed branch names in new briefs. Activation preserves brief validity and fresh-review checks, snapshot/workbook/gate preparation, rollback on errors, execution ownership, and repeated same-brief state. Configuration prompts and canonical storage/provider documentation reflect both requested changes.

#### Verification

Ruff passes; six initial activation/removal checks pass in embedded and stealth modes. Expanded focused verification completed successfully: 275 passed in 152.75 seconds, exit 0, recorded in activation-focused-tests.log and activation-focused-tests.exit. Added stale/invalid/done-brief rejection, confirmation-decline preservation, legacy-settings nonmutation, repeated execution preservation, alternate-brief rejection, and removed-command checks. Existing stealth ownership test now compares provider captures before/after a rejected invocation because activation through implement already launches once. Full-suite verification completed 636 passed, 1 failed, 1 skipped: the remaining harness-policy test expected an operator denial rule for the removed start command. Updated it to assert that no obsolete start policy is generated, matching command removal. This was a stale test expectation, not a production defect. Workbook validation and git diff --check pass. Embedded CLI and global tool were synchronized successfully. Fresh full verification and independent review will follow this last test correction.


### 2026-10-09T08:49:25+02:00 - review: Combined implementation: second independent review

<!-- agent-flow:structured-entry -->

Iteration 2; reviewer 01a11f66-c15a-75f2-b25c-ef428e09852a; readiness needs work. Accepted: latest full-suite evidence must be recorded in workbook; direct stealth reviewer environment coverage should be added. Findings about old brief 0024 and its unimplemented single-page CLI help are out of scope: the user explicitly authorized provider homes and removing start without branches as separate ad hoc work, and iteration 1 accepted that boundary. No scope change or additional user decision is needed. Full suite actually passed before this review: 637 passed, 1 skipped, exit 0 in combined-verified-tests.log/.exit. No production defect reported.

#### Review

Reviewer 01a11f66-c15a-75f2-b25c-ef428e09852a, iteration 2, needs work. Transcript: combined-review.log.

#### Findings

Accepted the missing direct stealth-review environment coverage and stale workbook verification record. Disposed of help-page and old-brief findings as out of scope based on the explicit current user requests, not by changing their intended behavior.

#### Scope Notes

The historical 0024 Change Brief remains untouched. The user approved this separate ad hoc objective and explicitly removed start, superseding any older assumption that kept it. Applicable canonical docs remain authoritative. No additional product decision is pending.

### 2026-10-09 - review-resolution: Combined review iteration 2

<!-- agent-flow:structured-entry -->

#### Dispositions

Findings 1-3 and their help-scenario test gap: out of scope. The user's current instructions define separate ad hoc work; the historical help project was not requested. The first review already recognized that boundary. Recorded the explicit user decision in the objective so the next reviewer can assess the applicable contract without inferring a scope change. Finding 4 and final-verification gap: addressed by recording the completed full run below. Finding 5: addressed with direct stealth review tests.

#### Changes

Added six disposable stealth CLI tests for Codex and Claude across ordinary implementation reviews, logged implementation reviews, and structured alignment reviews. The stateful provider fake optionally emits native review events while capturing its actual home environment. Tests assert the selected personal home reaches the reviewer, no execution is activated, and the source checkout receives no workflow files. No production code changed in this iteration.

#### Verification

The final complete full suite passed 643 tests with one skip in 181.01 seconds, exit 0, including the six new stealth review scenarios. Evidence: changes/current/combined-complete-tests.log and combined-complete-tests.exit. This completed result is recorded before the next independent review; no full-suite verification remains pending. The prior full suite also passed 637 tests with one skip in 155.96 seconds before iteration 2. All six added stealth-review cases passed separately in 12.43 seconds. Ruff, workbook validation and git diff --check pass. Production code and the synchronized embedded/global installations have not changed since the earlier passing full suite.

### 2026-10-09 - review: Combined implementation iteration 3

<!-- agent-flow:structured-entry -->

#### Review

Reviewer 01a11f70-999b-7e40-a291-1f1e6ec1d86f returned needs work. Transcript: combined-review-3.log. No production or newly added test defects were reported.

#### Findings

All findings and test gaps concern the unrelated historical help brief still selected as current: its help-page requirements, command cleanup and related canonical text. The reviewer accepted completed 643-pass verification and recorded no remaining provider-home or activation coverage gaps. The stale selection must be corrected so the gate can evaluate the actual ad hoc objective using its own contract.

#### Scope Notes

The user explicitly authorized provider homes and activation through implement without branch mutations. The help project remains separate pending work and is preserved, rather than being implemented or discarded to satisfy this review.

### 2026-10-09 - review-resolution: Restore pending help brief and select ad hoc context

<!-- agent-flow:structured-entry -->

#### Dispositions

The repeated contract finding is resolved at workflow state, without altering any requested product behavior. The sole historical current CHANGE.md was a todo brief with no started_at and exactly the same hash as its existing queued fresh-review record. Returned it unchanged to its canonical queued path, changes/briefs/0024-agent-help-single-page-reference.md. Removed only the byte-identical duplicate current brief-review record; the existing queued record is retained. No history was marked complete, and the old help work remains pending.

#### Changes

Preserved the help brief byte-for-byte (SHA-256 6d85462a0f3dc09898ccdfe563b8de52cb4ec618df9bd8e9a4badb1e3147ae84), restored its queued context and updated the ad hoc objective to describe the corrected selection. The workbook and all review evidence remain under changes/current. No production code, test code, configuration or provider settings changed in this iteration. No Git state was mutated.

#### Verification

agent current now returns {}. The queued help brief's review gate reports QUALITY_GATE_FRESH and its checksum is unchanged. git diff --check passes. The full suite remains 643 passed, one skipped, exit 0; production and tests are unchanged since that run. A new independent implementation review will evaluate the corrected ad hoc context.

### 2026-10-09T09:09:00+02:00 - review: Combined implementation: review iteration 4

<!-- agent-flow:structured-entry -->

Reviewer 01a11f79-3206-7bc0-943d-a5e5296b56d0; needs work. Scope accepted with agent current empty and queued help brief out of scope. No production defect reported. Accepted test gaps: preserve gate/evidence across repeated implement; assert public Project.start removal; verify tilde and variable expressions pass literally. Full suite remains 643 passed, one skipped. Add assertions, verify, and repeat independent review.

#### Review

Iteration 4, reviewer 01a11f79-3206-7bc0-943d-a5e5296b56d0, needs work. Transcript: combined-review-4.log.

#### Findings

Accepted all three additional assertion gaps. No production defects, invalid canonical guidance or unresolved scope findings were reported.

#### Scope Notes

The reviewer confirmed that agent current is empty and queued help brief 0024 is out of scope. Existing full-suite, workbook, artifact and Ruff evidence was accepted.

### 2026-10-09 - review-resolution: Remaining evidence, API and literal-value assertions

<!-- agent-flow:structured-entry -->

#### Dispositions

All three iteration-4 gaps are addressed by strengthening existing behavior tests. No production bug was reported or reproduced; regression-before-fix requirements therefore do not apply to this assertion-only iteration.

#### Changes

Repeated implement now verifies byte-for-byte preservation of the current snapshot, proof artifact, artifact registry and implementation-review gate, plus continued gate freshness, in both storage modes. The public activation test calls Project.implement and asserts Project.start is absent. Existing provider-default tests now pass values containing literal tilde, $HOME and ${HOME}, retaining their spaces, across both providers and all launch paths. Production code is unchanged.

#### Verification

Ruff passes. Focused verification of the strengthened scenarios passed all 15 tests in 9.26 seconds, exit 0, recorded in review-4-focused-tests.log and review-4-focused-tests.exit. Final full verification after the strengthened assertions also passed: 643 tests, one skipped in 172.55 seconds, exit 0. Evidence is changes/current/review-4-full-tests.log and review-4-full-tests.exit. This completed result is recorded before the next independent review. Workbook validation and git diff --check pass. No product code changed after the earlier passing full suites.

### 2026-10-09 - review: Final combined implementation ready

<!-- agent-flow:structured-entry -->

#### Review

Iteration 5; configured independent reviewer 01a11f82-34d4-7ba0-b8fc-4cac416afd5b; readiness ready. Completed successfully with exit 0. Transcript: changes/current/combined-review-5.log.

#### Findings

No findings. No test gaps. All previously accepted provider-home, activation, evidence-preservation, API-removal and literal-environment assertions are resolved. The final suite passed 643 tests with one skip, and Ruff passed.

#### Scope Notes

The reviewer inspected all four configured canonical documents and found no material mismatch; workbook and artifact validation passed. agent current remains empty, and the unrelated queued help brief is preserved unchanged with its fresh brief review. Embedded and global installations were synchronized. No production or test files changed after this ready review; only this workbook summary and gate recording follow.

### 2026-10-10 - implementation: Numbered brief lookup and authorized store migration

<!-- agent-flow:structured-entry -->

#### What Changed

Fix the newly reported implement 0001 regression as a separate ad hoc objective, changes/current/brief-lookup-objective.txt. Exact padded sequences resolve unique queued or archived numbered briefs and the current snapshot when applicable. Missing numbered references fail before confirmation and provider launch with the searched store and storage-selection guidance. Ambiguous sequences fail explicitly; prose objectives and existing ID, slug and path handling remain supported. Updated canonical CLI/storage guidance and both configuration prompts with rendered-output assertions.

#### Canonical And Brief Alignment

The user reported discovery configured false and implement 0001 incorrectly launched ad hoc. Reproduced discovery faithfully in the actual Google services checkout: environment and settings selected agent-work while its registration and brief were in the old default store. Explicit old-home discovery found the project. The user explicitly chose migrating the existing project into configured agent-work. This is separate from the numeric-resolution and silent-fallback defects. Agent current in this repository remains empty; queued historical help brief 0024 is unrelated and unchanged.

#### Tests And Verification

Before production changes, all 11 new subprocess regression cases failed as expected, recorded in brief-lookup-pre-fix.log (exit 1). After the fix those same 11 cases pass in both storage modes (6.08 seconds, exit 0). Added archive-file, archive-directory, queued/archive ambiguity and current-only lookup assertions; expanded focused and full verification follow. Ruff check --fix and format pass.

#### Surprises And Struggles

Changing work_home does not migrate existing registrations. The selected store contained only its schema marker. Migrated all three project files byte-for-byte with SHA-256 verification; retained the original store and its local state. Preserved the existing content-based brief-review record byte-for-byte, including original reviewer, timestamp and target provenance; its hash matches the relocated unchanged brief and agent gate status reports QUALITY_GATE_FRESH. No execution history or binding existed. Did not transfer the old implementation gate, whose workspace/store context is different. Migration manifest: brief-store-migration.json. Actual user-checkout discovery now reports configured true, stealth mode, selected agent-work home and the expected project ID; current remains empty.

#### Workflow Learnings

Numeric brief references need an explicit failure boundary before generic objective fallback. Test through disposable CLI projects with provider fakes; reproduction did not launch a real provider or change the Google services source checkout. Git remains read-only.

#### Follow-Ups

Finish verification, synchronize local/global installations, verify installed numeric lookup read-only in the user's checkout, and complete configured independent implementation review before recording a fresh gate for this objective.

### 2026-10-10 - implementation: Numbered lookup focused verification and deployment

<!-- agent-flow:structured-entry -->

#### What Changed

Completed the numeric reference fix and authorized project-store migration. Source agent sync refreshed embedded artifacts and successfully reinstalled the global agent-flow tool. No Git mutation or Google services source edits occurred.

#### Canonical And Brief Alignment

Canonical guidance and rendered configuration prompts now explain exact padded sequences, missing-reference failures and storage selection. Historical help brief 0024 remains queued and unchanged. This repository has no current brief; the review target remains brief-lookup-objective.txt.

#### Tests And Verification

All 18 focused subprocess cases pass after correcting test setup to read JSON from agent paths rather than human-facing init output. Ruff passes. Workbook and artifact validation pass; git diff --check passes. Installed agent-flow agent validate brief 0001 from the actual Google services checkout now returns ok true with no warnings or errors. Discovery finds the migrated project and agent current remains empty, confirming verification did not activate a brief or launch a provider. Full-suite verification is running in brief-lookup-full-tests.log with exit recorded in brief-lookup-full-tests.exit.

#### Surprises And Struggles

The first expanded focused run contained five test-harness JSON parsing errors because init emits prose. Corrected the tests to initialize then query agent paths; all expanded scenarios pass. No product defect was implicated by those setup failures.

#### Workflow Learnings

Read-only validation of numeric lookup through the installed CLI verifies the user's real registration and brief without starting another implementation session. Preserve original brief-review provenance on migration; implementation freshness is context-dependent and was not transferred.

#### Follow-Ups

Record the completed full-suite result before the configured independent implementation review, resolve any findings, and record a fresh gate only after a ready result.

### 2026-10-10 - implementation: Ordinary Markdown requests as ad hoc objectives

<!-- agent-flow:structured-entry -->

#### What Changed

The user explicitly extended the request: ordinary Markdown files must be accepted as ad hoc requests. Existing Markdown files outside managed brief/current/archive directories now supply their UTF-8 contents and absolute source path as the ad hoc objective. They require no managed brief format or brief-review gate and do not activate a brief. Explicit ad hoc invocation context takes precedence over a current brief as the target; managed state remains unchanged. Canonical path, relative-path and symlink aliases retain managed validation/review checks. Updated the implementation prompt, configuration prompts, command help and canonical storage/CLI guidance.

#### Canonical And Brief Alignment

The current ad hoc objective has been updated with this additional user-authorized scope. No historical brief was activated or edited. This repository's current remains empty. The completed migration and numeric lookup changes remain part of the same combined review objective; the actual Google services checkout remains untouched.

#### Tests And Verification

Lookup-only full verification completed successfully before this extension: 659 passed, one skipped in 140.44 seconds, exit 0 (brief-lookup-full-tests.log/.exit). All six new Markdown-file scenarios failed before feature implementation, recorded in markdown-request-pre-fix.log. After implementation, all 30 combined focused scenarios pass in 21.39 seconds: numeric matching/missing/ambiguity, archive/current lookup, local and external Markdown with spaces, preservation of an existing active brief, canonical relative-path and symlink review enforcement, one-time confirmation accept/decline, and rendered configuration prompts. Ruff, workbook/artifact validation and git diff --check pass. Evidence: markdown-request-focused.log. A new complete suite will verify the final combined scope before independent review.

#### Surprises And Struggles

The previous implementation prompt always preferred a current brief, which would override an explicit ad hoc request. Clarified invocation precedence so the newly supported Markdown objective remains the target while preserving current managed state. Relative managed paths are normalized before activation so they work without bypassing gate checks.

#### Workflow Learnings

Include request contents directly in the owner prompt so external request files do not require extra provider permissions. Classify both lexical and resolved paths to prevent symlink aliases from bypassing managed review requirements. All real provider interactions in regression tests remain replaced by disposable fake processes.

#### Follow-Ups

Synchronize embedded and global tools, complete the final full suite, record its result before independent review, and resolve findings until ready before recording a fresh implementation gate.

### 2026-10-10 - implementation: Final combined lookup and Markdown verification

<!-- agent-flow:structured-entry -->

#### What Changed

Completed the authorized combined scope: numeric brief lookup and explicit missing-reference errors, ordinary Markdown ad hoc requests, active-state preservation, canonical managed review enforcement, and project-store migration. Embedded and global installations were successfully synchronized after the final production and prompt changes.

#### Canonical And Brief Alignment

The explicit ad hoc objective is changes/current/brief-lookup-objective.txt. Current is empty; no historical brief is active. Applicable CLI/storage behavior and rendered configuration/implementation prompts agree with the objective. The user-selected migration preserves the original store and content-based brief-review evidence while excluding old implementation freshness.

#### Tests And Verification

The complete final suite passed: 671 passed, one skipped, 54 warnings in 135.89 seconds, exit 0. Evidence: changes/current/markdown-request-full-tests.log and markdown-request-full-tests.exit, collected from exec session 84680. The 30 focused scenarios and Ruff also passed. Workbook and artifact validation pass, git diff --check passes, and agent current returns {}. This completed result is recorded before the configured independent implementation review. No production or test files changed after this full suite.

#### Surprises And Struggles

None in final verification. An optional operator-only help invocation was refused by the expected policy boundary; no workaround was attempted. Required CLI behavior and rendered-help tests ran through disposable test projects in the complete suite.

#### Workflow Learnings

A final suite after user-authorized scope expansion verifies both new Markdown semantics and the earlier lookup fix together. Owner launch tests use fake providers and disposable projects; the user's real checkout was inspected read-only.

#### Follow-Ups

Run the configured independent implementation review against the explicit objective. Resolve any actionable findings and repeat verification/review as required; mark a clean gate only after ready.

### 2026-10-10 - review: Combined lookup and Markdown iteration 1

<!-- agent-flow:structured-entry -->

#### Review

Configured independent review completed with exit 0, readiness needs work. Transcript: brief-lookup-review.log; reviewer 01a124ab-362a-7831-b002-cd8bac6fce1a.

#### Findings

P2: numeric lookup chooses a sole durable candidate before considering a different matching active snapshot, so it misses ambiguity when the active canonical source is absent. Blocking test gap: current-only sequence lookup covers embedded mode only; add stealth coverage and active/durable collision scenarios. These are in scope for the explicit active-candidate and ambiguity requirements and require faithful regression reproduction before fixing.

#### Scope Notes

Reviewer accepted the ad hoc context and all four canonical documents; queued help brief 0024 remains unrelated. Workbook/artifact validation passed. Reviewer inspected final 671/1skip and focused 30-pass evidence. Migration destination hashes match the manifest; original-store retention was outside reviewer filesystem access, while owner checksum verification and retained source were recorded earlier. Prior implementation gate remains stale and untouched until a ready result.

### 2026-10-10 - review-resolution: Active snapshot sequence ambiguity

<!-- agent-flow:structured-entry -->

#### Dispositions

Accepted P2 and the blocking test gap. Freshly read brief-lookup-objective.txt; both active-candidate ambiguity and stealth coverage are explicitly in scope. Reproduced all eight collision scenarios before the fix: implement and validation against a queued or archived conflicting candidate, in embedded and stealth modes. Each failed the expected ambiguity assertion; the two current-only lookup cases passed. Evidence: active-collision-pre-fix.log, exit 1 (8 failed, 2 passed).

#### Changes

Sequence lookup now considers queued, archived and active candidates before choosing a match, with the active snapshot and a stored copy of its same ID treated as one candidate. Distinct active/stored IDs produce an explicit ambiguity error before launch. Non-numeric resolution remains unchanged. Canonical guidance now describes active-candidate uniqueness and retained stealth revision checks. Expanded current-only coverage to real activated snapshots in both modes; embedded reuses its active snapshot, and stealth still blocks implementation when its canonical source is absent. Collision tests assert current-file bytes and provider log remain unchanged.

#### Verification

Ruff passes. The first post-fix focused run exposed four assertion setup errors: tests captured stealth computed brief_changed before intentionally deleting the canonical source. All ambiguity assertions passed; capture the state after constructing the missing-source fixture so the preservation assertion measures the command rather than the fixture. Corrected that test setup. Expanded focused verification and a new full suite follow before the next independent review. Embedded and global tools have been synchronized with the production fix. No Git mutation or actual Google services source change occurred.

All 39 expanded focused scenarios now pass in 38.24 seconds (active-collision-focused.log, exit 0). This includes both modes' current-only lookup, embedded snapshot reuse, retained stealth missing-canonical revision failure, all eight active/queued-or-archived ambiguity cases, provider/current-byte preservation, numeric activation, Markdown requests and managed-gate enforcement. The installed CLI still validates 0001 in the actual migrated Google services project with no errors or warnings and current remains empty. A complete suite is running in active-collision-full-tests.log with exit recorded separately; its completed result will be recorded before review iteration 2.

Final full verification after the review fix and all strengthened assertions passed: 680 passed, one skipped, 54 warnings in 143.50 seconds, exit 0. Evidence: changes/current/active-collision-full-tests.log and active-collision-full-tests.exit, collected from exec session 3782. Current remains empty; workbook and artifact validation and git diff --check pass. This completed result is recorded before independent implementation review iteration 2. Production and test files are unchanged after this suite; embedded and global tools already contain the final production fix.

### 2026-10-10 - review: Combined lookup and Markdown iteration 2

<!-- agent-flow:structured-entry -->

#### Review

Reviewer 01a124b5-8563-7be2-9be5-d7730b0f3d79; exit 0; readiness needs work. Transcript: brief-lookup-review-2.log.

#### Findings

P2: unresolved numbered path forms such as ./0001-missing.md and changes/briefs/0001-missing.md still fall through to ad hoc objectives because numbered-reference classification matches only the whole argument. Blocking test gap: missing-reference tests cover bare IDs/sequences but not path forms. Accept as part of explicit missing-numbered-reference behavior; reproduce faithfully before fixing. Active-snapshot findings from iteration 1 were not repeated and are resolved.

#### Scope Notes

Current is empty and explicit ad hoc objective remains the contract; historical help brief 0024 is unrelated. Reviewer read all four canonical documents and accepted workbook/artifact validation and recorded final 680/1skip evidence. Reviewer additionally confirmed original and migrated project stores contain the same three files with manifest hashes, and the source backup remains present. No gate was changed by the reviewer.

### 2026-10-10 - review-resolution: Missing numbered paths

<!-- agent-flow:structured-entry -->

#### Dispositions

Accepted the P2 and blocking coverage gap after rereading the explicit objective. Faithful pre-fix CLI tests reproduced ten missing-path failures: embedded manual/automatic launches with ./ paths, nested relative paths and absolute paths; wrong-home discovery with path forms; and registered stealth projects with relative and external absolute numbered paths. Evidence: numbered-path-pre-fix.log (8 failed, 7 existing cases passed) and numbered-path-stealth-pre-fix.log (2 failed), both exit 1. They incorrectly launched fake providers instead of rejecting the missing reference.

#### Changes

Numbered-reference classification now checks the path's filename before optional .md removal, preserving bare-ID behavior while handling relative and absolute path forms. Existing files are still resolved before this missing-reference check, so an existing ordinary numbered Markdown file remains a valid ad hoc request. Expanded missing-reference subprocess tests and ordinary Markdown filename coverage in both storage modes. Clarified numbered-path behavior in canonical CLI/storage guidance. Embedded and global installations were synchronized.

#### Verification

Ruff passes. Focused path failure and existing numbered Markdown-request cases are running, followed by a complete suite before independent review iteration 3. No Git mutation or user source-checkout edits occurred. All prior active-snapshot and Markdown acceptance behavior remains in the combined full-suite scope.

All 25 focused missing-reference and ordinary Markdown-file cases passed in 14.24 seconds, exit 0 (numbered-path-focused.log). Workbook/artifact validation and git diff --check also pass. The final complete suite is running in numbered-path-full-tests.log with its exit recorded separately; record the completed result before independent review iteration 3.

The process-86549 wake arrived after the execution environment changed. Exec session 84764 is unavailable; no matching test process remains, numbered-path-full-tests.log stops mid-suite, and numbered-path-full-tests.exit was never written. Treat this run as interrupted, not passing. Re-run the complete final suite to numbered-path-final-tests.log/.exit before review iteration 3. Current remains empty; workbook/artifact validation and git diff --check still pass.

### 2026-11-05T09:14:27+01:00 - plan: Implement repository-wide monorepo workflow

Implement 0028 in coordinated layers: typed inline components and scoped authorities; shared/component brief and prompt context; alignment inventories and checklist coverage; version-2 repository-wide testing assessment with shared references; disposable CLI scenarios in embedded and stealth modes. Preserve single-project behavior, provider policy, storage boundaries, and version-1 testing reports. Record every brief scenario and required verification result before independent implementation review.


### 2026-11-05T09:40:49+01:00 - implementation: Component context and composite reports implemented; verification in progress

<!-- agent-flow:structured-entry -->

Implemented typed inline components, source-root validation, combined default surfaces, scoped document/checklist inventories, shared/component brief rendering and ID validation, inspection output, scoped alignment checklist coverage, and version-2 repository testing assessments through the existing provider/repair runner. Added disposable embedded/stealth CLI scenarios and provider event fixtures. Initial lifecycle failures were fixture errors: a generated brief retained empty structured API/persistence surfaces. Reproduced the validation errors and corrected the fixture to select its actual public surface. Required formatting, lint and mypy checks pass; the full 872-scenario suite is running. Remaining validation includes full-suite outcomes, supported-standard/missing-authority edge coverage, rendered prompt evidence, and independent implementation review. This is an interim entry, not completion.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-11-05T10:25:49+01:00 - implementation: Scenario coverage and prompt verification for 0028

<!-- agent-flow:structured-entry -->

Behavioral Test Scenario coverage, in brief order:
1. Root and nested discovery/paths/state: test_monorepo_should_share_discovery_paths_and_state_when_invoked_from_packages, both storage modes.
2. Scoped owner/reviewer/config/alignment context and package profiles: test_monorepo_should_render_scoped_authorities_and_flavor_guidance plus 16 inspected installed-CLI snapshots in changes/current/artifacts/monorepo-prompts/.
3. One cross-package brief/snapshot/workbook and idempotent activation: test_monorepo_should_keep_one_brief_lifecycle_and_validate_component_references, both modes.
4. Shared and local brief structure, unknown IDs and shared-only briefs: lifecycle test plus disposable shared-maintenance checks in monorepo-impact-scenarios.txt.
5. Affected-component-only sections, unchanged impact notes and conflict guidance: executed generic render path plus owner inspection of embedded/stealth clarify and review-brief snapshots; fakes do not claim to simulate model reasoning.
6. Single-component impact and unassigned shared files: installed-CLI SDK-only and protocol-edit checks in monorepo-impact-scenarios.txt, both modes; the shared edit stales the repository gate.
7. Repeated local document IDs and scoped checklist coverage: scoped-authority rendering and component-only alignment tests using actual native provider-event fakes.
8. Shared/package/both/neither documentation layers: parametrized optional-layer scenarios in both modes; missing-canonical inventory, invalid references and component-only alignment cases.
9. Component-qualified diagnostics and source boundaries: invalid component and unusable authority scenarios, including missing directories, unsupported flavors, invalid headings and escaping symlinks.
10. Existing initialized root flavor and explicit preferences: all component fixtures begin as initialized single projects; surface-preference and config-validation scenarios preserve their root flavor and explicit lists.
11. Ordered union of defaults versus explicit lists: test_monorepo_should_combine_defaults_but_preserve_explicit_surface_preferences; existing no-component cases retained.
12. Stealth source/storage boundaries: both-mode discovery, rendering and lifecycle cases; source snapshots remain unchanged by inspection/review; extra SDK/shared checks create no stealth source workflow directories.
13. Repository-wide testing entry points, prompt and flag rejection: all three command aliases in both modes, nested invocation, explicit flavor rejection before provider launch and no legacy root-standard fallback.
14. Composite assessments and readiness precedence: human/JSON scope preservation, shared findings printed once, missing standards, shared-only coverage, invalid inventories and read-only snapshot cases.
15. Version-2 schema/provenance/failures: invalid report cases, supported Python library/backend standards with complete item accounting, provider exit status, absent guidance and authority-output aliases. Existing version-1 and report-repair scenarios remain in the suite.
16. Single attribution and shared references: shared-finding propagation, unknown/duplicate shared references, shared-only evidence, repeated local area labels, and manual unverified-reference validation in shared-unverified-coverage.txt.
17. Existing single-project behavior and prompt evidence: the existing suite is retained; new first-run flavors are tested separately; rendered snapshots were inspected without claiming empirical model-quality equivalence.
Confirmed first-run CLI defect: the old literal Click choices excluded new flavors. The focused regression failed before the choice list was changed to the shared flavor catalog. An additional report failure observed during filesystem interruptions did not reproduce: all 33 focused report/alignment cases passed. Required format/lint/mypy checks pass after the fix. Complete suite rerun pending in changes/current/0028-verification-2.log; independent implementation review is still required.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-11-05T10:30:57+01:00 - implementation: Required verification passed for independent review

<!-- agent-flow:structured-entry -->

Final required sequence after the CLI flavor fix: uv sync --python 3.12 was not required because dependency metadata and the Python floor were unchanged, per AGENTS.md. uv run --active ruff format --check agent_flow tests: passed (52 files). uv run --active ruff check agent_flow tests: passed. uv run --active mypy agent_flow: passed (32 source files). uv run --active pytest tests: passed, 892 passed and 3 skipped in 452.35 seconds; complete output is changes/current/0028-verification-2.log. The 33 focused composite-report/alignment cases also passed. Manual installed-CLI probes in disposable projects passed for SDK-only/shared-only briefs, shared protocol fingerprint staleness in both modes, and unverified shared coverage preventing false component satisfaction. Evidence is under changes/current/artifacts/. Sixteen rendered prompts were inspected; they establish context and workflow mechanics, without claiming equivalent empirical model quality. Tests use installed-entry-point subprocesses with controlled Git/provider boundaries; the in-process coverage summary does not measure all child-process execution. All 17 brief scenarios are accounted for in the preceding matrix. Implementation is ready for independent review, not yet complete.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-11-05T10:32:29+01:00 - implementation: Complete implementation and verification for 0028

<!-- agent-flow:structured-entry -->

#### What Changed
Added typed inline components and source-relative authority validation; component-specific flavor guidance; shared/component briefs and reference checks; component discovery/status/path output; scoped alignment documents and checklist coverage; repository-wide version-2 testing assessments with validated standard/source inventories and shared-area references. Updated setup prompts and canonical documentation. Existing single-project reports and workflow behavior remain on their original path.

#### Canonical And Brief Alignment
Implemented the agreed single root config, independently optional shared/package documentation layers, repository-wide lifecycle and gates, behavior-based test attribution, exact component fields/flavor IDs, and version-2 monorepo report contract. Root/provider policies, stealth source isolation, explicit surface preferences, read-only review controls and existing report repair behavior are preserved. All 17 Behavioral Test Scenarios are mapped to executed cases or the same executed render path in the preceding Scenario coverage and prompt verification for 0028 entry. No scope is deferred.

#### Tests And Verification
Dependency metadata and Python floor unchanged; uv sync --python 3.12 not required under the AGENTS.md exception. Required sequence passed: uv run --active ruff format --check agent_flow tests (52 files); uv run --active ruff check agent_flow tests; uv run --active mypy agent_flow (32 source files); uv run --active pytest tests (892 passed, 3 skipped, 452.35 seconds). Full log: changes/current/0028-verification-2.log. Focused composite report/alignment rerun: 33 passed. Sixteen installed-CLI prompt artifacts were rendered and inspected in disposable embedded/stealth projects. Additional installed-CLI SDK-only/shared-only, shared protocol staleness, and unverified shared-coverage probes passed; evidence lives in changes/current/artifacts/. These checks establish workflow mechanics and supplied context rather than empirical model reasoning quality. Independent implementation review is running against changes/current/CHANGE.md.

#### Surprises And Struggles
An initial lifecycle fixture incorrectly kept empty structured API/persistence surfaces; reproduced the mechanical validation errors and corrected its actual selected surface. A confirmed init regression excluded the new flavors from a literal Click choice list; the regression failed before the parser was changed to the shared catalog. A report failure seen during filesystem interruptions did not reproduce across the focused rerun or full passing suite. Repeated external-volume access interruptions delayed verification; no host runtime or Git-policy bypass was used. Native child-process coverage is not fully represented by the in-process coverage summary.

#### Workflow Learnings
Scoped authority identities must remain separate from filesystem ownership. Composite readiness must include referenced shared evidence and cannot silently reuse a legacy root flavor. Preserve the installed CLI and shared provider runner as the tested boundaries. Workbook implementation entries require populated structured sections, not only introductory prose.

#### Follow-Ups
None deferred from the brief.


### 2026-11-05T10:41:38+01:00 - review: Implementation review 1: source-scope clarification

<!-- agent-flow:structured-entry -->

Reviewer 01a1ab0c-7458-72a0-b3b9-ea481404cef9 returned needs work. Full transcript: changes/current/0028-implementation-review-1.log.

#### Review

Iteration 1, explicit target changes/current/CHANGE.md, reviewer 01a1ab0c-7458-72a0-b3b9-ea481404cef9, readiness needs work. Review used the canned implementation contract and configured independent provider.

#### Findings

F1: Shared assessment source inventory includes component documents and checklists. The implementation does permit that; whether package rules may apply to a shared cross-component test needs an explicit interpretation of the two documentation scopes. A product question is pending: recommend allowing package-specific sources only for shared areas explicitly referenced by that package, while rejecting unrelated package sources. Do not change this behavior until the user decides. A regression will cover the selected boundary.

F2: Workbook validation was reported failing against the earlier 10:30 entry. This is stale: after populating the latest structured implementation entry and removing duplicate empty scaffold sections, agent-flow agent workbook validate returns ok true with no errors or warnings. No production-code change is needed for this finding.

#### Scope Notes

Introduced-by-current-diff: all five configured canonical documents were available to the reviewer. Current brief and artifact validation pass. Full required checks already passed with 892 tests passed and 3 skipped. The independent gate remains unclean pending the source-scope decision, regression coverage, and a fresh review.


### 2026-11-05T10:56:19+01:00 - review-resolution: Review 1 source-scope resolution

<!-- agent-flow:structured-entry -->

User approved package-specific sources in shared results only when the package references that shared area. No JSON schema expansion is needed.

#### Dispositions

F1: Confirmed against the clarified contract. A new installed-CLI regression failed before the fix: a CLI-only document was accepted for shared wire flow despite the CLI having no shared-area reference. The user explicitly approved allowing relevant package sources and rejecting unrelated ones. Candidate source inventories do not promote local rules to global authority.

F2: Already resolved while review 1 was running. The earlier workbook observation was stale; current workbook and artifact validation both return ok true. No production behavior was changed for this finding.

#### Changes

Added a per-shared-area admissibility guard in agent_flow/monorepo_review.py. Root documents, root checklist and root instructions remain available globally. Component-only documents, checklists and instructions require an exact shared-area reference from a configured component. The canned monorepo testing prompt now distinguishes repository sources from the candidate union and states the link rule. docs/monorepos.md records the approved scope relationship. Added 12 both-mode positive/negative source-kind cases and a repository-authority inheritance case in tests/test_monorepo_review.py.

#### Verification

The new unrelated-package regression failed before the guard was added. The complete required sequence passed after the fix: uv run --active ruff format --check agent_flow tests (52 files); uv run --active ruff check agent_flow tests; uv run --active mypy agent_flow (32 source files); uv run --active pytest tests (905 passed, 3 skipped in 447.10 seconds). Dependency metadata and the Python floor remain unchanged, so uv sync --python 3.12 is exempt under AGENTS.md. Complete output is changes/current/0028-verification-3.log. Both testing-review prompt artifacts were refreshed and inspected with the clarified source rule. Workbook and artifact validation return ok true. A fresh independent implementation review is required; no scope or prior finding is deferred.


### 2026-11-05T11:20:07+01:00 - review: Implementation review 2: nested instruction discovery

<!-- agent-flow:structured-entry -->

Reviewer 01a1ab2a-969f-7ff1-8be7-7ca1efabbaa5 returned needs work. Transcript: changes/current/0028-implementation-review-2.log.

#### Review

Iteration 2, explicit active brief target, reviewer 01a1ab2a-969f-7ff1-8be7-7ca1efabbaa5. Readiness needs work. All five canonical documents and the completed workbook were reviewed; brief, workbook and artifact checks passed.

#### Findings

F1: Confirmed nested-instruction omission. The inventory included package roots and ancestors but omitted descendants such as cli/src/AGENTS.md, so report validation rejected an applicable nested rule. The new installed-CLI regression failed before the fix with an invalid rule source for document:cli/src/AGENTS.md. No product decision or scope expansion was needed.

#### Scope Notes

Introduced-by-current-diff. The approved shared-source linkage rule is retained. Discovery must preserve both package and directory scopes, including a root package at dot and separately declared nested packages.


### 2026-11-05T11:20:07+01:00 - review-resolution: Review 2 nested-instruction resolution

<!-- agent-flow:structured-entry -->

Nested instructions now enter their applicable component candidate inventories.

#### Dispositions

F1: Confirmed and fixed. The exact nested CLI instruction regression failed before the implementation change. Added both-mode positive cases for CLI, server and SDK descendants, plus negative cases preventing nested package instructions from entering the root component.

#### Changes

agent_flow/components.py now discovers nested instruction candidates under resolved component roots while stopping at other declared package roots and preserving inherited ancestor instructions. Discovery avoids generated dependency/metadata folders, does not follow directory symlinks, and rejects targets outside the checkout. Errors during traversal propagate rather than silently claiming complete coverage. The canned testing-review prompt and docs/monorepos.md explain directory applicability. Tests also cover external/generated sources and an internal package alias. No report schema or single-project behavior changed.

#### Verification

The pre-fix CLI regression rejected document:cli/src/AGENTS.md as an invalid source. The complete required sequence passed after the fix: uv run --active ruff format --check agent_flow tests (52 files); uv run --active ruff check agent_flow tests; uv run --active mypy agent_flow (32 source files); uv run --active pytest tests (915 passed, 3 skipped in 482.56 seconds). Dependency metadata and the Python floor remain unchanged, so uv sync --python 3.12 is exempt under AGENTS.md. Complete output is changes/current/0028-verification-4.log. Both installed-CLI testing-review prompt artifacts were refreshed and inspected, including the nested directory applicability rule. Brief, workbook and artifact validation pass. A fresh independent review is required; no brief scope is deferred.


### 2026-11-05T11:40:28+01:00 - review: Implementation review 3: component UI contract placement

<!-- agent-flow:structured-entry -->

Reviewer 01a1ab40-a0d7-75e2-96d3-399a888aaaa7 returned needs work. Transcript: changes/current/0028-implementation-review-3.log.

#### Review

Iteration 3, target changes/current/CHANGE.md, readiness needs work. Brief, workbook and artifact validation passed. Full required checks passed with 915 tests passed and 3 skipped before this review.

#### Findings

F1: Confirmed prompt mismatch for initialized app repositories with components and UI enabled. The contact-surface partial still requested top-level Copy and Design And Layout sections based on the retained root flavor, while the agreed component-aware brief structure uses shared sections and affected-component details. A new installed-CLI regression failed before the fix for an initialized swift-app repository. The template and common required slots already match the approved monorepo structure; the stale prompt branch needs correction.

#### Scope Notes

Introduced-by-current-diff. The resolution follows the approved shared/component structure without adding app-only sections to every monorepo or changing single-project app briefs. Regression coverage includes initialized swift-app and web-app projects in both storage modes, plus an app component under a retained python-lib root, while preserving explicit surfaces.


### 2026-11-05T11:41:05+01:00 - review-resolution: Review 3 component UI guidance resolution

<!-- agent-flow:structured-entry -->

Component-aware UI guidance now uses the shared and component brief structure.

#### Dispositions

F1: Confirmed and fixed. The pre-fix installed-CLI regression failed for an initialized swift-app repository because the clarification prompt requested the single-app structure rather than component-local UI details. The common brief template and validation requirements already followed the approved structure, so they remain unchanged.

#### Changes

Updated the contact-surface partial to describe local copy, layout, flows, accessibility and failure states under affected components whenever components are configured, independently of the retained root flavor. Shared UI contracts remain shared and may reference local details. The old top-level Copy/Design And Layout instruction remains for single-project app briefs. docs/monorepos.md records this scope rule. Six installed-CLI cases cover both storage modes with initialized swift-app, web-app and python-lib roots; they preserve explicit surfaces, verify unchanged single-project app structure, and validate a component UI brief.

#### Verification

The complete required sequence passed after the fix: uv run --active ruff format --check agent_flow tests (52 files); uv run --active ruff check agent_flow tests; uv run --active mypy agent_flow (32 source files); uv run --active pytest tests (921 passed, 3 skipped in 478.25 seconds). Complete output is changes/current/0028-verification-5.log. No dependency metadata or Python floor changed, so uv sync is exempt under AGENTS.md. Four representative initialized-app clarification/review-brief prompts were rendered and inspected in disposable embedded/stealth projects, recorded under changes/current/artifacts/monorepo-prompts/. They use component-local UI details and preserve shared UI contracts. Brief, workbook and artifact validation pass. A fresh independent review is required; no brief scope is deferred.


### 2026-11-05T11:56:16+01:00 - review: Implementation review 4: ready

<!-- agent-flow:structured-entry -->

Independent reviewer 01a1ab53-ca7b-75c2-96ae-ccd2e11129cb returned ready. Transcript: changes/current/0028-implementation-review-4.log.

#### Review

Iteration 4, explicit target changes/current/CHANGE.md, reviewer 01a1ab53-ca7b-75c2-96ae-ccd2e11129cb, readiness ready. The configured independent read-only reviewer assessed the final workspace state after the component UI correction.

#### Findings

No findings. No test gaps. Prior source-scope, nested-instruction and component UI findings are resolved with pre-fix regressions and passing required checks.

#### Scope Notes

Introduced-by-current-diff: the reviewer read the explicit target, all five canonical documents, relevant source, templates, tests and saved prompt/scenario evidence. Brief, workbook and artifact validation passed. The reviewer checked recorded verification evidence (921 passed, 3 skipped) without rerunning the suite. No scope is deferred.

