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
### 2026-12-20T11:23:02+01:00 - verification: 0052 initial inventory and handoffs

At 8a23e5c, 38 test modules contain 908 test functions and 2059 collected cases. The AST import audit found ten modules importing harness code from test modules. Migrate shared workspace, catalog and catch-up support, stealth and monorepo builders, review reports and design fixtures together with their callers. Git and hosting audit covers git_upstream, gate_submodules, github_adapter, watch, agent_finish, pr_review and workspaces. Keep direct transport checks distinct from shared scenario setup. Provider use spans reviews, brief_review, plans, behaviors, implementation_launch, architecture_review, testing_review, design_review, design_review_lenses, component_design_review, alignment_roles, task_policy, model_defaults and monorepo_review. Retain the opt-in provider_cli_contract and isolated packaging checks in release_artifact and installed_only. Inspect workflow, configuration, migration_readiness, overlays, monorepo, stealth, catalog_config, gate_records, gate_scanner, per_brief_review_records, prompt_contracts, harness, doc_refs and catch_up for expensive repetitions and isolation. Use two sequential four-worker loadscope baselines with coverage, verbose worker assignment and all phase durations, with no cache reset. Preserve failed samples. No production behavior change authorized. The configured documentation reviewer and implementation reviewer must independently assess the same verified revision via agent-flow agent review implementation before joint sign-off. After publication the publishing agent must inspect CI and triage feedback for that head before guarded completion. The operator owns the merge.


### 2026-12-20T12:32:41+01:00 - verification: Baseline, scenario selection and sensitivity

At 8a23e5c, Darwin, Python 3.12.13, pytest 8.4.2, cov 7.1.0, xdist 3.9.0, no cache reset, repository coverage configuration, two consecutive PYTEST_XDIST_AUTO_NUM_WORKERS=4 uv run --active pytest tests --dist=loadscope --durations=0 -vv runs passed 2056 with 3 skips and 33 warnings each. Wall times 1434.76 and 1733.50 seconds, median 1584.13. One-minute host load rose from 3.01 to 20.85 then ended at 19.81. Rounded workspace phase totals in seconds were 113.71/1307.78/6.91 and 135.87/1580.52/8.04 for setup/call/teardown. The workspace worker finished last both times, other workers finished at 95–97% and 95–96% of cases. Catch-up totaled 415 and 622 seconds. Host load makes a single timing unreliable.

Alternating disposable three-origin preparations on the same host in seconds, old 1.122, 1.016, 1.002, 1.099, 1.060, 1.096 vs private copies 0.945 (first use), 0.373, 0.386, 0.280, 0.357, 0.373. Medians 1.078 and 0.373. Only the initial main/develop bare templates are reused per worker. Each test gets private copies and private working clones.

Checklist inspection in docs/testing.md flags repeating every malformed shape through both stores. All eleven shapes have direct rejection reasons in test_invalid_evidence_is_rejected_before_comparison. Six of 22 installed cases remain for schema, @head and type diagnostics including sync warnings, partial coverage and unchanged bytes in each store. Separate migration tests protect storage-specific digests. This saves at least 64 installed launches (init, paths, gate status and sync for 16 removed cases). Shared package scope retains linked and unrelated outcomes for document, instruction and checklist with both storage paths for checklist discovery (12 to 8, four fewer testing-review launches). Managed failed rerun enforcement retains both preflight failures plus negative verdict and aborted exit (11 to 4, seven fewer three-origin setups). test_workspace_failed_rerun_invalidates_approval independently covers the provider variants. The mixed workspace guide check must stay because direct stealth member validation and combined sign-off depend on distinct storage resolution. Help checks no longer build reviewed projects. Net 2059 - 27 + 11 direct + 2 hosting contracts + 2 journey/seed cases = 2047 collected.

Each mutation used a fresh temporary copy on PYTHONPATH with a passing serial control and no coverage for the focused experiment. Omitting pending invalidation in workflow made test_failed_workspace_rerun_blocks_finish_and_publication[receipt reset] see FRESH instead of REQUIRED. Dropping the shared area membership check in monorepo_review made test_testing_review_should_limit_shared_package_sources_to_referencing_components[False-embedded-document] accept unrelated guidance. Writing the original bytes in gate_records made test_atomic_replacement_preserves_permissions_and_rejects_concurrent_evidence read original instead of converted. Dropping the exit code check alone survived because the provider also reports an error. Ignoring both representations of provider failure while preserving log error handling in workspace_review made test_workspace_failed_rerun_invalidates_approval[exit] return success instead of failure. All four copies discarded. No production edits.


