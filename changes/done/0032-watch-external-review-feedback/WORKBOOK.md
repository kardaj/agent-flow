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
### 2026-11-11T11:20:27+01:00 - implementation: Agent watch and external feedback loop

<!-- agent-flow:structured-entry -->

Implemented `agent-flow agent watch` (new `agent_flow/watch.py`) with adapters `agent_flow/adapters/github.py` (`GhGitHubAdapter` over `gh api` with `--paginate --jq`), `agent_flow/adapters/clock.py` (`SystemClock`) and `agent_flow/adapters/codex_wake.py` (`codex queue --thread <id> --message <summary> --resume`), injected through `CliAdapters`. `SubprocessGitAdapter.upstream()` reads `branch.<b>.remote/merge` read-only. Previous reports are per-branch JSON under `changes/current/watch/` (embedded) or `<local_state>/watch/<checkout_id>/` (stealth). The implementation-workflow partial gains `External Feedback` after the Completion Rule, with mode-specific merge instructions. Docs: new docs/external-review.md; contact-surfaces, harness-integration (command list), storage-modes, testing (World includes GitHub through gh) and prompt-workflow-philosophy updated.

Behavioral Test Scenarios (tests/test_watch.py; waiting scenarios run in-process with the real gh adapter against a stateful fake `gh` process, a fake `git` process and an injected `FakeClock`; immediate outcomes and failures through the installed CLI):
- Fake gh/codex, new head, PR, mixed check conclusions, all comment kinds from human and bot, stdout only JSON: test_finished_checks_report_the_head_pull_request_every_check_and_every_comment_kind. Covered by an executed in-process test of the same code path instead of the installed CLI, because the two-minute settle window needs simulated time; the installed CLI path is exercised by the merge, Codex and failure tests.
- Second watch ignores reported head, since = first cursor, only later comments: test_a_reported_head_is_not_reported_again_and_the_next_head_carries_only_later_comments.
- Branch switch: test_branch_switch_follows_the_new_branch_and_its_own_previous_report.
- Late PR, late PR checks, no checks after two minutes: test_a_late_pull_request_restarts_the_settle_window_and_its_checks_are_waited_for, test_a_head_without_checks_reports_an_empty_list_two_minutes_after_head_and_pull_request.
- Check registering after another finished: test_a_check_registering_after_another_finished_is_waited_for.
- Comments without a push, batched: test_comments_without_a_push_are_batched_until_two_quiet_minutes.
- Second push while pending: test_a_second_push_while_checks_are_pending_reports_only_the_newest_head.
- Comment at the cursor delivered again: test_a_comment_collected_at_the_cursor_is_delivered_again_by_the_next_watch.
- Merge/close while pending and while waiting for comments: test_merge_or_close_while_checks_are_pending_is_reported_immediately, test_a_merge_after_a_clean_report_is_noticed_while_waiting_for_comments.
- Timeout records nothing (in-process clock, oversleeping): test_timeout_reports_and_records_nothing.
- Fork PR in parent, open preferred over closed: test_a_fork_pull_request_against_the_parent_is_found_and_preferred_over_a_closed_one.
- watch_failed for detached HEAD, several remotes without upstream, non-GitHub remote, several open PRs, failing gh, missing gh: test_watch_failures_exit_nonzero_with_watch_failed, test_a_missing_gh_fails_the_watch_but_not_other_commands.
- Codex queue with thread, no call without, failing or missing codex: test_installed_cli_reports_a_merge_and_queues_it_to_the_starting_codex_session, test_codex_is_not_called_without_a_codex_session, test_a_failed_codex_wake_up_is_reported_without_losing_the_summary, test_a_failed_watch_still_wakes_the_codex_session.
- Stealth leaves the checkout untouched: test_stealth_watch_keeps_its_state_outside_the_source_checkout.
- Rendered prompts in both modes, merge instructions, ad hoc wording: test_implement_prompt_adds_external_feedback_after_the_completion_rule, test_ad_hoc_implement_prompt_limits_the_close_instruction_to_managed_work.
- Remote URL parsing: test_github_remote_urls_name_the_repository, test_other_remotes_are_not_github.

