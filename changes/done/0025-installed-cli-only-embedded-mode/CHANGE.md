---
id: 0025-installed-cli-only-embedded-mode
sequence: 25
slug: installed-cli-only-embedded-mode
status: done
created_at: 2026-10-14T09:38:41+02:00
started_at: 2026-10-14T09:55:21+02:00
finished_at: 2026-10-19T15:38:03+02:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - external_integrations
---
# Change Brief

## Request

Remove the embedded binary from embedded mode. An embedded repository keeps only its committed `agent-flow.config` and Change Briefs; agents and humans run the installed `agent-flow` tool, and user-level harness instructions (from the tool manifest) make agents call `agent-flow agent discover`, so repositories no longer carry agent-flow instructions in `AGENTS.md`. `sync` removes `<project-root>/.agent-flow/cli.sh`, `<project-root>/.agent-flow/agent-flow.pyz`, and the managed `AGENTS.md` block, and the tool manifest drops every `<project-root>/.agent-flow/cli.sh` spelling. Template overrides are no longer needed and are removed.

## Desired Behavior

Embedded mode stops shipping its own CLI: like stealth, it is driven by the one installed `agent-flow` executable, so there is a single CLI, a single command prefix in harness policy, and no generated binary or instruction block committed to host repositories. Each mode keeps its existing storage layout and lifecycle behavior. Discovery in an embedded repository returns `agent-flow agent …` commands, and every rendered prompt names that command.

Running `agent-flow sync` in an existing embedded repository is the migration. It deletes `<project-root>/.agent-flow/cli.sh`, `<project-root>/.agent-flow/agent-flow.pyz`, any files left under `.agent-flow/templates/`, and the `.agent-flow/` directory itself once empty; removes the `<!-- agent-flow:start -->`…`<!-- agent-flow:end -->` block from the configured `AGENTS.md` path while keeping all other content, deleting the file when nothing else remains; and removes the `[tool.agent-flow]` table from `pyproject.toml`. The user runs `sync` manually in each embedded repository after upgrading; there is no transition period in which the old wrapper prefixes stay allowed.

Things that existed only to support the embedded binary or repository instructions go away:

- The separate embedded Click group and its entry point; `agent-flow lockdown`, `agent-flow manifest`, and `agent-flow instructions` describe only the `agent-flow` prefix.
- `agent-flow install codex`, which wrote a repo-local skill and the `AGENTS.md` block.
- `sync`'s automatic reinstall of the global `uv tool` copy when run from this source checkout; a developer reinstalls manually with `uv tool install --force --reinstall .`.
- Template overrides in both storage modes: prompts and brief templates always render from the package, `agent templates` is removed, and gate fingerprints no longer include override directories.

## Critical Contact Surfaces

### public_api

- `agent-flow sync` in an embedded repository
  - purpose: an operator migrates a repository to installed-CLI-only embedded mode, or refreshes one already migrated.
  - outputs: deletes `<project-root>/.agent-flow/cli.sh`, `<project-root>/.agent-flow/agent-flow.pyz`, `.agent-flow/templates/` and then `.agent-flow/` when empty; deletes the Codex skill `<skill-directory>/SKILL.md` that `install codex` wrote under the configured `adapters.codex.skill_dir` (default `.agents/skills/agent-flow`) whenever it exists, edited or not, then removes that directory when empty; edits `AGENTS.md` to remove the managed block and edits `pyproject.toml` to remove the `[tool.agent-flow]` table; still refreshes model defaults, workflow directories, and `.gitignore` entries. It no longer prints `Local CLI:` or `Embedded artifact:` lines. A second run changes nothing.
  - errors: unchanged config-validation and missing-config failures. It never creates a wrapper, binary, or instruction block, and never adds pyproject metadata.
- `agent-flow init` in embedded mode
  - purpose: an operator sets up a new embedded repository.
  - inputs: the `--agents-md/--no-agents-md` flags are removed; other options are unchanged.
  - outputs: `agent-flow.config` and the workflow directories, then the optional configuration assistant as today; no `.agent-flow/`, `AGENTS.md` change, or pyproject metadata.
  - errors: passing `--agents-md` or `--no-agents-md` fails with Click's no-such-option usage error, exit status 2, before any file is written.
- `agent-flow manifest`, `agent-flow lockdown`, `agent-flow instructions`
  - purpose: the harness renderer exports agent-flow's policy and instructions; callers supply no new arguments.
  - outputs: the same JSON or text shapes as today, describing only the `agent-flow` prefix; the discovery instruction no longer offers the `<project-root>/.agent-flow/cli.sh` alternative.
  - errors: unchanged.
