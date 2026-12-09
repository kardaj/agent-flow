# Simplify workflow prompts for the models that run them

Ad hoc change on top of `e755bfc`, requested after a prompt audit. Reviewers run on `gpt-6-luna` at `xhigh` in a native read-only sandbox (alignment adds an output schema validated by `alignment.py`); owner prompts run on frontier Claude or Codex models. The prompts restated rules several times, rendered guidance for every contact surface regardless of configuration, and restated what the CLI validator, sandbox, and output schema already enforce.

Changes:

- [partials/contact-surface-contract.md.j2](../../../../agent_flow/assets/templates/partials/contact-surface-contract.md.j2) renders per-surface guidance, contract notation, and ownership cross-references only for enabled surfaces; the reviewer voice defers `### api` grammar to `agent validate brief`.
- `clarify`, `review-brief`, `implement` (+ [partials/implementation-workflow.md.j2](../../../../agent_flow/assets/templates/partials/implementation-workflow.md.j2)), `review`, `alignment-review`, and `review-docs` state each rule once; all behavioral rules, commands, gate steps, readiness vocabularies, and output sections are kept.
- `configure` and `init-config` share [partials/setup-reference.md.j2](../../../../agent_flow/assets/templates/partials/setup-reference.md.j2), which also fixes the merged `...instructions.- If validation or sync fails` bullet.
- `_prompt_context` exposes `enabled_surface_ids`.
- `docs/prompt-workflow-philosophy.md` records the enabled-surface rule (brief prompts only; configuration prompts describe selectable surfaces) and the state-each-rule-once rule.
- The embedded `<project-root>/.agent-flow/agent-flow.pyz` is refreshed by sync.

Rendered size for this repository: 8,095 → about 5,100 words.

Tests: prompt-phrase assertions updated to the new wording; new CLI-served tests `test_brief_prompts_render_guidance_only_for_enabled_surfaces`, `test_brief_prompts_omit_cross_references_to_disabled_surfaces`, and `test_configuration_prompts_keep_failure_rule_as_its_own_bullet`.

Not changed: alignment delegation text stays provider-neutral because `docs/contact-surfaces.md` requires both alignment variants to use the same canned prompt.

## Follow-up fixes (after `12712ec`)

- `alignment-review`: incomplete passes may leave unproduced evidence or comparisons empty, and an unavailable reviewer identity is `null`, matching `alignment.py`; the earlier compression wrongly required evidence for every entry and dropped the `null` reviewer rule.
- Implementation review uses an explicit `--target <path>` for review, `gate mark-clean`, and `gate status`; an explicit target is the review contract even when an unrelated current brief exists (`review.md.j2`, `implementation-workflow.md.j2`, `docs/contact-surfaces.md`).
- `docs/prompt-workflow-philosophy.md` softens the state-each-rule-once rule: targeted repetition stays when evaluation shows it helps, and prompt changes must be evaluated on the configured model before claiming equivalent quality. No prompt evaluation harness exists yet, so this change's quality equivalence is unmeasured.
- The Completion Rule's target selection is split into bullets, and the ad hoc artifact holds the original request verbatim plus approved clarifications (wording aligned in `docs/contact-surfaces.md`).

## Local Verification results

- `uv sync --python 3.12`: not required (dependency metadata unchanged); ran earlier in this session, resolved 25 packages.
- `ruff format --check agent_flow tests`: pass.
- `ruff check agent_flow tests`: pass.
- `mypy agent_flow`: pass.
- `pytest tests`: 561 passed, 2 skipped (after the review-4 fix).
- Final run used `uv run --active --no-sync` on the already-synced environment because uv's refresh of the `harness-manifest` Git dependency over SSH failed in the sandbox (`ssh_dispatch_run_fatal`); dependency metadata is unchanged.
- Review-3 finding (inline config string surgery in a test) fixed by adding a `surfaces` parameter to the named `write_minimal_config` helper.
- Review-4 finding (disabled surfaces named inside enabled-surface guidance) fixed in `contact-surface-contract.md.j2`: the `public_api` → `api` clause, the `backend_integration` → `auth` clause, and the ownership bullet's `backend_integration` sentence render only when the referenced surface is enabled; the ownership bullet renders only with `api`; the auth/permissions label lists only enabled ids. Covered by the parametrized CLI-served `test_brief_prompts_omit_cross_references_to_disabled_surfaces` (clarify and review-brief); `test_clarify_and_review_brief_prompts_define_contact_surface_contracts` no longer asserts `backend_integration` for a python-backend config where it is disabled.
