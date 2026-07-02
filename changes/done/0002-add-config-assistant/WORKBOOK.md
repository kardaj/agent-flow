---
agent_flow_cli_version: "0.1.0"
---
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
### 2026-07-02T13:50:28+02:00 - implementation: Add configuration assistant

Implemented configure/init-config launch flows, read-only intended config validation, rendered prompt templates, embedded CLI sync support, and focused workflow tests. Verified with pytest under pinned pytest<9 dev dependencies, black, ruff, embedded sync smoke, and workbook validation.

### 2026-07-02T13:55:12+02:00 - implementation: Nudge configuration changes through config

Updated the managed AGENTS.md snippet to route quality gate, prompt, and project-knowledge change requests through durable agent-flow.config/canonical-doc hooks via configure plus sync, instead of editing generated prompts directly. Added focused workflow assertions and reran the workflow test file.

### 2026-07-02T13:59:42+02:00 - implementation: Add config help for agents

Added an embedded agent config help command that describes safe config update flow, extension points, canonical-doc hooks, quality gate settings, and generated files not to edit directly. Updated the managed AGENTS.md nudge to tell agents to inspect this help before changing durable config hooks, then validate and sync. Also made canonical_docs and non-default quality gate settings survive sync.
