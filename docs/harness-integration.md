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

A behavior rewrite publishes tool-independent contributor guidance under “Maintaining this reference” in the behavior index and links to it from the repository-root `AGENTS.md`. The author runs `agent-flow agent validate docs` before submitting a draft or revision. The review also checks repository references before sign-off. Contributors can follow the published rules and verify links without installing the CLI.

The manifest exports exactly two self-contained skills, both with `invocation = "user"`: `clarify-brief` and `implement-brief`. Each runs `agent-flow agent discover`, stops without initializing an unconfigured repository, then enters its workflow with `agent-flow agent clarify` or `agent-flow agent implement`, passing the brief reference, request, or objective from the user's invocation. The user's current conversation follows the printed workflow; no separate provider session is started. Storage selectors stay after `agent`; root commands remain operator-only. The skill bodies only route to the CLI: the workflow prompts stay in the CLI and are not duplicated in the skills, which bundle no scripts or installation paths.

`agent testing-review --flavor python-lib|python-backend|swift-app|web-app|typescript-backend` is available to agents without initialization; its root `testing-review` spelling remains operator-only. It launches the independent read-only assessment and returns validated JSON. `agent prompt testing-review --flavor web-app` renders the web app contract without launching a provider. See [testing practices review](testing-review.md).

`agent-flow behaviors [request]` runs Sol through Codex exec. The author consolidates current behavior in `docs/behaviors.md` and `docs/behaviors/`, retires superseded guides, links mixed documents to the new sections and repairs incoming references. Use the optional request to narrow scope or restrict edits. For an agent managing its own loop, `agent behaviors [request]` prints the manual workflow.

Before drafting, a read-only Sol session inventories persistence, background work and business decisions in scope, then groups workflows into one to three domain assignments. The author uses the inventory to explain relationships, lifecycle and the timing of asynchronous effects. After draft validation, each nonempty inventory receives a dedicated investigation alongside the domain assignments. At most three investigators run concurrently. They work in the checkout and receive instructions to avoid the reference and derive predictions independently from code and tests.

Each storage item and background process must appear in an evidence-backed scenario with a producer and consumer. Sol investigates business decisions in batches of up to 16. Each decision needs a condition, source evidence and contrasting predictions for distinct inputs. Thresholds require cases below, at and above the cutoff. Discrete choices require at least two alternatives. The CLI checks the shape and coverage of the reported cases. Sol verifies their meaning against the source and checks whether readers can predict them from the published section. The inventory may itself have omissions.

Each decision includes an input trace identifying the caller search, authoritative origin, capture time, transformation, precedence and a comparison across triggers or timing. Sol distinguishes one path, multiple paths sharing a source and timing, and paths with different sources or timing. Only differences that help a reader predict behavior belong in the reference.

Sol records whether each scenario was already covered, added, corrected, merged or dismissed. Merged scenarios must identify a retained case at the same existing section. Above 64 scenarios, Sol edits sequentially in domain batches of at most 64, then reconciles cross-domain handoffs using the batch summaries. The private `run.json` retains the plan, completed batches and author decisions. Resuming retries missing investigations and continues from the first unfinished consolidation batch. The CLI rechecks the combined decisions and their section links before the two Luna readers review the draft in parallel. Discovery runs once per new workflow, outside the Luna retry loop.

Reader questions go back to Sol for source verification before escalation. Sol can stop for a product decision, and Luna can flag one on an open recheck after receiving the author's response. Resuming an older initial or blind reader decision on an unchanged draft returns the question to Sol within the existing review limit.

