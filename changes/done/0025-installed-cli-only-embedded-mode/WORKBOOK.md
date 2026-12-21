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
### 2026-09-30T09:47:01+02:00 - review-resolution: Alignment review delegation policy

<!-- agent-flow:structured-entry -->



#### Dispositions

Implementation review 2 (01a0f140-bc73-7392-af41-62ceaa6fa911) reported a valid conflict between the blanket reviewer delegation prohibition in docs/prompt-workflow-philosophy.md and the new standalone alignment-review behavior. The user's current objective explicitly authorizes Luna high sub-agents for alignment and test checklist work. That instruction settles the policy decision; quality-gate reviewers retain their existing delegation prohibition.

#### Changes

Updated docs/prompt-workflow-philosophy.md to distinguish brief and implementation quality-gate reviewers from standalone alignment reviewers, which may delegate read-only repository or checklist areas and must verify findings and reconcile coverage. No implementation changes were necessary for this finding.

#### Verification

420 tests passed and one impossible missing-file hard-link case was skipped across the complete test suite. Ruff lint and format checks passed. A live disposable-project smoke run used a Luna high parent and two delegated checklist reviewers and concluded aligned. Config validation and embedded/global CLI refresh succeeded. Mypy reports only the same two pre-existing type errors at workflow.py:632-633, reproduced against the original workflow.py and cli.py with shadow files. Implementation review 3 (01a0f145-098b-7441-8a21-633051195acc) reviewed the corrected policy and final workspace and returned ready with no findings or test gaps.

### 2026-09-30T10:59:36+02:00 - implementation: Dedicated canonical documentation coherence review

<!-- agent-flow:structured-entry -->



#### What Changed

Both alignment entrypoints now require one Luna high documentation coherence sub-agent, with a separate canned `agent prompt review-docs` contract and local template override support. The documentation pass compares the complete canonical inventory within and across documents, without using implementation or tests as authorities. Conflicts and material ambiguity feed the parent Findings; Coverage identifies the independent reviewer, comparisons, conclusion, and limitations. Missing or unfinished independent coverage prevents an aligned conclusion.

#### Canonical And Brief Alignment

No active Change Brief exists. The current user objective explicitly requests a sub-agent devoted to coherence among canonical docs. Updated the canonical contact-surface and prompt-workflow documents to describe that responsibility and distinguish required documentation delegation from optional repository and checklist delegation. Quality-gate reviewers retain their existing delegation prohibition.

#### Tests And Verification

The documentation prompt's complete inventory, isolated scope, conflict evidence, and statuses are exercised through the embedded CLI in disposable projects. A second CLI scenario verifies local template overrides survive sync and remain available to alignment delegation. Existing alignment entrypoint scenarios verify the mandatory documentation child and independent coverage requirement. The full suite passed with 422 tests and one skipped impossible missing-file hard-link case. Ruff lint and format checks passed. Config validation and embedded/global CLI refresh passed. Mypy reports only the same two pre-existing assignment errors, now at workflow.py:641-642 after prompt-name formatting; their baseline provenance was verified in the earlier review-resolution entry.

A live disposable-project review with deliberately contradictory UTF-8 and UTF-16 canonical rules completed successfully. The parent reported an independent `/root/docs_coherence` reviewer, cited both document locations and their shared applicability condition, and concluded needs work. The native session was 01a0f187-d087-7f63-8f85-9cec43d540fc; the transcript is documentation-coherence-smoke.log. This verifies model execution in addition to the fake-provider CLI contract tests.

#### Surprises And Struggles

The live run initially logged a native Codex sub-agent startup error, then recovered and returned an independent documentation review. Its temporary project had no Git metadata, so the parent disclosed that filesystem inventory replaced Git discovery. Neither condition required a production change.

#### Workflow Learnings

Require overlapping applicability and two citations before calling document differences a contradiction. Rules with different actors, scopes, or explicit exceptions should be recorded as legitimate differences rather than findings. Documentation coverage cannot be silently replaced by parent self-review.

#### Follow-Ups

The configured independent implementation review (01a0f188-3c77-7af2-925d-67905dbba117) returned ready with no findings or test gaps after inspecting the final workspace, both prompt templates, all canonical docs, and the embedded rendered prompts. Workbook and artifact validators passed. The implementation-review gate was marked clean for agent-flow.config and verified fresh. No new product follow-up is required.

### 2026-09-30T11:40:41+02:00 - implementation: Separate structured agent output from human alignment reports

<!-- agent-flow:structured-entry -->



#### What Changed

Alignment review now requests a provider-enforced structured final response, extracts only the final result from native events, and validates its versioned report shape, document inventory, checklist selection, and completion claims. Human entrypoints render a concise report; agent entrypoints emit exactly one JSON result or JSON error. Provider exploration remains hidden unless --verbose streams it to stderr or -o saves the complete transcript. Brief and implementation reviews retain their existing streaming behavior.

#### Canonical And Brief Alignment

No active brief exists. The user explicitly requested JSON for agent-flow agent alignment-review and human output for agent-flow alignment-review, and reported a terminal filled with repository exploration text. The previous live transcript confirmed that the provider prompt, command results, file contents, and duplicated final result were all forwarded to stdout. Updated the canned alignment prompt and canonical provider/output documentation to reflect a shared structured result and audience-specific rendering. Mandatory documentation coherence delegation and optional checklist delegation remain part of the review.

#### Tests And Verification

Disposable embedded-CLI scenarios cover both providers and all aliases, pure JSON stdout, concise human findings and coverage, verbose transcript isolation on stderr, complete optional transcripts, provider exit propagation, invalid/missing results, schema and inventory mismatches, contradictory aligned claims, native failure events, and transcript-write failure with provider draining. The original transcript-forwarding implementation would fail the new terminal-noise and JSON parsing assertions; the native alignment-review-with-docs.log artifact also reproduces the reported wall of text. Focused output checks passed (54 tests plus one skipped case before the additional drain/failure scenarios). The final full suite passed with 446 tests and one skipped impossible missing-file hard-link case. Ruff checks and diff whitespace validation pass; mypy continues to report only the same two pre-existing workflow.py assignment errors. Config validation and embedded/global sync passed.

Two live read-only Luna high reviews of a disposable project with contradictory canonical rules succeeded. The agent command returned a single valid JSON report (104 formatted lines, session 01a0f1b0-0695-7a70-a5a0-807514da5d34); the human command returned a 17-line report. Both emitted just two wrapper startup lines on stderr, with all provider exploration confined to explicitly selected transcript files. Results are saved as alignment-json-output-smoke.json and alignment-human-output-smoke.txt; complete provider transcripts are saved alongside them. Independent documentation reviewers detected the deliberate contradiction in both runs.

#### Surprises And Struggles

Native --json emits an event stream, not the application's final JSON result. Tool output and progress messages must not be mistaken for the report. Codex's final agent message is accepted only when its turn completes; Claude's final successful structured_output is extracted from its result event. Missing or invalid provider results never fall back to exposing raw exploration output.

#### Workflow Learnings

Use a shared structured contract for both audiences and render human text locally. Keep provider transport behind its dedicated adapter and test real parsing and validation decisions against small deterministic fake provider streams. Preserve detailed evidence in JSON and raw debugging transcripts without flooding the default terminal.

#### Follow-Ups

Await complete verification and the configured independent implementation review before marking its gate clean.

### 2026-09-30T11:52:07+02:00 - review-resolution: Reject contradictory complete blocked reports

<!-- agent-flow:structured-entry -->



#### Dispositions

Implementation review 01a0f1b1-9361-7573-9264-8a33e92feeed reported one valid medium-severity finding: validation accepted a blocked report whose fields claim complete verification with no findings. The user objective is a reliable structured agent result, and the prompt explicitly reserves blocked for incomplete verification. Re-read that objective and canonical output/status documentation before resolving the finding.

#### Changes

Added a subprocess regression for both provider streams that presents complete document coverage, coherent independent documentation review, no findings, and no limitations with status blocked. Both cases failed before the fix because the CLI returned success. Reused the existing coverage-completeness calculation for both status checks: aligned requires complete coverage and no findings; blocked now requires incomplete verification.

#### Verification

The two pre-fix regressions failed as expected. After the scoped fix, all 232 review-module tests passed with one skipped impossible missing-file hard-link case, including valid aligned, incomplete blocked, and contradictory complete blocked reports for both providers. Ruff lint and formatting pass, and embedded/global sync succeeded. The earlier full suite passed 446 tests with one skipped case, and both native JSON/human smoke runs completed successfully; the fix does not alter their needs-work results or provider transport. A fresh configured independent implementation review is required before recording a clean gate.

### 2026-09-30T12:04:11+02:00 - review-resolution: Verify document availability and keep failure diagnostics opt-in

<!-- agent-flow:structured-entry -->



#### Dispositions

Implementation review 01a0f1bc-e522-71c1-8438-e6eafaacbc44 reported two valid findings under the current JSON/human-output objective: an aligned claim could pass despite an actually missing configured canonical file, and a nonzero provider exit copied raw stderr into the default error output. Re-read the objective and canonical output contract, then reproduced both using the installed CLI and controlled provider streams. Eight regression scenarios failed before fixes (two missing-document cases and six default/JSON diagnostic-isolation cases); the two verbose human cases already behaved correctly.

#### Changes

Added a filesystem availability guard for aligned reports over the configured canonical inventory, so schema-correct claims cannot bypass a missing document. Removed diagnostic capture and copying from the structured-result adapter's generic failure error; stderr is still drained and remains available through explicitly requested verbose streaming or complete transcript files. The error retains the provider exit status. Added provider/entrypoint/verbose regressions and corrected the former human failure assertion that expected diagnostics by default.

#### Verification

Both defects reproduced before production edits. After the scoped fixes, all 242 review-module tests passed with one skipped impossible missing-file hard-link case. This includes both providers, both output audiences, opt-in verbose diagnostics, retained transcript diagnostics, missing documents, and exit-status propagation. Ruff lint and format pass, and embedded/global sync succeeded; successful native JSON/human smoke behavior remains unchanged. A fresh configured implementation review is required before marking its gate clean.

### 2026-09-30T12:29:01+02:00 - review-resolution: Require evidence for completed documentation and checklist coverage