- `agent-flow agent discover` and `agent-flow agent prompt <mode>` in an embedded repository
  - purpose: an agent learns which workflow commands to run.
  - outputs: the returned instruction and every rendered prompt name `agent-flow agent …`; no output mentions `<project-root>/.agent-flow/cli.sh`.
- `agent-flow install`
  - purpose: a script or user that still calls it learns it no longer exists.
  - errors: Click's unknown-command usage error, exit status 2.
- `agent-flow agent templates`
  - purpose: an agent that still calls it learns it no longer exists.
  - errors: Click's unknown-command usage error, exit status 2. `agent config` help output stops mentioning template sources and override directories.
- `<project-root>/.agent-flow/cli.sh` in a repository not yet re-synced
  - purpose: an agent following an old `AGENTS.md` block still invokes the wrapper.
  - behavior: the stale wrapper and binary keep running whatever version they contain, but the harness no longer allows or unsandboxes that prefix, so the call prompts or is denied until the operator runs `agent-flow sync`.

### packaging

- A developer or agent working in an embedded repository must have `agent-flow` installed on `PATH`; nothing in the repository provides a fallback. Without it, invocations fail with the shell's command-not-found error.
- The package no longer builds a zipapp, so the bundled-dependency list and zipapp build failure paths disappear; the wheel and source distribution still ship `tool-manifest.toml`.

### configuration

- A config author whose `agent-flow.config` still sets `instructions.update_agents_md`, `instructions.agents_md_path`, `integration.update_pyproject`, or `adapters.codex.skill_dir` sees validation pass; these keys are accepted for compatibility and have no effect, like the legacy `[git]` keys. The exceptions: `sync` reads `instructions.agents_md_path` to find the `AGENTS.md` file to clean, defaulting to `AGENTS.md`, and `adapters.codex.skill_dir` to find the Codex skill to delete, defaulting to `.agents/skills/agent-flow`.
- `agent config` help and the configure assistant's guidance describe the retired keys as legacy and no longer mention `<project-root>/.agent-flow/cli.sh`, `<project-root>/.agent-flow/agent-flow.pyz`, or `.agent-flow/templates`.
- `init` writes no `[instructions]` section.

### external_integrations

- The operator who maintains a user-level harness (for example dotfiles that import `agent-flow manifest`, `lockdown`, and `instructions`) regenerates it after upgrading and gets rules, sandbox exclusions, and instructions for the `agent-flow` prefix only. The discovery instruction reads: run `agent-flow agent discover`; if configured, follow its returned instruction.
- Until the operator regenerates the harness, agents keep the old policy and instructions: `agent-flow agent …` still works, and the stale `<project-root>/.agent-flow/cli.sh` allowances remain but point at files `sync` has removed, so following them fails with the shell's file-not-found error.

## Context

- Embedded mode was created by brief 0001 so a repository could run agent-flow offline after a one-off `uvx agent-flow init`, via a committed zipapp and `<project-root>/.agent-flow/cli.sh`. The tool is now installed on every machine by the user's harness bootstrap, and the manifest already injects discovery instructions into each agent's user-level `AGENTS.md`/`<user-instructions-directory>/CLAUDE.md`.
- `sync_project` rebuilds the zipapp, rewrites `cli.sh`, upserts `[tool.agent-flow] mode/local_cli` into `pyproject.toml`, and writes the `AGENTS.md` block; `_refresh_global_tool` reinstalls the global tool only when the zipapp bytes changed.
- `cli.py` has `cli` (installed) and `embedded_cli` (zipapp) groups; `harness.command_policy` enumerates both, and `harness.EMBEDDED_COMMANDS` and `tool-manifest.toml` list four `cli.sh` spellings.
- `storage.cli_command` returns `<project-root>/.agent-flow/cli.sh` for embedded paths; prompts, `discover`, the configure-assistant guidance in `config.py`, and the `install codex` skill derive their command text from it or hardcode it.
- Template overrides load from `.agent-flow/templates/` (embedded) or `<project store>/templates/` (stealth) ahead of package templates, are reported by `agent templates`, and are part of gate fingerprints. No configured project uses them.
- `__version__` has never been bumped from `0.1.0`, so a version requirement in config could not yet distinguish installs.
- This repository is itself an embedded installation: its `AGENTS.md` carries the managed block and a maintenance note about the global-tool refresh, and `pyproject.toml` carries `[tool.agent-flow]`.

## Edge Cases

`AGENTS.md` without the managed markers but with the legacy `## Agent Workflow` heading that `sync` used to replace: leave it unchanged; only the marked block is removed.

`AGENTS.md` whose only content is the managed block: the file is deleted. Content before or after the block is kept with surrounding blank lines normalized as today's block replacement does.

`.agent-flow/` containing unmanaged files other than `cli.sh`, `agent-flow.pyz`, and `templates/`: those files are left in place and the directory is kept.