#### What Changed

Added the `agent watch` command, the watch loop, the GitHub, clock and Codex wake-up adapters, the Git upstream read, the `External Feedback` prompt section, docs/external-review.md and doc updates. Tests: tests/test_watch.py; tests/fakes.py gains `FakeGitHub` (fake `gh` executable), `FakeCodex` and `FakeClock`, and the fake `git` answers `config --get`; conftest clears `CODEX_THREAD_ID`. tests/test_workflow.py now allows the user hand-off commands `finish` and `close` in rendered prompts.

#### Canonical And Brief Alignment

Matches the brief's public_api, packaging, observability and external_integrations surfaces. Decisions within the brief: a failed watch also wakes Codex with the error object, so a Codex agent learns about the failure it must report; the merge instruction is one conditional sentence ("After a merge of managed work ... After a merge of ad hoc work, only report the merge.") rather than an ad hoc-only render, keeping the existing invariant that an ad hoc `agent implement` prompt starts with `agent prompt implement`; the remote branch is the upstream merge branch, otherwise the local branch name; merged/closed reports also carry comments since the cursor because they record a new cursor. The prompt names the operator commands `finish` and `close` only as instructions for the user, as the brief requires.

#### Tests And Verification

Every Behavioral Test Scenario is mapped above. Local verification (AGENTS.md order, `uv sync` skipped because no dependency metadata changed, `--no-sync` because uv sync needs SSH to github.com that the sandbox blocks): `ruff format --check agent_flow tests` clean, `ruff check agent_flow tests` clean, `mypy agent_flow` clean, `pytest tests` 1233 passed, 3 skipped.

#### Surprises And Struggles

The first full run failed test_default_prompts_reference_only_existing_cli_commands because the merge step names `agent-flow finish`; fixed by allowing the two user hand-off commands. The six-hour timeout test took 60 s with one-minute polls; `FakeClock` gained oversleeping (like a suspended machine), which also proves the timeout is measured on the clock. A chained `agent review` command once ran inside the sandbox and Codex failed to start; standalone invocation works.

#### Workflow Learnings

- Missing docs: none.
- Missing tests: none beyond those added.
- Repeated ambiguity: none.
- Suggested project hook: none.
- Suggested prompt improvement: none.

#### Follow-Ups


None.

### 2026-11-11T11:29:27+01:00 - review: Implementation review iteration 1

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1ca1f-cb53-7853-b843-fdaf21358883: needs work.

#### Review

Independent Codex implementation review, iteration 1 (session 01a1ca1f-cb53-7853-b843-fdaf21358883), status needs work.

#### Findings

1. P2: the watch reads the remote head once, then fetches checks and comments before reporting; a push during that work can emit and save checks_finished for a superseded head.
2. P2: when the branch's configured upstream remote is missing and one other remote remains, the watch silently follows that other remote instead of failing.
Test gaps: no test for a push between reading the head and the report; no test for a missing upstream remote with one different remote.

#### Scope Notes

Both findings concern the current diff. Canonical docs reviewed; validators passed.


### 2026-11-11T11:46:33+01:00 - review-resolution: Implementation review iteration 1 resolution

<!-- agent-flow:structured-entry -->

Both findings valid; each reproduced with a failing test before fixing.

#### Dispositions

1. Superseded head: valid, fixed. Regression test test_a_push_while_the_report_is_collected_is_not_reported_as_the_superseded_head (the fake gh pushes H2 while answering the comments request) failed before the fix, reporting H1 at 00:02.
2. Missing upstream remote: valid, fixed. The new case in test_watch_failures_exit_nonzero_with_watch_failed failed before the fix: the installed CLI followed the other remote and kept waiting until the run was stopped.

#### Changes

