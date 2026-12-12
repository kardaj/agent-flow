# A documentation map for agent-flow

Discussion draft. This page describes the problems and intended review behavior. Configuration syntax, commands, provider assignments, and rollout are open design decisions.

## What goes wrong today

Agent-flow can register groups of “canonical docs,” apply component guidance, and use a particular section as a test checklist. Its implementation reviewer reads every listed document and checks the change against applicable rules. Registering a roadmap in that inventory invites the reviewer to judge it as enduring guidance. Leaving a module README out can hide the only explanation of a constraint on the changed code. Even an implementation that follows every applicable rule can make a previously accurate guide misleading. [Implementation-review prompt](../agent_flow/assets/templates/prompts/review.md.j2) · [Component scopes](monorepos.md)

We want one inspectable **documentation map** that answers two questions independently. What does this document mean for a reviewer? Which changes make it relevant? Use **current docs** for material that applies today and specific names such as “API contract” or “design standard” when explaining findings. Current examples, procedures, and requirements each carry different expectations.

## Classification and coverage

| Question | Intended meaning |
|---|---|
| What is the subject? | Keep project vocabulary such as architecture, testing, authorization, design, or scheduler. |
| What does it do for its reader? | Use seven roles. A `reference` answers “What can I rely on?” A `standard` sets constraints on how contributors do work. A `guide` helps a reader perform a task. A `usage-example` demonstrates a supported use. A `plan` expresses intended work. A `record` preserves evidence or decisions. An `index` directs readers to the right material. |
| When does it apply? | Use four states: `current`, `proposed`, `transitional`, and `historical`. A current standard is in force. A current behavior reference describes the revision being reviewed. Transitional rules apply under a named compatibility or rollout condition. A supported upgrade procedure can remain current long after release. |
| Does it have a specific workflow job? | A testing guide may contain the selected review checklist. Other pages about testing do not thereby supply checklist items. |

Map files in place, including README files, reStructuredText pages, and explicitly identified contracts or usage examples such as Datastore’s Python scripts. Configuration discovery should propose mappings from paths, indexes, headings, status declarations, and existing settings. Explain the basis of each mapping and expose unmatched documents, intentional exclusions, and competing matches. Project conventions can cover groups of files with exceptions for individual pages or named sections. A directory called `features` can contain both an implemented notification feature and a proposed onboarding flow, as it does in CreatineCoach.

Allow **needs sorting** as an honest inventory outcome. Track mapping coverage independently of cleanup. A reviewer should identify the passage, the question it leaves open, and the smallest clarification or evidence that would resolve it. A known mixture can be intentional: a migration guide often needs both sides of a transition. A problem arises when a reader could mistake a proposal for a current guarantee. A finding unrelated to the change can remain in repository-wide cleanup.

A project can make a reference binding, as xdev does for its behavior contract. Preserve that declaration when selecting it. Authors can write the reference first and then implement the change. At implementation signoff, compare the final behavior to the claim and check that the prose describes conditions and outcomes. A release narrative belongs in a record even when it accurately describes what the team changed. A draft whose implementation has partly landed keeps its declared state until the outstanding adoption question is resolved. Record which conclusions came from inspected content, which came from a family convention, and which still lack evidence. Uninspected files contribute to discovery coverage without creating editorial findings.

A factual error can often be fixed without changing the map. A maintained setup guide that names an obsolete runtime version is still a current guide. Report the stale instruction against the dependency declaration from the same revision. Reserve `needs-sorting` for uncertainty about the document’s purpose or applicability that changes how a reviewer should use it.

Required reading can serve different purposes. SwiftAnalytics explicitly asks contributors to read its draft specification for product intent and its wire protocol for conformance. Supply both with those instructions. Preserve a page’s declared status when mapping a section, and cite adoption evidence for any stronger claim about that section. Protocol fixtures can express accepted and rejected inputs; review a changed fixture against its expected result.

Reuse the behavior reviewer’s question for murky passages: can two reasonable readers reach different conclusions that would change what they do? For instance, one contributor might remove a legacy field while another believes a supported client still needs it. Establish what the page communicates first, then use implementation or rollout evidence to resolve the underlying question. [Behavior-reader prompt](../agent_flow/assets/templates/prompts/review-behaviors.md.j2)

## Scope and document selection

Use the module tree to discover local READMEs and relevant ancestors. Let repositories describe additional relationships to separately located tests, shared code, specifications, or consumers. Explain selection in terms a maintainer can verify. A change to a shared routing file may affect just one API surface. Read the affected behavior to refine candidate documents and allow the reviewer to follow new evidence. Multiple scopes can apply simultaneously.

Use one mapping for a family when its members serve the same purpose. Scope selection to the particular member or section implicated by the change. Follow authored-to-generated relationships to find the editable source and outputs to verify. Follow replacement links on retired pages. Persist exceptions when they change a review decision; a single matched path in a large family should not automatically load its siblings.

Consult a migration inventory that explicitly names the changed source file, even when a manually maintained scope pattern misses it. Show the passage or path that led to the selection so a reviewer can check applicability. Verify path rules against actual changed-file examples at more than one directory depth; a rule that matches some files can still miss its intended nested tests.

