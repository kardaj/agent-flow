# Documentation map

Run `agent-flow agent docs map` in a configured repository to inspect its inventory. Use `agent-flow agent docs map --changed src/routing/test_routes.py` to see candidates and why each applies. Reviewers use the objective, changed behavior and local evidence to narrow these candidates to relevant passages. Several migrations can constrain one change.

## Retiring documents

Choose the destination by the task readers perform there. For example, a database migration standard explains how to order schema changes and application startup across features. A particular release's cutover gate belongs in its active plan. A lasting limitation on recovering data belongs with the affected feature or recovery procedure. Preserve recurring approvals where operators perform the work. Leave completed rollout details and past test results in Git.

The behavior and plan workflows inspect registered sources before retiring them. Move lasting guidance to a maintained section, verify the replacement and repair incoming links. Delete obsolete pages and their exact registrations together. Keep a redirect only for a documented dependency on the old path. Preserve review jobs, globs, exclusions and unrelated settings.

For embedded projects, update the affected entries in `agent-flow.config`. For layered stealth projects, preview and apply removals in the branch overlay, then [promote the changes](storage-modes.md) after merge. If the registration cannot be retired safely, keep the page and report the blocker. Verify the effective map with `agent-flow agent docs map` and check references with `agent-flow agent validate docs`.

## Configuration

In `agent-flow.config`, quote paths and globs relative to the source checkout root. The table supplies the scope.

```toml
[documentation]
"docs/testing.md" = { role = "standard", label = "testing" }
"examples/*.py" = { role = "usage-example" }
"vendor/**/*.md" = { exclude = true }

[test_review]
checklist_path = "docs/testing.md"
checklist_section = "Review Checklist"

[components.routing]
path = "src/routing"
flavor = "python-lib"

[components.routing.documentation]
"src/routing/README.md" = { role = "reference", label = "architecture" }
"docs/migrations/routing-*.md" = { role = "plan" }
```

A `reference` describes observable behavior in present language. A `standard` sets rules, a `guide` explains procedures and a `usage-example` demonstrates a supported interface. A `plan` states intent and the conditions for a transition. A `record` preserves history and an `index` directs readers.

Reviewers infer which parts are proposed, in progress, delivered or historical from each passage, the implementation, tests and other available evidence. The map has no lifecycle field. The status `mapped` describes classification coverage only. A reference can be drafted before implementation. At signoff its claims must match the final revision. For a partial rollout, document delivered behavior in the maintained reference and keep pending steps and retirement conditions in the plan.

A root or component rule can optionally specify how to inspect a document. For example, `"openapi.yaml" = { role = "reference", label = "behavior", format = "openapi" }` uses the managed `openapi-tools-cli` when selected. The only supported format is `openapi`. A rule with `format` requires a `role`. Configuration rejects `format` on exclusions. The format grants no authority and follows the same exact-path precedence and conflicting-glob checks as role and label. Omit it for ordinary inspection. Agent-flow does not infer a format from file names or contents.

Use `list` to discover relevant paths in the local specification and `get` to inspect each selected operation. Check inherited security and parameters, requests, responses, schemas and transitive references. Trace shared changes to affected consumers. If expansion fails, use `--no-resolve-refs` and follow references individually, tracking cycles.

Cite the operations, components and rules you checked. For example, identify the HTTP method and path, the response schema and the inherited security requirement that applies. This structured inspection satisfies the assigned coverage. A path listing alone is insufficient. Disclose equivalent targeted inspection if the CLI is unavailable or insufficient and both local rules and applicable runtime instructions permit fallback. An unresolved required reference prevents signoff.

Each classified entry accepts one optional `label` naming its primary authority within scope. Omit it for supporting context such as a tutorial. Unknown values, arrays and the plural key are invalid.

| Label | Use it for |
|---|---|
| `canonical` | General standing guidance, including adopted contributor procedures |
| `architecture` | Structural constraints or a description of the current system |
| `testing` | Testing practices and requirements. This also supplies the test-design pass on supported diffs and PRs. |
| `design` | Product design guidance within the applicable scope |
| `behavior` | Supported behavior and guarantees, including feature guides that own a contract |

A guide to running architecture review can own the command’s behavior. Its label is `behavior`. Use `architecture` for the system’s own structure. Standalone architecture review receives every registered canonical path regardless of its primary label. It can discover other relevant sources, including role-only context, while inspecting the repository. Explicit jobs such as a checklist section or design lens apply independently of the primary label.

