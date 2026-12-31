---
agent_flow_cli_version: "0.2.0"
---
# Workbook

## Current understanding

## Decisions

## Files and areas inspected

## Implementation log

## Verification

- `ruff format --check agent_flow tests`, `ruff check agent_flow tests`, `mypy agent_flow`: clean.
- `pytest tests` on the final workspace: 1363 passed, 3 skipped.

## Follow-ups

## Workflow learnings

- Missing docs:
- Missing tests:
- Repeated ambiguity:
- Suggested project hook:
- Suggested prompt improvement:
### 2026-11-13T08:57:19+01:00 - implementation: Watch the default branch without a pull request

<!-- agent-flow:structured-entry -->

#### What Changed

- `agent_flow/adapters/github.py`: `parent()` became `repository()`, returning a `Repository` with the fork parent and the GitHub default branch, both from the existing `repos/{repository}` read.
- `agent_flow/adapters/git.py`: `head()` (local `HEAD`, now shared by `workspace_head`) and `has_changes()` (`git --no-optional-locks status --porcelain -z --untracked-files=normal`, so ignored files never count and the read takes no index lock).
- `agent_flow/watch.py`: `_follow` reads the repository once per branch followed, prints `; default branch, no pull request needed` on the default branch, and, with no previous report, applies the first-head rule in `_baseline`, printing `Waiting for a push: local work is not in <head>` once and storing the rejected head as `_Tracking.baseline`. `_poll` compares new heads against the previous report's head, else the baseline. `_new_head` waits for a pull request only off the default branch, settles from the head (and the pull request when there is one), reads comments only with a pull request, and `_checks`/`_finish` accept a missing pull request. Git failures in the baseline become `watch_failed`.
- Implementation prompt External Feedback section: the watch waits for the push of local work; a `checks_finished` summary with `pull_request: null` and nothing actionable ends the loop; a fix is followed by a new watch that waits for its push; summaries with a PR keep the loop until merge or close.
- Docs: `docs/external-review.md` (default-branch outcome, new First head section, failures, stderr, workflow), `docs/contact-surfaces.md`, [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md), `docs/harness-integration.md`.

#### Canonical And Brief Alignment

- public_api: no new options, fields or schema version; default-branch `checks_finished` carries `pull_request: null` and records head and cursor as before. Feature branches still wait for a pull request.
- observability: the three stderr lines appear exactly as specified; pending-check lines are shared with pull request branches.
- external_integrations: the default branch comes from the same `gh api repos/{repository}` read used for the parent, so its failures already surface as `watch_failed` with the `gh` message.
- The default branch and the baseline are decided in `_follow`, so a renamed default branch keeps the value read at follow time and a switch re-applies the first-head rule.

#### Tests And Verification

- `tests/test_watch.py` scenarios: default branch without a PR reports settled checks with `pull_request: null`, no comments, the start and pending lines, then a second watch reports only a newer push with the first cursor; default branch with no checks reports an empty list at two minutes; late check plus a second push on the default branch reports only the newest head; a fork's default branch with a PR to its parent carries the PR and comments, then `merged`; a feature branch with finished checks and no PR waits for a PR until `timed_out`; a first watch with unstaged, staged or untracked changes, or a different local `HEAD`, prints the waiting line once, ignores a tree cleaned without a push, and reports the next push; a switch applies the rule to a branch without a previous report (the existing switch-back test covers a branch with one); failures reading the repository (rate limit on `repos/{repo}` only), `HEAD` and status exit with `watch_failed` through the installed CLI; the prompt phrases are checked in embedded and stealth modes.
- `tests/test_git_upstream.py`: real Git for `head()`, ignored files (`changes/current/`, `*.log`) leaving the tree clean, unstaged, staged and untracked changes making it dirty, and an unborn `HEAD` failing.
- Existing watch tests now push through `WatchWorld.push`, which models the user pushing local work (remote ref and local `HEAD`), so adoption is exercised by every existing first-watch test.
- Fakes: `FakeGitHub.repository(default_branch=...)`, per-endpoint `fail`, fake git `status` and per-command `fail`.
- CI steps: ruff format --check, ruff check, mypy agent_flow, full pytest.

#### Surprises And Struggles

- `timed_out` reports `previous.get("head")`, so the baseline had to be a separate tracking field rather than a seeded previous head, or a timeout would report a head that was never reported.
- The fake `gh` checked `fail` before parsing the path; it now parses first so a single endpoint can fail.

#### Workflow Learnings

- Making the world helper model "push local work" kept the existing tests meaningful under the new rule instead of sprinkling local-head setup through each test.

#### Follow-Ups

- None.

### 2026-11-13T09:04:23+01:00 - review: Implementation review 1

<!-- agent-flow:structured-entry -->

#### Review

Independent implementation review 1 (`agent-flow agent review implementation`), readiness `needs work`. Log: scratchpad `review-0035-1.log`.