- agent_flow/watch.py: after fetching the report's comments, read the remote branch head again and report checks_finished only when it is unchanged; otherwise keep polling and follow the newer head. Merged/closed reporting moved into `_closed()`. `read_target` fails when the configured upstream remote is not a configured remote instead of falling back to the only remote.
- tests/fakes.py: `FakeGitHub.push_during`. tests/test_watch.py: the two regression tests.
- docs/external-review.md: both behaviors documented.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1235 passed, 3 skipped. The race test now reports H2 at 00:05.

### 2026-11-11T11:52:47+01:00 - review: Implementation review iteration 2

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1ca37-acc5-7f31-a156-15c7f25e8773: needs work.

#### Review

Independent Codex implementation review, iteration 2 (session 01a1ca37-acc5-7f31-a156-15c7f25e8773), status needs work.

#### Findings

1. P2: checks are not re-read after comment collection, so a check registering in that window can be omitted from a saved checks_finished report and never reported.
2. P2: process-launch OSErrors other than FileNotFoundError escape the Codex wake-up and prevent printing the summary.
Test gaps: no test for a check registering during report collection; no test for a non-FileNotFoundError launch failure.

#### Scope Notes

Both findings concern the current diff. Canonical docs reviewed; validators passed.

### 2026-11-11T12:40:00+01:00 - review-resolution: Implementation review iteration 2 resolution

<!-- agent-flow:structured-entry -->

Both findings valid; each reproduced with a failing test before fixing.

#### Dispositions

1. Check omitted from a completed report: valid, fixed. test_a_check_registering_while_the_report_is_collected_is_waited_for (the fake gh registers a pending check while answering the comments request) failed before the fix, reporting only `fast`.
2. Codex launch OSError discarding the summary: valid, fixed. test_a_failed_codex_wake_up_is_reported_without_losing_the_summary[unlaunchable] (codex present but not executable) failed before the fix with `Error: [Errno 13] Permission denied: 'codex'` and no summary.

#### Changes

- agent_flow/watch.py: after the head recheck, re-read the checks and report checks_finished only when the set of checks is unchanged and all are finished; otherwise keep polling, so the late check starts a new settle window.
- agent_flow/adapters/codex_wake.py: any other OSError starting codex becomes `CodexWakeError("could not start codex: ...")`.
- tests/fakes.py: `FakeGitHub.check_run_during`, a generic one-shot hook in the fake gh, `reload()` so test-side mutations start from the state the fake gh may have changed, `FakeCodex.make_unlaunchable`. tests/test_watch.py: the two regression tests.
- docs/external-review.md: checks are read again before reporting.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1237 passed, 3 skipped.

### 2026-11-11T12:22:29+01:00 - review: Implementation review iteration 3

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1ca4d-0b8b-7280-81f7-ba148c695852: needs work.

#### Review

Independent Codex implementation review, iteration 3 (session 01a1ca4d-0b8b-7280-81f7-ba148c695852), status needs work.

#### Findings

1. P2: checks are read only from the pull request's repository; for a fork pull request found in the parent, checks running in the fork are never seen, so checks_finished can be reported while fork checks still run.
2. P2: the head is re-read before the final checks request, so a push during that request can still produce and save a report for the superseded head.
Test gaps: no pending fork-repository check beside a parent pull request; no push during the final checks request.

#### Scope Notes

Both findings concern the current diff. The 0031 archive transition is outside this target. Canonical docs reviewed; validators passed.

### 2026-11-11T12:34:12+01:00 - review-resolution: Implementation review iteration 3 resolution

<!-- agent-flow:structured-entry -->

Both findings valid; each reproduced with a failing test before fixing.

#### Dispositions

1. Fork checks missed: valid, fixed. test_checks_running_in_the_fork_are_waited_for_beside_those_of_the_parent (a pending check in the fork, the pull request in the parent) failed before the fix, reporting only upstream-ci.
2. Push during the final checks request: valid, fixed. test_a_push_while_the_final_checks_are_read_is_not_reported_as_the_superseded_head (the fake gh pushes H2 while answering the second check-runs request of the report poll) failed before the fix, reporting H1 at 00:02.

#### Changes

