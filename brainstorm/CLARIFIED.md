# agent-flow clarified

## One-line definition

`agent-flow` is a Python library and CLI for managing agentic coding workflows: durable managed changes with a Change Brief, active workspace, optional workbook, and archive; plus lightweight ad hoc implementation/review loops for direct objectives and PR diffs.

## Core thesis

The library should not be a project-management system, prompt collection, or PRD generator. It should manage the control surface around agent work so that vague intent becomes a clarified, reviewable, implementable, and archived change.

The central idea is: a Change Brief is the control surface for managed agent work.

The second central idea is: clarification should be organized around critical contact surfaces, because those are where an agent is most likely to cause expensive damage.

The prompt design principle is: prompts are for powerful frontier models. They should define contracts, priorities, invariants, required context, and stop conditions without over-prescribing judgment-heavy work. Mechanical precision should live in CLI commands whenever possible.

## Primary users

- You, using Codex/Claude/Gemini-style agents across Swift apps, web apps, Python backends, and Python libraries.
- A future teammate who needs to understand what an agent was asked to do, what it touched, what it learned, and how the result was verified.

## Non-goals

- Do not become Jira, Linear, or a milestone tracker.
- Do not require every brief to become a full PRD.
- Do not store raw chat transcripts as the primary artifact.
- Do not make agent-specific behavior the core abstraction.
- Do not hide meaningful project work inside `.agent-flow/`.
- Do not make prompts brittle by encoding every small procedural step that can be handled by a CLI validation command.

## Core nouns

- Managed Change: A durable workflow with a Change Brief, lifecycle state, active workspace, configured evidence, and archived outcome.
- Ad Hoc Task: A direct objective, PR check, or diff review that can use the same prompts and quality gates without creating a durable Change Brief workflow.
- Change Brief: The stable, human-readable contract for one managed change. It describes the goal, context, constraints, contact surfaces, acceptance criteria, and review checklist.
- Workbook: The agent's execution memory for one active managed change, when configured. It records discoveries, decisions, failed paths, test results, follow-ups, and workflow learnings.
- Contact Surface: A part of the system where a change can alter behavior, contracts, data, user experience, deployment, or maintenance risk.
- Project Flavor: A preset that defines the default contact surfaces and clarification checklist for a project type, such as `swift-app`, `web-app`, `python-backend`, or `python-lib`.
- Prompt Template: A reusable prompt with shared contracts and flavor-specific sections rendered from project config, canonical docs, contact surfaces, and adapter settings. Templates should stay lean where the CLI can provide mechanical checks.
- Adapter: A generated integration for a specific agent tool, such as Codex or Claude. Adapters consume the agent-flow model but do not own it.

## Lifecycle

`agent-flow` supports two operating modes:

- Managed change: a durable brief-backed workflow using `changes/briefs`, `changes/current`, and `changes/done`.
- Ad hoc task: a direct implementation, review, PR update check, or diff quality gate that uses rendered prompts and CLI affordances without creating durable change artifacts.

Only managed changes require a Change Brief. Ad hoc tasks may still use canonical docs, quality gates, and rendered prompts, but they do not claim a sequence number or archive unless promoted into a managed change.

The durable file lifecycle is small:

```txt
draft -> clarified -> active -> done
```

`implemented` and `reviewed` are useful readiness markers, but they do not need to be durable lifecycle states in v1. They can be derived from validation, workbook evidence, artifacts, and quality-gate freshness while a change is `active`.

The agent process around that lifecycle is:

```txt
clarify loop -> reviewed brief -> implement loop -> reviewed implementation
```

Each durable state should be explicit in frontmatter so the CLI can automate without parsing prose. Derived readiness should be reported by `agent-flow status`.

## Agent loops and quality gates

`clarify` and `implement` are loops, not one-shot commands. Each loop has an owner agent that works to its best ability, a read-only quality gate that checks whether the result is good enough, a finishing condition based on a fresh clean review, and a retry path when the gate reports findings.

