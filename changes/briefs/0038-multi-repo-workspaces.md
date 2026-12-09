---
id: 0038-multi-repo-workspaces
sequence: 38
slug: multi-repo-workspaces
status: todo
created_at: 2026-11-30T10:45:17+01:00
started_at: 2026-12-01T08:41:54+01:00
finished_at:
branch: workspaces
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Make work that spans several repositories as easy as work in one. An operator creates a workspace for an endeavour: every included repository is cloned, the ones that will change are put on a new branch started from their trunk, and the clarify and implement loop works across all of them the way it works across the components of a monorepo. The operator also needs commands to commit and publish across the workspace, guarded against committing on or pushing a trunk branch by accident, and to delete workspaces by hand or have agent-flow decide which finished ones to remove.

## Desired Behavior

A workspace is one piece of work across several repositories: one Change Brief, one execution, one workbook and one pair of review gates, with a separate clone of each member repository. It lets one brief describe a change such as "add Cognito password verification" that touches a library, the API consuming it and the infrastructure deploying it, and lets one implementation session and one review cover all three. Single-repository workflows are unchanged.

**Repository catalog.** A user-level file, `repos.toml`, declares the organizations and repositories the operator works with: each repository's trunk branch, its protected branch patterns, and how repositories relate (`depends_on`, `deploys`). The operator's dotfiles own and synchronize this file. Agent-flow reads and validates it and never writes it. The relationships are declared by hand; agent-flow does not parse dependency manifests.

**Members.** A workspace has changed members and reference members. A changed member is on the workspace branch and may be modified, committed and pushed. A reference member is cloned at its trunk for context and is not committed or pushed by agent-flow. Members are identified by repository name.

**Computed configuration.** A workspace stores only what no repository knows: its ID, branch, members and their roles. Flavor, canonical documents and test-review checklists are read from each member's own agent-flow configuration every time, whether that is an embedded `agent-flow.config` in the clone or a stealth registration matched by remote. Nothing is copied into the workspace, so a member's configuration change takes effect at once. A member with no agent-flow configuration is still usable: it contributes its repository instructions and no flavor guidance, and reviews disclose that limitation instead of skipping it.

**Lifecycle commands.** `workspace create` clones the members and creates the branch. `workspace list` shows each workspace with its branch, members, last activity and whether it could be deleted safely. `workspace delete` removes the clones and machine-local bindings while keeping the brief, execution records and workbook; it refuses when a clone holds work that exists nowhere else, unless forced. `workspace gc` reports which workspaces are finished and, when asked to apply, deletes exactly those.

**Commit and publish.** `agent-flow commit` behaves like the dotfiles `dot-commit` helper: when nothing is staged it stages everything, generates a one-line subject from the staged diff, and commits. `agent-flow commit-and-publish` then pushes, setting an upstream for a new branch. Inside a workspace both act on every changed member that has changes, with one subject per member. Outside a workspace both work in any Git repository. In a repository that `repos.toml` does not list, they behave exactly like the dotfiles helpers, with no guard. In a listed repository and for every workspace member, both refuse on a trunk or protected branch before committing anything unless the operator passes `--force`, and publishing pushes to the branch of the same name.

**Briefs and the loop.** From anywhere inside a workspace, discovery, clarification, implementation, validation, brief review, implementation review, alignment review and gate commands resolve the workspace instead of the member's own project. Workspace briefs live in the work home. A brief uses the shared sections for behavior that crosses repositories, a `Member Changes` section with a subsection per affected member, and a `Landing Order` section stating the order in which member changes must merge and release. The implementation gate covers every member and every member's configuration, so a change in any member, or in a member's embedded or externally stored agent-flow configuration, or in the catalog's trunk, protected patterns or edges for a member, makes the review stale.

**Sibling verification.** Agent-flow tells the agent which members depend on which, using the catalog, and where each sibling clone is. It does not install anything or alter environments. A brief that changes a contract between two members states how that contract is verified against the sibling clone and not against the released dependency.

**External review.** `agent-flow agent watch` in a workspace follows the workspace branch of every changed member and returns one report covering all of them.

**Starting from a conversation.** A user talking to an agent can ask for a brief to be clarified in a workspace. The agent states the workspace ID, members and roles, creates the workspace, and runs the clarification loop in it without the session changing directory; implementation later continues in the same workspace. The two existing skills cover this; there is no workspace skill.

**Who may change Git.** Agents may create a workspace and add members to one, because that only makes new clones and new branches. `workspace delete`, `workspace gc --apply`, `commit` and `commit-and-publish` are operator commands that agents cannot run.

## Critical Contact Surfaces

### configuration

**Catalog author (the operator, through dotfiles).** They write `~/.config/agent-flow/repos.toml`; `AGENT_FLOW_REPOS_CONFIG` selects another path. Agent-flow never creates or modifies the file.

```toml
schema_version = 1

[orgs.qucit]
trunk = "develop"
protected = ["main", "master", "release/*"]

[orgs.kardaj]
trunk = "main"

[repos."qucit/flask-auth"]

[repos."qucit/auth-api"]
trunk = "master"
depends_on = ["qucit/flask-auth"]

[repos."qucit/qucit-infra"]
deploys = ["qucit/auth-api"]
```

- `schema_version`: required integer `1`.
- `[orgs.<owner>]`: one table per GitHub owner.
  - `trunk`: required branch name; the default trunk for the owner's repositories.
  - `protected`: optional list of branch-name patterns. A pattern must match the whole branch name, case-sensitively. `*` matches any run of characters including `/`, `?` matches one character, and every other character matches itself. So `release/*` protects both *release/8.4* and *release/8.4/hotfix* and does not protect *Release/8.4* or *release*. The trunk is always protected whether or not it is listed.
- `[repos."<owner>/<name>"]`: one table per repository, keyed as it appears on `github.com`. The owner must have an `orgs` table.
  - `trunk`: optional override of the owner's trunk.
  - `protected`: optional list that replaces the owner's patterns for this repository. The repository's trunk remains protected.
  - `depends_on`: optional list of repository keys this repository consumes as a dependency.
  - `deploys`: optional list of repository keys this repository deploys.

