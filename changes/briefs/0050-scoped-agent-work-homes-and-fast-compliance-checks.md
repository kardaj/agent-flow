---
id: 0050-scoped-agent-work-homes-and-fast-compliance-checks
sequence: 50
slug: scoped-agent-work-homes-and-fast-compliance-checks
status: todo
created_at: 2026-12-18T09:59:28+01:00
started_at: 2026-12-18T12:37:03+01:00
finished_at:
branch: policies-and-compliance
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Let an operator share selected project work through another agent-work home and opt into repository-specific disclosure checks. Keep the same everyday commands and minimize the time users spend waiting for safe delivery.

## Desired Behavior

Operators can keep professional project records in a shared home while coordinating their workspaces from their personal home. They can require independent checks before agent-flow commits or publishes sensitive material, even in an embedded project still preparing to go public. Compliance is off by default. Routing work to a home does not itself require any checks.

### Select storage and policies independently

Use the normalized Git remote identity. Resolve an exact repository route before an organization route, then fall back to the personal home. Route external project registration, portable project and branch configuration, briefs and durable project execution artifacts together. Preserve embedded discovery and files, machine-local overlays, bindings, verification, provider settings and workspace clone roots. Keep workspace records and workspace-wide work in the primary home. Resolve each member's project inputs independently, including references. Never copy private policy material into shared work. Before sharing routed branch overlays, retain brief 0047's [scoped configuration compatibility requirement](../../docs/gate-records.md#scoped-reader-compatibility). Verify that every participating reader and writer, including automation, supports scoped configuration. This prerequisite applies when sharing overlays and is independent of policy support. It does not delay local verification, independent review, PR validation or delivery of 0050.

Present one catalog across homes for discovery, registration, configuration, audits and workspace operations. In routed mode combine `config/repos.toml` from the configured personal home and every distinct configured scoped home. Only when the personal catalog is absent use an existing `~/.config/agent-flow/repos.toml` in its place. A scoped home without a catalog contributes no entries. An explicit `AGENT_FLOW_REPOS_CONFIG` replaces the entire combined catalog, including any fallback. Preserve existing single-home selection without routes. Validate relationships across the effective catalog and reject conflicting declarations before writes. Catalog selection never redirects mandatory policy lookup. Detect existing records a route would strand or duplicate, identify the affected homes and explain how to move the records manually before retrying. Never silently initialize a replacement or move records.

For route activation, check the affected identity in the configured personal home and all currently configured scoped homes, counting each resolved directory once. This extends the [existing home selection rule](../../docs/storage-modes.md#personal-setup) only for configured routing. Do not search removed routes, arbitrary previous stores or temporary overrides outside that set. If a home required for the check is unavailable, stop the affected operation before writing and identify the missing home.

Always combine applicable policies from the configured personal home and selected project home, counting the same home once. A more specific route selects one external store. One policy cannot cancel another, even with identical names. Preserve ordinary storage overrides without letting a temporary home, explicit config, embedded mode, branch protection override or project content disable these checks.

Catalog attribute selectors use optional per-repository string tags such as `tags = ["intended-public"]`. Match a tag by exact membership. An absent tag, omitted list or unlisted repository gives no tag match. Tags never supply or override actual GitHub visibility. Only GitHub.com catalog entries supply tags. Visibility comes from GitHub.com only. When another host requires a visibility decision, treat visibility as unknown and block mandatory checks or warn for advisory checks. Use host-qualified organization or repository selectors for other hosts.

### Configure routes and opt into checks

Read routes and the personal policy root from the existing machine settings file at `~/.config/agent-flow/settings.toml` (respect its existing `AGENT_FLOW_USER_CONFIG` relocation). Use top-level `work_home` or the built-in personal default `~/.local/share/agent-flow/work` when omitted. Each optional `scopes` entry requires a `work_home`. Expand a leading `~/` and require absolute resolved paths. For example, an organization and one repository can have separate homes.

```toml
work_home = "~/Projects/agent-work"

[scopes."github.com/example"]
work_home = "~/Projects/example/playground/agent-work"

[scopes."github.com/example/library"]
work_home = "~/Projects/library-work"
```

For policy lookup always use this personal root plus the route selected from these settings for each relevant identity. Neither `--home` nor `AGENT_FLOW_HOME` replaces these sources. Explicit `--config` and embedded discovery select project configuration only. Keep the existing `agent-flow.toml` marker unchanged.

Each home registers policies in `config/policies.toml`. A missing file in an available home or `policies = []` contributes no checks from that home. Other homes' rules still apply. An unreadable file is an error. For example, this rule covers one named project even before it becomes public and also covers public repositories.

```toml
[[policies]]
name = "Prevent professional disclosure"
repositories = ["example/public-project"]
visibility = ["public"]
events = ["review", "commit", "push"]
enforcement = "blocking"
instructions = "policies/disclosure.md"
forbidden_literals = ["internal.example.com"]
exempt_paths = ["fixtures/**/*.png"]
```

Require a nonempty `name`, an explicit inclusion and at least one check per entry. Use `all = true` or nonempty string lists in `organizations` (owner), `repositories` (owner/name), `visibility` (public, private, internal) or `tags`. The optional `exclude` table uses the same selectors. Checks are `forbidden_literals` and `forbidden_regexes` (string lists) and `instructions` (a Luna instructions file relative to the declaring home). Omitted lists and exclusions contribute nothing. Optional `exempt_paths` is a list of path globs. Default `events` to all three shown above and `enforcement` to `blocking`, with `advisory` as the alternative. Reject malformed entries including empty event selections, unknown events and missing referenced instructions.

For both inclusion and exclusion, accept host-qualified organization selectors (`github.com/example`) and repository selectors (`gitlab.com/example/library`). Resolve abbreviated `example` and `example/library` to GitHub.com only. Match the normalized host as well as the owner or repository path. The same path on another host does not match by abbreviation.

In routed mode, `--home` takes precedence over `AGENT_FLOW_HOME` for fallback storage only. An explicit repository or organization route always wins for matched projects. Neither override adds or replaces a catalog or policy source. Continue to use the configured personal and scoped catalogs unless `AGENT_FLOW_REPOS_CONFIG` explicitly replaces the catalog.

### Check the work at the point of use

Only explicit agent-work configuration activates compliance. With no policies, preserve existing behavior and costs, including ordinary unlisted pushes. With no match, skip compliance work after selection. Resolve visibility only when necessary. Explicit repository selection can protect a private project before visibility changes. Evaluate source and actual publication destinations so a different push URL cannot evade protection. Enforcement covers only invocations of agent-flow installations that understand these policies. Older installations may silently ignore a shared policy. Document how to verify the executable and effective policy selection on each participating machine and automation runner before relying on enforcement.

For each effective push destination independently, resolve its own identity, tags, visibility when needed and routed home. Combine applicable personal and source policies with applicable personal and routed policies for that destination. A source exclusion cannot suppress a destination requirement. Finish validation for every destination before the first push. Existing restrictions on which destinations may be used still apply.

During implementation review, complete required local disclosure checks before any provider can access the candidate. Implementation review and gate recording apply review policies to every workspace member reviewers can inspect, including read-only references. Screen the review target, workbook, copied working files including unchanged context, and the original versions of changed and deleted files at the review base. Standalone `policy check` and publication skip reference members. After local screening, obtain all mandatory Luna content approvals before any independent reviewer, including documentation reviewers, can access the candidate. Advisory assessments may overlap independent review. A blocking failure prevents ready sign-off. Before a commit, check the exact staged candidate including paths, file content and generated message. Preserve staged selection and existing stage-all behavior when empty. Cover merge commits in temporary reconciliation worktrees before their creation, including the resolver's summary. A fast-forward creates no commit. Retain the existing hold after reconciliation advances a branch.

Before any push, check every newly exposed commit and message across all outgoing refs against the actual destination, including already-local commits, merge history and changes subsequently deleted. When no trusted destination baseline exists, cover the full reachable outgoing history or block. Check all writable workspace members before the first push. Never publish reference members. Check generated PR title and body before submission, including retry paths. A PR refusal after a valid push leaves the push intact and reports the remaining step.

For a valid advisory policy, report a finding or incomplete check visibly and continue if all mandatory requirements pass. This includes provider errors, timeouts, malformed results and unsupported content. Never record incomplete checks as successful evidence. A failed or incomplete mandatory check blocks its protected effect. Invalid configuration remains an error.

### Match content and file exemptions

Match forbidden content as case-insensitive literal substrings by default. Treat punctuation literally. Only explicitly marked regular expressions use regex search, with standard Python regular expression syntax and flags. Apply content rules to candidate paths, inspectable text and applicable commit and PR text. Match exemptions against the entire repository-relative path using slash-separated globs. A single star matches within one path segment. A double star as a complete segment matches zero or more segments. Invalid patterns are configuration errors and stop the affected operation before it proceeds.

Only `*` and whole-segment `**` are supported wildcards. Reject question marks, bracket classes, brace expansion, backslash escapes and embedded or longer runs of multiple stars with a configuration error identifying the invalid exemption. Do not silently interpret unsupported glob syntax as literal text.

Inspect text in full. Binary files, unreadable files and anything that cannot be completely inspected block mandatory checks unless explicitly exempted by the applicable policy. Never report a partial scan as a pass.

### Minimize time to safe completion

Capture stable inputs. Run required local disclosure checks before exposing candidate data to providers in these workflows, including subject generation, review and conflict resolution. Only compliance assessment may receive the candidate while mandatory Luna checks are pending. Require successful mandatory Luna content assessments and revalidate the candidate before subject generation, conflict resolution or independent review. Overlap advisory assessments with those providers and start safe remote inspection independently where applicable. Check generated text when available. Start independent work promptly, isolate speculative effects, cancel unnecessary work on failure and defer each protected effect until its own requirements pass. Never rely on undoing an unapproved commit, transmission or push.

Keep Luna approvals specific to the assessed event. Review, commit and push each require their own applicable Luna assessment, even for identical content. On a retry of the same event, reuse successful machine-local evidence only for the exact coverage already proved. Bind it to content, relevant context, policy definitions and instructions, checker identity, operation coverage and destination where relevant. Check uncovered messages and history separately. Revalidate inputs immediately before use. Changed or incomplete evidence cannot authorize an effect. Preserve all existing verification and implementation-review requirements.

## Critical Contact Surfaces

- `configuration` — Operators map host/owner or host/owner/repository to work directories in machine-local settings. No routes means existing single-home storage. Allow a dedicated directory in a Git repository outside the catalog. Reject self-routing, storage inside managed source checkouts including symlink aliases, ambiguous matches and unavailable selected stores with actionable diagnostics.
- `configuration` — Operators explicitly register policies in each home's agent-work configuration. A directory or instructions file alone enables nothing. Each policy identifies its name, repository selectors, events (review, commit, push including PR publication), advisory or blocking enforcement and local forbidden patterns and/or Luna instructions. Repository scope means matching any declared inclusion (all, organization, exact repository, GitHub visibility or catalog attribute), then applying that policy's repository exclusions. Optional repository-relative path exemptions skip only the matching files for that policy. They leave other files, message and PR text checks and all other policies in force. Require explicit exemptions for otherwise unsupported files. Document valid examples, including a disabled setup. Invalid declarations and missing required inputs are errors, never implicit opt-outs.
- `public_api` — Operators run `agent-flow policy explain` in the selected checkout or workspace to see each member's source identity, effective push destinations, homes, applicable rules including destination-only rules, provenance, match reasons, events and enforcement without launching reviewers. Explanation fails with a nonzero exit status for invalid configuration or unresolved required policy selection. If Git cannot determine a push destination, report that diagnostic and still explain available source rules. `agent-flow policy check` runs review policies on the complete proposed change against each checkout's implementation review base, including committed, staged and unstaged changes and non-ignored untracked files as well as the review-base versions of modified and deleted files. Include every writable workspace member and skip references. Leave the index, checkout and remotes unchanged. Show findings and incomplete coverage. Return nonzero on unresolved selection, unavailable required base, required failure or incomplete required coverage. Advisory findings alone allow success.
- `public_api` — Existing discovery and configuration commands use the combined catalog and resolved stores. Implementation review, operator commit, operator and agent catch-up and commit-and-publish retain their existing inputs, eligibility and success handling. Identify blocked members and operations, withhold sign-off or return failure for a blocked action and preserve completed steps and user changes. No compliance bypass through `--force`. Preserve the existing separate reporting of PR follow-up after push.
- `external_integrations` — Operators rely on GitHub visibility and remote history when needed and on independent Luna verdicts when configured. While results are pending the protected action waits. Unknown visibility that could activate a blocking rule, provider failure, timeout, malformed verdict or partial inspection cannot count as approval. Surface the reason and allow retry.
- `observability` — Command diagnostics tell operators the failed stage, a safe policy identifier, affected path or commit where safe, evidence reuse, completed actions and remaining work. Point to the private machine-local record for details. Redact sensitive identifiers and matches. When the command already has an activity log, record sanitized stage progress, reuse and partial publication outcomes there without private policy details. Completed entries remain available after interruption. Standalone commands without an activity destination still provide diagnostics and local records.
- `observability` — Keep detailed findings, prompts and compliance evidence machine-local. Persist completed findings and validation results as work progresses so operators can inspect them after interruption and retries can reuse still-valid evidence. Distinguish confirmed effects from pending or uncertain outcomes. Never infer success from an interrupted step. Keep sensitive matches and policy text out of ordinary logs, shared records, embedded archives, generated messages and PRs.

## Context

[Personal setup](../../docs/storage-modes.md#personal-setup) describes a single selected home and separate local state. [Workspace publication](../../docs/workspaces.md#commit-and-publish) distinguishes operator pushes using Git configuration from catalog-bound publication. Catch-up can create a merge even without pending edits. [Gate records](../../docs/gate-records.md#evidence-for-guarded-completion) explains why embedding private evidence in existing archived sign-off would expose it.

## Edge Cases

- If a potentially protected unlisted push uses multiple URLs, mirror, force, deletion or custom refspecs, establish the exact effects or refuse before pushing. Preserve unaffected Git behavior. Refuse stale approvals if the branch, index, candidate, destination, policy or relevant visibility changes during validation.
- Distinguish an intentionally empty configuration from a broken configured source.
- A later failure may leave validated commits or successful remote writes. Report partial progress, preserve staged and unstaged work and recheck outstanding effects on retry.

## Behavioral Test Scenarios

1. Compare an unchanged installation, routes alone, unregistered policy files and a nonmatching owner. Verify no compliance provider, scan, evidence requirement or unnecessary visibility call. Preserve ordinary unlisted push settings. On a policy-aware installation, use a harmless marker in a disposable checkout to verify the expected rule and home in `policy explain`, refusal by `policy check` and success after removing the marker. Treat an unavailable command or a missing expected rule as a failed compatibility check.
2. Resolve organization, exact override and fallback across SSH and HTTPS identities in a mixed workspace. Include a read-only reference member with its own route and verify that review context uses its routed project inputs. Verify combined discovery, cross-home dependencies, member reads and writes, unchanged embedded paths, workspace records and local state. Exercise duplicate records, conflicting catalogs, missing stores and a symlink into a managed checkout. Verify no replacement writes and recovery after manual relocation.
3. Configure personal and scoped rules with the same name. Exercise exclusions, attributes, private-target and public visibility matches, unavailable visibility, advisory findings and broken required instructions. Compare explanation with actual enforcement under temporary home selection, explicit project configuration, embedded mode and force. Verify each still blocks a mandatory violation. If unknown visibility could activate a blocking rule, verify the protected action stops before any protected write.
4. Put a forbidden marker in an implementation review candidate, an automatically staged file or conflict input. In separate implementation review runs, put the only locally forbidden marker in the target, workbook, unchanged context, original version of a modified or deleted file, or a read-only reference member. Verify with provider stubs that each local refusal prevents provider access and ready sign-off. With an instructions-only mandatory policy, verify a Luna refusal prevents subject generation, conflict resolution and independent review from receiving the candidate. With safe input, hold an advisory assessment pending and observe subject generation and independent review start in separate runs. Reject a bad message or failing verdict without creating a commit, including a merge. Check user edits survive. Hold mandatory Luna assessment pending during an implementation review that requires documentation assessment. Verify neither independent reviewer launches until approval. After a successful review, introduce a blocking rule and verify `agent-flow agent gate mark-clean` refuses the otherwise valid review without writing a clean implementation gate. Standalone `policy check` requires no gate proof.
5. Retry the same review with an identical candidate, reuse its matching approvals, check only outstanding coverage and then mutate content, policy, branch or destination during the run. Verify stale evidence cannot authorize an effect. Exercise an unsupported binary with and without exemption, interruption, provider timeout and malformed output.
6. Publish from a clean checkout with a violation added then removed in an outgoing commit. Exercise a new remote, multiple refs and a failing second workspace member. Verify zero pushes on failed preflight. Retry after correction, reject sensitive generated PR text and verify no PR submission or duplicate push. Inspect shared artifacts for private data.
7. Use disposable local remotes for unlisted pushes with multiple push URLs, mirror, force, deletion and custom refspecs. Compare unconfigured Git behavior with protected runs. Verify every destination and ref effect is covered or all remotes remain unchanged on refusal. Change visibility from private to public during validation and prove the newly applicable blocking rule takes effect before publication. Verify absolute filesystem destinations and `file://` URLs appear as `local` without revealing the remote path, match `all = true` and select no host-specific rule or route. When Git rewrites a stored network remote to a local transport, verify the original source rules still apply.
8. Activate a route with an existing registration in a different configured scope, then with the same registration only in a former temporary home. Verify only the configured conflict blocks activation. Make a required home unavailable and verify the affected operation stops before writes.
9. Run standalone checks with separate violations in committed, staged, unstaged and untracked changes across writable members. Verify ignored untracked files and reference members are skipped and the index stays intact. Exempt a path in one policy and verify a second policy still reports it. Remove the review base and verify incomplete coverage. Contrast standalone coverage with a partially staged commit whose staged version differs from the working copy. Verify a forbidden marker present only in the review-base version of a modified or deleted file blocks the standalone check unless exempted by that policy.

10. Verify the literal `Example.Net` matches `docs.example.net` but misses `ExampleXNet`. Check an explicit regex against matching and nonmatching text. Verify `assets/*.bin` exempts only direct children while `assets/**/*.bin` also covers nested files. Reject invalid expressions and malformed exemptions before the protected action. Exercise unreadable and truncated inputs as well as binary files.

11. Put a forbidden marker only in a filename with harmless contents. Verify local refusal before provider access. In separate safe-input runs, hold a provider open while another required check fails or the user interrupts the command. Observe the pending provider exit, no protected write, no reusable approval from the interrupted work and preserved user changes.

12. Match a private repository tagged `intended-public` while a public visibility selector stays inactive. Remove the tag and verify the tag rule no longer applies. Repeat with no tags and an unlisted repository. Change visibility independently and verify actual public status still selects the visibility rule.
13. Give only the second of two permitted push destinations a routed home with a blocking policy. Verify `policy explain` identifies both destinations and the second destination's rule, declaring home and reason without launching reviewers. Verify a violation there stops both pushes. After correction verify each destination receives only the validated update. Preserve rejection of mismatched destinations in catalog-bound publication.
14. Replay a provider error, timeout and incomplete result for advisory and mandatory rules. Verify a visible warning and continued operation for advisory alone, refusal for mandatory even alongside advisory, and no reuse of an incomplete result.

15. Load the settings and policy examples from disposable homes. Verify tilde expansion and exact-route precedence. Omit events and enforcement and prove blocking at all three stages. Verify relative instructions resolve from the declaring home even when invoked elsewhere. Under each storage override in isolation, verify both personal and routed rules remain effective despite an empty temporary store. Exercise a missing file, an empty list, an unreadable file and entries missing each required field. Check the home marker is unchanged.

16. Give the personal, legacy and two scoped catalogs distinct entries. Verify combined discovery excludes the legacy file while the personal one exists. Remove the personal catalog and verify only its contribution changes. Select an explicit catalog and verify discovery and workspace dependency checks use it alone while required policies from both personal and routed homes still apply.
17. Use identical owner and repository paths on GitHub.com and GitLab.com. Verify abbreviated organization and repository selectors match only GitHub.com, qualified selectors distinguish hosts and exclusions respect the same boundary. Compare explanation and enforcement for equivalent HTTPS and SSH remotes. Verify GitHub tags do not match GitLab and a required GitLab visibility decision fails without using the GitHub result.

18. After a successful review, edit only the referenced Luna instruction file, keeping its path unchanged. Verify the old approval no longer applies. With unchanged instructions and identical content, verify that review approval cannot replace a commit assessment and commit approval cannot replace a push assessment. Show that evidence limited to reviewed content cannot authorize an unchecked commit message, outgoing history or PR text. Reuse only coverage that still matches. Change only the checker's model identity in the test fixture and verify a new assessment is required.
19. Use distinct private markers in policy instructions and matched content. On refusal and advisory continuation, inspect stdout, stderr, activity logs, shared records, embedded archives and generated publication text. Verify neither marker appears and the operator can still diagnose the policy, location and outcome.

20. In routed mode give the environment and CLI overrides different empty project stores and distinct catalogs. With the environment alone and then both overrides, verify registration writes unmatched projects to the environment and CLI stores respectively. Matched projects always use their configured routes. Discovery ignores both temporary catalogs and enforcement still uses configured policies.
21. Reject exemptions such as `file?.txt`, `[ab].txt`, `{a,b}.txt`, a backslash-escaped star, `a**b` and `***`. Verify each identifies the bad pattern before any protected effect. Retain the valid single-star and recursive cases above.

22. Set `events = []` and then `events = ["commit", "unknown"]`. Verify each fails configuration validation before any protected effect, without falling back to defaults or skipping the rule.
23. Put a violation only in a merge's second-parent history and remove it before the merge. Verify publication refuses and the local test remote remains unchanged despite a clean first-parent history and final tree. Repeat against an empty destination with no trusted baseline. Verify full reachable history reveals the violation or incomplete coverage blocks the push. Check the destination remains empty.

24. Interrupt a run after one check completes while a second is pending. Inspect the surviving private record and any existing activity log. Retry and verify only completed, still-valid coverage is reused. Repeat without an activity destination. Simulate a later remote failure after one confirmed push. Verify command diagnostics and existing activity entries distinguish completed, uncertain and outstanding work, the operator can locate private details, and neither public channel reveals private markers.

## Non-Goals

No automatic migration, real account configuration, repository transfer, one-time historical cleanup or public release. No arbitrary policy scripts, Git hooks, enforcement outside agent-flow or blanket control of unrelated provider sessions. No coordinated minimum-version rollout or enforcement by older installations.

## Open Questions

None outstanding.

## Accepted Assumptions / Risks

The operator controls machine settings and trusted work homes. Semantic checks can miss disclosures. Passing checks establishes configured coverage only. Independent remote writes cannot be made atomic across repositories.

## High-Level Implementation Notes

Separate workspace coordination, project storage and policy resolution at the existing storage and catalog boundaries. Share validation across ordinary commits, reconciliation and publication. Keep private evidence separate from portable gates. Use controlled snapshots for provider input and bind writes to the validated inputs.

Follow [Testing](../../docs/testing.md#fakes) with the installed CLI, disposable Git repositories and local remotes, existing provider and GitHub stubs in `tests/fakes.py` and deterministic synchronization for ordering assertions. Model external failures at the adapter boundary. Require no real credentials, network or timing benchmarks.

Keep the general safe concurrency principle in the packaged Judgement Agent's [Engineering Principles](../../docs/engineering-principles.md) and preserve its audience. Synchronize command help, relevant installed prompts and storage, workspace and review guidance. Use fictional examples.

## Acceptance Criteria

- An operator can select shared project storage independently of compliance and inspect cumulative policy selection without changing project files.
- Every covered effect requires current successful mandatory checks. Unconfigured workflows retain existing behavior and no additional compliance workload.
- Deterministic tests demonstrate overlap, safe cancellation, evidence reuse and invalidation, no premature writes or disclosures and recoverable failures across both storage modes and workspaces.

## Review Checklist

- Trace each route and override through discovery, workspace resolution, review, commit, reconciliation, push and PR retry. Check private data boundaries and compatibility with existing gates.
- Verify ordering with observable provider and Git events, including failures, races and partial progress. Check the installed guidance and examples against actual behavior.