#### Findings

1. Blocking: the workbook records no local verification results (format, lint, mypy, pytest).
2. Blocking: the new success paths (default branch without a pull request, first-head waiting and adoption) are only exercised in-process through `CliRunner`, not through the installed CLI.

#### Scope Notes

- No `<project-root>/changes/current/artifacts.json`; none is required.

### 2026-11-13T09:11:05+01:00 - review-resolution: Implementation review 1 resolution

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Accepted: the review ran while the full suite was still running; results are recorded in this entry.
2. Accepted: waiting outcomes need a simulated clock, which the installed CLI cannot take, so the new installed-CLI test ends the first poll with a GitHub failure on one endpoint. It shows the real wiring of the default-branch start line, adoption followed by a check read without a pull request, and the waiting-for-push line for a dirty tree.

#### Changes

- `tests/test_watch.py`: `test_installed_cli_applies_the_first_head_rule_on_the_default_branch`, two cases: an adopted clean head fails on its `check-runs` read after `Found new head`, and a tree with an untracked file prints `Waiting for a push: local work is not in <head>` before failing on the `pulls` read. Neither case prints `Waiting for a pull request`.

#### Verification

- `ruff format --check agent_flow tests`: 65 files already formatted.
- `ruff check agent_flow tests`: all checks passed.
- `mypy agent_flow`: no issues in 38 source files.
- `pytest tests`: 1358 passed, 3 skipped (12m39s), run before the new installed-CLI test.
- `pytest tests/test_watch.py tests/test_git_upstream.py` after it: 72 passed.

### 2026-11-13T09:30:42+01:00 - review: Implementation review 2

<!-- agent-flow:structured-entry -->

#### Review

Independent implementation review 2, readiness `needs work`. Log: scratchpad `review-0035-2.log`.

#### Findings

1. Blocking: the full suite ran before the final installed-CLI test was added.
2. Blocking: no installed-CLI test reaches a successful `checks_finished` with `pull_request: null` and checks the saved head and cursor.
3. Blocking: a default-branch pull request that is closed without a merge is not covered.

#### Scope Notes

- No `<project-root>/changes/current/artifacts.json`; none is required.


### 2026-11-13T09:30:42+01:00 - review-resolution: Implementation review 2 resolution

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Accepted: the full suite was rerun on the final workspace.
2. Partly accepted. Reaching `checks_finished` needs two settle minutes and 60-second polls, so through the installed CLI it would need real waiting or a production clock hook. `docs/testing.md` lists the clock as world state and accepts `CliRunner` with adapters injected through `CliAdapters`. The watch's clock is injected that way while `gh`, `git` and `codex` remain real subprocesses, the same split brief 0032 used. The installed CLI covers the default-branch wiring, adoption and the wait-for-push path up to the first poll. Accepted part: the in-process success test now reads the saved previous report directly.
3. Accepted: the fork default-branch test is parametrized over `merged` and `closed`.

#### Changes

- `tests/test_watch.py`: the default-branch success test asserts the saved report: schema 1, branch, head, cursor, `checks_finished` status and `reported_at`. The fork default-branch test now covers `merged` and `closed`.

#### Verification

- `ruff format --check agent_flow tests`: 65 files already formatted. `ruff check agent_flow tests`: all checks passed. `mypy agent_flow`: no issues in 38 source files.
- `pytest tests` on the final workspace: 1361 passed, 3 skipped (12m45s).

### 2026-11-13T09:50:01+01:00 - review: Implementation review 3

<!-- agent-flow:structured-entry -->

#### Review

Independent implementation review 3, readiness `needs work`. Log: scratchpad `review-0035-3.log`.

#### Findings

1. P2: `GhGitHubAdapter.repository` indexed `default_branch` without validation. A missing value raised `KeyError` outside `watch_failed`, and `null` became `"None"`, which silently classified the branch as non-default.
2. Blocking test gap: no successful PR-less `checks_finished` through the installed CLI (repeat of review 2 finding 2).
3. Blocking test gap: no test renames the default branch during a watch.

#### Scope Notes

- No `<project-root>/changes/current/artifacts.json`; none is required.


### 2026-11-13T09:50:01+01:00 - review-resolution: Implementation review 3 resolution

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Accepted: `repository()` now requires a non-empty string `default_branch` and otherwise raises `GitHubError` ("unexpected GitHub response for repos/<owner/name>: no default branch"), which the watch reports as `watch_failed`.
2. Rejected, as in the review 2 resolution: a successful outcome needs simulated time, and `docs/testing.md` treats the clock as world state injected through `CliAdapters`. Other systems stay real subprocesses, and the installed CLI covers default-branch wiring, adoption and the wait for a push. Meeting the stricter reading would need a production clock hook or minutes of real waiting per test. The user can reword the criterion if they want that reading.
3. Accepted: a rename test was added.

#### Changes

