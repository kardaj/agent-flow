---
id: 0044-recursive-workspace-clones-agent-catch-up-and-publish-prs
sequence: 44
slug: recursive-workspace-clones-agent-catch-up-and-publish-prs
status: done
created_at: 2026-12-15T16:17:45+01:00
started_at: 2026-12-15T16:35:53+01:00
finished_at: 2026-12-16T06:45:17+01:00
branch: small-tweaks
project_flavor: python-lib
contact_surfaces:
  - public_api
  - observability
  - external_integrations
---
# Change Brief

## Request

Make fresh workspace clones usable by projects with nested devcontainer dependencies and let publishing agents track the GitHub PR for each published branch.

## Desired Behavior

New workspace clones include nested submodules at the revisions recorded by their parent repositories. During an active implementation, agent publication opens a regular, non-draft pull request when the published feature branch has work for catalog trunk and no open PR. The agent learns which PR to follow, even on a retry. A successful push stands if GitHub cannot create the PR.

## Critical Contact Surfaces

- `public_api` — Operators and agents run `agent-flow [agent] workspace create <id>` or `workspace add <id>` with the usual `--repo` and `--reference` selections. Each new member is ready with its submodules. Initialization failure exits nonzero, identifies the member and underlying submodule problem, and rolls back the operation like a failed clone.
- `public_api` — An agent runs `agent-flow agent commit-and-publish` with the existing selectors and optional `--target`. For each confirmed PR, show the repository, branch, created or existing status, PR number and URL. If the PR step alone fails, warn with the affected branch, reason and retry guidance, preserve push results and exit successfully. Other workspace members continue. Normal skips need no PR warning or extra diagnostic. Preserve routine status messages, including the no-change message when the tree comparison skips creation. Blocked pushes retain their existing diagnostics and exit behavior. A failed or uncertain PR operation, including an inability to confirm safe trunk fallback after a PR closes, warrants the retry warning.
- `external_integrations` — A developer needs Git access to the recursive submodule sources. Missing access or an unavailable revision prevents workspace setup. On GitHub, reviewers see a PR from the published branch to that repository’s configured trunk, with title and description derived from the published commits beyond trunk. Existing open PRs retain their destination, content and draft status. Missing write permission, unavailability or an uncertain create outcome leaves the agent with a warning unless the PR can be confirmed.

- `observability` — An operator reading publication activity in the managed workbook or beside an ad hoc target can distinguish a successful push from an unconfirmed PR. Confirmed PRs include status, number and URL. A PR warning identifies the repository, branch, reason and retry guidance. If activity logging fails, the command still displays the publication result and warns about the logging failure.

## Context

`docs/workspaces.md` (“Local clones” and “Commit and publish”) defines member roles, promotion, remote checks and review holds. Today `workspaces._clone` shares a nonrecursive clone across create and add. `publication.integration_base` already resolves the exact head across the repository and its parent. `Publication.publish` skips branches with no pending push, and the implementation prompt sends already-published work directly to watch.

## Edge Cases

- Apply recursive checkout only to fresh clones. Preserve existing member files during additions and reference promotion. Repositories without submodules behave as before.
- Reuse a single matching open PR even against a different base or fork parent. Closed or merged PRs do not count as open. With no open PR use the catalog repository and trunk, even when GitHub’s default differs. Skip creation for branches without changes to propose.
- Automatic creation requires a fresh implementation review and the current managed brief or, when no managed brief is active, an explicitly supplied ad hoc implementation target. Preserve the existing publication rule that the managed brief’s review governs both push and PR creation even if a different objective guides conflict resolution. Standalone agent publication means there is neither an active managed brief nor an explicit ad hoc target. It never creates a PR. Preserve existing push eligibility and existing PR reporting. A stale prior review record still blocks a pending push, even when the caller omits the target. An already-published standalone head with nothing to push requires no new review. Keep pre-push lookup failures and ambiguous destinations blocking. Never create for a held, failed or unverified publication. Apply the same eligibility, clean checkout, head identity and applicable review requirements to PR creation on an already-published head as to a new push.
- Confirm absence before creation. If another actor opens a PR or the response is lost, reconcile against GitHub before reporting success. On uncertainty warn and let a later invocation check again without blindly creating a duplicate.

## Behavioral Test Scenarios

1. Create a workspace and add members through agent and operator commands. Check nested files and pinned revisions in changed and reference clones, ordinary repositories, branch selection and preservation of local edits during promotion.
2. Make a nested dependency inaccessible during create and add. Check diagnostics, cleanup of partial clones and absence of new records or changes to prior membership.
3. Publish a reviewed feature with multiple commits where catalog trunk differs from the default. Check the pushed SHA, non-draft PR head, base and commit-derived text, then compare the reported number and URL with GitHub’s result. Repeat without new commits and verify one PR and no redundant push.
4. Exercise an existing draft against a fork parent, a closed prior PR with new work, an unchanged trunk-equivalent member and a reference. Verify reuse without edits, creation only for eligible work and member-specific reporting.
5. Deny creation for one member and let the next succeed. Confirm successful exit, retained remote heads and an actionable warning. Check that the warning and confirmed PR details appear in managed and ad hoc publication activity. Restore permission and retry on the published head. Simulate a lost response and concurrent creation and verify no duplicate.
6. In embedded and stealth implementation prompts, verify that failed or stale local checks forbid both publication and PR retries even with fresh review, so the agent makes no call that could create a PR until checks pass for the current work. Local verification belongs to the agent. The CLI enforces review freshness without a separate verification record. Exercise failed or ambiguous preflight, a catch-up review hold, stale required review on retry and push rejection. Verify no PR creation for blocked heads. Check operator publication, standalone agent pushes and retries, and standalone catch-up never create PRs. Verify an explicitly supplied, freshly reviewed ad hoc implementation target permits creation without an active managed brief. With both present, verify that only the managed review permits publication.

## Non-Goals

No dotfiles or catch-up permission changes, retrofitting existing clones, operator PR automation, new credentials, automatic merging or changes to watch’s event contract.

## Open Questions

None.

## Accepted Assumptions / Risks

Git push and PR creation can succeed independently. A warning can require credentials to be fixed or a PR to be opened manually before tracking can proceed.

## High-Level Implementation Notes

Use `--recurse-submodules` in the shared Git writer. Keep GitHub writes behind the existing adapter boundary and reuse exact-head lookup. Keep the agent-only follow-up separate from push error handling. Follow [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) on shared mechanical workflows. Update the implementation partial, command help and workspace guide so agents use the publication result, retry missing PRs through the same command and surface warnings before watch.

## Acceptance Criteria

The scenarios pass for single-repository and workspace publication where applicable. Users can start from complete fresh clones, identify confirmed PRs and diagnose failed or uncertain PR operations, and retry safely without another commit. Existing protection, verification, rollback and operator guarantees hold.

## Review Checklist

Apply `docs/testing.md` “Review Checklist”. Use installed CLI calls in disposable projects, local Git fixtures and stateful GitHub fakes. Check remote effects separately from checkout state and CLI output. Verify the rendered implementation prompt in embedded and stealth modes, including the already-published path.