<!-- agent-flow:structured-entry -->

Implementation review 01a0f1c9-4be1-7091-847f-e4bf95805858 returned needs work with two valid medium findings: empty documentation comparisons and checklist areas with no accounted items could pass as aligned. Re-read the user objective and canonical output contract; reproduced both through embedded CLI subprocesses with Codex and Claude streams. Also covered whitespace-only comparisons and blank per-document evidence under the same completion rule. All eight regression cases failed before the production fix. Validation now requires nonempty comparisons, evidence for reviewed documents, and checklist area evidence plus checked or explained not-applicable items. Updated the canned prompt to require explicit inventory and not-applicability when no tests or applicable checklist items exist. Added four positive subprocess cases for completed checks and explained not-applicability across both providers. Ruff checks and formatting pass; all 254 review-module tests pass with one skipped impossible missing-file hard-link case. The earlier full suite and native human/JSON smoke runs remain applicable. A fresh configured independent implementation review is required before marking its gate clean.

#### Dispositions

#### Changes

#### Verification


### 2026-09-30T12:35:16+02:00 - review: Alignment output implementation review ready

<!-- agent-flow:structured-entry -->

Configured independent read-only implementation review iteration 4, session 01a0f1dc-a31a-7a13-aacb-9ea921636854, returned ready with No findings and No test gaps. The reviewer checked the final output contract, provider-specific structured modes, evidence validation, tests, documentation, and artifact validation. No active Change Brief exists; queued briefs were not treated as the contract. All prior valid findings are resolved with reproduced failures and scoped regressions. Final verification includes 254 passing review-module tests and one skipped impossible missing-file hard-link case, Ruff and formatting, config validation, embedded/global sync, the earlier 446-test full suite, and native Luna high JSON/human smoke runs. Two pre-existing workflow.py mypy assignment errors remain unchanged. Review transcript: changes/current/alignment-output-implementation-review-4.log.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T16:29:49+02:00 - implementation: Canonize pipeline implementation in progress

<!-- agent-flow:structured-entry -->

Target contract: changes/briefs/0024-canonize-repository-docs.md (validated). No current managed change is active; implementation is explicitly brief-targeted and preserves Git state. Added bounded inventory, partitioning, worker stages, schemas, templates, configuration, fingerprints, document ownership and CLI surfaces. Initial subprocess scenarios: 27 passed. Extended fan-in, concurrency, regeneration and negative-case verification is ongoing; the independent gate has not yet run.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-01T17:07:08+02:00 - implementation: Canonize contract and verification evidence

<!-- agent-flow:structured-entry -->

#### What Changed

Implemented the canonize coordinator, agent commands, deterministic Git inventory and partitioning, bounded worker/fan-in stages, published schemas and document templates, tier configuration, selective fingerprints, retry/escalation handling, document protection, coverage gaps, and descriptive usage documentation. Worker schema files stay inside the output workspace. Existing commands retain their behavior; the configuration help expectation now includes both new tier tables.

#### Canonical And Brief Alignment

Target objective is the explicitly supplied changes/briefs/0024-canonize-repository-docs.md, validated before edits. No current managed change exists; Git state remains read-only. Reviewed docs/testing.md, docs/prompt-workflow-philosophy.md, and docs/contact-surfaces.md. Tests substitute only the Git/provider boundaries and exercise the CLI in disposable projects through subprocesses. The standalone coordinator uses its own strong-tier provider selection and does not install workflow/configuration into the target repository.

#### Tests And Verification

uv run --active pytest tests --no-cov -q -n 4: 522 passed, 1 skipped. uv run --active mypy agent_flow: passed. Ruff lint and format checks: passed. Config validation: passed. Source sync refreshed the embedded CLI and global uv tool install. Independent implementation review iteration 1 is running with configured Codex gpt-6-luna, xhigh, read-only, id 01a0f7f9-7baa-7b40-8257-aff499c26c4b; no clean gate is claimed yet.

Behavioral Test Scenario accounting (numbered in brief order; every entry is covered directly unless it explicitly says same code path):

- S01 Coordinator launch, strong tier and external output: test_coordinator_completion_and_interrupted_resume; test_full_external_pipeline_and_resume.
- S02 Default Codex tier with Claude adapter default or no config: test_coordinator_completion_and_interrupted_resume; test_no_configuration_file_uses_default_coordinator_without_creating_config.
- S03 Done and interrupted coordinator exit/resume: test_coordinator_completion_and_interrupted_resume.
- S04 Non-Git guard: test_launch_and_resume_guards[unavailable].
- S05 Existing documents and resume: test_launch_and_resume_guards[existing]; test_coordinator_completion_and_interrupted_resume.
- S06 Foreign workspace: test_launch_and_resume_guards[foreign].
- S07 Commit pinning: test_launch_and_resume_guards[commit].
- S08 Tracked dirty-file guard and recovery: test_launch_and_resume_guards[dirty].
- S09 Deterministic inventory: test_inventory_partition_determinism_and_exclusions.
- S10 Tracked ignored files, untracked files, control files: test_inventory_partition_determinism_and_exclusions.
- S11 Directory splitting, sibling packing and lock exclusions: same packing code executed by test_concurrency_and_resume_only_unaccepted_items, test_plan_fanin_uses_rollups_and_summaries and test_inventory_partition_determinism_and_exclusions.
- S12 Oversized ranges, valid plan, altered plan rejection: test_partition_ranges_unreadable_lines_and_exact_budget; test_plan_cannot_alter_ranges_or_merge_over_budget.
- S13 Plan fan-in and cross-group rejection: test_plan_fanin_uses_rollups_and_summaries; test_invalid_plans_retry_and_never_assemble[cross_group].
- S14 Unreadable lines and coverage: test_partition_ranges_unreadable_lines_and_exact_budget.
- S15 Optional-document justification rejection: test_invalid_plans_retry_and_never_assemble[no_justification,foreign_justification] exercises the shared optional-selection validator; valid DESIGN selection is exercised by the deselection scenarios.
- S16 Failed distill coverage and completion: test_invalid_findings_escalate_and_preserve_coverage.
- S17 Failed scout proceeds to planning without summary: test_failed_scout_and_question_findings.
- S18 Plan coverage, duplicate assignments, byte limit, required documents: test_invalid_plans_retry_and_never_assemble; test_plan_cannot_alter_ranges_or_merge_over_budget.
- S19 25 areas, concurrency 10, read-only workers: test_concurrency_and_resume_only_unaccepted_items; test_full_external_pipeline_and_resume.
- S20 Invalid citations, range and symbol: test_invalid_findings_escalate_and_preserve_coverage.
- S21 Nonzero and non-JSON worker results: test_scout_exit_and_malformed_workers_escalate.
- S22 Missing executable preserves accepted work and launches nothing: test_missing_worker_executable_and_invalid_template_launch_nothing.
- S23 Resume 10 accepted areas out of 25: test_concurrency_and_resume_only_unaccepted_items.
- S24 Question findings bypass draft and defer to questions: test_failed_scout_and_question_findings.
- S25 Fixed vendor/generated/lock exclusions and counts: test_inventory_partition_determinism_and_exclusions.
- S26 Rejected verification becomes escalation: test_adapter_args_do_not_stale_work_and_unsupported_findings_are_escalated.
- S27 Stage ordering guard: test_unowned_document_and_stage_order.
- S28 Small synthesis from drafts and escalations: test_full_external_pipeline_and_resume; test_failed_scout_and_question_findings.
- S29 Large synthesis and outline-only combine: test_synthesis_fanin_assembles_leaf_sections_and_combine_text.
- S30 Draft fan-in: test_verify_chunks_and_draft_fanin_are_bounded.
- S31 Multiple combine levels and deterministic grouping: test_multiple_combine_levels_are_deterministic_and_unchanged_summary_stops_cascade.
- S32 Finish from bounded outlines, groups and summaries: test_finish_groups_receive_outlines_only.
- S33 External complete pipeline with DOMAIN, no DESIGN and resume: test_full_external_pipeline_and_resume.
- S34 Selective BEHAVIORS writing regeneration: test_selective_writing_regeneration_and_identical_output.
- S35 Selective BEHAVIORS definition regeneration: test_definition_change_only_affects_routed_areas.
- S36 Cheap-tier model fingerprint, dirty control-file exemption: test_definition_and_tier_fingerprints.
- S37 Adapter arguments do not stale items: test_adapter_args_do_not_stale_work_and_unsupported_findings_are_escalated.
- S38 Schema fingerprint staleness: same fingerprint comparator exercised by test_definition_and_tier_fingerprints and regeneration tests; an earlier in-flight subprocess test returned schema_changed for both distill items when the package schema changed, and the stable full-suite rerun passed.
- S39 Byte-identical output stops downstream cascade: test_selective_writing_regeneration_and_identical_output.
- S40 Unowned document protection: test_unowned_document_and_stage_order.
- S41 Plan exclusion reason and coverage: test_plan_exclusions_and_failed_verification_are_visible_coverage_gaps; reason validation shares the executed invalid-plan retry path.
- S42 Deterministic verify chunks and exactly-once findings: test_verify_chunks_cover_each_finding_once.
- S43 Published string caps and retries: test_invalid_findings_escalate_and_preserve_coverage[long,long_summary].
- S44 Budget equality and overflow: test_partition_ranges_unreadable_lines_and_exact_budget; bounded group paths in plan/draft/synthesis/finish fan-in tests.
- S45 Stale confirmation while processing pending items: test_pending_items_run_while_stale_items_wait_for_agreement; test_selective_writing_regeneration_and_identical_output.
- S46 Partial stale-draft regeneration resumes remaining work: same accepted-item filter exercised by test_stale_draft_interruption_resumes_remaining_items: two of six accepted, remaining four resumed (the fixture includes its module area).
- S47 Unchanged group summary preserves combine freshness: test_multiple_combine_levels_are_deterministic_and_unchanged_summary_stops_cascade.
- S48 Exact item prompt and recorded fingerprint: test_definition_and_tier_fingerprints.
- S49 Edited BEHAVIORS protected; deletion recreates: test_document_edits_protected_then_deletion_recreates[BEHAVIORS].
- S50 Edited QUESTIONS protected; deletion recreates: test_document_edits_protected_then_deletion_recreates[QUESTIONS].
- S51 Deselected DESIGN protection and removal confirmation: test_deselected_optional_document_requires_confirmation_and_protection.
- S52 Published stage schemas: test_schemas_and_prompts_available; worker responses validate against those schema objects in all pipeline tests.
- S53 Rendered canonize prompt modes and tools: test_schemas_and_prompts_available; existing test_asset_prompts_use_embedded_cli_for_project_workflow_commands.

