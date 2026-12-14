# Documentation map

Run `agent-flow agent docs map` in a configured repository to inspect its inventory. Use `agent-flow agent docs map --changed src/routing/test_routes.py` to see candidates and why each applies. Reviewers use the objective, changed behavior and local evidence to narrow these candidates to relevant passages. Several migrations can constrain one change.

## Configuration

In `agent-flow.config`, quote paths and globs relative to the source checkout root. The table supplies the scope.

```toml
[documentation]
"docs/testing.md" = { role = "standard", labels = ["testing"] }
"examples/*.py" = { role = "usage-example" }
"vendor/**/*.md" = { exclude = true }

[test_review]
checklist_path = "docs/testing.md"
checklist_section = "Review Checklist"

[components.routing]
path = "src/routing"
flavor = "python-lib"

[components.routing.documentation]
"src/routing/README.md" = { role = "reference", labels = ["architecture", "testing"] }
"docs/migrations/routing-*.md" = { role = "plan" }
```

A `reference` describes observable behavior in present language. A `standard` sets rules, a `guide` explains procedures and a `usage-example` demonstrates a supported interface. A `plan` states intent and the conditions for a transition. A `record` preserves history and an `index` directs readers.

Reviewers infer which parts are proposed, in progress, delivered or historical from each passage, the implementation, tests and other available evidence. The map has no lifecycle field. The status `mapped` describes classification coverage only. A reference can be drafted before implementation. At signoff its claims must match the final revision. For a partial rollout, document delivered behavior in the maintained reference and keep pending steps and retirement conditions in the plan.

Each label designates canonical guidance for one topic. Unlabeled documents supply context. Explicit obligations in a brief or active migration still apply. An exact entry replaces all matching glob settings in its scope. Matching globs must agree unless an exact entry resolves the conflict. Repository and component scopes are independent.

Existing `canonical_docs` configurations remain readable before migration. The map shows each registration with its original group labels and a null role. Preserve those labels during migration even if the document describes a plan.

Run `agent-flow agent prompt configure` and follow its instructions to migrate. Convert each legacy `canonical_docs.<id>.paths` list into entries with the group ID as a label. Combine labels for repeated files in the same scope and choose roles by reading the content. Keep `test_review` and `design_review` jobs in their original tables. For example, a web app can map its design guide with a design label and select the same path under `design_review.alignment.docs`. Validate the candidate before replacement. In stealth mode edit the external configuration.

Discovery includes Markdown and reStructuredText pages and common source files in `examples`, `example` and `samples` directories. Add an explicit rule for examples elsewhere. An unregistered example is a candidate for classification. When an objective names a component, clarification and brief review include its plans and shared guidance. Packaging metadata changes alone omit usage examples from the candidate set.

Without Git, discovery walks the source checkout, including hidden project directories such as `.github`. It skips version-control metadata, `.venv` and the mypy, Ruff and pytest caches. When a directory cannot be read, the map lists the inspection gap and standalone review reports incomplete coverage alongside confirmed findings.

## JSON interfaces

The map returns `entries` and `limitations`. Each entry names a checkout-relative `path`, its `scope` (`repository` or `component:<id>`, for example `component:routing`), `status`, `role`, `labels`, matching `rules` in precedence order, explicit review `jobs` and `selection_reasons` for the supplied change. A legacy registration retains its labels and has a null role until classification. A map error returns a versioned `error` with a code and message and exits nonzero.

Standalone review groups legacy registrations into one migration finding per configuration. When several scopes need migration, the finding uses repository scope and lists each affected scope alongside its paths. The human report gives one configure command for all mapping repairs.

The standalone agent review returns `schema_version` 1, `status`, `summary` and `reviewer` metadata alongside four lists.

- `coverage` reports each path and scope as `mapped`, `unmapped`, `excluded` or `uninspected`. A mapped document can still need editing.
- `exclusions` gives the path, scope and matching rule.
- `limitations` describes inspection gaps. An incomplete report retains confirmed findings.
- `findings` gives the category, scope, location, evidence, next_action and verification for each issue. Use `migration` for legacy groups and `uncategorized` for uncovered files. A `missing-file` finding has a concrete expected target. A `missing-guidance` finding identifies an unanswered question. Use `content` for inaccurate or misplaced material and `needs-sorting` when ambiguity affects a review decision.

## Reviews

When a plan makes compatibility retirement conditional on consumer adoption, check evidence from downstream deployments or usage reports against the stated threshold. If the checkout cannot establish adoption, identify the missing evidence and keep retirement open. Shipping the replacement alone does not establish that consumers have switched.

Start with the changed module’s README and its parent READMEs. Follow links to replacements, check generated files against their sources and search migration inventories for the affected paths and contracts. A scheduler change can involve a compatibility plan in another directory. Cite each relevant passage and explain why it applies. Keep sibling-specific rules within their module.

If the configured comparison base is unavailable locally, a clean working tree cannot establish which committed files changed. The combined review reports the missing base and blocks signoff until the comparison can run.

Before a workspace diff exists, clarification and brief review use the objective to select member and component plans alongside shared guidance. If the objective identifies no member or component, reviewers receive candidates across the workspace.

The independent documentation pass reports inspection completeness separately from readiness. An incomplete inspection blocks the combined verdict even if the reviewer reports readiness. Resolve the inspection gap and rerun implementation review.

Configured repository-wide guidance goes to the implementation reviewer even for unrelated changes. A component-only map supplies guidance for the selected components. To decide whether to launch the extra pass, agent-flow checks for changed documents, selected component guidance and module READMEs, explicit paths and links, and references to changed module names in the selected documents. Relevant reference failures or incomplete discovery also trigger inspection. A repository-wide label alone does not trigger a second reviewer.

From a configured repository, run `agent-flow documentation-review` for the whole repository or `agent-flow agent documentation-review` for JSON. In a workspace, [select a configured member](workspaces.md#clarify-and-implement) first. A valid report exits zero. Inspect `status` for `clean`, `needs work` or `incomplete`. Failure to produce a valid report exits nonzero. Use `--agent`, `--verbose` and `--output` as for alignment review. Standalone review is read-only and grants no implementation gate credit. Group mapping repairs by configuration and verify representative included and unrelated paths.

Implementation review adds an independent documentation pass when documents change or guidance is affected. Codex uses Luna for that pass. The implementation reviewer checks tests. Both passes must be ready on the same snapshot. Use the combined review agent ID for the implementation gate. PR documentation review uses the diff base. All three reviews use [local reference checks](storage-modes.md#checking-documentation-references-in-a-repository), including links from untouched pages. A pre-existing unrelated issue belongs in the standalone assessment.
