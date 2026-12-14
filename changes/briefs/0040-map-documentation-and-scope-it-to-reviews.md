---
id: 0040-map-documentation-and-scope-it-to-reviews
sequence: 40
slug: map-documentation-and-scope-it-to-reviews
status: todo
created_at: 2026-12-11T16:04:29+01:00
started_at: 2026-12-12T08:24:42+01:00
finished_at:
branch: more-structured-docs
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - external_integrations
---
# Change Brief

## Request

Give agent-flow one inspectable documentation map so reviewers know what each document does, where it applies, and which docs provide canonical guidance. Keep configuration small enough for a maintainer to own.

## Desired Behavior

A reviewer can find the guidance that applies to a change, explain why it applies, and check both the implementation and the affected documents. The map can account for an entire repository while bringing only relevant pages or sections into a change review.

The documentation map is the inventory that agent-flow resolves for a checkout. For each page or section it explains its purpose, when it applies, what changes should bring it into review, and any specific job it performs. The documentation configuration tells agent-flow how to build that inventory from the repository. Running configure migrates the old document configuration to this new standard.

Use one entry format for canonical docs and work documents. Role describes how to read a document. Scope describes where it applies. Each optional label designates the document as canonical guidance on that topic within its scope. A document can carry several labels, such as `architecture` and `testing`; other examples include `design` and `feature`. A mapped entry without labels is fully classified when its role and scope are known. Reviewers can select it by relevance. Configure writes a single format with no separate canonical flag, canonical-doc section, or shorthand.

Put repository-wide entries under `[documentation]` and component entries under `[components.<id>.documentation]`. Each key is a quoted path or glob relative to the source checkout root, including inside component tables. Its value declares a role and optional topic labels. For example:

```toml
[documentation]
"docs/testing.md" = { role = "standard", labels = ["testing"] }
"vendor/**/*.md" = { exclude = true }

[components.routing.documentation]
"src/routing/README.md" = { role = "reference", labels = ["architecture", "testing"] }
"docs/migrations/routing-*.md" = { role = "plan" }
```

Configure migrates each legacy canonical group ID to a label on its registered files in the original scope. A file registered in several groups in that scope gets one entry with their labels. Configure determines its role from the document. The `testing` label preserves the existing effect of registration in the testing group. Review-specific instructions continue to live in the existing root or component `test_review` and `design_review` settings. Resolve checklist paths, selected headings and design lens inputs from those settings when explaining a document’s jobs. Inclusion in a checklist or design lens alone confers no canonical label.

A standalone documentation review reports repository-wide gaps in coverage, unclear applicability, and opportunities to improve guidance. Alignment continues to assess conformance with adopted rules. During implementation review, agent-flow launches an independent documentation reviewer alongside the implementation reviewer whenever a document changes or the map identifies documentation affected by a code change. Codex uses Luna for the documentation pass. Both passes assess the same final revision and contribute to one readiness verdict. The implementation reviewer retains responsibility for tests. Changes with no affected documentation use the single-reviewer path.

Group mapping findings into one actionable handoff per configuration being edited. List the affected findings beneath a single invocation of `agent-flow agent prompt configure`. For an authorized repair the agent reads the prompt once, inspects the group, uses a shared rule where the evidence supports it, applies individual exceptions where needed, and validates the resulting configuration once. Show which findings the verified changes resolve and which still require evidence or an owner decision. Prose edits and product questions keep their own actions. A decision about one finding should not delay independent, supported repairs.

The standalone review distinguishes three coverage findings. An uncategorized document exists and has no applicable classification; name the path and suggest a mapping when the contents support one. A missing file has a concrete expectation, such as a configured path or a link; cite the referring location and check for a move or replacement. Missing guidance means a reader needs an answer that the existing material does not supply; identify the reader, the question, the evidence that it matters, and the places checked. Suggest the smallest useful addition, including a section in an existing page. Respect intentional exclusions and show incomplete inspection separately. During change review, surface these findings when they materially affect the change.

Use role-specific review guidance. A `reference` explains what readers can rely on, a `standard` sets contributor rules, a `guide` gives usable procedures, a `usage-example` demonstrates a supported interface, a `plan` describes intended work and its transition conditions, a `record` preserves events or decisions, and an `index` directs readers to the responsible source. Read the passage, declared scope, and evidence to distinguish shipped, proposed, transitional, and historical claims without requiring a state field on each document. Preserve explicit jobs such as checklists and design-review inputs.

