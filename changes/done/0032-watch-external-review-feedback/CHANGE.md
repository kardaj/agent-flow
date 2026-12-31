---
id: 0032-watch-external-review-feedback
sequence: 32
slug: watch-external-review-feedback
status: done
created_at: 2026-11-11T09:04:56+01:00
started_at: 2026-11-11T10:44:16+01:00
finished_at: 2026-11-11T14:22:41+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - observability
  - external_integrations
---
# Change Brief

## Request

Add an external review phase after the local implement/review loop without cluttering it. When the work is ready, the agent starts a watcher that waits for the user to push the current branch and for CI checks to finish, then wakes the agent. The agent reads PR comments and check results, triages them, records the problems and triage decisions in the workbook, and fixes what needs fixing through the same implement/review loop. The watcher follows the current branch even when it changes. GitHub only; no settings.

## Desired Behavior

The implement/review loop stays the local feedback loop, and pushed-branch feedback becomes an external review that feeds the same loop. After the implementation gate is fresh, the agent gives its usual report, starts `agent-flow agent watch` in the background, tells the user it is waiting for a push, and ends its turn, unless the user said not to watch. The watch waits for a new head on the current branch's GitHub remote and for every check on that commit to finish, then wakes the agent with one summary of check results and new PR comments. Between pushes, it also wakes the agent for new PR comments. The agent triages every item, fixes confirmed problems through the existing findings, review-resolution and implementation-gate steps, and watches again. When a report adds nothing actionable, such as all checks green and no new comments, the agent keeps watching until the PR is merged or closed. The phase ends on merge or close, a watch timeout, a watch failure, or the user's request to stop. On merge, the agent tells the user which operator command closes the brief, so merged work no longer leaves its brief active.

## Critical Contact Surfaces

### public_api

An owner agent, or a user, runs `agent-flow agent watch` from a checkout. It takes no options. It blocks until something is worth acting on, prints one JSON summary object to stdout, and exits. The object has these members:

- `schema_version`: `1`.
- `status`: `checks_finished`, `comments`, `merged`, `closed` or `timed_out`.
- `repository`: `owner/name` of the GitHub remote.
- `remote`: the local remote name used.
- `branch`: the branch whose head was reported.
- `head`: the reported commit; on `comments`, the previously reported head; `null` when no head was ever reported for the branch.
- `pull_request`: an object, or `null` when no PR exists.
  - `number`: the PR number.
  - `url`: the PR URL.
  - `state`: `open`, `merged` or `closed`.
- `checks`: on `checks_finished`, one object per check run and commit status on `head`, empty when no check appeared; empty for every other status. Each check counts by its latest run: a rerun replaces the earlier run of the same check and is waited for, as a commit status context counts by its latest state.
  - `name`: the check or status context name.
  - `kind`: `check_run` or `status`.
  - `conclusion`: the finished result reported by GitHub.
  - `url`: the check's details URL.
- `comments`: an array of PR conversation comments, review summaries and inline review comments created at or after `since`, oldest first, from human and bot authors alike.
  - `kind`: `comment`, `review` or `review_comment`.
  - `author`: the author login.
  - `created_at`: the creation time.
  - `url`: the comment URL, which identifies it across reports.
  - `body`: the text.
  - `path` and `line`: the file and line, for inline comments only.
- `since`: the comment cursor saved by the previous report for this branch, or `null` for the first.
- `started_at` and `finished_at`: the watch's start and end times.

A head is new when it differs from the head in the previous report for the same branch. A branch with no previous report treats its current remote head as new, so a watch started after the user already pushed reviews that push. When the branch does not exist on the remote yet, the watch waits for it.

The branch's pull request is looked up in the selected remote's repository and, when that repository is a fork, in its parent, matching PRs whose head is this branch of the selected remote's repository. An open PR wins; otherwise the most recently updated one is used. Several open matches fail with `watch_failed` naming them.

After a new head appears, the watch waits for a pull request for the branch to exist, then for its checks to settle. It reports `checks_finished` once at least two minutes have passed since both the head and its pull request were found (so checks triggered by a late PR are not missed), every check run and commit status known on that commit has finished, whatever its conclusion, and no new check has appeared in the last two minutes. An empty `checks` list means no CI ran on that head, not that checks passed.

While no new head is pending and the branch has a PR, the watch reports `comments` when comments created at or after `since` exist and no further comment has arrived for two minutes, so a burst of review comments arrives as one report. When a new head appears, its comments are reported with `checks_finished` instead.

It reports `merged` or `closed` as soon as the branch's PR is in that state, without waiting for checks or comments. It stops with `timed_out` after a fixed six hours. Every outcome above exits zero.

