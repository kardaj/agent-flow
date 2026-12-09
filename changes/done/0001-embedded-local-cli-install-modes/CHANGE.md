---
id: 0001-embedded-local-cli-install-modes
sequence: 1
slug: embedded-local-cli-install-modes
status: done
created_at: 2026-06-30T07:23:41+02:00
started_at: 2026-07-01T08:08:56+02:00
finished_at: 2026-07-02T10:24:58+02:00
branch: change/0001-embedded-local-cli-install-modes
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - tests
---
# Change Brief

## Request
Support two installation modes for agent-flow: a management CLI invoked through `uvx agent-flow`, and a committed embedded project-local CLI invoked through `<project-root>/.agent-flow/cli.sh`. The management CLI owns installation, sync, migration-style maintenance, and future management workflows such as feedback collection from archived workbooks. The embedded CLI owns the normal project workflow commands used by humans and agents inside an initialized project.

## Current Behavior
The package exposes one `agent-flow` console script from `pyproject.toml`. `agent-flow init` writes `<project-root>/.agent-flow/config.toml`, copies templates into `.agent-flow/templates`, renders root `prompts/`, creates `changes/briefs`, `changes/current`, and `changes/done`, updates `.gitignore`, and can update `AGENTS.md`. `agent-flow upgrade` re-renders prompts from the project-local templates. There is no `sync` command, no `<project-root>/.agent-flow/cli.sh`, no embedded offline CLI artifact, no management/local CLI contract, and generated workbooks do not record which agent-flow CLI version created them.

## Desired Behavior
`uvx agent-flow` is the management CLI. It must initialize and sync projects without requiring agent-flow to be installed into the target project environment. `agent-flow init` must be able to create a project-local embedded installation that works independently after the `uvx` process exits.

The embedded installation must be committed to the host project and must be fully usable offline. The canonical embedded command is `<project-root>/.agent-flow/cli.sh`; no separate root wrapper such as `bin/agent-flow` is required. `<project-root>/.agent-flow/cli.sh` must execute a committed zipapp-style artifact such as `<project-root>/.agent-flow/agent-flow.pyz` that contains the agent-flow workflow CLI and its runtime dependencies needed for project-local operation.

The embedded CLI must expose the user workflow and agent workflow commands for an initialized project, including durable brief creation, clarification handoff, start/implement/finish workflow commands, status/path/current inspection, validation commands, workbook commands, artifact commands, and quality-gate commands. The management CLI must own `init`, `sync`, install/migration maintenance, and future management-only workflows such as collecting feedback from workbooks to generate feature requests for the agent-flow project.

`agent-flow sync` must be the authoritative mechanism that updates local embedded files. It must overwrite the whole `.agent-flow/` directory content, then write the refreshed embedded artifact, `<project-root>/.agent-flow/cli.sh`, templates, config, and any other managed assets for the configured project flavor. Before overwriting, `sync` must read existing `<project-root>/.agent-flow/config.toml`, preserve existing user/project config values, and merge in newly introduced default config keys when the package adds them.

Only assets relevant to the configured project flavor should be installed. The implementation does not need to enforce flavor immutability; if a project flavor changes in config, `sync` may install the assets for the currently configured flavor.

For Python projects, `sync` must update `pyproject.toml` with `[tool.agent-flow]` metadata that points to the embedded local CLI, for example `mode = "embedded"` and `local_cli = ".agent-flow/cli.sh"`. It must not add a root wrapper command and must not force a `[project.scripts]` entry for the host project.

Generated workbooks must include frontmatter recording the agent-flow CLI version that generated the workbook. The version should come from the package version source, currently `agent_flow.__version__`.

## Context
This is a Python library change with public CLI, packaging, configuration, observability, and test implications. The design goal is that a developer can run `uvx agent-flow init` once, commit the generated embedded agent-flow assets, and then humans or agents can use `.agent-flow/cli.sh ...` later without depending on the global management CLI, network access, or package index availability.

The current repo has compact workflow code in `agent_flow/cli.py`, `agent_flow/workflow.py`, `agent_flow/config.py`, `agent_flow/project.py`, and `agent_flow/brief.py`, with templates under `agent_flow/assets/templates`. Existing tests in `tests/test_workflow.py` cover init, prompts/templates, brief lifecycle, gates, and clarification launch behavior.

## Edge Cases
If `<project-root>/.agent-flow/config.toml` exists before `sync`, config values must be preserved even though the directory is otherwise overwritten. New default config keys must be added without dropping existing project-specific values.

If `.agent-flow/` contains stale embedded artifacts, `sync` must replace them with the current package's embedded artifact and templates.

If `.agent-flow/` contains local state such as gate records, artifact registries, or unmanaged files, the requested overwrite semantics mean those files may be removed unless they are explicitly regenerated or migrated by the implementation.

If the host project has no `pyproject.toml`, Python-specific `[tool.agent-flow]` metadata should be skipped or handled with a clear management CLI message rather than failing unrelated sync work.

If `pyproject.toml` already has `[tool.agent-flow]`, sync must update the agent-flow keys it owns while preserving unrelated TOML content.

If the configured flavor changes, sync should install assets for the current config flavor without raising an error solely because the previous flavor differed.