Maintained project docs own the lasting account of how the repository works. Work documents such as plans, briefs, and workbooks can describe both the starting point and the intended change. When part of a plan ships, check that each lasting behavior, constraint, or procedure delivered by that part has an identifiable maintained home at the right scope. A module README may already be that home. If the only account is in a work document, cite the shipped claim and its evidence and name the destination and smallest update. Prefer a link when the maintained account already exists. Keep pending work, temporary rollout obligations, and historical rationale where they serve their readers. Distinguish an intended or locally implemented change from a release that requires external evidence.

Check changed documents and affected current docs, including untouched pages. At implementation signoff, compare the final revision with the brief and with the promises made to readers. A behavior page written before the code can pass. In a current reference, check that the prose describes observable conditions and outcomes; release narration belongs in a record.

Use the configured scope to identify candidates. During review, infer which sections and migration constraints apply from the objective, changed behavior, module structure, links, tests and documented dependencies. Cite the evidence for each selection. Keep these relationships out of TOML. If two plans cover a component and only one names the affected contract, select that one when the evidence supports it. Include both when both constrain the change. Use `needs-sorting` when ambiguity persists after inspection and would change which guidance applies.

An explicit `exclude = true` entry takes the place of classification for an intentionally omitted path or family. Report the exclusion separately and cite the matching rule. Only canonical docs supply standing requirements from the map for alignment and implementation review. An unlabeled standard provides context. If contributors are expected to follow it, documentation review recommends the appropriate label. Explicit obligations in an active brief or migration apply independently.

Use the local reference checker behind `agent-flow agent validate docs` as evidence in standalone, implementation and PR documentation reviews. Check each relevant checkout against the review base when supplied. Include incoming references from untouched files. Preserve source, line, target, reason, kind, `introduced` and `blocking` in the evidence. Report confirmed missing targets as `missing-file` and broken headings as `content`. Investigate advisory literals before reporting defects. Combine duplicate evidence for the same issue. Apply the review's scope and materiality rules to the result. A validator exit of 1 with findings supplies evidence. An unavailable check limits coverage and must be disclosed.

Resolve each scope independently. An exact path replaces all matching glob entries in that scope, including their labels or exclusion. Without an exact entry, coalesce matching globs with identical effective classifications. Conflicting matches make the configuration invalid. Report the scope, affected path and conflicting rules so a maintainer can add an exception or correct the patterns.

## Critical Contact Surfaces

- `public_api` — A maintainer runs `agent-flow agent docs map` in the selected checkout to inspect the resolved inventory as read-only JSON. With `--changed src/routing/scheduler.py`, the command returns candidate documents for that checkout-relative path and explains each selection using the changed path, applicable scope and matching rules. Reviewers refine those candidates using repository evidence and cite the relevant sections. Invalid paths or conflicting mappings return a nonzero exit with a structured diagnostic. Incomplete discovery identifies the affected sources and limitations.

- `public_api` — From a configured checkout, a maintainer runs `agent-flow documentation-review` without a target or diff to assess the selected repository, including unmapped files before migration. It prints a human summary of the verdict, findings, coverage, exclusions and limitations. Automation runs `agent-flow agent documentation-review` for one validated JSON report on stdout. Both commands follow standalone alignment review options and failure conventions. A valid report exits zero regardless of verdict. Launch failures and missing or invalid results exit nonzero with a diagnostic for humans or a versioned JSON error for agents. The review is read-only and grants no implementation gate. Users can inspect the resolved map and see why a changed path selects particular pages or sections across brief, implementation and diff review.
- `configuration` — A maintainer runs configure to migrate or repair the selected config. Registered paths, scopes, test-design activation, checklist sections and design lenses survive migration. Old configurations remain readable before configure runs. Repeat configure preserves effective choices. Maintainers see the affected scope for invalid paths, conflicting mappings or incomplete discovery and retain a usable prior config on migration failure. Embedded, stealth, component and workspace users keep their existing storage and checkout-relative path rules.
- `external_integrations` — The developer submitting a change receives one implementation verdict for the full workspace. If a required reviewer is unavailable, fails, returns an incomplete assessment or reviews a stale snapshot, the developer sees which pass needs another run and cannot record readiness. Standalone and external PR reviews provide feedback without granting local gate credit.

## Context

Today implementation review reads registered document groups. Alignment has a document-coherence reviewer, diff review has a documentation pass, and the behavior authoring loop has an independent reader. Root and component configuration already assign operational jobs to specific documents and sections. The two documentation-map experiments covered three GitHub owners; the second tested review-context selection and found that directory matching alone missed a migration constraint cited directly in a document.

## Edge Cases