`pyproject.toml` missing, or present without `[tool.agent-flow]`: nothing changes. When the table has keys besides `mode` and `local_cli`, the whole table is still removed because agent-flow owned it.

A repository with `instructions.update_agents_md = false` or a custom `agents_md_path`: `sync` still removes the managed block from the configured path, since the block is never wanted anymore.

Stealth mode: `sync` changes nothing in the source checkout, as today. A stealth project store that contains a `templates/` directory is left on disk but no longer read.

Gate records created before this change include override-directory fingerprints; after the change they may report stale once, and a fresh review records the new fingerprint.

## Behavioral Test Scenarios

- Given a disposable embedded project created by the current `init` (with `cli.sh`, `agent-flow.pyz`, a managed `AGENTS.md` block surrounded by user content, `<project-root>/.agent-flow/templates/prompts/implement.md.j2`, and `[tool.agent-flow]` in `pyproject.toml`), when the operator runs `agent-flow sync`, then the wrapper, binary, templates, and empty `.agent-flow/` are gone, `AGENTS.md` keeps only the user content, the pyproject table is gone while other pyproject content is unchanged, and a second `sync` leaves every file byte-identical.
- Given a disposable embedded project with a hand-edited `<project-root>/.agents/skills/agent-flow/SKILL.md` and an unrelated `<project-root>/.agents/skills/other/SKILL.md`, when the operator runs `agent-flow sync`, then the agent-flow skill file and its empty directory are gone and the other skill is untouched.
- Given a disposable embedded project whose `.agents/skills/agent-flow/` holds `<skill-directory>/SKILL.md` plus another file, when the operator runs `agent-flow sync`, then `<skill-directory>/SKILL.md` is deleted and the other file and directory remain.
- Given a disposable embedded project whose `AGENTS.md` contains only the managed block, when the operator runs `agent-flow sync`, then `AGENTS.md` no longer exists.
- Given a disposable embedded project whose `AGENTS.md` has a markerless legacy `## Agent Workflow` section and no managed markers, when the operator runs `agent-flow sync`, then `AGENTS.md` is byte-identical.
- Given a disposable stealth-registered checkout, when the operator runs `agent-flow sync`, then no file in the source checkout is created, changed, or deleted.
- Given a disposable embedded project whose `.agent-flow/` also holds an unmanaged file, when the operator runs `agent-flow sync`, then that file and the directory remain and the managed files are gone.
- Given a fresh directory, when the operator runs `agent-flow init`, then it creates `agent-flow.config` and the workflow directories, and creates no `.agent-flow/`, `AGENTS.md`, or `[tool.agent-flow]` table.
- Given a disposable embedded project, when an agent runs `agent-flow agent discover` and `agent-flow agent prompt implement|clarify|review|review-brief|alignment-review`, then every command named in the output starts with `agent-flow agent` and none mentions `<project-root>/.agent-flow/cli.sh`.
- Given a config that sets `instructions.update_agents_md = false`, `instructions.agents_md_path = "docs/AGENTS.md"`, `integration.update_pyproject = true`, and `adapters.codex.skill_dir = "tools/codex-skill"` with a `<skill-directory>/SKILL.md` there, when the operator runs `agent-flow agent validate config` and `agent-flow sync`, then validation passes, `sync` removes the managed block from `<project-root>/docs/AGENTS.md` and deletes `<project-root>/tools/codex-skill/SKILL.md` and its then-empty directory, and writes no pyproject metadata.
- Given any directory, when the operator runs `agent-flow manifest`, `agent-flow lockdown`, and `agent-flow instructions`, then no rule, sandbox exclusion, or instruction mentions `cli.sh`, and the policy still allows `agent-flow agent` and denies every operator root command enumerated from the CLI registry.
- Given a fresh directory, when the operator runs `agent-flow init --no-agents-md` or `agent-flow init --agents-md`, then each exits 2 with Click's no-such-option error and the directory stays empty.
- Given a disposable project, when a user runs `agent-flow install codex` or an agent runs `agent-flow agent templates`, then each exits 2 with Click's unknown-command error.
- Given a disposable embedded project with a file under `.agent-flow/templates/prompts/`, before `sync` is run, when an agent renders `agent-flow agent prompt implement`, then the output matches the package template, not the override.
- Given a disposable stealth project whose store has a `templates/` override, when an agent renders a prompt, then the package template is used and the store's `templates/` directory is untouched.
- Given a disposable embedded project with a brief-template override under `.agent-flow/templates/`, before `sync` is run, when the operator runs `agent-flow new example`, then the created brief matches the package brief template.
- Given a disposable project with a fresh implementation-review gate, when a file is added or changed under `.agent-flow/templates/` (embedded) or the store's `templates/` (stealth), then `agent-flow agent gate status --gate implementation-review` still reports the gate fresh.