#### Surprises And Struggles

The first whole-suite run exposed two expected interface inventory changes; prompt rendering was adapted to the shared cli template variable and the help-table expectation was extended. One concurrent large-input test observed a schema edit between subprocess calls; the subsequent stable full-suite run passed. The initial sync global-tool refresh failed, then an authorized retry completed successfully.

#### Workflow Learnings

Accepted output must remain stored after a failed stale regeneration, while current pipeline inputs use the escalation rather than silently reusing old findings. Document publication is resumable even when accepted worker output has not yet been assigned an owned document hash.

#### Follow-Ups

No unfinished brief scope is deferred. Provider document quality remains the brief's accepted risk; configure and alignment-review remain separate maintainer workflows.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-01T17:16:00+02:00 - review: Canonize implementation review iteration 1

<!-- agent-flow:structured-entry -->

Reviewer 01a0f7f9-7baa-7b40-8257-aff499c26c4b, configured Codex gpt-6-luna / xhigh / read-only. Readiness: needs work. Finding R1: embedded canonize coordinator hardcodes global agent-flow, which may be absent when invoked via .agent-flow/cli.sh. Blocking test gap: exercise the actual embedded wrapper with global agent-flow unavailable. Scope: no current managed brief; reviewer inferred the objective from the workspace and read all configured canonical docs. Full-suite evidence remains 522 passed, 1 skipped. No gate marked clean.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T17:30:51+02:00 - review-resolution: 0024 review iteration 1 resolution

<!-- agent-flow:structured-entry -->

Gate iteration 1; reviewer 01a0f7f9-7baa-7b40-8257-aff499c26c4b. Re-read the target brief and canonical prompt/testing policy before resolution.

R1 (valid): the embedded coordinator named a global executable that need not exist. Reproduced with the installed .agent-flow/cli.sh wrapper and a PATH containing no global agent-flow: the coordinator failed with FileNotFoundError. Pass the invoked wrapper command into canonize prompt rendering, use the existing cli template variable across prompts, and share the common worker safety footer. Files: agent_flow/cli.py, agent_flow/canonize.py, package canonize prompts/partial, tests/test_canonize.py, tests/canonize_fakes.py.

Owner-discovered plan validation defects (separate from R1): reproduced a bounded combine dropping every document route for an area, which raised only during assembly without a JSON stage summary; reproduced an unselected optional justification referencing a nonexistent area, subsequently accepted by a combine selection. Validate all optional references at each worker response and validate descendant routing before accepting combine output; next also detects a missing assembled plan. Both failed before the fix and now return failed JSON summaries while keeping next at plan.

Verification: 3 focused subprocess regressions passed (embedded launch and both plan cases); required Ruff fix/format passed for touched Python files. Full required checks and the next independent review remain in progress.

#### Dispositions

#### Changes

#### Verification


### 2026-10-01T17:38:20+02:00 - implementation: 0024 final verification after review fixes

<!-- agent-flow:structured-entry -->

Final post-resolution verification: uv run --active pytest tests -q -n 4 completed with 525 passed, 1 skipped, and 54 warnings. Ruff lint and formatting checks passed for agent_flow and tests; mypy passed all 25 source files. Target brief, config, workbook, and artifact validators passed. Source sync refreshed the embedded artifact and global tool; the embedded distill prompt renders the wrapper commands and shared read-only worker guidance.

All 53 Behavioral Test Scenarios remain accounted for in the earlier implementation entry, through direct or executed same-code-path coverage. Additional directly executed regressions cover actual embedded coordination without a global CLI and both malformed bounded plan cases. No brief scope is deferred. The accepted risk remains provider synthesis quality; no live generation was substituted for deterministic fake-provider tests.

Configured independent review iteration 2 is in progress, reviewer 01a0f819-1ea9-7f00-83f8-03ac4e593300. Completion awaits its result and a fresh clean implementation gate.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-01T17:51:42+02:00 - review: 0024 implementation review iteration 2

<!-- agent-flow:structured-entry -->

Gate iteration 2; configured independent read-only reviewer 01a0f819-1ea9-7f00-83f8-03ac4e593300, Codex gpt-6-luna / xhigh. Readiness: needs work. Medium R2: an optional document may be selected with an existing justification area that is not routed to that document; synthesis then receives no findings for it. Blocking test gap: reproduce a valid justification ID whose area's document routes omit the optional document. Reviewer read all canonical docs, rendered all canonize modes, and validated brief/workbook/artifacts; did not rerun the full suite. Scope: current metadata is null; inferred objective from final workspace/docs rather than treating the queued brief as active. No clean gate recorded.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T17:54:49+02:00 - review-resolution: 0024 review iteration 2 resolution

<!-- agent-flow:structured-entry -->

Gate iteration 2, R2: valid and in scope. Re-read the target objective and plan contract: optional documents describe supported repository behavior, and distill reads only documents routed for an area. An existing justification without that route could produce a selected document with no evidence path.

Pre-fix reproduction: all four subprocess cases failed because plan unexpectedly exited 0 and published plan.json: DESIGN and DOMAIN, each for a single worker and bounded fan-in where only the combine selected the optional document. Justification IDs existed but every area routed only to required documents.

Resolution: require each selected optional document's justification IDs to belong to areas routed to that document. Leaf validation uses its response routes; combine validation derives routes from accepted descendant leaves without handing broad source data to workers. Named errors enter the existing retry/failure JSON path. Updated the fingerprint-only test fixture to select only its three routed documents. Changed files: agent_flow/canonize.py and tests/test_canonize.py.

Verification: 8 focused subprocess cases passed, including all four reproductions, prior malformed combine plans, fingerprint changes, and the successful external pipeline. Required Ruff fix/format, whole-project lint/format checks, and mypy passed. Full suite and review iteration 3 follow.

#### Dispositions

#### Changes

#### Verification


### 2026-10-01T18:02:20+02:00 - implementation: 0024 final verification after optional routing fix

<!-- agent-flow:structured-entry -->

Post-R2 verification completed on the final filesystem state: uv run --active pytest tests -q -n 4: 529 passed, 1 skipped, 54 warnings. Whole-project Ruff lint and format checks and mypy (25 source files) passed. The four new optional-routing regressions failed before the fix and pass now; both selected optional documents are covered at leaf and combine boundaries. The earlier 53-scenario mapping remains applicable, with this additional direct coverage.

The embedded workflow and global tool were refreshed through source sync after the fix. Independent review iteration 3 is running as 01a0f82d-0d95-7551-83f8-544b4eb390e5. No non-workbook files have changed since that review began; completion awaits the readiness result and a fresh gate.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-01T18:08:14+02:00 - review: 0024 implementation review iteration 3

<!-- agent-flow:structured-entry -->

Gate iteration 3, reviewer 01a0f82d-0d95-7551-83f8-544b4eb390e5, configured Codex gpt-6-luna / xhigh / read-only. Readiness: needs work. Medium R3: canonize workers always enable stdin prompt delivery, although the shared provider table defaults Claude to argument delivery; the fake accepts a trailing dash as stdin for both. Blocking test gap: verify provider-specific prompt delivery, beyond permission flags. Scope: no active current brief, inferred objective; all canonical docs read, workbook/artifact/brief validators passed, diff check clean. No gate recorded clean. Investigation must verify actual Claude stdin semantics and preserve support for bounded prompts larger than command-line argument limits.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T18:12:24+02:00 - review-resolution: 0024 review iteration 3 native transport evidence

<!-- agent-flow:structured-entry -->

Gate iteration 3, R3 disposition: invalid; the alleged Claude prompt loss does not reproduce. Re-read the objective and provider boundary: stage inputs must support large bounded payloads (up to 4 MiB for synthesis), while Provider.prompt_via_stdin is a default transport used by other callers, not a prohibition on native stdin delivery.

Exact native evidence: installed Claude Code 2.1.285, native print/plan permissions, tools disabled, safe mode, no session persistence. A prompt supplied only on stdin with a trailing dash returned the requested marker STDIN_CANONIZE_OK successfully. Then the production SubprocessStructuredReviewAdapter, with claude_review_args, stream-json output, its normal appended JSON schema, AgentCliInvocation.prompt_via_stdin=True, and a trailing dash returned returncode 0, report {token: STDIN_CANONIZE_ADAPTER_OK}, error null, log_error null. Native session 227b39a6-3cee-4abf-84b5-9531ae21f1b1. Complete provider transcript: changes/current/0024-claude-stdin-probe.log. The token was absent from arguments and schema; only stdin contained it.

Test-gap disposition: invalid as stated. The fake's trailing-dash stdin behavior matches the verified native behavior; existing Claude subprocess pipeline tests parse the supplied prompts and complete every stage. Replacing this with argument delivery would lose support for payloads exceeding operating-system argument limits. No speculative code or test changes were made for an unconfirmed report, as required by the finding-resolution rules. Full-suite evidence remains 529 passed, 1 skipped; source and tests are unchanged after iteration 3. Only workbook and native probe evidence changed, for the next independent review.

#### Dispositions

#### Changes

#### Verification


### 2026-10-01T18:24:59+02:00 - review: 0024 implementation review iteration 4

<!-- agent-flow:structured-entry -->

