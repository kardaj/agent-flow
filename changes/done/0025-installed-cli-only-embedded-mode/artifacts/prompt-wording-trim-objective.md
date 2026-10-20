# Trim prompt-wording assertions to the prompt contract

Change on top of `7a2b7b4`: tests plus one `AGENTS.md` rule; no production code changes. Tests that pinned long lists of exact prompt and documentation prose broke on harmless rewording and repeated each other. Each assertion on rendered prompt, documentation, or generated `AGENTS.md` text is kept only when it checks:

- a CLI command, flag, gate name, file path, or artifact location the agent is told to use;
- context injected by code (`Mode:`, `Objective:`, `Change Brief:`, `Config status:`), or a project-local override replacing the package default;
- a negative assertion guarding a real leak or conditional branch, such as this repository's own `AGENTS.md` maintenance text in a generated `AGENTS.md`, the wrong CLI path for the storage mode, a retired surface the fixtures still configure, or the checklist branches;
- one or two behavioral contract phrases per template, kept in a single owner test per template.

Pure prose, phrases duplicated across tests, and negative assertions on retired text that appears nowhere in `agent_flow/`, the docs, or `AGENTS.md` are removed. `test_contact_surface_documentation_matches_prompt_ownership_model` is removed because it pinned `docs/contact-surfaces.md` wording without comparing it to any prompt. The implement-side `agent gate mark-clean --gate implementation-review ... --review-agent-id <id>` reference moves into the owner prompt test so it stays covered.

New: `test_default_prompts_reference_only_existing_cli_commands` extracts every `.agent-flow/cli.sh <command words>` from the rendered default prompts and requires `<command> --help` to exit 0, so renaming or removing a command a prompt references fails a test without pinning prose. Known limit: an unknown positional argument after a leaf command (for example a bad `agent prompt <mode>`) is not detected.

`AGENTS.md` "Local Verification" now requires `uv sync --python 3.12` only when the change touches dependency metadata (`pyproject.toml`, including the Python floor); for other changes the sync cannot affect the result.

Out of scope: medium-confidence test merges, package-wide coverage gaps, and enabling pytest-xdist.

## Local Verification results

- `uv sync --python 3.12`: pass (run by the user on this workspace; resolved 25 packages). Dependency metadata is unchanged, so the new rule would not require it.
- `ruff format --check agent_flow tests`: pass.
- `ruff check agent_flow tests`: pass.
- `mypy agent_flow`: pass.
- `pytest tests`: 549 passed, 2 skipped (one test removed, one added).
- Provider CLI check with `AGENT_FLOW_PROVIDER_CONTRACT=codex,claude`: 2 passed.
