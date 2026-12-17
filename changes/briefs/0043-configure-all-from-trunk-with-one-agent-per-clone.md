---
id: 0043-configure-all-from-trunk-with-one-agent-per-clone
sequence: 43
slug: configure-all-from-trunk-with-one-agent-per-clone
status: todo
created_at: 2026-12-15T18:46:30+01:00
started_at:
finished_at:
branch:
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Bring trunk-based configuration and a deterministic catalog audit into agent-flow. Run one configuration agent per isolated clone and let operators recover failed repositories without repeating successful work.

## Desired Behavior

An operator can audit every catalog project and bring its shared stealth configuration up to date from the project's actual working trunk. A feature checkout with unpublished documentation cannot supply shared requirements. Each repository succeeds or fails independently, and operators can see what changed, what remains blocked and how to retry.

Use the catalog's repository trunk override or organization default, including for projects without a registration. Resolve the latest remote trunk, record its revision and create a fresh, isolated managed clone for each selected project. Never use a developer checkout or workspace clone as the source. Keep all work outside those trees. Use project scope from 0042, ignoring branch, checkout, local and execution overlays for base generation and validation.

Launch one independent configuration agent for each successfully prepared clone. It uses the existing configure workflow to inspect the repository, component boundaries, documentation, examples, tests and instructions and propose a complete configuration. Preserve saved explicit choices and active review jobs, distinguish defaults, migrate legacy document groups and assign roles and authority from evidence. Report unresolved decisions instead of inventing preferences. An unresolved choice blocks publication of the entire proposal for that repository even when the TOML is schema-valid. Other repositories continue. Use embedded configuration as evidence. When it disagrees with an explicit saved stealth setting, keep the saved setting and report the disagreement in `findings` as a warning. Validate the complete candidate with that setting preserved. This saved choice resolves the conflict. Apply unrelated changes when validation succeeds and no unresolved choice remains.

The coordinator validates each candidate against the pinned trunk. Automatically apply valid results independently, including new registrations, with a recoverable backup of prior configuration. Skip unchanged results. Reject stale proposals if the remote trunk, registration or configuration changed before publication. Leave the prior usable state intact on failure. Preserve overlays, briefs, executions and local gates. Report affected workspaces and review impact using 0042.

## Critical Contact Surfaces

### public_api

Operators run `agent-flow configure --all` for the whole catalog. Both configure and audit accept repeatable `--org ORG` and `--repo OWNER/NAME` filters. Deduplicate values and take the union within each filter. When both are supplied, select only named repositories belonging to the selected organizations. Reject unknown selectors or an empty intersection as a selection error before starting work. Bulk configure, previews and retries accept `--provider codex|claude`. Preserve existing provider precedence, first the explicit option, then the Claude host environment, then the project adapter default. Bulk configure accepts `--workers N` at most once. N must be a positive integer and defaults to four. Reject repeated or invalid limits before cloning or launching agents. A `--dry-run` preview succeeds for a project when its proposal validates without unresolved decisions. In both preview and apply, an unresolved decision is a blocking error even with schema-valid TOML. Mark that repository `failed`, include `unresolved_decision` in its errors, return `ok` false and exit nonzero while continuing other projects. Show the diff without publishing, registering or altering existing workflow state. Neither dry runs nor audits enter retry history. Reject an explicit retry targeting either. A later normal run generates and validates fresh proposals.

Run `configure --all --retry-failed` without managing run IDs. Automatically select the most recent non-preview configure run (including actual retries with their original filters) in the selected work home with the same organization and repository filters, comparing filters independently of order and duplicates. An unfiltered retry matches an unfiltered run. Show the selected run and repositories before launching workers. Retry only its failed projects against freshly resolved trunks, skipping successes. When the latest match has no failures, report success with nothing to retry. Never search backwards for older failures. Optionally supply `--retry-failed <run-id>` to target a specific matching run. Show a run identifier, per-project outcomes and totals. Signal incomplete or failed runs with a nonzero exit while preserving successful applications.

Operators run `config audit --all` with the same catalog filters for a deterministic check without model launches or configuration writes. Audit the external configuration even when an embedded file takes precedence. A missing stealth registration, invalid configuration, absent required document or design input, missing checklist file or named heading, unmapped page or example, inaccessible trunk or incomplete inventory is blocking. Put each blocker in the project's `errors`, mark that project `failed` and return `ok` false with a nonzero exit for the run. Continue reporting all other projects. Missing registration remains eligible for creation by bulk configure.

