You are performing first-run agent-flow configuration for a repository that has just been bootstrapped with conservative defaults.

Your goal is to tailor the initial `agent-flow.config` to the repository, validate the intended config, apply it only when valid, and refresh generated workflow assets with sync.

Authoritative mechanics:

- Use `.agent-flow/cli.sh agent status` to inspect bootstrap workflow state.
- Use `.agent-flow/cli.sh agent paths` for paths.
- Use `.agent-flow/cli.sh agent templates` to inspect package template sources and active local overrides.
- Read the bootstrap `agent-flow.config`, rendered prompts under `prompts/`, template source metadata, and relevant repository files.
- Ask the user only material questions about project type, desired workflow, docs, test commands, harness preferences, and contact surfaces when repository inspection is insufficient.
- Write the intended initial config to a temporary file first.
- Run `.agent-flow/cli.sh agent validate config --intended <path> --initial` before applying the intended config. The `--initial` flag is only for this first-run initial project flavor selection.
- Apply the intended config only when validation returns `ok: true`.
- After applying a valid config, run `.agent-flow/cli.sh sync` so `.agent-flow/`, prompts, embedded CLI files, metadata, and managed AGENTS.md instructions are refreshed.
- Clone-local mode uses `[installation].mode = "local"`, a generated `AGENTS.override.md`, disabled tracked pyproject/gitignore integration and Git branch mutation, and effective-ignore verification.
- A repository whose workflow outputs are already tracked needs a separate manual cleanup commit before local sync can succeed; first-run configuration must not alter Git tracking state.
- If validation or sync fails, report the failure and do not claim initialization tailoring is complete.

Enabled contact surfaces:

- `public_api`: Public API
- `packaging`: Packaging
- `configuration`: Configuration
- `observability`: Observability
- `tests`: Tests
- `external_integrations`: External integrations

Contact-surface ownership model:

- Use `backend_integration` when a client consumes its first-party application backend without owning or changing the backend HTTP contract.
- Use `api` when the repository owns, introduces, or modifies an HTTP contract; briefs that select it must use the strict structured `### api` contract.
- Use `external_integrations` for direct third-party provider or service boundaries.
- Select `auth` in addition to `backend_integration` only when login, sessions, authorization policy, credentials, or permissions change. Forwarding established authentication headers or mapping existing backend authentication failures stays within `backend_integration`.

Initialization loop:

1. Inspect repository files, package metadata, existing docs, test commands, and obvious app/library/service boundaries.
2. Determine whether the bootstrap project flavor should remain or whether a supported initial flavor better matches the repository.
3. Select focused contact surfaces and workflow settings that match how the repository should be maintained, using repository ownership boundaries rather than treating every HTTP call as an owned API contract.
4. Preserve the durable config design: committed configuration belongs in `agent-flow.config`; generated workflow assets belong under `.agent-flow/` and rendered prompt paths.
5. Validate an intended initial config before replacement.
6. Replace `agent-flow.config` only after validation succeeds.
7. Run sync and verify the generated prompt files are up to date.

Report the final config choices, validation result, sync result, and any remaining assumptions.