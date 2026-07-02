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
### 2026-07-01T08:11:35+02:00 - implementation: Fix implement command launch behavior

Updated agent-flow implement to resolve the active current brief when no argument is provided, pass raw non-brief arguments as ad hoc implementation objectives, launch the configured adapter, and use mode-specific invocation context labels.

### 2026-07-01T08:14:24+02:00 - implementation: Add agent CLI adapter boundary

Moved external agent process launching behind a generic AgentCliAdapter. Added shared AgentCliInvocation command-line construction used by the subprocess adapter and tests, covered Codex and Claude command shapes, missing executable handling, and updated CLI launch tests to use a fake adapter instead of monkeypatching subprocess.

### 2026-07-01T08:15:13+02:00 - implementation: Remove model policy from agent CLI test

Adjusted the Codex agent CLI adapter test fixture so it verifies configured-argument pass-through without implying agent-flow should select a Codex model; model choice remains owned by the user's agent CLI configuration.

### 2026-07-01T08:15:44+02:00 - implementation: Remove sandbox policy from agent CLI tests

Adjusted agent CLI adapter tests so Codex and Claude examples do not imply agent-flow should choose model, sandbox, or permission policy flags; those remain owned by user agent CLI configuration and configured args.

### 2026-07-01T08:27:00+02:00 - verification: Embedded local CLI implementation

Implemented sync/install support for .agent-flow/cli.sh and agent-flow.pyz, config preservation/default merging, Python pyproject metadata, embedded workflow entry point, and workbook version stamping. Verification: uv run --active --with black black agent_flow tests; uv run --active --with ruff ruff check --fix agent_flow tests; uv run --active --with pytest pytest -o addopts='' tests/test_workflow.py (29 passed); uv run --active --with 'pytest<9' --with pytest-black --with pytest-ruff --with pytest-mypy --with pytest-cov --with pytest-xdist pytest tests/test_workflow.py (33 passed, then repository-wide coverage threshold failed at 81% vs 97%).

### 2026-07-02T09:58:38+02:00 - verification: Prompt assets embedded CLI follow-up

Updated packaged prompt assets to use .agent-flow/cli.sh for project-local workflow commands and updated AGENTS.md/generated snippet guidance to keep agent_flow/assets/templates prompts in sync when CLI commands change. Verification: uv run --active --with black black agent_flow tests; uv run --active --with ruff ruff check --fix agent_flow tests; uv run --active --with pytest pytest -o addopts='' tests/test_workflow.py (30 passed); rg confirmed no remaining agent-flow agent references in packaged asset prompts.

### 2026-07-02T10:09:53+02:00 - verification: AGENTS managed block ownership

Moved the project-specific CLI asset prompt maintenance rule outside the managed AGENTS block. The generated managed block now states it is managed by agent-flow sync and project-specific instructions belong outside the markers. sync_project now refreshes the managed AGENTS block when update_agents_md is enabled. Verification: uv run --active --with black black agent_flow tests; uv run --active --with ruff ruff check --fix agent_flow tests; uv run --active --with pytest pytest -o addopts='' tests/test_workflow.py (31 passed).

### 2026-07-02T10:13:56+02:00 - verification: GitHub CI workflow

Added .github/workflows/ci.yml to run Black --check, Ruff check, and pytest through uv run --active in an activated Python 3.11 virtual environment. Verification: uv run --active --with black black --check agent_flow tests; uv run --active --with ruff ruff check agent_flow tests; uv run --active --with pytest pytest -o addopts='' tests (31 passed).
