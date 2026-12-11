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
### 2026-12-01T09:18:36+01:00 - implementation: Multi-repository workspace implementation

<!-- agent-flow:structured-entry -->



#### What Changed

Added a read-only repository catalog and guarded operator commit commands. Workspace create and add use separate SSH clones and a Git write adapter. List, delete and collection inspect local Git state, and collection checks the pull request for each changed member's recorded branch. Workspace discovery and prompt rendering use live member configuration, with portable brief and execution records separated from local bindings, gates and watch state. Briefs describe member impact, sibling verification and landing order. The watcher combines branch feedback across members and retries transient GitHub failures. Updated the two installed skills, the harness manifest, the prompts and canonical documentation.

#### Canonical And Brief Alignment

The storage split follows `docs/storage-modes.md`. Scope, authority and checklist handling reuse the component model described in `docs/monorepos.md`. The external review implementation preserves the single-repository report shape and records workspace outcomes as one atomic local update. `docs/workspaces.md` is the canonical command and catalog reference. The manifest declares workspace-related variables as optional so existing importers can resolve the grant without a workspace root.

#### Tests And Verification

The required verification order was Ruff format check, Ruff lint, mypy and pytest. Dependency metadata was untouched, so the repository's verification rule skips `uv sync`. The commands ran through `uv run --active` with the existing lockfile in frozen offline mode and with pytest-xdist for the full suite. The first three stages passed with 1,465, 1,480 and 1,483 tests respectively and three skips each. The combined workspace and single-repository watch run passed 166 tests before the final hardening checks.

Final verification passed `uv run --active ruff format --check agent_flow tests`, `uv run --active ruff check agent_flow tests`, `uv run --active mypy agent_flow`, and `uv run --active pytest tests` in that order. Pytest reported 1,507 passed and three skipped. The targeted harness and workspace run passed 55 tests. `git diff --check` and `agent-flow agent workbook validate` passed. Full pytest output is in `/tmp/agent-flow-0038.elVPjZ/pytest.log`.

Behavioral Test Scenario evidence covers the following.