If the embedded zipapp cannot be built with all required runtime dependencies, the implementation must fail sync with a clear error instead of writing a partial offline installation.

## Behavioral Test Scenarios
`agent-flow init --flavor python-lib` creates `<project-root>/.agent-flow/cli.sh`, a committed-style embedded zipapp artifact, `<project-root>/.agent-flow/config.toml`, flavor-relevant templates/assets, workflow directories, rendered prompts, and the existing AGENTS.md/gitignore updates expected today.

After init, invoking `.agent-flow/cli.sh agent status` in the initialized project returns the same machine-readable project status shape expected from the workflow CLI.

`agent-flow sync` reads existing `<project-root>/.agent-flow/config.toml`, overwrites stale `.agent-flow/` content, preserves existing config values, adds new default config keys, and writes a fresh `<project-root>/.agent-flow/cli.sh` plus embedded zipapp artifact.

For a Python project with `pyproject.toml`, sync writes or updates `[tool.agent-flow]` metadata with `mode = "embedded"` and `local_cli = ".agent-flow/cli.sh"` while preserving unrelated pyproject content and without adding `[project.scripts]`.

For non-Python flavors such as Swift app or web/Bun app, sync still writes `<project-root>/.agent-flow/cli.sh` and the embedded zipapp artifact, but does not require a Python project entry point or a root wrapper.

Sync installs only flavor-relevant assets for the configured flavor and replaces stale assets from a previously synced flavor when `.agent-flow/` is overwritten.

Starting a managed change creates `WORKBOOK.md` with frontmatter containing the generating agent-flow CLI version.

Existing workflow tests for brief creation, current change lifecycle, gate freshness, prompt rendering, and agent machine-readable commands continue to pass through the embedded CLI path where practical.

## Non-Goals
Do not add a root wrapper such as `bin/agent-flow`.

Do not force a `[project.scripts]` entry into host Python projects.

Do not enforce project flavor immutability.

Do not require the host project to install agent-flow into its own Python environment for embedded operation.

Do not implement the future workbook feedback collection workflow beyond leaving the management/local CLI split able to host it later.

Do not redesign the Change Brief format beyond the workbook version frontmatter needed by this change.

## Open Questions
None after clarification.

## Accepted Assumptions / Risks
Accepted: the embedded CLI artifact should be zipapp-style and committed under `.agent-flow/`.

Accepted: `<project-root>/.agent-flow/cli.sh` is the canonical local command and no wrapper is needed.

Accepted: `agent-flow sync` overwrites `.agent-flow/` content while preserving and migrating config values.

Accepted: Python project integration is `[tool.agent-flow]` metadata only.

Risk: a committed zipapp may increase repository size and requires a reliable build path for bundling runtime dependencies.

Risk: overwriting all of `.agent-flow/` can remove local gate records or other state currently stored there; the implementation must either document this clearly or intentionally migrate any state that remains required after sync.

Risk: separating management and embedded CLI responsibilities may require compatibility shims so existing users are not surprised by command movement.

## High-Level Implementation Notes
Introduce a sync/install abstraction that can build or copy a zipapp-style embedded artifact containing the workflow CLI and required dependencies, then write `<project-root>/.agent-flow/cli.sh` to execute it.

Split CLI responsibilities in code so the management entry point exposed by the package can own `init`, `sync`, and management-only commands, while the embedded artifact exposes project workflow commands. Shared workflow functions should remain importable and tested rather than duplicated.

Add config migration/merge behavior that loads existing config before deleting `.agent-flow/`, deep-merges new defaults with existing values, and writes the merged config back after regeneration.

Add pyproject metadata update support using a structured TOML approach where available, preserving unrelated file content as much as practical. If exact formatting preservation is not practical in the first pass, the behavior and tradeoff must be explicit in tests or notes.

Add workbook frontmatter rendering support to the workbook template and fallback workbook text, using `agent_flow.__version__`.

## Acceptance Criteria
A developer can run `uvx agent-flow init` in a target project, commit `.agent-flow/`, and later run `.agent-flow/cli.sh agent status` without network access or a global agent-flow install.

`agent-flow sync` fully refreshes `.agent-flow/` from the management package while preserving existing config values and adding newly introduced defaults.

Python projects receive `[tool.agent-flow]` metadata pointing to `<project-root>/.agent-flow/cli.sh`, with no generated wrapper and no forced `[project.scripts]` entry.

Swift and Bun/web projects use the same `<project-root>/.agent-flow/cli.sh` embedded command without Python-specific entry point requirements.

Embedded assets are scoped to the configured flavor.

New workbooks include frontmatter with the generating agent-flow CLI version.

Focused tests cover init/sync embedding, config preservation and default migration, pyproject metadata behavior, embedded CLI invocation, flavor-scoped assets, and workbook version stamping.

## Review Checklist
Confirm the public command contract clearly separates management CLI behavior from embedded workflow CLI behavior.

Confirm the embedded artifact can realistically run offline with required dependencies.

Confirm sync overwrite semantics do not silently destroy required workflow state, or that any destructive behavior is intentional and documented.

Confirm pyproject updates preserve unrelated content and avoid `[project.scripts]`.

Confirm workbook version frontmatter is generated for both templated and fallback workbook creation paths.