Invalid content fails any command that needs the catalog, before it changes anything, naming the file and the offending table and key. Invalid content means: an unsupported `schema_version`, an unknown key, a wrong value type, an empty branch name or pattern, a repository whose owner has no `orgs` table, an edge to an undeclared repository, an edge from a repository to itself, or a cycle across `depends_on` and `deploys` edges.

A missing file is not an error for existing single-repository workflows. Workspace commands fail with a message naming the expected path. Outside a workspace, `commit` and `commit-and-publish` do not need the file: without it every repository is unlisted and gets the unguarded behavior. A file that exists but is invalid fails both commands.

**Operator, machine settings.** `workspace_root` in the user settings file is the absolute directory under which workspace clones are created, one subdirectory per workspace. The settings file is found by the existing resolution: `~/.config/agent-flow/settings.toml`, or the path in `AGENT_FLOW_USER_CONFIG`. The `AGENT_FLOW_WORKSPACE_ROOT` environment variable takes precedence over the setting. There is no default. `workspace create` fails with instructions when neither is set, or the value is not absolute, or it resolves, after following symbolic links, to a location inside the work home or inside a Git checkout. Workspace commands also need a work home, resolved by the existing precedence.

### public_api

**Workspace commands.** `workspace create` and `workspace add` are also available to agents as `agent-flow agent workspace create` and `agent-flow agent workspace add`, with the same arguments, checks and output. The other commands in this list are operator-only and have no `agent` equivalent.

- `agent-flow workspace create <id> [--repo <owner/name>...] [--reference <owner/name>...] [--branch <name>]`
  - `<id>` matches `[A-Za-z0-9][A-Za-z0-9._-]*`, at most 64 characters. At least one repository is required, as `--repo` or `--reference`; a workspace may consist of reference members only. A repository cannot be both changed and reference.
  - The branch defaults to `feature/<id>`, so workspaces get distinct branches without any check against other workspaces. `--branch` replaces the whole name. The same branch name is used in every changed member.
  - Each repository is cloned over SSH from `github.com` into `<workspace_root>/<id>/<name>`. Changed members get the branch created from the remote trunk and checked out. Reference members are left on their trunk.
  - On success it prints the workspace path, each member with its role, branch and trunk, and, as a hint, any catalog neighbour of a member that was not included. It never prompts.
  - It fails before cloning anything when the catalog or settings are invalid, a repository is not in the catalog, the ID already has a record or a directory, the branch name is protected for any changed member, or two members would share a directory name.
  - It fails after cloning when a clone fails or the branch already exists on a changed member's remote. In either case it removes everything it created and writes no record.
- `agent-flow workspace add <id> [--repo <owner/name>...] [--reference <owner/name>...]`
  - Adds members to an existing workspace that has clones on this machine. A new `--repo` is cloned and put on the workspace branch created from its trunk; a new `--reference` is cloned at its trunk. Naming an existing reference member with `--repo` promotes it: the workspace branch is created in its clone from the clone's current trunk commit and checked out, keeping any local changes.
  - It fails before changing anything when a repository is not in the catalog, is already a changed member, would share a directory name, has a protected workspace branch name, or when a promotion's clone is not on its trunk. A clone failure or a branch that already exists on the remote removes what this invocation created and leaves the workspace as it was.
  - Changed members are never demoted or removed.
- `agent-flow workspace list [--all] [--json]`
  - Lists workspaces that have clones on this machine: ID, branch, each member with its role, the time of the most recent commit or file change, and a deletion status of `safe` or `unsafe` with the reasons. `--all` adds workspaces that have only records. It makes no network request.
- `agent-flow workspace delete <id> [--force]`
  - Removes the workspace's clone directory and machine-local bindings. Briefs, execution records and workbooks in the work home are kept. Gate records, watch state and checkout bindings are machine-local and tied to these clones, as in stealth mode; they are removed with the clones. An execution that is active is marked abandoned; a finished one is left as it is.
  - Before deleting anything it inspects every member, including reference members, and refuses when any has uncommitted or untracked changes, commits that are not on its remote (including a branch with no upstream), a stash, or another local branch with commits that are not on its remote. A commit counts as on the remote when it is reachable from one of the clone's remote-tracking branches, which record the remote as of this clone's creation and its own pushes. No network request is made, so a remote branch deleted or rewritten elsewhere since then is not detected. The refusal lists every finding per member.
  - `--force` prints the same list and deletes anyway.
  - Files ignored by Git are deleted without blocking; the output says how many members had ignored files.
  - A workspace whose clone directory is already gone has its bindings cleared and reports that.
- `agent-flow workspace gc [--apply] [--json]`
  - Without `--apply` it only reports. For each workspace with clones on this machine it prints one verdict, and one state per changed member with its pull request when there is one.
  - Every state is evaluated for the workspace's recorded branch in that member's clone, and its pull request is looked up by that branch name, whatever branch is checked out.
  - Member states: `off branch` (the member is checked out on any other branch or on a detached HEAD), `merged` (a merged pull request whose head is the member's current branch tip), `untouched` (no commits beyond its trunk), `in review` (an open pull request), `rejected upstream` (a pull request closed without merging), `unpublished` (commits beyond trunk and no pull request), `ahead of merge` (the tip differs from its merged pull request's head), and `unknown` (pull request state could not be read).
  - The workspace verdict is the first of these that applies, in this order:
    1. `unsafe`: the workspace fails the `delete` checks.
    2. `off branch`: any changed member is `off branch`.
    3. `unknown`: any changed member is `unknown`.
    4. `in review`: any changed member is `in review`.
    5. `ahead of merge`: any changed member is `ahead of merge`.
    6. `unpublished`: any changed member is `unpublished`.
    7. `rejected upstream`: any changed member is `rejected upstream`.
    8. `reference only`: there is no changed member.
    9. `empty`: every changed member is `untouched`.
    10. `collectable`: otherwise, which means every changed member is `merged` or `untouched` and at least one is `merged`.
  - The order decides only which verdict is shown; every member state and every `delete` finding is still listed.
  - `--apply` deletes the `collectable` workspaces exactly as `delete` without `--force` would, then prints the same report with what was deleted. Nothing else is ever deleted, and age is never a criterion.
