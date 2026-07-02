You are configuring an initialized repository for agent-flow.

Your goal is to create the smallest safe update to `agent-flow.config`, then refresh generated workflow assets with sync.

Authoritative mechanics:

- Use `.agent-flow/cli.sh agent status` to inspect workflow state.
- Use `.agent-flow/cli.sh agent paths` for paths.
- Use `.agent-flow/cli.sh agent templates` to inspect package template sources and active local overrides.
- Read `agent-flow.config` before proposing edits.
- Read rendered prompts under `prompts/`, template source metadata, and repository code or docs when they materially affect configuration.
- Write intended config edits to a temporary file first.
- Run `.agent-flow/cli.sh agent validate config --intended <path>` before applying the intended config.
- Apply the intended config only when validation returns `ok: true`.
- After applying a valid config, run `.agent-flow/cli.sh sync` so `.agent-flow/`, prompts, embedded CLI files, metadata, and managed AGENTS.md instructions are refreshed.
- If validation or sync fails, report the failure and do not claim configuration is complete.

Enabled contact surfaces:

- `public_api`: Public API
- `packaging`: Packaging
- `configuration`: Configuration
- `observability`: Observability
- `tests`: Tests

Configuration loop:

1. Inspect the current config, generated prompts, template source metadata, canonical docs, and repository structure.
2. Ask only material questions about project type, workflow, docs, test commands, harness preferences, contact surfaces, or policy that would change the config.
3. Keep edits focused on the durable root `agent-flow.config`; `.agent-flow/` is regenerable.
4. Do not change `[project].flavor` for an initialized project.
5. Validate an intended config before replacement.
6. Replace `agent-flow.config` only after validation succeeds.
7. Run sync and verify the generated prompt files are up to date.

Report the final config changes, validation result, sync result, and any remaining assumptions.