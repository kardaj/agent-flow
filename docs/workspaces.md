# Repository catalog and workspaces

Agent-flow reads the repository catalog at `<work-home>/config/repos.toml` in the selected work home. If that file is absent, it reads an existing `~/.config/agent-flow/repos.toml`. Set `AGENT_FLOW_REPOS_CONFIG` to select a file explicitly. Dotfiles can select the work home on each machine.

```toml
schema_version = 1

[orgs.example]
trunk = "main"
protected = ["release/*"]

[repos."example/library"]

[repos."example/api"]
trunk = "develop"
agent_commit = false
depends_on = ["example/library"]
```

Each registered stealth member resolves [scoped settings](storage-modes.md#scoped-stealth-configuration) from its own clone and actual branch, including reference members. A workspace execution override belongs to one member. Use `agent-flow agent --workspace ID config show --effective --member OWNER/NAME` to inspect its external settings. When an embedded file wins discovery, workspace scoped commands reject that member. To inspect its external registration explicitly, enter its checkout and select `--mode stealth`.

Each organization declares a default trunk and can declare protected patterns. A repository can override its trunk or replace the pattern list. The effective trunk is always protected. Patterns match the full branch name case-sensitively. A `*` matches any number of characters, including slashes, and a `?` matches one character. All other characters are literal. Use `depends_on` and `deploys` for relationships to declared repositories. The combined graph must be acyclic.

## Catalog configuration

Select a work home with `agent-flow --home PATH` before the command. From any directory, use `agent-flow config audit --all` to check external registrations against fresh copies of the latest remote working trunks. Repository overrides take priority over organization defaults. This does not inspect developer checkouts, expand workspace dependencies, create registrations, write history or launch models. An embedded file still wins ordinary discovery. Its presence and unrelated broken content links are warnings. Missing registrations, unreadable trunks, invalid settings, missing required files, missing [configured design inputs](design-review.md#configuration) or checklist sections, incomplete inspection and unmapped pages or examples fail that repository. See the [map rules](documentation-map.md#configuration).

Both operations accept repeated `--org ORG` and `--repo OWNER/NAME`. Values within a filter are combined and deduplicated. With both filters only named repositories in the selected organizations qualify. An unknown value or empty intersection stops selection before remote access.

1. Audit with `agent-flow config audit --all --org example`. Check the reported revision, coverage, errors and findings for each project.
2. Preview with `agent-flow configure --all --org example --dry-run`. A dry run publishes nothing, creates no registration and leaves existing workflow state unchanged. Each prepared clone gets one independent read-only proposal session, including previously unregistered projects. The concurrency limit is four. Pass `--workers N` once with a positive integer to change it. Select a provider with `--provider codex` or `--provider claude`. Inspect the redacted key changes, workspace impact and saved-setting warnings.
3. Apply with `agent-flow configure --all --org example`. This generates fresh proposals. Valid changes publish independently with [backups and retry evidence](storage-modes.md#catalog-run-storage). Unresolved choices or invalid saved requirements block publication for that repository. Each `unresolved_decision` error identifies a schema field or table to confirm. Unrecognized or unsafe decision text is withheld. Correct these choices before retrying.
4. Retry with `agent-flow configure --all --org example --retry-failed`. The command announces the selected run and repositories on stderr. Only failures from the latest matching actual configure run, including a retry, get fresh clones and proposals. Filter order and duplicates do not matter. Omit filters only to match an unfiltered run. A successful latest run yields an empty success. Use `--retry-failed RUN-ID` to select an older matching actual run. Missing, mismatched and unreadable reports fail before work starts.

Automation places the work-home selector after `agent`. Use `agent-flow agent --home PATH config audit --all` and `agent-flow agent --home PATH configure --all` with the same filters and run options as the operator commands. Omit `--home PATH` to use the configured work home. Progress goes to stderr. Normal output and saved run reports omit provider transcripts and configuration values in diffs. Diagnostics identify affected settings, paths and headings. Treat paths, configuration files and backups as private. Stdout holds one JSON object. Version 1 supplies integer `schema_version`, `operation`, boolean `dry_run` and `ok`, `run_id`, `retry_of`, `results`, `totals` and run-wide `errors`. Started reports also include `filters` with sorted, deduplicated `org` and `repo` arrays. Only success exits zero. Failed selection returns null IDs, zero totals and no results. Every started operation gets a distinct ID, including previews, audits and empty retries.

Each result includes `repository`, `trunk`, `revision`, `registered`, `embedded`, `status`, `diff`, `backup`, `impact`, `coverage`, `findings` and `errors`. Unavailable revisions, diffs and backups are null. Totals include `selected` and counts for every status, including zeros. An actual run reports `applied` or `unchanged`, a preview reports `validated`, an audit reports `audited`, and any blocked or incomplete project reports `failed`. Diagnostics carry string `code`, `phase` and `message`. Coverage retains known rows with `path`, `scope` and `status` of `mapped`, `excluded`, `unmapped` or `uninspected`. If trunk cannot be read, coverage is empty and the error explains the failed stage.

## Commit and publish

When `agent-flow agent commit-and-publish` confirms an existing or newly created PR for the published commit, it reports the repository, branch, created or existing status, PR number and URL. Pushing new commits updates the head of an existing PR. The command preserves its title, description, destination repository and branch, and draft status, including for a PR targeting a fork parent. If there is no open PR and the branch has the same file tree as catalog trunk, the command skips creation and has no PR number or URL to report.

Automatic creation requires an active implementation and a fresh implementation review. The agent runs local checks before publishing or retrying PR creation. Failed or stale checks must pass on the current work before either action, even with fresh review. The publisher enforces implementation-review freshness. It neither records nor verifies whether local checks ran or passed. The agent records those results as described in the [testing checklist](testing.md#review-checklist).

When a managed brief is active, its review governs both the push and PR creation, even when `--target` supplies a different conflict-resolution objective. Without a managed brief, pass `--target` with the freshly reviewed Markdown copy of the objective in the current workflow directory to enable creation. See [Briefs and execution attempts](storage-modes.md#briefs-and-execution-attempts) for the original ad hoc request and [Workflow](external-review.md#workflow) for publication and activity logging.

A push or retry is standalone when there is neither an active managed brief nor an explicit ad hoc target. It can report an existing PR but never creates one. The existing push checks still apply. In particular, omitting `--target` does not bypass a stale implementation review record for a pending push. An already-published standalone head needs no new review when there is nothing to push.

During implementation, with no open PR and changes beyond catalog trunk, the command tries to open a non-draft GitHub PR in the published repository targeting its catalog trunk. The latest commit subject supplies the title and the description lists commit subjects beyond trunk. If the previous PR closes during a push, the agent command rechecks catalog trunk before opening a replacement. If the command cannot fetch or verify trunk, it keeps the successful push, skips the PR write and warns the agent to retry with the original options. If the refreshed trunk tip is not an ancestor of the published commit, the command preserves the push and warns that catch-up, verification and review are needed before creation. An identical file tree on an integrated trunk is an ordinary skip. Operator publication and standalone catch-up never open PRs.

PR creation uses the current GitHub CLI credentials. After a failed or uncertain write, the command checks GitHub again. If it confirms a matching open PR at the published commit, it reports that PR as existing. If it cannot confirm a matching PR, it warns, preserves the successful publication and continues with subsequent members. This warning alone leaves the exit status successful. Check the branch on GitHub and retry the same agent command with all original options after restoring access. It checks for an existing PR again and can create a missing PR for an already-published, verified head without another push.

`agent-flow agent catch-up` uses the agent publication permission and branch restrictions below. Starting with a clean checkout, it checks the remote feature branch and the open pull request's destination, including a fork's destination repository. A confirmed absence of an open PR selects catalog trunk. An ambiguous PR or failed lookup during reconciliation stops both catch-up and publication before any push or PR creation. A later PR warning after a successful push preserves that push. In a workspace, both commands check every writable member before pushing any member.

Catch-up fast-forwards a feature branch that is behind. For divergent feature histories, Codex (`gpt-6.2-sol`, medium) reconciles both sides, including clean textual merges. For a PR base or trunk with new commits, agent-flow creates a two-parent merge and calls Codex for conflicts. The resolver preserves compatible changes and explains its best judgment on competing intentions. Agent-flow prepares merges in a temporary worktree. A failed resolution leaves the caller at the last completed local step.

Agent publication commits pending work or reuses existing local commits. The publisher checks review freshness after local commits and reconciliation. Stealth and workspace reviews include commit IDs, so creating a local commit can require another round of checks and review before any push or PR creation. If unstaged work remains after committing the staged selection, clean up the remaining files and retry. Any catch-up that advances HEAD holds pending pushes. Review the updated code and call the command again. During implementation, rerun verification and independent implementation review against the same target. The activity log records completed local steps and pushes, including progress before a later failure.

`agent-flow agent commit-and-publish` requires a matching repository entry. Listed repositories allow it by default. Set `agent_commit = false` in a repository's table to disable it. The agent command always refuses the trunk and protected branches, and accepts no `--force`. Publishing requires the selected remote’s effective fetch URL and every push URL to identify the catalog repository. This keeps retries and the follow-up watch on the published branch. In a workspace, all writable members must pass preflight before staging begins. Standalone commits are an operator action.

`agent-flow commit` is an operator command. It commits the staged diff or stages all changes from the root when the index is empty. Codex generates one subject from the staged changes with the Luna model and low effort. The command checks the index and HEAD again after generation. A detached HEAD, empty diff, or failed subject generation prevents a commit.

`agent-flow catch-up` reconciles a clean listed checkout locally. `agent-flow commit-and-publish` commits any selected work first, then performs the same catch-up. A stable branch with unpublished commits can be published from a clean checkout. Both commands permit human operations when `agent_commit = false`. On protected branches, including trunk, pass `--force`. On trunk, only its remote counterpart is integrated. Other protected branches use the same PR destination or catalog trunk selection as feature branches. Publishing uses the configured branch remote or the sole remote and sets the upstream to the same-named branch.

If any writable member advances during catch-up, inspect the updated heads before running the publisher again. Each retry checks the remote again. During an active implementation, human retries can publish after inspection and leave the gate stale. Agent publication requires checks and fresh independent review against the active brief, even when an explicit `--target` guides conflict resolution. The protection override applies only to branch selection. Explicit catch-up requires a catalog entry.

Outside a workspace, the operator command in an unlisted repository uses the same push as `dot-commit-and-publish`, `git -c push.autoSetupRemote=true push`. This applies when the catalog is missing or omits the repository. Git applies its configured remote and refspecs, including force, deletion and mirror settings. The command's `--force` option has no effect in this mode.

## Local clones

Both operator and agent workspace create and add initialize submodules recursively in every new changed and reference clone at the revisions recorded by Git. Ensure access to nested repositories before setup. A submodule failure reports the affected member and the underlying Git error, then rolls back the failed operation. Existing clones, including references being promoted, receive no submodule update.

Set `workspace_root` in the user settings file or export `AGENT_FLOW_WORKSPACE_ROOT`. The environment variable takes precedence. To keep checkouts in the work home, use the absolute path to its `workspaces/` directory. Each workspace then has its own `clones/<repository>/` directories and a generated `.gitignore` containing `/clones/`. The workspace record, briefs, and execution history sit alongside `clones/` and can be versioned. Deletion and garbage collection remove the clones and preserve those records. You can also use an absolute clone root outside the work home and any Git checkout; that layout stores clones at `<root>/<id>/<repository>/`. Existing workspaces continue using their machine-local clone bindings.

```sh
agent-flow workspace create password-verification --repo example/api --reference example/library
agent-flow workspace add password-verification --repo example/library
agent-flow workspace list --json
```

Create and add clone each new member from GitHub using SSH. Changed members use `feature/<id>` by default, based on their individual remote trunks. References stay on their trunks. Adding an existing reference with `--repo` promotes it from its current trunk and preserves local edits. New branches must be unprotected and absent from the remote. Agents can use `agent-flow agent workspace create` and `agent-flow agent workspace add`.

Inside a workspace, the operator commit commands preflight every changed member before staging anything. Each must still be listed in the catalog and checked out on the recorded workspace branch. References are skipped. Publishing starts only after the commit phase succeeds. A retry can publish commits left local by an earlier failure.

Use `workspace list --all` to include workspaces that have a record without local clones. `workspace delete <id>` keeps portable work records and removes local clones and bindings. It checks every clone for uncommitted changes, untracked files, stashes, and commits on a local branch, a detached HEAD or a tag that are absent from the clone's remote-tracking branches. These checks include nested submodule checkouts. A missing or unverifiable submodule checkout blocks automatic cleanup and ordinary deletion. The checks use local information from cloning and pushing, so a fetched tag that no remote branch contains also counts. Ignored files are removed, and the result reports how many clones held any. `--force` overrides the deletion checks.

`workspace gc` checks the recorded branch and its pull request for each changed member. Apply with `workspace gc --apply`. A workspace is collectable when it is safe to delete, all changed members are on the workspace branch and are merged or untouched, and at least one is merged at the exact local tip. Off-branch members, unknown states, work in review, unmerged changes, empty workspaces and reference-only workspaces are kept. Use `--json` for member states, pull requests, deletion findings and the workspace verdict.

## Clarify and implement

Run the workflow inside the workspace directory or any member clone. From elsewhere, put `--workspace <id>` after `agent` or before an operator command.

```sh
agent-flow agent --workspace password-verification clarify "Add password verification"
agent-flow agent --workspace password-verification validate brief 0001
agent-flow agent --workspace password-verification implement 0001
```

The workspace shares one brief store, execution, workbook and pair of review gates. Each member supplies its live embedded or stealth configuration, with embedded configuration taking precedence. Read every member's repository instructions. Reviews still inspect members without configuration and report the missing guidance. `discover` and `status --explain` show where the workspace and its member configuration came from. `paths` lists clone directories under `member:<name>`.

Write shared behavior in the main brief sections. Under `Member Changes`, give each affected member a subsection with its local contract and verification. Include a numbered `Landing Order` when two or more changed members have subsections, with each member listed once in merge and release order. If a contract changes across a declared dependency or deployment relationship, use the sibling clone paths provided in the prompt to verify that contract.

An implementation gate covers every member, including references. It tracks member source files, checked-out branches, HEADs, configuration, catalog trunks and protection, and declared relationships. For a member with an embedded `agent-flow.config`, its own `changes/` workflow directory is outside the workspace's review and file fingerprint. Editing files there leaves the gate fresh, and a file there cannot be named as a workspace implementation, review or gate target. A commit still changes the member's HEAD. In any other member, `changes/` is ordinary source. Adding or promoting a member also invalidates the brief review.

To select a member's own project, run from that clone and pass `--mode embedded`, `--mode stealth` or `--config`. Standalone testing, architecture, design and behavior workflows require this repository scope. [Documentation map inspection and standalone documentation review](documentation-map.md) also require a selected member and reject workspace-root invocation. Implementation and alignment reviews support workspace scope.

Workspace `finish` completes the attempt after a fresh implementation review. Run `close <brief>` to mark the brief done. Both preserve the clones.

Once changed members have local commits beyond trunk, `agent-flow agent watch` follows their branches on GitHub and returns one schema-3 report. [External review](external-review.md) describes the member summaries, retries and timeout.