```txt
clarify agent -> brief quality gate -> clarify agent resolves findings -> reviewed brief
implement agent -> implementation quality gate -> implement agent resolves findings -> reviewed implementation
```

A loop is not complete because the owner agent believes it is complete. It is complete only when the required quality gate is fresh and clean, or when the agent reports a concrete blocker. This is core workflow behavior, not a configurable default.

For quality gates, `clean` means no blocking findings, no unresolved material questions, no conflicts with canonical docs or project rules, and no stale review relative to the current brief, objective, or file set. Review prompts express a clean result as `ready`; gate freshness commands express it as `QUALITY_GATE_FRESH`.

`clarify` can mark `Clarification Complete` only when the brief has no unresolved material clarification gaps, accepted assumptions and risks are recorded separately from open questions, required canonical slots are present enough for implementation, and the latest brief quality gate is fresh and `ready`.

If the brief review returns `needs clarification` or `conflicted`, the clarify loop must continue by asking focused questions or updating the brief from already-approved assumptions. It must not silently patch material product decisions.

`implement` can report complete only when the full brief or objective has been implemented, required verification has run or concrete blockers are named, configured workbook and artifacts are current, and the latest implementation quality gate is fresh and clean after any non-workbook change.

If the implementation review reports findings, the implement loop must investigate them, fix valid issues, rerun relevant verification, and rerun the quality gate until clean or blocked.

## Repository layout

Use visible project artifacts for change work and rendered prompts, and hidden project machinery for templates/config.

This generated project layout must be compatible with running `agent-flow init` inside the `agent-flow` repository itself. The library's built-in templates, prompt examples, and default assets must live inside the Python package, not in top-level `changes/`, `prompts/`, or `.agent-flow/` paths that `init` owns for the target project.

The Git behavior described below is product behavior for repositories that enable it and for callers allowed to mutate Git state. It does not override this repository's development rules: agents working in the `agent-flow` repo must obey its AGENTS.md policy, where Git access is read-only and branch creation is forbidden.

Package assets are the installed defaults. Project-local `.agent-flow/templates/` files are copies or overrides created by `init` for the target repository. `agent-flow upgrade` should compare package defaults, project overrides, and rendered prompts without treating the package asset directory as managed project state.

```txt
changes/
  briefs/
    0001-add-notification-settings.md   # versioned backlog/ready briefs
  current/                       # gitignored working area for exactly one active change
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

Prefer one active change at a time for the first version. Multiple active changes can come later if there is a real need.

`changes/current` should be gitignored by default. It is the live agent workspace and can contain noisy notes, partial workbook entries, screenshots, logs, and intermediate implementation context. Durable artifacts should become versioned when `finish` archives them under `changes/done/<seq>-<slug>/`.

`finish` should not blindly version every file under `changes/current`. It should create a normalized archive using the configured archive policy: final `CHANGE.md`, generated `SUMMARY.md`, registered artifacts, and `WORKBOOK.md` when present or required. Noisy scratch notes, raw logs, and unregistered temporary files should stay out of `changes/done/` by default.

`changes/briefs/` should contain not-done durable briefs. `changes/done/` should contain completed archives. `finish` should move the durable brief out of `changes/briefs/` when it creates `changes/done/<seq>-<slug>/`, so the same sequence does not remain in both durable registries.

Change brief files and archived change folders should use a four-digit sequence prefix:

```txt
changes/briefs/0001-add-notification-settings.md
changes/briefs/0002-improve-trip-map-clustering.md
changes/done/0001-add-notification-settings/
```

The sequence gives stable ordering independent of dates, branch names, or changing titles. The slug can be renamed before work starts if needed, but the sequence should remain stable.

Sequence allocation should scan `changes/briefs/` and `changes/done/`, find existing four-digit prefixes, and choose the next integer. `changes/current/` should not allocate a new sequence; it inherits the sequence and slug of the active brief. During active work, the sequence may appear in `changes/briefs/` and the gitignored `changes/current/`; after `finish`, it should appear only in `changes/done/`.

## Change Brief shape

The brief should be boring Markdown with small YAML frontmatter.

```md
---
id: 0001-add-notification-settings
sequence: 1
slug: add-notification-settings
status: clarified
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

