# External review

The implement/review loop is the local feedback loop. Feedback on the pushed branch, such as CI checks and pull request comments, is an external review that feeds the same loop. `agent-flow agent watch` waits for that feedback on GitHub and wakes the owner agent with one JSON summary; the agent triages it, records it in the workbook and fixes confirmed problems through the existing findings, review-resolution and implementation-gate steps. There is no new gate, workbook kind or setting.

## Command

```sh
agent-flow agent watch
```

The command takes no options and only supports GitHub through the installed, authenticated `gh` CLI; every other command works without `gh`. It reads the current branch from local Git on every poll and follows it when it changes. The remote is the branch's upstream remote, otherwise the only remote; an upstream remote that is not configured, several remotes without an upstream, a detached HEAD or a remote that is not on `github.com` fail. The remote branch is the upstream branch, otherwise the local branch name.

The watch blocks, polls about once a minute and exits with one outcome:

- `checks_finished`: a new head on the remote branch has a pull request, or the branch is the repository's GitHub default branch, and its checks have settled. A head is new when it differs from the head in the previous report for the branch; see [first head](#first-head) when there is none. The watch waits for the branch to appear, then, except on the default branch, for a pull request, and reports once two minutes have passed since the head and any pull request were found, every known check run and commit status on that commit has finished, whatever its conclusion, and no new check has appeared for two minutes. Checks are read from the remote's repository and, for a pull request in its parent, from the parent too, since each repository only lists its own checks. Each check counts by its latest run, so a rerun replaces the earlier run and a rerun in progress is waited for. A later push replaces the head being waited for. Just before reporting, the checks are read again and then the head last, so late checks and superseded heads are not missed. An empty `checks` list means no CI ran, not that checks passed. On the default branch without a pull request the summary carries `pull_request: null` and no comments.
- `comments`: with no new head pending and an open pull request, comments created since the previous report exist and no further comment has arrived for two minutes, so a burst arrives as one report.
- `merged` or `closed`: the branch's pull request is in that state, reported immediately without waiting for checks or comments. It still carries the comments created since the previous report, because it records a new cursor.
- `timed_out`: six hours passed, measured on the clock rather than by polls.

The pull request is looked up in the remote's repository and, when it is a fork, its parent, matching pull requests whose head is this branch of the remote's repository. An open pull request wins; otherwise the most recently updated one is used. Several open matches fail. A default branch with a pull request, such as a fork's default branch proposed to its parent, behaves like any pull request branch; without one, `comments`, `merged` and `closed` never occur. The default branch is read from GitHub each time the watch starts following a branch.

### First head

With no previous report for the branch, the watch decides once, when it starts following the branch (including after a switch), whether the current remote head is new. It is new only when local `HEAD` is that commit and the working tree is clean: no staged or unstaged changes to tracked files and no untracked files Git does not ignore. Otherwise the watch prints `Waiting for a push: local work is not in <head>` and waits for the remote head to change, so a watch started before the user pushes never reports the previous commit's checks. A tree cleaned later without a push changes nothing. With a previous report, a head is new when it differs from the reported head.

Every outcome exits zero. A completed `checks_finished`, `merged` or `closed` report, including one without a pull request, records the branch's head and a new comment cursor; `comments` records only the cursor; `timed_out` records nothing. The cursor is the time the watch started fetching that report's comments, so delivery is at least once: a comment created while a report was collected can appear in two summaries, never in none. Agents skip comments already recorded by URL.

The previous report lives in `changes/current/watch/` in embedded mode, which Git ignores and `finish` clears, and under the machine-local state directory in stealth mode, so the source checkout is untouched. See [storage modes](storage-modes.md).

## Summary

Stdout holds exactly one JSON object:

- `schema_version` (`1`), `status`, `repository` (`owner/name`), `remote`, `branch` and `head`. `head` is the reported commit; on `comments` the previously reported head; `null` when no head was ever reported for the branch.
- `pull_request`: `number`, `url` and `state` (`open`, `merged` or `closed`), or `null`.
- `checks`: on `checks_finished`, one object per check run and commit status with `name`, `kind` (`check_run` or `status`), `conclusion` and `url`; empty for every other status.
- `comments`: conversation comments, submitted review summaries and inline review comments created at or after `since`, oldest first, from human and bot authors, each with `kind` (`comment`, `review` or `review_comment`), `author`, `created_at`, `url` and `body`, plus `path` and `line` for inline comments.
- `since`: the previous report's cursor, or `null`. `started_at` and `finished_at`.

Failures print a versioned JSON `error` object with code `watch_failed` and exit nonzero: no Git checkout, a detached HEAD, an unselectable or non-GitHub remote, several open pull requests, a missing `gh`, or a request GitHub rejects or cannot serve, including authentication and rate-limit errors with the `gh` message and failures reading the default branch, or a local Git failure reading `HEAD` or the working tree status. A remote is named by its normalized host and path, never with credentials from its URL. Stderr shows progress: the repository, remote and branch, with `default branch, no pull request needed` on the default branch, branch switches, the wait for a push, the head and pull request found, pending check counts and comment batches.

## Waking the agent

Agents start the watch as a background command and end their turn. Claude Code notifies the agent when a background command exits. Codex keeps background terminals running across turns but does not wake on exit, so when `CODEX_THREAD_ID` is set the watch runs `codex queue --thread "$CODEX_THREAD_ID" --message <summary> --resume` before printing, for summaries and errors alike. A missing `codex` or a failing queue is reported on stderr; the summary is still printed and the exit status is unchanged. Agent-flow never creates or changes Codex automations.

## Workflow

The implementation prompt's `External Feedback` section tells the owner agent, unless the user said not to watch, to start the watch after the implementation gate is fresh and the final report is given, triage each `checks_finished` or `comments` summary into a `review` entry titled `External review <n>` plus `pr-comment` entries, fix confirmed problems through the existing loop and watch again, the new watch waiting for the fix to be pushed. With a pull request it also watches again when nothing was actionable and keeps watching until the pull request is merged or closed; a `checks_finished` summary with `pull_request: null` and nothing actionable ends the loop, since nothing will be merged or closed. It records the comments a `merged` or `closed` summary carries before stopping, and also stops on `timed_out`, a watch failure or the user's request, terminating a running watch. After a merge of managed work it tells the user to close the brief: `agent-flow finish` in embedded mode, or `finish` then `close <brief>` in stealth mode, where `finish` completes the execution and leaves the brief `todo`. Ad hoc work keeps its records in a separate file next to its review target and only reports a merge.