### 2026-12-20T12:53:55+01:00 - verification: First comparison excluded and fork ownership corrected

The first revised loadscope run at 1267.46 seconds failed with 2043 passes and three skips. Scheduling comparison stopped there. The watch fork fixture opened PR 3 in me/project but tried to close it in the parent. The earlier unscoped fake had masked this. The scoped fake rejected the missing parent PR. Corrected the caller to close me/project#3 and kept the assertion that open upstream PR 9 wins. That installed scenario passed in isolation. The analogous parent merge in agent_finish closes upstream/project#11. Neither correction changes product behavior. Treat this timing as failed and exclude it from successful medians.


### 2026-12-20T14:56:03+01:00 - implementation: Shared test fixtures and workflow coverage

<!-- agent-flow:structured-entry -->



#### What Changed

Extracted reusable workspace, monorepo and reviewer setup into tests/support_*.py. LocalProject uses disposable real Git for ordinary behavior, model, component and practice tests. Workspace and catch-up commands use private clones and local bare origins. Retained WorkflowWorkspace for synthetic checkout ownership, stealth bindings, gate inputs, overlays, watch and finish where histories, tracked paths and faults are controlled inputs. Shared hosted ref and PR creation code in publication_gh.py and fakes.py connects installed publication to watch and finish. Corrected repository ownership and explicit check retries after reproducing both fake discrepancies with failing adapter tests. Shared provider controls now cover events, missing IDs, unavailable tools, intentional stalls, release and interruption. Changed only pytest scheduling in pyproject.toml.

#### Canonical And Brief Alignment

The docs/testing.md Review Checklist now asks for an independent regression per costly case, realistic state continuity, reuse, isolation and measurement. The test selection and fault experiments are recorded above. Direct argument, record and prompt tests stay direct. Keep installed CLI storage, release artifact, real Git, locking and process checks because those effects are their contracts. Keep specialized GitHub pagination, review-thread payload and transport probes for exact external formats and failures. Keep provider CLI compatibility separate and opt-in. No production changes, new dependencies or changes to the standards shipped to other repositories.

#### Tests And Verification

All eight scenarios ran directly or through the following tests in the six successful coverage runs.

1. test_seed_copies_isolate_checkouts_indexes_and_remotes stages, commits and pushes in a sibling of an untouched checkout. test_divergence_uses_resolver_even_on_clean_merge and test_push_race_reconciles_competing_commit exercise divergent clones, rejected pushes, actual merge parents and remote refs.
2. test_lost_creation_reply_through_merged_delivery uses the same hosted history, counts one receive-pack and one PR after retry, records feedback and completes through the installed command. test_provider_merge_requires_reviewed_comment_dispositions separately recovers without watch evidence, catches an edited comment and requires new evidence before finish.
3. test_guarded_workspace_finish_requires_every_changed_member exercises duplicate PR 3 and partial delivery. test_identical_pr_numbers_and_branch_names_are_repository_local probes PR 42 in two repositories through GhGitHubAdapter.
4. test_independent_checks_with_the_same_name_both_count checks identities and totals before and after a targeted retry. Watch tests retain restricted details, superseded aggregate history and late check settling using controlled time.
5. test_interrupt_cancels_running_and_queued_workspace_reviews checks two live groups, descendants, queued work, invalidation and retry. test_workspace_timeout_reaps_stalled_provider_and_revokes_approval exercises the real deadline. test_workspace_failed_rerun_invalidates_approval keeps distinct malformed, launch, exit, missing-ID and other provider failures.
6. Gate migration interruption, atomic replacement, concurrent writer and busy record tests exercise preservation and retry. Status, discover, repeated stealth sync and checkout ownership tests protect read-only behavior, isolation and relevant changes. test_failed_workspace_rerun_blocks_finish_and_publication and test_failed_canonical_write_restores_active_execution_and_allows_retry cover enforcement and recovery.
7. test_workspace_review_validates_each_guide_and_allows_signoff passed for embedded and mixed members, including direct validation from the stealth API checkout, correct guide and base, absence of the repository-scope error, ready combined review and fresh gate.
8. The gate rejection, component selection and provider enforcement matrices retain the distinct cases detailed in the selection audit above.

#### Surprises And Struggles

Real Git exposed missing comparison commits and reliance on untracked documentation in synthetic setups. Created explicit files and baselines. The old cancellation wait included CLI teardown and the previous signal did not prove both groups still had outstanding work. Use child readiness with open pipes, inspect process groups after exit and bound cleanup independently from product deadlines. The historical timeout has no proven single cause.