## Workbook shape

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

## Contact surface presets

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

### Swift app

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

### Web app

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

### Python backend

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

### Python library

- Public API
- Backward compatibility
- Type hints
- Error model
- Performance expectations
- Dependency changes
- Packaging/versioning
- Documentation/examples
- Tests

## CLI contract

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

Command responsibilities:

- `init`: Create `.agent-flow/config.toml`, prompt templates, rendered `prompts/agent-flow-*.md`, `changes/`, and an AGENTS.md workflow instruction when requested.
- `new`: Allocate the next four-digit sequence and create a draft brief at `changes/briefs/<seq>-<slug>.md`.
- `start`: Prepare the active workflow for the brief. If Git integration is enabled, the branch does not exist, and the caller is allowed to mutate Git state, create it using the configured Git policy; otherwise report the intended branch metadata without changing Git. Copy the brief into `changes/current/CHANGE.md` if needed; enforce a fresh `ready` brief quality gate; set `started_at`; create `WORKBOOK.md` when required; record branch metadata; and, when a Codex adapter is configured, start an interactive Codex chat/session in `implement <brief>` mode.
- `clarify`: Run the clarify agent loop for a brief or raw request. A raw request creates/promotes to a managed brief by default unless `--ad-hoc` is used. The loop may update the brief after the read-only first pass and must run a read-only `review-brief` quality gate before declaring clarification complete. When a Codex adapter is configured, this should start an interactive Codex chat/session in clarify mode.
- `implement`: Run the implementation agent loop for a brief or direct objective. If the loop changes anything other than its workbook, it must run an external read-only implementation quality gate before declaring completion. When a Codex adapter is configured, this should start an interactive Codex chat/session in implement mode.
- `status`: Show the active change, state, missing fields, verification status, and branch metadata when configured.
- `finish`: Finish the single current managed change. Create `changes/done/<seq>-<slug>/` from `changes/current/` using the archive policy, write final `status: done` and `finished_at` into the archived `CHANGE.md`, remove the durable source brief from `changes/briefs/`, write `SUMMARY.md`, and clear current. If there is no current change, fail with a clear message.
- `install`: Generate adapter files or repo skills for an agent tool using rendered project-local prompts and the configured adapter command; when configured, also add or update the short AGENTS.md workflow instruction. For Codex, this should not assume project-local slash commands exist.
- `upgrade`: Refresh base templates from the installed agent-flow version, then re-render project prompts under `prompts/agent-flow-*.md` while preserving user config and local overrides.

`start` and `finish` manage the project workflow. `start` is also the default handoff into implementation: it makes the workspace active and can launch the configured agent with the rendered implement prompt. `clarify` and `implement` manage agent loops. They can be called at any time with either a brief or a direct request, but the assumed full process is clarify the objective into a reviewed brief, start the workflow with a freshness check, implement, review the implementation, then finish/archive.

## Agent mechanical CLI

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

### State and path discovery

Agents should not guess where the active brief, workbook, prompts, screenshots, or archive folder live.

- `agent status`: Report project flavor, active change, lifecycle state, current prompt files, missing required sections, dirty workflow state, and whether a quality gate is required.
- `agent paths`: Print configured paths for `changes/briefs`, `changes/current`, `changes/done`, rendered prompts, AGENTS.md, canonical docs, review checklist sources, artifact roots, and screenshot roots.
- `agent current`: Print the active change id, sequence, slug, brief path, current `CHANGE.md`, workbook path, and done archive target.

### Brief validation

`agent validate brief` should check that a Change Brief is usable before implementation:

- filename uses `<seq>-<slug>.md` with the configured digit count
- frontmatter id, sequence, slug, status, flavor, and timestamps are coherent
- sequence is unique across durable registries: a completed sequence should not remain in both `changes/briefs` and `changes/done`
- required canonical slots exist for the project flavor, even when rendered under flavor-specific heading names
- configured canonical docs are referenced or injected by the rendered prompt
- critical contact surfaces are declared
- acceptance criteria are present and testable
- behavioral test scenarios exist when behavior changes
- open questions contain no material blockers; explicitly accepted assumptions or risks are recorded separately
- visual moments are well-formed for UI scenarios when configured