Multiple migrations may apply to one change. A migration can have durable standards, a current slice, and temporary exceptions on one page. Known undocumented transitions may be recorded with an open question. Partial implementation alone cannot promote a draft.

Use `needs-sorting` when uncertainty about purpose or applicability changes a review decision. Separate a genuinely unclear passage from missing inspection, a clearly labeled mixed page, and a factual error in an otherwise current guide. Track mapping coverage separately from editorial cleanup.

On an unmigrated repository, show one migration finding and distinguish registered files from uncovered candidates. On a repository without a map, group the initial inventory so a missing family rule does not produce hundreds of identical findings. Follow generated-source, replacement and cross-directory relationships. Use changed behavior to refine candidates from shared files. Review moved or removed pages for lost guidance and incoming references, including from outside the selected module.

## Behavioral Test Scenarios

- Map `docs/features/*.md` as a reference labeled `feature` and `docs/features/upcoming.md` as a plan. The exact entry yields an unlabeled plan while its siblings retain the label. Identical overlapping globs yield one entry per path in that scope. Conflicting globs without an exact exception fail with both patterns and the affected path. A component mapping for the same file resolves independently.
- Inspect the map before and after filtering by `--changed src/routing/scheduler.py`. The full inventory includes sibling components and explains the testing checklist job. The filtered result includes applicable shared and routing guidance, identifies the matching scope for each candidate and omits unrelated sibling guidance. A changed document without a mapping remains visible as unmapped.

- Rename a heading linked from an untouched README. Both change reviews cite the incoming link and broken anchor. An unrelated pre-existing broken link appears in standalone review and leaves change readiness unaffected. A literal naming a generated example alone produces no defect. An unavailable scan yields incomplete standalone coverage.
- Run both standalone entry points. Valid `clean`, `needs work` and `incomplete` reports exit zero, including a report with confirmed missing files. Provider launch failure or missing or invalid final output exits nonzero with a human diagnostic or versioned agent error as appropriate.

- An unlabeled standard recommends a naming convention. Neither alignment nor implementation review flags a deviation solely on that basis. When adoption is evident, documentation review suggests a label. After labeling, both reviews enforce the applicable rule. An explicit requirement in the active brief applies even before labeling.
- A file matching `vendor/**/*.md` appears in exclusions with its rule. A separate unmapped guide outside that family still produces a coverage finding.

- A component README is a reference labeled `architecture` and `testing`. An active re-architecture plan in the same scope has role `plan` and no labels. For an affected architecture change, select both, use the README for standing guidance, and use the plan for the transition. A testing review can find the same README by its testing label. The documentation review accepts the plan as mapped and checks whether shipped behavior has a canonical home.

- A rollout plan is halfway complete. One delivered caller-visible rule appears only in the plan, another is already documented in the module reference, and the next phase depends on consumer adoption. Flag only the missing lasting rule for incorporation into the module reference, cite the existing home for the second, and preserve the outstanding condition in the plan. At implementation signoff use the final revision for the delivered slice; during repository documentation review find the same gap even without an active brief.

- Run standalone documentation review on the selected repository without a diff. The human report summarizes coverage, limitations and grouped actions; the agent-facing structured result distinguishes complete with no findings, complete with findings, and incomplete. Failed inspection cannot yield a clean verdict.
- Before a diff exists, clarification and brief review use the objective, named modules, affected behavior and active migrations to select candidate guidance. A proposal to remove a legacy vehicle field surfaces its consumer compatibility condition. Implementation review refines that context against the actual changed behavior and files.

