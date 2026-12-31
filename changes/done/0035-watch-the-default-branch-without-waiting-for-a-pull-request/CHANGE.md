---
id: 0035-watch-the-default-branch-without-waiting-for-a-pull-request
sequence: 35
slug: watch-the-default-branch-without-waiting-for-a-pull-request
status: done
created_at: 2026-11-12T22:32:18+01:00
started_at: 2026-11-13T08:50:06+01:00
finished_at: 2026-11-13T11:13:00+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - observability
  - external_integrations
---
# Change Brief

## Request

`agent-flow agent watch` needs a pull request before it reports `checks_finished`, so a direct push to the default branch can only end in `timed_out` after six hours, even when CI on the pushed commit has already finished. Observed: commit `3882a0e` pushed to `main`, CI failed at dependency install, and the watch stayed on "Waiting for a pull request for main". The same watch had first adopted the pre-push head `7a3fe1e` as new, so without the pull request wait it would have reported the previous commit's CI as feedback on the new work.

## Desired Behavior

The external review watch now gives CI feedback on the repository's default branch without a pull request, and a first watch no longer mistakes already-pushed history for the work it is waiting on. A user who pushes straight to the default branch gets one `checks_finished` summary once that commit's checks settle, so the owner agent can triage CI the same way it does for a pull request branch. Feature branches keep waiting for a pull request as today.

A watch started before the user pushes waits for the push instead of reporting the commit already on the remote. With no previous report for the branch, the current remote head counts as new only when it already holds the local work: local `HEAD` is that commit and the working tree is clean. Otherwise the watch waits for the remote head to change. This applies to every branch.

On the default branch without a pull request, the external feedback loop ends once a `checks_finished` summary (`pull_request: null`) leaves nothing actionable, because no pull request will be merged or closed. A default branch with a pull request keeps today's loop until merge or close. When something needs fixing, the agent fixes it and starts a new watch that waits for the fix to be pushed.

## Critical Contact Surfaces

### public_api

- An agent or user runs `agent-flow agent watch` as today; it still takes no options, prints one JSON summary and exits zero on every outcome.
- **Default branch:** "the default branch" is the remote repository's GitHub default branch. When the watched remote branch is that branch:
  - the watch still looks for a pull request whose head is this branch;
  - with no pull request, `checks_finished` is reported once the new head's checks settle under the existing rules (two minutes after the head was found, every known check finished, no new check for two minutes, checks and head re-read just before reporting), with `pull_request: null`;
  - `comments`, `merged` and `closed` need a pull request, so they never occur without one; `timed_out` still applies;
  - with a pull request, as when a fork's default branch is proposed to its parent, everything behaves as today, including comments, `merged`, `closed` and the settle window that starts when the pull request is found.
- **Feature branches:** unchanged apart from the first-head rule below; they still wait for a pull request before reporting checks.
- **First head on any branch:** with no previous report, the watch decides once, when it starts following the branch (including after a branch switch), whether the current remote head is new. It is new only when local `HEAD` equals it and the working tree is clean: no staged or unstaged changes to tracked files and no untracked files Git does not ignore. Otherwise the watch waits for the remote head to differ from it. A local commit that is not pushed changes nothing. With a previous report, the rule is unchanged: a head is new when it differs from the reported head.
- **Summary:** schema version 1 and its fields are unchanged. A default-branch `checks_finished` without a pull request carries `pull_request: null` and records the head and a comment cursor in the previous report, as today, so the next watch waits for a newer push.
- **Failures:** as today, a failure prints the versioned JSON `error` object with code `watch_failed` and exits nonzero. This now includes failing to read the repository's default branch, and a local Git failure while reading `HEAD` or the working tree status.

### observability

- The person reading the watch's stderr sees, when it starts following a branch, whether it is the default branch and that no pull request is needed, for example `Watching owner/name branch main (remote origin); default branch, no pull request needed`.
- When the first-head rule does not adopt the current remote head, the watch prints `Waiting for a push: local work is not in <head>` once, so a long wait shows its reason.
- While checks on a default-branch head are pending without a pull request, the watch prints the same `Checks on <head>: <n> known, <m> pending` lines it prints for pull request branches.

### external_integrations

- The user relying on GitHub through the installed, authenticated `gh` CLI now receives the settled check runs and commit statuses of a commit pushed to the default branch without opening a pull request, with each check's name, kind, conclusion and URL as today. Whether a branch is the default branch comes from GitHub, so a GitHub request that fails or is rejected, including authentication and rate-limit errors, ends the watch with `watch_failed` and the `gh` message, like every other GitHub read; a slow response delays the watch's next poll but not its six-hour timeout, which is measured on the clock.

## Context

Brief 0032 specified the watch around pull requests: `docs/external-review.md` reports `checks_finished` only for "a new head on the remote branch [that] has a pull request", and treats the current head as new when there is no previous report. `Watch._new_head` waits for a pull request before reading any check (`agent_flow/watch.py`). The implementation workflow's External Feedback section starts the watch after the final report, usually before the user pushes, and keeps watching until the pull request is merged or closed. Repositories that push directly to the default branch therefore never get CI feedback, and the first watch on any branch can adopt a head that predates the work.

## Edge Cases

