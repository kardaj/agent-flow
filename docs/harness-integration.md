# User-level harness integration
Agent-flow publishes its harness integration from the CLI:

```sh
agent-flow manifest  # Versioned JSON tool manifest
agent-flow lockdown  # JSON command-prefix policy
```

These commands are read-only, work outside a configured repository, and do not read project configuration or create workflow state. They are operator entry points intended for the harness renderer. No files in the user's harness are changed by these commands.

## Tool manifest

The canonical `tool-manifest.toml` at the repository root declares the tool name, required variable names, inline command rules, writable roots, network domains, and user-invoked skills. It ships in the wheel and source distribution. `agent-flow manifest` loads that data and emits the versioned JSON from `harness_manifest.to_json`; a consumer validates it with `harness_manifest.from_json`. Agent-flow tracks the `main` branch of the stdlib-only `harness-manifest` dependency from the `packages/harness-manifest` subdirectory of harness-factory. The `tool.uv.upgrade = true` setting refreshes dependencies, including the `main` branch, during normal uv resolution. The generated `uv.lock` is local and ignored by Git.

The manifest uses schema 4 for inline skills and portable writable roots. The importer supplies `AGENT_FLOW_HOME` and may also supply `AGENT_FLOW_REPOS_CONFIG` and `AGENT_FLOW_WORKSPACE_ROOT`. The workspace root grant is omitted when its variable is absent. The manifest grants the default machine-local state folder at `~/.local/state/agent-flow`. The CLI preserves the path expressions. The importer resolves them with `harness_manifest.resolve_manifest(manifest, home=home_path, variables=values)`. Environments using a custom state location also provide that location in their sandbox configuration.

Only agent-flow's own command prefixes are allowed or excluded from the sandbox. The inline rules match the existing lockdown policy; tests compare them with the CLI registry so new operator commands require a manifest update. The manifest declares no network domains and no installs. Package names, install sources, and the Python version used for installation remain in the dotfiles bootstrap configuration.

## User-invoked workflows

A behavior rewrite publishes tool-independent contributor guidance under “Maintaining this reference” in the behavior index. The repository-root `AGENTS.md` directs contributors to read the relevant rules before investigating or changing behavior, verify them against code and tests, and update them in the same change when observable behavior changes. It links to the maintenance guidance for all reference edits. The author runs `agent-flow agent validate docs` before submitting a draft or revision. The review also checks repository references before sign-off. Contributors can follow the published rules and verify links without installing the CLI.

The manifest exports exactly two self-contained skills, both with `invocation = "user"`: `clarify-brief` and `implement-brief`. Each runs `agent-flow agent discover`, stops without initializing an unconfigured repository, then enters its workflow with `agent-flow agent clarify` or `agent-flow agent implement`, passing the brief reference, request, or objective from the user's invocation. The user's current conversation follows the printed workflow. Storage selectors stay after `agent`. Root commands remain operator-only. The skills route to the CLI, which owns the workflow prompts. The skills bundle no scripts or installation paths.


`agent testing-review --flavor python-lib|python-backend|swift-app|web-app|typescript-backend` is available to agents without initialization; its root `testing-review` spelling remains operator-only. It launches the independent read-only assessment and returns validated JSON. `agent prompt testing-review --flavor web-app` renders the web app contract without launching a provider. See [testing practices review](testing-review.md).

`agent-flow document behaviors [request]` runs the automated documentation workflow. Use `agent-flow document behaviors --resume` after an interruption. For an agent managing its own loop, `agent-flow agent behaviors [request]` prints the manual instructions. See the [behavior documentation workflow](behavior-workflow.md) for role assignments, discovery, migration, review and recovery.

`agent-flow behaviors` remains an alias. Use `agent-flow document plans [request]` to maintain [deployment and architecture plans](plan-workflow.md). Both commands operate on a single checkout.

`agent architecture-review --flavor python-lib|python-backend|swift-app|web-app|typescript-backend` and its `agent review architecture` alias are likewise available to agents without initialization; the root `architecture-review` spelling remains operator-only. `agent prompt architecture-review --flavor <flavor>` renders the architecture contract without launching a provider. `--no-design-review` disables the `web-app` design review recommendation for one invocation. See [architecture review](architecture-review.md).

