---
id: 0042-recursive-workspace-clones-agent-catch-up-and-publish-prs
sequence: 42
slug: recursive-workspace-clones-agent-catch-up-and-publish-prs
status: todo
created_at: 2026-12-15T16:17:45+01:00
started_at: 2026-12-15T16:35:53+01:00
finished_at:
branch: small-tweaks
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Make fresh workspace clones usable by Qucit devcontainers and let publishing agents track the GitHub PR for each published branch.

## Desired Behavior

New workspace clones include nested submodules at the revisions recorded by their parent repositories. Agent publication opens a regular, non-draft pull request when the published feature branch has work for catalog trunk and no open PR. The agent learns which PR to follow, even on a retry. A successful push stands if GitHub cannot create the PR.

## Critical Contact Surfaces

- `public_api` — Operators and agents run `agent-flow [agent] workspace create <id>` or `workspace add <id>` with the usual `--repo` and `--reference` selections. Each new member is ready with its submodules. Initialization failure exits nonzero, identifies the member and underlying submodule problem, and rolls back the operation like a failed clone.
- `public_api` — An agent runs `agent-flow agent commit-and-publish` with the existing selectors and optional `--target`. For each eligible published branch, show the repository, branch, created or existing status, PR number and URL. If the PR step alone fails, warn with the affected branch, reason and retry guidance, preserve push results and exit successfully. Other workspace members continue. Existing blocking publication errors still fail the command.
- `external_integrations` — A developer needs Git access to the recursive submodule sources. Missing access or an unavailable revision prevents workspace setup. On GitHub, reviewers see a PR from the published branch to that repository’s configured trunk, with title and description derived from the published commits beyond trunk. Existing open PRs retain their destination, content and draft status. Missing write permission, unavailability or an uncertain create outcome leaves the agent with a warning unless the PR can be confirmed.

## Context

`docs/workspaces.md` (“Local clones” and “Commit and publish”) defines member roles, promotion, remote checks and review holds. Today `workspaces._clone` shares a nonrecursive clone across create and add. `publication.integration_base` already resolves the exact head across the repository and its parent. `Publication.publish` skips branches with no pending push, and the implementation prompt sends already-published work directly to watch.

## Edge Cases

- Apply recursive checkout only to fresh clones. Preserve existing member files during additions and reference promotion. Repositories without submodules behave as before.
- Reuse a single matching open PR even against a different base or fork parent. Closed or merged PRs do not count as open. With no open PR use the catalog repository and trunk, even when GitHub’s default differs. Skip creation for branches without changes to propose.
- Keep pre-push lookup failures and ambiguous destinations blocking. Never create for a held, failed or unverified publication. Apply the same eligibility, clean checkout, head identity and applicable review requirements to PR creation on an already-published head as to a new push.
- Confirm absence before creation. If another actor opens a PR or the response is lost, reconcile against GitHub before reporting success. On uncertainty warn and let a later invocation check again without blindly creating a duplicate.

## Behavioral Test Scenarios

1. Create a workspace and add members through agent and operator commands. Check nested files and pinned revisions in changed and reference clones, ordinary repositories, branch selection and preservation of local edits during promotion.
2. Make a nested dependency inaccessible during create and add. Check diagnostics, cleanup of partial clones and absence of new records or changes to prior membership.
3. Publish a reviewed feature with multiple commits where catalog trunk differs from the default. Check the pushed SHA, non-draft PR head, base and commit-derived text, then compare the reported number and URL with GitHub’s result. Repeat without new commits and verify one PR and no redundant push.
4. Exercise an existing draft against a fork parent, a closed prior PR with new work, an unchanged trunk-equivalent member and a reference. Verify reuse without edits, creation only for eligible work and member-specific reporting.
5. Deny creation for one member and let the next succeed. Confirm successful exit, retained remote heads and an actionable warning. Restore permission and retry on the published head. Simulate a lost response and concurrent creation and verify no duplicate.
6. Exercise failed or ambiguous preflight, a catch-up review hold, stale required review on retry and push rejection. Verify no PR creation for blocked heads. Check operator publication and standalone catch-up never create PRs.

## Non-Goals

No dotfiles or catch-up permission changes, retrofitting existing clones, operator PR automation, new credentials, automatic merging or changes to watch’s event contract.

## Open Questions

None.

## Accepted Assumptions / Risks

Git push and PR creation can succeed independently. A warning can require credentials to be fixed or a PR to be opened manually before tracking can proceed.

## High-Level Implementation Notes

Use `--recurse-submodules` in the shared Git writer. Keep GitHub writes behind the existing adapter boundary and reuse exact-head lookup. Keep the agent-only follow-up separate from push error handling. Follow `docs/prompt-workflow-philosophy.md` on shared mechanical workflows. Update the implementation partial, command help and workspace guide so agents use the publication result, retry missing PRs through the same command and surface warnings before watch.

## Acceptance Criteria

The scenarios pass for single-repository and workspace publication where applicable. Users can start from complete fresh clones, identify each PR or diagnose its absence, and retry safely without another commit. Existing protection, verification, rollback and operator guarantees hold.

## Review Checklist

Apply `docs/testing.md` “Review Checklist”. Use installed CLI calls in disposable projects, local Git fixtures and stateful GitHub fakes. Check remote effects separately from checkout state and CLI output. Verify the rendered implementation prompt in embedded and stealth modes, including the already-published path.