- `agent-flow commit [--force]`
  - In a single repository: when nothing is staged it stages all changes from the repository root; it fails when there is still nothing to commit. It generates a subject of one nonempty line of at most 72 characters from the staged diff, prints it, and commits with it. It refuses on a detached HEAD. When the repository is listed in the catalog and the current branch is its trunk or matches a protected pattern, it refuses before staging or committing anything and names the repository, the branch and the rule; `--force` overrides this refusal and nothing else. If the staged content or `HEAD` changes while the subject is generated, it fails without committing.
  - In a workspace, from any directory inside it: it first checks every changed member and fails without touching any when a changed member is on a branch other than the workspace branch, on a detached HEAD, on a protected branch without `--force`, or no longer listed in the catalog, which `--force` does not override because the member's protected branches cannot be determined. It then commits each changed member that has changes, one generated subject per member, and prints a line per member: committed with its subject, or nothing to commit. Reference members are never committed; one with local changes is reported and skipped.
  - A failure in one member after others were committed leaves those commits in place and exits nonzero with a per-member outcome. Running the command again commits the remaining members.
- `agent-flow commit-and-publish [--force]`
  - Does what `commit` does, then pushes. It never force-pushes. A workspace member with no new changes but with unpushed commits is still pushed.
  - In a workspace it works in two phases: every member is committed first, and pushing starts only when no commit failed. When a commit fails in any member, nothing is pushed from any member, including members committed earlier in this run and members that only had unpushed commits; the commits already made stay local and the command exits nonzero with a per-member outcome. Running it again commits the remaining members and then pushes all of them.
  - In an unlisted repository outside a workspace it pushes as `dot-commit-and-publish` does: an ordinary push using the repository's configured remote and push settings, with an upstream set automatically for a new branch. No guard applies and `--force` has no effect.
  - In a listed repository, and for every changed workspace member, it pushes to the branch of the same name on that branch's remote, naming the remote and destination explicitly and recording it as the upstream. The remote is the branch's configured remote, otherwise the only remote; several remotes with none configured is a refusal.
  - For a listed repository or workspace member, before committing anything, it refuses when the branch has a configured upstream whose branch name differs from the local branch name, or when the branch, which is also the push destination, is the trunk or matches a protected pattern. `--force` overrides only the second of these, in which case the protected branch is committed and pushed normally. A workspace member that is no longer listed in the catalog is refused, with or without `--force`. The refusal names the repository, the branch and the rule.
  - When a push fails, the commit stays local, the remaining members are still attempted, and the command exits nonzero with a per-member outcome.

**Workspace-aware existing commands.** A CLI user or agent running these from the workspace directory or any directory inside a member gets the workspace's brief store, execution and gates: `discover`, `status`, `paths`, `new`, `clarify`, `implement`, `validate brief`, `review brief`, `review implementation`, `alignment-review`, `gate`, `execution`, `finish`, `close`, `prompt` and `watch`, in their root and `agent` forms. An explicit `--mode embedded`, `--mode stealth` or `--config` selects the member's own project instead.

`--workspace <id>` selects a workspace from any directory, given as a root option or after the `agent` group like the existing storage options. It fails when the workspace has no clones on this machine or is combined with `--mode`, `--config` or `--execution` for another project. Next-step commands printed by the workflow carry the selection forward, as they do for storage options today.

- `discover` and `status` report the workspace ID, branch, and each member's role, repository key, directory, trunk, flavor or `null`, and where its configuration came from (`embedded`, `stealth` or `none`).
- `paths` keeps the workflow paths and adds each member's directory under a `member:<name>` key.
- Lifecycle semantics match stealth mode: `implement` creates an execution with a snapshot of the reviewed brief, `finish` requires a fresh implementation gate and completes the execution, and `close` marks the brief done. None of them deletes the workspace.
- `testing-review`, `architecture-review`, `design-review` and `behaviors` are not workspace-aware. Run inside a workspace without an explicit mode they fail before launching a provider and explain how to select the member's own project.

**Skill users.** `clarify-brief` and `implement-brief` keep their names, invocation and single-repository behavior.

- When the user asks `clarify-brief` for a workspace, the agent reads the catalog from `agent discover`, states the workspace ID, changed members and reference members, runs `agent workspace create`, then runs `agent --workspace <id> clarify` with the request and follows the loop. It proceeds without asking when the user named the repositories and asks first when it inferred them. A named workspace with clones on this machine is used; a named one with no record is created with that ID; with no name the agent proposes an ID. A named workspace that has a record but no clones on this machine cannot be used or recreated: the agent reports that and stops.
- `implement-brief` uses the workspace already selected in the conversation, the one named in the request, or the one containing the working directory.
- When a single-repository clarification or implementation finds that the change must modify another repository, the agent tells the user and asks whether to move the work to a workspace. It does not create one unprompted. Inside a workspace, when a missing repository or a reference member must change, the agent states what it will add and runs `agent workspace add` under the same named-or-inferred rule.
- `agent discover` reports, when a catalog is present, the current repository's catalog key, trunk and neighbours, and the list of catalog repositories, so an agent can choose members without reading the catalog file.

**Brief authors.** A workspace brief has the generic shared sections, the same set a component-aware monorepo brief uses, plus two more. No member's flavor adds top-level sections: a workspace containing an app member does not gain the single-app `Current Behavior`, `Copy`, `Design And Layout` or `User Flows` sections. Each member's flavor guidance applies inside that member's subsection, and the brief's frontmatter records no single project flavor.

- `Member Changes` is always present in a workspace brief. It holds a `### <member name>` subsection for each affected member, with its local behavior, compatibility requirements, acceptance criteria and focused verification. A subsection naming something that is not a member fails validation, as does a missing `Member Changes` heading. A reference member can have a short impact note and no changes. A brief that affects no member specifically leaves the section without subsections.
- `Landing Order` is required when the brief has subsections for two or more changed members. It is a numbered list in which each of those members appears exactly once. Each item starts with the member name; any text after it, such as a release or version bump, is free. Validation fails, naming the problem, when the section is missing, when a changed member with a subsection is absent from the list, when a member appears twice, or when an item names something that is not a changed member with a subsection. Whether the order is correct is judged by the brief reviewer, not by validation.
- The available contact surfaces are the union of the members' enabled surfaces in member order. When no member contributes any, every supported surface is available.

