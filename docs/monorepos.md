# Repository workflows with component context

A nonempty `[components]` table adds package context to one repository-wide workflow. Briefs, current work, workbooks, executions, provider policies and quality gates remain repository-wide. An absent or empty table retains single-project behavior. Component roots provide context rather than exclusive file ownership; a package at `.` can coexist with nested packages. Impact comes from the request, documentation and code, including shared files and consequences outside initially named components. Component configuration has no dependency graph, file-ownership map or build orchestrator. The [workspace catalog](workspaces.md) holds declared relationships between repositories.

## Configuration

Declare components inline in the selected `agent-flow.config`:

```toml
[components.sdk]
path = "."
flavor = "swift-lib"

[components.server]
path = "server"
flavor = "typescript-backend"

[components.cli]
path = "cli"
flavor = "python-cli"

[components.cli.documentation]
"cli/ARCHITECTURE.md" = { role = "reference", labels = ["architecture"] }
"cli/TESTING.md" = { role = "standard", labels = ["testing"] }

[components.cli.test_review]
checklist_path = "cli/TESTING.md"
checklist_section = "Scenarios"
```

Each component has a stable, nonempty ID and required `path` and `flavor` strings. Paths name existing directories inside the source checkout. All documentation and checklist references are source-checkout-relative, including when the selected configuration lives in a stealth work repository. Absolute paths, traversal, escaping symlinks, missing package roots or legacy canonical paths, missing checklists, invalid checklist sections, unsupported flavors and unknown component settings produce component-qualified diagnostics before launch or workflow mutation. A missing exact path in a documentation map remains in the inventory so a reviewer can check for a move or replacement. The map lists it as a limitation, local reference validation fails and standalone review reports a `missing-file` finding. Existing flavors are accepted alongside `swift-lib`, `typescript-backend` and `python-cli`; the new flavors also support first-run single-project selection. Adding components does not require changing an initialized project's root flavor.

Root `[documentation]` and `[test_review]` settings provide shared guidance. Component settings reuse the same [documentation map](documentation-map.md), `test_review.checklist_path` and optional `test_review.checklist_section` fields. Root and component documentation layers are independently optional; either, both or neither can be present. Files remain in their natural locations and are never generated to fill omitted scopes. Local rules supplement shared rules; material conflicts are reported rather than silently overridden. Each scope resolves its own paths and globs. A label used in both the root and a component identifies separate guidance in each scope. Applicable existing ancestor `AGENTS.md` instructions are read without installing package instructions.

Testing-review instruction inventories also discover nested `AGENTS.md` files beneath each component root. Nested rules retain their directory applicability and are not promoted to component-wide rules. Discovery stops at other declared component roots, so a package at `.` does not absorb a nested package's instructions; the nested component still inherits its actual ancestor instructions. Discovery does not follow directory symlinks or admit instruction targets outside the checkout. Generated metadata/dependency directories `.git`, `.venv`, `node_modules`, `.build` and `__pycache__` are skipped during descent; an explicitly declared component root is itself inspected even if its directory has one of those names. Unreadable traversal is an error rather than silently complete coverage.

Repository settings own workflow storage, provider selection and review policy. Package configuration files and automatic recursive configuration merging are not supported. Component declaration order determines inspection order and the first-appearance order of combined flavor-default contact surfaces. An explicit root `[surfaces].enabled` list retains its exact valid selection and ordering under the normal preference rules. Briefs select only the available surfaces whose contracts actually change. A root project flavor does not replace component guidance in a component-aware workflow.

Discovery and status expose component IDs, roots and flavors. `agent paths` retains the repository workflow paths and adds source paths under `component:<id>` keys. Invocations from nested package directories discover the same selected repository configuration and lifecycle workspace. An `agent-flow.config` placed inside such a checkout does not select a separate workflow there.

## Briefs and implementation

Shared brief sections describe the request, complete desired behavior, cross-component contact-surface contracts, end-to-end scenarios, repository-wide acceptance criteria, non-goals, questions and assumptions. `Component Changes` contains a `### <configured component ID>` subsection only for affected components, describing local behavior, compatibility, acceptance criteria and focused verification. Unknown subsection IDs fail brief validation. Relevant unchanged components receive short impact notes; unrelated components need no placeholders. A repository-only change can omit component subsections. Existing single-project brief structures remain unchanged.

For app components, describe local copy, layout, user flows, accessibility and failure states under the affected component in `Component Changes`; shared UI contracts remain in the shared contact surfaces. A `### ui` entry can reference local details without duplicating them. The retained root flavor does not add top-level `Copy`, `Design And Layout` or other single-app sections to a component-aware brief.

Describe contracts between packages once in the shared sections and reference them locally. Component requirements supplement the shared contract. Implementation revisits impact as evidence changes and resolves material scope changes through clarification. Review checks completeness across the repository; component impact never narrows the workspace fingerprint or creates separate gates. Repository instructions remain authoritative for language tooling, environment requirements and verification commands. Swift-library guidance concerns package APIs, concurrency, platforms and package tests rather than application screenshots or an Xcode application project.

## Alignment and checklist coverage

Alignment inventories every configured canonical document and checklist, preserving its scope. A component-only inventory is sufficient; an entirely empty canonical inventory retains the missing-authority diagnostic. The documentation reviewer compares scoped authorities using only canonical rules. Repository and checklist workers separately inspect implementation and all relevant tests.

Alignment retains its version-1 report shape. `test_checklist.path` and `section` continue to describe the root selection or null. With components configured, every checklist area's `area` string begins with its JSON-quoted scope followed by `: ` and the area name, for example `"component:cli": command scenarios` or `"repository": shared harness`. Each configured scope requires evidence-backed areas with checked or explained non-applicable items; incomplete component coverage prevents `aligned`. The rendered prompt supplies exact prefixes and checklist selections. Canonical-document coverage includes configured checklist files; repeated references to one physical file retain their scoped rules while document coverage lists the file once.

