# User-level harness integration

Agent-flow publishes its harness integration from the CLI:

```sh
agent-flow manifest      # Versioned JSON tool manifest
agent-flow lockdown      # JSON command-prefix policy
agent-flow instructions  # Markdown bullets without a heading
```

These commands are read-only, work outside a configured repository, and do not read project configuration or create workflow state. They are operator entry points intended for the harness renderer. Updated embedded installations expose the same exports through `.agent-flow/cli.sh`. No files in the user's harness are changed by these commands.

## Tool manifest

The canonical `tool-manifest.toml` at the repository root declares the tool name, required variable names, inline command rules, writable roots, network domains, and agent instructions. It ships in the wheel, source distribution, and embedded zipapp. `agent-flow manifest` loads that data and emits the versioned JSON from `harness_manifest.to_json`; a consumer validates it with `harness_manifest.from_json`. Agent-flow tracks the `main` branch of the stdlib-only `harness-manifest` dependency from the `packages/harness-manifest` subdirectory of harness-factory. The `tool.uv.upgrade = true` setting refreshes dependencies, including the `main` branch, during normal uv resolution. The generated `uv.lock` is local and ignored by Git.

The manifest uses schema 2 so writable roots remain portable: `${AGENT_FLOW_HOME}` takes the work home from the environment, and `~/.local/state/agent-flow` names the default state folder. `vars` declares `AGENT_FLOW_HOME`; each environment supplies its value. The CLI leaves these expressions unchanged and never exports resolved host paths or variable values. Before applying the manifest, the harness calls `harness_manifest.resolve_manifest(manifest, home=home_path, variables=values)` with its own home path and supplied variable values. Environments using a custom state location must also provide that location in their sandbox configuration.

Only agent-flow's own command prefixes are allowed or excluded from the sandbox. The inline rules match the existing lockdown policy; tests compare them with the CLI registry so new operator commands require a manifest update. The manifest declares no network domains and no installs. Package names, install sources, and the Python version used for installation remain in the dotfiles bootstrap configuration.

The harness can replace its per-tool copies with this single export once it supports importing manifests. Keep `lockdown` and `instructions` consumers working during that transition; both commands retain their existing output contracts.

## Legacy exports into the dotfiles harness

At render time, invoke the installed CLI using the same subprocess pattern as `harness/xdev.py`: check the exit status, capture stdout, and set a timeout. Parse the JSON with `harness_factory.command_policy.parse_command_policy(payload, name="agent-flow")`, replace the existing `agent-flow` rule set, and add the `instructions` output to a shared instruction block. Validate both exports before writing any rendered files. Both Codex and Claude should receive this rule set and instruction block; the factory renders them into the provider's native policy and `AGENTS.md` or `CLAUDE.md` respectively.

The shape consumed by the factory is:

```json
{
  "schema": 1,
  "allow": [{"command": ["agent-flow", "agent"], "reason": "..."}],
  "deny": [{"command": ["agent-flow", "init"], "reason": "..."}],
  "unsandboxed": [{"command": ["agent-flow", "agent"], "reason": "..."}]
}
```

The actual export covers `agent-flow`, `.agent-flow/cli.sh`, `./.agent-flow/cli.sh`, `agent-flow/cli.sh`, and `./agent-flow/cli.sh`. The last two spellings support harnesses using that wrapper location; agent-flow itself installs `.agent-flow/cli.sh`. Only the `agent` prefix is allowed and excluded from the outer sandbox. Configured reviewers use their own native sandbox and provider home; stealth operations access external workflow storage. The allowance is for workflow operations, including writes and configured provider invocations, not a read-only guarantee.

Every registered non-agent root command and root option is denied explicitly. The legacy lockdown export derives these entries from the CLI registry, so new operator commands are included when the harness renders with the updated CLI. Do not add a blanket deny for the executable: deny rules take precedence and would also block the allowed agent group.

Schema 1 cannot express “deny everything except this prefix,” exact bare-command matches, or arbitrary shell normalization. Bare invocations, unknown commands, absolute executable paths, interpreter wrappers, and attached root options such as `--home=/work` are not granted permission by this export; the consumer's fallback policy governs unmatched forms. A harness requiring exhaustive denial must additionally normalize invocations and reject non-agent calls in its command guard. Do not treat this prefix export as a security boundary against arbitrary shell execution, or combine it with broad executable allowances. Root options placed before `agent` are not the supported agent interface.

Global agent instructions are deliberately small; use the exact output of `agent-flow instructions` instead of copying discovery logic into the harness. The CLI resolves configuration, execution bindings, and workflow prompts at runtime. After an installation upgrade, regenerate the harness to refresh both exports. Existing embedded installations require a user-run `agent-flow sync` to get the updated embedded CLI.

## Agent command interface

```sh
agent-flow agent discover
agent-flow agent --home ~/work --mode stealth current
agent-flow agent --execution EXECUTION_ID execution update rebind
agent-flow agent execution list
agent-flow agent execution update pause
agent-flow agent execution update resume
agent-flow agent execution update adopt
agent-flow agent execution update abandon
agent-flow agent sync
./.agent-flow/cli.sh agent status
```

Storage selectors are accepted after `agent`, before its subcommand. Existing root selector syntax remains available to users, but generated agent prompts use the allowlisted prefix. Agent selectors override inherited root selectors when both are present. Execution operations have moved from the root to `agent execution`; the former root spelling is no longer available. User lifecycle entry points such as `new`, `implement`, `finish`, and `close` stay at the root. `implement <brief>` activates the reviewed brief and launches the provider; the former `start` command is removed. Agent-flow never creates or switches Git branches. `agent sync` performs the same mechanical synchronization as the user `sync` command without launching a configuration assistant.