#### Workflow Learnings

Use elapsed time and worker assignments alongside the number of cases. Reducing setup alone leaves an entire workspace module pinned to one worker under loadscope.

#### Follow-Ups

Local verification and independent implementation and documentation review must pass before publication. The publishing agent will check the published head and triage CI and comments before completion. Merge stays with the operator.


### 2026-12-20T14:57:07+01:00 - verification: Scheduling and isolation results

Working tree on 8a23e5c with the corrected fork fixture, before setting the winning default. Same host, interpreter, four workers, unchanged cache policy and coverage as baseline. PYTEST_XDIST_AUTO_NUM_WORKERS=4 uv run --active pytest tests --dist=MODE --durations=0 -vv. Chronological order loadscope, worksteal, load, load, worksteal, loadscope. Every run passed 2044 with 3 skips. Coverage stayed 64% with 4782 uncovered statements versus 4790 initially. One load sample reported 38 warnings, the other five reported 33.

Loadscope 1394.64 and 1442.75 seconds (median 1418.695), one-minute loads 2.77–17.40 and 6.50–5.24. Workspace setup/call 48.18/1333.67 and 80.62/1349.18 seconds. Worksteal 1334.29 and 991.00 (median 1162.645), loads 17.40–6.34 and 8.71–6.50. Load 1009.39 and 1055.93 (median 1032.66), loads 5.99–5.79 and 5.79–8.71, workspace setup/call 45.43/1212.60 and 60.33/1361.27. Load median was 35% below original and 27% below revised loadscope. Host load varied. Do not attribute all gains to fixtures or assume load always beats worksteal. Worksteal had the fastest single run but greater variability. Both load samples beat both original and revised loadscope runs. Summing reported phase durations by assigned worker gives approximate busiest-to-lightest gaps of 663/472 seconds originally, 604/406 revised loadscope, 6/9 worksteal and 4/4 load. All load workers still completed cases at 99–100%. Selected load for consistent balancing.

Two separate -n 0 --no-cov interruption and seed isolation runs passed both tests in 12.59 and 11.14 seconds. Interleaved -n 4 --dist=load --no-cov runs with the delivery journey, hosted contracts, checkout ownership and guide validation passed all eight in 17.84 and 18.10 seconds. No retries, surviving provider groups or shared state detected.


### 2026-12-20T15:14:07+01:00 - verification: 0052 local checks ci1

uv sync --python 3.12 passed. Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. =========== 2044 passed, 3 skipped, 33 warnings in 988.53s (0:16:28) =========== Full log in /private/tmp/0052-ci1.log.


### 2026-12-20T15:26:53+01:00 - review: Publication check visibility

<!-- agent-flow:structured-entry -->



#### Review

Round 1, reviewer 01a293cd-8d63-70f3-a681-6afac8516943, needs work. Documentation ready.

#### Findings

The publication journey wrote a check but merged before observing it. Terminal watch skips check details, so the existing assertions could pass with missing results.

#### Scope Notes

Documentation identified pre-existing reference issues outside the changed documents. Workbook validation passed locally. No product finding.


### 2026-12-20T15:27:29+01:00 - review-resolution: Observe checks before merge

<!-- agent-flow:structured-entry -->



#### Dispositions

Valid test gap. Keep installed publication, terminal watch and guarded completion. Exercise the pre-merge settle window with the real Click command and an injected clock.

#### Changes

tests/test_delivery_journey.py checks the same open PR and pushed head, successful aggregate and named result before feedback and merge. tests/fakes.py shares watch_with_clock with tests/test_agent_finish.py. No branch or PR recreation.

#### Verification

Focused journey passed. A disposable passing control took 10.87 seconds. Omitting checks.extend(details.checks) in the temporary watch implementation retained the aggregate but failed test_lost_creation_reply_through_merged_delivery at the new single check unpack. Copy discarded. Full verification follows.


### 2026-12-20T15:44:08+01:00 - verification: 0052 local checks ci2

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. =========== 2044 passed, 3 skipped, 33 warnings in 944.84s (0:15:44) =========== Full log in /private/tmp/0052-ci2.log.


### 2026-12-20T15:53:55+01:00 - review: Provider mutation precision

<!-- agent-flow:structured-entry -->



#### Review

Round 2, reviewer 01a293e9-04c0-7fa0-8109-580fb66696e1, needs work. Implementation ready.