### external_integrations

**Git, for the operator.** The lifecycle and commit commands clone, create branches, stage, commit and push using the installed `git` and the operator's existing SSH and Git configuration. Agent-flow creates and checks out a branch in exactly two situations: `workspace create` and `workspace add` put a newly cloned changed member on the workspace branch, and `workspace add` puts a promoted reference member on it. Apart from those, it never switches or creates branches in a clone and never fetches in one. For a catalogued repository and for every workspace member it never force-pushes and never deletes a remote branch; in a repository the catalog does not list, the plain push honours that repository's own Git push settings, exactly as the dotfiles helper does. A Git failure is reported with Git's own message and the repository it concerns. The guard in `commit-and-publish` is evaluated from local Git state and the catalog without a network request.

**GitHub, for the operator running `gc` and the agent running `watch`.** Both use the installed, authenticated `gh`, as `watch` does today, and look up a member's pull request by its head branch: an open pull request wins, otherwise the most recently updated one. Nothing stores pull request numbers. When `gh` is missing, unauthenticated, rate limited or returns an error for a member, `gc` reports that workspace as `unknown` and keeps it. Agent-flow does not create pull requests.

**Subject generation, for the operator.** `commit` runs Codex read-only and ephemeral with a package-default model and effort matching `dot-commit` (Luna, low effort), using the provider environment from user settings. The diff is passed as data. An invalid answer is retried up to four attempts in total; a provider failure or four invalid answers fail the command without a commit for that repository. A large diff is summarized by file inventory and truncated excerpts, as `dot-commit` does.

**Workspace watch, for the owner agent.** In a workspace, `agent-flow agent watch` applies the existing single-branch rules to each changed member that has commits beyond its trunk. When there is no such member, including in a reference-only workspace, it fails at once with `watch_failed` saying that no member has work to watch. It exits with one report as soon as either of two conditions holds: a followed member's pull request is merged or closed, in which case members that still have a new head pending appear as `null` and are reported by a later watch; or no followed member has a new head still pending and at least one has an outcome. The report is one object:

- `schema_version`: integer `3`.
- `workspace`: object with `id` and `branch` strings.
- `timed_out`: boolean, always present.
- `members`: array with one entry per followed member, in workspace order.
  - `member`: string, the member's directory name.
  - `repository`: string, the `owner/name` catalog key.
  - `summary`: that member's report object exactly as a single-repository watch prints it under schema 2, or `null` when the member has nothing to report.

The six-hour limit applies to the whole watch; on reaching it `timed_out` is `true` and every `summary` is `null`. A transient GitHub failure delays the report and is shown on stderr; nothing is reported or recorded for any member while one is failing. A failure that persists, or any other failed required read, ends the watch: the whole watch fails with the existing `watch_failed` error naming that member, prints no report and records no head or cursor for any member, so an unread member is never presented as having no feedback. Single-repository reports keep their schema. The same retry rule applies to a single-repository watch, which today fails on the first transient error.

### observability

**Operator.** `workspace list` and `workspace gc` are where they see why a workspace is kept: every non-collectable verdict and every `unsafe` status carries its reasons per member. With `--json` both print the object specified below. `status --explain` and `discover` show that a workspace was selected and why, including the workspace root that matched and the catalog path in use. Catalog errors always name the file path, so a machine where dotfiles has not synchronized is distinguishable from a malformed file.

`workspace list --json` and `workspace gc --json` print one object:

- `schema_version`: integer `1`.
- `workspaces`: array, one object per workspace, ordered by ID.
  - `id`: string.
  - `branch`: string, the recorded workspace branch.
  - `path`: absolute clone directory, or `null` for a record-only workspace shown by `list --all`.
  - `last_activity`: ISO 8601 timestamp of the most recent commit or file change, or `null` when there are no clones.
  - `deletion`: object, or `null` when there are no clones.
    - `status`: `"safe"` or `"unsafe"`.
    - `reasons`: array of strings; empty when safe.
  - `members`: array in workspace order.
    - `name`: string, the member's directory name.
    - `repository`: string, the `owner/name` catalog key.
    - `role`: `"changed"` or `"reference"`.
    - `path`: absolute clone path, or `null` when there are no clones.
    - `findings`: array of strings, this member's `delete` findings; empty when none.
    - `state` (`gc` only): for a changed member one of `"off branch"`, `"merged"`, `"untouched"`, `"in review"`, `"rejected upstream"`, `"unpublished"`, `"ahead of merge"`, `"unknown"`; `null` for a reference member.
    - `pull_request` (`gc` only): the pull request URL, or `null` when there is none or it could not be read.
  - `verdict` (`gc` only): one of the ten verdict names listed under `workspace gc`.
  - `reason` (`gc` only): string explaining the verdict.
  - `deleted` (`gc` only): boolean; `true` only for a workspace removed by this `--apply` run.

### packaging

