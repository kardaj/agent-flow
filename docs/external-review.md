# External review

When agent publication reports that catch-up changed the local head, run verification and independent implementation review on that head, then retry publication. Start the external watch only if watching remains enabled. A catch-up in any writable workspace member starts one shared review loop.

## Reviewing local changes

Run `agent-flow diff-review` in the checkout to review the current working tree from its merge base with the local `origin/HEAD`. The snapshot includes committed changes, staged and unstaged edits as they appear on disk, deletions, and non-ignored untracked files. Working-tree review requires clean submodule checkouts. Commit pending submodule edits or select a committed branch to review its recorded submodule revisions. Review workspaces and saved previews use `/private/tmp` when available and the system temporary directory elsewhere. Each preview has a fresh owner-only directory, and the command prints its `preview.md` path. To retain a preview beyond system temporary-file cleanup, choose a new directory with `--output`.

Use `agent-flow diff-review feature-x --base main` to review only committed changes on a branch. Supply `--base REF` when the default remote branch is unavailable or the branch targets another base. Local review uses existing refs, the configured review passes, and the same finalizer as PR review. Access to the pinned shared review action and a signed-in Codex CLI are required.

A GitHub PR URL selects publication by default. Add `--dry-run` to save a preview.

## Publishing a PR review

To inspect feedback before posting it, run:

```sh
agent-flow diff-review https://github.com/example/library/pull/42 --dry-run
```

Open the printed preview path to see inline findings, thread resolutions, and replies. Preview uses read access and requires no signing key. Keep the output directory's contents together, including the saved review bundles.

To post reviewed feedback, run `agent-flow diff-review publish <output-directory>`. Publication revalidates the saved bundles against GitHub and checks that the proposed writes match the approved preview exactly. If the preview format changes, run `agent-flow diff-review refresh <output-directory> --output <new-directory>` to generate a new preview from the saved bundles. Read the new preview before publishing its directory. Refreshing leaves the original approval intact and runs no models. A changed PR revision requires a new review.

`agent-flow diff-review https://github.com/OWNER/REPO/pull/NUMBER` runs the Kardaj code, architecture, and canonical-docs reviews concurrently for a configured `python-lib` or `python-backend` project. Run it from any directory. It fetches the PR’s base and head over SSH from `git@github.com:OWNER/REPO.git` into a temporary checkout. GitHub API calls use gh authentication. Review inputs include the target’s agent-flow configuration, Python standards, documents selected from the map for this diff, and any configured test checklist.