During clarification and brief review, compare the objective with existing guarantees. For an intentional revision, name the affected callers, the new promise and any transition obligations. Flag accidental contradictions. If the evidence leaves intent unresolved, ask the owner for a product decision before treating either the code or the prose as decisive.

Alignment and change reviews check prescriptions against adopted principles and descriptions against evidence. A reference can describe a violation accurately. Preserve applicable guarantees when correcting the underlying implementation. Check the owner of each rule before copying it into another page. In particular, keep entry points useful by linking to maintained guidance and preserving any unique instructions.

Explicit obligations in a brief or active migration still apply. An exact entry replaces all matching glob settings in its scope. Matching globs must agree unless an exact entry resolves the conflict. Repository and component scopes are independent.

Existing `canonical_docs` configurations remain readable before migration. Each scope uses either legacy groups or the map. Mixing both in one scope fails validation even for distinct paths. Different scopes can migrate independently. The map preserves every group in `rules` with a null role and label. Legacy guidance keeps its standing and jobs until migration.

Run `agent-flow agent prompt configure` and follow its instructions to migrate. Read each registered document and identify the primary authority from evidence of adoption. Preserve scope, standing obligations and test-design activation. For overlapping registrations, keep one entry per scope. Group ambiguous cases and possible losses into one owner decision before replacing that configuration. Keep `test_review` and `design_review` jobs in their original tables. For example, a web app can map its design guide with a design label and select the same path under `design_review.alignment.docs`. For embedded and explicit `--config` selections, validate the complete candidate before replacement. For interactive registered stealth edits, [preview a scoped update](storage-modes.md#scoped-stealth-configuration) and approve the preview. Use project scope only for an explicitly shared update verified against catalog trunk. An authorized [catalog run](workspaces.md#catalog-configuration) validates project proposals against trunk and applies each valid result automatically unless `--dry-run` is selected.

Discovery includes Markdown and reStructuredText pages and common source files in `examples`, `example` and `samples` directories. Add an explicit rule for examples elsewhere. An unregistered example is a candidate for classification. When an objective names a component, clarification and brief review include its plans and shared guidance. Packaging metadata changes alone omit usage examples from the candidate set.

Without Git, discovery walks the source checkout, including hidden project directories such as `.github`. It skips version-control metadata, `.venv` and the mypy, Ruff and pytest caches. When a directory cannot be read, the map lists the inspection gap and standalone review reports incomplete coverage alongside confirmed findings.

## JSON interfaces

The map returns `entries` and `limitations`. Each entry names a checkout-relative `path`, its `scope` (`repository` or `component:<id>`, for example `component:routing`), `status`, `role`, `label` (string or null), optional `format` (`openapi` when declared, otherwise omitted), matching `rules` in precedence order, explicit review `jobs` and `selection_reasons` for the supplied change. A map error returns a versioned `error` with a code and message and exits nonzero.

Standalone review groups legacy registrations into one migration finding per configuration. When several scopes need migration, the finding uses repository scope and lists each affected scope alongside its paths. The human report gives one configure command for all mapping repairs.

The standalone agent review returns `schema_version` 1, `status`, `summary` and `reviewer` metadata alongside four lists.

- `coverage` reports each path and scope as `mapped`, `unmapped`, `excluded` or `uninspected`. A mapped document can still need editing.
- `exclusions` gives the path, scope and matching rule.
- `limitations` describes inspection gaps. An incomplete report retains confirmed findings.
- `findings` gives the category, scope, location, evidence, next_action and verification for each issue. Use `migration` for legacy groups and `uncategorized` for uncovered files. A `missing-file` finding has a concrete expected target. A `missing-guidance` finding identifies an unanswered question. Use `content` for inaccurate or misplaced material and `needs-sorting` when ambiguity affects a review decision.

## Reviews

Keep enduring contracts, interfaces, error behavior, operating procedures, limitations and decision rationale in maintained guidance. Keep task progress, open work, session notes, debugging transcripts and one-off verification in briefs or workbooks. A migration plan may track pending steps, compatibility constraints and retirement conditions. When temporary detail obscures a contract, cite the passage and propose a specific cut, move or clarification. Preserve useful precision regardless of length.

The Python backend behavior author checks applicable `behavior` authorities before editing. Before migration, the author checks scoped legacy candidates against the requested behavior and their contents. A missing or unreadable selected source stops authoring until the evidence is available. An unrelated component’s reference does not block the request. Without registered sources, the author can create the first reference at `docs/behaviors.md`. During consolidation, move in-scope service rules from guides to the behavior reference. Preserve registered paths with links to the replacement sections, keep procedures in place and report corrections outside the permitted pages. The independent reader assesses only the frozen draft and supplied review material.

When a plan makes compatibility retirement conditional on consumer adoption, check evidence from downstream deployments or usage reports against the stated threshold. If the checkout cannot establish adoption, identify the missing evidence and keep retirement open. Shipping the replacement alone does not establish that consumers have switched.

Start with the changed module’s README and its parent READMEs. Follow links to replacements, check generated files against their sources and search migration inventories for the affected paths and contracts. A scheduler change can involve a compatibility plan in another directory. Cite each relevant passage and explain why it applies. Keep sibling-specific rules within their module.

If the configured comparison base is unavailable locally, a clean working tree cannot establish which committed files changed. Managed review discloses missing history and falls back to the activation commit when usable. Reviewers supplement the inventory with local history, current sources and workbook evidence. Without a reliable comparison, Verification receives mapped guidance for direct inspection even on a clean checkout. Block signoff if a material requirement remains uncertain or required documentation cannot be inspected.

Before a workspace diff exists, clarification and brief review use the objective to select member and component plans alongside shared guidance. If the objective identifies no member or component, reviewers receive candidates across the workspace.

The independent documentation pass reports inspection completeness separately from readiness. An incomplete inspection produces a combined `blocked` verdict even if the reviewer reports readiness. Resolve the inspection gap and rerun implementation review.

Valid combined assessments exit zero for `ready`, `needs work` and `blocked`. Automation must check the final `## Readiness` section. Only `ready` permits sign-off.

For a complete inspection, the documentation pass reports `ready` with no findings or `needs work` with actionable findings. Managed single-repository reports group these findings under “Documentation and Verification”. Workspace and ad hoc reports use “Documentation”. Each finding shows the location, problem, evidence and correction. Optional advice, unrelated issues and agreed later release checks stay in the narrative. An incomplete inspection still shows known findings.

For single-repository implementation review, if the documentation report is malformed or its complete verdict disagrees with its findings, agent-flow requests one read-only correction using the original evidence. For managed work, the correction repairs Verification while Correctness and Architecture remain valid for the same snapshot. For ad hoc work, the primary implementation assessment remains valid for that snapshot. The command announces repair on stderr and appends the response to the requested transcript. Provider failures skip repair. If repair fails or the corrected report is invalid, the command exits nonzero and withholds sign-off. In a coordinated workspace review, an invalid assessment stops sign-off and requires a fresh workspace run.

In a single repository, all three managed reviewers receive repository-wide guidance even for unrelated changes. Each independently cites applicable instructions and checklist evidence. Verification owns the structured documentation assessment. Ad hoc review retains a primary reviewer and a conditional separate assessment. A component-only map supplies guidance for the selected components. To decide whether Verification must inspect documentation or an ad hoc review requires a separate documentation pass, agent-flow checks for changed documents, selected component guidance and module READMEs, explicit paths and links, and references to changed module names in the selected documents. Relevant reference failures or incomplete discovery also trigger inspection. A repository-wide label alone does not trigger a documentation assessment.

From a configured repository, run `agent-flow documentation-review` for the whole repository or `agent-flow agent documentation-review` for JSON. In a workspace, [select a configured member](workspaces.md#clarify-and-implement) first. A valid report exits zero. Inspect `status` for `clean`, `needs work` or `incomplete`. Failure to produce a valid report exits nonzero. Use `--agent`, `--verbose` and `--output` as for alignment review. Standalone review is read-only and grants no implementation gate credit. Group mapping repairs by configuration and verify representative included and unrelated paths.

Managed implementation review assigns verification to each changed repository even without documentation impact. When documents change or guidance is affected, that role also performs the structured documentation assessment with its existing inspection and correction requirements. All three managed roles use the implementation review model policy, including `AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW` when selected. The standalone documentation command and the separate ad hoc documentation pass retain their Codex Luna policy. See [workspace review](workspaces.md#coordinated-implementation-review) for membership, coordination and timeout behavior. PR documentation review uses the diff base. The managed Verification assessment uses [local reference checks](storage-modes.md#checking-documentation-references-in-a-repository), including links from untouched pages. A pre-existing unrelated issue belongs in the standalone assessment.