The watch re-reads the current branch on every poll. When the branch changes, it continues with that branch and that branch's previous report. A completed `checks_finished`, `merged` or `closed` report records the branch's head and a new comment cursor; a `comments` report records only the new cursor; `timed_out` records nothing. The cursor is the time the watch started fetching that report's comments, so delivery is at least once: a comment posted while a report was being collected can appear in two summaries, never in none.

The command fails with a nonzero exit and a versioned JSON `error` object with code `watch_failed` when HEAD is detached, the branch's remote cannot be chosen, the remote is not a GitHub repository, `gh` is not installed, or GitHub rejects or cannot serve a request. The remote is the branch's upstream remote, otherwise the only remote; with several remotes and no upstream, it fails and names them.

The implementation workflow (`agent-flow agent implement` and `agent-flow agent prompt implement`) gains a short `External Feedback` section after the completion rule, in both storage modes, for managed and ad hoc work:

1. After the implementation gate is fresh and the final report is given, start `agent-flow agent watch` in the background, tell the user it is waiting for their push, and end the turn without polling, unless the user said not to watch.
2. When a `checks_finished` or `comments` summary arrives, investigate every check and comment, separating noise from real problems. Record a `review` entry titled `External review <n>` with the watch result and each check's triage decision, and record each comment's disposition in a `pr-comment` entry as the existing rule requires, skipping comments already recorded by URL. An empty `checks` list on `checks_finished` is reported to the user as no CI having run, never as passing checks. Ad hoc work records this in a separate Markdown file next to its review target, never in the target itself.
3. Fix confirmed problems through the existing findings, `review-resolution` and implementation-gate steps, then watch again. When nothing is actionable, such as all checks green and no new comments, record the triage and watch again without changing code.
4. Keep watching until the PR is merged or closed. Stop and tell the user on `timed_out`, on a watch failure (reporting the error), or when the user asks to stop; on a stop request, terminate the running background watch through the harness and ignore any summary it already delivered. After a merge of managed work, tell the user the brief is ready to close: in embedded mode with `agent-flow finish`, which archives and closes it; in stealth mode with `agent-flow finish`, then `agent-flow close <brief>`, because stealth `finish` completes the execution and leaves the brief `todo`. After a merge of ad hoc work, only report the merge; no lifecycle command applies.

### external_integrations

The user relies on two outside systems through the owner agent:

- **GitHub, through the installed `gh` CLI and its authentication.** The watch reads the remote branch head, the branch's pull request, its checks and its comments. Slow CI keeps the watch waiting up to the timeout; checks that never register produce an empty `checks` list after the settle window; a PR opened after the push is picked up when it appears. A missing `gh`, missing authentication, a rate limit or an API error fails the watch with `watch_failed` and the `gh` message, and the agent reports it instead of guessing.
- **The agent harness that is woken.** The user who ended the turn gets the summary back in the same session without prompting: Claude Code notifies the agent when the background watch exits, and under Codex the watch queues the summary as the starting session's next message. Elsewhere the summary is only printed. When the Codex wake-up cannot be delivered, the user sees the reason on stderr and the summary is still printed with the normal exit status; agent-flow never creates or changes Codex automations.

### observability

The user or operator watching the terminal sees progress on stderr: the repository, remote and branch being watched, branch switches, the head found, the PR found, pending check counts, and whether the Codex wake-up was queued or failed. Stdout stays the final summary or JSON error.

### packaging

A developer who installs agent-flow needs `gh` on `PATH`, authenticated for the repository, only to use `agent watch`; without it, `agent watch` fails with `watch_failed` naming the missing `gh`. No Python dependency is added, and every other command works without `gh`.

## Context

- The implementation workflow ends at a fresh `implementation-review` gate. Fixes after review already stale that gate through the workspace fingerprint, so external findings can reuse the existing loop without a new gate type or workbook kind.
- Agent-flow treats Git as read-only and reads it through `agent_flow/adapters/git.py`. It has no GitHub integration today.
- Closing a brief is operator-only: embedded `agent-flow finish` archives and closes it; stealth `finish` completes the execution and leaves the brief `todo` until `agent-flow close <brief>`. The workflow already records each PR comment's disposition in a `pr-comment` workbook entry, and an ad hoc review target's content hash participates in gate freshness. PennyBird brief 0002 stayed active after its work was merged, and blocked activating 0003 until the user archived it.
- Claude Code notifies the agent when a background command exits. Codex 0.167 keeps background terminals running across turns but has no wake-on-exit; `codex queue --resume` delivers a message to an existing session, and Codex exports `CODEX_THREAD_ID` to the commands it runs.
- `agent-flow agent *` is already allowed and excluded from the sandbox in `tool-manifest.toml`, so the watch can reach GitHub and the Codex daemon.