Report embedded discovery precedence and unrelated pre-existing documentation content issues as warnings in `findings`. Warnings alone leave the project `audited`, with empty `errors`. A completed audit containing only clean or warning-only projects returns `ok` true and exits zero. Retain warnings alongside any blockers. Provide machine-readable results through the agent command family for audit and batch workflows. Retain existing single-project configure behavior and command authorization boundaries.

Automation callers use `agent-flow agent configure --all` and `agent-flow agent config audit --all` with the corresponding operator options. Print one JSON object on stdout and send progress to stderr. Version 1 has these required fields.

- `schema_version` is the integer 1.
- `operation` is `configure` or `audit`.
- `dry_run` is a boolean indicating a configuration preview.
- `ok` is true exactly when the command exits zero. Complete success includes an empty successful retry. Failures exit nonzero and retain available results.
- `run_id` is a unique string assigned automatically when a run starts after successful selection. Every audit, dry run, actual configuration and retry receives its own ID, including empty retries and runs with project failures. Return null for failures before a run starts. Preview and audit IDs identify reports only and are ineligible for retry.
- `retry_of` is the selected prior run ID, or null when no prior run was selected.
- `filters` is an object present only after successful selection. Omit it when selection fails.
  - `org` is an array of sorted, deduplicated organization strings.
  - `repo` is an array of sorted, deduplicated repository strings.