Review transcript protection includes root and component canonical documents and checklists, including aliases under existing output-protection rules. Source paths remain rooted in the source checkout, and stealth workflow state remains external.

## Repository-wide testing assessment

With components configured, all testing-review entry points and the on-demand prompt select shared and package guidance automatically. A single `--flavor` override is rejected before provider launch. Review includes shared harnesses, every component, tests outside package roots and cross-component behavior. Applicable bundled standards come from the component flavors; the legacy root flavor never supplies a global fallback. Unsupported component standards are disclosed while those components are still inspected against available guidance and code evidence. No new dedicated standard is implied by a new workflow flavor.

Testing and architecture review personalize bundled guidance from the declared component layout. A configured `web-app` together with a `typescript-backend` activates the shared in-memory fake-server and server-owned world-builder recommendation for server contract tests and client tests, including CLI and web journeys. Other layouts retain their ordinary boundary-fake guidance. The legacy root flavor and source files do not trigger the recommendation. Review still checks which components are connected and whether their runtimes can share the harness; declarations alone do not establish those relationships. See [testing practices review](testing-review.md) for the pattern and reference implementation.

Attribute each test area and its findings once by tested behavior. Single-component behavior belongs to that component, even outside its package directory. Cross-component behavior, common harnesses and repository-wide concerns belong to shared. Component `shared_areas` references use exact shared area names rather than duplicated results. Shared findings and unverified coverage affect every referencing component. Identical labels in different scopes can describe distinct areas and are not automatically collapsed.

A shared area can cite a component-only canonical document, checklist or ancestor instruction only when that component explicitly references the area in `shared_areas`. The wrapper validates that relationship against the configured component inventory. This allows relevant package rules to assess cross-component behavior without promoting unrelated package rules to shared authority. Root canonical documents, the root checklist and root instructions remain repository-wide sources and do not require a package reference. The shared source inventory in the prompt is a candidate union; per-area admissibility still depends on these relationships.

Successful composite reports use `schema_version: 2`; existing single-project reports retain version 1 and their flavor selection. Existing error envelopes, provider policy, read-only controls, transcript rules and one report-repair run remain unchanged. The version-2 fields are:

- `schema_version`: integer 2.
- `status`: `satisfied`, `needs work` or `incomplete` for the whole repository.
- `summary`: repository-wide assessment summary.
- `shared`: one scoped assessment.
- `components`: entries in declaration order, each with configured `id`, `path`, `flavor`, unique `shared_areas` references and its scoped `assessment`.
- `limitations`: repository-wide limitations.
- `reviewer`: the existing wrapper-owned provider, model, effort, session and repair metadata.

Each scoped assessment contains `status`, `summary`, `coverage`, `standards`, `areas`, `findings`, `documentation` and `limitations`. Coverage has a `status` of `reviewed`, `not applicable` or `unverified`, and an `evidence` string list. Completed coverage and non-applicability need evidence. Missing standards, unverified coverage and unexplained empty applicable areas prevent satisfaction. Evidence-backed shared-only component coverage is valid, subject to the same applicable-standard requirements.

Standards have `id` and integer `version`; component inventories match the standard for the configured flavor or are empty with an explicit missing-standard limitation. Shared inventories use applicable standards from the repository's component selection. Invented standards fail validation. Areas retain the version-1 fields, with `source` added to checklist entries. Sources use `standard:<id>@<version>` or `document:<source-relative-path>` from the scope's configured authorities or applicable repository instructions. Bundled checklist items retain their standard's numbering and complete item accounting; documentation items use nonempty heading/item identifiers. Findings retain their version-1 fields with `checklist_items` represented as `{source, item}` references to actual inventoried checklist entries. Documentation proposals retain their existing shape and repository-relative Markdown destinations.

Within each scope and across the repository, material findings produce `needs work`; otherwise coverage limitations produce `incomplete`; complete evidence without actionable findings permits `satisfied`. Suggestions alone do not prevent satisfaction. Unknown or duplicated components, mismatched roots/flavors, invalid sources or shared-area references, unsupported completion claims and inconsistent statuses fail report validation. A version-1 report cannot replace a composite assessment. A valid report never claims package suites ran or satisfies a workflow quality gate. See [testing practices review](testing-review.md) for standard versions and provider controls.

## Repository-wide architecture assessment

Architecture review uses the same composite contract with architecture standards and vocabulary. All architecture-review entry points select shared and package guidance automatically and reject `--flavor`. Areas list `responsibilities` instead of `public_entry_points`, and are attributed by the code they govern: boundaries spanning components, shared libraries and repository-wide concerns belong to shared. Testing checklists are not architecture sources. Each scoped assessment adds an `enforcement` list of proposed automatic checks, whose `checklist_items` are `{source, item}` references to entries inventoried in that same scope; checks that span components belong to `shared`. Components without a bundled architecture standard are inspected and disclosed as missing-standard limitations. See [architecture review](architecture-review.md).

## Component design review

A `web-app` component can declare `[components.<id>.design_review]` with the same keys and `taste`/`alignment` subtables as the root `[design_review]` table, all relative to the source checkout; a component with `[components.<id>.design_review.alignment]` runs both lenses even when the root runs only taste: its `capture` command runs from the source checkout root and names its own directory, and its `docs` are checkout-relative. Its ID must match `[A-Za-z0-9][A-Za-z0-9._-]*` because it names the component's screenshots directory. `--component <id>` selects the scope on every design review entry point; without it the root table is used, or the only component table when there is no root table. Each scope has its own screenshots directory, and the report's `component` field names the reviewed scope. See [design review](design-review.md).