The author checks applicable registered behavior sources before editing, including legacy registrations. A missing or unreadable source within scope blocks authoring. The author moves in-scope service rules from registered guides into the behavior reference. Retain required paths with section links and preserve procedures and wire specifications. See [behavior source selection](documentation-map.md#reviews).

Use `agent-flow behaviors --resume` after an interrupted run. The CLI saves the active author step in `run.json` before launching Sol. If interrupted mid-turn, a fresh author inspects the edits and any partial report while retaining the original request and review chain. A completed submission resumes at validation. The CLI retries an unsuccessful reader round once and can resume from a verified draft without repeating the author turn. Starting without `--resume` starts a new run. Resolve product decisions before starting a new request with the answer. Check the last review with `agent-flow agent review behaviors --status`.

Behavior sign-off blocks on broken references in the behavior pages and on newly broken links anywhere, including links to retired pages and headings. Existing unrelated broken references remain visible as advisories. The repository-wide `agent-flow agent validate docs` command retains its full checks.

Before drafting, the author models each domain's relationships, lifecycles, rules, decisions, business processes and data flows where relevant. Each model pairs a worked scenario with a change to one input and explains why the outcome differs or stays the same. Use these models to plan the pages. A complex workflow may need an overview and several linked explanations. For large services parallel read-only Sol 6.2 High investigators trace domains and handoffs, then fresh auditors challenge the published explanations against source and tests. The author separately compares the original passages with the migrated rules.

Initial and follow-up reports start with `# Source check: VERIFIED`. Under `## Behavior models` include one fenced JSON array of objects with nonempty string fields `domain`, `kind`, `rule`, `scenario`, `change`, `evidence` and `home`. Each home must resolve to a reference page and heading such as `docs/behaviors/jobs.md#retries`. The CLI checks structure and destinations on every submission. It also requires nonempty `## Source coverage`, `## Domain audits`, `## Documentation migration` and `## Migration verification` sections. The author verifies the evidence. Reader reviews use the published pages without the private models.

Sol first builds a private `## Domain model` in the author report and publishes a conceptual introduction with relationships and classifications. Sol owns editorial decisions and verifies each correction against the source. `agent review behaviors --author-report <file>` launches two read-only Luna reviewers in parallel in separate temporary workspaces. Both read the same frozen draft. Domain comprehension (D IDs) tests whether newcomers can explain the concepts and classify cases. Behavioral reasoning (B IDs) tests decisions, outcomes and failure paths. Inspect `reviews.domain` and `reviews.behavior` for the individual reports and `report.findings` for all blockers. Both must pass. Start a fresh review for an old single-reviewer record.

For revisions, put `## Reader-facing response` before source coverage with one line per open finding such as `D01: Defined the two categories.` and use `--follow-up <review-id>` with the updated report. Each reader gets its own open findings and responses, the index, changed pages and pages identified by its findings. Index changes, page additions or removals trigger a full read. A passing perspective checks changed pages only for regressions and retains its pass on an unchanged draft. Only perspectives that raised blockers need blind confirmation.

After the first passing follow-up use `--blind-after <review-id>` once on the same draft. Any remaining findings go through focused follow-ups. A chain permits four follow-ups in total. If blockers remain at the limit, `review_limit` preserves them and the review stays unfinished. `agent review behaviors --status` checks the entire draft fingerprint and revalidates links on passing records. Reports and review history live in resolved workflow storage.

`agent architecture-review --flavor python-lib|python-backend|swift-app|web-app|typescript-backend` and its `agent review architecture` alias are likewise available to agents without initialization; the root `architecture-review` spelling remains operator-only. `agent prompt architecture-review --flavor <flavor>` renders the architecture contract without launching a provider. `--no-design-review` disables the `web-app` design review recommendation for one invocation. See [architecture review](architecture-review.md).

`agent design-review` and its `agent review design` alias run the configured screenshot capture and independent read-only taste and, when alignment documents are configured, design-system alignment reviews in parallel in an initialized repository with `[design_review]` or a `web-app` component's `[components.<id>.design_review]`, selected with `--component <id>`; the root `design-review` spelling remains operator-only. The capture command runs from the source root and writes to the scope's resolved screenshots directory, which in stealth mode lies under the machine-local state folder already in the manifest's writable roots. `agent prompt design-review [--component <id>] [--lens taste|alignment]` renders one lens's design review contract without capture or a provider. Reviewers open external sources that design documents link, such as a Figma library, with their provider environment's own tools and credentials; a source they cannot open makes the review `incomplete`. Design review is a standalone loop the user starts, not a step of the implementation workflow. See [design review](design-review.md).

`agent watch` waits for external review feedback on the current branch's GitHub pull request, or on its checks when it is the default branch, and prints one JSON summary. It requires an authenticated `gh` on `PATH` and reaches GitHub and, under Codex, the Codex session through the `agent` prefix that is already allowed and excluded from the sandbox. The implementation workflow starts it in the background unless the user declined or stopped watching. A stop request terminates an active watch. There is no root `watch` command. See [external review](external-review.md).

Agent-flow owns the names, descriptions, and bodies. Dotfiles selects the tool, imports the manifest through `harness_factory.exports.ManifestExport`, and renders each skill at the provider's supported discovery location. For Codex, `<skill-directory>/agents/openai.yaml` inside each skill sets `policy.allow_implicit_invocation: false`; for Claude, `<skill-directory>/SKILL.md` sets `disable-model-invocation: true`. The manifest has no always-loaded `instructions`, and the former `agent-flow instructions` export is removed. Neither workflow is selected implicitly during unrelated repository work.

Before onboarding, review the exported wording, render a preview, and verify discovery with the installed Codex and Claude CLIs in isolated candidate homes. Obtain approval for any resulting generated `AGENTS.md` or `<user-instructions-directory>/CLAUDE.md` diff before applying it. Regenerate and deploy only after that approval. Older harnesses that cannot consume schema 4 must be upgraded, and harnesses that imported `agent-flow instructions` must drop that export.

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

For `agent configure --all` and `agent config audit --all`, `agent --home PATH` selects the work home for that invocation. Omit the selector to use the configured default. Work homes must be outside catalog source checkouts. See [Catalog configuration](workspaces.md#catalog-configuration) for usage and source isolation.

When a brief needs a fresh ready review, `implement` reports the concrete `clarify <brief>` command to run first, then retry. The suggested command preserves storage selection and uses the agent entry point when implementation was requested through `agent implement`. Root `implement` offers to archive conflicting work unfinished. The agent entry point first gives [guarded recovery instructions](storage-modes.md#guarded-agent-completion) for the active identity and the command to retry after completion. Agents may use `--archive-current` only with user authorization. Archiving preserves the todo brief and attempt evidence without claiming completion.
