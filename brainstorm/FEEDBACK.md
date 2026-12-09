I think this is a strong direction. The core idea feels right: **treat agent work as a first-class project artifact**, not as scattered prompts, chat history, or half-maintained PRDs.

The biggest thing I’d clarify is this:

**A Change Brief is not “documentation of intent.” It is the control surface for agent work.**

That framing helps separate it from PRDs, tickets, specs, and random planning docs.

## What feels especially good

The name **Change Brief** is much better than mini-PRD. PRD implies product requirements and can become bloated. “Brief” implies enough context to act, enough constraints to avoid damage, and enough reviewability to trust the agent.

The `changes/` root folder also makes sense. It says: “this project has an explicit change workflow.” I would avoid hiding the actual briefs under `.agent-flow/`; that should hold machinery, prompts, config, and templates. The change work itself deserves to be visible.

Something like:

```txt
changes/
  backlog/
    add-notification-settings.md
  active/
    improve-trip-map-clustering/
      CHANGE.md
      WORKBOOK.md
      notes/
  done/
    2026-06-27-improve-trip-map-clustering/
      CHANGE.md
      WORKBOOK.md
      SUMMARY.md
```

Or, if you want only one active change:

```txt
changes/
  briefs/
    add-notification-settings.md
  current/        # gitignored
  done/
```

Your idea of `changes/current` being gitignored is good because it gives the agent a scratch/workbook space without polluting the repo. But I would keep the **brief itself versioned** until the change is done, then move/copy the final state into `done`.

## The key concept: “critical contact surfaces”

This is the strongest phrase in your note.

I would make this the centerpiece of agent-flow.

Agents do not need to understand everything. They need to know where changes can cause damage.

For each project flavor, the clarify agent should ask about the surfaces that matter.

For example:

### iOS app

Critical surfaces might be:

```txt
- UI screens / SwiftUI views affected
- Navigation flow
- State ownership: @State, @Binding, ObservableObject, SwiftData, etc.
- Persistence: UserDefaults, SwiftData, CoreData, files
- Network/API calls
- Offline behavior
- Permissions
- Notifications/background tasks
- Accessibility
- Localization
- Analytics/events
- Testing expectations: previews, unit tests, UI tests
```

### Web app

```txt
- Routes/pages affected
- Components/design system impact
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
```

### Python backend service

```txt
- API shape/contracts
- Database schema/migrations
- Celery/background jobs
- External integrations
- Auth/permissions
- Idempotency/retries
- Error handling
- Observability/logging/metrics
- Configuration/env vars
- Data consistency
- Tests
```

### Python library

```txt
- Public API
- Backward compatibility
- Type hints
- Error model
- Performance expectations
- Dependency changes
- Packaging/versioning
- Documentation/examples
- Tests
```

This would make the clarify phase much more useful than a generic “ask clarifying questions” prompt.

## I’d make the workflow explicitly stateful

The CLI should maintain a small state machine.

Something like:

```txt
draft -> clarified -> active -> implemented -> reviewed -> done
```

Not every project needs all states, but the state model helps agents avoid ambiguity.

A Change Brief might contain frontmatter:

```yaml
---
id: improve-trip-map-clustering
status: clarified
created_at: 2026-06-27T10:15:00+02:00
started_at:
finished_at:
branch:
project_flavor: ios
touch_surfaces:
  - ui
  - persistence
  - map
---
```

Then the body can be simple:

```md
# Change Brief

## Goal

## Context

## Non-goals

## Critical contact surfaces

## Acceptance criteria

## Implementation notes

## Review checklist
```

The frontmatter lets the CLI automate without parsing prose too much.

## I’d separate “brief” from “workbook”

This distinction is important.

The **Change Brief** is the stable contract.

The **Workbook** is the agent’s working memory: discoveries, attempts, decisions, diffs, test results, TODOs, failed approaches.

So:

```txt
CHANGE.md     # human-reviewable intent and constraints
WORKBOOK.md   # agent execution log / accumulated reasoning summary
```

The workbook should not just be a transcript. It should generate reusable workflow improvements, as you said. I’d add a section like:

```md
## Workflow learnings

- Missing docs:
- Missing tests:
- Repeated ambiguity:
- Suggested project hook:
- Suggested prompt improvement:
```