#### Findings

The provider sensitivity example could imply removing the exit-code check alone was detected.

#### Scope Notes

Both reviewer reports covered the same revision. No remaining implementation findings.


### 2026-12-20T15:53:55+01:00 - review-resolution: Document both provider failure signals

<!-- agent-flow:structured-entry -->



#### Dispositions

Valid wording issue. The exit code and provider error independently signal failure.

#### Changes

Updated docs/testing.md to specify ignoring both the nonzero exit status and the corresponding error while retaining log error handling.

#### Verification

Compared the example to the disposable mutation and the surviving single-check variant recorded above. git diff --check passed. Ordered verification follows.


### 2026-12-20T16:09:40+01:00 - verification: 0052 local checks ci3

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. =========== 2044 passed, 3 skipped, 33 warnings in 921.44s (0:15:21) =========== Full log in /private/tmp/0052-ci3.log.


### 2026-12-20T16:19:02+01:00 - review: Workspace helper location

<!-- agent-flow:structured-entry -->



#### Review

Round 3, reviewer 01a29400-68fc-7fb1-895d-15933ba5403a, needs work. Implementation ready.

#### Findings

The older 0046 stealth validation plan identifies tests/test_workspaces.py as the place to find workspace helpers.

#### Scope Notes

0052 explicitly identifies that reference as the starting location, with no dependency on changing or closing 0046. The installed regression already landed in 2bdfe35 and remains in tests/test_workspaces.py. The older plan is outside the current change.


### 2026-12-20T16:19:02+01:00 - review-resolution: Identify the shared workspace module

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed the definition moved and the helpers remain imported at the stated use site. Address current navigation in the canonical testing guide without rewriting the other brief or changing its review state.

#### Changes

docs/testing.md now names both the installed scenario module and tests/support_workspaces.py, specifically workspace_with_guides for mixed and embedded setups.

#### Verification

Inspected the definition, import and both call sites. The previous full run passed both guide variants and git diff --check passed. Ordered verification follows.


### 2026-12-20T16:35:26+01:00 - verification: 0052 local checks ci4

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. =========== 2044 passed, 3 skipped, 33 warnings in 975.17s (0:16:15) =========== Full log in /private/tmp/0052-ci4.log.


### 2026-12-20T16:45:12+01:00 - review: Incoming reference after fixture migration

<!-- agent-flow:structured-entry -->



#### Review

Round 4, reviewer 01a29417-fe2d-7650-aa46-a32aa1c120ca, needs work. Implementation ready.

#### Findings

The canonical guide is accurate, but the queued workspace plan still points to the former location of the helpers.

#### Scope Notes

The guide alone did not repair the incoming reference. The migration made it inaccurate. The queued plan has no recorded brief gate. No change to its scope, status or delivery is needed.


### 2026-12-20T16:45:12+01:00 - review-resolution: Correct the helper reference at its source

<!-- agent-flow:structured-entry -->



#### Dispositions

Valid documentation correction associated with this move. Preserve the installed test location and distinguish it from the definition site.

#### Changes

Corrected only the setup sentence in changes/briefs/0046-fix-stealth-member-validation-in-workspace-reviews.md to name tests/support_workspaces.py as the helper source and tests/test_workspaces.py as the regression site.

#### Verification

Validated the exact queued file with agent-flow agent validate brief, with no errors or warnings. git diff --check passed. Ordered verification follows.


### 2026-12-20T17:01:53+01:00 - verification: 0052 local checks ci5

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. =========== 2044 passed, 3 skipped, 33 warnings in 955.75s (0:15:55) =========== Full log in /private/tmp/0052-ci5.log.


### 2026-12-20T17:12:44+01:00 - review: Align the 0052 setup note

<!-- agent-flow:structured-entry -->



#### Review

Round 5, reviewer 01a29430-3844-73d0-9177-94b7f2d0b430, needs work. Implementation ready.

#### Findings

The active and queued copies of 0052 describe the original wording of the 0046 setup note, which has since been corrected.

#### Scope Notes

Both locations are now known. The scenario and acceptance requirements are unchanged.


### 2026-12-20T17:12:44+01:00 - review-resolution: Name both workspace paths in 0052

<!-- agent-flow:structured-entry -->



#### Dispositions

Valid. Make the current location explicit in both copies and renew paired brief review.

#### Changes

Updated the workspace migration bullet in the queued 0052 brief and changes/current/CHANGE.md. The regression remains in tests/test_workspaces.py with helpers from tests/support_workspaces.py.