`agent validate brief-review` should check whether a brief has passed the mandatory read-only brief quality gate, whether the review was run against the current brief contents, and whether any `needs clarification` or `conflicted` findings remain unresolved.

### Workbook validation

`agent workbook validate` should check that execution records are honest and useful, when the workflow requires a workbook:

- workbook exists for the active change
- latest entry has generated metadata when configured
- changed behavior, verification, scenario coverage, screenshots, surprises, struggles, environment improvements, automation opportunities, and follow-ups are recorded
- each acceptance criterion and behavioral test scenario is accounted for
- unimplemented or unverified brief scope is not hidden as a follow-up
- commands that failed or could not run are listed with reasons
- review-fix entries include finding dispositions and rerun verification

### Artifact validation

`agent artifacts` commands should manage non-source evidence associated with the change:

- screenshots and visual moments
- generated data files
- logs or build outputs worth preserving
- benchmark or performance evidence
- exported API schemas or contract snapshots

`agent artifacts validate` should check that referenced files exist, paths are stable, visual moment names are filesystem-safe, generated data has source metadata, and archived artifacts are copied into `changes/done/<seq>-<slug>/` during `finish`.

### Quality-gate freshness

`agent gate status` should be a mechanical freshness check, not a subjective judgment. It should support both brief quality gates and implementation quality gates.

- `QUALITY_GATE_REQUIRED`: no fresh clean review applies to a brief or file set that requires one.
- `QUALITY_GATE_FRESH`: the latest clean review applies to the current brief or workflow-relevant file set.
- `QUALITY_GATE_NOT_REQUIRED`: the requested gate does not apply to the current loop state, such as an implement loop that made no non-workbook changes.
- `QUALITY_GATE_BLOCKED`: a required quality gate cannot run.

`agent gate mark-clean` should record the review agent id, reviewed file hash, prompt path, review prompt hash, and timestamp. Any relevant file edit after that should invalidate the gate.

### Doctor checks

`agent doctor` should catch project setup problems:

- missing rendered prompts
- stale rendered prompts relative to templates/config
- package asset paths colliding with generated project paths
- missing AGENTS.md workflow instruction when enabled
- missing or unreadable canonical docs
- missing embedded checklist heading
- inconsistent sequence prefixes
- `changes/current` not ignored when configured to be ignored
- unsupported adapter command
- unavailable quality gate command/model, when required

## Python library shape

The package should expose a real library underneath the CLI.

```txt
agent_flow/
  models.py          # ChangeBrief, Workbook, ProjectConfig, State
  paths.py           # ProjectPaths, discovery, validation
  config.py          # load/save config.toml
  brief.py           # create/update/validate briefs
  workflow.py        # lifecycle transitions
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

The CLI should be thin. The workflow rules should live in importable Python functions so project-specific scripts can call them later.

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

## Config shape

```toml
[project]
name = "PennyBird"
flavor = "swift-app"

[workflow]
single_active_change = true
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
main_branch = "develop"
branch_prefix = "change/"
create_branch_on_start = true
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

Flavor names should describe the project shape rather than the language alone:

- `swift-app`
- `web-app`
- `python-backend`
- `python-lib`
- later: `cli-tool`, `monorepo-web-backend`, `mobile-app`, or project-local custom flavors

Canonical docs should be named project-owned sources that prompts can reference and inject. A canonical doc entry can point to one or more files and declare which rendered prompts should receive it. Review checklists use the same idea but may target a full file or a heading inside a larger canonical doc.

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

## Prompt templating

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
- lifecycle state
- sequence allocation
- prompt rendering
- brief validation
- workbook validation
- artifact registration and validation
- quality-gate freshness
- project setup checks