## Non-Goals

- No required-version or compatibility check between `agent-flow.config` and the installed tool; that belongs in a later brief once releases bump the version.
- No compatibility period for `<project-root>/.agent-flow/cli.sh` prefixes in the manifest or lockdown policy.
- No automatic discovery of, or migration across, all embedded repositories on a machine; the operator runs `sync` per repository.
- No change to stealth storage layout, brief lifecycle, gates semantics, or the user-level instruction text beyond dropping the `cli.sh` alternative.
- No change to `.gitignore` management.

## Open Questions

None.

## Accepted Assumptions / Risks

- Approved: the version check is out of scope; `embedded_cli` is deleted; `sync` removes the pyproject table and `integration.update_pyproject` is accepted and ignored; `sync` always removes the managed `AGENTS.md` block and `update_agents_md`/`agents_md_path` are retired the same way; `install` is removed; `init --agents-md/--no-agents-md` is removed; the global-tool refresh is removed; `sync` deletes a generated Codex skill whenever it finds one; template overrides are not needed.
- Assumed from "no need for template overrides": override support is removed in both storage modes, and `adapters.codex.skill_dir`, which only `install codex` used, is retired with it.
- Risk: agents in repositories not yet re-synced hit a denied or prompting `<project-root>/.agent-flow/cli.sh` call until the operator runs `sync`.
- Risk: teammates or cloud agents without the installed tool or user-level instructions no longer see agent-flow guidance in the repository.
- Risk: machines can run different installed versions against the same committed config; accepted until the version check exists.

## High-Level Implementation Notes

Have `storage.cli_command` return `agent-flow` for embedded paths so all prompt and discovery text follows. Replace `_refresh_project_files` with a cleanup step that removes the wrapper, binary, `templates/`, the empty `.agent-flow/`, the marked `AGENTS.md` block, and the pyproject table, then creates workflow directories and manages `.gitignore` as today; delete the zipapp build, `_write_local_cli`, `_refresh_global_tool`, and their helpers and constants. Collapse `command_policy` to the installed group, drop `EMBEDDED_COMMANDS`, and update `tool-manifest.toml` and `harness.INSTRUCTIONS` together so the existing registry comparison test still holds. Point template rendering at package templates only and drop the override directory from `ProjectPaths`, gate fingerprints, and the stealth store path list. Remove `agent-flow.pyz`, `cli.sh`, the managed block, and `[tool.agent-flow]` from this repository by running the new `sync`. In this repository's project-specific `AGENTS.md` guidance, drop the global-refresh paragraph, replace "keep `.agent-flow/` focused on regenerable installation assets and templates" with the fact that embedded mode commits only `agent-flow.config` and `changes/`, and make the CLI-testing rule name the installed `agent-flow` entry point instead of wrappers. Update `docs/storage-modes.md`, `docs/harness-integration.md`, `docs/testing.md`, [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md), and `docs/contact-surfaces.md` where they mention the wrapper or template overrides, `setup-reference.md.j2`, and the subprocess test helpers that invoke `<project-root>/.agent-flow/cli.sh` so they invoke the installed CLI from the disposable project.

## Acceptance Criteria

- No runtime support, template, user-facing doc, or manifest refers to `<project-root>/.agent-flow/cli.sh`, `agent-flow.pyz`, the embedded group, `install codex`, `agent templates`, or template overrides, except `sync`'s cleanup of those files and the regression tests that prove their removal.
- `sync` migrates an existing embedded repository as described, is idempotent, and preserves unrelated `AGENTS.md`, `.agent-flow/`, and `pyproject.toml` content.
- `init` creates no instructions, wrapper, binary, or pyproject metadata.
- Discovery and every rendered prompt in embedded mode name `agent-flow agent` commands.
- `manifest`, `lockdown`, and `instructions` cover only the `agent-flow` prefix, and the registry comparison test passes.
- Retired config keys validate and have no effect beyond `agents_md_path` locating the block to remove.
- This repository has been re-synced and its `AGENTS.md` keeps only project-specific instructions, none of which describe `.agent-flow/` assets, templates, wrappers, or the global-tool refresh.
- The CI steps in `AGENTS.md` pass.

## Review Checklist

- Confirm `sync` never deletes content outside the managed markers, unmanaged `.agent-flow/` files, or unrelated pyproject tables.
- Confirm stealth `sync` still writes nothing into the source checkout.
- Confirm the lockdown policy still denies every operator root command and that no allowed prefix was widened.
- Confirm subprocess tests exercise the installed `agent-flow` entry point from disposable projects rather than an in-process shortcut.