- agent_flow/watch.py: checks are read from the remote's repository and, when different, the pull request's repository, with keys namespaced by repository. Before reporting, the checks are re-read first and the head last, so no GitHub request follows the head check.
- tests/fakes.py: the fake gh hook takes a skip count (push_during(..., skip=n)). tests/test_watch.py: the two regression tests.
- docs/external-review.md: both behaviors documented.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1239 passed, 3 skipped.

### 2026-11-11T12:47:02+01:00 - review: Implementation review iteration 4

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1ca63-1f01-79a0-8fe8-bb79a343a994: needs work.

#### Review

Independent Codex implementation review, iteration 4 (session 01a1ca63-1f01-79a0-8fe8-bb79a343a994), status needs work.

#### Findings

1. P2: the check-runs request uses GitHub's default filter=latest, which omits earlier runs of a rerun check; the reviewer asks for filter=all.
2. P2: merged and closed summaries carry comments and advance the cursor, but the prompt only directs triage for checks_finished and comments summaries, so such comments are never recorded.
3. P2: the new Git upstream reader is covered only through the fake git, not real Git in a throwaway repository as docs/testing.md prefers.
Test gaps: reruns; a comment carried by a terminal summary; upstream selection against real Git.

#### Scope Notes

All three concern the current diff. The 0031 archive transition is outside this target. The reviewer could not rerun pytest in its read-only sandbox.

### 2026-11-11T12:59:31+01:00 - review-resolution: Implementation review iteration 4 resolution

<!-- agent-flow:structured-entry -->

One finding declined with rationale, two fixed.

#### Dispositions

1. Reruns and filter=all: declined. A rerun supersedes the earlier run of the same check; with filter=all a failed run followed by a successful rerun would report both, and a finished old run beside a pending rerun is redundant because the latest run already holds the wait. This matches the commit status endpoint, which also returns the latest state per context. The request now names filter=latest explicitly and docs/external-review.md states that each check counts by its latest run.
2. Terminal summaries carrying comments: valid, fixed in the prompt. The watch already carried such comments (test_a_comment_arriving_just_before_a_merge_is_carried_by_the_merge_summary passed before any change), but the prompt did not ask to record them; the extended prompt assertion in test_implement_prompt_adds_external_feedback_after_the_completion_rule failed before the fix.
3. Upstream reader without real-Git coverage: valid, covered. tests/test_git_upstream.py runs SubprocessGitAdapter.upstream against real Git in a throwaway repository: complete upstream, missing remote or merge, unreadable configuration. They passed without code changes, confirming the fake git's config --get model.

#### Changes

- agent_flow/assets/templates/partials/implementation-workflow.md.j2: step 4 records the comments of a merged or closed summary before ending.
- agent_flow/adapters/github.py: check-runs request names filter=latest.
- docs/external-review.md: latest-run rule, terminal summaries carry comments, the prompt records them.
- tests/test_watch.py, tests/test_git_upstream.py: the tests above.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1245 passed, 3 skipped.

### 2026-11-11T13:09:53+01:00 - review: Implementation review iteration 5

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1ca7a-4fb8-7c31-86ab-8d28519f570b: needs work.

#### Review

Independent Codex implementation review, iteration 5 (session 01a1ca7a-4fb8-7c31-86ab-8d28519f570b), status needs work.

#### Findings

1. P2: the brief asks for one result per check run, while the adapter reads only the latest run of each check (filter=latest); the docs and the review-4 resolution accept latest-only, but the brief does not. Align the implementation or record the contract decision in the brief.
Test gap: no scenario with several runs of one check.

#### Scope Notes

None. Canonical docs reviewed; validators passed.

### 2026-11-11T13:30:03+01:00 - review-resolution: Implementation review iteration 5 resolution

<!-- agent-flow:structured-entry -->

Contract decision taken by the user, recorded in the brief, and a rerun bug fixed.

#### Dispositions

