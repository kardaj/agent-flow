# Close test gaps and remove redundant test cases

Test-only change on top of `7894b35`; no production code changes. Two parts.

Close gaps found by test-quality and coverage reviews:

- `write_fake_python` evaluates the generated `cli.sh` wrapper's own `sys.version_info >= (M, N)` threshold instead of a per-test pass/fail flag, so the 3.12 floor is exercised. A new test requires `python3.12` to win over an older `python3`. Lowering the floor to `(3, 11)` or dropping `python3.12` from the candidate list each fail a test.
- The provider CLI check verifies each invocation agent-flow builds (interactive owner launch, exec owner launch, review plus structured-review flags) against the help of the subcommand it actually runs, so top-level `codex --add-dir` is checked.
- The source-checkout sync scenarios assert that sync recreated the deleted embedded bundle.
- The explicit-target gate tests in `test_migration_readiness.py` now have the fake Git track the target, so the workspace fingerprint exclusions for `changes/current/` and `.agent-flow/` are exercised. Removing either exclusion fails two tests; before, no test covered them.

Remove redundant and over-parametrized tests. A test or case is removed only when another test asserts everything it catches; any extra assertion moves into the covering test. Parameter axes are dropped only where the production path is identical across values (confirmed in source). Highlights:

- `test_protected_review_options_are_rejected_before_truncation` goes from 110 cases to 44: each protected flag once per provider, argument forms on one long and one short flag, sync preservation once.
- Provider axes are kept only where providers diverge (argument builders, stdin delivery, event parsing, structured-output flags, environment keys).
- About 20 redundant or tautological tests are removed or merged across `test_workflow.py`, `test_reviews.py`, `test_implementation_launch.py`, `test_stealth.py`, `test_migration_readiness.py`, `test_model_defaults.py`, and `test_harness.py`.

Out of scope: medium-confidence merges, prompt-wording trims, package-wide coverage gaps (owner-launch failure messages, activation rollback, untested error codes), and enabling pytest-xdist.

## Local Verification results

- `uv sync --python 3.12`: pass (run by the user; resolved 25 packages, environment already in sync). The steps below ran on that environment.
- `ruff format --check agent_flow tests`: pass.
- `ruff check agent_flow tests`: pass.
- `mypy agent_flow`: pass.
- `pytest tests`: 549 passed, 2 skipped (was 696 passed, 3 skipped; the removed skip was the unsupported hardlink alias case).
- Provider CLI check with `AGENT_FLOW_PROVIDER_CONTRACT=codex,claude`: 2 passed.
- In-process coverage before and after: 64% both; 23 production lines are no longer hit in-process. All of them stay exercised by subprocess tests, which in-process coverage cannot see: the ad hoc objective fall-through (`cli.py:280-292`, `cli.py:1045`, `brief.py:212-220`, `370-389`) by `test_implementation_launch.py::test_implement_keeps_automatic_launch_and_ad_hoc_objective`; `agent status` (`cli.py:438`, `workflow.py:291`, `1285-1296`, `storage.py:346`) by `test_init_embedded_cli_outputs_agent_status_json`; the missing-provider error (`workflow.py:1087`) by `test_reviews.py::test_provider_without_installed_command_blocks_review_and_survives_sync`.
