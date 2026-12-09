# agent-flow clarified

## 1. Product contract

### One-line definition

`agent-flow` is a Python library and CLI for managing agentic coding workflows: durable managed changes with a Change Brief, current workspace, optional workbook, and archive; plus lightweight ad hoc implementation/review loops for direct objectives and PR diffs.

### Core thesis

The library should not be a project-management system, prompt collection, or PRD generator. It should manage the control surface around agent work so that vague intent becomes a reviewable, implementable, and archived change.

The central idea is: a Change Brief is the control surface for managed agent work.

The second central idea is: clarification should be organized around critical contact surfaces, because those are where an agent is most likely to cause expensive damage.

The prompt design principle is: prompts are for powerful frontier models. They should define contracts, priorities, invariants, required context, and stop conditions without over-prescribing judgment-heavy work. Mechanical precision should live in CLI commands whenever possible.

### Primary users

- You, using Codex/Claude/Gemini-style agents across Swift apps, web apps, Python backends, and Python libraries.
- A future teammate who needs to understand what an agent was asked to do, what it touched, what it learned, and how the result was verified.

### Non-goals

- Do not become Jira, Linear, or a milestone tracker.
- Do not require every brief to become a full PRD.
- Do not store raw chat transcripts as the primary artifact.
- Do not make agent-specific behavior the core abstraction.
- Do not hide meaningful project work inside `.agent-flow/`.
- Do not make prompts brittle by encoding every small procedural step that can be handled by a CLI validation command.

### Core nouns

- Managed Change: A durable workflow with a Change Brief, current workspace when started, configured evidence, and archived outcome.
- Ad Hoc Task: A direct objective, PR check, or diff review that can use the same prompts and quality gates without creating a durable Change Brief workflow.
- Change Brief: The stable, human-readable contract for one managed change. It describes the goal, context, constraints, contact surfaces, acceptance criteria, and review checklist.
- Workbook: The agent's execution memory for one current managed change, when configured. It records discoveries, decisions, failed paths, test results, follow-ups, and workflow learnings.
- Contact Surface: A part of the system where a change can alter behavior, contracts, data, user experience, deployment, or maintenance risk.
- Project Flavor: A preset that defines the default contact surfaces and clarification checklist for a project type, such as `swift-app`, `web-app`, `python-backend`, or `python-lib`.
- Prompt Template: A reusable prompt with shared contracts and flavor-specific sections rendered from project config, canonical docs, contact surfaces, and adapter settings. Templates should stay lean where the CLI can provide mechanical checks.
- Adapter: A generated integration for a specific agent tool, such as Codex or Claude. Adapters consume the agent-flow model but do not own it.

## 2. Workflow model

### Operating modes

`agent-flow` supports two operating modes:

- Managed change: a durable brief-backed workflow using `changes/briefs`, `changes/current`, and `changes/done`.
- Ad hoc task: a direct implementation, review, PR update check, or diff quality gate that uses rendered prompts and CLI affordances without creating durable change artifacts.

Only managed changes require a Change Brief. Ad hoc tasks may still use canonical docs, quality gates, and rendered prompts, but they do not claim a sequence number or archive unless promoted into a managed change.

### Durable status

The durable brief status is intentionally small:

```txt
todo -> done
```

`draft`, `clarified`, `active`, `implemented`, and `reviewed` are useful descriptions, but they should not be durable brief statuses in v1. They are derived from facts that the CLI can check directly: brief validation, whether the brief is in `changes/current`, workbook and artifact evidence, verification, and quality-gate freshness.

Only durable completion should be explicit in frontmatter: `status: todo` or `status: done`. Readiness and workflow position should be reported by `agent-flow status` as checks, not encoded as lifecycle labels.

### Agent loops and quality gates

The agent process around a todo brief is:

```txt
clarify loop -> reviewed brief -> implement loop -> reviewed implementation
```

`clarify` and `implement` are loops, not one-shot commands. Each loop has an owner agent that works to its best ability, a read-only quality gate that checks whether the result is good enough, a finishing condition based on a fresh clean review, and a retry path when the gate reports findings.

```txt
clarify agent -> brief quality gate -> clarify agent resolves findings -> reviewed brief
implement agent -> implementation quality gate -> implement agent resolves findings -> reviewed implementation
```

A loop is not complete because the owner agent believes it is complete. It is complete only when the required quality gate is fresh and clean, or when the agent reports a concrete blocker. This is core workflow behavior, not a configurable default.

For quality gates, `clean` means no blocking findings, no unresolved material questions, no conflicts with canonical docs or project rules, and no stale review relative to the current brief, objective, or file set. Review prompts express a clean result as `ready`; gate freshness commands express it as `QUALITY_GATE_FRESH`.

### Finishing conditions

`clarify` can report `Clarification Complete` only when the brief has no unresolved material clarification gaps, accepted assumptions and risks are recorded separately from open questions, required canonical slots are present enough for implementation, and the latest brief quality gate is fresh and `ready`.

If the brief review returns `needs clarification` or `conflicted`, the clarify loop must continue by asking focused questions or updating the brief from already-approved assumptions. It must not silently patch material product decisions.

`start` must enforce a fresh `ready` brief quality gate before preparing `changes/current`, even when a previously reviewed brief has changed since clarification completed.

`implement` can report complete only when the full brief or objective has been implemented, required verification has run or concrete blockers are named, configured workbook and artifacts are current, and the latest implementation quality gate is fresh and clean after any non-workbook change.

If the implementation review reports findings, the implement loop must investigate them, fix valid issues, rerun relevant verification, and rerun the quality gate until clean or blocked.

## 3. Managed change state and artifacts

### Generated repository layout

Use visible project artifacts for change work and rendered prompts, and hidden project machinery for templates/config.

This generated project layout must be compatible with running `agent-flow init` inside the `agent-flow` repository itself. The library's built-in templates, prompt examples, and default assets must live inside the Python package, not in top-level `changes/`, `prompts/`, or `.agent-flow/` paths that `init` owns for the target project.

The Git behavior described below is product behavior for repositories that enable it and for callers allowed to mutate Git state. It does not override this repository's development rules: agents working in the `agent-flow` repo must obey its AGENTS.md policy, where Git access is read-only and branch creation is forbidden.

Package assets are the installed defaults. Project-local `.agent-flow/templates/` files are copies or overrides created by `init` for the target repository. `agent-flow upgrade` should compare package defaults, project overrides, and rendered prompts without treating the package asset directory as managed project state.

