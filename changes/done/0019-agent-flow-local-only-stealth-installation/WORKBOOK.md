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
### 2026-07-31T10:58:18+02:00 - implementation: Implemented clone-local installation lifecycle

Added opt-in init --local, explicit mode/integration configuration, generated AGENTS.override.md composition, Git-resolved owned exclude rules, tracked/index preservation verification, mode-aware sync/status/doctor, and safe local-only uninstall. Preserved shared defaults and left the existing optional Codex skill outside local mode per user direction. Updated embedded CLI and generated configure prompts.

### 2026-07-31T10:58:18+02:00 - verification: Full implementation verification passed

Required Black and Ruff checks passed. Full uv-run pytest quality suite passed with 176 tests, 21 skips, mypy clean, and 82% aggregate coverage. Focused local-mode subprocess coverage includes clean, staged/unstaged/untracked dirty, no-op, linked-worktree, tracked-target, ineffective-ignore, Git-unavailable, malformed-source, build-failure, status/doctor, and uninstall scenarios.

### 2026-07-31T11:02:16+02:00 - review: Implementation review iteration 1: needs work

Review agent 019fb765-7199-7890-8cef-feb4f91f74ff reported one high finding: the implementation intentionally omits local Codex skill handling, while the active brief still described the skill as an optional local asset. Scope notes: ARCHITECTURE.md and docs/behaviors.md were unavailable; docs/testing.md, docs/prompt-workflow-philosophy.md, and docs/contact-surfaces.md were reviewed. Reviewer validations passed for brief, workbook, artifacts, and diff check.

### 2026-07-31T11:02:54+02:00 - review-resolution: Resolved review iteration 1 contract drift

Finding 1 disposition: valid contract drift, not a production-code defect. The user explicitly clarified during implementation that local mode does not need an agent skill. Updated changes/current/CHANGE.md and its source changes/briefs/0019-agent-flow-local-only-stealth-installation.md to remove local skill lifecycle requirements and add a non-goal preserving only the existing shared install codex capability. Production behavior and tests already matched that latest user direction. Brief validation passes.

### 2026-07-31T11:05:07+02:00 - brief-review: Brief review after no-skill clarification: ready

Review agent 019fb769-b091-7590-870f-dc6f420ffe75 reported No findings and readiness ready after the brief was aligned with the user clarification that local mode does not manage a Codex skill.

### 2026-07-31T11:10:11+02:00 - review: Implementation review iteration 2

Review agent: 019fb76b-a617-7ec1-b027-077bfc7ded4a. Readiness: needs work. Finding: missing focused negative-case coverage for local diagnostic states (no verification record, missing prompt, tracked artifact, broken wrapper) and uninstall lifecycle failures (shared mode, tracked removal target, ambiguous ownership, partial missing installation). Scope notes: ARCHITECTURE.md and docs/behaviors.md are configured but absent; docs/testing.md, docs/prompt-workflow-philosophy.md, and docs/contact-surfaces.md were reviewed. Mechanical workflow validations passed; reviewer could not spawn Python tools in its read-only active environment.

### 2026-07-31T11:14:20+02:00 - review-resolution: Resolve implementation review iteration 2

Finding 1 disposition: confirmed test-contract gap. Added focused coverage in tests/test_workflow.py for missing local sync verification, missing prompt, tracked embedded artifact, unusable wrapper, ineffective clone excludes, shared-install uninstall rejection, tracked removal target, malformed/duplicate exclude ownership markers, and partially missing generated outputs while preserving workflow data/template overrides. Production behavior required no change. Verification: focused selection 5 passed; canonical full gate 178 passed, 23 skipped with mypy clean, Black/Ruff plugin checks clean, and 82% coverage. An earlier full invocation using --with . was discarded because the installed wheel shadowed the working tree and only caused the embedded-source-hash self-check to compare different source roots; rerunning against the authoritative working tree passed.

### 2026-07-31T11:21:46+02:00 - review: Implementation review iteration 3

Review agent: 019fb774-2052-7582-88c4-a55504bcb923. Readiness: needs work. Finding: local exclude reconciliation retains prior owned path patterns after configured generated paths move, while uninstall deletes only currently configured outputs; an old generated override or prompt can remain behind and become visible after uninstall removes the owned exclude block. Scope notes: ARCHITECTURE.md and docs/behaviors.md unavailable; other configured docs reviewed. Brief/workbook/artifact validation passed; reviewer active environment could not spawn project Python tools.

### 2026-07-31T11:26:52+02:00 - review-resolution: Resolve implementation review iteration 3

Finding 1 disposition: confirmed lifecycle bug. Updated agent_flow/workflow.py so local sync records path+SHA-256 ownership for generated prompts/override, validates recorded ownership, removes unchanged obsolete generated outputs when configured paths move, replaces rather than accumulates owned exclude patterns, and rejects edited/ambiguous obsolete files. Uninstall now preflights and removes hash-verified recorded outputs, including prior paths, before removing the owned exclude block while retaining fixed workflow data/template preservation. Added focused path-migration cleanup/uninstall and ambiguous-edited-output tests in tests/test_workflow.py and updated verification metadata assertions. Rebuilt .agent-flow/agent-flow.pyz. Verification: 15 focused local-mode tests passed; full canonical gate passed with 182 tests, 21 skips, mypy clean, Black/Ruff clean, and 82% coverage.