The documentation reviewer receives each selected document’s role and optional primary label from the [documentation map](documentation-map.md#reviews). Labels identify standing guidance. Unlabeled plans and usage examples provide context for checking the PR’s base-to-head changes. A loader change can select a client example. Packaging metadata alone leaves that example out. Local reference checks supply evidence of broken links, including incoming links from unchanged pages.

Assigning the `testing` label in the [documentation map](documentation-map.md) enables a fourth parallel pass for test design. An optional `[test_review]` adds a checklist and can focus attention on a named section. The reviewer applies each applicable checklist item to every new or edited test scenario, using the selected section and its subsections or the whole checklist file. A checklist alone also enables the pass. The reviewer reads each distinct file once and traces the event, fixture setup, production path, and assertions to identify regressions the tests could miss.

When the passes produce candidate findings, a final pass uses `gpt-6.2-sol` with medium reasoning effort to compare them against the diff. It groups reports of the same defect, keeps independent findings, and drops claims that lack a concrete consequence at the proposed priority. Each surviving comment keeps a source finding's pass and location. Thread resolutions follow the original review decisions. The preview and direct publication both use the finalized findings. Publishing a saved preview reuses those decisions.

The command requires Git, uv, a signed-in Codex CLI, and gh authenticated for the target repository. The routed credential determines the publisher. A user credential posts as its user, and a GitHub App installation posts as its bot account. Use the same publisher to preview and publish. Publication requires pull request write access. For each managed thread selected for resolution, the publisher posts the marked “Addressed” explanation once when requested, attempts resolution, and checks the thread on GitHub. If resolution fails, it reports the affected thread and continues publishing. A later run can retry an open thread. The account selected for `kardaj-hq/github-actions` needs read access to download the pinned shared action.

After all configured reviews validate, the command publishes inline findings and thread resolutions as the authenticated publisher. Passes with findings on different files can publish concurrently. Passes with findings on the same file publish in review order so duplicate suppression matches the preview. A pass with only thread resolutions can run alongside either. The command prints each pass name and its elapsed publishing time. Findings carry an italic *Automated review* footer and a hidden personal review marker. Reruns recognize threads by the opening comment's author and marker, deduplicate findings across passes, and explain and resolve addressed threads. The same ownership check applies to automated resolution replies. A stale base or head stops publication. After a partial publication failure, rerun the same command to reconcile with the current threads.

The implement/review loop is the local feedback loop. Feedback on the pushed branch, such as CI checks and pull request comments, is an external review that feeds the same loop. `agent-flow agent watch` waits for that feedback on GitHub and wakes the owner agent with one JSON summary; the agent triages it, records it in the workbook and fixes confirmed problems through the existing findings, review-resolution and implementation-gate steps. There is no new gate, workbook kind or setting.

## Command

```sh
agent-flow agent watch
```

The command takes no options and reads GitHub through the installed, authenticated `gh` CLI. In a single repository it reads the current branch from local Git on every poll and follows it when it changes. It selects the branch's upstream remote or the sole configured remote. An unavailable upstream remote, several remotes without an upstream, a detached HEAD or a remote outside `github.com` fails. The remote branch is the upstream branch when configured and the local branch name otherwise.

The watch blocks, polls about once a minute and exits with one outcome:

- `checks_finished`: a new head on the remote branch has a pull request, or the branch is the repository's GitHub default branch, and its aggregate check results have settled. A head is new when it differs from the head in the previous report for the branch; see [first head](#first-head) when there is none. The watch waits for the branch to appear, then, except on the default branch, for a pull request. It reports once two minutes have passed since the head and any pull request were found, there is no pending aggregate work, and no aggregate count or state has changed for two minutes. A failure or cancellation does not end the wait while other work is pending. On the default branch without a pull request the summary carries `pull_request: null` and no comments.
- `comments`: with no new head pending and an open pull request, comments created since the previous report exist and no further comment has arrived for two minutes, so a burst arrives as one report.
- `merged` or `closed`: the branch's pull request is in that state, reported immediately without waiting for checks or comments. It still carries the comments created since the previous report, because it records a new cursor.
- `timed_out`: six hours passed, measured on the clock rather than by polls.

The pull request is looked up in the remote's repository and, when it is a fork, its parent, matching pull requests whose head is this branch of the remote's repository. An open pull request wins; otherwise the most recently updated one is used. Several open matches fail. A default branch with a pull request, such as a fork's default branch proposed to its parent, behaves like any pull request branch; without one, `comments`, `merged` and `closed` never occur. The default branch is read from GitHub each time the watch starts following a branch.

### Check access and settling

Completion uses exact-commit GraphQL rollup counts on every repository, without requesting individual check nodes. This supports restricted personal access tokens that can read aggregate results but cannot list individual check runs. The credential must still read the repositories, branch heads, aggregates and any PR/comment sources the watch needs. Authentication remains owned by installed `gh`; each request supplies its repository context for credential routing. There is no token setting or organization-specific dependency.

For a fork PR, the watch reads the branch repository and the PR repository, preserves their aggregates separately and waits for pending work in either. Totals across repositories are not a deduplicated count. A later push replaces the head being waited for. After collecting comments and optional named details, the watch reads the aggregates again and the branch head last. An observed aggregate change restarts settling; a superseded head is not reported. Polling cannot detect a rerun or replacement entirely between reads when the aggregate state and counts remain identical.

Named details are optional and latest-only: a rerun replaces its earlier named row, and only the latest status for each context is listed. Provider aggregates may include historical attempts, so their counts and state distributions need not match named rows. That scope difference does not prevent completion or make successfully retrieved latest-only details unavailable. The combined provider state is preserved separately; a failed-count value alone is not a verdict on a specific latest named check.

A positively identified individual-detail permission denial makes that repository's `details_available` false and leaves any other retrieved detail rows available for triage. Other errors still fail visibly. Confirmed zero aggregate contexts, including a null rollup on a successfully resolved commit, reports no CI after settling. Missing/inaccessible commits, GraphQL errors and invalid counts are errors rather than zero checks. An empty named `checks` list alone no longer says whether CI ran.

### First head

With no previous report for the branch, the watch decides once, when it starts following the branch (including after a switch), whether the current remote head is new. It is new only when local `HEAD` is that commit and the working tree is clean: no staged or unstaged changes to tracked files and no untracked files Git does not ignore. Otherwise the watch prints `Waiting for a push: local work is not in <head>` and waits for the remote head to change, so a watch started before the user pushes never reports the previous commit's checks. A tree cleaned later without a push changes nothing. With a previous report, a head is new when it differs from the reported head.

Every outcome exits zero. A completed `checks_finished`, `merged` or `closed` report, including one without a pull request, records the branch's head and a new comment cursor; `comments` records only the cursor; `timed_out` records nothing. The cursor is the time the watch started fetching that report's comments, so delivery is at least once: a comment created while a report was collected can appear in two summaries, never in none. Agents skip comments already recorded by URL.

The previous report lives in `changes/current/watch/` in embedded mode, which Git ignores and `finish` clears, and under the machine-local state directory in stealth mode, so the source checkout is untouched. See [storage modes](storage-modes.md).

## Summary

Stdout holds exactly one JSON object:

- `schema_version` (`2`), `status`, `repository` (`owner/name`), `remote`, `branch` and `head`. `head` is the reported commit; on `comments` the previously reported head; `null` when no head was ever reported for the branch.
- `pull_request`: `number`, `url` and `state` (`open`, `merged` or `closed`), or `null`.
- `checks`: on `checks_finished`, retrieved latest-only check runs and commit statuses with the existing `name`, `kind` (`check_run` or `status`), `conclusion` and `url` fields. Rows can be incomplete when permissions prevent some detail reads; no checks are invented from counts. Empty for every other status.
- `check_summary`: a list of per-repository objects on `checks_finished`; `null` for every other status. Each object contains:
  - `repository`: GitHub `owner/name`.
  - `state`: the provider's combined rollup state (`SUCCESS`, `FAILURE`, `ERROR`, `PENDING` or `EXPECTED`), or `null` for a null rollup on a resolved commit.
  - `total`: nonnegative integer number of contexts, equal to the sum of both source maps.
  - `pending`: nonnegative integer count of pending work classified below.
  - `failed`: nonnegative integer count of unsuccessful terminal results classified below.
  - `check_runs`: map of uppercase check-run state names to nonnegative integer counts; absent states mean zero.
  - `commit_statuses`: map of uppercase status-context state names to nonnegative integer counts; absent states mean zero.
  - `details_available`: whether this repository's complete latest-only detail set was retrieved successfully. This does not assert equality with aggregate totals.
  - `url`: the GitHub checks page for this repository and head.
- `comments`: conversation comments, submitted review summaries and inline review comments created at or after `since`, oldest first, from human and bot authors, each with `kind` (`comment`, `review` or `review_comment`), `author`, `created_at`, `url` and `body`, plus `path` and `line` for inline comments.
- `since`: the previous report's cursor, or `null`. `started_at` and `finished_at`.

Aggregate state classification:

| Source | Pending | Unsuccessful terminal (`failed`) | Other terminal |
| --- | --- | --- | --- |
| Check runs | `QUEUED`, `PENDING`, `IN_PROGRESS`, `WAITING` | `FAILURE`, `CANCELLED`, `TIMED_OUT`, `ACTION_REQUIRED`, `STALE`, `STARTUP_FAILURE` | `SUCCESS`, `NEUTRAL`, `SKIPPED`, `COMPLETED` |
| Commit statuses | `PENDING`, `EXPECTED` | `FAILURE`, `ERROR` | `SUCCESS` |

Unknown states, duplicate state entries, invalid or inconsistent counts and partial/error GraphQL responses fail. A null rollup has empty maps and zero counts. A zero `failed` count alone does not establish success; retain the overall provider state and available latest results when triaging. All outcomes, including settled unsuccessful CI, exit zero. Schema-1 report consumers must adopt these aggregate/detail semantics before consuming schema 2. The previous-report file remains schema 1 with the same head/cursor fields; existing records need no migration.

Transport errors, HTTP 5xx responses and rate limits are retried on the next poll. Stderr explains each retry. A successful poll resets the failure count. Five consecutive failures end the watch and report the last error. Authentication failures, unreadable required data, ambiguous pull requests, malformed responses, missing tools and invalid local Git context fail on the first occurrence. An identified permission denial for individual check details still leaves the aggregates available.

Single-repository failures print a schema-2 JSON `error` object with code `watch_failed` and exit nonzero. A failed watch records no new head or cursor. Stderr identifies the repository, remote and branch and reports reasons for waiting, heads and pull requests found, check counts, unavailable detail, comment batches and retries.

## Workspace reports

Select a [workspace](workspaces.md) implicitly from its directory or explicitly with `agent-flow agent --workspace <id> watch`. The command follows the recorded branch in every changed member with local commits beyond its trunk. It fails immediately if there is no such member.

A workspace emits one schema-3 object. `workspace` has the ID and branch. `members` lists followed members in workspace order. Each item has `member`, `repository`, and `summary`, with the latter containing the existing schema-2 object or `null`. It reports when a merge or closure has occurred, or when at least one member has a result and no member has a new head pending. An early merge or closure report can have a null summary for another member whose new head is still pending. A later watch can deliver that member's outcome.

The six-hour deadline applies to the whole workspace. On timeout, `timed_out` is true and all member summaries are null. On successful feedback it is false. A transient failure in any member delays the whole report and carries its own consecutive-failure count. A failed watch names the member and records neither head nor comment cursor for any member. Successful cursor updates and watch state stay local to the workspace clones.

## Waking the agent

Unless the user declined or stopped watching, agents start the watch as a background command and end their turn. On a stop request, terminate the running watch and ignore any summary it already delivered. Claude Code notifies the agent when a background command exits. Codex keeps background terminals running across turns but does not wake on exit, so when `CODEX_THREAD_ID` is set the watch runs `codex queue --thread "$CODEX_THREAD_ID" --message <summary> --resume` before printing, for summaries and errors alike. A missing `codex` or a failing queue is reported on stderr. The summary is still printed and the exit status is unchanged. Agent-flow never creates or changes Codex automations.

## Workflow

During managed work, the agent publish and watch commands append timestamped activity entries to the active workbook. Entries from one invocation share an identifier. Publication records commit and push outcomes and excludes its own journal from automatic staging. Operators can use the activity entries to see whether a confirmed PR was created or already existed, find its number and URL or diagnose a successful push followed by a PR warning. The warning records the affected repository and branch, reason and retry guidance. If logging fails, the command still displays the result and warns about the logging failure. A watch records its start and feedback for its starting target. If the branch changes, the watch follows it and reports the result to the caller. If the brief finishes while the watch is running, its completed workbook receives feedback for the starting target. For ad hoc work, pass `--target <path>` to write the history beside that target in the resolved workflow workspace. The agent records its feedback triage separately.

After verification and a fresh independent local review, the implementation workflow runs `agent-flow agent commit-and-publish` for eligible changes. Inspect the publication result and report each confirmed PR number and URL before starting `agent-flow agent watch` on the published branch. A successful push can still leave the branch without a PR. Report any PR warning separately and follow [Commit and publish](workspaces.md#commit-and-publish) for retry guidance. A watch waiting for a missing PR can time out. A local-only request or repository restriction takes precedence. If the catalog or branch policy prevents agent publication, report the reason and start watch before the operator's push when available. The operator command `agent-flow commit-and-publish` still runs [applicable compliance checks](storage-modes.md#opt-into-compliance). Direct Git pushes are outside agent-flow’s enforcement. Skip every watch start and restart if the user declined or stopped watching.

Each `checks_finished` or `comments` summary is triaged in an `External review <n>` entry with a disposition for each PR comment. Confirmed in-scope fixes go through verification and the independent review loop again before the agent publishes and watches the new head. A round with no actionable feedback needs no new commit. Agents inspect per-repository aggregates, overall state, available latest-only named rows and detail availability together. Only zero totals in every aggregate mean no CI ran; missing details do not establish no CI, passing CI or completed triage. Agents report the limitation and investigate using accessible evidence and the checks URLs, without inventing named failures from historical counts. With a pull request they also watch again when nothing was actionable and keep watching until the pull request is merged or closed; a `checks_finished` summary with `pull_request: null` and nothing actionable ends the loop, since nothing will be merged or closed. They record the comments a `merged` or `closed` summary carries before stopping, and also stop on `timed_out`, a watch failure or the user's request, terminating a running watch.

For managed work, a confirmed PR merge ends CI waiting immediately. Triage terminal comments and previously received feedback, then assess guarded completion. Skip publication retries for the delivered work. Do not wait for outstanding checks or count them as passing. For direct publication to the remote default branch, wait for settled checks and triage them. Honor no-watch and stop requests. Ad hoc work only reports delivery.

A matching saved terminal watch result and independently reviewed dispositions can establish delivery. The watch cursor and workbook activity must agree with the reviewed repository, branch, head, terminal status and PR number (zero for a direct push). Older cursors without repository or PR identity still support watching but require provider confirmation for finish. Workbook activity alone cannot establish delivery. Finish rechecks saved evidence at closure without polling for later comments or check reruns. If you receive new results or edits separately before closure, record them even when the URL is unchanged. Resolve any findings and renew review. Provider-only recovery instead rechecks the live evidence it used during assessment.

For a direct push without a saved watch result, both assessment and finish confirm that the remote tip is the delivered commit or includes it in available history. Pending checks block immediately. Each invocation assesses delivery independently. Only the assessment phase waits for two quiet minutes when nothing is pending, even if no checks appear initially. A separate earlier `finish --check` does not replace the assessment inside `finish <brief>`. An observed change in the aggregate snapshot during that window blocks the attempt. Polling can miss a rerun or replacement between reads if counts and states return to the same values. Unavailable history or an observed tip change during settlement also blocks closure. Finish rechecks the settled evidence before closing without repeating the quiet window. Inspect new results, record triage and refresh review evidence before retrying.

Only a stable, nonpending window yields results and a triage key for provider-only direct-push recovery. Pending checks or an observed aggregate change return a blocked assessment without those fields. Consult saved `checks_finished` evidence or permitted provider results and retry when settled.

For these historical direct pushes, inspect each delivery row’s aggregate, available named checks and detail limitations in `agent-flow agent finish --check`. Record the dispositions in the external review workbook entry and copy the returned `triage_key` value to a line of its own. The key binds the repository, delivered revision, aggregate and available details to the reviewed workbook. Repeat independent review and record the clean gate after that entry. A new result, including a failure that arrived before assessment began, requires updated triage. For a merged fork PR without a saved watch event, recovery checks the fork and parent for a unique matching PR and head.

Run [guarded completion](storage-modes.md#guarded-agent-completion) after delivery or when the user explicitly requests local completion of this brief. For that explicit request only, use `--local-only` for both assessment and finish to waive delivery alone. All review requirements still apply. For normal delivery, the independent reviewer identifies the repository, branch, full delivered head and merged PR number or zero for direct publication. The checkout must be clean outside embedded current work. In a workspace, exclude the member’s own `changes/` directory only for members with embedded configuration. Its HEAD must match the delivery head or be reachable from the remote default branch and contain the delivered revision. For a different HEAD after a PR merge, verify publication against the confirmed PR destination’s default branch and use the confirmed merge commit when available so squash and rebase merges can qualify. Confirm that the delivered revision covers the implementation even after unrelated changes. Record the evidence in the workbook. The CLI corroborates it against matching watch activity or a read-only provider lookup. Missing or ambiguous evidence blocks closure. When recovering a merged PR without saved watch evidence, inspect the returned `comments` without waiting for CI. Record each URL and disposition in `pr-comment` entries and, when comments exist, include the exact `triage_key` on its own line in one of those entries. Recheck existing dispositions for edited feedback. Repeat independent review and record the gate after any new feedback or changed triage, even if the earlier review covered the delivered head. Refresh independent review after delivery if the earlier review covered only local readiness. When eligible, run `agent-flow agent finish <brief>` automatically and report remaining changes without publishing the archive.