```txt
changes/
  briefs/
    0001-add-notification-settings.md   # versioned todo briefs
  current/                       # gitignored working area for exactly one current change
    CHANGE.md
    WORKBOOK.md                  # present when required by managed workflow config
    notes/
  done/
    0001-add-notification-settings/
      CHANGE.md
      WORKBOOK.md                  # included when present/required
      SUMMARY.md

prompts/
  agent-flow-clarify.md          # rendered/generated project prompt
  agent-flow-review-brief.md     # rendered/generated project prompt
  agent-flow-implement.md        # rendered/generated project prompt
  agent-flow-review.md           # rendered/generated project prompt

AGENTS.md                       # includes an Agent Workflow nudge to read implementation prompt

.agent-flow/
  config.toml
  templates/
    prompts/
      clarify.md.j2
      review-brief.md.j2
      implement.md.j2
      review.md.j2
    partials/
      implementation-workflow.md.j2
      review-output.md.j2
      workbook.md.j2
    briefs/
      change.md.j2
      workbook.md.j2
      summary.md.j2
  adapters/
    codex/
    claude/
```

### Current and durable registries

Prefer one current change at a time for the first version. Multiple current changes can come later if there is a real need.

`changes/current` should be gitignored by default. It is the live agent workspace and can contain noisy notes, partial workbook entries, screenshots, logs, and intermediate implementation context. Durable artifacts should become versioned when `finish` archives them under `changes/done/<seq>-<slug>/`.

`changes/briefs/` should contain not-done durable briefs. `changes/done/` should contain completed archives. `finish` should move the durable brief out of `changes/briefs/` when it creates `changes/done/<seq>-<slug>/`, so the same sequence does not remain in both durable registries.

After `start`, `<project-root>/changes/current/CHANGE.md` is the pointed-at brief for the current workspace unless a command is explicitly given another brief path. Clarification during current work updates `<project-root>/changes/current/CHANGE.md`; `finish` archives that final current brief and removes the original source brief from `changes/briefs/`.

`finish` should not blindly version every file under `changes/current`. It should create a normalized archive using the configured archive policy: final `changes/done/<change-id>/CHANGE.md`, generated `changes/done/<change-id>/SUMMARY.md`, registered artifacts, and `changes/done/<change-id>/WORKBOOK.md` when present or required. Noisy scratch notes, raw logs, and unregistered temporary files should stay out of `changes/done/` by default.

### Sequence allocation

Change brief files and archived change folders should use a four-digit sequence prefix:

```txt
changes/briefs/0001-add-notification-settings.md
changes/briefs/0002-improve-trip-map-clustering.md
changes/done/0001-add-notification-settings/
```

The sequence gives stable ordering independent of dates, branch names, or changing titles. The slug can be renamed before work starts if needed, but the sequence should remain stable.

Sequence allocation should scan `changes/briefs/` and `changes/done/`, find existing four-digit prefixes, and choose the next integer. `changes/current/` should not allocate a new sequence; it inherits the sequence and slug of the current brief. During current work, the sequence may appear in `changes/briefs/` and the gitignored `changes/current/`; after `finish`, it should appear only in `changes/done/`.

## 4. Brief, workbook, and artifact schemas

### Change Brief shape

The brief should be boring Markdown with small YAML frontmatter.

```md
---
id: 0001-add-notification-settings
sequence: 1
slug: add-notification-settings
status: todo
created_at: 2026-06-27T10:15:00+02:00
started_at:
finished_at:
branch:
project_flavor: swift-app
contact_surfaces:
  - ui
  - persistence
  - notifications
---

# Change Brief

## Goal

## Context

## Non-goals

## Accepted assumptions / risks

## Critical contact surfaces

## Acceptance criteria

## Implementation notes

## Review checklist
```

The generic Change Brief shape is conceptual. Rendered brief templates may use flavor-specific headings, but they should map those headings to canonical semantic slots for validation.

Canonical slots:

- `request`
- `current_behavior`
- `desired_behavior`
- `copy`
- `design_layout`
- `user_flows`
- `edge_cases`
- `context`
- `non_goals`
- `contact_surfaces`
- `acceptance_criteria`
- `behavioral_test_scenarios`
- `open_questions`
- `accepted_assumptions`
- `implementation_notes`
- `review_checklist`

For example, a Swift app brief may use `Request`, `Current Behavior`, `Desired Behavior`, `Copy`, and `Design And Layout`; validation should treat those as flavor-specific headings mapped to the same canonical slots, not as a separate incompatible brief format.

### Workbook shape

The workbook should be summarized working memory, not a transcript. Workbooks are required for managed changes when configured, and not required for ad hoc tasks unless the project explicitly enables them.

```md
# Workbook

## Current understanding

## Decisions

## Files and areas inspected

## Implementation log

## Verification

## Follow-ups

## Workflow learnings

- Missing docs:
- Missing tests:
- Repeated ambiguity:
- Suggested project hook:
- Suggested prompt improvement:
```

### Artifact expectations

Artifacts are non-source evidence associated with a change: screenshots and visual moments, generated data files, logs or build outputs worth preserving, benchmark or performance evidence, and exported API schemas or contract snapshots.

Artifact validation should check that referenced files exist, paths are stable, visual moment names are filesystem-safe, generated data has source metadata, and archived artifacts are copied into `changes/done/<seq>-<slug>/` during `finish`.

## 5. Contact surfaces and flavors

### Contact surface model

Contact surfaces should have canonical IDs and display labels. Frontmatter and config should use IDs only; prompts may render display labels and aliases for humans. This keeps validation stable even when different project flavors use different language for the same surface.

Example IDs:

```txt
ui
navigation
persistence
api
background_jobs
notifications
analytics
auth
observability
configuration
public_api
packaging
accessibility
localization
offline_behavior
permissions
state_ownership
external_integrations
tests
```

Flavor names should describe the project shape rather than the language alone:

- `swift-app`
- `web-app`
- `python-backend`
- `python-lib`
- later: `cli-tool`, `monorepo-web-backend`, `mobile-app`, or project-local custom flavors

### Flavor presets

Swift app surfaces:

- UI screens and SwiftUI/UIKit views
- Navigation flow
- State ownership
- Persistence
- Network/API calls
- Offline behavior
- Permissions
- Notifications/background tasks
- Accessibility
- Localization
- Analytics/events
- Testing expectations

Web app surfaces:

- Routes/pages
- Components/design system
- Client/server boundary
- API calls
- Forms and validation
- Auth/permissions
- Database reads/writes
- Cache/invalidation
- Loading/error/empty states
- Analytics/events
- Accessibility/responsiveness
- Tests