- A change confined to a Tartu scheduler test selects its implementation README, parent scheduler guidance, and applicable test instructions. A sibling scheduler test omits the Tartu-specific parity contract.
- Changing a truck-group projection implicated by two migrations supplies both the architecture slice and the vehicle compatibility inventory. Report the evidence needed to retire compatibility when it cannot be verified in the checkout.
- A wire-contract change supplies the required draft for product intent and the normative protocol for conformance. Editing one rejected fixture selects that fixture with its expected outcome.
- A setup guide with an obsolete runtime version yields an actionable freshness finding. The guide retains its current classification.
- A code-only change can make a module README or library usage example stale. An unrelated proposed feature does not create an implementation defect.
- Run diff review on a PR whose base-to-head change alters a public loader without editing its usage example. Its documentation pass receives the affected example with the selection reason, checks the head against the example, and reports a stale public call if confirmed. A packaging-only PR omits that example. The report follows the existing PR review and publication workflow.
- A new module README missed by the mapping rules, a configured guide that was moved, and an active migration with no documented retirement condition produce distinct findings. A deliberately excluded family and a repository that uses a different filename for adequate guidance produce no coverage finding on those grounds.
- One review finds three unmapped examples covered by the same convention, a stale guide and an undocumented migration condition. Its report gives one configure handoff covering all three examples, one passage to edit, and one question for the migration owner. After authorized repair, verification accounts for each example, checks an unrelated change remains outside the rule, and leaves the unanswered question open.
- A review-only request concerning an unmapped loader example returns a finding with its proposed classification, evidence, and the literal next command `agent-flow agent prompt configure`. For an authorized repair, the current agent follows that prompt, applies the family rule in the selected configuration, validates it, and shows selection for the loader change and omission for an unrelated packaging change. A repeated review clears the resolved finding. A stale guide directs the agent to edit the passage; a missing retirement condition directs it to the owner with a specific question.
- Before and after migration, a component testing checklist and a design-alignment input retain their existing jobs. Repeating configure produces the same effective map. Failed migration leaves the previous configuration usable. A stealth migration writes the external config and leaves the source checkout free of workflow setup changes.
- Exercise both a code-only change with affected docs and a change without any documentation impact. Verify the extra pass runs only for the former. A provider failure or workspace change between passes prevents recording a clean combined result.

## Non-Goals

Changing the surveyed repositories, reorganizing their directories, or making production behavior depend on access to their private GitHub data.

## Open Questions

None outstanding.

## Accepted Assumptions / Risks

Reviewers can judge a reference as current even when a passage needs correction. Code evidence can establish what the checkout does; deployed consumer adoption can require evidence unavailable in the checkout. The finding should identify that limit. A map selects review inputs and does not narrow the existing gate fingerprint.

## High-Level Implementation Notes

Agent-flow orchestrates independent read-only passes through the configured provider against the same target and final snapshot. Follow the standalone review conventions for provider selection, transcripts, error reporting and reviewer metadata.

The map command returns `entries` and `limitations`. Each entry includes the following fields where applicable.

- `path` and `scope` identify the resolved file and its repository or component context.
- `status` uses the coverage vocabulary below.
- `role` and `labels` give the effective classification.
- `rules` identifies the matching configuration keys and which took precedence.
- `jobs` describes applicable review obligations, including checklist sections and design lenses.
- `selection_reasons` explains inclusion for the supplied changed path.

The standalone documentation review returns one agent report with these fields.

- `schema_version` is 1.
- `status` is `clean` for complete inspection without findings, `needs work` for complete inspection with findings and `incomplete` whenever inspection falls short. Retain confirmed findings in partial reports.
- `summary` gives the human-readable outcome.
- `reviewer` contains the usual standalone reviewer metadata.
- `findings` lists objects with these fields.
  - `category` is one of `uncategorized`, `missing-file`, `missing-guidance`, `migration` (legacy configuration), `content` (inaccurate or role-inconsistent material) or `needs-sorting`.
  - `scope` identifies the repository or component.
  - `location` identifies the affected path or passage.
  - `evidence` explains the finding.
  - `next_action` identifies the repair or decision needed.
  - `verification` gives an example of how to confirm the resolution.
- `coverage` lists paths by scope with status `mapped`, `unmapped`, `excluded` or `uninspected`. A mapped document can have content or sorting findings.
- `exclusions` lists excluded paths or patterns and their matching rules.
- `limitations` identifies affected sources and what could not be verified.

Share the classification rubric between the rendered configure and documentation-review prompts. Reuse configuration help, existing reference validation, owner repair and review workflows. Preserve existing behavior authoring and specialist assessments. Show evidence, next action, and a verification example with each actionable finding. The configure prompt returns instructions for the current session; the review itself performs no repair. Use throwaway repository fixtures, installed CLI entry points and fake providers for deterministic tests.

## Acceptance Criteria

The configuration help, configure prompt and user guides for repository, component and review configuration show the path-keyed format, explain how to migrate legacy groups, and show how an existing checklist or design lens uses a mapped file. Update `docs/documentation-map-discussion.md` to distinguish historical rationale from the adopted configuration, commands, provider choices and migration workflow.

A maintainer can inspect, migrate and repair a map in place, explain why a relevant document was selected, and distinguish migration, coverage, content and product-decision findings. The implementation and PR review contexts select changed docs and affected guidance with evidence. Repository-wide review can identify unrelated cleanup without blocking change readiness. The scenarios above pass without access to the surveyed repositories.

## Review Checklist

Trace a mapping finding from the read-only report through the named configure prompt and verified repair. Check both positive and negative selection, continuity of legacy workflow jobs, conditional independent review, failure visibility and freshness of the single implementation verdict.