When a prompt needs mechanical precision, it should point to an `agent-flow agent` command rather than spell out fragile procedural detail. For example, prefer `Run agent-flow agent validate brief <path> and address blocking validation errors` over duplicating the full validation checklist inside every prompt.

The template inputs should include:

- project name
- project flavor
- canonical docs
- review checklists
- enabled contact surfaces
- brief template sections
- clarify loop rules
- adapter command/config
- project-specific wording overrides

For example, one generic `clarify.md.j2` can render differently for `swift-app`, `python-backend`, `python-lib`, and `web-app`:

- `swift-app`: emphasizes behavior docs, design docs, user-visible copy/layout, accessibility, navigation, persistence, UI test scenarios, and visual moments.
- `web-app`: emphasizes routes/pages, components, design system, client/server boundaries, auth, forms, loading/error/empty states, responsiveness, accessibility, and browser-visible tests.
- `python-backend`: emphasizes API contracts, database migrations, background jobs, idempotency, retries, auth, observability, configuration, and data consistency tests.
- `python-lib`: emphasizes public API, backward compatibility, typing, error model, dependency policy, packaging/versioning, docs/examples, and unit/property tests.

Rendered prompts should be copied into the visible project `prompts/` directory, not hidden under `.agent-flow/`. The default rendered files are:

- `prompts/agent-flow-clarify.md`
- `prompts/agent-flow-review-brief.md`
- `prompts/agent-flow-implement.md`
- `prompts/agent-flow-review.md`

These files are the model-facing prompt surface that AGENTS.md, Codex skills, Claude commands, direct invocations, and humans can reference. The source of truth is still config plus templates. If a project needs custom behavior, prefer explicit config overrides or a project-local template override rather than editing generated prompts directly.

Prompt templates should be composed from shared partials plus flavor-specific sections. Some behavior is universal across project types and should not be duplicated in every flavor prompt:

- implementation workflow
- completion rule
- quality-gate loop
- finding resolution
- bug/regression/behavior-drift reproduction
- PR update handling
- operating principles
- standard review output shape

Flavor-specific sections should add only the parts that truly vary, such as Swift UI visual moments, Python backend authorization/query-efficiency checks, Python library public API compatibility, or web app route/component/accessibility checks.

Example source prompts should live outside this overview so `CLARIFIED.md` stays readable:

- [Generic implementation workflow partial](example-prompts/partials/implementation-workflow.md)
- [Python backend brief review prompt example](example-prompts/agent-flow-review-brief.python-backend.md)
- [Swift app implement prompt example](example-prompts/agent-flow-implement.swift-app.md)
- [Swift app review prompt example](example-prompts/agent-flow-review.swift-app.md)
- [Python backend implement prompt example](example-prompts/agent-flow-implement.python-backend.md)
- [Python backend diff quality gate example](example-prompts/agent-flow-review.python-backend.md)

## Codex adapter reality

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

When `workflow.start_launches_agent = true` and `[adapters.codex]` is enabled, `agent-flow start <brief>` should launch the configured Codex command interactively with the rendered implement prompt and active brief context. Conceptually this is `implement <brief>` mode, even if the underlying integration is not a project-local slash command.

Global prompt installation can remain an optional personal convenience, but it should be off by default because custom prompts live in the user's Codex home, are deprecated, and are not shared through the repo.

## AGENTS.md integration

`agent-flow init` or `agent-flow install codex` should be able to add a small durable instruction to the project `AGENTS.md`. This should nudge any agent in the repo toward the rendered prompts without depending on a tool-specific command system.

Recommended snippet:

```md
## Agent Workflow

- Before making implementation changes, checking PR state, addressing PR comments, or running PR checks, read and follow `prompts/agent-flow-implement.md`.
```

The instruction should be short and stable. It should not paste the full implementation prompt into `AGENTS.md`; the prompt belongs in `prompts/agent-flow-implement.md` so it can be regenerated from templates and reviewed as a normal project artifact.

This update should be idempotent: create the `## Agent Workflow` section if missing, update the known `agent-flow` bullet if present, and leave unrelated AGENTS.md content alone.