Python backend surfaces:

- API shape/contracts
- Database schema/migrations
- Background jobs
- External integrations
- Auth/permissions
- Idempotency/retries
- Error handling
- Observability/logging/metrics
- Configuration/env vars
- Data consistency
- Tests

Python library surfaces:

- Public API
- Backward compatibility
- Type hints
- Error model
- Performance expectations
- Dependency changes
- Packaging/versioning
- Documentation/examples
- Tests

## 6. CLI and library contract

### Command surfaces

The first CLI should optimize for predictable filesystem state, not magic. Its primary human workflow commands are:

```txt
agent-flow init
agent-flow new <slug>
agent-flow start <brief>
agent-flow clarify [brief-or-request]
agent-flow implement [brief-or-objective]
agent-flow status
agent-flow finish
agent-flow install codex
agent-flow install claude
agent-flow upgrade
```

The same installed binary should expose two command surfaces:

- `agent-flow ...`: user-land workflow commands with concise human output.
- `agent-flow agent ...`: non-interactive mechanical commands for prompts, adapters, and agents.

The agent namespace should expose `status`, `paths`, `current`, `validate`, `render`, `workbook`, `artifacts`, `gate`, and `doctor`. These commands should be stable, JSON-first, and safe to call from prompts without scraping prose. The MVP section defines the first implemented subset of this command surface.

### Human workflow commands

- `init`: Create `<project-root>/.agent-flow/config.toml`, prompt templates, rendered `prompts/agent-flow-*.md`, `changes/`, and an AGENTS.md workflow instruction when requested.
- `new`: Allocate the next four-digit sequence and create a todo brief at `changes/briefs/<seq>-<slug>.md`.
- `start`: Prepare the current workspace for the brief. If Git integration is enabled, the branch does not exist, and the caller is allowed to mutate Git state, create it using the configured Git policy; otherwise report the intended branch metadata without changing Git. Copy the brief into `<project-root>/changes/current/CHANGE.md` if needed; enforce a fresh `ready` brief quality gate; set `started_at`; create `<current-change>/WORKBOOK.md` when required; record branch metadata; and, when a Codex adapter is configured, start an interactive Codex chat/session in `implement <brief>` mode.
- `clarify`: Run the clarify loop for the pointed-at brief or current change. If no brief is pointed at, create a new todo managed brief by default unless `--ad-hoc` is used. For an existing brief, the loop should read the brief and request, ask focused clarifying questions, then update that same brief from the answers rather than rewriting it immediately. It must run a read-only `review-brief` quality gate before declaring clarification complete. When a Codex adapter is configured, this should start an interactive Codex chat/session in clarify mode.
- `implement`: Run the implementation loop for a brief or direct objective. If the loop changes anything other than its workbook, it must run an external read-only implementation quality gate before declaring completion. When a Codex adapter is configured, this should start an interactive Codex chat/session in implement mode.
- `status`: Show the current change when present, durable brief status, brief validation, brief-review freshness, implementation-review freshness, verification status, and branch metadata when configured.
- `finish`: Finish the single current managed change. Create `changes/done/<seq>-<slug>/` from `changes/current/` using the archive policy, write final `status: done` and `finished_at` into the archived `changes/done/<change-id>/CHANGE.md`, remove the durable source brief from `changes/briefs/`, write `changes/done/<change-id>/SUMMARY.md`, and clear current. If Git integration is enabled and the caller is allowed to mutate Git/GitHub state, the archive changes must be recorded on the branch that will be merged. Then use `gh` to check for an open PR whose head branch is the current branch. If a PR exists, merge that PR after the archive artifacts are recorded. If no PR exists, merge the current branch into the configured trunk branch, such as `develop` or `main`. If there is no current change, fail with a clear message.
- `install`: Generate adapter files or repo skills for an agent tool using rendered project-local prompts and the configured adapter command; when configured, also add or update the short AGENTS.md workflow instruction. For Codex, this should not assume project-local slash commands exist.
- `upgrade`: Refresh base templates from the installed agent-flow version, then re-render project prompts under `prompts/agent-flow-*.md` while preserving user config and local overrides.

`start` and `finish` manage the project workflow. `start` is also the default handoff into implementation: it prepares `changes/current` and can launch the configured agent with the rendered implement prompt. `clarify` and `implement` manage agent loops. They can be called at any time with either a brief or a direct request, including a todo brief that is already in `changes/current`. `clarify` changes the brief being pointed at; if no brief is pointed at, it creates a new todo brief. The assumed full process is clarify the objective into a reviewed brief, start the workflow with a freshness check, implement, review the implementation, then finish/archive.

### Agent mechanical CLI

The agent CLI should make the workflow mechanically inspectable. Its job is not to be pleasant for humans; it should give agents stable paths, validation commands, structured status, and freshness checks so they do not have to infer workflow state from prose.

Any process that can be checked mechanically should have a CLI affordance. Prompts should instruct agents to use those commands when available, then apply judgment to the command output and surrounding code context.

Useful mechanical affordances:

```txt
agent-flow agent status
agent-flow agent paths
agent-flow agent current
agent-flow agent validate [--all]
agent-flow agent validate brief <path-or-id>
agent-flow agent validate brief-review <path-or-id>
agent-flow agent render prompts
agent-flow agent workbook append --kind <kind> --title <title>
agent-flow agent workbook validate
agent-flow agent artifacts add <path> --kind <kind> --name <name>
agent-flow agent artifacts list
agent-flow agent artifacts validate
agent-flow agent gate status
agent-flow agent gate mark-clean --review-agent-id <id>
agent-flow agent gate invalidate --reason <reason>
agent-flow agent doctor
```

Canonical validation entrypoints should follow ownership: `agent validate brief`, `agent validate brief-review`, `agent workbook validate`, and `agent artifacts validate`. `agent-flow agent validate workbook` and `agent-flow agent validate artifacts` may exist as compatibility aliases, but prompts and docs should prefer the canonical forms above.

The user-land commands should default to concise human output. The agent namespace should default to machine-readable output and avoid interactive prompts, terminal styling dependencies, or prose that agents would need to parse. Human-friendly output can be added as an explicit option later, but prompt templates should use the mechanical namespace.

Mechanical command responsibilities:

