# Prompt audit follow-up

The user authorized fixing all three findings from the prompt simplification review: restore the incomplete-review evidence exception, qualify the repetition policy, and resolve the implementation/reviewer objective mismatch. Preserve the preceding prompt simplification and existing model assignments.

## Required behavior

- Alignment reviewers can honestly report an incomplete pass with empty evidence/comparisons and an unavailable reviewer identity. Completed passes still require evidence; incomplete passes cannot report aligned.
- Prompt policy prefers stating rules once while allowing targeted repetition supported by evaluation. It does not claim repetition universally harms compliance or that equivalent quality has been empirically established.
- An explicit implementation review target is authoritative even when an unrelated current brief exists. The owner carries the same resolved objective into review and gate freshness through the existing --target mechanism, saving ad hoc objectives as separate Markdown artifacts in the resolved workflow workspace. No new CLI interface or automatic brief activation is needed. Fallback review without a target still uses the active brief, or infers an objective when no brief exists.
- Preserve managed brief contents and lifecycle state. Keep documentation consistent with the prompt contract and refresh the embedded bundle.

## Regression evidence

Before the fix, five focused cases failed: the incomplete-evidence prompt contract and explicit-target precedence with Codex/Claude through both review entry points. Provider stubs reproduced the real CLI invocation and report-validation paths; failures were the expected missing prompt instructions, not model behavioral evaluations. After the fixes, these cases plus owner gate-command and canonical-inventory checks passed (7 passed).

## Local verification

- Dependency sync: not required under the AGENTS.md exception; no dependency metadata changed.
- Ruff format check: passed, 39 files already formatted (`prompt-audit-format.log`).
- Ruff lint: passed (`prompt-audit-lint.log`).
- Mypy: passed, no issues in 27 source files (`prompt-audit-types.log`).
- Full test suite: passed, 557 passed, 2 skipped, 33 warnings in 399.23 seconds (`prompt-audit-tests.log`); the two opt-in real-provider CLI checks were skipped. Verification sequence exit status: 0 (`prompt-audit-checks.exit`).
- Embedded bundle refresh: passed through `uv run --active agent-flow agent sync`; the global tool was also refreshed. The embedded rendered prompts show explicit review-target precedence and the incomplete-evidence exception.
- Independent implementation review: transcript at `prompt-audit-review.log`; the result is recorded separately in the workbook and gate record.