1. **Catalog.** Installed-CLI tests load declared repositories and edges, exercise invalid values and graph shapes before creation, report the missing catalog path and retain single-repository clarification and status. Commit tests exercise the explicit catalog path, the invalid-catalog refusal and the full-branch matching examples.
2. **Create.** Installed-CLI tests verify three separate clones, individual trunks, stored roles, protected and colliding member refusals, repository and settings errors, rollback on clone failure and remote branch clashes, and reference-only creation and promotion. The root precedence test covers both settings and environment and resolves the two boundary symlinks before any clone. Existing record and directory checks share the create preflight.
3. **Computed configuration.** Installed-CLI prompts and discovery cover embedded, stealth and unconfigured members, member-scoped canonical documents and checklists, available and absent instructions, and a missing configured document named with its member. Gate tests edit the member configuration and use the same live loader used by every rendered prompt.
4. **Loop.** A member-originated clarification creates the brief in the work home. Validation exercises missing or unknown sections and omitted, duplicate and reference landing items. Implementation activates one reviewed snapshot. Scoped prompt tests cover mixed flavors, sibling paths and the two relationship types. Brief creation and validation select the same generic shape independently of member flavor.
5. **Gate.** Installed-CLI coverage marks the composite gate ready and probes changed and reference member content, branch selection, embedded configuration, external stealth configuration, trunk, protection and incident graph edits. The unrelated catalog addition keeps the gate fresh. Member source and HEAD hashes use the same checkout scan for every role.
6. **Explicit mode.** Installed-CLI tests initialize and read a member's embedded or stealth context with an explicit mode, reject a conflicting workspace selector, and reject standalone testing review in workspace context. Architecture, design and behavior use the workspace check before provider launch.
7. **Single-repository commit.** Tests cover staging all, honoring an existing staged diff, empty changes, four invalid subjects and an index edit during generation with the original HEAD preserved.
8. **Workspace commit.** Tests cover distinct subjects, skipping and reporting a dirty reference, unchanged members, off-branch refusal, failure of the second commit and safe retry.
9. **Unlisted repositories.** Tests commit on main without a catalog and publish an unlisted new branch with a catalog without protection. The unlisted push uses the same Git settings path for either catalog condition.
10. **Listed branch protection.** Tests refuse trunk and matching patterns before staging, exercise force and allowed patterns, check literal branch identity despite a same-named tag, and verify explicit same-name publishing despite a conflicting push rule. Tests reject a differently named upstream and ambiguous remotes.
11. **Workspace branch protection.** An edit to the second member's protection and switching its local branch stop the workspace before staging the first member. The single-repository forced command tests go through the same protection override. Detached HEAD uses the same branch inspection as the detached-watch and off-branch workspace tests.
12. **Catalog removal.** Removing a changed member prevents committing another member, including with force. Restoring it succeeds. Reference members are handled by the skip path before catalog protection checks.
13. **Workspace publish preflight.** A differently named upstream on the second member leaves both indexes untouched. The single-repository multiple-remote case exercises the same preflight used for each changed workspace member.
14. **Publish outcomes.** Tests show that a provider failure after one commit results in no pushes, retry publishes both, and rejection by one remote leaves its commit local while the other remote receives its commit.
15. **Delete.** Tests cover dirty references, untracked and ignored files, stashes and commits on an extra local branch. A successful deletion abandons the active execution, clears local gate state and leaves the portable workbook, execution and brief. Force reports findings and removes the clones.
16. **GC.** Installed-CLI scenarios exercise all ten verdicts, mixed-state precedence, branch switches with a merged PR, exact-tip comparisons, partial GitHub availability and the list and collection JSON fields. A file created while GitHub answers is preserved by the safety recheck.
17. **Watch.** Tests cover collecting both members, immediate merge delivery with a pending member reported later, six-hour timeout, whole-workspace failures with no state writes, retries on the first or fourth failure, and failure on five consecutive attempts. The single-repository suite preserves schema 2 and exercises reset after a successful poll, malformed responses and authentication errors. Workspace polls and single-repository polls share the branch feedback code.
18. **Add.** Installed-CLI tests cover two additions and dirty-reference promotion, then exercise rollback when a new member's remote branch already exists. The gate includes the member and role list along with the same per-member configuration and file hashes.
19. **Agent entry.** Agent workspace creation and addition run through the installed entry point. The loop tests explicit selection and selector propagation from an unrelated directory, unknown IDs, conflicting modes and record-only selection errors after deletion. Root operator-only subcommands are conformed to the exported policy.
20. **Discover.** Installed-CLI coverage verifies the list of catalog keys, repository key, trunk and neighbour list with a catalog, and the absence of these fields without one.
21. **Skills and prompts.** Harness tests cover the two exported user-only skills, their agent-only workflow entry points and the installed rendered prompt. Workspace tests check next-step commands and sibling guidance through that prompt path.
22. **Manifest.** Tests compare the command policy with the CLI registry, assert exactly two user-only skills, assert both optional variables and resolve the manifest with and without a workspace root grant.

#### Surprises And Struggles

The default uv resolution tried the package index and the remote main-branch dependency. Frozen offline verification used the provisioned environment without changing dependencies. The initial sequential stage-one pytest run was restarted with xdist to shorten full-suite verification. A separate importer check showed that making the workspace root a required variable broke existing callers, so the final manifest declares both new variables as optional.

#### Workflow Learnings

The clone binding and portable workspace record need separate lifetimes. Commit preflight examines every changed member before staging, and collection rechecks local work after the GitHub request. The watch can evaluate member outcomes without persisting them until it has enough information to return one workspace report.

#### Follow-Ups

No separate product work identified. Independent implementation review is required for completion.