- `agent status`: Report project flavor, current change when present, durable brief status, current prompt files, missing required sections, workflow checks, and whether a quality gate is required.
- `agent paths`: Print configured paths for `changes/briefs`, `changes/current`, `changes/done`, rendered prompts, AGENTS.md, canonical docs, review checklist sources, artifact roots, and screenshot roots.
- `agent current`: Print the current change id, sequence, slug, brief path, current `<current-change>/CHANGE.md`, workbook path, and done archive target.
- `agent validate brief`: Check filename, frontmatter coherence, unique sequence, required canonical slots, configured canonical docs, critical contact surfaces, testable acceptance criteria, behavioral test scenarios, open questions, accepted assumptions or risks, and visual moments when configured.
- `agent validate brief-review`: Check whether a brief has passed the mandatory read-only brief quality gate, whether the review was run against the current brief contents, and whether any `needs clarification` or `conflicted` findings remain unresolved.
- `agent workbook validate`: Check workbook existence when required, generated metadata when configured, changed behavior, verification, scenario coverage, screenshots, surprises, struggles, environment improvements, automation opportunities, follow-ups, acceptance criteria coverage, failed commands, and review-fix dispositions.
- `agent artifacts validate`: Check referenced files, stable paths, filesystem-safe visual moment names, generated-data metadata, and archive copying during `finish`.
- `agent gate status`: Mechanically report per-gate freshness for brief review and implementation review. Each gate reports one of `QUALITY_GATE_REQUIRED`, `QUALITY_GATE_FRESH`, `QUALITY_GATE_NOT_REQUIRED`, or `QUALITY_GATE_BLOCKED`.
- `agent gate mark-clean`: Record the review agent id, reviewed file hash, prompt path, review prompt hash, and timestamp. Any relevant file edit after that should invalidate the gate.
- `agent doctor`: Catch missing rendered prompts, stale rendered prompts relative to templates/config, package asset paths colliding with generated project paths, missing AGENTS.md workflow instruction when enabled, missing or unreadable canonical docs, missing embedded checklist headings, inconsistent sequence prefixes, `changes/current` not ignored when configured to be ignored, unsupported adapter commands, and unavailable quality gate command/model when required.

Quality-gate statuses:

- `QUALITY_GATE_REQUIRED`: no fresh clean review applies to a brief or file set that requires one.
- `QUALITY_GATE_FRESH`: the latest clean review applies to the current brief or workflow-relevant file set.
- `QUALITY_GATE_NOT_REQUIRED`: the requested gate does not apply to the current loop state, such as an implement loop that made no non-workbook changes.
- `QUALITY_GATE_BLOCKED`: a required quality gate cannot run.

### Python library shape

The package should expose a real library underneath the CLI. The CLI should be thin, and the workflow rules should live in importable Python functions so project-specific scripts can call them later.

```txt
agent_flow/
  models.py          # ChangeBrief, Workbook, ProjectConfig, BriefStatus, WorkflowChecks
  paths.py           # ProjectPaths, discovery, validation
  config.py          # load/save config.toml
  brief.py           # create/update/validate briefs
  workflow.py        # status transitions and current workspace handling
  flavors.py         # contact surface presets
  assets/
    templates/
      prompts/
      partials/
      briefs/
    examples/
      prompts/
  adapters/
    codex.py
    claude.py
  cli.py
```

Built-in assets should be copied or rendered from `agent_flow/assets/` into the target project's generated paths during `init`, `install`, or `upgrade`. The source repo may keep brainstorm notes under `brainstorm/`, but package-owned defaults should not live in top-level generated output paths.

Example library API:

```py
from agent_flow import Project

project = Project.discover()
brief = project.new_change("add-notification-settings", flavor="swift-app")
assert brief.id == "0001-add-notification-settings"
project.clarify(brief.id)
project.start(brief.id)
project.finish()
```

## 7. Configuration reference

### Config shape

```toml
[project]
name = "PennyBird"
flavor = "swift-app"

[workflow]
single_current_change = true
briefs_dir = "changes/briefs"
current_dir = "changes/current"
done_dir = "changes/done"
sequence_digits = 4
start_launches_agent = true
workbook_required_for_managed_changes = true
workbook_required_for_ad_hoc_tasks = false

[archive]
include = ["CHANGE.md", "SUMMARY.md", "artifacts/**"]
include_if_exists = ["WORKBOOK.md"]
exclude = ["notes/tmp/**", "logs/raw/**", "*.scratch.md"]

[canonical_docs.architecture]
paths = ["ARCHITECTURE.md"]
inject_into = ["clarify", "implement", "review"]

[canonical_docs.behaviors]
paths = ["docs/behaviors.md"]
inject_into = ["clarify", "implement", "review"]

[canonical_docs.testing]
paths = ["docs/testing.md"]
inject_into = ["clarify", "implement", "review"]

[canonical_docs.design]
paths = ["docs/design-system.md"]
inject_into = ["clarify", "implement", "review"]

[canonical_docs.authorizations]
paths = ["docs/authorizations.md"]
inject_into = ["implement", "review"]
optional = true

[review.checklists.test_scenario_quality]
source = "docs/testing.md"
heading = "Test Scenario Quality Checklist"
inject_into = ["review"]
required_for_changed_tests = true

[brief_review]
prompt_path = "prompts/agent-flow-review-brief.md"

[brief_review.checklists.background_jobs]
applies_when_surfaces_include = ["background_jobs"]
required_decisions = ["task name", "queue", "trigger", "idempotency", "retry behavior", "failure behavior", "observability"]

[review.diff]
base_branch = "develop"
prompt_path = "prompts/agent-flow-review.md"

[quality_gate]
review_agent_model = "gpt-5.5"
review_agent_reasoning_effort = "high"
mode = "diff-review"
on_unavailable = "block"

[surfaces]
enabled = ["ui", "navigation", "persistence", "api", "analytics"]

[surfaces.catalog.ui]
label = "UI"
aliases = ["screens", "views", "components"]

[surfaces.catalog.navigation]
label = "Navigation"
aliases = ["routing", "flow", "screen flow"]

[surfaces.catalog.api]
label = "API contracts"
aliases = ["network calls", "api shape", "http endpoints"]

[surfaces.catalog.persistence]
label = "Persistence"
aliases = ["database", "schema", "migrations", "storage"]

[surfaces.catalog.background_jobs]
label = "Background jobs"
aliases = ["background tasks", "celery", "task orchestration", "task-orchestration"]

[surfaces.catalog.notifications]
label = "Notifications"
aliases = ["push notifications", "local notifications"]

[surfaces.catalog.analytics]
label = "Analytics"
aliases = ["events", "metrics"]

[surfaces.catalog.auth]
label = "Auth"
aliases = ["authentication", "authorization", "permissions"]

[surfaces.catalog.observability]
label = "Observability"
aliases = ["logging", "metrics", "tracing", "alerts"]

[surfaces.catalog.configuration]
label = "Configuration"
aliases = ["settings", "environment", "feature flags"]

[surfaces.catalog.public_api]
label = "Public API"
aliases = ["library api", "exported api", "backward compatibility"]

[surfaces.catalog.packaging]
label = "Packaging"
aliases = ["distribution", "versioning", "dependencies"]

[surfaces.catalog.accessibility]
label = "Accessibility"
aliases = ["a11y", "screen readers", "keyboard navigation"]

[surfaces.catalog.localization]
label = "Localization"
aliases = ["i18n", "translations", "locale behavior"]

[surfaces.catalog.offline_behavior]
label = "Offline behavior"
aliases = ["offline", "sync", "cache behavior"]

[surfaces.catalog.permissions]
label = "Permissions"
aliases = ["entitlements", "access control", "capabilities"]

[surfaces.catalog.state_ownership]
label = "State ownership"
aliases = ["state flow", "view model state", "client state"]

[surfaces.catalog.external_integrations]
label = "External integrations"
aliases = ["third-party services", "webhooks", "external APIs"]

[surfaces.catalog.tests]
label = "Tests"
aliases = ["test expectations", "test coverage", "verification"]

[templates]
engine = "jinja"
prompt_profile = "behavior-first"
rendered_prompts_dir = "prompts"
prompt_prefix = "agent-flow-"

[instructions]
update_agents_md = true
agents_md_path = "AGENTS.md"
implementation_prompt_path = "prompts/agent-flow-implement.md"

[adapters.codex]
enabled = true
command = "codex"
args = []
mode = "interactive"
start_mode = "implement"
skill_dir = ".agents/skills/agent-flow"
install_global_prompts = false
global_prompts_dir = "~/.codex/prompts"

[adapters.claude]
enabled = false
command = "claude"
args = []
commands_dir = ".claude/commands"

[git]
enabled = true
trunk_branch = "develop"
branch_prefix = "change/"
create_branch_on_start = true
merge_on_finish = true
```