#### Verification

Both briefs validate and cmp confirmed identical contents. git diff --check passed. Paired review precedes implementation sign-off.


### 2026-12-20T17:17:12+01:00 - verification: Renewed 0052 brief review

General and feasibility reviewers both ready, combined ID c29c1b26c28443f6b933cf2e68516638. Recorded the brief gate and confirmed QUALITY_GATE_FRESH. The feasibility notes observed the completed helper migrations and checklist in the working tree. These were gaps at 8a23e5c, as the original import audit and current diff show. No duplicate migrations or additional checklist changes needed.


### 2026-12-20T17:32:56+01:00 - verification: 0052 local checks ci6

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. =========== 2044 passed, 3 skipped, 33 warnings in 920.51s (0:15:20) =========== Full log in /private/tmp/0052-ci6.log.


### 2026-12-20T17:45:19+01:00 - activity: commit-and-publish (83e458100fcf)

Started.

### 2026-12-20T17:45:26+01:00 - activity: commit-and-publish (83e458100fcf)

Committed fbc54cbc0d66e75f3f0e5259a262b313a6f975a0 on refactoring-tests: Improve test fidelity and streamline workflow coverage

### 2026-12-20T18:03:05+01:00 - activity: commit-and-publish (83e458100fcf)

kardaj/agent-flow refactoring-tests: Merged kardaj/agent-flow/main (af92085bf507a2508eb1f028e5e781068f806319) as 6089b4d873a747d512d2a81ee7c9724ef81991f6. Resolved both conflicts, preserving the shared fixtures, isolated Git seeds, publication journey and mixed-workspace regression alongside main's compliance checks and provider retry behavior. The incoming policy tests now use the shared workspace fixtures. Formatting, lint and type checks passed. The full suite initially reported 2,198 passed, 3 skipped and 10 failures caused by a shared path-type mismatch. After correcting that mismatch, all 17 targeted regression cases passed, including every initial failure. The full suite was not repeated after the correction. No Git writes or staging were performed.. Review required.

### 2026-12-20T18:03:05+01:00 - activity: commit-and-publish (83e458100fcf)

kardaj/agent-flow refactoring-tests: checked origin/refactoring-tests and kardaj/agent-flow/main.

### 2026-12-20T18:03:05+01:00 - activity: commit-and-publish (83e458100fcf)

kardaj/agent-flow: still local at 6089b4d873a747d512d2a81ee7c9724ef81991f6.

### 2026-12-20T18:03:05+01:00 - activity: commit-and-publish (83e458100fcf)

Review required. Check the updated code and call agent commit-and-publish again when ready. Run verification and independent implementation review against the active brief first.

### 2026-12-20T18:04:12+01:00 - verification: Reconciliation with main before publication

Round 6 (01a2944c-9fd9-7252-9f6e-ffeae255ed02) was ready and the implementation gate was fresh. Publication committed fbc54cb locally and incorporated af92085 from main as 6089b4d. No push or PR. The resolver reported a failed full run (2198 passes, 3 skipped, 10 failures from a shared path type mismatch), correction and 17 targeted passes. Do not mix this expanded suite with the matched 8a23e5c performance samples. Incoming policy coverage and provider retry support are retained. The new test_policies.py exercises actual policy enforcement at review, push, reconciliation and retry, so those installed interactions remain. Moved its remaining 16 imports from test_catch_up to shared support_workspaces helpers for transport, committing and review setup. The journey uses that transport setup too. No direct test module imports remain. Main has now archived 0046. Preserved that historical snapshot byte for byte against af92085, superseding the earlier one-line correction to the formerly queued plan. Current instructions in 0052 and docs/testing.md name both paths. No production diff against af92085. The brief gate remains fresh. Repeat verification and independent sign-off on the merged work before retrying publication.


### 2026-12-20T18:22:59+01:00 - verification: 0052 local checks ci7

uv sync --python 3.12 passed. Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. ========== 2208 passed, 3 skipped, 33 warnings in 1097.80s (0:18:17) =========== Full log in /private/tmp/0052-ci7.log.


### 2026-12-20T18:31:22+01:00 - review: Expanded suite measurements and archived links

<!-- agent-flow:structured-entry -->



#### Review

Round 7, reviewer 01a2947a-7896-7011-be79-aec106b7c3d5, needs work.

#### Findings

Repeat timings against the expanded main suite. Clarify the workspace helper location in archived 0046 and repair five broken relative links.

#### Scope Notes