`agent design-review` and its `agent review design` alias run the configured screenshot capture and independent read-only taste and, when alignment documents are configured, design-system alignment reviews in parallel in an initialized repository with `[design_review]` or a `web-app` component's `[components.<id>.design_review]`, selected with `--component <id>`; the root `design-review` spelling remains operator-only. The capture command runs from the source root and writes to the scope's resolved screenshots directory, which in stealth mode lies under the machine-local state folder already in the manifest's writable roots. `agent prompt design-review [--component <id>] [--lens taste|alignment]` renders one lens's design review contract without capture or a provider. Reviewers open external sources that design documents link, such as a Figma library, with their provider environment's own tools and credentials; a source they cannot open makes the review `incomplete`. Design review is a standalone loop the user starts, not a step of the implementation workflow. See [design review](design-review.md).

`agent watch` waits for external review feedback on the current branch's GitHub pull request, or on its checks when it is the default branch, and prints one JSON summary. It requires an authenticated `gh` on `PATH` and reaches GitHub and, under Codex, the Codex session through the `agent` prefix that is already allowed and excluded from the sandbox. The implementation workflow starts it in the background unless the user declined or stopped watching. A stop request terminates an active watch. There is no root `watch` command. See [external review](external-review.md).

Agent-flow owns the names, descriptions, and bodies. Dotfiles selects the tool, imports the manifest through `harness_factory.exports.ManifestExport`, and renders each skill at the provider's supported discovery location. For Codex, `<skill-directory>/agents/openai.yaml` inside each skill sets `policy.allow_implicit_invocation: false`; for Claude, `<skill-directory>/SKILL.md` sets `disable-model-invocation: true`. The manifest’s only always-loaded instruction prohibits scratch use of work homes and limits their contents to agent-flow records and managed workspaces. The former `agent-flow instructions` command remains removed. Neither workflow is selected implicitly during unrelated repository work.

Before onboarding, review the exported wording, render a preview, and verify discovery with the installed Codex and Claude CLIs in isolated candidate homes. Obtain approval for any resulting generated `AGENTS.md` or `<user-instructions-directory>/CLAUDE.md` diff before applying it. Regenerate and deploy only after that approval. Older harnesses that cannot consume schema 4 must be upgraded, and harnesses that imported `agent-flow instructions` must drop that export.

## Independent judgement

During managed implementation, the owner resolves routine questions from existing evidence. If several engineering approaches satisfy the brief and the owner would otherwise interrupt the operator, consult a fresh, read-only Judgement Agent. This includes confirmed in-scope findings. Take unsettled product behavior, contradictions, scope changes and approvals to the operator. Ad hoc objectives skip this procedure.

Run `agent-flow agent prompt judgement` to print the child instructions, shared [design principles](engineering-principles.md) and additional engineering tradeoff guidance. The command starts no provider and changes no state. The host delegates in a fresh context. Supply the child instructions and additional guidance only to this child. If guidance or delegation is unavailable or the answer is unusable, escalate with alternatives and a recommendation.

Record each consultation in a `judgement` workbook entry with the question, alternatives, child name or task label, any host or provider identifier, decision and rationale. For an unresolved or failed consultation, record any available identity, the outcome and escalation, then append the eventual resolution. Recover failed writes before finishing. Reuse decisions until evidence changes and report all outcomes at completion, including superseded decisions. Substantive workbook edits require renewed independent sign-off. Rendering instructions alone establishes neither consultation nor approval.

## Command policy

`lockdown` retains its existing schema-1 prefix-policy contract for legacy consumers. Prefer the inline rules from the versioned manifest for new integrations.

The shape consumed by the factory is:

```json
{
  "schema": 1,
  "allow": [{"command": ["agent-flow", "agent"], "reason": "..."}],
  "deny": [{"command": ["agent-flow", "init"], "reason": "..."}],
  "unsandboxed": [{"command": ["agent-flow", "agent"], "reason": "..."}]
}
```

The export covers the installed agent-flow prefix. Only the `agent` prefix is allowed and excluded from the outer sandbox. Configured reviewers use their own native sandbox and provider home; stealth operations access external workflow storage. The allowance is for workflow operations, including writes and configured provider invocations, not a read-only guarantee.

