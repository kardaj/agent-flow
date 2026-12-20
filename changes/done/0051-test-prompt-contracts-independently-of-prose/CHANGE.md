---
id: 0051-test-prompt-contracts-independently-of-prose
sequence: 51
slug: test-prompt-contracts-independently-of-prose
status: done
created_at: 2026-12-18T22:16:16+01:00
started_at: 2026-12-19T08:35:04+01:00
finished_at: 2026-12-19T23:07:42+01:00
branch: testing-prompts
project_flavor: python-lib
contact_surfaces:
  - public_api
---
# Change Brief

## Request

Make the repository's deterministic prompt tests resilient to editorial changes while preserving their ability to detect broken workflow contracts.

## Desired Behavior

Maintainers can rewrite instructional prose without changing tests when composition, data bindings and functional contracts stay intact. A failure identifies which instruction block, input, executable example or delivered payload changed. Apply this across the suite, including workflow, workspace, reviewer, bundled standard, packaging and provider tests.

Check which blocks reach each recipient, their required multiplicity and any meaningful ordering. Check configuration and scope decisions independently from how the selected values appear in the prompt. Reserve literal expectations for externally meaningful details such as invocation syntax, identifiers, paths, required protocol tokens and machine-readable structures. Parse structured data when whitespace or key order is immaterial.

## Critical Contact Surfaces

### public_api

Maintainers running `agent-flow agent review implementation --target <path>` in this repository can receive a test-quality finding when a new or edited test depends on incidental prompt wording. The configured Review Checklist directs reviewers to explain the brittle dependency and identify the behavior worth checking. A literal protecting a functional contract remains appropriate. The existing review verdict and failure handling apply. Command syntax, packaged prompts and other projects' checklists stay unchanged.

## Context

The integration guidance checks in `tests/test_workflow.py` repeat sentences from one shared partial across modes and storage choices. In `tests/test_reviews.py`, `assert_documentation_rubric` duplicates eleven passages while a provider check recognizes a prompt by its opening words. Neither approach reliably catches a truncated delivery. The architecture tests also mix flavor selection with quotations from individual checklist items.

`docs/testing.md` requires independent expectations and installed CLI coverage in both storage modes. `agent_flow/templates.py` loads package resources through Jinja, whose default undefined handling can silently omit a missing value.

## Edge Cases

- Nested includes can repeat a block even when the loader reads it once. A disabled branch must contribute no block even if another branch uses the same resource.
- A deliberately absent optional value has a defined omission or fallback. A missing required binding must fail strict rendering with a diagnostic identifying the missing input.
- A launch may add a target, role or workspace context. Compare equivalent invocations and account explicitly for required additions. Preserve significant whitespace and detect extra or missing content.

## Behavioral Test Scenarios

- Render clarify, brief review, implementation and review with the shared boundary guidance replaced by a unique test marker. Each receives it once, including through nested inclusion. Rewording its body leaves the expectations unchanged. Removing or duplicating the include breaks the check.
- Select each architecture flavor. Observe the shared core once and only the selected overlay. A swapped overlay fails even if the two overlays have similar wording.
- Configure a distinctive checklist path with and without a section, then disable it. Verify the independently expected selections and their rendered presence or absence. For component and workspace scopes, distinguish selected, shared and unrelated inputs and detect leakage to the wrong recipient.
- Exercise real template bodies under strict rendering with representative enabled and disabled branches. Valid optional omissions succeed. Withhold a required value in a controlled case and observe the failure.
- Capture the alignment provider's input in a disposable project and compare the complete prompt with the corresponding installed CLI output for the same inputs, allowing only known transport framing. A matching first sentence cannot hide truncation. For augmented launches verify the common content and the launch-specific data separately.
- Serve real packaged prompts in embedded and stealth projects. Retain checks for valid command examples, missing assets, project state and storage-specific paths even when composition cases are shared.

## Non-Goals

The guidance change is confined to this repository's testing standard and configured checklist. Preserve packaged instructions, runtime undefined-variable policy, CLI mechanics and provider invocation. No custom lint rule, live model calls or agent effectiveness evaluation.

## Open Questions

None.

## Accepted Assumptions / Risks

Human review remains responsible for the meaning of prose. Structural tests can detect an omitted block but cannot establish whether its advice is sound or an agent follows it. Reviewers judge whether a remaining literal protects a functional contract.

## High-Level Implementation Notes

- Use a narrow rendering seam for test-only sentinel substitution of selected partials. Keep real branching, nesting, filters and context construction. Observe rendered markers, not loader requests. Use separate strict renders of unmodified resources so substitutions cannot mask binding errors. Follow the injection and fake conventions in `docs/testing.md`.
- Extract cohesive reusable instructions where useful. Leave standalone editorial prose free of wording assertions without inventing a partial per sentence. Preserve production output, including whitespace, and compare affected real renders before and after refactoring with identical inputs during implementation. Avoid permanent prose snapshots.
- Write expected selections independently. Comparing two outputs establishes delivery fidelity only. Reuse existing provider stubs and disposable project drivers. Consolidate redundant combinations while retaining each distinct branch and installed CLI coverage.

## Acceptance Criteria

- Audit the entire suite, including shared assertions and provider stubs. Record migrated groups and reasons for remaining contractual literals in the implementation workbook. Editing instructional paragraphs alone requires no test edits.
- Demonstrate with temporary edits or controlled inputs that representative rewording passes and missing, duplicated or misrouted blocks, missing bindings and truncated delivery are detected. Record evidence without retaining broken fixtures.
- Production renders remain unchanged by the migration. Real packaged CLI checks in both storage modes and the repository verification sequence pass without live agents.
- Update `docs/testing.md` and its Review Checklist with the distinction between composition, independent data expectations, delivery fidelity and editorial judgment. Verify by inspection that the configured section flags a quoted instructional sentence used to infer inclusion and permits an exact command syntax check. Retain the installed CLI check for the checklist reference.

## Review Checklist

- Trace one nested block and one scoped value from selection through rendering to the receiving provider. Check that shared implementation mistakes cannot supply their own expected values.
- Inspect remaining text matches, snapshots and fake routing rules for accidental dependence on prose. Confirm strict checks exercise real bodies and default runtime behavior is preserved.