Then `agent-flow finish` can extract those into `<project-root>/.agent-flow/inbox/improvements.md` or open a follow-up change.

## The CLI shape is good, but I’d tweak the verbs

Your proposed commands are good:

```txt
agent-flow init
agent-flow update
agent-flow clarify
agent-flow implement
agent-flow finish
```

I would consider this set:

```txt
agent-flow init
agent-flow new
agent-flow clarify
agent-flow start
agent-flow implement
agent-flow review
agent-flow finish
agent-flow improve
```

Why?

`implement` should probably not also mean “start the workflow.” Starting has repo side effects: branch creation, timestamps, copying to current, etc.

A possible flow:

```bash
agent-flow new add-notification-settings
agent-flow clarify add-notification-settings
agent-flow start add-notification-settings
agent-flow implement
agent-flow review
agent-flow finish
```

Or shortcut commands:

```bash
agent-flow clarify changes/briefs/foo.md
agent-flow start foo
agent-flow finish
```

`update` is a little vague. Maybe it means “update generated prompts/config from the latest agent-flow version,” but if so I’d name it:

```bash
agent-flow sync
```

or:

```bash
agent-flow upgrade
```

## I’d be careful with “injects commands into Codex and Claude”

The idea is right, but I’d avoid making the first version too magical.

Instead of literally injecting behavior into each agent tool, generate project-local command files where each tool expects them.

For example:

```txt
.agent-flow/
  config.toml
  prompts/
    clarify.md
    implement.md
    review.md
  hooks/
    canonical-docs.toml
```

Then adapters:

```bash
agent-flow install codex
agent-flow install claude
```

That could generate or update:

```txt
.codex/commands/clarify.md
.codex/commands/implement.md
.claude/commands/clarify.md
.claude/commands/implement.md
```

The important architecture idea: **agent-flow owns the workflow model; Codex/Claude are adapters.**

That keeps the system portable.

## Config should point to canonical docs

This is exactly right.

Example:

```toml
[project]
name = "PennyBird"
flavor = "ios"
main_branch = "develop"
branch_prefix = "change/"

[docs]
architecture = ["docs/architecture.md"]
testing = ["docs/testing.md"]
behaviors = ["docs/behaviors.md"]
design = ["docs/design-system.md"]

[surfaces]
enabled = ["ui", "persistence", "api", "navigation", "analytics"]

[workflow]
single_active_change = true
current_dir = "changes/current"
done_dir = "changes/done"
```

For backend:

```toml
[surfaces]
enabled = ["api", "database", "celery", "auth", "observability", "configuration"]
```

This gives you flavor-specific defaults but lets projects override them.

## The clarification gate should produce a score

Not too heavy, but useful.

Example:

```txt
Clarification quality:
- Goal clarity: good
- Acceptance criteria: weak
- Critical surfaces: incomplete
- Risk areas: good
- Test plan: missing

Recommendation: do not implement yet.
Missing questions:
1. Should this change affect existing saved items?
2. What should happen offline?
3. Is analytics required?
```

Then the user can approve anyway:

```bash
agent-flow clarify --accept-risk
```

This is helpful because the clarify agent becomes a quality gate, not just a question generator.

## My main caution

Do not let `agent-flow` become a project-management system.

The valuable unit is small:

```txt
One change.
One brief.
One workbook.
One branch.
One lifecycle.
One final summary.
```

That is the magic.

Avoid too many concepts early: epics, milestones, dependencies, personas, scoring systems, dashboards, etc. Those can come later. The first version should make agent work **repeatable, reviewable, and cleanly archived**.

## My suggested mental model

I’d define it like this:

> `agent-flow` is a lightweight change-management workflow for agentic coding. It turns vague feature intent into a reviewed Change Brief, creates an isolated working context, guides implementation through project-specific contact surfaces, and archives the completed work with its workbook and learnings.

That’s crisp enough to drive product decisions.

## One opinionated recommendation

Make the Change Brief format boring and stable.

Make the workflow around it smart.

The brief should be readable in GitHub, editable by humans, and understandable without the CLI. The CLI should automate state, prompts, branches, movement, and archival — but the artifact itself should remain plain Markdown.

That gives you durability.

My instinct: this is worth building, and the differentiator is not “agent prompts.” It is the combination of:

**project-flavored clarification gates + critical contact surfaces + persistent workbooks + clean lifecycle automation.**