### 2026-12-01T09:37:39+01:00 - review: Independent implementation review 1

<!-- agent-flow:structured-entry -->



#### Review

Iteration 1. Reviewer `01a230b2-9072-7502-973f-312cbc21cd68`. Readiness `needs work`. The reviewer found three issues and confirmed that the brief, workbook and artifact validators passed.

#### Findings

1. A force-prefixed configured push refspec can make an unlisted repository force-push. The ordinary push regression did not exercise this configuration.
2. Workspace alignment can return `aligned` despite missing member guidance or an empty canonical inventory. Existing tests verify prompt disclosure but do not validate the structured outcome.
3. The brief excludes a member's own `changes/` directory from workspace reads and also requires member edits to invalidate the gate. The reviewer asked for a decision on whether the exclusion applies to fingerprinting and for a corresponding regression test.

#### Scope Notes

The push and alignment findings concern this diff. The workspace gate scope question is pending user input. The reviewer inspected all six configured canonical documents.


### 2026-12-01T09:42:08+01:00 - review-resolution: Independent review 1 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

1. Confirmed and fixed. An unlisted publish now checks the selected default remote before staging and rechecks just before pushing. It refuses configurations that can force or delete refs. A safe refspec on the selected remote continues to work even when a different remote has a force refspec.
2. Confirmed and fixed. Workspace alignment requires the report to disclose every unconfigured member and an empty canonical inventory. Those limitations prevent an `aligned` result. Reviewers still inspect the affected members using the available evidence.
3. Resolved by user decision. On 2026-12-01, the user confirmed that a member's own `changes/` workflow directory is excluded from workspace review evidence. Edits there alone leave the gate fresh. Source and HEAD changes continue to invalidate the gate.

#### Changes

Updated `agent_flow/adapters/git.py`, `agent_flow/adapters/git_write.py`, `agent_flow/commits.py`, `agent_flow/alignment.py`, `agent_flow/workflow.py`, the alignment prompt, the command and alignment docs, and `tests/test_workspaces.py`. The workspace guidance, fingerprint and documentation explicitly exclude member-local workflow records. The regression covers a workflow file cited by a member's configuration and edits in a reference member.

#### Verification

The five focused pre-fix cases failed. An independent probe of the temporary bare repository from the force case showed the local edit on the remote main branch and the deletion test's remote had lost its keep branch. Both crafted alignment reports previously exited zero with `aligned`. The focused post-fix run passed 14 cases covering the original findings, ordinary push and single-repository alignment.

The post-review run passed Ruff formatting, Ruff lint, mypy and pytest in the required order through `uv run --active`. Pytest reported 1,513 passed and three skipped. Dependency metadata was unchanged. The full test output is in `/tmp/agent-flow-0038.elVPjZ/pytest-review-1.log`.

The gate regression failed before the scope fix because an absolute path from configured member guidance bypassed the relative-path exclusion. It now passes and confirms that edits and removal of member workflow files leave the gate fresh while a reference member's source edit invalidates it.

Verification after the gate-scope fix passed Ruff formatting, Ruff lint, mypy and pytest in the required order through `uv run --active`. Pytest reported 1,514 passed and three skipped. Dependency metadata was unchanged. The full test output is in `/tmp/agent-flow-0038.elVPjZ/pytest-gate-scope.log`.


### 2026-12-01T11:06:13+01:00 - review: Independent implementation review 2

<!-- agent-flow:structured-entry -->



#### Review

Iteration 2. Reviewer `01a23106-5b58-7a60-91f3-764af6b317a3`. Readiness `needs work`.

#### Findings

The reference-only workspace test covered `commit-and-publish` but needed a direct assertion that `commit` exits successfully and reports nothing to commit.

#### Scope Notes

The reviewer reported one test gap in the new workspace feature. All six configured canonical documents were reviewed.


### 2026-12-01T11:06:50+01:00 - review-resolution: Independent review 2 test coverage

