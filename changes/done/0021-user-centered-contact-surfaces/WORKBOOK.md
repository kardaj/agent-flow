---
agent_flow_cli_version: "0.1.0"
---
# Workbook

## Current understanding

## Decisions

## Files and areas inspected

## Implementation log

## Verification

Full command results are recorded in the verification entry below.

## Follow-ups

## Workflow learnings

- Missing docs:
- Missing tests:
- Repeated ambiguity:
- Suggested project hook:
- Suggested prompt improvement:
### 2026-09-27T13:42:42+02:00 - implementation: User-centered contact surfaces and retired tests migration

Implemented raw/effective configured surfaces, retirement validation and warnings, configure guidance, user-centered prompt/doc contracts, queued brief migration, and focused subprocess tests. Preserved the existing config bytes during sync. Trial rewrite for archived 0020 is in changes/current/artifacts/0020-contact-surface-check.md (360 words versus 1793 by the same count); archived brief unchanged.

### 2026-09-27T13:56:02+02:00 - review: Implementation review iteration 1

Review agent 01a0e2b0-5fee-7451-bd40-d8b2443e6136 reported needs work. Findings: (1) full-suite and Ruff verification not recorded in the workbook; (2) queued brief 0012 still carries test-harness mechanics in its Packaging contact surface. Scope: canonical docs, brief, workbook, and artifacts inspected; queued brief 0012 considered only for the migration required by active brief.

### 2026-09-27T13:57:29+02:00 - verification: Full verification before review iteration 1

uv run --active pytest tests/test_workflow.py -q: 176 passed. uv run --active pytest -q: 346 passed, 54 warnings, 83% coverage after the final Python change. uv run --active ruff check --fix on all edited Python files: passed. uv run --active ruff format on all edited Python files: 7 unchanged. Embedded sync succeeded; active and queued briefs 0012/0016 validate with no warnings; config validation, workbook validation, artifact validation, and git diff --check passed.

### 2026-09-27T13:57:56+02:00 - review-resolution: Implementation review iteration 1 findings resolved

F1 confirmed as a recording gap: focused test (176 passed), full suite (346 passed), Ruff check/fix and format results were already successful; added a verification workbook entry and a pointer under Verification. No production code changed. F2 confirmed: brief 0012 Packaging contained harness internals. Rewrote it for the package installer, reduced frontmatter to packaging, moved mechanics to High-Level Implementation Notes, and added the package compatibility scenario. Changed changes/briefs/0012-clarify-loop-integration-test-harness.md and changes/current/WORKBOOK.md. Verified brief 0012 and 0016 both validate without warnings, workbook validates, and git diff --check passes; existing full-suite result remains applicable because only Markdown changed.

### 2026-09-27T14:04:30+02:00 - review: Implementation review iteration 2

Review agent 01a0e2bb-0319-7cf1-acd4-88588e62634b reported needs work. One P2 finding: new and raw-request clarify can create an invalid brief when the configured list contains only retired tests, despite the active brief requiring no brief to be created. Requested pre-write rejection and subprocess regression coverage. Scope: active/queued briefs, canonical docs, workbook/artifacts, and embedded artifact inspected; recorded full-suite and Ruff evidence accepted.

### 2026-09-27T14:08:52+02:00 - verification: Post-fix verification

Focused retired/config subprocess tests: 75 passed. Full uv run --active pytest -q: 347 passed, 54 warnings. uv run --active ruff check --fix on edited Python files and uv run --active ruff format passed; uv run --active ruff check and uv run --active ruff format --check passed (23 files formatted). Source sync refreshed embedded and global CLI; active brief and queued brief 0012 validation, workbook/artifact validation, and git diff --check passed.

### 2026-09-27T14:08:53+02:00 - review-resolution: Implementation review iteration 2 finding resolved

Confirmed P2: retired-only config was accepted by new and raw-request clarify, and a red embedded-CLI subprocess test observed new writing a brief. Added a shared retired-only predicate and pre-write guard in agent_flow/config.py and agent_flow/brief.py, with user-readable CLI errors in agent_flow/cli.py. Added test_embedded_cli_does_not_create_brief_from_only_retired_surfaces in tests/test_workflow.py; both commands now fail without creating a brief. Verification: focused 75 passed, full suite 347 passed, Ruff check/format passed, embedded sync succeeded, validations clean.

### 2026-09-27T14:14:23+02:00 - review: Implementation review iteration 3

Review agent 01a0e2c4-c0a4-7690-8fea-d7c5705e5151 reported ready with No findings. Scope: active brief 0021, final diff, relevant tests and prompts, queued brief migrations 0012/0016, trial 0020 rewrite, workbook, and all configured canonical docs. Reviewer observed validators and diff check passing and the workbook record of 347 passing tests and Ruff checks.
