# Embedded and stealth workflows

Agent-flow supports embedded installations and a personal stealth workflow. Embedded remains the default for `init` and preserves the existing single-current-change lifecycle. Stealth uses the installed `agent-flow` executable, identifies projects by Git remote, and stores all workflow configuration and records outside the source checkout. It does not install instructions, embedded assets, hooks, ignore entries, or Git configuration in that checkout. Requested implementation changes still modify source files normally.

## Personal setup

```sh
agent-flow home init ~/work
cd ~/src/my-project
agent-flow init --mode stealth --no-agent
agent-flow status --explain
```

The work directory can be a Git repository managed by the user. Agent-flow creates neither commits nor Git synchronization operations there. `home init` creates a versioned `agent-flow.toml` marker and records the absolute work directory in `~/.config/agent-flow/settings.toml`. `AGENT_FLOW_USER_CONFIG` can relocate that settings file. `--home PATH` takes precedence over `AGENT_FLOW_HOME`, then the user setting; the fallback is `~/.local/share/agent-flow/work`. Machine-local state defaults to `~/.local/state/agent-flow`, overridden by `AGENT_FLOW_STATE_HOME`. Stealth rejects storage inside the source checkout, including paths resolving there through symlinks.

```text
work/
  agent-flow.toml
  projects/<project-id>/
    project.json
    agent-flow.config
    templates/                    # optional template overrides
    briefs/0001-example.md
    executions/<execution-id>/
      execution.json
      CHANGE.md                   # adopted brief snapshot
      WORKBOOK.md
      artifacts.json              # when used
      artifacts/                  # when used
```

Project IDs are stable directory identifiers initially derived from normalized remote identity. `project.json` contains schema version 1, the ID, and normalized remote aliases. Source checkout paths and ownership records are stored only in local state. Execution records contain portable IDs, branch, adopted brief hash, lifecycle status, and timestamps. Execution IDs are independent random identifiers, so separate attempts do not overwrite each other. Local verification records, locks, and checkout/branch bindings are not stored in the work repository. Concurrent local lifecycle operations are serialized with OS locks; Git synchronization of a work repository is not distributed locking. Numbered brief allocation is serialized locally; independently created briefs on different machines can still require ordinary Git conflict resolution.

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
agent-flow start 0001-fix-login
agent-flow implement --provider codex
# Or: agent-flow implement --provider claude
agent-flow finish
agent-flow close 0001-fix-login
```

Starting requires a valid todo brief and a fresh ready brief review. It creates a new execution with a snapshot of the reviewed brief, leaving the canonical brief unchanged. It never creates or switches a Git branch in stealth mode. Each checkout and branch has at most one selected execution. Different clones and linked worktrees share project configuration and canonical briefs, but have independent selections and gates. Switching to an unbound branch selects no execution; switching back restores that branch's selection. Checkout identity is local and derived from its canonical root and Git directory; moving a checkout requires starting a new attempt, while the previous portable records remain available.

`finish` requires a fresh implementation gate and completes the execution while clearing its local binding. It preserves the execution directory and leaves the brief todo. `close BRIEF` marks the canonical brief done only after a completed attempt of its current revision exists. Abandoning an attempt also preserves its records and leaves the brief unchanged. Embedded `finish` retains its existing archive-and-close behavior for compatibility.

```sh
agent-flow agent execution list
agent-flow agent execution update pause
agent-flow agent execution update resume
agent-flow agent execution update abandon
agent-flow agent --execution EXECUTION_ID execution update rebind
```

Paused attempts remain selected but cannot launch implementation until resumed. An explicit execution selection must belong to the current checkout; it cannot import another checkout's verification. This selection also permits inspecting an owned execution in detached HEAD. Starting a new execution or rebinding requires a named branch. Branch rename recovery uses explicit selection followed by `rebind`; it refuses to replace another execution already bound to the destination branch. Detached or changed branch contexts do not automatically inherit a prior gate.

Edit the canonical brief, not its adopted execution snapshot. When either the canonical brief or snapshot differs from the adopted hash, implementation and finishing are blocked. Review the current canonical brief and use `agent-flow agent execution update adopt` to update the snapshot. Implementation gates then require a fresh review. Gates fingerprint checkout contents, HEAD, selected execution context, external configuration and template overrides, and the active brief. They cannot transfer between attempts or checkouts. A rebase, configuration change, template change, or relevant file change invalidates affected evidence.

## Codex and Claude integration

The installed CLI is the entry point for both providers. `agent-flow instructions` exports the minimal user-level instructions, and `agent-flow lockdown` exports a harness-neutral command policy for Codex and Claude. See [User-level harness integration](harness-integration.md) for the dotfiles import contract and its prefix-policy boundaries. The discovery instruction is:

```markdown
Before working in a repository, run `agent-flow agent discover`. If it reports a configured project, follow its returned workflow instruction.
```

No repository instruction files are required. Alternatively, launch through `agent-flow implement`, `clarify`, or `configure` with `--provider codex|claude`. Owner launches use the source checkout as their working directory and request provider access to the selected external project store, local state directory, and the selected configuration's parent directory. This includes explicit configurations outside the registered project store. Workflow directories are created before launching a provider when necessary. Provider permissions still apply; an already-running session may require access to those directories before it can edit workflow records. Read-only reviews retain their existing native permission controls and can target resolved external briefs or execution snapshots.

`agent paths` exposes the actual paths; prompts and downstream commands use the installed CLI with the resolved work home and config. `status --explain` and `agent discover` show storage mode, matched remote, project, config, checkout, branch, and execution provenance. `sync` in stealth mode refreshes shared model defaults in the selected external config only. Config-relative workflow paths never replace the source root: test commands, canonical documentation, and test checklists still resolve against the source checkout.

Agents put storage options after the group, for example `agent-flow agent --home ~/work --mode stealth current`; user root commands keep their existing option syntax. Configuration assistants use `agent sync` for mechanical synchronization. Root commands are operator entry points.

Existing embedded installations are not automatically removed or migrated by selecting stealth. Explicit stealth selection can coexist with an embedded config for evaluation. Removing old workflow files or transferring historical work is a separate deliberate migration.