The prior archive comparison was against af92085. The local merge HEAD 6089b4d already included the corrected sentence. The local origin/main ref still pointed to 8a23e5c, predating the archive move.


### 2026-12-20T19:53:27+01:00 - review-resolution: Verify final scope and fix archive navigation

<!-- agent-flow:structured-entry -->



#### Dispositions

Valid evidence and navigation gaps. The final resolution supersedes the earlier snapshot decision. Retain the accurate setup sentence in the local merge and correct links for the deeper directory. No change to historical requirements, status or verdicts.

#### Changes

Adjusted five relative prefixes in the archived 0046 CHANGE.md. Repeated the performance comparison in disposable exports of the updated base and final working tree.

#### Verification

Validated the archived brief and checked all five paths plus both headings. agent-flow agent validate docs --base af92085 showed zero introduced findings. Expanded measurements follow.


### 2026-12-20T19:53:48+01:00 - verification: Final matched timings against expanded main

Use these results for the final comparison. Fresh temporary exports of af92085 and 6089b4d plus the final working changes (including the shared policy helpers and archived link fix). Compared exported tests and pyproject.toml to the checkout. No production diff vs af92085. Same Darwin host, active .venv Python 3.12.13, pytest 8.4.2, cov 7.1.0, xdist 3.9.0. In each export with VIRTUAL_ENV set to the project environment and PYTHONPATH set to the export, verified agent_flow resolved there. UV_NO_SYNC=1 PYTEST_XDIST_AUTO_NUM_WORKERS=4 uv run --active pytest tests --durations=0 -vv using each revision's default scheduling and identical coverage flags. Fresh pytest cache in each tree on first use, retained for second use, shared dependency cache. Sequential base, final, final, base. Logs /private/tmp/0052-expanded-{base,final}-{1,2}.log.

Baseline loadscope 1186.70 and 1467.55 seconds (median 1327.125), one-minute host load 2.04 to 2.72 and 4.36 to 3.55. 2220 passed each. Revised load 1100.20 and 1127.99 seconds (median 1114.095), load 2.72 to 5.04 and 5.04 to 4.36. 2208 passed each. Same three skips (two opt-in provider cases and pinned scanner), 33 warnings, 14376 statements and 63% coverage in all four. Eight fewer uncovered statements (5344 to 5336). Both sides gained 164 cases from main, preserving the 12-case net reduction mapped above. No failed samples in this comparison. The earlier failed reconciliation run is recorded separately.

Median elapsed time decreased 213.03 seconds (16.1%). Both revised runs beat even the quicker baseline. The baseline spread cautions against projecting a fixed percentage. Workspace setup/call totals in seconds were 89.63/1086.15 and 110.81/1345.60 before, 43.96/1228.73 and 62.21/1294.91 after. Summed worker phase durations ranged from 1030.95 to 1181.47 and 1225.35 to 1463.57 before, 1085.65 to 1091.70 and 1120.03 to 1123.04 after. The consistent improvements are lower workspace setup cost and more even assignment. Call times vary with contention.


### 2026-12-20T20:13:34+01:00 - verification: 0052 local checks ci8

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. ========== 2208 passed, 3 skipped, 33 warnings in 1177.21s (0:19:37) =========== Full log in /private/tmp/0052-ci8.log.


### 2026-12-20T20:22:42+01:00 - review: Noisy timing guidance

<!-- agent-flow:structured-entry -->



#### Review

Round 8, reviewer 01a294df-b1d2-7950-b91b-93c52bcfc6f3, needs work. Implementation ready.

#### Findings

The measurement guidance omitted the response to inconclusive or conflicting timings.

#### Scope Notes

The recorded paired measurements already follow this rule. The gap concerns future use of the guide.


### 2026-12-20T20:22:43+01:00 - review-resolution: Require comparable measurements for speed claims

<!-- agent-flow:structured-entry -->



#### Dispositions

Valid documentation gap. Include the same standard applied in 0052.

#### Changes

docs/testing.md directs maintainers to report inconclusive results, investigate variation and repeat the workload under similar conditions before claiming a speedup.

#### Verification

Compared the updated paragraph with Accepted Assumptions / Risks and the timing acceptance criteria. No timing threshold or sample count imposed. git diff af92085 --check passed. Ordered verification follows.


### 2026-12-20T20:41:30+01:00 - verification: 0052 local checks ci9

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. ========== 2208 passed, 3 skipped, 33 warnings in 1116.60s (0:18:36) =========== Full log in /private/tmp/0052-ci9.log.