## Clarification gate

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

## Spirit of the clarification loop

The clarification loop exists to turn intent into a brief that can safely guide implementation. It is not meant to make the user write a PRD, and it is not a ritual of asking questions for their own sake.

The clarify agent should behave like a careful product-and-engineering partner:

- It reads enough project context to understand current behavior, existing constraints, and likely impact.
- It separates material uncertainty from harmless detail.
- It asks only questions whose answers would change user-facing behavior, test expectations, implementation direction, risk, or scope.
- It improves the brief after answers, then checks whether the improved brief still has material gaps.
- It stops before implementation when unresolved ambiguity would force the implementation agent to invent product behavior.

The desired output is not a perfect document. It is a brief with enough behavioral clarity, contact-surface awareness, acceptance criteria, and testable scenarios that an implementation agent can proceed without surprising the user or damaging project contracts.

## Clarify loop contract

The Swift app clarification prompt reveals a reusable contract that should become part of agent-flow.

Clarification is not a one-shot rewrite. It is an iterative loop:

```txt
read context -> gap review -> focused questions -> brief update -> residual gap review
```

The clarify agent should stop whenever material unanswered questions remain. It should not update a brief and ask unanswered material questions in the same response.

For existing briefs, the first clarify pass should always be read-only:

- Read the brief, configured canonical docs, relevant implementation, and nearby tests.
- Return a gap review and focused questions.
- Do not edit files.
- Do not mark open questions as resolved.
- If no material gaps are found, ask for confirmation before updating.

Material clarification gaps are questions that affect:

- user-facing behavior
- visible UI states, edge cases, or flows
- behavioral test scenarios
- high-level implementation direction
- copy, labels, empty states, errors, confirmations, accessibility labels, or layout when visible UI changes are involved

Non-material clarification topics should be deferred:

- low-level code design
- exact helper/function names
- speculative refactors
- detailed schema or persistence design unless the feature depends on it
- brittle test implementation details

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

Before marking clarification complete, the clarify loop must run a read-only brief quality gate. This review should inspect the draft brief as an implementation contract and surface hidden gaps, contradictions, or missing contact-surface decisions. Any material review finding should be converted into another focused clarification round rather than being silently patched by the agent. `start` should enforce a fresh `ready` brief quality gate as a backstop in case the brief changed after clarification completed.

## Brief review prompt contract

The brief review prompt is the mandatory quality gate for the Change Brief itself. The clarify loop runs it after the clarification agent believes no material gaps remain. `start` must enforce a fresh `ready` brief quality gate before entering active implementation, even when a previously reviewed brief has changed since clarification completed.

Its job is not to rewrite the brief. Its job is to ask: "Could a strong implementation agent execute this without inventing important behavior or violating project contracts?"

The brief reviewer should inspect:

- the Change Brief
- configured canonical docs
- project flavor and enabled contact surfaces
- configured brief-quality checklists
- nearby implementation or tests when needed to detect current-behavior conflicts

The review should look for:

- contradictions inside the brief
- conflicts between the brief and canonical docs
- missing acceptance criteria
- missing or weak behavioral test scenarios
- unresolved open questions disguised as implementation notes
- contact surfaces named by the change but not specified enough to implement
- hidden operational details required by the flavor, such as task names, queues, migrations, permissions, API contracts, error behavior, background job idempotency, copy/layout choices, or public API compatibility
- non-goals that conflict with desired behavior
- implementation notes that over-constrain the solution without clarifying behavior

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

## Swift app clarify specialization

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

## Spirit of the implement/review loop

The implement/review loop exists to keep agent changes honest. Implementation should make real progress, but completion should be earned by verification and review rather than asserted by the implementing agent.

The implementation agent owns the change:

- It understands the objective, whether it comes from a Change Brief or a direct user request.
- It aligns with canonical docs and existing code before editing.
- It makes the smallest scoped change that satisfies the objective.
- It adds or updates tests when behavior changes or project rules require coverage.
- It uses CLI validation and quality-gate commands for mechanical checks instead of relying on prose memory.
- It treats findings and PR comments as claims to investigate, not orders to apply blindly.
- It reproduces bugs, regressions, and behavior drift with focused tests when practical before fixing them.