Every registered non-agent root command and root option is denied explicitly. The legacy lockdown export derives these entries from the CLI registry, so new operator commands are included when the harness renders with the updated CLI. Do not add a blanket deny for the executable: deny rules take precedence and would also block the allowed agent group.

Schema 1 cannot express “deny everything except this prefix,” exact bare-command matches, or arbitrary shell normalization. Bare invocations, unknown commands, absolute executable paths, interpreter wrappers, and attached root options such as `--home=/work` are not granted permission by this export; the consumer's fallback policy governs unmatched forms. A harness requiring exhaustive denial must additionally normalize invocations and reject non-agent calls in its command guard. Do not treat this prefix export as a security boundary against arbitrary shell execution, or combine it with broad executable allowances. Root options placed before `agent` are not the supported agent interface.

The CLI resolves configuration, execution bindings, and workflow prompts at skill invocation time. After an installation upgrade, preview the regenerated skill files and instruction removals before deployment. Existing embedded installations require a user-run `agent-flow sync` to remove retired repository installation files.

## Agent command interface

```sh
agent-flow agent discover
agent-flow agent clarify [BRIEF_OR_REQUEST] [--ad-hoc]
agent-flow agent implement [BRIEF_OR_OBJECTIVE] [--archive-current]
agent-flow agent finish --check [--local-only]
agent-flow agent finish BRIEF [--local-only]
agent-flow agent --home ~/work --mode stealth current
agent-flow agent --execution EXECUTION_ID execution update rebind
agent-flow agent execution list
agent-flow agent execution update pause
agent-flow agent execution update resume
agent-flow agent execution update adopt
agent-flow agent execution update abandon
agent-flow agent sync
agent-flow agent status
agent-flow agent watch
```

Storage selectors are accepted after `agent`, before its subcommand. Existing root selector syntax remains available to users, but generated agent prompts use the allowlisted prefix. Agent selectors override inherited root selectors when both are present. Execution operations have moved from the root to `agent execution`. The former root spelling is no longer available. Operator lifecycle commands remain at the root, including `new`, `implement`, `finish` and `close`. The separate `agent finish` command provides guarded completion for agents. `implement <brief>` activates the reviewed brief and launches the provider. The former `start` command is removed. `agent clarify` and `agent implement` resolve their argument exactly like the root `clarify` and `implement` commands, including creating a brief for a new clarification request and activating a reviewed brief, but print the workflow prompt with its invocation context instead of launching a provider. They require an existing valid configuration and never initialize a repository. Workflow activation leaves Git unchanged. `agent workspace create` and `agent workspace add` create and switch branches in their workspace clones. See [Local clones](workspaces.md#local-clones) for submodule access and setup failure behavior. Root `workspace`, `catch-up`, `commit` and `commit-and-publish` are operator entry points. Set `AGENT_FLOW_WORKSPACE_ROOT` in the harness importer to grant write access to workspace clones. `AGENT_FLOW_REPOS_CONFIG` optionally selects the read-only catalog. The two existing skills carry `--workspace <id>` when a conversation selects a workspace. `agent sync` performs the same mechanical synchronization as the user `sync` command without launching a configuration assistant.

For `agent configure --all` and `agent config audit --all`, `agent --home PATH` selects the work home for that invocation in single-home mode. With routes it changes only fallback storage. Discovery, registration, configuration, audits and workspace commands use the [combined personal and scoped catalogs](workspaces.md#routed-catalogs) unless `AGENT_FLOW_REPOS_CONFIG` replaces the combined view. Omit the selector to use the configured default. Work homes must be outside catalog source checkouts. See [Catalog configuration](workspaces.md#catalog-configuration) for usage and source isolation.

When a brief needs a fresh ready review, `implement` reports the concrete `clarify <brief>` command to run first, then retry. The suggested command preserves storage selection and uses the agent entry point when implementation was requested through `agent implement`. Root `implement` offers to archive conflicting work unfinished. The agent entry point first gives [guarded recovery instructions](storage-modes.md#guarded-agent-completion) for the active identity and the command to retry after completion. Agents may use `--archive-current` only with user authorization. Archiving preserves the todo brief and attempt evidence without claiming completion.