<!-- agent-flow:structured-entry -->



#### Dispositions

The test gap is covered. The installed-CLI scenario verifies both `commit` and `commit-and-publish` exit zero and report nothing to commit in a reference-only workspace.

#### Changes

Extended `tests/test_workspaces.py` to invoke both operator commands in the established reference-only scenario.

#### Verification

`uv run --active pytest tests/test_workspaces.py -k reference_only_workspace_reports_no_work --no-cov` passed. This was a missing assertion for existing behavior.

The full checks passed in order through `uv run --active`. Ruff formatting and lint passed, mypy found no issues, and pytest reported 1,514 passed and three skipped. Dependency metadata was unchanged. The full test output is in `/tmp/agent-flow-0038.elVPjZ/pytest-review-2.log`.


### 2026-12-01T11:23:59+01:00 - review: Independent implementation review 3

<!-- agent-flow:structured-entry -->



#### Review

Iteration 3. Reviewer `01a23115-470f-7501-99e8-fc3ae3bd6768`. Readiness `needs work`.

#### Findings

1. A truthy malformed or contradictory `merged_at` can produce a false merge in watch and make a workspace eligible for collection. The reviewer asked for scenarios covering both watch failure and clone retention.
2. The canonical contact-surfaces page describes schema 2 without limiting it to single-repository watch. The external-review guide documents schema 3 for workspaces.

#### Scope Notes

The explicit review target matched the active brief. All six canonical documents were reviewed. Brief, workbook and artifact validators passed.


### 2026-12-01T11:25:21+01:00 - review-resolution: Independent review 3 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

1. Confirmed and fixed. A pull request is considered merged only when its state is closed and its merge marker is a valid timezone-aware timestamp. Invalid, missing or contradictory markers fail the shared GitHub read. Collection keeps the workspace with an `unknown` verdict, and watch reports `watch_failed` without advancing its state.
2. Confirmed and fixed. The canonical contact-surfaces page now identifies schema 2 as the single-repository report and schema 3 as the workspace report with schema-2 member summaries.

#### Changes

Updated the pull request parser in `agent_flow/adapters/github.py`, the shared GitHub stub in `tests/fakes.py`, the installed-CLI regression in `tests/test_workspaces.py` and the external-review contract in `docs/contact-surfaces.md`.

#### Verification

Before the fix, all three cases reported `collectable` for the affected temporary workspace. The regression uses invalid timestamp text, a Boolean merge marker and a timestamp paired with an open pull request. It checks clone retention, the member's `unknown` state, a member-specific `watch_failed` error, and the absence of a saved cursor.

The focused run passed nine tests, including malformed markers, valid collection verdicts and the normal terminal watch report.

The full checks passed in order through `uv run --active`. Ruff formatting and lint passed, mypy found no issues, and pytest reported 1,517 passed and three skipped. Dependency metadata was unchanged. The full test output is in `/tmp/agent-flow-0038.elVPjZ/pytest-review-3.log`.


### 2026-12-01T11:45:22+01:00 - review: Independent implementation review 4

<!-- agent-flow:structured-entry -->



#### Review

Iteration 4. Reviewer `01a23126-2cfe-7363-882b-c312206b6cd2`. Readiness `needs work`.

#### Findings

1. Workspace authority paths can escape a member checkout through an absolute path, traversal or symlink.
2. The brief promises ordinary publishing with the dotfiles helper outside the catalog while prohibiting force pushes and remote deletion. The current implementation refuses destructive Git settings. The reviewer asked for a decision to resolve the conflict.
3. Collection can categorize a closed, unmerged pull request as untouched if its tip is reachable from trunk.
4. Some GitHub transport errors bypass retries, including Go HTTP diagnostics outside the current message fragments.

#### Scope Notes

All six canonical documents were reviewed. The brief, workbook and artifact validators passed. The unlisted publishing choice is pending user input.