- `agent_flow/adapters/github.py`: validates `default_branch`.
- `tests/fakes.py`: `FakeGitHub.set_default_branch`.
- `tests/test_watch.py`: a `null` default branch exits with `watch_failed` through the installed CLI. A default branch renamed at minute 1 still reports `checks_finished` without a pull request at minute 3, and the repository is read exactly once.

#### Verification

- `ruff format --check agent_flow tests`: 65 files already formatted. `ruff check agent_flow tests`: all checks passed. `mypy agent_flow`: no issues in 38 source files.
- `pytest tests` on the final workspace: 1363 passed, 3 skipped (12m46s).

### 2026-11-13T09:59:39+01:00 - review: Implementation review 4

<!-- agent-flow:structured-entry -->

#### Review

Independent implementation review 4, readiness `needs work`. Log: scratchpad `review-0035-4.log`.

#### Findings

1. Blocking test gap: a successful PR-less `checks_finished` with its saved head and cursor, and a newer push after it, run only in-process, not through the installed CLI, against the brief's acceptance criterion.

#### Scope Notes

- Everything else is resolved; validators pass and the full suite passes.


### 2026-11-13T09:59:39+01:00 - review-resolution: Implementation review 4 resolution

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Resolved by a user decision (2026-11-13): the acceptance criterion was amended. Outcomes that need waiting are tested in-process with a simulated clock injected through `CliAdapters`, and immediate outcomes and failures run through the installed CLI, as in brief 0032 and `docs/testing.md`. The decision is recorded under Accepted Assumptions / Risks.

#### Changes

- [the active brief, now archived](CHANGE.md): the last acceptance criterion and the new accepted assumption. No code or test changes.

#### Verification

- `agent-flow agent validate brief changes/current/CHANGE.md`: ok.
- Code is unchanged since the review 3 verification (1363 passed, 3 skipped).

### 2026-11-13T10:03:56+01:00 - review: Implementation review 5

<!-- agent-flow:structured-entry -->

#### Review

Independent implementation review 5, readiness `ready`. Session `01a1d422-4b77-7372-8787-cd0d6dfbdee8`. Log: scratchpad `review-0035-5.log`.

#### Findings

- None.

#### Scope Notes

- No `<project-root>/changes/current/artifacts.json`; none is required.

### 2026-11-13T10:20:48+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->

#### Review

External review 1: `agent-flow agent watch` (installed from `40e4979`) reported `checks_finished` for `40e497949fe019714d76fdc7aaa0c8bb4199ccac` on `main` with `pull_request: null` and no comments. This was the first live run of the new behavior: the default-branch start line appeared, the pushed head was adopted because local `HEAD` matched and the tree was clean, and pending-check lines were printed.

#### Findings

1. `Test and lint` failed (https://github.com/kardaj/agent-flow/actions/runs/43398406016/job/131794879237): real problem. `test_a_missing_gh_fails_the_watch_but_not_other_commands` found the runner's real `/usr/bin/gh`, because `WatchWorld.path_without` kept `/usr/bin` and `/bin` on `PATH`. The test came from brief 0032; CI never reached it before because dependency install failed. The other 1362 tests passed and 3 were skipped.

#### Scope Notes

- The test was not hermetic. This is not a regression in the watch.

### 2026-11-13T10:34:08+01:00 - review-resolution: External review 1 resolution

<!-- agent-flow:structured-entry -->

#### Dispositions

1. Accepted: `WatchWorld.path_without` no longer puts system directories on `PATH`. A CI runner may have a real `gh` there.

#### Changes

- `tests/test_watch.py`: `path_without` keeps only the fake-git directory, the Python environment's `bin`, and the fake tools not named.

#### Verification

- `ruff format --check agent_flow tests`: 65 files already formatted. `ruff check agent_flow tests`: all checks passed. `mypy agent_flow`: no issues in 38 source files.
- `pytest tests`: 1363 passed, 3 skipped (13m16s).

### 2026-11-13T10:38:35+01:00 - review: Implementation review 6

<!-- agent-flow:structured-entry -->

#### Review

Independent implementation review 6, after external review 1: readiness `ready`. Session `01a1d441-e06a-7092-b8fe-38553f180558`.

#### Findings

- None.

#### Scope Notes

- The only change is the `PATH` isolation in `WatchWorld.path_without`.

### 2026-11-13T11:11:47+01:00 - review: External review 2

<!-- agent-flow:structured-entry -->

#### Review

External review 2: `checks_finished` for `e6dccd0586e79c2092e13ec3e156732c678c2c57` on `main`, `pull_request: null`, no comments. The watch waited for the push of the external review 1 fix (previous report on `40e4979`) and reported only the new head.

#### Findings

- `Test and lint`: success (https://github.com/kardaj/agent-flow/actions/runs/43404858327/job/131816606920). Nothing actionable.

#### Scope Notes

- With `pull_request: null` and nothing actionable, the external feedback loop ends.
