# Embedded and stealth workflows

Agent-flow supports embedded installations and stealth workflows with external work homes. Stealth uses the personal home by default. Configured repository or organization routes select scoped homes. Embedded remains the default for `init` and preserves the existing single-current-change lifecycle. Both modes use the installed `agent-flow` executable. Stealth identifies projects by Git remote and stores all workflow configuration and records outside the source checkout. It does not install instructions, embedded assets, hooks, ignore entries, or Git configuration in that checkout. Requested implementation changes still modify source files normally.

## Embedded setup

Doctor reports retired generated files matching `prompts/agent-flow-*.md` for separate, explicit cleanup. Configuration must never create, refresh or silently delete them.

Both storage modes support [inline component context](monorepos.md) in the selected root configuration. Package roots, all [documentation-map paths](documentation-map.md#configuration) (including plans and usage examples) and testing checklists resolve against the source checkout even when configuration lives externally. Package directories share one repository-wide brief store and execution context. Scoped documentation layers are optional; component setup does not create package configs, instructions or workflow directories in the source checkout. Existing discovery and explicit storage-selection precedence are unchanged.

Install agent-flow on PATH before working in either mode; repositories provide no CLI fallback. Embedded mode commits only configuration in agent-flow.config and Change Briefs under changes/. Its current-work state stays under changes/current/. Prompts and brief templates always come from the installed package.

After upgrading, run agent-flow sync manually in each embedded repository to remove retired installation files, local template files, generated Codex skills, marked repository instructions, and owned pyproject metadata. Sync preserves unrelated files and instructions, removes legacy Codex model/effort settings, and refreshes workflow directories and ignore entries. Legacy instruction and metadata settings remain accepted but have no effect beyond selecting the instruction and skill cleanup paths. Stealth sync leaves source files untouched and leaves old template directories in the external store unused.

Migration leaves symlinked installation and skill directories intact and skips instruction or metadata files that resolve outside the checkout. These skipped paths and their external targets are preserved.

Developers reinstall manually with uv tool install --force --reinstall . after changing the source package; sync never reinstalls the tool.

Sync also converts supported gate records to the explicit version 2 format on a best-effort basis. Upgrade shared-storage readers/writers to agent-flow 0.2.0 first. `agent-flow agent sync --dry-run` previews all maintenance without writes; ordinary sync reports partial migration warnings without blocking continued work. Legacy records remain readable without immediate migration. See [gate record compatibility and migration](gate-records.md) for formats, storage boundaries, recovery and historical-artifact staleness.

## Scoped stealth configuration

Keep using `canonical_docs` while the inherited configuration uses legacy groups. Before adding a path-keyed overlay, migrate the shared base separately with a complete `--scope project --intended FILE` preview and approval against catalog trunk. Follow the [documentation map migration rules](documentation-map.md#configuration). Preserve each path’s authority, including unlabeled obligations, the `testing` label that activates test-design review, and all checklist and design jobs. Then preview and approve the narrower change.

Before sharing branch overlays through a common work home, verify that every participating reader and writer uses a [scoped-capable build](gate-records.md#scoped-reader-compatibility). On each participating machine and in each automation environment, check that `agent-flow agent config show --help` offers `--effective`. The 0.2.0 version string alone cannot confirm support.

Registered stealth resolves settings offline in increasing priority.

| Scope | Applies to | Storage |
|---|---|---|
| project | Registered remote in this work home | Shared config |
| branch | Exact named branch across checkouts | Portable overlays under `config/projects/<id>/` |
| checkout | One checkout across branches | Local project state |
| local | One checkout on one named branch | Local project state |
| execution | Selected attempt and member in its checkout | Local project state |

Embedded selection and explicit `--config` read complete files without overlays. Switching branches changes the matching layers immediately. Detached HEAD cannot select branch or local scope. Explicitly selecting an owned execution still applies its execution overlay on detached HEAD. An invalid overlay blocks only matching contexts. Missing exact paths inherited from the project documentation map remain visible for move or replacement review, even with unrelated overrides. Reference validation still reports them. Overlay-owned paths, checklist and design inputs remain required. Shared writes validate the entire map against trunk. Use the reported scope and path to repair it or preview `config clear --scope SCOPE` to restore inherited settings. In a workspace, use `--member OWNER/NAME` to disambiguate the target.

`configure` starts the assistant with a local target by default. To preview changes directly, save a sparse TOML patch outside the checkout and run `agent-flow configure --patch FILE`. For example, a feature guide might need just this entry.

```toml
[documentation]
"BEHAVIORS.md" = { role = "guide", label = "behavior" }
```

Tables inherit by key. Empty tables in sparse patches leave inherited entries intact. Lists, scalars and individual documentation rules replace their inherited value in full. Omit a label to drop it from a replacement rule. Repeat `--remove documentation.BEHAVIORS.md` with different dotted keys to suppress inherited entries. Alternatively, `--intended FILE` supplies the complete result through the chosen layer. Only differences are saved.

- Inspect `config show --effective` for settings and sources. A `default` source indicates a runtime fallback. The `stealth` source identifies disabled checkout integrations and branch creation regardless of saved preferences. Removing an inherited setting can expose a default, in which case the report includes both the removal and the fallback. Use `config diff` for saved input without defaults. Use `config diff --scope branch` for the layer and its inherited settings before narrower overrides.
- Preview `config clear --scope local` to reveal inheritance. Clearing can recover a damaged overlay.
- Preview `config promote --to project` to check the local changes against a fresh isolated catalog trunk. Use `--scope` for a different source, repeat `--only KEY` to select differences, and review which overrides would become redundant. After sharing, run the same preview with `--retire` and approve its separate token to remove just those overrides. A direct `configure --scope project --patch FILE` also verifies trunk. The check depends on files present on trunk, regardless of branch ancestry.
- Review the target, changes, known workspaces and local evidence. The preview links each recorded context to its gate, workspace member, checkout, branch and execution. If any matching context becomes stale, the gate is stale. Otherwise an unavailable context makes the impact unavailable. Repeat the same command with `--approve TOKEN` from the preview to write. A changed input requires another preview. For scoped project writes the registry lock serializes local writers. Agent-flow checks the remote trunk immediately before and after file replacement. If the second check fails, it restores the prior bytes only if the replacement still matches. Git remains independent and can advance after publication. Cancellation, failed effective or trunk validation, an inaccessible trunk and stale approval all leave saved layers and review evidence unchanged. Other machines recheck their gates when used.

Agents use the same commands after `agent-flow agent`, with storage selectors before the subcommand. Keep feature-only requirements scoped until the catalog trunk check succeeds.

## Catalog run storage

[Catalog operations](workspaces.md#catalog-configuration) use only the shared project layer from the selected work home when no routes are configured. With [home routes](#route-external-project-storage), discovery, registration, configuration, audits and workspace operations use the [combined catalog](workspaces.md#routed-catalogs) unless replaced by `AGENT_FLOW_REPOS_CONFIG`. The coordinator resolves the shared project layer per repository. `--home` changes fallback storage only. The coordinator resolves and pins each catalog trunk, creates a temporary clone with the [required recursive submodule access](workspaces.md#catalog-configuration) and removes only that managed scratch space. An agent proposes a complete TOML configuration using repository evidence. The coordinator preserves explicit saved choices, including active checklist and design jobs. Omitted settings can be tailored from evidence. New stealth registrations leave flavor-derived surfaces implicit until a list is saved. The effective view shows those defaults. Existing files lack bootstrap provenance, so a saved list remains explicit even when it matches the default order. Legacy document groups must migrate without losing authority. An embedded disagreement produces a warning even when the retained setting fails trunk validation. Fix a conflicting requirement on trunk or correct the saved choice separately. Embedded installation files, narrower overlays, briefs, executions and local gates are left alone.

For a real configure run the coordinator checks the catalog, registration, prior bytes and pinned revision before publishing. Identical settings require no rewrite. Before replacement it saves the previous bytes under `<work-home>/configure-backups/<run-id>/<project-id>/agent-flow.config`. Treat backups as private configuration. To recover, compare the backup with the latest settings and preview the intended restoration using the [scoped project procedure](#scoped-stealth-configuration). Never restore over an intervening edit.

Actual runs checkpoint results under `<work-home>/configure-runs/<filter-hash>/<run-id>.json`. Automatic retry follows the most recently started matching run, even after a clock rollback. Each pending target starts with status `failed` and an `incomplete` diagnostic in the `prepare` phase so interruption leaves retryable evidence. Successful applications stay in place when a sibling fails. Inspect the reported error phase before repeating a run. Audits and previews never enter retry history. Their IDs identify reports only. An empty actual retry records its own report for the next retry without launching workers or writing project state.

## Personal setup

```sh
agent-flow home init ~/work
cd ~/src/my-project
agent-flow init --mode stealth --no-agent
agent-flow status --explain
```

A work home can be an ordinary directory or a personal Git repository. Catalog operations accept `--home .` from the desired directory without initialization or a marker. Keep the work home outside catalog source checkouts. The check uses stored and effective Git remotes, so choose a separate location for sources without a recognizable catalog remote. Agent-flow creates neither commits nor Git synchronization operations there. `home init` creates `agent-flow.toml` only when absent. It leaves an existing marker untouched, even if malformed. The command records the absolute work directory in `~/.config/agent-flow/settings.toml`, preserving other settings and comments. `AGENT_FLOW_USER_CONFIG` can relocate that settings file. Without routes, `--home PATH` takes precedence over `AGENT_FLOW_HOME`, then the user setting, then `~/.local/share/agent-flow/work`. With routes, this precedence selects fallback storage for unmatched projects only. Matched projects use their route and workspaces stay in the configured personal home. Keep machine-local state outside catalog source checkouts as well. Machine-local state defaults to `~/.local/state/agent-flow`, overridden by `AGENT_FLOW_STATE_HOME`. Stealth rejects storage inside the source checkout, including paths resolving there through symlinks.

### Route external project storage

In the machine settings file (`~/.config/agent-flow/settings.toml`, or `AGENT_FLOW_USER_CONFIG`), configure an existing directory per organization or repository. Use normalized remote keys of the form `host/owner` or `host/owner/repository`. Routes and policy selectors ignore hostname case. Owner and repository paths are case-sensitive except on github.com. Equivalent SSH and HTTPS URLs select the same route. Each `work_home` must be absolute after leading tilde expansion. The origin remote takes precedence. Without origin, conflicting home choices across remotes fail until you disambiguate them.

```toml
work_home = "~/work"

[scopes."github.com/example"]
work_home = "~/shared/work"

[scopes."github.com/example/library"]
work_home = "~/library-work"
```

An exact repository route wins over its organization. GitHub registration matching ignores owner and repository case. New GitHub project IDs use the lowercase identity, and existing registrations retain their directory IDs. For projects without a matching configured route the ordinary home selection applies, including `--home` and `AGENT_FLOW_HOME`. A route carries stealth registration, portable configuration, branch overlays, briefs and executions. Embedded files stay in the checkout. Workspace records stay together in the primary home and each member resolves its own project inputs. Clone roots, provider settings, local overlays and verification remain machine-local. Before sharing overlays, [verify scoped reader compatibility](gate-records.md#scoped-reader-compatibility) on every participating machine and in automation.

Keep configured directories available and outside managed source checkouts. A shared directory can live inside a separate Git repository outside the catalog. Routed storage also rejects enclosing embedded projects and checkouts registered for stealth in configured homes, including paths reached through symlinks. Before changing routes, manually relocate the project's `projects/<id>` and `config/projects/<id>` records together and reconcile any conflicts. Routing checks the configured personal and scoped homes for stranded registrations, portable configuration and branch overlays, even when `project.json` is missing. It never searches removed routes or old temporary stores. No records are moved automatically. If a required home is unavailable, agent-flow stops before writing and reports the affected path.

### Opt into compliance

Only policy-aware agent-flow commands enforce these rules. Older installations can silently ignore a shared policy. Direct Git operations also bypass these checks. Sharing a home does not upgrade the tools that use it.

Before relying on a shared policy, repeat these checks on each participating machine and automation runner, using the same account, executable and environment as the actual workflow.

1. Run `agent-flow policy --help` and confirm that both `explain` and `check` are available. If either is missing, update that installation before relying on it.
2. Run `agent-flow policy explain` in the intended checkout or workspace. Confirm the source and push destinations, declaring homes, expected rules, events and enforcement. Resolve missing rules or unexpected destinations before proceeding.
3. Use a disposable checkout with a valid review base. Outside the checkout, create an empty test home with a `config` directory and a separate temporary settings file. Set `work_home = "/absolute/path/to/test-home"` in the settings file using the actual absolute path. Leave routes unset unless testing a route, in which case point it to another disposable home. The `--home` option alone cannot select a policy source. Save this rule in the test home's `config/policies.toml`.

   ```toml
   [[policies]]
   name = "Installation check"
   all = true
   events = ["review"]
   enforcement = "blocking"
   forbidden_literals = ["test-policy-marker"]
   ```

4. In the disposable checkout, run `AGENT_FLOW_USER_CONFIG="/absolute/path/to/temporary-settings.toml" agent-flow policy explain` with the actual settings path. Confirm the test home and the blocking installation rule. Add `test-policy-marker` to a tracked file and run `AGENT_FLOW_USER_CONFIG="/absolute/path/to/temporary-settings.toml" agent-flow policy check`. Confirm that the rule blocks the change. Remove the marker and repeat the same check. It should succeed without publishing anything.
5. The inline variable assignments apply only to those commands. Return to the intended checkout and run `agent-flow policy explain` without the temporary assignment. Verify that the normal homes and rules from step 2 are restored.

Policy inspection requires the personal home and the homes selected for the identities being checked. An offline unrelated route does not by itself block inspection. When a selector needs tags, inspection requires every home contributing to the combined catalog. An explicit `AGENT_FLOW_REPOS_CONFIG` replaces the combined catalog, including tag data. Policy rules still come from `config/policies.toml` in the configured personal and applicable scoped homes. Operations that assemble the complete catalog or check for stranded registrations still require all configured homes. An unavailable required home stops the operation before the protected write. The diagnostic identifies the missing path. Keep policy files, instructions and machine-local compliance evidence outside managed source checkouts, including sibling checkouts reached through symlinks.

Each configured personal or scoped home can register rules in `config/policies.toml`. In an available home, an absent policy file or `policies = []` contributes no checks. An unreadable or malformed file stops the operation. Routing alone enables none. The configured personal home (default `~/.local/share/agent-flow/work`) always contributes alongside the matched route, even with temporary storage overrides, explicit project configuration or embedded mode. For each repository identity, agent-flow counts a resolved home once if it serves as both the personal and routed home. Policies from distinct homes apply cumulatively. Neither `--home` nor `AGENT_FLOW_HOME` adds a policy source, even for an unmatched project using temporary fallback storage. A rule cannot exempt another rule. Missing referenced instructions, malformed declarations or unsupported patterns stop the operation.

```toml
[[policies]]
name = "Public release"
repositories = ["example/library"]
visibility = ["public"]
tags = ["intended-public"]
events = ["review", "commit", "push"]
enforcement = "blocking"
forbidden_literals = ["internal.example.com"]
forbidden_regexes = ['ticket-[0-9]+']
instructions = "policies/disclosure.md"
exempt_paths = ["fixtures/**/*.png"]
exclude.repositories = ["example/private-fixture"]
```

Supply a name, at least one inclusion and at least one check. Inclusions match any of `all = true`, `organizations`, `repositories`, catalog `tags` or GitHub `visibility` (public, private or internal). The optional `exclude` table uses the same keys. A policy applies when any inclusion matches and no exclusion matches. An exclusion affects only its own policy. Visibility is looked up only when needed to decide a match. Only GitHub.com provides visibility. If a visibility decision is required for another host, visibility is unknown. A blocking rule stops the operation and an advisory rule warns. If no policy applies, agent-flow skips compliance scans and provider calls. Owner and owner/repository abbreviations refer to github.com. Prefix with the host for another service. GitHub repository names are compared without regard to case. Ambiguous names and missing explicitly selected catalogs stop tag lookup. Missing tags never match. Only GitHub.com catalog entries supply tags. Tag selectors never match other hosts. For other services, use host-qualified organization or repository selectors. Tag membership is exact and independent of visibility.

Forbidden literals and regexes match repository-relative candidate paths, inspectable file text and applicable commit and pull request text. Literal substrings ignore case. Explicit Python regexes use normal search semantics. Luna reads instructions relative to the declaring home. Whole repository-relative file paths can be exempted for one policy with two wildcards. `*` matches zero or more non-slash characters within a component. `**` as a complete component matches zero or more path components, so `assets/**/*.bin` includes `assets/logo.bin`. Embedded or longer runs of stars such as `a**b` and `***`, question marks, bracket classes, brace expansion and backslash escapes are configuration errors. The diagnostic gives the policy and exemption positions, counting from one, without printing the pattern. Exemptions do not apply to messages or to review documents outside the repository. Binary, unreadable and partially inspected files count as incomplete unless exempted.

Events default to all three shown. Enforcement defaults to blocking. An advisory finding or incomplete advisory check emits a warning. A required failure, unknown required visibility or incomplete mandatory check prevents the protected action. Run `agent-flow policy explain` to see selection and `agent-flow policy check` to check the proposed changes against the review base, including committed, staged, unstaged and non-ignored untracked changes in each writable member. `policy check` leaves the checkout, index and remotes unchanged. It stores private findings and reusable Luna approvals in machine-local state when produced. A successful local-only scan writes no approval record. Unresolved policy selection, an unavailable required review base, or incomplete or failed mandatory checks return a nonzero exit status. Advisory findings alone allow success.

Run `agent-flow policy check --all` to audit the current working tree of the repository or each writable workspace member under the same review policies. This needs no review base. It reads tracked files present on disk, including unchanged files, plus non-ignored untracked files. It checks paths and current content. It omits deleted files, separate staged versions, Git history and reference members. Use the default change check to inspect proposed changes and removed content. Nested repositories and submodules are not traversed. Uninspectable entries, including submodule directories, count as incomplete unless exempted.

The full scan collects all locally flagged paths for each checked policy into a private diagnostic and prints a count. A local finding skips that policy’s provider assessment for the affected checkout. Otherwise an instruction policy can send the entire non-exempt working tree to Luna in batches, including unchanged files. Each JSON batch contains at most 200,000 UTF-8 bytes of candidate data. Files that fit stay whole. Larger files are split into overlapping excerpts with the original path and a zero-based character offset in `excerpt_start`. Adjacent excerpts repeat 256 characters for context. Local pattern checks still inspect the entire file. A blocking failure stops the check. Advisory findings produce warnings and allow success. Full-scan approvals are separate from change-check approvals.

For implementation review, including its documentation assessment, local checks precede provider access. The standalone `documentation-review` command does not run these checks. During implementation review, agent-flow copies protected checkouts into a temporary review directory and verifies the copy against the checked candidate. Local checks and mandatory Luna assessments cover the review target, workbook and copied working files, including unchanged context. A blocking instruction policy can therefore send unchanged files and workflow documents to Luna before independent review. Advisory Luna review covers the proposed changes. Both implementation review and standalone `policy check` inspect the original versions of changed and deleted files at the review base because diffs can expose removed lines. Path exemptions apply to both versions. Standalone checks omit unchanged review context. External review targets and workbooks are copied into the same temporary directory. Reviewer prompts point to the checked copies. Reviewers use this snapshot for working files, the index and Git references. The copy shares Git objects with the source. Implementation review and gate recording apply review policies to reference members as well as writable members because providers can inspect both. Only unmatched members remain live. External symlinks and unsupported file types can prevent snapshot creation. A change to the checked candidate during review invalidates sign-off.

After required local checks, only the compliance assessor may see the candidate until all mandatory Luna content checks pass. Agent-flow revalidates the inputs before starting independent review, subject generation or conflict resolution. Advisory assessments can run alongside those providers. Generated text must pass its own applicable checks before use.

Commit and push checks use the same 200,000-byte batch limit and overlapping excerpts as full scans. Commit checks read complete staged files, so a one-line edit to a large log can require several assessments. Push checks cover outgoing commits, including messages and earlier versions of files that were later corrected. Each excerpt retains the original revision and message metadata. A commit message or pull request text approval covers only that text. Progress identifies the material being assessed and the batch number for multi-batch checks. Private diagnostics include the serialized candidate size for provider failures and the exit status or signal when available. They omit raw provider stderr.

Review, commit and push each need their own Luna assessment when required by policy. On retry, agent-flow can reuse an approval only if the checked content, relevant context (including branch and HEAD), matched policy definition and instructions, checker identity, event and operation coverage, and applicable destinations still match. A change to any of these inputs requires fresh approval.

Command diagnostics identify the stage and direct you to private records under the machine state directory's `compliance/` folder. Detailed findings and reusable approval records stay in machine-local state. Compliance diagnostics and activity entries use safe identifiers and redact sensitive matches. Agent-flow keeps private policy instructions, compliance prompts and detailed findings out of ordinary logs, shared records, embedded archives, generated commit messages and PR text. Completed records survive interruption. Existing activity logs retain sanitized progress. Recheck uncertain remote outcomes before retrying. These checks cover agent-flow operations only and semantic review can miss disclosures. Before recording an implementation gate, `agent-flow agent gate mark-clean --gate implementation-review` repeats the full implementation review policy checks. These cover the target, workbook, writable and reference members, unchanged reviewer context and the original versions of changed and deleted files. A required failure prevents the gate from being recorded.

`agent-flow policy explain` shows each workspace member’s source identity, effective push destinations and resolved homes without launching reviewers. This includes reference members, which `policy check` and publication skip. Invalid configuration or unresolved mandatory policy selection returns a nonzero status. If Git cannot resolve the push destination, the command reports the problem and continues with available source information. For each matching policy it lists the declaring home, match reason, identity, events and enforcement, including rules that apply only at a destination. For each effective publication destination, combine applicable personal, source and destination-home rules. A source exclusion cannot waive a destination rule. Validate every destination before the first push. See [publication and recovery](workspaces.md#commit-and-publish). Absolute filesystem paths and `file://` URLs use the `local` identity. Policy diagnostics show that identity without exposing the remote path. It matches `all = true` but does not select a host or owner route or match a host-specific selector. A stored network identity still contributes its rules when Git rewrites the transport to a local path.

### Provider homes

Set personal provider environment defaults in `~/.config/agent-flow/settings.toml` to use homes generated by your dotfiles:

```toml
[adapters.codex.env]
CODEX_HOME = "/Users/example/.dotfiles/harness/output/codex/personal"

[adapters.claude.env]
CLAUDE_CONFIG_DIR = "/Users/example/.dotfiles/harness/output/claude/personal"
```

These optional tables apply in both embedded and stealth mode to implementation, clarification, configuration, and all review launches. A `work_home` setting is optional. Each provider receives only its own defaults. Already-exported environment variables take precedence, including explicitly empty values. Values must be strings and are passed literally: use absolute home paths, as shell variables and `~` are not expanded. Invalid settings fail before a provider starts. Agent-flow does not change the parent environment or include these values in launch plans. Shell aliases are not evaluated by subprocess launches; configuring the home here avoids relying on an alias to set it. Keep these machine-specific settings out of repository `agent-flow.config`.

```text
work/
  agent-flow.toml
  config/repos.toml
  config/projects/<project-id>/agent-flow.config
  projects/<project-id>/
    project.json
    briefs/0001-example.md
    executions/<execution-id>/
      execution.json
      CHANGE.md                   # adopted brief snapshot
      WORKBOOK.md
      artifacts.json              # when used
      artifacts/                  # when used
```

Registered stealth starts with the portable project config. Existing registrations with a config beside `project.json` remain readable. To move that file to the portable location, run `agent-flow init --mode stealth --no-agent` in the checkout. The registration, aliases, briefs and executions keep their existing paths.

### Synchronizing an embedded config

Run `agent-flow config import` inside the repository to copy its checked-out `agent-flow.config` into the work home. Import verifies the complete configuration against an isolated copy of the exact catalog trunk before registration or replacement. The first import registers the repository by its Git remote. Missing or ambiguous catalog entries block import. Even `--force` requires compatible trunk inputs. Run `agent-flow config apply` to copy the portable file back into the checkout. Review and commit that change through your usual workflow. Both commands accept the global `--home PATH` before `config`. With [home routes](#route-external-project-storage), both commands use the configured route for a matching repository. `--home` selects fallback storage for unmatched repositories.

The embedded workflow always reads the checked-out config. Switching branches, opening a workspace and running ordinary workflow maintenance leave its portable copy alone. Each machine records the last synchronized content hash per checkout. A transfer that would overwrite independently edited content shows a diff, including on a first transfer between differing copies. Reconcile the files and retry, or use `--force` on the chosen direction to replace the destination deliberately.

Project IDs are stable directory identifiers initially derived from normalized remote identity. `project.json` contains schema version 1, the ID, and normalized remote aliases. Source checkout paths and ownership records are stored only in local state. Execution records contain portable IDs, branch, adopted brief hash, lifecycle status, and timestamps. Execution IDs are independent random identifiers, so separate attempts do not overwrite each other. Local verification records, locks, checkout/branch bindings and [design review](design-review.md) screenshots (`design-review/screenshots` under local state, or `design-review/components/<id>/screenshots` for a component) are not stored in the work repository. In embedded mode, design review screenshots live under the ignored `changes/current/design-review/screenshots`, or `changes/current/design-review/components/<id>/screenshots` for a component. [External review](external-review.md) watch reports follow the same split: per checkout and branch under `watch/` in local state, or under the ignored `changes/current/watch/` in embedded mode. Concurrent local lifecycle operations are serialized with OS locks; Git synchronization of a work repository is not distributed locking. Numbered brief allocation is serialized locally; independently created briefs on different machines can still require ordinary Git conflict resolution.

## Remote discovery and precedence

Discovery reads local Git metadata without network access or Git mutation. SSH scp syntax, SSH URLs, and HTTPS URLs normalize to host/repository identity. Credentials and SSH usernames are discarded; meaningful ports and repository path case are retained. Custom SSH host aliases are deliberately not expanded through SSH configuration.

1. `--config PATH` selects an explicit external configuration and uses stealth storage.
2. Without that flag, a repository-local `agent-flow.config` selects embedded mode unless `--mode stealth` explicitly selects the external registration.
3. Otherwise, the normalized `origin` remote selects a registered project.
4. If there is no `origin`, exactly one matching registered project across the remaining remotes is accepted. Multiple project matches fail with an ambiguity diagnostic.
5. An unmatched repository is unconfigured. `agent discover` reports this without creating files. Explicit stealth selection fails with registration instructions.

`init` creates a managed configuration and rejects `--config` before writing any files. Use `init --mode stealth` for registration; use `--config PATH configure` to edit an existing explicit external configuration.

An unregistered fork's `origin` does not inherit its upstream project's configuration. Register aliases explicitly from a checkout already resolving to the desired project:

```sh
agent-flow remote-alias git@github-alias:team/project.git
```

After a repository rename, add the new remote as an alias before replacing the old one, or update the external registration. Alias collisions fail. An explicit configuration for an unregistered project requires `origin`; it uses that remote's project identity for external briefs and executions. Configurations are selected whole, not silently merged. `--mode embedded` explicitly opts out of external discovery. Invalid registrations, missing explicit config files, and Git inspection failures are errors rather than reasons to select an unrelated default.

## Briefs and execution attempts

```sh
agent-flow new fix-login
# Edit and validate the external brief, then run its independent brief review.
agent-flow implement 0001-fix-login --provider codex
# The unique padded sequence also works: agent-flow implement 0001
# Or: agent-flow implement 0001-fix-login --provider claude
agent-flow finish
agent-flow close 0001-fix-login
```

`implement <brief>` activates a valid todo brief with a fresh ready brief review before launching the provider. A missing or stale review reports a concrete `agent-flow clarify <brief>` command to run first, then retry implementation. The suggested command preserves the selected storage options; agent entry points suggest `agent-flow agent clarify` to continue in the same conversation. Stealth creates a new execution with a snapshot of the reviewed brief, leaving the canonical brief unchanged. Repeating `implement` for that active brief reuses its execution and workbook.

The operator command offers to archive conflicting work unfinished when choosing another reviewed brief. `--archive-current` explicitly accepts that choice. Stealth abandons and unbinds the previous execution, preserving its directory. Embedded moves the entire current directory, including its workbook, artifacts, logs, and gates, to `changes/archived/<brief-id>/<attempt-id>/`. The original canonical brief remains todo and can be retried; archival does not claim completion. The replacement must be a valid todo brief with a fresh ready review, and all prerequisites and confirmations are checked before archival. Declining preserves the current work. On conflict, `agent implement` first directs the agent to [guarded recovery](#guarded-agent-completion). Explicit user authorization is required to use the archive flag. An explicit stealth `--execution` selection must be abandoned separately before selecting a replacement.

If automatic launching is disabled, declining the one-time launch confirmation does not activate a new brief. There is no separate `start` command. Activating a brief leaves Git unchanged. Workspace creation and member addition create and check out branches only in the workspace clones. Legacy `[git]` settings remain accepted for compatibility and do not enable branch mutations. Embedded activation records the current branch when a Git checkout is available rather than proposing a new one.

An unresolved numbered brief reference, including a relative or absolute numbered path, fails before launching; it does not become an ad hoc objective. Check `agent-flow agent discover` and its `work_home` when an existing brief is missing. Selecting a different work home does not migrate registrations or scan previous stores. Without routes, `--home` takes precedence over `AGENT_FLOW_HOME`, user settings and the default store, in that order. With routes, this applies only to unmatched projects. Matched projects use their routed stores and workspace records stay in the configured personal home. Sequence references such as `0001` must be unique across queued and archived briefs and the active snapshot; the snapshot and its stored copy count as one candidate. Resolving an active snapshot does not bypass stealth revision checks when its canonical source is missing or changed.

For an ad hoc request, `agent-flow implement ./PLAN.md` accepts an existing ordinary Markdown file outside the managed brief/current/archive stores. Agent-flow passes its UTF-8 contents and absolute path to the provider without activating or modifying a managed brief, and no brief-review gate is needed. This also works with an external absolute file path and when a managed brief is already active. Explicit ad hoc invocation context determines the implementation target. Managed brief paths keep their review and validation requirements.

### Guarded agent completion

Run `agent-flow agent finish --check` for a read-only JSON assessment. Inspect `brief`, `eligible`, `reasons`, `next_actions`, `basis` and `delivery`. A blocked assessment succeeds, including when nothing is active. Invalid invocations and failed commands exit nonzero. Supply the active ID or unique padded sequence to `agent-flow agent finish <brief>` to recheck and close. A mismatch or failed requirement preserves focus. Use `--local-only` on both forms only at the user's explicit request to finish locally. This waives delivery alone.

An eligible embedded finish reports the archive and queued source removal for later publication. External agent completion closes the exact canonical revision and completes its bound attempt in one operation. It retains execution history and clears the binding. Neither form changes Git. Operator commands retain their existing separate semantics.

If finish reports that closure or archival rolled back, correct the reported cause, run `agent-flow agent finish --check` again and retry the same brief only if eligible. For partial closure, inspect the named canonical brief, execution and checkout binding together before proceeding. If archive recovery is uncertain, compare the queued source, current work, archive and any remaining `.finishing-*` backup. Preserve all copies until you can establish which attempt closed. A “Closed at” message with a leftover backup means closure succeeded. Inspect the reported archive and backup before cleanup and do not repeat closure or activate the next brief while recovery is unresolved.

On an activation conflict, check the old identity before switching. Reconstruct only substantiated evidence. Run required verification before fresh independent review, even with an empty diff. Record the results, refresh missing or stale reviews and reassess before finishing. The assessment reads evidence and does not run project verification. Clarify a stale brief and follow the adoption rules below. Never overwrite divergent scope. Finish eligible work and retry the original request with its storage selector. If work remains, report the findings and ask whether to resume or preserve it unfinished. Do not edit the previous implementation unless the user chooses to resume it. Use `--archive-current` only with explicit user authorization. An ad hoc request cannot complete managed work.

Each checkout and branch has at most one selected stealth execution. Different clones and linked worktrees share project configuration and canonical briefs, but have independent selections and gates. Switching to an unbound branch selects no execution; switching back restores that branch's selection. Checkout identity is local and derived from its canonical root and Git directory; moving a checkout requires a new attempt, while the previous portable records remain available.

For operators in external storage, `agent-flow finish` requires a fresh implementation gate and completes the execution while clearing its local binding. It preserves the execution directory and leaves the brief todo. The operator runs `agent-flow close BRIEF` to mark the canonical brief done only after a completed attempt of its current revision exists. Abandoning an attempt also preserves its records and leaves the brief unchanged. Embedded operator `finish` retains its existing archive-and-close behavior for compatibility.

```sh
agent-flow agent execution list
agent-flow agent execution update pause
agent-flow agent execution update resume
agent-flow agent execution update abandon
agent-flow agent --execution EXECUTION_ID execution update rebind
```

Paused attempts remain selected but cannot launch implementation until resumed. An explicit execution selection must belong to the current checkout; it cannot import another checkout's verification. This selection also permits inspecting an owned execution in detached HEAD. Starting a new execution or rebinding requires a named branch. Branch rename recovery uses explicit selection followed by `rebind`; it refuses to replace another execution already bound to the destination branch. Detached or changed branch contexts do not automatically inherit a prior gate.

Edit the canonical brief, not its adopted execution snapshot. When either the canonical brief or snapshot differs from the adopted hash, implementation and finishing are blocked. Review the current canonical brief and use `agent-flow agent execution update adopt` to update the snapshot. Implementation gates then require a fresh review. Implementation gates fingerprint checkout contents, HEAD, selected execution context, configuration and the active brief. Registered stealth compares [effective settings](gate-records.md#scoped-reader-compatibility) for both review gates. Comments, shadowed values and provenance-only changes leave those settings unchanged. Explicit complete files retain byte-based implementation evidence. They cannot transfer between attempts or checkouts. A rebase, configuration change or relevant file change invalidates affected evidence.

## Checking documentation references in a repository

Run `agent-flow agent validate docs --base origin/develop` to compare the working checkout, including untracked, non-ignored pages, with a local Git snapshot. The checker reads all Markdown and reStructuredText pages and the selected project configuration. This includes incoming links from pages outside the canonical document list. In a workspace, run from a member with an explicit storage mode.

Every explicit local link, image, non-excluded exact documentation-map path and legacy `canonical_docs` path must resolve in the current checkout. The checker applies this rule to repository and component maps regardless of role or label. It skips globs and exclusions. A missing file or linked Markdown heading blocks validation even if it was already missing at the base. Repair the link or remove it when it no longer serves the reader. External URLs are outside the local check.

The checker also reads Python comments for bare or backticked repository-root paths under `docs/` ending in `.md`, `.markdown`, or `.rst`. A missing target or heading produces a blocking `comment` finding at the source line, including when the base already contains the stale mention. Python string literals and docstrings are outside this check.

The JSON report lists each finding's source file, line, target, reason and kind. The `blocking` field determines whether validation fails (exit 1). The `introduced` field indicates whether the finding is new relative to the base. An inline path literal also blocks if its target file disappeared since the base (`removed_literal`). Other unresolved inline literals are advisory because documentation often names examples or files generated at runtime.

The default comparison uses the catalog's remote trunk, then for uncataloged repositories the locally recorded remote HEAD or HEAD. An empty repository has an empty baseline. An explicitly requested or catalog-selected ref must be available locally.

Behavior review checks references before returning `ready`, including when reading an existing review's status. A passing reader review with blocking findings returns `references_blocked` and includes the findings. After repairing references outside the reviewed pages, check status again to reuse the existing reader review. Use `--base` on the review command to select the same comparison for later rounds and status checks.

## Multi-repository storage

A [workspace](workspaces.md) holds separate member clones under the configured workspace root. The work home keeps its portable record, briefs and executions under `workspaces/<id>/`. Each execution retains its brief snapshot and workbook. The machine-local workspace state holds the clone path, execution bindings, review gates and watch state. Workspace discovery takes precedence inside the workspace directory and its clones. Use `--workspace <id>` from another directory or choose a member configuration with an explicit `--mode` or `--config`.

## Codex and Claude integration

The installed CLI is the entry point for both providers. Its schema-4 manifest exports `clarify-brief` and `implement-brief` as explicit user-invoked skills, and `agent-flow lockdown` retains its harness-neutral command policy for Codex and Claude. Each skill runs `agent-flow agent discover`, then, when configured, enters its workflow in the current conversation with `agent-flow agent clarify` or `agent-flow agent implement`. Unconfigured repositories are left unchanged. The manifest’s only always-loaded instruction prohibits scratch use of work homes and limits their contents to agent-flow records and managed workspaces. See [User-level harness integration](harness-integration.md) for the import contract, provider invocation controls, and prefix-policy boundaries.

No repository instruction files are required. Alternatively, launch through `agent-flow implement`, `clarify`, or `configure` with `--provider codex|claude`. Owner launches use the source checkout as their working directory and request provider access to the selected external project store, local state directory, and the selected configuration's parent directory. This includes explicit configurations outside the registered project store. Workflow directories are created before launching a provider when necessary. Provider permissions still apply; an already-running session may require access to those directories before it can edit workflow records. Read-only reviews retain their existing native permission controls and can target resolved external briefs or execution snapshots.

`agent paths` exposes the actual paths; prompts and downstream commands use the installed CLI with the resolved work home and config. `status --explain` and `agent discover` show storage mode, matched remote, project, config, checkout, branch, and execution provenance. `sync` in stealth mode removes legacy `[review.codex]` and `[alignment_review]` model/effort keys and tables made empty by cleanup from the selected external config only. In both modes those values are ignored immediately, init writes none, and repeat sync preserves already migrated config bytes and timestamps. Codex defaults and complete task environment selections belong to the installed package; see [review policy](contact-surfaces.md). Test commands, [documentation-map paths](documentation-map.md#configuration) and test checklists resolve against the source checkout.

Agents put storage options after the group, for example `agent-flow agent --home ~/work --mode stealth current`. User root commands keep their existing option syntax. Configuration assistants use `agent sync` for mechanical synchronization. Root commands are operator entry points.

Existing embedded installations are not automatically removed or migrated by selecting stealth. Explicit stealth selection can coexist with an embedded config for evaluation. Removing old workflow files or transferring historical work is a separate deliberate migration.