## Edge Cases

- The user pushes before the watch starts: with no previous report for the branch, the existing head is reported once checks finish.
- The user pushes twice before checks finish: the watch follows the newest head and waits for its checks.
- The user switches branches during the watch: it continues with the new branch and that branch's previous report.
- The branch has never been pushed: the watch waits for it to appear on the remote.
- A new head with no PR: the watch waits for a PR until the timeout.
- Checks never register: `checks_finished` with an empty `checks` list after two minutes; the agent tells the user no CI ran.
- One check finishes before another registers: the watch keeps waiting until no new check has appeared for two minutes and all known checks have finished.
- The PR is merged or closed while checks are pending or the agent is idle after a clean report: `merged` or `closed` immediately.
- Comments arrive after a clean report with no new push: a `comments` report once two minutes pass without another comment.
- Resolving review threads or other activity that creates no comment: no report; the watch keeps waiting.
- Comments posted while the agent was fixing between two watches are reported by the next watch because `since` comes from the previous report.
- A comment posted while a report's comments are being collected may appear in that report and the next one; the agent skips it the second time because its URL is already recorded.
- Detached HEAD, several remotes without an upstream, a non-GitHub remote, a missing or unauthenticated `gh`: `watch_failed` with an actionable message.
- `codex queue` fails or `codex` is missing under Codex: stderr diagnostic; the summary is still printed.
- In stealth mode the watch state stays outside the source checkout.

## Behavioral Test Scenarios

- In a throwaway project with a fake `gh` and a fake `codex` on `PATH`, run `agent-flow agent watch` through the installed CLI: the fake remote gains a new head, a PR appears, checks finish with mixed conclusions; the summary reports `checks_finished`, the head, the PR, every check run and commit status, and a conversation comment, a review summary and an inline review comment (with `path` and `line`) from human and bot authors, oldest first, and stdout holds only the JSON.
- First watch on a branch reports the already pushed head; the second watch ignores that head and reports only the next one, with `since` equal to the first report time and only later comments.
- A branch switch during the watch reports the new branch with its own previous report.
- A new head without a PR waits until the PR appears; checks that register within two minutes of a PR opened long after the head are waited for and reported; a head with no checks reports an empty `checks` list two minutes after both the head and the PR were found.
- A check that registers after another check has already finished is waited for and reported; `checks_finished` is reported only after two minutes without a new check and with every known check finished.
- After a reported head, new comments with no new push produce a `comments` report with the previous head, empty `checks` and only the new comments, once two minutes pass without another comment; a comment arriving within that window is batched into the same report. Without new comments the watch keeps waiting.
- A second push while checks are pending moves the watch to the newest head, and the summary reports that head and its checks only.
- A comment created after the cursor is taken and before the report finishes is reported again by the next watch, so no comment is missed.
- A PR merged or closed during the wait, including while waiting for comments after a reported head, reports `merged` or `closed` without waiting for checks.
- The six-hour timeout reports `timed_out` and leaves the previous report unchanged (in-process with an injected clock).
- A PR opened from a fork against its parent repository is found; when the branch has a closed and an open PR, the open one is reported.
- Detached HEAD, several remotes without an upstream, a non-GitHub remote, several open PRs for the branch, a missing `gh` and a failing `gh` call each exit nonzero with `watch_failed`.
- With `CODEX_THREAD_ID` set, the fake `codex` receives `queue --thread <id> --message <summary> --resume`; without it, `codex` is not called; a failing or missing `codex` produces a stderr diagnostic and the normal summary and exit status.
- In stealth mode the watch succeeds and the source checkout gains no files.
- Rendered `implement` prompts in embedded and stealth modes include the `External Feedback` section after the completion rule, with the background start, skipping the watch when the user said not to watch, `External review <n>` and `pr-comment` entries, the empty-checks rule, the separate ad hoc record, reuse of the existing loop, re-watching after a report with nothing actionable, the stop conditions (merge or close, timeout, failure, user request), and terminating the running watch on a stop request. Managed prompts carry the merge instruction; ad hoc prompts only report the merge. The merge instruction names `agent-flow finish` in embedded mode and `agent-flow finish` then `agent-flow close <brief>` in stealth mode.

## Non-Goals

- Hosts other than GitHub, and any setting for remote, branch, interval, grace or timeout.
- Merging, pushing, committing, running `agent-flow finish` or any other Git mutation.
- Filtering or classifying comments and checks inside the command; the agent triages.
- Creating, changing or requiring Codex heartbeat automations, or waking harnesses other than Claude Code and Codex.
- A new gate type, workbook entry kind or root `agent-flow watch` command.