The review agent protects the boundary:

- It is read-only.
- It checks the final workspace state against the brief or objective, canonical docs, tests, artifacts, and diff.
- It reports only actionable issues that matter for current readiness.
- It distinguishes blocking problems from unrelated cleanup.
- It does not expand scope or rewrite product intent.

The loop continues until either the change is verified and the implementation review is `ready`, or the agent can name a concrete blocker. The important invariant is that the final answer should reflect the actual state of the workspace: complete, blocked, or incomplete, never merely hopeful.

## Implementation prompt contract

The implementation prompt should also be templated by flavor and project config. It must work in two modes:

- Brief-targeted mode: if a Change Brief path is provided, read it first and treat it as the target contract.
- Objective-targeted mode: if no brief is provided, infer the target from the user request, current diff, PR context, and repository state, while still applying canonical docs and verification rules.

The PennyBird and Python backend implementation prompts have several reusable rules that should become generic `agent-flow` behavior:

- The agent must implement the full brief or stop as blocked; partial scope cannot be presented as complete.
- The agent should read the objective, canonical docs, local instructions, relevant implementation, nearby tests, and the active workbook when present before editing.
- Open questions that materially affect user-facing behavior should route back to clarification when a brief is involved, or be asked directly when working from simple instructions.
- Behavioral test scenarios in the brief are the test plan and must be accounted for before completion. Without a brief, changed behavior and edited tests should still be checked against canonical testing docs and configured review checklists.
- Verification should be flavor-specific: Swift apps require focused tests, affected UI tests, required visual moments, and final build; Python libraries require API/typing/docs/examples/package checks; Python backends require contract/database/job/integration verification.
- The workbook is required only when configured or when a brief workflow requires it.
- If the implement loop changes anything other than its workbook, completion requires a clean quality gate.
- Findings from users, PR reviews, or quality gates should be investigated against code, tests, and canonical docs before changing code.
- Bugs, regressions, and behavior drift should be reproduced with a focused test before fixing whenever practical; if reproduction fails, report the evidence rather than making speculative changes.
- PR comment handling is a specialization of implementation: infer the active brief when one exists, otherwise infer the target from the PR/diff; classify comments; check them against canonical docs, code, tests, and any brief; and only edit when the comment improves alignment.
- Quality-gate invocation details are adapter/tooling dependent, but the completion invariant is generic: if the implement loop changes anything other than its workbook, completion requires a clean read-only implementation quality gate.

The generic `implement.md.j2` should include shared partials for implementation workflow, completion rule, finding resolution, bug reproduction, PR update checks, and operating principles. It should then render flavor-specific sections from config:

- project identity and flavor
- canonical docs to read or reference
- active change brief path
- workbook path and workbook command, if available
- verification commands and required build prefixes
- quality-gate policy
- PR comment handling policy
- finding resolution and bug reproduction policy
- flavor-specific implementation standards

## Review prompt contract

Review prompts should be review-only and should be rendered from project flavor plus config. They must work with or without a brief:

- Brief-targeted review: inspect the implementation against the Change Brief, canonical docs, tests, visual evidence, workbook, and current diff.
- Diff-targeted review: inspect the current branch/diff against canonical docs, surrounding code, configured checklists, and the user's objective when no brief exists.

In both modes, the reviewer must not edit files or expand scope.

The review contract should enforce:

- Findings first, ordered by severity.
- Only actionable, current-readiness issues go in findings.
- Pre-existing or unrelated hygiene belongs in scope notes unless it blocks current readiness.
- Missing acceptance criteria or unverified behavioral scenarios are blocking.
- Configured review checklists are part of the review contract. If `test_scenario_quality` is configured, new or edited tests should be checked against it.
- For UI-affecting changes, screenshot/visual evidence is part of verification when configured or named in the brief.
- If a workbook exists or is required by config, it must be honest: changed files, verification, scenario coverage, screenshots, surprises, struggles, environment improvements, automation opportunities, and follow-ups should be clear.
- `ready` is allowed only when there are no useful findings, no blocking test gaps, no blocking workbook gaps, no actionable scope concerns, and the final workspace state has actually been reviewed.