- `results` is an array containing one object per targeted repository.
  - `repository` is the owner/name string.
  - `trunk` is the working branch name.
  - `revision` is the resolved commit string or null when unavailable.
  - `registered` and `embedded` are booleans or null until inspection establishes each value. They report the shared registration and the presence of a trunk-root configuration. Successful registration sets `registered` to true.
  - `impact` is null for audits and whenever proposal impact has not been computed. Otherwise it is an object describing the proposal even if publication subsequently fails. See [Catalog configuration](../../docs/workspaces.md#catalog-configuration).
    - `workspaces` is an array of workspace ID strings.
    - `gates` maps local gate path strings to `stale`, `unaffected` or `unavailable`.
    - `contexts` is an array of objects with the following fields.
      - `gate` is a string naming a path in `gates`.
      - `status` is `stale`, `unaffected` or `unavailable`.
      - `project` is a project string or null.
      - `workspace` is a workspace string or null.
      - `member` is a member string or null.
      - `checkout` is a checkout string or null.
      - `root` is a checkout path string or null.
      - `branch` is a branch string or null.
      - `execution` is an execution string or null.
    - `input_hash` is a string fingerprint of the local evidence inputs.
    - `other_machines` is a string explaining evidence rechecks on other machines.
  - `status` is applied, unchanged, validated, audited or failed. Use validated for a successful preview, audited for a completed audit without blocking issues, and failed for blocking or incomplete results.
  - `diff` is redacted text or null when no diff is available.
  - `backup` is the backup path or null when none was created.
  - `coverage` uses the existing documentation-map coverage array (docs/documentation-map.md). Report each inventoried path and scope, retaining known rows on partial failure. If no inventory could be obtained, return an empty array with the inspection error.
    - `path` is the checkout-relative document or example path.
    - `scope` is the repository or component scope string from the documentation map.
    - `status` is mapped, unmapped, excluded or uninspected, following the existing coverage definitions.
  - `findings` is an array of diagnostics for the repository.
  - `errors` is an array of repository failure diagnostics.
- `totals` contains integer counts, including zeros.
  - `selected` counts targeted repositories.
  - `applied` counts published changes.
  - `unchanged` counts successful applications requiring no rewrite.
  - `validated` counts successful previews.
  - `audited` counts successful audits.
  - `failed` counts failed or incomplete results.
- `errors` is an array of run-wide failure diagnostics. Selection failure returns a run error, empty results and zero counts.

Use empty arrays for absent findings or errors. Each diagnostic object has three string fields.

- `code` is a stable machine-readable identifier.
- `phase` identifies the stage that produced the diagnostic.
- `message` describes the problem for the operator.

### configuration

Operators select a work home and run bulk configuration. Honor `--home PATH` for that command, including `--home .` in a temporary directory or unlisted Git work home. No marker is required. Omission uses the configured default. Reject work homes inside recognized catalog source checkouts, including enclosing repositories. Before actual configuration writes locks or artifacts, reject a machine-local state directory inside a recognized catalog checkout as well. They see each project's shared stealth settings updated there or an explanation of what prevented the update. A missing required guide or invalid checklist leaves the prior configuration intact and identifies the affected path or heading. Operators see a warning when a retained embedded configuration still takes precedence.

### external_integrations

Operators depend on Git remote access and the configured agent provider. The provider returns a proposed configuration for each clone. Operators see the diff against the prior settings and whether validation and publication succeeded. Report the affected repository and phase for missing or inaccessible trunks, clone failures, unavailable providers, timeouts and malformed proposals. A failed clone launches no agent. A failed agent produces no publication. Other repositories continue within the concurrency bound.

### observability

Operators can inspect per-repository trunk and revision, registration and embedded status, validation findings, coverage, proposed or applied changes, backup location when applicable and failure remedies. Keep partial outcomes available for retry after interruption. Avoid credentials and sensitive source content in logs. A missing or unreadable prior run must fail clearly before retry.

## Context

The catalog identifies working trunks separately from GitHub defaults. A prior manual migration used parallel agents and a separate scanner to check required paths, document coverage and checklist headings. Using a local testing branch for the mobile app introduced shared requirements that blocked review on develop. A valid configuration file alone did not establish trunk compatibility.

## Edge Cases

- Deduplicate selection before launch. A catalog or selection error fails the run before publication. Missing registrations are eligible for configuration and visible as gaps in audit.
- A disagreement alone leaves a valid project eligible for applied, unchanged or validated status. If the combined candidate fails trunk validation, preserve the original configuration in full, retain the warning, report the validation error and mark the project failed. Actual run failures are eligible for retry. An embedded installation can shadow a valid external registration. Report that separately from configuration validity.
- A moved or inaccessible trunk, competing writer, invalid output or interrupted publication must leave no partial registration. Never restore a backup over a newer edit. Clean up only managed scratch clones.
- Do not use existing workspace membership to infer extra targets. One repository's failure must not roll back another's success.

## Behavioral Test Scenarios

- With catalog entries team/a, team/b and other/c, run configure and audit with `--org team --org other --org team` and expect all three once each. Repeat with `--repo team/a --repo team/a --repo other/c` alone and expect two. Add `--org team` to the repository filters and expect only team/a. Verify the same selections through the agent commands.
- Supply repeated `--workers` values, an unknown organization, an unknown repository, contradictory organization and repository selectors, then zero, negative and nonnumeric worker limits. Each fails before any clone, provider launch or publication and identifies the invalid input.
- Audit a trunk containing an embedded configuration with a valid external registration. Verify the report names the embedded file, explains that it wins default discovery and leaves both files intact. Repeat with an unrelated pre-existing broken content link. Both warning-only audits report findings, empty errors, audited status, true ok and exit zero.
- Give a repository different valid embedded and saved stealth checklist choices and add an unrelated documentation mapping. Verify the saved choice survives, the mapping is applied, the warning identifies the conflicting setting, errors are empty and the single-project run exits zero. Repeat without further changes and expect unchanged. Neither success is retried.
- Remove the saved checklist's required heading on trunk while the embedded choice still validates. Verify the warning and validation error appear together, the project fails, the command exits nonzero and the original bytes remain intact. Verify failed-only retry selects that repository after the heading is restored.
- Give the organization a master default, override mobile to develop and put BEHAVIORS.md and a Testing heading only on a developer feature branch. Audit identifies both bad shared requirements. Configuration sees only develop and the resulting workspace review prompt renders. The dirty feature checkout is unchanged.
- Pin a nested submodule in a disposable origin and advance the dependency. Verify the prepared clone uses the recorded revision. Make that dependency inaccessible and verify a clone failure, no provider for that project and successful sibling processing.
- Use a controlled clock to start a failed run and then a successful matching run after the clock moves backwards. Automatic retry must select the later success and launch no workers.
- Report an unresolved decision alongside an otherwise valid configuration. Verify that publication is withheld for that project, that its errors identify the decision safely and that a valid sibling succeeds. Repeat in preview and assert the unresolved repository is `failed`, the sibling is `validated`, `ok` is false and the exit is nonzero. Verify neither project is written and no retry history is created by the preview.
- Select six projects including an unregistered repository and an embedded one. Record clone identities and provider calls. Assert one independent agent per prepared clone, at most four concurrent by default, a lower explicit bound, no launches outside filters and no source installation changes.
- In audit mode use a fake provider that fails if invoked. Exercise root and component rules, glob precedence, exclusions, a missing design input, an absent heading, unmapped examples and a truncated inventory. Assert the JSON coverage rows identify the path and scope for a mapped guide, an excluded example, an unmapped example and an uninspected path. Valid mappings and intentional exclusions pass. Unmapped and uninspected paths fail the audit while retaining confirmed coverage. Verify an inaccessible trunk returns empty coverage alongside the error. Test each blocker separately, including missing registration, invalid configuration, inaccessible trunk, a missing required document and a missing checklist file. Each run reports the project error, failed status, false ok and nonzero exit. Combine an embedded warning and a missing heading with a healthy sibling project. Retain the warning, report one failure and one audited project, and exit nonzero without launching an agent.
- Compare dry run and apply on identical inputs. Verify no dry-run writes to live state, preserved explicit settings and review jobs, successful legacy migration, recoverable old bytes and a repeat run with no unnecessary rewrite.
- Simulate an inaccessible trunk, a provider timeout, an invalid proposal, a concurrent edit and a trunk advance alongside a successful publication. Verify nonzero status, stable success, correct failure reasons and failed-only retry against new snapshots. Interrupt between candidate validation and publication and verify recovery.
- Follow a partially failed actual run with a mixed dry run and an audit using the same filters. An automatic retry targets only failures from the actual run. With only preview history, report no eligible run. Verify distinct, non-null report IDs for the dry run and audit, both with null `retry_of`. Reject both IDs as explicit retry sources. Verify successful previews leave registration and live settings unchanged.
- Parse stdout for both agent commands on success, mixed results, failed selection and empty retry. Assert the version, field types, status counts, per-project diagnostics, nulls, redacted changes and agreement between exit status and `ok`. Verify that failed selection returns null `run_id` and `retry_of`. An empty retry has a new ID and names the selected actual run in `retry_of`. Missing revisions, diffs and backups are null. Progress must not corrupt JSON.
- Save two matching runs with different failures and a newer run for a different organization. Retry with reordered equivalent filters and no ID. Verify the preview and provider launches include only failures from the newer matching run. Explicitly name the older matching run and verify its distinct failed set. Repeat after a successful matching run and verify a successful no-op without worker launches or writes.
- Retry with no matching history, a nonexistent or mismatched explicit run identifier and then with an unreadable latest matching report. Each attempt fails with a diagnostic identifying the requested selection and problem, launches no provider and publishes no configuration.

## Non-Goals

Implement the commands in agent-flow itself. Bulk operations leave source files in target catalog projects untouched. Embedded cleanup, history migration, PRs, branch synchronization, automatic merges and a live organization rollout are outside this feature. No dependency on the external playground scanner.

## Open Questions

None outstanding.

## Accepted Assumptions / Risks

Bulk configuration intentionally incurs one provider run per prepared project, including dry runs. Audit provides a model-free inventory. Successful projects can be applied even if others fail. External registration alone cannot override embedded discovery.

## High-Level Implementation Notes

Validate the candidate with the same project schema, saved-choice protections and component rules as single-project configuration. Check documentation paths, glob matches and exclusions, required test and design inputs, checklist sections and full document inventory against trunk. Unclassified pages and examples require a mapping or explicit exclusion. Optional globs may match nothing. Distinguish broken configuration requirements from unrelated pre-existing content findings.

Implement 0042 first and build on its shared validation and scope contracts. Ship both features in one release. No intermediate deployment or production observation is required. Reuse catalog resolution, managed clone ownership, provider adapters and configuration validation. Separate worker proposals from coordinator-owned writes. Use the existing per-project storage protections and durable run evidence. Keep CLI help, agent prompts, storage and workspace documentation aligned. Exercise the installed CLI in temporary repositories with controlled Git, provider, clock and filesystem boundaries.

## Acceptance Criteria

- All selected catalog projects receive a traceable result from the correct working trunk, including unregistered projects. The audit runs without agents and detects the mobile regression.
- Bulk configure produces independent proposals with bounded concurrency, validates before application, preserves existing choices and leaves unrelated scopes and source checkouts untouched.
- Dry runs, partial success, stale inputs, backups and failed-only retries behave as described. The operator can account for every target and identify embedded conflicts.

## Review Checklist

- Verify catalog filtering, trunk identity, worker isolation, concurrency and audit determinism.
- Check candidate validation, conflict protection, backup recovery, failure reporting and preservation of existing workflows.