### 2026-12-01T11:47:59+01:00 - review-resolution: Independent review 4 findings

<!-- agent-flow:structured-entry -->



#### Dispositions

1. Confirmed and fixed. Workspace guidance validates canonical and checklist paths with the same checkout containment rule as component configuration, including symlink resolution. Instructions discovered through an escaping symlink are excluded.
2. The contract for destructive Git push settings in an unlisted repository is pending the user's decision.
3. Confirmed and fixed. Collection classifies a selected PR before checking trunk ancestry. Only a branch without a PR can be considered untouched.
4. Confirmed and fixed. Watch recognizes the transport diagnostic emitted by Go's HTTP client and retries it on the next poll. HTTP authentication and permission errors retain their existing handling.

#### Changes

Updated `agent_flow/config.py`, `agent_flow/workspace_context.py`, `agent_flow/workspaces.py`, `agent_flow/adapters/github.py`, `tests/test_workspaces.py`, and `tests/test_watch.py`.

#### Verification

The six focused pre-fix cases failed. The post-fix run passed ten cases, including absolute, traversing and symlink-escaped paths, open and rejected PRs on trunk, Go HTTP EOF recovery, malformed merge markers and the workspace fingerprint exclusion.

The full checks passed in order through `uv run --active`. Ruff formatting and lint passed, mypy found no issues, and pytest reported 1,523 passed and three skipped. Dependency metadata was unchanged. The full test output is in `/tmp/agent-flow-0038.elVPjZ/pytest-review-4.log`.


### 2026-12-01T12:11:51+01:00 - review: Independent implementation review 5

<!-- agent-flow:structured-entry -->



#### Review

Iteration 5. Reviewer `01a23143-e3f3-71c2-8a97-e405c65105fb`. Readiness `needs work`.

#### Findings

1. The unlisted publishing decision remains open. The brief's helper parity and its prohibition on force pushes and remote deletion diverge when Git is configured for a destructive push.
2. The reviewer asked for direct installed-CLI coverage of unconfigured members with and without instructions, immediate prompt changes after a configuration edit, an edgeless workspace, and single-repository workspace guidance in both storage modes.
3. Gate coverage lacked a commit on the same branch in a second changed member after a clean review.
4. Workspace push coverage lacked protected, detached, off-branch, removed-member and ambiguous-remote permutations for `commit-and-publish`.
5. Workspace creation coverage lacked ID grammar, length and existing-record or existing-directory cases.

#### Scope Notes

The brief, workbook and artifact validators passed. All six configured canonical documents were reviewed.


### 2026-12-01T12:13:55+01:00 - review-resolution: Independent review 5 test coverage

<!-- agent-flow:structured-entry -->



#### Dispositions

1. The unlisted publishing choice remains pending.
2. The installed-CLI prompts now exercise configured and unconfigured members, a separate member without instructions, immediate changes to member documentation, omission of sibling guidance without catalog edges, and workspace entry guidance in both single-repository storage modes.
3. Gate coverage now verifies that an empty commit on a second member's original branch invalidates its HEAD evidence after a fresh review.
4. Both workspace commit commands exercise refusal before changes, forced protected-branch success, off-branch and detached HEAD, and missing changed-member entries. Publishing also checks ambiguous remotes and verifies the remote trunk remains unchanged.
5. Workspace creation tests cover invalid IDs, the 64-character boundary, an existing local directory, and an existing portable record after the clones are deleted.

#### Changes

Extended the installed-CLI scenarios in `tests/test_workspaces.py`.

#### Verification

Ruff formatting and lint passed, mypy found no issues, and the nine targeted scenarios passed through `uv run --active`. The findings were coverage gaps for existing behavior. The full suite reported 1,528 passed and three skipped. Dependency metadata was unchanged. The full test output is in `/tmp/agent-flow-0038.elVPjZ/pytest-review-5.log`.


