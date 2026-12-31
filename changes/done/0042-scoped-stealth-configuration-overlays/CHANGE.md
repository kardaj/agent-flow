---
id: 0042-scoped-stealth-configuration-overlays
sequence: 42
slug: scoped-stealth-configuration-overlays
status: done
created_at: 2026-12-15T18:46:23+01:00
started_at: 2026-12-15T21:55:57+01:00
finished_at: 2026-12-17T11:46:43+01:00
branch: config-and-stealth
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Let a developer extend stealth configuration for work in progress without making other checkouts depend on files that exist only on that branch.

## Desired Behavior

A feature checkout can require its own behavior guide and testing checklist while a colleague reviewing the same project on trunk continues to use the shared rules. Switching branches drops the local additions and returning restores them. Once the files land on trunk, the developer can promote the changes deliberately.

Resolve each stealth project from broadest to most specific. Start with the shared project configuration, then apply the named project branch across checkouts, the individual checkout across branches, that checkout and branch together (local), and finally the selected execution. Match exact identities within the selected work home and registered project. A workspace resolves each member independently using its own actual checkout and branch, including reference members. An execution override applies only to its owning execution and member.

Keep only differences in overlays. Merge settings by key within their existing table or component. Replace a supplied scalar or list as a unit. Replace a documentation rule as a whole by its exact path or glob key in its scope, so omitting a previous label removes it. Support explicit removal of inherited settings or rules. Clearing a local override reveals the inherited value. Resolve the merged rules using existing exact-path, glob, containment and validation semantics.

## Critical Contact Surfaces

### public_api

Developers running `configure --scope project|branch|checkout|local|execution` see the target and proposed differences. Default feature work to local. Require explicit selection for shared writes. `config show --effective` explains each value's source, `config diff` shows the selected layer against inheritance and `config clear --scope …` removes just that overlay. `config promote --to project` previews the selected differences, affected contexts and review impact before approval. Invalid selections fail with the missing identity or corrective action. Keep existing unscoped embedded and explicit file selection working. Provide corresponding agent commands or prompt guidance for the same operations.

### configuration

Stealth authors can add, replace and remove inherited entries without copying the base file. Reject malformed, out-of-scope or invalid effective settings before writing. A missing required document or heading identifies the project, checkout, branch, owning layer and path with a remedy. One invalid overlay affects only matching contexts.

### observability

Reviewers can see the effective configuration sources and why a review became stale. A change to an unrelated layer or a provenance-only change leaves otherwise fresh evidence usable.

### external_integrations

Project authors rely on the catalog trunk for promotion and project configuration. Verify the proposed shared result against that remote trunk in isolation. If the branch cannot be resolved, fetched or verified, explain the failure and preserve both layers. Ordinary local reads remain offline.

## Context

Stealth stores one portable configuration per registered remote. Execution bindings already distinguish checkout and branch. Workspace review validates member authorities and checklist headings. A shared mobile configuration derived from a testing branch blocked unrelated reviews because trunk lacked its behavior guide, testing documents and Testing heading.

## Edge Cases

- A detached checkout cannot implicitly select a named branch or local layer. A missing execution, ambiguous member or absent branch must never redirect a write to project scope.
- Retain the current precedence for embedded configurations and explicit external files. Do not silently layer registered overrides onto a separately supplied complete configuration.
- On changed inheritance, revalidate the effective result. Detect concurrent changes between preview and write and require a refreshed preview. Failed validation or cancellation preserves saved settings and evidence.
- Promotion makes selected local differences part of the shared project configuration. Suggest it when the proposed shared configuration validates against freshly fetched catalog trunk. Branch ancestry is irrelevant, including after squash merges. A successful check alone never shares settings. Apply only the differences the operator approves. Offer to retire redundant overrides with approval and preserve unrelated ones.
- Preview all affected workspaces discoverable in the selected work home and the impact on known local gates across checkouts. Distinguish stale, unaffected and unavailable evidence. Explain that gates on other machines are rechecked when used.

## Behavioral Test Scenarios

- Configure a mobile testing branch with BEHAVIORS.md, three nested testing guides and an AGENTS.md Testing checklist. Both brief and implementation review prompts on develop succeed without those files, including from a reference member. The feature review requires the guides and reports a missing one locally.
- With two clones on the same branch, verify branch sharing, checkout isolation, local precedence, branch switching and execution selection. Repeat with two workspace members and check no guidance leaks across them.
- Override one nested setting and a list. Preserve sibling keys and replace the entire list. Replace a labeled guide with an unlabeled reference and verify the prior label disappears. Explicitly remove an inherited component rule and verify it is absent. Clear the override and verify the inherited rule returns. Inspect provenance after each operation.
- Attempt local configuration on detached HEAD, select a nonexistent execution and target an ambiguous workspace member. Verify actionable diagnostics and byte-identical project and broader layers. Load an invalid saved local overlay, verify a matching review fails and verify a different branch and checkout still work.
- With both an embedded file and a registered overlay, verify default discovery selects the embedded file, explicit stealth applies the matching overlay and explicit --config selects only the supplied complete file. Reject an escaping path and an invalid merged checklist without publication.
- Record fresh gates, edit an unrelated override, then change a relevant effective authority. Only the affected evidence becomes stale. Unchanged effective input survives redundant overlay retirement.
- With a required guide missing on trunk, reject promotion. Repeat with an inaccessible trunk and after a competing edit. Once another PR supplies the guide and the candidate validates, suggest sharing even without a merge of this branch. Show the diff, both known affected workspaces, the effect on each local gate and a warning about other machines. Decline and verify no writes. Then approve sharing and separately confirm retirement. Reopen both clones and verify the shared result.

## Non-Goals

Bulk orchestration belongs to 0043. No embedded installation migration, automatic branch merges or source checkout setup changes.

## Open Questions

None outstanding.

## Accepted Assumptions / Risks

Shared rollout remains open until every participating reader and writer, including automation, supports scoped configuration. Follow the [storage guide](../../../docs/storage-modes.md#scoped-stealth-configuration) to verify `--effective` on each installation and the [gate compatibility guidance](../../../docs/gate-records.md#scoped-reader-compatibility) to renew reviews without comparable evidence. Preserve authority and review jobs when migrating legacy groups under [0040](../0040-map-documentation-and-scope-it-to-reviews/CHANGE.md). These are deployment prerequisites. Local implementation requires no live migration or deployment.

The shared configuration must work on the catalog trunk. Older branches can still need scoped adjustments. The approved scope order gives a checkout preference priority over a branch preference where both set the same key.

## High-Level Implementation Notes

Reuse the storage identities, workspace member resolution and existing validator. Keep portable configuration in the external work home and machine-specific bindings in local state. Share one effective resolver across configuration, discovery, docs, prompts, review and gate consumers. Fingerprint relevant resolved inputs without unrelated layers. Preserve repository-wide gates and component semantics. Keep prompts, config help and storage documentation synchronized.

## Acceptance Criteria

- All five scopes resolve consistently across standalone and workspace workflows. Feature configuration defaults to checkout plus branch and never silently edits a broader scope.
- Users can explain, compare, clear and promote overrides safely. Project publication verifies trunk and reports affected workspaces and review impact.
- The mobile regression and isolation scenarios pass through installed CLI tests against disposable repositories. Existing embedded and explicit-config workflows retain their selection behavior.

## Review Checklist

- Verify offline resolution, identity boundaries, project validation and conflict recovery with fake remotes.
- Check effective fingerprints, reference members, component mappings and absence of stealth writes in source trees.