### 2026-12-20T20:49:57+01:00 - review: Incomplete independent reading

<!-- agent-flow:structured-entry -->



#### Review

Round 9, reviewer 01a294f9-5fb6-71c1-8c7f-6a3cf30ffa2c, blocked. Documentation ready.

#### Findings

No implementation defect or test gap identified. The reviewer did not complete the required reading.

#### Scope Notes

Incomplete coverage of contact-surfaces, behavior-workflow, design-review, external-review, harness-integration, storage-modes and workspaces, all present under docs/.


### 2026-12-20T20:49:57+01:00 - review-resolution: Renew full review with unchanged tested files

<!-- agent-flow:structured-entry -->



#### Dispositions

Review incomplete. A fresh independent assessment must cover the required documents before publication.

#### Changes

Recorded the blocker in the workbook. All seven files are readable, totaling 1073 lines. No change to tests, configuration or documentation.

#### Verification

The tested revision remains unchanged since ci9, with 2208 passed, 3 skipped and 33 warnings. Renew the joint assessment before recording the gate.


### 2026-12-20T21:06:18+01:00 - review: Clarification retry and dependent decisions

<!-- agent-flow:structured-entry -->



#### Review

Round 10, reviewer 01a29501-404a-7e61-88df-74d481783ff8, implementation ready, documentation needs work. Required canonical reading completed.

#### Findings

The audit did not account for the paired clarification retry after a material revision or the distinction between local sibling work and a dependent consumer decision.

#### Scope Notes

Cross-reference to 0050-luna-execution-feasibility-review-for-change-briefs, Behavioral Test Scenarios at lines 78 and 86. These are existing brief-review interactions. The separate 0050 policy rollout and any other 0050 prerequisites remain independent.


### 2026-12-20T21:08:13+01:00 - review-resolution: Clarification through fresh joint approval

<!-- agent-flow:structured-entry -->



#### Dispositions

Confirmed. Extend existing scenarios rather than duplicate costly setup. Provider judgment is controlled. The test can detect lost findings, invalid approval, skipped review roles and incorrect phase guidance. It cannot certify live model judgment.

#### Changes

tests/test_brief_review.py exercises one owner command per round, a reported feasibility finding, a simulated user-approved revision narrowing the wait to the consumer contract, both new sessions, combined sign-off and loss of freshness on reverting the brief. The ordinary local case needs no rollout. tests/prompt_checks.py and tests/test_workspaces.py check delivery guidance in existing owner, single, member and coordinator prompts. Inspected clarify steps 4–6 for CLI ownership and review-feasibility for local sibling verification and the live decision exception.

#### Verification

Three focused scenarios passed before placing the two plan variants under the named Rollout section. No new cases or removed obligations. Earlier matched timing samples precede this small extension to an existing case. Verify the final revision with the full suite.


### 2026-12-20T21:29:51+01:00 - verification: 0052 local checks ci10

Ruff format --check agent_flow tests, Ruff check agent_flow tests, mypy agent_flow and pytest tests passed with four workers and project coverage. ========== 2208 passed, 3 skipped, 33 warnings in 1281.38s (0:21:21) =========== Full log in /private/tmp/0052-ci10.log.


### 2026-12-20T21:46:28+01:00 - activity: commit-and-publish (99680583158d)

Started.

### 2026-12-20T21:47:11+01:00 - activity: commit-and-publish (99680583158d)

Committed 6d16942ed8c9da3cbee92792e2110e65f199ff76 on refactoring-tests: Refine review guidance and share workspace test helpers

### 2026-12-20T21:48:17+01:00 - activity: commit-and-publish (99680583158d)

kardaj/agent-flow/refactoring-tests: GitHub could not establish the PR destination. Completed local steps retained. Check the command diagnostic and retry.

### 2026-12-20T21:48:17+01:00 - activity: commit-and-publish (99680583158d)

/Users/hassene/Projects/kardaj/agent1/agent-flow refactoring-tests: catch-up failed; completed local steps retained.

### 2026-12-20T21:48:17+01:00 - activity: commit-and-publish (99680583158d)

Failed (RuntimeError); see command output.

### 2026-12-20T21:49:16+01:00 - activity: commit-and-publish (03138d1a6f36)

Started.

### 2026-12-20T21:49:44+01:00 - activity: commit-and-publish (03138d1a6f36)

kardaj/agent-flow refactoring-tests: checked origin/refactoring-tests and kardaj/agent-flow/main.