Brief review requirements are workflow invariants, not configurable defaults. The config can point to prompts and checklists, but it should not expose `brief_review.enabled`, `required_before_clarification_complete`, or `required_before_start` toggles.

Canonical docs should be named project-owned sources that prompts can reference and inject. A canonical doc entry can point to one or more files and declare which rendered prompts should receive it. Review checklists use the same idea but may target a full file or a heading inside a larger canonical doc.

For v1, project-specific workflow context should be expressed as canonical docs and review checklists, not executable hooks. Executable lifecycle hooks can be reconsidered later if the docs/checklist model proves insufficient.

For a standalone checklist file:

```toml
[review.checklists.test_scenario_quality]
source = "docs/test-scenario-quality.md"
inject_into = ["review"]
required_for_changed_tests = true
```

For a checklist embedded in a canonical doc:

```toml
[review.checklists.test_scenario_quality]
source = "docs/testing.md"
heading = "Test Scenario Quality Checklist"
inject_into = ["review"]
required_for_changed_tests = true
```

Adapter command names are project config, not hardcoded constants. A project can set `adapters.codex.command = "codex-kardaj"` if its local launcher, wrapper script, or environment-specific binary should be used instead of `codex`.

If `agent-flow` invokes an agent process directly, it should resolve the executable from `[adapters.<name>]` and construct arguments according to the adapter mode:

```txt
interactive mode: configured command + configured args + rendered prompt/context
exec mode: configured command + adapter-owned subcommand + configured args + rendered prompt/context
```

For example, `agent-flow` should invoke `codex-kardaj` instead of `codex` in a project with:

```toml
[adapters.codex]
enabled = true
command = "codex-kardaj"
args = []
mode = "interactive"
skill_dir = ".agents/skills/agent-flow"
```

`mode = "interactive"` means `agent-flow` starts an interactive Codex chat/session with rendered prompt/context. `mode = "exec"` is available for non-interactive invocation; for Codex, `agent-flow` inserts `exec` before configured args, so projects do not need to put `exec` in `args`.

## 8. Prompt system

### Prompt templating

The long PennyBird/Swift-app prompt should not be copied manually into every project. `agent-flow` should own generic templates and render project-local prompts from config.

Prompts should be designed for capable models and future model improvements. They should say what must be true, what context is authoritative, what risks matter, and when to stop. They should avoid unnecessary procedural micromanagement when a capable model can choose an appropriate path from the objective, codebase, canonical docs, and CLI feedback.

Use prompts for:

- role and scope
- authoritative context
- invariants and non-negotiable contracts
- quality standards
- review and completion criteria
- when to ask, stop, or report blocked

Use CLI commands for:

- path discovery
- durable status and workflow checks
- sequence allocation
- prompt rendering
- brief validation
- workbook validation
- artifact registration and validation
- quality-gate freshness
- project setup checks

When a prompt needs mechanical precision, it should point to an `agent-flow agent` command rather than spell out fragile procedural detail. For example, prefer `Run agent-flow agent validate brief <path> and address blocking validation errors` over duplicating the full validation checklist inside every prompt.

The template inputs should include project name, project flavor, canonical docs, review checklists, enabled contact surfaces, brief template sections, clarify loop rules, adapter command/config, and project-specific wording overrides.

Rendered prompts should be copied into the visible project `prompts/` directory, not hidden under `.agent-flow/`. The default rendered files are:

- `<project-root>/prompts/agent-flow-clarify.md`
- `<project-root>/prompts/agent-flow-review-brief.md`
- `<project-root>/prompts/agent-flow-implement.md`
- `<project-root>/prompts/agent-flow-review.md`

These files are the model-facing prompt surface that AGENTS.md, Codex skills, Claude commands, direct invocations, and humans can reference. The source of truth is still config plus templates. If a project needs custom behavior, prefer explicit config overrides or a project-local template override rather than editing generated prompts directly.

Prompt templates should be composed from shared partials plus flavor-specific sections. Some behavior is universal across project types and should not be duplicated in every flavor prompt: implementation workflow, completion rule, quality-gate loop, finding resolution, bug/regression/behavior-drift reproduction, PR update handling, operating principles, and standard review output shape.

Flavor-specific sections should add only the parts that truly vary, such as Swift UI visual moments, Python backend authorization/query-efficiency checks, Python library public API compatibility, or web app route/component/accessibility checks.