### 2026-12-01T13:30:38+01:00 - review-resolution: Unlisted publishing contract confirmed

<!-- agent-flow:structured-entry -->



#### Dispositions

The user reaffirmed the earlier accepted risk in Brief 0038: outside a workspace, when the repository is absent from `repos.toml`, publish exactly as the dotfiles helper does with `git -c push.autoSetupRemote=true push`. Git's configured force, deletion and mirror settings are part of that plain push. This is the explicit exception to the general prohibition on force pushes and remote branch deletion in the brief. Listed repositories and workspace members retain guarded, explicit same-branch publishing.

#### Changes

Removed the extra preflight and writer guard from the unlisted push path. Updated `docs/workspaces.md` and the installed-CLI tests to match the confirmed scope. This resolves the unlisted-publishing finding from reviews 4 and 5 and reverses the extra guard introduced after review 1.

#### Verification

All three tests of configured force, deletion and mirror pushes failed before removing the guard. Nine focused CLI cases passed after the change, covering exact unlisted behavior and the guarded listed and workspace paths.

The full checks passed in order through `uv run --active`. Ruff formatting and lint passed, mypy found no issues, and pytest reported 1,528 passed and three skipped. Dependency metadata was unchanged. The full test output is in `/tmp/agent-flow-0038.elVPjZ/pytest-unlisted-publish.log`.


### 2026-12-01T13:40:39+01:00 - review: Independent implementation review 6

<!-- agent-flow:structured-entry -->



#### Review

Iteration 6. Reviewer `01a23199-b526-71e3-876f-269e3e437b01`. Readiness `ready`.

#### Findings

No findings. No test gaps.

#### Scope Notes

The reviewer verified the unlisted push implementation, regression tests and canonical documentation against the confirmed contract. Listed and workspace publishing retain their guarded behavior. Brief, workbook and artifact validation passed. The reviewer used the recorded full-suite result.


### 2026-12-01T15:00:14+01:00 - review: External review 1

<!-- agent-flow:structured-entry -->



#### Review