The generic `review.md.j2` should render sections from config:

- project identity and flavor
- canonical docs to read or reference
- configured review checklists and whether they are embedded under headings or standalone files
- active change brief path, if provided
- diff base branch, if operating without a brief
- workbook path and validation command, if available or required
- screenshot artifact locations and visual-moment policy
- test/build expectations
- output format and readiness vocabulary
- flavor-specific code-quality criteria

## MVP

Build the smallest useful version:

1. `agent-flow init` creates config, templates, prompts, `changes/briefs`, `changes/current`, and `changes/done`.
2. `agent-flow new <slug>` creates a draft Change Brief with the next four-digit sequence prefix.
3. `agent-flow clarify <brief-or-request>` runs the clarification loop and must pass a fresh `ready` brief quality gate before marking the brief clarified.
4. `agent-flow start <brief>` creates the branch only when needed, configured, and permitted by the caller's Git policy; prepares `changes/current`; enforces a fresh `ready` brief quality gate backstop; and can launch the configured agent in implement mode.
5. `agent-flow implement <brief-or-objective>` runs the implementation loop and must run the read-only implementation quality gate before reporting complete after any non-workbook change.
6. `agent-flow status` validates config and active change state.
7. Minimal `agent-flow agent ...` mechanical commands exist for the workflows above: `status`, `paths`, `current`, `validate`, `render prompts`, `workbook`, `artifacts`, `gate`, and `doctor`, even if some are thin in v1.
8. `agent-flow install codex` can install the Codex repo skill and AGENTS.md workflow nudge from rendered project prompts. Other adapter install commands can follow after the MVP unless they are cheap aliases over the same machinery.
9. `agent-flow finish` archives the current change into `changes/done/<seq>-<slug>` and removes the durable source brief from `changes/briefs`.
10. Project flavors provide contact surface checklists.
11. Adapters render from the same underlying prompts, but each adapter uses the target tool's real integration surface. Codex launches interactive sessions by default, can use `codex exec` when configured, and/or can install a repo skill; it does not rely on project-local slash commands.

## Open decisions

- Should `finish` merge branches, or should it only archive artifacts and leave GitHub/Git actions to the user?
- Should project hooks be simple doc paths in config, or executable hook commands later?

## Resolved decisions

- `changes/current` is gitignored by default.
- Managed changes use durable Change Brief artifacts; ad hoc tasks may use prompts and quality gates without a brief.
- `finish` operates on the single current managed change only.
- `start` copies the brief into `changes/current/CHANGE.md`; it does not move the source brief from `changes/briefs/`.
- `finish` writes final done metadata to the archived `CHANGE.md`, then removes the source brief from `changes/briefs/`.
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
- `start` enforces a fresh `ready` brief quality gate before entering active implementation.
- `clarify <raw-request>` creates/promotes to a managed brief by default; use ad hoc mode for non-durable clarification.
- The implement loop requires a quality gate after any non-workbook change.
- Codex `start`, `clarify`, and `implement` launches are interactive by default.
- `finish` creates a normalized archive from current using archive policy rather than blindly versioning noisy working files.
- `start <brief>` creates the configured branch if needed and permitted by the caller's Git policy, prepares `changes/current`, and can launch the configured Codex adapter in implement mode.
- Codex does not have repo-shared project-level slash commands; use direct invocation or repo-specific skills instead.

## Current recommendation

For v1, keep Git mutation narrow and permission-aware: `start` may create the configured branch only when Git integration is enabled and the caller is allowed to mutate Git state, but `finish` should archive artifacts and leave merge/PR completion as an explicit later decision. Focus on the workflow lifecycle, brief/workbook/archive handling, project flavors, and adapter prompt generation before orchestrating PR merges.