### 2026-12-20T21:49:48+01:00 - activity: commit-and-publish (03138d1a6f36)

Pushed 6d16942ed8c9da3cbee92792e2110e65f199ff76 to origin/refactoring-tests (kardaj/agent-flow).

### 2026-12-20T21:50:48+01:00 - activity: commit-and-publish (03138d1a6f36)

Warning: kardaj/agent-flow refactoring-tests remains published, but could not confirm the open PR on GitHub. Retry the same command with all original options, including --workspace and --target if supplied.

### 2026-12-20T21:51:44+01:00 - activity: commit-and-publish (0fc15f616bec)

Started.

### 2026-12-20T21:52:09+01:00 - activity: commit-and-publish (0fc15f616bec)

kardaj/agent-flow: 6d16942ed8c9da3cbee92792e2110e65f199ff76 is already published on origin/refactoring-tests.

### 2026-12-20T21:52:09+01:00 - activity: commit-and-publish (0fc15f616bec)

kardaj/agent-flow refactoring-tests: checked origin/refactoring-tests and kardaj/agent-flow/main.

### 2026-12-20T21:52:09+01:00 - activity: commit-and-publish (0fc15f616bec)

kardaj/agent-flow: up to date; nothing to publish.

### 2026-12-20T21:52:47+01:00 - activity: commit-and-publish (0fc15f616bec)

kardaj/agent-flow refactoring-tests: created PR #27 https://github.com/kardaj/agent-flow/pull/27

### 2026-12-20T21:53:18+01:00 - activity: watch (30124527152f)

Started.

### 2026-12-20T22:08:28+01:00 - activity: watch (30124527152f)

kardaj/agent-flow refactoring-tests: checks_finished, head 6d16942ed8c9da3cbee92792e2110e65f199ff76 PR #27.

### 2026-12-20T22:10:52+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->



#### Review

PR #27 on refactoring-tests, head 6d16942ed8c9da3cbee92792e2110e65f199ff76. Watch returned checks_finished with aggregate FAILURE, two failures and none pending. Both named checks available. No review comments or submitted reviews.

#### Findings

Test and lint job 156378502443 (run 50678502508) and Test and lint job 156377537242 (run 50678195363) each failed before runner start. Verified both job SHAs and both individual check annotations via gh. Each cites failed account payments or a spending limit. Neither job produced a test log or a failed code step. Both are infrastructure blockers for remote verification. No source fix indicated.

#### Scope Notes

The account owner needs to resolve Actions billing or spending limits before rerunning CI. Local checks passed. Remote test outcomes remain unknown. Continue watching the same PR for feedback and delivery.


### 2026-12-20T22:11:06+01:00 - activity: watch (b41a3eb2c61a)

Started.

### 2026-12-20T22:37:06+01:00 - activity: watch (b41a3eb2c61a)

Failed (WatchError); see command output.

### 2026-12-21T08:53:31+01:00 - review: External review 2

<!-- agent-flow:structured-entry -->



#### Review

GitHub confirmed https://github.com/kardaj/agent-flow/pull/27 merged refactoring-tests head 6d16942ed8c9da3cbee92792e2110e65f199ff76 into main at 2026-12-21T06:31:55Z as e3cf97d4521e857ff9b1a49a4c6db8171d6615c2. The local head matches the published head. No PR comments or reviews were returned. The second watch stopped on a GitHub CLI path error, so delivery was checked directly with gh.

#### Findings

The latest two Test and lint jobs both show FAILURE. Checked the annotations for rerun 156400217533 in run 50678502508 and rerun 156400299890 in run 50678195363 separately. Both report that account payment or spending limits prevented startup. Neither ran tests. Remote CI remains unverified. No code change follows from either infrastructure failure.

#### Scope Notes

The account owner controls Actions billing. Delivery is confirmed independently of CI. Initial guarded assessment requires renewed independent review and workbook sign-off for 0052. Repeat local verification before review and reassess eligibility.


### 2026-12-21T09:23:48+01:00 - verification: Post-merge verification delivery1

Published PR head 6d16942. Local uv sync --python 3.12, Ruff format check, Ruff lint, mypy agent_flow and pytest tests passed with four workers and project coverage. ========== 2208 passed, 3 skipped, 33 warnings in 1789.33s (0:29:49) =========== This verifies the delivered branch locally. Neither GitHub job ran.


### 2026-12-21T09:32:20+01:00 - review: Delivered revision timing evidence

<!-- agent-flow:structured-entry -->



#### Review

#### Findings

#### Scope Notes