The watch reported `checks_finished` for `736bbdd73e9794a9218a22e619bf6209d5ccf176` on [PR #10](https://github.com/kardaj/agent-flow/pull/10). [GitHub's aggregate](https://github.com/kardaj/agent-flow/commit/736bbdd73e9794a9218a22e619bf6209d5ccf176/checks) reported two successful checks, zero failures, zero pending checks and available named details. Verified both CI events against the same commit using `gh run view`.

#### Findings

- [Test and lint from the pull request event](https://github.com/kardaj/agent-flow/actions/runs/46657702547/job/142678524309) completed successfully.
- [Test and lint from the push event](https://github.com/kardaj/agent-flow/actions/runs/46657631074/job/142678267490) completed successfully.
- The watch delivered no comments. GitHub confirmed no conversation comments, submitted reviews or inline review comments. Nothing requires a code change.

#### Scope Notes

PR #10 remained open at the reported head. The implementation gate is fresh. Continue watching for feedback or a merge or closure.


### 2026-12-01T15:29:01+01:00 - review-resolution: Alignment and testing assessment findings

<!-- agent-flow:structured-entry -->

#### Dispositions

The user asked for an alignment review and a testing-practices review before shipping, then asked to include older findings, especially structural ones. Alignment reviewer session 01a231e1-3a50-7c12-b740-02cfbe523326 and testing reviewer session 01a231e1-3a50-79e1-ac4e-70472ecb8cb0 both returned needs work.

Confirmed and fixed:

1. Finish accepted a fresh gate recorded against an unrelated ad hoc objective. Finish now requires the recorded target to be the adopted brief.
2. A file under a member's changes directory could be named as a workspace review or gate target. Both commands now reject it.
3. Operator status --explain omitted workspace member configuration provenance. It now prints the member rows.
4. Unfinished embedded archived snapshots were treated as ad hoc Markdown requests. Implement now refuses them and names the canonical brief.
5. A configuration nested inside a component-aware checkout selected a separate workflow. Discovery now keeps the repository configuration in both storage modes, without starting a Git process in ordinary discovery.
6. Config repair validation allowed any flavor change when the saved config failed to load. A readable saved explicit flavor stays protected.
7. agent prompt configure could not render the repair prompt when the saved config failed to load. It now uses the repair context.
8. The legacy instructions.agents_md_path cleanup target supplied review guidance. Instruction inventories now use the checkout's own AGENTS.md.
9. The Codex watch wake-up ignored personal provider environment defaults. It now uses the shared resolver.
10. The workspace partial gave the documentation child member instructions and flavor directives. The review-docs rendering now carries only the authority inventory.
11. A missing root document in a member without components aborted workspace alignment. Alignment now inventories it as missing; other reviews keep the preflight.
12. Test isolation omitted the architecture-review override, and the provider help check omitted the commit-subject and workspace review flags.
13. Documentation: the provider overview now includes alignment in the repair exception, the testing-review policy drops rollout chronology, the Git fake rule no longer depends on a snapshot of the implementation, and workspace delete states the unit it counts.

Not changed, awaiting the user's decision: local tags in the deletion safety check, because a clone cannot tell a local tag from a fetched one without the network; narrowing the member changes exclusion to embedded members; counting aliases of one physical document once in monorepo alignment; the checklist-only alignment eligibility and ad hoc launch guard wording; the remaining testing-practice findings.

Also changed at the user's request about slow tests: pytest runs with -n auto by default.

#### Changes

Updated agent_flow/executions.py, cli.py, workflow.py, paths.py, components.py, practice_review.py, workspace_context.py, adapters/codex_wake.py, adapters/commit_subject.py and partials/workspace.md.j2. Updated docs/workspaces.md, monorepos.md, contact-surfaces.md, testing.md and prompt-workflow-philosophy.md. Added installed-CLI regressions in tests/test_stealth.py, test_workspaces.py, test_monorepo.py, test_configuration.py and test_watch.py, and extended tests/test_provider_cli_contract.py and tests/conftest.py. pyproject.toml gained -n auto in the pytest options.

#### Verification

Each fix has a focused regression that passed. An intermediate full run failed 62 tests because discovery started a Git process; discovery was reworked to locate the checkout from the filesystem. The final checks passed through uv run --active: Ruff formatting and lint passed, mypy found no issues, and pytest reported 1,534 passed and three skipped in 4 minutes 30 seconds. The provider help check passed locally against the installed Codex. Dependency metadata was unchanged apart from the pytest option.

### 2026-12-01T15:37:44+01:00 - review-resolution: Independent review 7 findings

<!-- agent-flow:structured-entry -->

#### Dispositions

The reviewer (session in the review 7 log) returned needs work with two findings and one test gap, all confirmed and fixed.

#### Changes

The brief and its active snapshot now scope the no-force-push and no-remote-deletion rule to catalogued repositories and workspace members and state the user-approved exception for unlisted repositories; the duplicated empty sections in the previous workbook entry were removed; the workspace documentation-prompt test now asserts that flavor guidance is absent from review-docs and present in review.

#### Verification

Workbook and brief validation pass and the focused test passes; the full checks are rerun before the next review.

### 2026-12-01T15:58:59+01:00 - review-resolution: Independent review 8 findings

<!-- agent-flow:structured-entry -->

#### Dispositions

The reviewer returned needs work with two findings, both confirmed. Workspace implement accepted a Markdown file under a member's changes/ directory as an ad hoc request and read it into the prompt; and the previous entry did not record the full verification sequence.

#### Changes

Implementation-target resolution in agent_flow/cli.py now refuses a path under a member's changes/ directory through the same workspace check used for review and gate targets (renamed require_workspace_target, message 'outside workspace scope'); tests/test_workspaces.py covers the refusal through the installed CLI alongside review and gate marking; docs/workspaces.md names implementation targets in the rule.

#### Verification

After the final edit, ruff format --check agent_flow tests reported 75 files already formatted; ruff check agent_flow tests reported all checks passed; mypy agent_flow reported no issues in 46 source files; pytest tests reported 1534 passed, 3 skipped. Workbook and brief validation pass.

### 2026-12-01T16:14:35+01:00 - review-resolution: Independent review 9 findings

<!-- agent-flow:structured-entry -->

#### Dispositions

The reviewer returned needs work with two findings, both confirmed against the brief. Both had been left for a user decision in the earlier entry; the user had asked for older structural findings to be fixed, and the reviewer holds the brief's no-loss and any-member criteria as the contract, so both are now fixed in the conservative direction.

#### Changes

Workspace deletion and gc now treat a commit reachable only from a tag and absent from remote-tracking branches as local work (agent_flow/adapters/git.py); a fetched tag no remote branch contains also counts, which only makes deletion ask for --force. The member changes/ exclusion from the fingerprint, guidance and workspace targets now applies only to a member with an embedded agent-flow.config, whose workflow records live there; in a stealth or unconfigured member changes/ is ordinary source (agent_flow/workspace_context.py, agent_flow/workflow.py). tests/test_workspaces.py covers the tag refusal, gate staleness for a changes/ source file in an unconfigured member, and marking such a file as a gate target; docs/workspaces.md states both rules.

#### Verification

After the final edit, ruff format --check agent_flow tests reported 75 files already formatted; ruff check agent_flow tests reported all checks passed; mypy agent_flow reported no issues in 46 source files; pytest tests reported 1535 passed, 3 skipped.

### 2026-12-01T16:48:26+01:00 - review: External review 2

<!-- agent-flow:structured-entry -->



#### Review

The watch reported `checks_finished` for `f48fcc197dc144fe070adc0c1cdad1ec11b8cf1a` on [PR #10](https://github.com/kardaj/agent-flow/pull/10). [GitHub's aggregate](https://github.com/kardaj/agent-flow/commit/f48fcc197dc144fe070adc0c1cdad1ec11b8cf1a/checks) reported two successful checks, zero failures, zero pending checks and available named details. Verified both CI events against the same commit using `gh run view`.

#### Findings

- [Test and lint from the pull request event](https://github.com/kardaj/agent-flow/actions/runs/46679380052/job/142756170388) completed successfully.
- [Test and lint from the push event](https://github.com/kardaj/agent-flow/actions/runs/46679365657/job/142756115509) completed successfully.
- The watch delivered no comments. GitHub confirmed no conversation comments, submitted reviews or inline review comments. Nothing requires a code change.

#### Scope Notes

PR #10 remained open at the reported head. The implementation gate is fresh. Continue watching for feedback or a merge or closure.


### 2026-12-01T17:13:08+01:00 - review: External review 3

<!-- agent-flow:structured-entry -->



#### Review

The watch reported `checks_finished` on `main` for `041261a8de25af3a7fd62d8b9608b2c8de642962`. [GitHub's aggregate](https://github.com/kardaj/agent-flow/commit/041261a8de25af3a7fd62d8b9608b2c8de642962/checks) reported one successful check, zero failures, zero pending checks and available named details. Verified through `gh pr view` that [PR #10](https://github.com/kardaj/agent-flow/pull/10) merged at 2026-12-01 15:56:04 UTC and produced that exact commit.

#### Findings

- [Test and lint from the default-branch push](https://github.com/kardaj/agent-flow/actions/runs/46685063295/job/142776654652) completed successfully.
- GitHub confirmed no conversation comments, submitted reviews or inline review comments on the merged PR. Nothing requires a code change.

#### Scope Notes

The implementation gate is fresh on `main`. Watching ended after the merge and the passing default-branch result. Brief 0038 is ready for the operator to archive with `agent-flow finish`.

