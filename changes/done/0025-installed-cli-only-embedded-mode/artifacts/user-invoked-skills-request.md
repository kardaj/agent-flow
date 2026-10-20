# Ad hoc objective: user-invoked skills

Original user request:

Add first-class skill support to tool manifests so CLIs can export user-invoked workflows without adding always-loaded instructions.

- Extend harness_manifest with skills, each containing name, description, body, and invocation (user or auto). Version the schema appropriately.
- In harness_factory, import and compose tool-owned skills, reject name collisions, and render provider-specific files. For invocation: user, set Codex’s policy.allow_implicit_invocation: false in agents/openai.yaml and Claude’s disable-model-invocation: true in SKILL.md.
- Deploy skills to each provider’s supported discovery location, track managed ownership, and preserve unrelated user files. Include skill changes in render previews and validate discovery and invocation settings.
- Keep exports self-contained; no installation paths, scripts, or arbitrary file bundles are needed initially.
- Document the feature and test schema round-trips, composition, rendering, and managed deployment.

The motivating use case is agent-flow exporting clarify-brief and implement-brief: short entry points that run discovery and retrieve the appropriate CLI workflow prompt. Agent-flow owns their content; dotfiles selects the tool.

Review exported skill wording during manifest onboarding. Show me and obtain approval for any changes to generated AGENTS.md or CLAUDE.md before applying them.

Follow-up request:

One validation step remains: the tests check generated files and policy settings, but don’t demonstrate that the installed providers actually discover the skills. I’d verify discovery in both configured homes before rollout.

Then agent-flow needs to export the actual two skills—both with invocation: "user"—and remove its always-loaded instructions. The PR’s implement-brief example using auto is only a test fixture, not the intended agent-flow configuration.

Additional user constraint:

do it without polluting configured homes please

Review context: harness-factory schema-4 support is already implemented in the sibling repository. This change onboards agent-flow, tests its exact two user-only exports, and documents removal of the old global instruction block. Provider discovery will run against isolated temporary candidate homes using the configured provider settings; live homes and generated instruction files must remain unchanged pending approval.

Verification evidence for this change:

- Dependency metadata is unchanged, so the repository's `uv sync --python 3.12` exception applies. The existing project environment has schema 3; all verification used a temporary managed `uv run --active --no-project --no-sources` environment with editable agent-flow and the sibling schema-4 harness-manifest, plus the existing test-tool dependencies. No lockfile or permanent environment update was made.
- Required formatting check: passed, 40 files already formatted.
- Required Ruff lint: passed.
- Required mypy check: passed, no issues in 27 source files.
- Required full pytest suite: 560 passed, 2 skipped (the scheduled opt-in provider flag contract), 33 warnings, 203.89 seconds.
- The installed Codex app-server `skills/list` discovered both actual skill exports as enabled user-scope SKILL.md files in isolated candidate homes derived from both Qucit and Kardaj provider configs.
- The installed Claude CLI initialization response registered both actual skill commands with descriptions matching the manifest in isolated candidate homes derived from both Qucit and Kardaj configs. No user/model prompt was sent and MCP servers were disabled for these discovery-only checks.
- Both exports have `invocation = "user"`; provider policy files were structurally validated. Temporary homes were deleted. Configured home configs were read only and their hashes were unchanged.
- Discovery evidence: `/Users/hassene/Projects/agent-work/skill-onboarding-2026-10-14/discovery.json`. Proposed removal of the old block from generated instruction files: `/Users/hassene/Projects/agent-work/skill-onboarding-2026-10-14/instructions.diff`. Those generated files remain unchanged pending user approval.

Independent review iteration 1: reviewer `01a139dc-2c29-7382-9920-093d8d5129d2` reported `needs work` with one finding: the new skill retrieval scenario did not assert the filesystem contract after `init`. Confirmed by reading the test and canonical testing checklist. Resolution: the scenario now asserts the workflow directories, absence of generated repository instructions and local skills/assets, and absence of an instruction config table; it snapshots initialized files and verifies discovery and both workflow prompt retrievals preserve them byte for byte. No production behavior changed. Required checks are being rerun before review iteration 2.

Verification after review resolution: all required checks passed again in the isolated local dependency environment, in the prescribed order: formatting, Ruff lint, mypy, and the full pytest suite. Detailed output: `/Users/hassene/Projects/agent-work/skill-onboarding-2026-10-14/verification-2.log`; exit codes and durations: `verification-2.json`. The discovery evidence remains valid because only test assertions changed.

Independent review iteration 2: reviewer `01a139e3-3c5c-7fc3-bf4a-587e82bd0728` reported `ready`, with no findings or test gaps. Required checks after the test fix passed: formatting, Ruff lint, mypy, and 560 tests (2 scheduled opt-in checks skipped). The currently installed uv tool still exports the old manifest; installation and generated-home rollout remain pending. No configured provider home or generated instruction file was changed.