**Harness importer (the operator's dotfiles).** They import the manifest exported by the installed package, as today, and get two user-invoked skills with the same names. After importing this version, an agent in their harness can create workspaces and add members but is refused the operator-only commands, with the same refusal message other operator commands give. To let a session started outside a workspace edit its clones, the importer sets `AGENT_FLOW_WORKSPACE_ROOT`; the manifest then grants write access to that directory. Without it, an agent that tries to create a workspace or edit a clone sees the operating system's permission error together with a message naming the variable, and nothing else changes. `AGENT_FLOW_REPOS_CONFIG` is optional. An importer that ignores both variables keeps today's single-repository behavior. The installed package gains no dependency.

## Context

- Stealth mode already stores a project's configuration, briefs and executions in the work home, keeps checkout bindings in machine-local state, and identifies projects by normalized Git remote. Workspace records follow the same split.
- Monorepo components already give one brief, one execution and one gate several scopes of flavor, canonical documents and checklists. A workspace applies that model to repositories instead of package directories.
- Before this change, the [storage modes guide](../../docs/storage-modes.md) described a workflow that never creates or switches Git branches. The [Git inspection adapter](../../agent_flow/adapters/git.py) is read-only. This change introduces the first commands that change Git state: workspace creation and member addition, available to operators and agents, and deletion, collection, commit and publish, available to operators only.
- `docs/monorepos.md` states that agent-flow keeps no dependency graph. That remains true inside a repository; the catalog's graph is between repositories and is declared by the operator.
- The motivating work was done by hand in the operator's work directory: three repositories on one branch for one change, a fresh clone for the next step, and a consumer pinned to its dependency's released branch, so the cross-repository contract was not exercised before merging.
- The dotfiles `dot-commit` and `dot-commit-and-publish` helpers define the single-repository commit behavior to match.

## Edge Cases

- A member has both an embedded `agent-flow.config` and a stealth registration: the embedded configuration is used, matching existing single-repository precedence. The member's own `changes/` directory is neither read nor modified by workspace commands.
- A member declares its own components: its component guidance is supplied under that member's scope. Brief subsections remain per member.
- The catalog changes after a workspace was created, including a changed member being removed from it: the workspace still loads; `commit` and `commit-and-publish` refuse for the whole workspace before committing anything, naming the member, until its entry is restored; other commands report the member's trunk as unknown where they need it. A reference member removed from the catalog blocks nothing.
- A changed member is switched to another branch by hand: `commit` and `commit-and-publish` refuse for the whole workspace, the implementation gate is stale, and `gc` reports the member as `off branch` and keeps the workspace even when the recorded branch's pull request merged. Switching the member back restores normal evaluation.
- A branch whose upstream has a different branch name is refused by `commit-and-publish`, because the push destination would not be the branch the guard evaluated.
- Two workspaces given the same `--branch` for the same repository are not detected; the second push is an ordinary non-fast-forward rejection reported for that member.
- A workspace record exists in the work home with no clones on this machine, for example after `delete` or on another machine: it appears only with `list --all`, and loop commands run from elsewhere do not select it.
- A changed member with no commits beyond trunk in an otherwise merged workspace does not prevent `collectable`. A workspace where no member has any commits is `empty` and kept, so a workspace created a minute ago is never collected.
- `gc --apply` re-runs the `delete` checks immediately before each deletion; a workspace that became unsafe since the report is kept and reported.
- Two commands acting on the same workspace at once are serialized with the existing local locks.
- A workspace with a single changed member is valid; its brief needs no `Landing Order`.
- A workspace with only reference members is valid. It records the branch name for later promotion but no clone is on it. Clarification and brief review work in it; `commit` and `commit-and-publish` report that there is nothing to commit and exit zero; `gc` reports `reference only` and never collects it; `delete` applies its usual checks. Promoting a member with `workspace add` makes it an ordinary workspace.
- A brief already drafted in a single repository is not moved when the work moves to a workspace; the request is clarified again there.
- Adding or promoting a member makes existing gates stale, because the set of members is part of what they cover.
- An agent in a sandbox that cannot write under the workspace root gets the clone or edit failure from the operating system; agent-flow reports it and points to `AGENT_FLOW_WORKSPACE_ROOT`.

## Behavioral Test Scenarios

All scenarios drive the installed CLI against real Git repositories in temporary directories, with local bare repositories standing in for `github.com` remotes, a stub `gh`, and provider stubs.

- Catalog: a valid file loads; each invalid condition listed under configuration fails a workspace command with the file, table and key named and no files created; a missing file leaves single-repository `status`, `clarify`, `commit` and `commit-and-publish` working while `workspace create` fails naming the expected path; an invalid file fails `commit` and `commit-and-publish`; the path override is honored. With `protected = ["release/*"]`, the guard refuses on *release/8.4* and *release/8.4/hotfix* and allows *Release/8.4*, *release* and *releases/8.4*.
- Create: two changed members and one reference member produce three clones, the branch in the changed members starting at each one's own trunk, the reference member on its trunk, a record in the work home and no workflow files inside any clone. Each refusal listed for `create` leaves no clone directory and no record, including a clone failure on the second member and a branch that already exists on a remote. A workspace created with `--reference` members only has every clone on its trunk and no workspace branch anywhere; in it `commit` exits zero reporting nothing to commit, `watch` fails saying no member has work to watch, and `gc --apply` reports `reference only` and leaves it; after `workspace add --repo` promotes one member, that clone is on the workspace branch. `create` with no repository at all is refused. A `workspace_root` that is a symbolic link resolving inside the work home, and one resolving inside a Git checkout, are each refused with nothing created. With the settings file relocated through `AGENT_FLOW_USER_CONFIG`, `workspace_root` is read from the relocated file; `AGENT_FLOW_WORKSPACE_ROOT` overrides it; with neither set `create` fails with instructions.
- Computed configuration: a workspace with one embedded member, one stealth-registered member and one unconfigured member reports the three provenances in `discover`; editing the embedded member's configuration changes the next rendered prompt without any workspace command. The rendered brief-review, implementation-review and alignment-review prompts list each configured member's canonical documents and checklist under that member's scope, show a document added to a member's configuration on the next render, and state for the unconfigured member that no flavor guidance or canonical documents are available; a member document that is configured but missing fails with the member named. Each member, including the unconfigured one, has an `AGENTS.md` with a distinctive rule; the rendered clarify, implement, brief-review and implementation-review prompts direct the agent to read and follow each member's repository instructions for work in that member and name each instruction file by path. With a further member that has no `AGENTS.md`, every command still succeeds, the prompts name the instruction files of the members that have one, and they state that this member has no repository instructions.
- Loop: from inside a member directory, `clarify` creates the brief in the work home, validation accepts a brief with `Member Changes` subsections for two changed members and a `Landing Order` listing both once, and rejects each of: a missing `Member Changes` heading, a subsection for an unknown name, a missing `Landing Order`, a `Landing Order` that omits one of the two members, one that lists a member twice, and one that names a reference member or an unknown name; in a workspace mixing a web-app member, a Python library member and an unconfigured member, the new brief has the generic sections and none of the single-app sections, validation does not require them, and the rendered prompts apply each member's flavor guidance under that member; `implement` activates one execution; rendered clarify, implement, brief-review and implementation-review prompts name every member, its role, trunk, flavor or its absence, and the declared edges between members. The clarify, implement and implementation-review prompts give each member's absolute clone path and, for each declared edge between two members, instruct that the contract be verified against the sibling clone at that path and not against the released dependency; the brief-review prompt asks whether a brief changing such a contract states that verification. A workspace with no declared edge between its members renders no such instruction.
- Gate: after a clean implementation review, changing a file in a second changed member, committing in it, changing a file in a reference member, editing a member's embedded configuration, or editing a stealth-registered member's external configuration each makes the gate stale. Changing a member's trunk, its protected patterns, or a `depends_on` or `deploys` edge that starts or ends at a member also makes it stale; adding an unrelated repository or organization to the catalog does not.
- Explicit mode: `--mode embedded` inside an embedded member selects that member's own project; the standalone practice reviews fail inside a workspace without it.
- Commit, single repository: nothing staged stages everything; pre-staged content is committed alone; nothing to commit fails; an invalid subject is retried and four invalid answers fail without a commit; staged content changed during generation fails without a commit.
- Commit, workspace: changes in two changed members produce two commits with different subjects; an unchanged member is reported as nothing to commit; a changed reference member is reported and not committed; a changed member on a different branch stops the command before any commit; a provider failure on the second member leaves the first commit and exits nonzero, and a rerun commits the second.
- Unlisted repository, outside a workspace: with no catalog file, and with a catalog that omits the repository, `commit` commits on `main` and `commit-and-publish` commits and pushes `main`; a new branch gains an upstream; the push follows the repository's own push settings; `--force` changes nothing.
- Protected-branch guard, listed repository: `commit` and `commit-and-publish` are each refused, with nothing staged and no commit created, on the trunk and on a branch matching a protected pattern; with `--force` `commit` commits there and `commit-and-publish` commits and pushes there without a force-push. `commit-and-publish` is refused, with no commit created and with or without `--force`, on a branch whose upstream has a different branch name and with several remotes and none configured. With Git push settings that would send a plain push to another branch, the remote still receives the commit on the same-named branch only. On an allowed new branch the remote receives the commit and the branch gains an upstream.
- Protected branch, workspace: after the catalog is changed so that the workspace branch matches a protected pattern for the second of two changed members that both have changes, `commit` and `commit-and-publish` are each refused naming that member, with no new commit and no changed index in either member; with `--force` both members are committed, and published by `commit-and-publish`, without a force-push. `--force` does not lift the refusal for a member on a different branch, on a detached HEAD, or removed from the catalog.
- Catalog removal, workspace: with a changed member removed from the catalog after creation, `commit` and `commit-and-publish` are each refused with no commit in any member, with and without `--force`; restoring the entry lets both succeed; a removed reference member does not block.
- Publish preflight, workspace: with two changed members that both have changes, when the second has an upstream with a different branch name, and separately when the second has several remotes and none configured, `commit-and-publish` is refused naming that member, and neither member has a new commit or a changed index.
- Publish, workspace: a rejected push in one member leaves its commit local, still pushes the other member and exits nonzero. When subject generation fails for the second of two changed members, the first member has its new commit locally, neither remote received anything, and the exit is nonzero with both outcomes listed; a rerun commits the second member and both remotes receive their commits.
- Delete: a clean, fully pushed workspace is removed while its brief, execution and workbook remain and its active execution becomes abandoned. Uncommitted changes, an untracked file, an unpushed commit, a branch without upstream, a stash and an extra unpushed local branch each cause a refusal that names the member and leaves everything in place; `--force` removes it. A dirty reference member also blocks. Ignored files do not block and are mentioned. After deletion the workspace's machine-local gate records, watch state and bindings are gone, and nothing under the work home was removed.
- GC: with the stub `gh` supplying each pull request state, every verdict in the list is produced and reported with its reason; `--apply` removes only the collectable workspace; a `gh` failure yields `unknown` and no deletion; a workspace that turns unsafe between report and deletion is kept. Each member state is reported per member. Overlapping conditions follow the order: an unsafe clone with an open pull request is `unsafe`; one member `in review` and another `rejected upstream` is `in review`; one member `merged` and another `unpublished` is `unpublished`; in each case both member states and all `delete` findings are listed. A workspace whose pull requests all merged, with one member checked out on another fully pushed branch, is `off branch` and survives `--apply`; after that member is switched back it is `collectable`. `gc --json` and `list --json` are asserted field by field against the specified shape: `schema_version`, every workspace and member field, each `state` and `verdict` value produced, `pull_request` as a URL and as `null`, `state` `null` for a reference member, `deleted` `true` only for the removed workspace, and `path`, `last_activity` and `deletion` `null` for a record-only workspace under `list --all`.
- Watch: with two changed members, the report waits while either has a pending new head, then carries both summaries under `members`; when one member's pull request is merged or closed while the other still has a pending new head, the report is returned at once with the pending member's entry `null`, and a later watch reports that member; a failed required GitHub read for one member yields `watch_failed` naming it, with no report and no recorded head or cursor for either member; single-repository output keeps its schema. Retry: with a fake clock, one, and four consecutive, transient failures for a member are followed by a normal report once reads succeed, with the reasons on stderr; a success between failures resets the count; five consecutive transient failures yield `watch_failed` naming the member and the last error; an authentication failure and a malformed response fail on the first poll. The same cases hold for a single-repository watch. The printed report is asserted against the schema-3 shape: `schema_version`, `workspace.id` and `workspace.branch`, `timed_out` `false` on a normal report and `true` with every `summary` `null` at the time limit, and each member's `member`, `repository` and `summary`, where a non-null `summary` equals what a single-repository watch prints for the same state.
- Add: a new changed member and a new reference member are cloned into an existing workspace; a reference member with a local edit is promoted onto the workspace branch with the edit preserved; each refusal leaves the workspace unchanged; a previously clean implementation gate becomes stale.
- Agent entry: `agent workspace create` followed by `agent --workspace <id> clarify` from an unrelated directory creates the brief in that workspace, and the rendered workflow's next-step commands include the selection; `agent workspace delete`, `agent workspace gc`, `agent commit` and `agent commit-and-publish` do not exist. `--workspace` with an unknown ID, with a record-only workspace, or with a conflicting mode fails, and `agent workspace create` with a record-only workspace's ID fails naming the existing record.
- Discover: with a catalog, a single-repository `agent discover` lists the repository's key, trunk, neighbours and the catalog repositories; without one those fields are absent and nothing fails.
- Skills and prompts: the exported skill bodies and the rendered single-repository clarify and implement prompts contain the workspace instructions described under public_api.
- Manifest: the exported manifest denies the root `workspace`, `commit` and `commit-and-publish` commands to agents, leaves `agent workspace create` and `agent workspace add` allowed, declares both variables and the workspace writable root, and exports exactly the two existing skill names with user-only invocation.

## Non-Goals

- A server, daemon or user interface.
- Git worktrees, a local mirror to speed up clones, or any clone sharing.
- Deriving the repository graph from dependency manifests, or checking the declared graph against them.
- Installing a sibling clone into another member's environment, or running member test suites.
- A dedicated workspace skill, moving an existing brief into a workspace, and demoting or removing members.
- Re-branching an existing workspace for a later step, adopting a branch that already exists on a remote, or recreating clones for an existing record on another machine.
- Creating pull requests, merging, deleting remote branches, fetching or rebasing.
- Per-organization provider homes or any other organization-scoped setting beyond trunk and protected branches.
- Hosts other than `github.com` and clone transports other than SSH.
- Workspace-aware testing, architecture, design and behaviors reviews.
- Writing or generating `repos.toml`, and changing the dotfiles helpers.

## Open Questions

None after three clarification rounds.

## Accepted Assumptions / Risks

- On 2026-11-30 the user decided in conversation: the catalog is a hand-declared user-level file owned and synchronized by dotfiles and only read by agent-flow; clones and not worktrees; workspace configuration is computed from member configuration; `workspace delete` and `workspace gc` as described; guarded `commit` and `commit-and-publish` modeled on the dotfiles helpers; a single brief for the whole change; no server.
- On 2026-11-30 the user approved all ten first-round recommendations: clones under a machine-local `workspace_root` outside the work home; unconfigured repositories allowed as changed members with a disclosed limitation; workspace briefs always in the work home, with a member's embedded configuration read for flavor and documents only; the branch derived from the workspace ID; a workspace never changing branch, with later steps as new workspaces; a guard on publishing (extended to `commit` in the fourth round); the `dot-commit` generator defaults; sibling linking as declared edges and paths without installation; explicit member selection with a printed neighbour hint; and the listed scope cuts.
- On 2026-11-30 the user approved all eight second-round recommendations: `workspace_root` without a default; the workspace winning discovery unless a mode is explicit; `create` failing when the branch already exists on a remote; a changed reference member reported and skipped by `commit`; the implementation gate covering reference members; `empty` workspaces never collected and `collectable` requiring a merged pull request; one schema-3 workspace `watch` report; and the standalone practice reviews remaining single-repository. The user also accepted the publish guard evaluating the push destination and catalog cycles being validation errors.
- In the third round on 2026-11-30 the user asked for agents to be able to set up a workspace and continue into clarification from a conversation, and approved: agents may run `workspace create` and `workspace add` while every other Git-changing command stays operator-only; a `--workspace <id>` selector usable from any directory; no new skill, with `clarify-brief` and `implement-brief` extended; the `AGENT_FLOW_WORKSPACE_ROOT` override and manifest writable root; the agent stating ID, members and roles and asking only when it inferred them; and asking before moving unprompted single-repository work to a workspace.
- In the fourth round on 2026-11-30, resolving the first independent review, the user decided: `commit` and `commit-and-publish` both refuse on a trunk or protected branch before committing, with `--force` as the override; no check for a branch shared between workspaces, with the branch defaulting to `feature/<id>` instead; and publishing to an explicit same-named destination that is checked against the guard, refusing a differently named upstream. The scope of `--force` (the protected-branch rule only) was stated to the user as the interpretation.
- In the fifth round on 2026-11-30 the user decided that outside a workspace, in a repository the catalog does not list, `commit` and `commit-and-publish` behave exactly like the dotfiles helpers with no guard, replacing the earlier refusal to publish from an unlisted repository. That refusal remains only for a workspace member later removed from the catalog.
- In the sixth round on 2026-11-30, resolving the second and third independent reviews, the user approved: `gc` reporting a state per member and a workspace verdict chosen by the fixed order above; protected patterns matching the whole name case-sensitively with `*` matching `/`; and a workspace `watch` failing as a whole with `watch_failed` when a required read fails for one member.
- In the seventh round on 2026-11-30, resolving the fourth independent review and a question from the user, the user approved: `watch` retrying transient GitHub failures on the next poll and failing after five consecutive failed polls for one member, in workspaces and in single repositories; workspace `commit` refusing as a whole, without a `--force` override, when a changed member is no longer in the catalog; and deletion safety judged from the clone's remote-tracking branches without a network request.
- In the eighth round on 2026-11-30, resolving the fifth independent review, the user approved: `gc` always evaluating the recorded workspace branch and its pull request, with a member checked out elsewhere reported as `off branch` and keeping the workspace.
- In the ninth round on 2026-11-30, resolving the sixth independent review, the user approved: catalog changes to a member's trunk, protected patterns or edges making the implementation gate stale while unrelated catalog edits do not; and the JSON shapes for `workspace list`, `workspace gc` and the schema-3 workspace watch report as specified.
- In the tenth round on 2026-11-30, resolving the seventh independent review, the user approved workspaces consisting of reference members only.
- In the eleventh round on 2026-11-30, resolving the tenth independent review, the user approved: workspace briefs using the generic section set with flavor guidance applied per member; and `Landing Order` as a numbered list in which every changed member with a subsection appears exactly once, with omissions, duplicates and unknown names rejected.
- In the twelfth round on 2026-11-30, resolving the twelfth independent review, the user approved workspace `commit-and-publish` pushing nothing unless every member committed, with commits already made left local.
- `workspace delete` can report a workspace as safe when its remote branch was deleted or rewritten elsewhere without merging after this clone's last push. `gc` is not affected, because it also requires a merged pull request read from GitHub.
- A repository missing from the catalog, including on a machine where dotfiles has not synchronized the file, has no protected-branch guard outside a workspace. This matches the dotfiles helpers and is accepted.
- A session started outside the workspace can edit the clones only when the harness grants write access to the workspace root. That grant depends on the importer setting `AGENT_FLOW_WORKSPACE_ROOT`, which is outside this repository.
- The declared graph can drift from the repositories' real dependencies. This is accepted for a small, known set of repositories.
- Commits and pushes across repositories are not atomic. A partial outcome is reported per member and the commands are safe to repeat.
- `gc` trusts GitHub's pull request state. A pull request merged into a branch other than the trunk still counts as merged.
- This is a large change delivered from one brief. The implementation order below keeps each stage independently verifiable.

## High-Level Implementation Notes

- Implement in four stages, each leaving the required checks green and committable on its own:
  1. Catalog reader and validation; `commit` and `commit-and-publish` in a single repository with the guard.
  2. Workspace records, `workspace create`, `add`, `list`, `delete` and `gc`; workspace-aware `commit` and `commit-and-publish`.
  3. Workspace discovery and the `--workspace` selector, the updated skills, computed member configuration, brief template and validation, prompts, executions and the composite gate fingerprint.
  4. Declared edges and sibling paths in prompts; workspace `watch`.
- Watch retry: a transport error, a 5xx response or rate limiting counts as transient and is retried on the next poll; five consecutive failed polls for the same member end the watch, and a successful poll resets the count. Authentication failures, a missing repository or commit, a permission denial on required data, several open pull requests, a missing `gh` and malformed responses end it on the first occurrence.
- Manifest: add deny rules for the root `workspace`, `commit` and `commit-and-publish` commands with the operator-only justification, add `AGENT_FLOW_REPOS_CONFIG` and `AGENT_FLOW_WORKSPACE_ROOT` to its variables and `${AGENT_FLOW_WORKSPACE_ROOT}` to its writable roots, and update the two skill bodies. No `agent` form of `delete`, `gc`, `commit` or `commit-and-publish` is defined.
- Workspace gate records, watch state and bindings use the existing machine-local state directory, following `docs/storage-modes.md` and `docs/gate-records.md`; only briefs, execution records and workbooks go to the work home.
- Keep the existing Git adapter read-only. Put clone, branch creation, staging, commit and push behind a separate small write interface, and removal of a workspace directory behind the filesystem boundary used for deletion checks.
- Reuse the existing remote normalization to match catalog keys to clones, the stealth execution and binding model for workspace executions, the component scoping model for member guidance, and the existing GitHub adapter's pull request lookup for `gc`.
- Tests reach local bare repositories through Git's own URL rewriting in the test environment, so production code keeps deriving `github.com` SSH URLs and needs no test-only seam.
- Add `docs/workspaces.md` as a canonical document and register it in `agent-flow.config`. Update `docs/storage-modes.md` (the branch statement and the store layout), `docs/harness-integration.md` and the `setup-reference` prompt partial (both state that agent-flow never creates or switches branches), `docs/monorepos.md` (scope of the no-graph statement), `docs/external-review.md` (schema 3 and the retry rule, replacing its statement that transport and rate-limit errors fail at once), `docs/contact-surfaces.md`, `tool-manifest.toml`, and the clarify, implement, review-brief, review and alignment templates together with the brief template, per the `AGENTS.md` rule that templates stay in sync with commands.

## Acceptance Criteria

- With a valid catalog and `workspace_root`, an operator can create a workspace of changed and reference members, clarify one brief, implement it across members, pass one implementation review, commit and publish every changed member, and later have `gc --apply` remove it once its pull requests merged, without any workflow file appearing in a member clone.
- For a repository listed in the catalog and for every workspace member, no agent-flow command commits on or pushes to a trunk or protected branch without `--force`, or pushes to a branch other than the same-named one. For those repositories no agent-flow command force-pushes or deletes a remote branch.
- Outside a workspace, in a repository the catalog does not list, `commit` and `commit-and-publish` give the same outcome as the dotfiles helpers, with or without a catalog file.
- `workspace delete` without `--force` and `workspace gc --apply` never remove a clone containing uncommitted, untracked, stashed or unpushed work, and `gc` never removes a workspace that is not `collectable`.
- A member's flavor, canonical documents and checklists always reflect that member's current configuration; an unconfigured member is inspected and its missing guidance disclosed.
- A change in any member, in a member's agent-flow configuration, or in a member's catalog entry or edges makes the implementation gate stale; unrelated catalog edits do not.
- From a conversation in any directory, an agent asked to clarify in a workspace creates it, clarifies and later implements in it using only `agent` commands.
- Agents can create workspaces and add members and cannot delete or collect workspaces, commit or push; the exported manifest says so.
- Single-repository embedded and stealth behavior, including existing report schemas, is unchanged when no workspace is selected, and works without a catalog file. The one intended change is that `watch` retries transient GitHub failures before failing.
- Documentation and installed prompts describe workspaces, the catalog, the commands and their refusals.
- The repository's required per-change checks pass in order and their results are recorded in the workbook.

## Review Checklist

- Every refusal listed for `create`, `delete`, `gc`, `commit` and `commit-and-publish` is checked before the first irreversible step it guards.
- The push names its remote and destination explicitly, and the guard evaluates that same destination.
- `--force` bypasses the protected-branch rule only and never produces a force-push.
- No code path writes `repos.toml`, and no workspace command writes into a member clone other than Git operations the operator requested.
- Nothing is copied from a member's configuration into the workspace record.
- `gc` treats every unreadable or ambiguous pull request state as a reason to keep.
- Git-mutating operations are confined to the new write interface; only workspace creation and member addition are reachable from the `agent` command group.
- Tests use real Git and the installed CLI, with fakes only for `gh` and providers, and assert world state (remotes, clones, work-home records) separately from command output.