For example, one generic `clarify.md.j2` can render differently for `swift-app`, `python-backend`, `python-lib`, and `web-app`:

- `swift-app`: emphasizes behavior docs, design docs, user-visible copy/layout, accessibility, navigation, persistence, UI test scenarios, and visual moments.
- `web-app`: emphasizes routes/pages, components, design system, client/server boundaries, auth, forms, loading/error/empty states, responsiveness, accessibility, and browser-visible tests.
- `python-backend`: emphasizes API contracts, database migrations, background jobs, idempotency, retries, auth, observability, configuration, and data consistency tests.
- `python-lib`: emphasizes public API, backward compatibility, typing, error model, dependency policy, packaging/versioning, docs/examples, and unit/property tests.

Example source prompts should live outside this overview so `CLARIFIED.md` stays readable:

- [Generic implementation workflow partial](https://github.com/kardaj/agent-flow/blob/ada44cf30ba39a39025859b9f2d3607b7b3a35fa/brainstorm/example-prompts/partials/implementation-workflow.md)
- [Python backend brief review prompt example](https://github.com/kardaj/agent-flow/blob/ada44cf30ba39a39025859b9f2d3607b7b3a35fa/brainstorm/example-prompts/agent-flow-review-brief.python-backend.md)
- [Swift app implement prompt example](https://github.com/kardaj/agent-flow/blob/ada44cf30ba39a39025859b9f2d3607b7b3a35fa/brainstorm/example-prompts/agent-flow-implement.swift-app.md)
- [Swift app review prompt example](https://github.com/kardaj/agent-flow/blob/ada44cf30ba39a39025859b9f2d3607b7b3a35fa/brainstorm/example-prompts/agent-flow-review.swift-app.md)
- [Python backend implement prompt example](https://github.com/kardaj/agent-flow/blob/ada44cf30ba39a39025859b9f2d3607b7b3a35fa/brainstorm/example-prompts/agent-flow-implement.python-backend.md)
- [Python backend diff quality gate example](https://github.com/kardaj/agent-flow/blob/ada44cf30ba39a39025859b9f2d3607b7b3a35fa/brainstorm/example-prompts/agent-flow-review.python-backend.md)

### Clarify prompt contract

The clarify step should produce its own readiness assessment before the mandatory brief quality gate, not just questions. This assessment helps decide whether to ask another clarification round, but it does not replace the read-only brief quality gate required before `Clarification Complete`.

```txt
Clarification quality:
- Goal clarity: good
- Acceptance criteria: weak
- Critical surfaces: incomplete
- Risk areas: good
- Test plan: missing

Recommendation: do not implement yet.

Missing questions:
1. What should happen for existing users?
2. Does this change affect offline behavior?
3. What verification is expected?
```

Clarification can proceed with explicitly accepted assumptions or risks, but not with unresolved material blockers. Accepted assumptions should be recorded in the brief separately from `Open Questions`.

The clarification loop exists to turn intent into a brief that can safely guide implementation. It is not meant to make the user write a PRD, and it is not a ritual of asking questions for their own sake.

The clarify agent should read enough project context to understand current behavior, existing constraints, and likely impact; separate material uncertainty from harmless detail; ask only questions whose answers would change user-facing behavior, test expectations, implementation direction, risk, or scope; improve the brief after answers; check whether the improved brief still has material gaps; and stop before implementation when unresolved ambiguity would force the implementation agent to invent product behavior.

The desired output is not a perfect document. It is a brief with enough behavioral clarity, contact-surface awareness, acceptance criteria, and testable scenarios that an implementation agent can proceed without surprising the user or damaging project contracts.

Clarification is not a one-shot rewrite. It is an iterative loop:

```txt
read context -> gap review -> focused questions -> brief update -> residual gap review
```

The clarify agent should stop whenever material unanswered questions remain. It should not update a brief and ask unanswered material questions in the same response.

For existing briefs, the first clarify pass should be read-only before any update:

- Read the user's request, the pointed-at brief, configured canonical docs, relevant implementation, and nearby tests.
- Return a gap review and focused questions.
- Do not edit files.
- Do not mark open questions as resolved.
- After the user answers, update the same pointed-at brief from those answers.
- If no material gaps are found, ask for confirmation before updating.

Material clarification gaps are questions that affect user-facing behavior, visible UI states, edge cases, flows, behavioral test scenarios, high-level implementation direction, copy, labels, empty states, errors, confirmations, accessibility labels, or layout when visible UI changes are involved.

Non-material clarification topics should be deferred: low-level code design, exact helper/function names, speculative refactors, detailed schema or persistence design unless the feature depends on it, and brittle test implementation details.

The response format for unanswered clarification rounds should be stable:

```md
## Gap Review

## Clarifying Questions

## Likely Brief Updates After Answers
```

After updating a brief, the agent should end with either:

```md
## Remaining Clarifications
```

or:

```md
## Clarification Complete
```

Before reporting clarification complete, the clarify loop must run a read-only brief quality gate. This review should inspect the todo brief as an implementation contract and surface hidden gaps, contradictions, or missing contact-surface decisions. Any material review finding should be converted into another focused clarification round rather than being silently patched by the agent. `start` should enforce a fresh `ready` brief quality gate as a backstop in case the brief changed after clarification completed.

### Brief quality gate prompt contract

The brief review prompt is the mandatory quality gate for the Change Brief itself. The clarify loop runs it after the clarification agent believes no material gaps remain. `start` must enforce a fresh `ready` brief quality gate before preparing `changes/current`, even when a previously reviewed brief has changed since clarification completed.

Its job is not to rewrite the brief. Its job is to ask: "Could a strong implementation agent execute this without inventing important behavior or violating project contracts?"

The brief reviewer should inspect the Change Brief, configured canonical docs, project flavor and enabled contact surfaces, configured brief-quality checklists, and nearby implementation or tests when needed to detect current-behavior conflicts.

The review should look for contradictions inside the brief, conflicts between the brief and canonical docs, missing acceptance criteria, missing or weak behavioral test scenarios, unresolved open questions disguised as implementation notes, underspecified named contact surfaces, hidden operational details required by the flavor, non-goals that conflict with desired behavior, and implementation notes that over-constrain the solution without clarifying behavior.

Output should be compact and actionable:

```md
## Brief Findings

## Clarification Questions To Ask

## Readiness
```

`Readiness` should be one of:

- `ready`: no material brief gaps or material findings remain
- `needs clarification`: material questions remain
- `conflicted`: the brief conflicts with canonical docs or itself

The clarify agent consumes this review. If the review reports `needs clarification` or `conflicted`, the clarify agent should ask the user the smallest useful set of follow-up questions and update the brief after answers.

### Swift app clarify specialization

The `swift-app` flavor should extend the generic clarify loop with PennyBird-style behavior-first review:

- Read configured behavior/design docs, relevant implementation, nearby tests, and current UI flows.
- Clarify current behavior versus desired behavior before implementation.
- Treat copy and layout as first-class behavior when they affect user understanding.
- For visible UI changes, propose 2-3 practical copy/layout options with tradeoffs before finalizing the brief.
- Capture chosen labels, button titles, picker options, row/detail wording, empty states, confirmation text, error text, accessibility labels, and important visual states.
- Include user-centric behavioral test scenarios with setup, action, and expected outcome.
- For UI behavior that needs screenshot review, attach named `Visual moments:` directly under the relevant scenario using filesystem-safe slugs and short inspection instructions.

The Swift app brief template should map the older PennyBird feature brief structure into the agent-flow Change Brief:

```md
# Change Brief

## Request

## Current Behavior

## Desired Behavior

## Copy

## Design And Layout

## User Flows

## Edge Cases

## Behavioral Test Scenarios

## Non-Goals

## Open Questions

## Accepted Assumptions / Risks

## High-Level Implementation Notes

## Acceptance Criteria

## Review Checklist
```

For non-UI project flavors, keep the same loop but swap the flavor-specific focus areas. For example, Python libraries should emphasize public API, compatibility, typing, errors, packaging, docs/examples, and tests instead of copy/layout/visual moments.

### Implementation prompt contract

The implement/review loop exists to keep agent changes honest. Implementation should make real progress, but completion should be earned by verification and review rather than asserted by the implementing agent.

The implementation agent owns the change: it understands the objective, aligns with canonical docs and existing code before editing, makes the smallest scoped change that satisfies the objective, adds or updates tests when behavior changes or project rules require coverage, uses CLI validation and quality-gate commands for mechanical checks, treats findings and PR comments as claims to investigate, and reproduces bugs, regressions, and behavior drift with focused tests when practical before fixing them.

The review agent protects the boundary: it is read-only, checks the final workspace state against the brief or objective, canonical docs, tests, artifacts, and diff, reports only actionable issues that matter for current readiness, distinguishes blocking problems from unrelated cleanup, and does not expand scope or rewrite product intent.

The loop continues until either the change is verified and the implementation review is `ready`, or the agent can name a concrete blocker. The important invariant is that the final answer should reflect the actual state of the workspace: complete, blocked, or incomplete, never merely hopeful.

The implementation prompt should be templated by flavor and project config. It must work in two modes:

- Brief-targeted mode: if a Change Brief path is provided, read it first and treat it as the target contract.
- Objective-targeted mode: if no brief is provided, infer the target from the user request, current diff, PR context, and repository state, while still applying canonical docs and verification rules.

Reusable generic implementation rules:

- The agent must implement the full brief or stop as blocked; partial scope cannot be presented as complete.
- The agent should read the objective, canonical docs, local instructions, relevant implementation, nearby tests, and the active workbook when present before editing.
- Open questions that materially affect user-facing behavior should route back to clarification when a brief is involved, or be asked directly when working from simple instructions.
- Behavioral test scenarios in the brief are the test plan and must be accounted for before completion. Without a brief, changed behavior and edited tests should still be checked against canonical testing docs and configured review checklists.
- Verification should be flavor-specific: Swift apps require focused tests, affected UI tests, required visual moments, and final build; Python libraries require API/typing/docs/examples/package checks; Python backends require contract/database/job/integration verification.
- The workbook is required only when configured or when a brief workflow requires it.
- If the implement loop changes anything other than its workbook, completion requires a clean quality gate.
- Findings from users, PR reviews, or quality gates should be investigated against code, tests, and canonical docs before changing code.
- Bugs, regressions, and behavior drift should be reproduced with a focused test before fixing whenever practical; if reproduction fails, report the evidence rather than making speculative changes.
- PR comment handling is a specialization of implementation: infer the current brief when one exists, otherwise infer the target from the PR/diff; classify comments; check them against canonical docs, code, tests, and any brief; and only edit when the comment improves alignment.
- Quality-gate invocation details are adapter/tooling dependent, but the completion invariant is generic: if the implement loop changes anything other than its workbook, completion requires a clean read-only implementation quality gate.

The generic `implement.md.j2` should include shared partials for implementation workflow, completion rule, finding resolution, bug reproduction, PR update checks, and operating principles. It should render project identity and flavor, canonical docs, current change brief path, workbook path and command when available, verification commands and required build prefixes, quality-gate policy, PR comment handling policy, finding resolution and bug reproduction policy, and flavor-specific implementation standards.

### Implementation quality gate prompt contract

Review prompts should be review-only and should be rendered from project flavor plus config. They must work with or without a brief:

- Brief-targeted review: inspect the implementation against the Change Brief, canonical docs, tests, visual evidence, workbook, and current diff.
- Diff-targeted review: inspect the current branch/diff against canonical docs, surrounding code, configured checklists, and the user's objective when no brief exists.

In both modes, the reviewer must not edit files or expand scope.

The review contract should enforce findings first ordered by severity; only actionable current-readiness issues in findings; pre-existing or unrelated hygiene in scope notes unless it blocks current readiness; missing acceptance criteria or unverified behavioral scenarios as blocking; configured review checklists as part of the contract; screenshot/visual evidence for UI-affecting changes when configured or named in the brief; honest workbook content when a workbook exists or is required; and `ready` only when there are no useful findings, no blocking test gaps, no blocking workbook gaps, no actionable scope concerns, and the final workspace state has actually been reviewed.

The generic `review.md.j2` should render project identity and flavor, canonical docs, configured review checklists, current change brief path if provided, diff base branch if operating without a brief, workbook path and validation command if available or required, screenshot artifact locations and visual-moment policy, test/build expectations, output format and readiness vocabulary, and flavor-specific code-quality criteria.

## 9. Integrations

### Codex adapter reality

Codex project config exists, but it is not a project-level command system.

What Codex supports:

- user-level config in `~/.codex/config.toml`
- project-scoped config in `<repo>/.codex/config.toml` for trusted repos
- project-local hooks/rules through `.codex/`
- global custom prompt slash commands under `~/.codex/prompts/`, deprecated in favor of skills
- repo-specific skills under `.agents/skills/`

What `agent-flow` should not assume:

- no `.codex/commands/` project command directory as a first-class Codex feature
- no repo-shared custom prompt slash command mechanism

So the Codex integration should support three paths:

1. Interactive invocation: `agent-flow` renders the prompt/context and starts the configured Codex command in an interactive chat/session. This is the default for `start`, `clarify`, and `implement`.
2. Non-interactive invocation: if a project configures `mode = "exec"`, `agent-flow` inserts the `exec` subcommand and runs something like `codex exec ...` or `codex-kardaj exec ...`. Additional configured `args` come after the adapter-owned subcommand.
3. Repo skill: `agent-flow install codex` can generate a repo-specific skill in `.agents/skills/agent-flow/` that teaches Codex how to use the local `agent-flow` workflow.

When `workflow.start_launches_agent = true` and `[adapters.codex]` is enabled, `agent-flow start <brief>` should launch the configured Codex command interactively with the rendered implement prompt and current brief context. Conceptually this is `implement <brief>` mode, even if the underlying integration is not a project-local slash command.

Global prompt installation can remain an optional personal convenience, but it should be off by default because custom prompts live in the user's Codex home, are deprecated, and are not shared through the repo.

### AGENTS.md integration

`agent-flow init` or `agent-flow install codex` should be able to add a small durable instruction to the project `AGENTS.md`. This should nudge any agent in the repo toward the rendered prompts without depending on a tool-specific command system.

Recommended snippet:

```md
## Agent Workflow

- Before making implementation changes, checking PR state, addressing PR comments, or running PR checks, read and follow `prompts/agent-flow-implement.md`.
```

The instruction should be short and stable. It should not paste the full implementation prompt into `AGENTS.md`; the prompt belongs in `<project-root>/prompts/agent-flow-implement.md` so it can be regenerated from templates and reviewed as a normal project artifact.

This update should be idempotent: create the `## Agent Workflow` section if missing, update the known `agent-flow` bullet if present, and leave unrelated AGENTS.md content alone.

## 10. MVP

Build the smallest useful version:

1. `agent-flow init` creates config, templates, prompts, `changes/briefs`, `changes/current`, and `changes/done`.
2. `agent-flow new <slug>` creates a todo Change Brief with the next four-digit sequence prefix.
3. `agent-flow clarify <brief-or-request>` runs the clarification loop and must pass a fresh `ready` brief quality gate before reporting the brief ready to start.
4. `agent-flow start <brief>` creates the branch only when needed, configured, and permitted by the caller's Git policy; prepares `changes/current`; enforces a fresh `ready` brief quality gate backstop; and can launch the configured agent in implement mode.
5. `agent-flow implement <brief-or-objective>` runs the implementation loop and must run the read-only implementation quality gate before reporting complete after any non-workbook change.
6. `agent-flow status` validates config, the current workspace when present, brief validation, and gate freshness.
7. Minimal `agent-flow agent ...` mechanical commands exist for the workflows above: `status`, `paths`, `current`, `validate`, `render prompts`, `workbook`, `artifacts`, `gate`, and `doctor`, even if some are thin in v1.
8. `agent-flow install codex` can install the Codex repo skill and AGENTS.md workflow nudge from rendered project prompts. Other adapter install commands can follow after the MVP unless they are cheap aliases over the same machinery.
9. `agent-flow finish` archives the current change into `changes/done/<seq>-<slug>`, removes the durable source brief from `changes/briefs`, uses `gh` to merge an open PR for the current branch when one exists, and otherwise merges the branch into the configured trunk branch when Git integration and caller permissions allow it.
10. Project flavors provide contact surface checklists.
11. Adapters render from the same underlying prompts, but each adapter uses the target tool's real integration surface. Codex launches interactive sessions by default, can use `codex exec` when configured, and/or can install a repo skill; it does not rely on project-local slash commands.

## 11. Decisions

### Resolved decisions

- `changes/current` is gitignored by default.
- Managed changes use durable Change Brief artifacts; ad hoc tasks may use prompts and quality gates without a brief.
- `finish` operates on the single current managed change only.
- `start` copies the brief into `<project-root>/changes/current/CHANGE.md`; it does not move the source brief from `changes/briefs/`.
- `finish` writes final done metadata to the archived `changes/done/<change-id>/CHANGE.md`, then removes the source brief from `changes/briefs/`.
- Versioned durable artifacts live in `changes/briefs/` and `changes/done/`.
- Change brief files and archived change folders use four-digit sequence prefixes.
- Workbooks are required for managed changes when configured, not for ad hoc tasks by default.
- Brief validation is based on canonical semantic slots, with flavor-specific headings allowed.
- Contact surfaces use canonical IDs in config/frontmatter and display labels in prompts.
- Clarification is iterative and must stop when material user-facing or implementation-shaping questions remain.
- Clarification may proceed with explicitly accepted assumptions or risks, but not with unresolved material blockers.
- Existing briefs get a read-only first clarify pass.
- Later clarify passes may edit the brief after user answers or explicitly accepted assumptions.
- A read-only brief quality gate is mandatory before clarification can complete, and its findings feed back into clarification.
- `start` enforces a fresh `ready` brief quality gate before preparing `changes/current`.
- `clarify <raw-request>` creates/promotes to a managed brief by default; use ad hoc mode for non-durable clarification.
- The implement loop requires a quality gate after any non-workbook change.
- Codex `start`, `clarify`, and `implement` launches are interactive by default.
- `finish` creates a normalized archive from current using archive policy rather than blindly versioning noisy working files.
- `finish` records archive artifacts on the branch being merged, then uses `gh` to check for an open PR whose head branch is the current branch; if found, it merges that PR.
- If `finish` finds no open PR and Git integration is enabled, it merges the current branch into the configured trunk branch when the caller is allowed to mutate Git state.
- `start <brief>` creates the configured branch if needed and permitted by the caller's Git policy, prepares `changes/current`, and can launch the configured Codex adapter in implement mode.
- Codex does not have repo-shared project-level slash commands; use direct invocation or repo-specific skills instead.
- V1 project-specific workflow context is expressed as canonical docs and review checklists, not executable hooks.

### Current recommendation

For v1, keep Git mutation narrow and permission-aware: `start` may create the configured branch only when Git integration is enabled and the caller is allowed to mutate Git state, and `finish` may merge only after it has archived the current change and confirmed the PR or trunk target. Focus on durable status, current workspace handling, brief/workbook/archive handling, project flavors, adapter prompt generation, and predictable finish behavior before adding broader release orchestration.