1. Latest run versus every run: the user chose latest run only. The brief's checks field now states that each check counts by its latest run, a rerun replacing the earlier run and being waited for, as a status context counts by its latest state. The new rerun test exposed a real defect: the final recheck compared against every check key ever seen, so once a rerun replaced a run the sets never matched and the watch ran until timeout. test_a_rerun_replaces_the_earlier_run_of_its_check_and_is_waited_for failed before the fix (empty checks after timing out) and passes after.

#### Changes

- changes/current/CHANGE.md: the checks field states the latest-run rule.
- agent_flow/watch.py: the final recheck compares against the key set of the same poll, not every key seen; seen keys still drive the two-minute quiet window.
- tests/fakes.py: the fake gh models the check-runs filter (latest by default, all on request). tests/test_watch.py: the rerun test.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; brief validates; pytest tests 1246 passed, 3 skipped.

### 2026-11-11T13:41:27+01:00 - review: Implementation review iteration 6

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1ca96-5764-7e91-a19b-c07b6e107245: needs work.

#### Review

Independent Codex implementation review, iteration 6 (session 01a1ca96-5764-7e91-a19b-c07b6e107245), status needs work.

#### Findings

1. P2: the non-GitHub remote error includes the raw remote URL, so credentials embedded in it reach stdout and the Codex session message, contrary to the credential-discard rule in docs/storage-modes.md.
Test gaps: no test for a branch never pushed that appears later; no test that remote credentials are redacted.

#### Scope Notes

The 0031 archive transition is outside the target. Canonical docs reviewed; validators passed.

### 2026-11-11T13:52:39+01:00 - review-resolution: Implementation review iteration 6 resolution

<!-- agent-flow:structured-entry -->

Finding valid and fixed; both test gaps covered.

#### Dispositions

1. Credentials in the non-GitHub remote error: valid, fixed. test_a_non_github_remote_error_does_not_reveal_remote_credentials (an HTTPS remote with userinfo, run through the installed CLI with a Codex session) failed before the fix, printing the token.
Test gap, never-pushed branch: covered by test_a_branch_never_pushed_is_waited_for_until_it_appears, which passed without code changes.

#### Changes

- agent_flow/watch.py: the error names the remote by normalize_remote (host and path, credentials discarded), or by name alone when the URL cannot be normalized.
- docs/external-review.md: remotes are never named with credentials.
- tests/test_watch.py: the two tests.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1248 passed, 3 skipped.

### 2026-11-11T14:00:09+01:00 - review: Implementation review iteration 7

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1caaa-fc8f-7d51-ab48-0f3d7bfc8d3d: needs work.

#### Review

Independent Codex implementation review, iteration 7 (session 01a1caaa-fc8f-7d51-ab48-0f3d7bfc8d3d), status needs work.

#### Findings

1. P2 (blocking test gap): the branch-switch test never saves a previous report, so resuming a branch from its own saved report is not covered.

#### Scope Notes

The 0031 archive transition is outside the target. Validators passed.

### 2026-11-11T14:11:13+01:00 - review-resolution: Implementation review iteration 7 resolution

<!-- agent-flow:structured-entry -->

Test gap valid and covered; no code change needed.

#### Dispositions

1. Branch-specific previous report not covered: valid, covered. test_switching_back_to_a_reported_branch_resumes_from_its_own_previous_report reports branch other, watches feature with checks pending, then switches back to other: the watch does not re-report other's saved head and reports a comments summary with since equal to other's saved cursor. It passed without code changes.

#### Changes

- tests/test_watch.py: the test above.

#### Verification

ruff format --check, ruff check, mypy agent_flow clean; pytest tests 1249 passed, 3 skipped.

### 2026-11-11T14:20:31+01:00 - review: Implementation review iteration 8

<!-- agent-flow:structured-entry -->

Codex implementation reviewer session 01a1cabb-e6fa-7cc1-92ec-c42e0fe92da2: ready.

#### Review

Independent Codex implementation review, iteration 8 (session 01a1cabb-e6fa-7cc1-92ec-c42e0fe92da2), status ready.

#### Findings

None. No test gaps.

#### Scope Notes

Canonical docs reviewed; validators passed.