## Open Questions

## Accepted Assumptions / Risks

- The user approved: GitHub only through `gh`; remote and branch from local Git; any new head; waiting for every check to finish regardless of conclusion; a fixed six-hour timeout; no settings; and an agent-only `agent watch` with no options.
- The user approved: per-branch previous-report state in machine-local workflow state; reporting human and bot PR comments, review summaries and inline comments since the previous report; waiting for a late PR; a two-minute check grace and a fixed poll interval of about a minute; `gh` for every GitHub read; upstream-or-only remote selection; zero exit for outcomes and `watch_failed` for errors; and the agent starting the watch in the background and ending its turn.
- The user approved waking Codex with `codex queue --thread "$CODEX_THREAD_ID" --message <summary> --resume`, and confirmed that Codex background terminals survive the end of the turn.
- The user approved: a missing `codex` or failing `codex queue` is reported on stderr without losing the summary or changing the exit status; external review keeps the existing `pr-comment` records, with an `External review <n>` `review` entry for the watch and checks, and ad hoc records kept separate from the review target; at-least-once comment delivery with a cursor taken when comment fetching starts and deduplication by URL; and mode-specific merge instructions (`finish` embedded, `finish` then `close <brief>` stealth).
- The user approved: checks are complete once two minutes have passed since the head (and, for a late PR, the PR) appeared, every known check has finished and no new check appeared in the last two minutes; an empty check list means no CI ran and is reported to the user, not treated as passing.
- The user approved: when a report adds nothing actionable (all green, no new comments), the agent keeps watching until merge or close; the watch also reports new comments without a new push as `comments`, batched by a two-minute quiet window, which makes the merge instruction reachable and keeps comment delivery at least once.
- Assumed without asking (low stakes, easy to change): PR lookup covers the selected remote's repository and its fork parent, prefers the open PR, and fails on several open ones; merge guidance applies to managed briefs only; a stop request terminates the running watch.
- Risk: GitHub API rate limits over a six-hour watch; a fixed interval of about a minute keeps requests well below authenticated limits.

## High-Level Implementation Notes

- Codex wake-up: when `CODEX_THREAD_ID` is set, run `codex queue --thread "$CODEX_THREAD_ID" --message <summary> --resume` just before exiting; a missing `codex` or nonzero exit is reported on stderr. Codex background terminals survive the end of the turn; the agent stops a watch by terminating the background command it started.
- Put GitHub behind a small interface (remote head, PR for branch, checks for commit, comments since a time) with a `gh`-backed adapter and a stateful fake modeling a missing branch, a late PR, late or missing checks, merge, close and API failures. Put the clock and sleep behind an injected interface so timeouts are tested in-process. Put the Codex wake-up behind its own small interface.
- Read the branch, upstream remote and remote URL through the existing read-only Git adapter; parse `owner/name` from HTTPS and SSH GitHub URLs.
- Store the previous report per branch in a small JSON file under the resolved workflow state: `changes/current/` in embedded mode, which Git ignores and the gate fingerprint excludes, and machine-local state in stealth mode.
- Add the `External Feedback` section to [partials/implementation-workflow.md.j2](../../../agent_flow/assets/templates/partials/implementation-workflow.md.j2) after the completion rule, kept to the four steps above.
- Document the command in `docs/contact-surfaces.md` and `docs/harness-integration.md`, and note the external review phase in [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md).

## Acceptance Criteria

- `agent-flow agent watch` behaves as specified for new heads (reporting only the newest one, never a superseded head), branch switches, late PRs, check completion and the settle window, comments without a new push, merge, close, timeout and every `watch_failed` case, with tests through the installed CLI and in-process fakes.
- The previous report is kept per branch in machine-local workflow state, and stealth mode leaves the source checkout untouched.
- Under Codex the summary is queued to the starting session; wake-up failures are visible on stderr and never lose the summary.
- Rendered implementation prompts contain the `External Feedback` section in both storage modes, and docs describe the command and the external review phase.
- Local verification from `AGENTS.md` passes.

## Review Checklist

- Does the implement/review loop stay unchanged, with external feedback reusing its findings, resolution and gate steps?
- Does the watch follow the current branch, report its newest head once (skipping heads superseded before their checks settled), and keep reporting comments, merge and close after a clean report?
- Is every outside system (GitHub, clock, Codex wake-up) behind a small interface with a stateful fake?
- Do failures stay visible and never lose a completed summary?