- A default branch with an open pull request from it (fork to parent) behaves as a pull request branch.
- A default branch whose pull request is merged or closed: `select_pull_request` picks it as today and the watch reports `merged` or `closed`; this brief does not change that.
- No CI on the default branch: `checks_finished` with an empty `checks` list two minutes after the head was found, meaning no CI ran.
- A second push while default-branch checks are pending: only the newest head is reported, as today.
- A dirty working tree, untracked non-ignored files, or local `HEAD` ahead of or different from the remote head at start: the watch waits for the remote head to change, even if the tree later becomes clean without a push.
- Ignored files, such as embedded `changes/current/`, never make the tree dirty.
- A branch switch to a branch with no previous report applies the first-head rule to that branch at the switch.
- A branch with a previous report ignores the first-head rule.
- The remote repository's default branch is renamed while a watch runs: the value read when the watch started following the branch stays in effect until the next follow.

## Behavioral Test Scenarios

- On the default branch with no pull request, a newly pushed head whose checks settle produces `checks_finished` with `pull_request: null`, every check, no comments, exit zero, and a previous report recording that head; a second watch then waits for a newer push.
- On the default branch with no pull request and no checks, `checks_finished` arrives with an empty `checks` list after two quiet minutes.
- On the default branch, a check that registers late and a push while checks are pending are handled as on pull request branches.
- On the default branch with a pull request from it (fork to parent), comments, `merged` and `closed` behave as today and `checks_finished` carries the pull request.
- On a feature branch without a pull request, the watch still waits for one and never reports `checks_finished`.
- First watch, any branch, local `HEAD` equal to the remote head and a clean tree: the current head is reported as today.
- First watch with uncommitted tracked changes, with an untracked non-ignored file, or with local `HEAD` different from the remote head: the current head is not reported, `Waiting for a push: local work is not in <head>` is printed, and the next remote head is reported once its checks settle. Only ignored files present: the head is adopted.
- A watch that switches to a branch with no previous report applies the first-head rule at the switch; a branch with a previous report ignores it.
- Failure to read the default branch from GitHub, and a local Git failure reading `HEAD` or status, exit nonzero with `watch_failed`.
- Stderr shows the default-branch start line, the waiting-for-push line, and pending check counts on a default-branch head without a pull request.
- The implementation prompt's External Feedback section, rendered in embedded and stealth modes through the installed CLI, says that a `checks_finished` summary with `pull_request: null` and nothing actionable ends the loop, that a fix is followed by a new watch waiting for its push, and that summaries with a pull request keep the loop until merge or close.

## Non-Goals

- PR-less `checks_finished` reports on feature branches.
- Commit comments, or any comment source other than pull requests, on the default branch.
- New options, settings, summary fields or a new schema version.
- Changing the settle rules, timeout, comment cursor or Codex wake-up.
- The CI fix that fetches GitHub dependencies over HTTPS.

## Open Questions

## Accepted Assumptions / Risks

- The user decided that the default branch reports `checks_finished` without a pull request, that a pull request from the default branch keeps today's behavior, and that feature branches keep waiting for a pull request (2026-11-12).
- The user decided that the first-head rule applies to every branch with no previous report, decided once when the watch starts following the branch, with a clean tree meaning no tracked changes and no untracked files Git does not ignore (2026-11-12).
- The user decided that on the default branch a `checks_finished` summary without a pull request and with nothing actionable ends the external feedback loop, and that a fix is followed by a new watch waiting for its push (2026-11-12).
- The user approved the stderr progress lines and the non-goals above (2026-11-12).
- The user decided that watch outcomes that need waiting are tested in-process with a simulated clock injected through `CliAdapters`, and that immediate outcomes and failures run through the installed CLI, as in brief 0032 and `docs/testing.md` (2026-11-13).
- Risk: a checkout with stray untracked files keeps a first watch waiting for the next push even when the work is already pushed; the waiting line names the reason and `timed_out` still bounds the wait.

## High-Level Implementation Notes

- Add a default-branch read to the GitHub adapter (`repos/{repository}` already returns `default_branch`), read once per branch followed, in `Watch._follow` alongside the parent.
- Add local `HEAD` and a clean-tree check to the Git adapter, using the same tracked and untracked-not-ignored file set as `workspace_files`, without mutation or network.
- In `_follow`, when there is no previous report and the first-head rule does not adopt the current remote head, seed the tracking baseline with that head so `_poll` waits for a different head.
- In `_new_head`, let a default branch without a pull request read and settle checks from the time the head was found, and finish with `pull_request: null`; `_finish` and the stored previous report must accept a missing pull request.
- Extend the test fakes for the default branch, local `HEAD` and working tree status.
- Update `docs/external-review.md`, the watch paragraph of `docs/contact-surfaces.md`, the external review bullet of [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md), and the External Feedback section in `agent_flow/assets/templates/partials/implementation-workflow.md.j2`.

## Acceptance Criteria

- On the default branch, a pushed head's settled checks produce `checks_finished` without a pull request; with a pull request, behavior is unchanged.
- Feature branches still wait for a pull request before reporting checks.
- A first watch on any branch adopts the current remote head only when local `HEAD` equals it and the tree is clean, and otherwise waits for the next push.
- The summary schema is unchanged; new GitHub and Git read failures surface as `watch_failed`.
- Stderr shows the default-branch, waiting-for-push and pending-check lines.
- `docs/external-review.md`, `docs/contact-surfaces.md`, [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) and the implementation prompt describe the default-branch outcome, the first-head rule and the loop ending for summaries without a pull request; tests cover the scenarios above, with outcomes that need waiting run in-process through `CliAdapters` with a simulated clock and every other system a real subprocess, and immediate outcomes and failures run through the installed CLI.

## Review Checklist

- No path reports `checks_finished` for a feature branch without a pull request.
- No first watch reports a remote head that does not contain the local work.
- The default-branch loop without a pull request ends after a non-actionable report and cannot rewatch until timeout; with a pull request it still runs until merge or close.