### 2026-07-31T11:31:46+02:00 - review: Implementation review iteration 4

Review agent: 019fb77f-9803-7dd1-8c24-6d63ae78308e. Readiness: needs work. Finding: direct edits followed by local sync can bypass config validation because runtime local path checks allow absolute paths resolving inside the worktree and paths containing ..; the brief requires project-relative safe paths. Scope notes: ARCHITECTURE.md and docs/behaviors.md absent; other configured docs reviewed. Brief/workbook/artifacts/doctor/diff validations passed; reviewer environment could not spawn Python tools.

### 2026-07-31T11:34:35+02:00 - review-resolution: Resolve implementation review iteration 4

Finding 1 disposition: confirmed runtime validation gap. Updated agent_flow/workflow.py local preflight to enforce non-empty project-relative paths without .. for configured workflow directories, rendered prompts, instruction source/output, and implementation prompt before resolving them, while retaining the symlink/worktree containment check. Updated tests/test_workflow.py to verify embedded sync rejects both an absolute in-worktree output path and a traversal path. Also preserved prior generated-file ownership records on failed sync and extended the edited-obsolete-output test through a successful retry, preventing failure metadata from losing cleanup ownership. Rebuilt .agent-flow/agent-flow.pyz. Verification: 15 focused local-mode tests passed; full canonical gate passed with 182 tests, 21 skips, mypy clean, Black/Ruff clean, and 82% coverage.

### 2026-07-31T11:39:24+02:00 - review: Implementation review iteration 5

Review agent: 019fb786-a473-75c3-b516-0fd9ec8fe708. Readiness: needs work. Finding: local installation lifecycle coverage does not consistently invoke the public management CLI by subprocess from disposable Git worktrees; key local init and uninstall success/failure/migration cases still use Click CliRunner in-process, contrary to docs/testing.md and the active brief. Scope notes: ARCHITECTURE.md and docs/behaviors.md are configured but absent; other canonical docs and workflow artifacts were reviewed. Mechanical validations passed; pytest could not run in the reviewer read-only sandbox because uv cache initialization was blocked.

### 2026-07-31T11:42:54+02:00 - review-resolution: Resolve implementation review iteration 5

Finding 1 disposition: confirmed test-boundary gap. Added run_management_cli in tests/test_workflow.py and converted all local-mode init plus all uninstall lifecycle success/failure/migration cases to invoke the installed agent-flow console entrypoint as subprocesses from their disposable Git worktrees. In-process calls remain only for focused internal/fake boundaries outside those public lifecycle commands. Independently detected that a prior sync had rebuilt .agent-flow/agent-flow.pyz from a cached wheel; rebuilt it with uv run --active --with-editable . and verified the archived agent_flow/workflow.py SHA-256 exactly matches the working-tree source, including current path and ownership safeguards. Verification: required Black and Ruff passed; 15 focused local-mode tests passed; full canonical suite passed with 181 tests, 22 skips, mypy clean, Black/Ruff plugin checks clean, and 79% coverage.

### 2026-07-31T11:46:51+02:00 - review: Implementation review iteration 6

Review agent: 019fb78e-524a-7330-be51-cc656be201b4. Readiness: needs work. High finding: local status and doctor can crash for unsafe local paths because validation errors are recorded but later path-to-relative conversions still raise; the brief requires status false/null diagnostics and doctor structured errors for invalid path relationships. Missing focused executable diagnostic coverage for that malformed-config case. Scope notes: ARCHITECTURE.md and docs/behaviors.md are configured but absent; available canonical docs and mechanical brief/workbook/artifact validations were reviewed. Reviewer did not run pytest in its read-only sandbox.

### 2026-07-31T11:50:46+02:00 - review-resolution: Resolve implementation review iteration 6

Finding 1 disposition: confirmed diagnostics bug. Updated agent_flow/workflow.py so local status validates the runtime local path contract before traversing configured workflow paths and returns the existing status shape with unavailable checks represented as false/empty/required values. Hardened agents-override status against paths outside the worktree. Local doctor now returns a structured local_config_invalid error immediately after safe embedded-CLI and sync-record checks instead of continuing through unsafe path conversions. Added embedded-CLI subprocess coverage in tests/test_workflow.py for escaping agents_md_path and workflow.current_dir configurations. Rebuilt .agent-flow/agent-flow.pyz from the editable working tree and verified bundled workflow.py byte-matches source. Verification: Black/Ruff clean; 17 focused local tests passed; full canonical gate passed with 184 tests, 21 skips, mypy clean, Black/Ruff clean, and 78% coverage.

### 2026-07-31T11:55:58+02:00 - review: Implementation review iteration 7: ready

Review agent: 019fb795-7e12-7813-998a-58dcd410e586. Readiness: ready. No findings. Scope notes: reviewed the active brief, workbook, complete current diff, modified source/tests/prompts, matching untracked source brief, available canonical docs, and embedded zipapp/source hash alignment. ARCHITECTURE.md and docs/behaviors.md are configured but absent. Mechanical brief/workbook/artifact/status/doctor/diff checks passed; reviewer could not spawn pytest in its read-only environment, while the owner full gate records 184 passed and 21 skipped.