BPR’s Tartu scheduler illustrates the consequence. Its implementation README names a parity contract for a test in a separate tree and explains why the migrated scheduler’s high score can differ from the legacy value of 100. A change confined to that test should bring in both the local contract and its parent scheduler guide. A change elsewhere in the scheduler does not automatically implicate Tartu. Similarly, BPR’s external API README connects routes, implementation, tests, and an OpenAPI file. These are document relationships within a service. Declaring a separately flavored agent-flow component for every directory would add unnecessary maintenance.

## Concurrent migrations

Represent each known migration with an identity, affected behavior and consumers, obligations during the transition, evidence needed to retire them, and pointers to the pages or sections that maintain those facts. Permit incomplete entries for known undocumented transitions. A fallback or second implementation can prompt a question about migration intent. Verifying intent requires evidence before it becomes a review rule.

BPR’s vehicle migration ties removals to downstream adoption. Its resource architecture migration defines durable rules, a current slice, and temporary exceptions in the same page. A changed vehicle endpoint can be subject to both migrations. The reviewer should check the compatibility promise and determine whether the architecture rule applies to this endpoint. A stable legacy endpoint can still receive a bug fix. Closing one architecture slice leaves the broader migration open. Keep the slice list in its existing document and reference it from the map so maintainers update it once.

## What changes in review

- **Clarification and brief review.** Surface relevant current guidance, proposed work, and active migration conditions early enough to shape the brief. Identify unresolved decisions and documentation affected by the intended behavior. Preserve the explicitly selected objective and distinguish a proposal from an adopted requirement.
- **Implementation review.** Account for every added or modified document, including relevant untracked files and non-prose examples. Check changed passages against their role, state, scope, and objective. Check affected current docs even when the change touches only code. Consider moves and deletions for lost guidance, stale references, and replacement destinations. Cite the passage and evidence, distinguish a stale guide from a broken implementation, and flag an inappropriate classification when that explains the mismatch.
- **Independent documentation review.** A separate read-only reviewer, potentially Luna, could assess documentation alongside implementation review. Agent-flow would orchestrate it and reconcile findings into one implementation verdict. Reviewers retain their existing non-delegating role. A missing required review or materially unverified obligation must be visible. An unrelated cleanup item should not block readiness.
- **Proposed repository documentation review.** Inspect the full map for missing coverage, discoverability, unclear status, and cleanup opportunities. Recommend improvements to the team.
- **Whole-repository alignment.** Check the coherence of adopted guidance and compare it with implementation evidence. Code can establish observed behavior; a declared contract or unresolved product decision still matters when determining the correction.

## Findings from independent review against existing workflows

| Existing feature | What the documentation map should preserve or improve |
|---|---|
| Configuration and specialist reviews | Read existing named groups with their established meaning. Registering testing guidance can enable the PR test-design pass. Design review distinguishes shared, taste-only, and alignment-only inputs; configuring alignment enables that lens. Show those explicit jobs in the map and preserve their selection rules. Architecture and testing assessments can propose a document or a mapping for the owner to adopt. [External review](external-review.md) · [Design review](design-review.md) · [Architecture review](architecture-review.md) · [Testing review](testing-review.md) |
| Local and PR diff review | Diff review already has an independent documentation pass. Share its classification questions and selection explanations with implementation review. Each invocation still judges its own target: a PR base and head, a local comparison, or the final workspace against a brief. External findings feed the existing owner loop. [External review](external-review.md) |
| Reference validation and behavior review | Keep the whole-repository check for incoming links, headings, images, and supported Python comment references. A page outside the selected module can still link to a removed heading. Reuse that result alongside the semantic assessment: a working link can still send a reader to obsolete guidance. Behavior review already combines a reader verdict with this mechanical check. [Checking documentation references](storage-modes.md#checking-documentation-references-in-a-repository) |
| Gate freshness | An independent pass and the implementation reviewer must judge the same objective and final snapshot. A combined ready verdict requires both results when both are required. Document selection can focus reading while the existing gate continues to fingerprint the full applicable workspace. [Gate records](gate-records.md) |
| Storage and multi-repository work | Keep mappings in the selected embedded or stealth configuration and resolve source paths in the correct checkout. Identify workspace references by member as well as path. Relate cross-repository migrations to declared dependencies, affected members, and the brief’s landing order. Disclose missing member guidance. Keep a single workspace lifecycle and preserve the existing treatment of source documents versus managed workbooks and briefs. [Storage modes](storage-modes.md) · [Workspaces](workspaces.md) |

## Questions to settle before implementation

How should projects record path rules, section overrides, and exceptions with little maintenance? Which relationships can discovery infer reliably, and how should a maintainer correct them? What evidence distinguishes a possible transition from an adopted one? When does the independent pass justify its cost, including for a code-only change? How should coverage, cleanup, and material findings appear in existing human and machine reports? Evaluation should include both a missed stale guide and a false finding against proposed or historical material.