Gate iteration 4, reviewer 01a0f83d-6485-7082-a477-4478927243d9, configured Codex gpt-6-luna / xhigh / read-only. Readiness: needs work. Medium R4 (reviewer's R1): synthesize-combine accepts replacement sections although the combine prompt forbids them; summaries/finish can read those sections while document assembly publishes only leaf sections. Blocking test gap: subprocess reproduction with nonempty combine sections. Scope: no active current brief; canonical docs and all prompt modes reviewed; validators and diff check clean; full-suite evidence 529 passed, 1 skipped. The prior Claude transport report was not retained as a finding after native evidence. No clean gate marked.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T18:30:08+02:00 - review-resolution: 0024 review iteration 4 resolution

<!-- agent-flow:structured-entry -->

Gate iteration 4, R4 disposition: valid. Re-read the synthesis/finish objective and package combine prompt: only published leaf sections may form document outlines; combine workers provide introduction, connecting text, and coherence questions, without replacement sections.

Pre-fix subprocess reproduction: a bounded synthesis with 240 draft sections produced leaf groups and a combine. The fake returned a valid-schema unpublished replacement section from the combine; run incorrectly accepted it and exited 0. Regression failed before the fix.

Resolution: _validate_synthesize rejects nonempty combine sections with synthesis_combine_sections before accepting or projecting output. Existing escalation validation already rejects unexpected combine resolutions. Extend the provider fake to model this malformed response, and extend synthesis fan-in coverage to assert named retries/failure, preservation of accepted leaf work, rerunning only the failed combine after a valid response, and exclusion of the unpublished heading from both the generated document and executed finish inputs. Files: agent_flow/canonize.py, tests/canonize_fakes.py, tests/test_canonize.py.

Verification: both valid and initially invalid/resumed synthesis fan-in cases passed (2 tests), including finish execution. Required Python fix/format, whole-project lint/format checks, and mypy passed. Source changes are complete for this resolution; full suite, sync, and independent review iteration 5 follow.

#### Dispositions

#### Changes

#### Verification


### 2026-10-01T18:38:35+02:00 - implementation: 0024 full verification and index guard reproduction

<!-- agent-flow:structured-entry -->

Full verification after R4: uv run --active pytest tests -q -n 4 completed with 530 passed, 1 skipped, 54 warnings; required lint/format/type checks passed. Review iteration 5 is still running; no non-workbook files changed during it.

A separate owner-discovered guard defect remains to resolve before completion. The brief requires worktree_dirty whenever a tracked file differs from HEAD in either the working tree or index. Git's installed git-diff manual states that git diff HEAD compares the working tree to HEAD, while --cached compares the index. If the working tree is restored to HEAD but the staged version differs, the current single diff misses it.

Focused pre-fix probe through the actual installed embedded wrapper in a disposable fake Git work tree: tracked module.py, working-tree-vs-HEAD diff empty, cached-vs-HEAD diff containing module.py. agent canonize next incorrectly returned 0 with stage inventory and empty stderr, failing the assertion that it reject with worktree_dirty. The CLI-level fake models the documented distinct Git responses; no Git mutation was used. The temporary project was deleted. A durable subprocess regression and minimal adapter fix will follow the in-flight review result. This is separate from R4, remains in active scope, and is not deferred.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-01T18:47:53+02:00 - review: 0024 implementation review iteration 5

<!-- agent-flow:structured-entry -->

Gate iteration 5; reviewer 01a0f84d-4f5c-79a1-9a28-2e15d278cb49, configured Codex gpt-6-luna / xhigh / read-only. Readiness: needs work. Medium R5: test-to-module inventory collects ast.ImportFrom but omits plain ast.Import aliases, leaving tests using import package.module without that link. Blocking gaps: directly assert test-to-module metadata and a stage schema-version change marking only that stage stale. Reviewer read all canonical docs, checked prompt modes and validators, and found no material canonical mismatch. This iteration does not retain R3 or R4 as findings. The separate owner-discovered index-only guard defect is recorded in the prior implementation entry and remains to be fixed. No gate marked clean.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T18:55:44+02:00 - review-resolution: 0024 review iteration 5 and index guard resolution

<!-- agent-flow:structured-entry -->

Gate iteration 5 resolution, fresh target objective read before fixes.

R5: valid. Pre-fix subprocess inventory test used aliased duplicate plain imports of package.module and a from-import of package.rules; inventory listed only package.rules, and the focused assertion failed. Collect module names from both AST import forms during the existing walk, then sort/deduplicate the test mapping. Changed agent_flow/canonize_inventory.py; direct regression in tests/test_canonize.py.

Schema coverage gap: valid test gap, behavior already correct. Copy the package into a disposable installation, change only scout's published schema-version enum, and launch next in a new subprocess with that package. It reports only scout stale with schema_changed, plan as may_follow, preserves accepted bytes, and launches no provider. This now directly covers S38, replacing the earlier same-code-path evidence. No production schema/fingerprint change was needed.

Separate index guard defect: valid and in scope. Pre-fix embedded-wrapper regression failed because canonize launched and returned 0 when the working tree matched HEAD but the index differed. Read-only Git docs confirm the distinct HEAD and --cached comparisons. The adapter now unions both comparisons, sorts/deduplicates paths, and existing control-file filtering still exempts staged agent-flow.config. Stateful conceptual and CLI-level Git fakes model the learned index condition. The regression exercises canonize, next, and run before any worker or workspace write, alongside successful embedded coordination with only a staged control file. Changed agent_flow/adapters/git.py, tests/canonize_fakes.py, tests/test_canonize.py. No Git mutation was performed.

Verification: 4 focused subprocess cases passed (both embedded scenarios, imports metadata, stage-specific schema upgrade). Required fix/format and whole-project Ruff lint/format checks passed; mypy passed 25 source files. Full suite, source sync, and independent review iteration 6 follow. No unfinished brief scope is deferred.

#### Dispositions

#### Changes

#### Verification


### 2026-10-01T19:05:38+02:00 - implementation: 0024 final verification after inventory and index fixes

<!-- agent-flow:structured-entry -->

Post-iteration-5 final verification: uv run --active pytest tests -q -n 4 completed with 533 passed, 1 skipped, 54 warnings. Whole-project Ruff lint/format checks and mypy (25 source files) passed. This includes the index-only embedded guard case, both Python import forms, and a real copied-package stage-schema upgrade. S38 now has direct subprocess coverage, as detailed in the resolution entry; all other 53 Behavioral Test Scenario mappings remain applicable. Source sync refreshed embedded and global installations after these fixes.

No non-workbook files have changed since independent review iteration 6 began (01a0f864-c05c-74d1-94eb-8c88643cc23c). That reviewer started an overlapping focused run, stopped it after 48 passing cases, and correctly does not claim a complete pass for its interrupted run. The owner's full 533-test run completed successfully. Readiness and a clean gate remain pending.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-01T19:10:29+02:00 - review: 0024 implementation review iteration 6 ready

<!-- agent-flow:structured-entry -->

Gate iteration 6; reviewer 01a0f864-c05c-74d1-94eb-8c88643cc23c, configured independent Codex gpt-6-luna / xhigh / read-only. Readiness: ready. No findings. No test gaps. All three canonical documents were read, prompt/schema surfaces inspected, and brief/workbook/artifact validation passed. The reviewer stopped its overlapping focused test run after 48 passes and did not claim a complete suite result; owner's full suite completed with 533 passed, 1 skipped. Scope: no active current brief, objective inferred from final canonize changes. No gate is marked yet: owner will make a final test-only teardown adjustment to honor AGENTS.md's explicit temporary-project deletion policy, then review that final filesystem state.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T19:12:44+02:00 - implementation: 0024 explicit mock-project teardown

<!-- agent-flow:structured-entry -->

Final test-policy adjustment after iteration 6: the new harness fixture now yields its disposable project and removes its entire pytest temporary directory in finally, including external-output and copied-package fixtures. This directly follows AGENTS.md's temporary-project deletion requirement and also runs on failure. It changes only tests/test_canonize.py; production code, package prompts, docs, and embedded artifact are unchanged. No new test was added for this routine reversible fixture cleanup. Required fix/format, whole-project lint/format checks, and mypy passed. Full-suite verification and independent review iteration 7 are running on this final state.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-01T19:24:58+02:00 - review: 0024 independent implementation review 7 ready

<!-- agent-flow:structured-entry -->

Gate iteration 7; reviewer 01a0f872-3d01-7400-8271-f04818ebf8b6, configured independent Codex gpt-6-luna / xhigh / read-only. Readiness: ready. No findings. No test gaps. This review covers the final test-only temporary-project teardown adjustment. All three canonical documents were reviewed, embedded coordinator and worker prompts rendered, and workbook/artifact validation passed. The reviewer did not rerun tests and relied on the previously recorded 533 passed, 1 skipped full suite. Scope: current metadata is empty, so the reviewer inferred the objective from canonize changes while validating the queued 0024 brief. No production changes followed iteration 6.

#### Review

#### Findings

#### Scope Notes


### 2026-10-01T19:25:41+02:00 - implementation: 0024 final verification

<!-- agent-flow:structured-entry -->

Final filesystem verification after explicit mock-project teardown: uv run --active pytest tests -q -n 4 completed with exit code 0: 533 passed, 1 skipped, 54 warnings in 445.68 seconds. Whole-project Ruff lint and format checks and mypy passed after the test-only change. Source sync refreshed the embedded artifact and global tool following the last production changes; the subsequent teardown change touched tests only. Independent review iteration 7 returned ready with No findings and No test gaps. All 53 brief Behavioral Test Scenarios remain accounted for in the implementation entries; schema-version invalidation now also has direct subprocess coverage. No non-workbook edits followed review 7. Assumption: generated prose still requires the documented canonical configuration/alignment review before adoption. No unfinished brief scope remains.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T08:54:25+02:00 - implementation: 0024 unchanged implementation reverified

<!-- agent-flow:structured-entry -->

Re-read and validated changes/briefs/0024-canonize-repository-docs.md as the explicit target contract. Current metadata is empty and no current Change Brief exists. Existing implementation, canonical docs, scenario accounting, embedded prompt, and independent review 7 were inspected; no non-workbook files were edited in this pass. All 53 Behavioral Test Scenarios retain their direct or executed same-code-path coverage recorded above. Fresh verification: uv run --active pytest tests/test_canonize.py -q -n 4 passed all 63 tests in 445.87 seconds; whole-project Ruff lint, format checks, mypy, brief validation, and git diff --check passed. The earlier full-suite result remains 533 passed, 1 skipped on this unchanged filesystem state. Implementation-review gate for the explicit queued brief is QUALITY_GATE_FRESH, reviewer 01a0f872-3d01-7400-8271-f04818ebf8b6, ready with No findings. No new review was launched because implementation files did not change. No unfinished brief scope remains. Provider-generated prose retains the documented need for configure and alignment-review before adoption.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T12:16:08+02:00 - implementation: 0024 outline-first canonize redesign

<!-- agent-flow:structured-entry -->

Rewrote brief 0024 and docs/canonize.md for the outline redesign: a strong-tier outline stage between plan and distill gives each document ordered sections with one question each and assigned areas (validated for duplicate titles, unknown and unassigned areas, assembled into outline.json); distill answers only assigned sections and drops findings for other sections as finding_section_unknown; verify judges findings against the whole area source; draft and synthesize follow outline order and questions. Addressed implementation review: added outline combine coverage (test-only outline budget override in the bootstrap), duplicate-title regressions for leaf and combine outlines, and removed CLI references from worker prompts, which receive their schema inline; the embedded-launch test now asserts worker prompts name no CLI. Verification: full suite 545 passed, 1 skipped, then the one prompt-availability test updated for the removed CLI line and the embedded-launch test passed; ruff check and format clean; brief validates; embedded artifact rebuilt from source. Trial on sample-service develop from outline onward: outlines target architecture topology and data flows and behavior contracts; distill kept 77 findings (26 spanning several files) and dropped about 28, mostly symbols naming the enclosing class outside the cited body; verify supported 75 of 77.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T12:35:03+02:00 - implementation: 0024 synthesis section coverage

<!-- agent-flow:structured-entry -->

Addressed implementation review 01a0fc1d-48df-7dc3-a1dd-d422428a752a: synthesis groups now hold at most SYNTHESIS_SECTIONS (32) entries, matching the response section cap, and leaf synthesis responses must return exactly one section per supplied draft (synthesis_section_coverage), so drafted sections cannot be silently dropped. Removed the fake's 32-section truncation and the outline_sections override; the 240-section fan-in test now asserts every section is assembled and no group exceeds 32 drafts; added test_synthesis_omitting_a_drafted_section_fails; the finish fan-in test uses 32 real drafted sections. Brief updated with the rule and scenario and validates. Verification: full suite 547 passed, 1 skipped; ruff check and format clean; embedded artifact rebuilt.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T14:50:53+02:00 - implementation: 0024 document skeletons, catalogs, and CLI-rendered entries

<!-- agent-flow:structured-entry -->

Brief 0024 rewritten so documents follow fixed per-document skeletons with section kinds (prose, catalog, tree). Implemented: outline sections carry kind and catalog fields, validated as outline_section_invalid; distill findings carry an entry name and field values, validated as finding_entry_invalid; draft runs only for prose sections; the CLI merges verified catalog entries by normalized name and renders them, generates the folder tree from plan areas, and assembles documents in outline order; next reports synthesize pending when the assembled document differs from the recorded hash, so catalog-only changes reassemble without workers; synthesize rejects a fact resolution in a section it does not return (synthesis_resolution_section); finish receives CLI-computed catalog summaries; citation symbols may occur earlier in the same file (enclosing class). Schema version bumped to 2. Definitions rewritten as skeletons modeled on hand-written sample-service references; writing guidance asks for completeness and keeps unknowns out of documents. groups() made linear (verified identical to the previous quadratic packing on 1050 random cases); it dominated test time. Scenario coverage: outline_section_invalid (test_invalid_outlines_fail_and_never_assemble, 4 new cases); enclosing symbol accepted and symbol below dropped (test_citation_symbol_may_enclose_the_cited_lines); kind and fields reach distill, catalog merge across areas, no catalog drafts, outline order, tree rendering, finish catalog summary (test_catalog_entries_merge_by_name_and_render_in_outline_order); finding_entry_invalid (test_invalid_catalog_entries_are_dropped); reassembly without synthesis workers (test_changed_catalog_entry_reassembles_without_synthesis_workers); synthesis_resolution_section (test_fact_resolution_outside_returned_sections_fails). Existing scenarios remain covered by their prior tests.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T15:10:15+02:00 - review: 0024 catalog review iteration 1

<!-- agent-flow:structured-entry -->

Review agent session in scratchpad/review-catalog-1.log. Readiness: needs work. Findings: (1) P2 outlines can omit required definition sections; (2) P2 citation symbol contract says earlier line of the same file while the validator searches only inside the area range.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T15:10:15+02:00 - review-resolution: 0024 catalog review iteration 1 resolution

<!-- agent-flow:structured-entry -->

(1) Contract overstatement, not an enforcement gap: the brief has the outline adapt the skeleton (split catalogs per interface, retitle sections), which a fixed mechanical check would forbid; the sample-service run shows this adaptation. Reworded docs/canonize.md and the brief to state that the CLI checks section structure, not that every definition section was kept. Enforcing skeletons needs structured definitions and is a product decision raised with the user. (2) Valid: the brief scopes the symbol to an earlier line inside the area; aligned the schema description (canonize_schema.py) and docs to 'the same supplied range'. Workers only see their area's ranges, so widening the validator would accept symbols the worker never saw. Verification: ruff clean, brief validates; tests rerun pending.

#### Dispositions

#### Changes

#### Verification


### 2026-10-02T15:20:36+02:00 - review: 0024 catalog review iteration 2

<!-- agent-flow:structured-entry -->

Review session 01a0fcbc-c28b-7153-8593-2332486be0dd. Readiness: needs work. Finding: P2 citation symbols pass on substring matches (Widget inside WidgetFactory).

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T15:20:37+02:00 - review-resolution: 0024 catalog review iteration 2 resolution

<!-- agent-flow:structured-entry -->

Valid; widening the search to the enclosing range made collisions likelier. canonize.py now requires the symbol at identifier boundaries. Regression test test_citation_symbol_must_match_a_whole_identifier (cites line 2 of 'class WidgetFactory' with symbol Widget, expects citation_symbol_missing). Verification: 8 citation/symbol tests pass; full canonize suite passed (89) before this change and is rerun before the next review.

#### Dispositions

#### Changes

#### Verification


### 2026-10-02T15:46:39+02:00 - review: 0024 catalog review iteration 3

<!-- agent-flow:structured-entry -->

Review session 01a0fcc9-cbd7-7062-ba34-6e9effbd6a2c. Readiness: needs work. Findings: (1) P2 required documents can be published with no routed areas; (2) P2 full-suite rerun not recorded after the symbol fix.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T15:46:39+02:00 - review-resolution: 0024 catalog review iteration 3 resolution

<!-- agent-flow:structured-entry -->

(2) Already addressed, not recorded: after the identifier-boundary fix the full suite ran with 560 passed, 1 skipped (uv run --active pytest -n 8). (1) Blocked on a product decision: pre-existing behavior, first raised in the outline iteration; the brief requires ARCHITECTURE, BEHAVIORS, and TESTING but does not say what happens when the plan routes no area to one. Options presented to the user: fail plan validation, skip the document and list it as a coverage gap, or publish it with only a coverage note. No code change until decided. Sample-service run with this implementation reached done: 263 kept findings (218 catalog entries), 20 dropped, 4 coverage gaps.

#### Dispositions

#### Changes

#### Verification


### 2026-10-02T16:05:22+02:00 - implementation: 0024 required documents need routed areas

<!-- agent-flow:structured-entry -->

User chose option (a). The item deciding the whole plan (the single plan item, or the only combine item of its level) rejects a plan that routes no area to ARCHITECTURE, BEHAVIORS, or TESTING with plan_required_document_unrouted, so the planner retries and the stage fails without plan.json after two retries. Brief plan rules and a scenario updated. Fake planner now routes missing required documents to the group's last area by default (cover_required), and the fake distill emits findings only for documents the test routes, keeping single-document tests focused; two assertions narrowed to BEHAVIORS. Test test_plan_without_routes_to_a_required_document_is_rejected[False|True] covers the single item and the combine level (asserts the failed item is /1/). Full suite: 562 passed, 1 skipped.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T16:17:41+02:00 - review: 0024 catalog review iteration 4

<!-- agent-flow:structured-entry -->

Review session 01a0fcef-3950-7543-b5cd-a8db9064968a. Readiness: needs work. Findings: (1) P2 case-folding can merge distinct catalog entries; (2) P2 empty catalog statements publish as bare headings.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T16:17:41+02:00 - review-resolution: 0024 catalog review iteration 4 resolution

<!-- agent-flow:structured-entry -->

(1) Invalid against the brief: brief 0024 step 8 merges catalog entries by name 'ignoring case and repeated whitespace', with a scenario requiring entries differing in case and spacing to become one; workers in different areas name the same route or concept with varying case, which is the failure the merge exists to prevent. The reviewer noted it did not treat the queued brief as the contract. No change. (2) Valid: _entry_problem now rejects a catalog finding with a blank statement as finding_entry_invalid; brief updated; test_invalid_catalog_entries_are_dropped[entry_empty_statement] added. Full suite passes (see command output in session); artifact synced.

#### Dispositions

#### Changes

#### Verification


### 2026-10-02T16:26:57+02:00 - review: 0024 catalog review iteration 5

<!-- agent-flow:structured-entry -->

Review session 01a0fcfa-75c1-7863-9371-1f24db2bb0dc. Readiness: needs work. Finding: test_schemas_and_prompts_available expects CANONIZE SCHEMA in generic agent prompt output, claimed absent.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T16:26:57+02:00 - review-resolution: 0024 catalog review iteration 5 resolution

<!-- agent-flow:structured-entry -->

Invalid, not reproducible: '.agent-flow/cli.sh agent prompt canonize-outline' prints line 5 'Return only one JSON object satisfying CANONIZE SCHEMA.' from partials/canonize-worker.md.j2, included by every worker template; the test asserts the generic prompt names its schema contract, which is the brief's 'each prompt names the stage's schema command' scenario. 'uv run --active pytest tests/test_canonize.py -k test_schemas_and_prompts_available' passes (1 passed), and the full suite passed with 563 passed, 1 skipped. No change.

#### Dispositions

#### Changes

#### Verification


### 2026-10-02T16:36:19+02:00 - review: 0024 catalog review iteration 6

<!-- agent-flow:structured-entry -->

Review session 01a0fd02-e942-7182-81d9-905f92c89eff. Readiness: ready. No findings.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T17:10:40+02:00 - implementation: Merge route parameter syntaxes and build the tree from directories

<!-- agent-flow:structured-entry -->

Fixes two gaps seen in the sample-service run. (1) Catalog entries now merge ignoring route parameter syntax: <name>, <type:name>, and {name} are the same, so names from the OpenAPI spec and from Flask code merge. The BEHAVIORS definition and the distill prompt now ask for a route's full public path, including its version or base path, with {name} parameters, and for jobs to be named by the command operators run. ARCHITECTURE Runtime now covers only long-running processes. (2) The tree now shows the planned areas' real directories to depth 3, plus files that are a whole area. Each node is annotated where one area starts owning everything under it. The brief, docs/canonize.md and tests were updated (param-syntax merge, test_tree_annotates_where_one_area_owns_a_directory). Full suite: 564 passed, 1 skipped.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T17:20:39+02:00 - review: Implementation review 7

<!-- agent-flow:structured-entry -->

Needs work. P2: an area made of several root-level files produced no tree rows, so the plan area was missing from the folder structure. Test gap: the tree test had no multi-file root area.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T17:20:39+02:00 - review-resolution: Implementation review 7 resolution

<!-- agent-flow:structured-entry -->

Valid. Root-level files now always get their own tree row, annotated with their area. test_tree_annotates_where_one_area_owns_a_directory now includes a two-file root area (setup.py, Dockerfile). Docs and the brief now mention root files. tests/test_canonize.py: 94 passed.

#### Dispositions

#### Changes

#### Verification


### 2026-10-02T17:28:39+02:00 - review: Implementation review 8

<!-- agent-flow:structured-entry -->

Needs work. P2: a single-file area deeper than TREE_DEPTH lost its file node, so the tree didn't show it although the docs promise whole-area files. Test gap: no deep single-file area.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T17:28:40+02:00 - review-resolution: Implementation review 8 resolution

<!-- agent-flow:structured-entry -->

Valid. Whole-area files are now shown with all their parent directories, at any depth. Showing them exposed a related case: a multi-file area whose directories are all shared with another area got no annotation. Shared directories now name the areas whose unlisted files they hold, so every planned area appears in the tree. The tree test now includes a deep single-file area (pkg/scripts/rt/feeds/mappings.py) next to the multi-file jobs area. Docs and the brief were updated.

#### Dispositions

#### Changes

#### Verification


### 2026-10-02T17:36:16+02:00 - implementation: Full suite after tree follow-ups

<!-- agent-flow:structured-entry -->

Full suite after the review 7 and 8 tree fixes: 564 passed, 1 skipped. Embedded artifact rebuilt.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T17:37:25+02:00 - implementation: Route names exclude gateway prefixes

<!-- agent-flow:structured-entry -->

The sample-service rerun merged parameter syntaxes, but the OpenAPI-side areas prepended the gateway prefix /example-gateway from the spec's servers URL while code-side areas used /v1/..., so routes still duplicated. The BEHAVIORS naming rule now asks for the path the application itself serves: prefixes from blueprints, routers, or mounts are included, and host, gateway, or proxy prefixes from server URLs or deployment are excluded. Jobs are named by their console entry point when they have one.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-02T17:55:51+02:00 - review: Implementation review 9

<!-- agent-flow:structured-entry -->

Needs work. (1) Several areas sharing one split file got no label in the tree: held was filled only for multi-file areas. (2) The tree test stubbed _plan and called _tree directly, bypassing the CLI workflow boundary docs/testing.md requires. Test gap: no workflow test for a shared split file.

#### Review

#### Findings

#### Scope Notes


### 2026-10-02T17:55:51+02:00 - review-resolution: Implementation review 9 resolution

<!-- agent-flow:structured-entry -->

Both valid. Every area now records itself on the deepest node it holds, so a split file names all its areas. The unit test was replaced by test_tree_names_every_area_where_it_owns_the_folders, which runs the workflow to done. It asserts on the generated ARCHITECTURE tree: the split big.txt names both areas; a deep whole-area file is labelled where its area starts owning folders; a two-file root area labels both files; a multi-file directory is labelled once; every plan area appears. Docs and the brief were updated. tests/test_canonize.py: 94 passed.

#### Dispositions

#### Changes

#### Verification


### 2026-10-05T10:35:37+02:00 - implementation: Full suite after review 9 fixes

<!-- agent-flow:structured-entry -->

Full suite: 564 passed, 1 skipped.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-05T10:40:31+02:00 - review: Implementation review 10

<!-- agent-flow:structured-entry -->

Needs work. P2: catalog field values were not validated, so an empty value rendered as a blank bullet. Test gap: no empty or whitespace-only field value case.

#### Review

#### Findings

#### Scope Notes


### 2026-10-05T10:40:31+02:00 - review-resolution: Implementation review 10 resolution

<!-- agent-flow:structured-entry -->

Valid. _entry_problem now rejects a catalog finding with an empty field value as finding_entry_invalid, asking the worker to leave the field out. The catalog merge no longer filters blank values, because validation now excludes them. test_invalid_catalog_entries_are_dropped gained an entry_empty_field mode. The brief lists the new rule.

#### Dispositions

#### Changes

#### Verification


### 2026-10-05T10:47:57+02:00 - implementation: Full suite after review 10 fix

<!-- agent-flow:structured-entry -->

Full suite: 565 passed, 1 skipped. Embedded artifact rebuilt.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-05T10:49:37+02:00 - implementation: Verify judges evidence, not name form

<!-- agent-flow:structured-entry -->

Sample-service rerun: the gateway-prefix duplicates are gone, but BEHAVIORS shrank from 58 to 27 entries. Distill kept 72 BEHAVIORS findings. Verify rejected supported ones only for their names: 20 OpenAPI v2 routes ('/v2 comes from the server URL'), which the area cannot tell apart from a gateway prefix, and 4 crontab jobs named by their schedule line. The verify prompt now says an entry name only has to identify what the finding describes, and its form is never a reason to reject. Docs and the brief were updated.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-05T10:59:54+02:00 - review: Implementation review 11

<!-- agent-flow:structured-entry -->

Needs work. P2: findings accepted before the empty-value rule are reused without revalidation, and the merge no longer filtered blank values, so a resumed workspace could render a blank bullet. Test gap: no resume case with an accepted empty value.

#### Review

#### Findings

#### Scope Notes


### 2026-10-05T10:59:54+02:00 - review-resolution: Implementation review 11 resolution

<!-- agent-flow:structured-entry -->

Valid. The catalog merge now drops blank values before creating a field, so no record can render an empty bullet. The new test_resumed_catalog_entry_with_an_empty_value_renders_no_blank_field blanks an accepted record's field values and advances with stale work to done. It failed before the fix: the old filter still created the field key, and a blank '- **Input:**' bullet rendered. tests/test_canonize.py: 96 passed.

#### Dispositions

#### Changes

#### Verification


### 2026-10-05T11:07:36+02:00 - implementation: Full suite after review 11 fix and verify change

<!-- agent-flow:structured-entry -->

Full suite: 566 passed, 1 skipped. Embedded artifact rebuilt. Sample-service after the verify change: BEHAVIORS lists 31 routes with no duplicates, each merging fields from the OpenAPI and code areas. Remaining: jobs still appear twice, under a crontab line from the deployment area and under 'python -m module' from the scripts area, because neither area sees the setup.py entry points.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-05T14:37:08+02:00 - implementation: Synthesis aliases, focused QUESTIONS, distill field and prose rules, split-file tree label

<!-- agent-flow:structured-entry -->

Fixes the issues found reading the sample-service output and review 12's duplicate-jobs finding. (1) Synthesis receives each catalog section's entry names and may return aliases, {section, name, names}. The CLI validates them (synthesis_alias_unknown) and merges aliased entries under one name when rendering and when building finish summaries. Responses without aliases still render. (2) QUESTIONS: synthesis now has a drop disposition for evidence limits; it defers only possible bugs, contradictions, and undecidable intent, each written as a question. The CLI lists deferrals and synthesis questions under 'DOCUMENT — Section', each heading once with distinct questions as a list. Finish workers add only coherence questions, so nothing is echoed twice. (3) Distill: a field value states what the source shows and is left out otherwise; a prose section takes one finding per rule. (4) Tree: a split file shows its area count instead of every range's name. Tests: test_synthesis_aliases_merge_differently_named_catalog_entries, test_synthesis_alias_of_an_unsupplied_entry_fails, test_questions_list_each_deferral_once_under_its_section[defer|drop], plus updated tree test. Full suite: 570 passed, 1 skipped. mypy reports one pre-existing error at canonize.py:1381 (summary annotation, from dff4bc3).

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-05T14:42:36+02:00 - review: Implementation review 13

<!-- agent-flow:structured-entry -->

Ready. No findings and no test gaps. Gate marked clean with review agent id 01a10c11-6668-7e62-8a0b-96813d8dab98.

#### Review

#### Findings

#### Scope Notes


### 2026-10-05T15:05:56+02:00 - implementation: Field-level verify verdicts

<!-- agent-flow:structured-entry -->

Sample-service verify rejected whole crontab job and script entries because one field value (such as Who) went beyond the area source. Verify now judges the statement and each field separately: a supported finding may list unsupported_fields, which the CLI strips from the entry while keeping it; listing a field the finding lacks fails with verify_unknown_field. Results accepted before this change have no unsupported fields. Docs, brief, verify prompt, fakes and two tests updated; 572 passed.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-06T11:24:36+02:00 - implementation: Submodule quality-gate fingerprinting

<!-- agent-flow:structured-entry -->

Fixed indexed gitlink identity and recursive checkout fingerprinting while preserving ordinary files and root exclusions. Explicit absent and empty states retain indexed identity. Git inspection failures, malformed paths and responses, unmerged gitlinks, symlink gitlink paths and ancestors, and nonempty uninitialized directories fail closed and preserve existing records. All eight reported scenarios are directly covered in tests/test_gate_submodules.py; detailed scenario mapping is in artifacts/submodule-fix-objective.md. A pre-fix CLI regression failed with the reported directory error. Verification: 90 focused tests passed; full suite 540 passed and 1 skipped; final fixture-cleanup run 52 passed; lint, formatting and mypy passed. Real Job Service fingerprints include .devcontainer/base and remain stable without changing the checkout. Generated CLI and installed global tool were refreshed.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-06T11:24:37+02:00 - review: Submodule fix final independent review ready

<!-- agent-flow:structured-entry -->

Gate iteration 2; independent reviewer 01a11083-8e8d-72a1-87f9-1bdbc47c1d1b, configured Codex gpt-6-luna at xhigh in read-only mode. Readiness ready. No findings and no test gaps. Reviewer read all three canonical documents and the final source, tests, generated bundle diff, ad hoc objective, and saved verification evidence. Full-suite evidence precedes the test-only fixture cleanup; all 52 submodule cases passed after it. Initial review 01a1107e-3491-7952-873d-51dc3b1d3232 also returned ready. Transcript: artifacts/submodule-review-2.log.

#### Review

#### Findings

#### Scope Notes


### 2026-10-07T17:53:37+02:00 - implementation: Isolate CI interpreter discovery

<!-- agent-flow:structured-entry -->

Objective: fix the CI interpreter-selection test without changing production behavior. Before the fix, both CI runs failed the existing assertion; a disposable-project reproduction with a higher-priority Python executable produced real status JSON instead of the fake Python 3.11 invocation. The updated test limits PATH to the fake interpreter directory, with only sh and dirname linked for shell execution. Existing assertions still cover Python 3.11 precedence over old python3 and embedded zipapp invocation. Formatting, lint, and mypy passed; workflow tests are running. No active Change Brief exists; scope and reproduction are recorded in changes/current/artifacts/ci-interpreter-objective.md.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-07T17:53:56+02:00 - implementation: CI fix verification

<!-- agent-flow:structured-entry -->

All 178 workflow tests passed with uv run --active pytest tests/test_workflow.py --no-cov -q, including both interpreter tests. Repository formatting, lint, and mypy checks passed. git diff --check passed. Production wrapper and interpreter order are unchanged.

#### What Changed

#### Canonical And Brief Alignment

#### Tests And Verification

#### Surprises And Struggles

#### Workflow Learnings

#### Follow-Ups


### 2026-10-07T17:56:22+02:00 - review: CI interpreter fix review, iteration 1

<!-- agent-flow:structured-entry -->

Configured independent reviewer 01a11712-94f0-7860-9c33-517e15714e5d (codex, gpt-6-luna, xhigh) returned ready with No findings and No test gaps. It reviewed the CI interpreter objective, changed test, workbook, and all four configured canonical documents. The only scope note is that the prior implementation gate remains stale until the owner records this review.

#### Review

#### Findings

#### Scope Notes


### 2026-10-13T20:34:14+02:00 - review: Prompt audit fixes: independent review ready

<!-- agent-flow:structured-entry -->

Review iteration 1, reviewer 01a13687-6b78-77b3-a857-e6abe27100b3, Codex gpt-6-luna at xhigh in read-only mode. Readiness: ready. No findings and no test gaps. The explicit objective governed the review; all four canonical documents were reviewed. Verification: formatting, lint, and mypy passed; full suite 557 passed, 2 opt-in provider checks skipped. Transcript: changes/current/artifacts/prompt-audit-review.log. No resolution changes required.

#### Review

#### Findings

#### Scope Notes


### 2026-10-14T10:08:43+02:00 - investigation: Installed CLI migration contract and regression evidence

Active target: changes/current/CHANGE.md (validated with no errors or warnings). Read canonical storage, testing, prompt-workflow, contact-surface, and harness documentation before implementation. Preserved the pre-existing queued-brief diff. Implemented installed-only commands and package-only templates, migration cleanup, and repository migration. Retained legacy Python update_agents_md keyword arguments as ignored compatibility inputs. Init must preserve existing repository instruction files and pyproject metadata; a focused failing regression reproduced shared-sync cleanup deleting AGENTS.md before the initialization path was separated from migration. Initial full-suite attempt exposed unmigrated subprocess helpers and obsolete assertions; stopped that attempt and corrected them. Focused migration, activation, and provider selection checks passed (29 tests). Required dependency sync, format, lint, and mypy checks pass; full-suite result is pending in artifacts/implementation-tests.log. No Git state was mutated.


### 2026-10-14T10:12:41+02:00 - verification: Full-suite triage and final rerun

Full suite completed with 553 passed, 2 skipped, and 1 failing test. The failure was test_default_prompts_reference_only_existing_cli_commands still matching the retired wrapper prefix. Updated its regex to inspect installed agent-flow references; focused rerun passed. No runtime behavior changed for this finding. Required ruff format --check, ruff check, and mypy checks all pass after the correction. The final full-suite rerun is saved under artifacts/implementation-tests.log and implementation-tests.exit; independent implementation review remains required.


### 2026-10-14T10:17:03+02:00 - implementation: Installed CLI-only embedded migration

<!-- agent-flow:structured-entry -->

Installed-only migration implemented against changes/current/CHANGE.md; no behavioral scenarios are deferred.

What changed: deleted zipapp build/runtime and embedded Click group, repo-local install command, template command and overrides, and global-tool refresh. Embedded commands use agent-flow; manifest and lockdown export only that prefix. Sync removes owned installation files, generated skills, marked instructions and pyproject metadata, preserves unrelated content, and remains idempotent. Init creates configuration/workflow directories without modifying pre-existing instructions or metadata. Canonical docs, configuration guidance, prompts, and disposable subprocess drivers were updated. This repository was migrated through the new agent sync.

Behavioral Test Scenarios, in brief order (all directly covered by executed tests):
1. Legacy embedded migration, user content/metadata preservation, empty directory removal and byte-identical second sync: tests/test_installed_only.py::test_sync_removes_legacy_installation_and_preserves_user_content_idempotently[False].
2. Hand-edited skill deletion and unrelated skill preservation: test_sync_deletes_hand_edited_skill_and_keeps_other_skill_files[False].
3. Extra skill file and directory preservation: same test [True].
4. Managed-only AGENTS.md deletion: test_sync_only_removes_marked_instructions[managed-block].
5. Markerless legacy instructions remain byte-identical: same test [legacy-heading].
6. Stealth sync creates/changes/deletes no checkout files: tests/test_stealth.py::test_discovery_and_registration_leave_no_source_trace.
7. Unmanaged .agent-flow file and directory remain: migration test [True].
8. Fresh init creates only configuration/workflow files: test_init_creates_only_configuration_and_workflow_files; pre-existing instructions and pyproject additionally covered by test_init_preserves_existing_instructions_and_pyproject.
9. Discovery and requested prompt modes use installed agent commands: test_prompts_and_new_briefs_ignore_retired_templates_before_sync; tests/test_harness.py::test_agent_sync_and_prompts_stay_under_installed_agent_prefix.
10. Retired keys validate and custom instruction/skill paths drive only cleanup: test_legacy_config_validates_and_only_selects_cleanup_paths.
11. Project-independent exports preserve policy shape and only allow installed agent prefix while denying registered root commands: tests/test_harness.py::test_exports_are_project_independent_and_leave_no_files, test_policy_allows_agent_prefixes_and_denies_registered_operator_commands, test_manifest_rules_match_the_registered_command_policy.
12. Both retired init flags fail before writing: test_init_rejects_retired_options_before_writing.
13. Removed install/templates commands fail with Click usage status 2: test_retired_commands_fail_as_unknown_commands.
14. Embedded prompt ignores template files before migration: test_prompts_and_new_briefs_ignore_retired_templates_before_sync.
15. Stealth prompt ignores external template files and preserves them: tests/test_stealth.py::test_retired_templates_leave_gates_fresh_and_branch_changes_stale_them.
16. New brief ignores embedded template files before migration: test_prompts_and_new_briefs_ignore_retired_templates_before_sync.
17. Adding/changing embedded/external template files leaves gates fresh: tests/test_migration_readiness.py::test_embedded_gate_tracks_executable_symlinks_and_old_records and the stealth test in item 15.

Required verification: uv sync --python 3.12 passed after pyproject metadata removal. uv run --active ruff format --check agent_flow tests passed (40 files). uv run --active ruff check agent_flow tests passed. uv run --active mypy agent_flow passed (27 source files). uv run --active pytest tests passed: 554 passed, 2 skipped, 33 warnings in 206.69s; complete output and exit status are artifacts/implementation-tests.log and implementation-tests.exit (0). Skips are the opt-in real-provider CLI contract checks, which are weekly CI checks and not per-change requirements. git diff --check passed.

Regression evidence: test_init_preserves_existing_instructions_and_pyproject failed before separating init from sync cleanup, then passed in the full suite. Legacy Python update_agents_md keyword arguments remain accepted and ignored for API compatibility. The pre-existing queued-brief diff was preserved. No unfinished implementation scope or follow-up; independent implementation review remains to be completed.

#### What Changed

Installed CLI-only operation, package templates, migration cleanup, documentation and subprocess tests are described above.

#### Canonical And Brief Alignment

All 17 brief scenarios are accounted for above; canonical docs now describe the installed CLI and package-only rendering.

#### Tests And Verification

All required checks passed; full suite: 554 passed, 2 optional provider checks skipped. Evidence and command results are above.

#### Surprises And Struggles

Separated init from migration cleanup after a focused failing preservation regression; migrated obsolete test patterns and subprocess helpers.

#### Workflow Learnings

Use the installed entry point from disposable project directories. Keep compatibility keyword arguments inert while migration cleanup is explicit through sync.

#### Follow-Ups

No unfinished implementation scope. The required independent review is the remaining completion step.


### 2026-10-14T10:24:19+02:00 - review: Implementation gate iteration 1: needs work

<!-- agent-flow:structured-entry -->

Iteration 1; reviewer 01a1397c-f033-79a0-9080-98ac03fae58a; codex gpt-6-luna at xhigh; readiness needs work. Valid findings: F1 configure still requests removed template-source metadata; investigation also found init-config still names generated .agent-flow assets. F2 package manifest needs actual wheel and source-distribution inspection. F3 tests need explicit installed-agent-only prompt assertions and no-cli.sh export assertions. Review read all four canonical docs and the explicit active target; excluded the unrelated queued-brief diff. Recorded full suite passed (554 passed, 2 skipped).

#### Review

Iteration 1 reported needs work; reviewer identity and configured settings are above.

#### Findings

F1 stale configuration guidance; F2 packaged-manifest evidence gap; F3 exclusive-prefix regression coverage gap. All are valid and in scope.

#### Scope Notes

Explicit active brief and all four canonical docs reviewed. Queued-brief diff is unrelated and preserved.


### 2026-10-14T10:26:13+02:00 - review-resolution: Resolve iteration 1 findings

<!-- agent-flow:structured-entry -->

F1 valid and resolved: removed template-source metadata guidance from configure.md.j2; corrected init-config.md.j2 storage guidance and generated-assets wording; setup-reference.md.j2 now explains retired settings as legacy. A focused failing regression reproduced stale init guidance before the template fixes. F2 valid evidence gap and resolved: built both distributions with uv run --active uv build --sdist --wheel --out-dir changes/current/artifacts/distributions; inspected each archive with Python tarfile/zipfile through uv run --active. Both contain a byte-identical tool-manifest.toml (SHA256 e6e102b9e89342502997824014ff2321420c7a57cf5e4c3d3febf053f72ca167). Build/inspection evidence: artifacts/package-build.log and artifacts/package-inspection.log. No packaging configuration change was needed. F3 valid coverage gap and resolved: tests/test_workflow.py asserts every extracted installed CLI command starts with agent; tests/test_harness.py rejects cli.sh in lockdown, instructions, and manifest outputs. Six focused tests passed. Required format, lint, and mypy checks pass. Full-suite rerun is pending in artifacts/implementation-tests.log; a new independent review remains required after it completes.

#### Dispositions

F1, F2, and F3 are valid, in scope, and resolved as detailed above.

#### Changes

Configuration templates and exclusive-prefix test assertions changed. Package archives were built and inspected; no build configuration change was necessary.

#### Verification

Six focused tests, format check, lint, and mypy passed. Both built distributions include the correct manifest; full-suite rerun is pending before the next independent review.


### 2026-10-14T10:29:33+02:00 - verification: Verification after iteration 1 resolutions passed

All required checks pass after resolving F1-F3. Ruff format --check: 40 files formatted; ruff check: passed; mypy: 27 source files passed; pytest tests: 554 passed, 2 optional provider-contract checks skipped, 33 warnings in 207.38s, exit 0. Full suite evidence: artifacts/implementation-tests.log and implementation-tests.exit. Both wheel and source distribution contain a byte-identical tool-manifest.toml; artifact inspection evidence remains artifacts/package-inspection.log. Dependency metadata was unchanged during these review fixes; the earlier required uv sync --python 3.12 passed. git diff --check passed. Every Behavioral Test Scenario remains covered as mapped in the implementation entry.


### 2026-10-14T10:37:11+02:00 - review: Implementation gate iteration 2: needs work

<!-- agent-flow:structured-entry -->

Iteration 2; reviewer 01a13988-0b62-7b10-b8af-e4dbf1cf4631; codex gpt-6-luna at xhigh; readiness needs work. F4 valid in-scope boundary finding: sync follows a symlinked .agent-flow parent and can delete an external templates tree. Related instruction, skill, and pyproject cleanup paths will be tested at the same external boundary. F5 valid stale docs: harness-integration.md still says embedded zipapp. F6 valid coverage gap: no executed regression prevents source-checkout sync from invoking uv tool install. Prior F1-F3 fixes and package inspection were accepted; all four canonical docs read, explicit active target used, queued-brief diff excluded.

#### Review

Iteration 2 reported needs work; configured reviewer identity and settings are above.

#### Findings

F4 external cleanup boundary, F5 stale zipapp documentation, and F6 missing no-reinstall coverage are valid and in scope.

#### Scope Notes

Related symlink cleanup paths are investigated as the same checkout-boundary condition. Queued brief diff remains preserved.


### 2026-10-14T10:40:19+02:00 - review-resolution: Resolve iteration 2 findings

<!-- agent-flow:structured-entry -->

F4 valid and resolved: faithfully reproduced external template deletion through a symlinked .agent-flow directory; related focused scenarios also reproduced external skill deletion and pyproject/instruction modification. Tests failed before the fix. workflow.py now skips symlinked installation/skill directories and instruction/metadata files resolving outside the checkout. tests/test_installed_only.py asserts external bytes and links remain intact for all four paths; docs/storage-modes.md documents skipped-path preservation. F5 valid and resolved: docs/harness-integration.md now states the manifest ships in wheel and source distribution, with no zipapp claim. F6 valid coverage gap and resolved: a disposable source checkout imports its own copied package and supplies a recording uv executable; sync neither invokes uv nor emits global-refresh output, and removes legacy assets. The source-checkout no-reinstall scenario passed before and after the boundary fix. Twenty focused migration tests pass; required format, lint, and mypy checks pass. Both rebuilt distribution archives include current workflow.py and a byte-identical manifest (artifacts/package-inspection.log). Full-suite rerun is pending; no implementation scope is deferred.

#### Dispositions

F4-F6 are valid and resolved; faithful regression evidence and changes are detailed above.

#### Changes

workflow.py cleanup guards, external-target and source-checkout no-reinstall tests, and storage/harness documentation.

#### Verification

20 focused tests passed. Format, lint, and mypy passed. Rebuilt wheel and sdist have final workflow code and correct manifest. Full required suite is running.


### 2026-10-14T10:43:25+02:00 - verification: Cleanup-boundary verification passed

All required checks pass after F4-F6 resolutions. Format --check: 40 files formatted; ruff check passed; mypy passed for 27 source files; full pytest tests passed with 559 passed, 2 opt-in provider checks skipped, 33 warnings in 223.34s, exit 0. Evidence: artifacts/implementation-tests.log and implementation-tests.exit. Both rebuilt distributions include current workflow.py and a byte-identical manifest, verified in artifacts/package-inspection.log. No dependency metadata changed during review fixes; prior required uv sync --python 3.12 passed. git diff --check and workbook validation passed. The original 17 behavioral scenarios remain covered; additional symlink boundary and source-checkout no-reinstall scenarios now pass. No implementation scope deferred.


### 2026-10-14T10:50:52+02:00 - review: Implementation gate iteration 3: needs work

<!-- agent-flow:structured-entry -->

Iteration 3; reviewer 01a13994-ba61-7281-927e-6bc77c410347; codex gpt-6-luna at xhigh; readiness needs work. F7 valid convention issue: legacy-config string edits need a named setup helper per docs/testing.md. F8 valid coverage gap: lockdown deny assertions must derive the complete root-command and root-option inventory from the live Click registry rather than a hard-coded subset. F9 valid coverage gap: config-help assertions must explicitly reject retired template-source and override details. No runtime defect reported; prior cleanup fixes accepted. Bare shell CLI resolved to an older global install; reviewer correctly used the active project CLI for validations. All canonical docs reviewed.

#### Review

Iteration 3 reported needs work; configured reviewer identity and settings are above.

#### Findings

F7 named setup helper, F8 full live-registry deny coverage, and F9 retired config-help detail coverage are valid and in scope.

#### Scope Notes

No runtime defect. Prior behavior fixes accepted. Active project CLI used; global installation upgrade remains operator-owned.


### 2026-10-14T10:52:05+02:00 - review-resolution: Resolve iteration 3 findings

<!-- agent-flow:structured-entry -->

F7 valid and resolved: tests/test_installed_only.py now uses use_legacy_cleanup_paths, a named domain helper, for legacy configuration string edits. F8 valid coverage gap and resolved: tests/test_harness.py reads every registered root command and root option from the live Click registry, asserts the exact deny-prefix set from installed CLI output, and checks each policy decision. F9 valid coverage gap and resolved: tests/test_workflow.py explicitly rejects template_sources, template-source text, override_dir, and retired paths from config help. These are test convention/coverage changes; no runtime behavior changed, and current outputs pass the strengthened assertions. Six focused tests passed; required format, lint, and mypy checks passed. Full-suite rerun is pending in artifacts/implementation-tests.log. The package contents are unchanged from the previously inspected final distributions. No scope deferred.

#### Dispositions

F7-F9 are valid and resolved as detailed above.

#### Changes

Only test setup and explicit registry/config-help assertions changed; runtime behavior is unchanged.

#### Verification

Six focused tests and required format, lint, and mypy checks passed. Full-suite rerun is pending before independent review.


### 2026-10-14T10:55:52+02:00 - verification: Registry and config-help verification passed

All required checks pass after F7-F9 resolutions. Format --check: 40 files formatted; ruff check passed; mypy passed for 27 source files; full pytest tests passed with 559 passed, 2 opt-in provider checks skipped, 33 warnings in 213.61s, exit 0. Evidence: artifacts/implementation-tests.log and implementation-tests.exit. Runtime/package code is unchanged from the rebuilt distributions already inspected in artifacts/package-inspection.log. Dependency metadata is unchanged in this review iteration; earlier required uv sync --python 3.12 passed. git diff --check and workbook validation passed. All original brief scenarios and additional boundary regressions remain covered; nothing deferred.


### 2026-10-14T11:01:26+02:00 - review: Implementation gate iteration 4: ready

<!-- agent-flow:structured-entry -->

Iteration 4; reviewer 01a139a0-1ea0-7661-a7de-dba5d47aa1f7; configured codex gpt-6-luna at xhigh; readiness ready. No findings. No test gaps. All four configured canonical docs were read; all 17 original scenarios and additional boundary/regression coverage were accepted. Required checks passed, including 559 tests with 2 optional skips, and actual wheel/source-distribution inspection passed. Brief, workbook, artifact, and diff checks passed. Pre-existing non-blocking scope note: bare global agent-flow is older; this checkout was validated via uv run --active agent-flow. Global installation/harness upgrades remain operator-owned, as specified by the brief.

#### Review

Iteration 4: ready. Reviewer 01a139a0-1ea0-7661-a7de-dba5d47aa1f7, configured gpt-6-luna at xhigh.

#### Findings

No findings. No test gaps. All previous findings resolved and verified.

#### Scope Notes

Explicit active brief and all four canonical docs reviewed. Old global install is pre-existing and non-blocking; operator manually upgrades it and regenerates harness policy. No unfinished implementation scope.

