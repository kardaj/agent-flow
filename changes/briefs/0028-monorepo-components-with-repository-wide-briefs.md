---
id: 0028-monorepo-components-with-repository-wide-briefs
sequence: 28
slug: monorepo-components-with-repository-wide-briefs
status: todo
created_at: 2026-11-04T19:35:30+01:00
started_at: 2026-11-05T09:13:55+01:00
finished_at:
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Support repositories containing several packages and technology stacks through one agent-flow workflow. Use SwiftAnalytics as the motivating example: a Swift library at the repository root, a TypeScript backend in `server/`, and a Python CLI in `cli/`.

## Desired Behavior

One Change Brief can describe and drive a complete product change across every affected package in a monorepo. Component declarations supply the package context agents need while briefs, active work, workbooks, execution records, and review gates remain repository-wide.

The first version uses one root configuration with inline, named component declarations. Each component identifies its package root and flavor and can supply component-specific canonical documents and test-review guidance. Repository-wide configuration remains responsible for workflow storage, provider settings, review policy, and enabled contact surfaces. Component declarations do not create independent projects or their own lifecycle state.

Package roots locate context rather than assign exclusive file ownership. A component at `.` can coexist with components at `server/` and `cli/`. Agents determine affected files and packages from the request, repository instructions, canonical documentation, and code; a root component does not automatically own every nested package. Shared files can affect several components or the repository as a whole without requiring a separate configured component.

Clarification identifies the affected components, relevant cross-package behavior, and compatibility requirements in the same brief. Implementation revisits that assessment when it discovers further consequences. Review checks completeness across the repository, including consequences outside initially identified packages; the impact assessment is not a filter that hides other files. Material scope or behavior changes still require clarification under the existing workflow.

Monorepo briefs use shared sections for the request, overall desired behavior, cross-component contact-surface contracts, end-to-end behavioral scenarios, repository-wide acceptance criteria, non-goals, open questions, and accepted assumptions or risks. A `Component Changes` section contains a subsection identified by each affected component's configured ID, with that component's behavior changes, compatibility requirements, local acceptance criteria, and focused verification scenarios. Component requirements supplement the shared contract; they do not silently override it. Describe a contract between components once in the shared contact surfaces and reference it from the component sections instead of duplicating it. Shared scenarios verify complete behavior across the affected packages, including relevant mixed-version and boundary-failure cases; local scenarios verify what each component must deliver.

Detailed component subsections are required only for affected components. A relevant component that needs no change receives a short impact note explaining why; unrelated components need no placeholder section. Repository-wide changes with no component-specific behavior can use the shared sections alone. Adding component sections does not multiply brief reviews, workbooks, or implementation gates. Existing single-project briefs retain their current structure.

When no enabled contact-surface list is configured, combine the defaults of declared component flavors, removing duplicates in first-appearance order across the component declarations. A repository with no components keeps its existing project-flavor defaults. These defaults supply the available guidance; each brief includes only contact surfaces whose contracts it actually changes. Preserve any explicitly configured surface list exactly under the existing user-owned-preference rules.

Provide suitable built-in flavor guidance for Swift libraries, TypeScript backends, and Python CLIs, alongside the existing flavors. Apply relevant component guidance without treating the whole repository as one language or imposing Swift application UI and Xcode application requirements on a Swift package. Verification commands and environment rules continue to come from repository instructions and documentation.

The single configuration supports two optional documentation scopes: repository-wide canonical documents and testing guidance, and each component's own canonical documents and test-review checklist. Documents can remain in their natural repository or package directories; separate package configuration files are not required. Either scope can be configured independently, both can coexist, or both can be absent. Omitting documentation does not cause configuration or ordinary workflow validation to invent or require documents. A missing explicitly configured document remains an error under the existing rules.

Root canonical documents and testing guidance remain applicable repository-wide. Component documents and configured test-review checklists supplement that context for the relevant package. Alignment review includes every configured canonical document and checklist in its declared scope and checks consistency across component boundaries; a component-only document inventory is sufficient, while an entirely empty inventory retains the existing missing-authority diagnostic. Conflicts are reported with their scope and evidence rather than resolved through a silent configuration override. Implementation review applies shared testing rules and the relevant component checklists to changed scenarios. A missing bundled language-specific testing-practices standard does not prevent implementation review from applying configured package testing documentation.

The standalone testing-practices review also covers the whole monorepo, including shared harnesses, tests outside package roots, and cross-component scenarios. With components configured, it automatically uses the shared and component testing guidance and any bundled standards applicable to each component; the legacy root project flavor does not select one standard for the entire repository. A single `--flavor` override is rejected with an explanation that monorepo guidance comes from the component declarations. This applies consistently to testing-review entry points and the on-demand testing-review prompt.

Report each test area and its findings once. Attribute an area testing one component's behavior to that component, regardless of where the test file lives. Attribute areas covering multiple components, common harness behavior, or repository-wide concerns to `shared`. Attribution follows the tested behavior and evidence, not directory ancestry or exclusive ownership. A package rooted at `.` does not automatically absorb nested package tests. Component coverage references relevant shared areas instead of copying their areas or findings. Shared coverage and local coverage together establish what was assessed for each component; references cannot hide missing investigation.

Return one repository-wide testing assessment with shared coverage, coverage and findings attributable to each component, the applicable standard inventory, and explicit limitations. Inspect components lacking a bundled standard against their available testing guidance and disclose the missing standard rather than skipping the component or applying an unrelated language rubric. Missing standards or insufficient evidence prevent a complete `satisfied` assessment. Preserve the existing result precedence: material findings produce `needs work`; otherwise coverage limitations produce `incomplete`; `satisfied` requires complete coverage without material findings. Neither a successful assessment invocation nor a `satisfied` result claims that package test suites ran or satisfies a quality gate. The first version does not add dedicated versioned testing standards for the three new flavors.

Existing repositories without component declarations retain their current configuration, brief requirements, prompt behavior, and storage behavior. Adding component declarations to an initialized project is supported without requiring a forbidden change to its existing project flavor. Embedded and stealth mode expose the same component-aware behavior, with stealth configuration and durable workflow artifacts remaining outside the source checkout.

## Critical Contact Surfaces

### configuration

A configuration author adds named package roots, flavors, and optional component-specific canonical docs or test-review guidance to the selected root `agent-flow.config`. Shared and package-specific documentation and checklist settings are optional and independent; no package configuration file is necessary. Omitting components preserves the existing single-project behavior. Package paths are source-checkout-relative in both embedded and stealth mode, including `.` for a root package; external configuration location does not change their meaning. Canonical-document and checklist references retain the existing source-checkout-relative convention. Invalid component declarations report the offending component and setting before launching an agent or changing workflow state. Component settings cannot replace repository storage, provider selection, or review policy. An absent enabled-surface list uses the ordered union of component flavor defaults; existing explicit selections remain user-owned and are not silently expanded or replaced.

The component contract below uses the original root and component `canonical_docs` syntax. Brief 0040 retains that syntax for legacy input. For new or migrated configurations, use the [documentation map](../../docs/documentation-map.md) and [component examples](../../docs/monorepos.md). Scope and explicit review jobs still apply.

- `[components.<id>]` declares one named component. IDs are nonempty stable strings, unique within the table, and are reused in brief subsections and assessment results. An absent or empty `components` table retains single-project behavior; a nonempty table selects component-aware behavior, including when it contains only one component.
  - `path`: required string naming an existing source-checkout-relative directory; `.` is valid. Resolved paths must stay inside the checkout.
  - `flavor`: required supported flavor ID. Accept the existing flavor catalog and add `swift-lib`, `typescript-backend`, and `python-cli`. These new IDs are also available for first-run single-project flavor selection; initialized root flavor changes retain the existing restriction.
  - `canonical_docs.<doc_id>.paths`: optional list of source-checkout-relative document paths, using the existing root canonical-document shape and validation. Documentation IDs retain component scope.
  - `test_review.checklist_path`: required source-checkout-relative Markdown path when this component's optional `test_review` table is present.
  - `test_review.checklist_section`: optional heading selector using the existing checklist-section semantics.
- Existing root `[canonical_docs.<doc_id>]` and `[test_review]` settings keep their names and source-relative meaning and provide shared guidance. Their omission is independent of component documentation settings.
- Unknown component settings are rejected rather than silently merged or ignored. Declaration order supplies the component ordering for default-surface combination and inspection output. A retained root `project.flavor` does not replace declared component flavors.

For example, the package roots and flavors alone can be declared as:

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
```

For new CLI-specific authorities, follow the [component map example](../../docs/monorepos.md#configuration). Register the architectural reference under `[components.cli.documentation]` with `"cli/ARCHITECTURE.md" = { role = "reference", label = "architecture" }`. Select the testing checklist under `[components.cli.test_review]` with `checklist_path = "cli/TESTING.md"`. Add each reference only when its document exists.

### public_api

A CLI user invokes the existing discovery, clarification, prompt, implementation, validation, and review workflows from the repository root or a nested package directory. They reach the same selected repository configuration and brief store and receive component-aware context rather than a separate package workflow. Brief authors can express shared behavior once and organize local behavior, acceptance criteria, and verification under affected component IDs; validation and review understand both scopes without requiring a separate brief per package. On-demand configuration help explains the supported component settings, their path conventions, and the new flavors. An unsupported flavor or invalid component configuration fails with an actionable diagnostic instead of falling back to unrelated language guidance. Existing storage-selection options and precedence remain unchanged.

For a component-aware configuration, the existing testing-review commands and prompt automatically cover the whole repository without a `--flavor` argument. Supplying that argument fails before provider launch and explains the component-based guidance selection. Human output summarizes one assessment with shared and component findings; structured output preserves the same scope, standard provenance, per-component coverage, and limitations. Existing single-project flavor selection, output compatibility, reviewer policy, read-only behavior, transcript protection, and error propagation remain unchanged. All testing-review aliases use the same monorepo behavior.

Successful monorepo testing-review reports use `schema_version: 2`. Single-project reports retain the existing version-1 schema and interpretation. Existing command failure envelopes and exit-status semantics remain unchanged. Version 2 has the following public fields; it does not use a singular repository-wide `flavor` or `standard`:

- `schema_version`: integer `2`.
- `status`: aggregate `satisfied`, `needs work`, or `incomplete`, using the result precedence described above across shared and component assessments and repository-level limitations.
- `summary`: repository-wide assessment summary.
- `shared`: one scoped assessment for shared harnesses, cross-component tests, and repository-wide testing concerns, including relevant tests outside package roots. A test outside package roots that specifically tests one component is attributed to that component.
- `components`: one entry per declared component, in declaration order, with no omitted, duplicate, or unknown IDs.
  - `id`: configured component ID.
  - `path`: configured package root.
  - `flavor`: configured component flavor.
  - `shared_areas`: names of relevant areas from `shared.areas`, using those areas' existing `area` field values. References must be unique and resolve to inventoried shared areas; an empty array means no shared areas apply to this component. This records review evidence for the current repository, not a configured dependency relationship.
  - `assessment`: the scoped assessment for that component.
- `limitations`: repository-wide limitation strings, in addition to scoped limitations.
- `reviewer`: wrapper-owned metadata retaining the existing provider, model, effort, and session-ID fields and meanings.

Each scoped assessment has these public fields:

- `status`: `satisfied`, `needs work`, or `incomplete`, following the same finding and coverage rules within that scope.
- `summary`: scoped assessment summary.
- `coverage`: explicit evidence of the assessed scope.
  - `status`: `reviewed`, `not applicable`, or `unverified`.
  - `evidence`: strings supporting that coverage claim. `not applicable` requires a reason grounded in the repository; it cannot excuse an unsupported component standard or missing investigation.
- `standards`: applicable bundled standards, each with the existing `id` and integer `version` fields. The wrapper verifies this inventory against the selected guidance. Components without a bundled standard use an empty array and an explicit missing-standard limitation. Shared guidance can have an empty standard inventory without fabricating a shared language standard.
- `areas`: version-1 test-area objects, retaining their existing fields, except checklist entries add a `source` string and accept nonempty textual item identifiers for documentation-based rules.
  - `checklist`: entries identifying the applied rule and its assessment.
    - `source`: `standard:<id>@<version>` for a bundled standard, or `document:<source-checkout-relative-path>` for applicable canonical documentation, configured checklists, or repository instruction files read for that scope.
    - `item`: the bundled checklist item ID, or a heading/item identifier from the referenced document. Standard-backed areas retain complete accounting for that standard's required items; documentation rules are not forced into the Python library's eleven-item numbering.
    - `status`: the existing `satisfied`, `needs work`, `not applicable`, or `unverified` checklist outcome.
    - `evidence`: the existing evidence or applicability explanation.
- `findings`: version-1 finding objects, with `checklist_items` represented as source-qualified references instead of unqualified strings.
  - `checklist_items`: references to assessed rules within that scope.
    - `source`: the same source identifier used in the area's checklist.
    - `item`: the referenced checklist item identifier.
- `documentation`: the existing version-1 documentation-proposal objects, with source-checkout-relative paths and the same purpose and changes fields.
- `limitations`: strings naming scoped assessment limits, including missing standards or guidance and unverified areas.

An evidence-backed absence of shared testing concerns can use `coverage.status = "not applicable"` and empty shared areas. A component assessed entirely through referenced shared areas can have empty local areas when its coverage evidence explains that assessment; it remains subject to the applicable standards and coverage requirements. Each component's status accounts for both its local assessment and its referenced shared areas, including their findings and unverified coverage, without copying those findings into the component's local list. Unverified coverage, missing component standards, or unexplained empty applicable areas prevents `satisfied`. Every material failing checklist item needs an actionable finding, and findings must reference inventoried areas and source-qualified checklist items. Scoped findings and area names are unique within their containing assessment; identical labels in different scopes do not by themselves prove that distinct test areas are duplicates. Invalid inventories, invented standards, invalid shared-area references, or invalid checklist-source references fail report validation rather than falling back to a version-1 report.

### observability

An operator inspecting discovery, status, paths, or rendered prompts can distinguish the selected repository workflow from its declared components and identify component roots and flavors. Configuration errors remain attributable to the named component. Review output identifies relevant component coverage and any unverified cross-package behavior; incomplete verification must not be presented as repository-wide readiness. The whole-repository testing assessment identifies missing standards and unassessed areas per component and makes their effect on the overall result visible.

### external_integrations

A user requesting the whole-repository testing assessment relies on the configured independent provider to inspect shared testing and every declared component and return the version-2 assessment. The provider receives the scoped guidance and applicable standards for that inventory. Existing dedicated testing-review model policy and read-only restrictions remain in force. Provider unavailability or a failed exit produces the existing actionable failure and exit status; an invalid, missing, or incomplete report contract fails validation and does not become a successful single-project assessment. Delays remain visible through the existing transcript and verbose-output mechanisms without adding automatic retries, fallback providers, or background completion claims. These failures do not edit documentation, initialize workflow state, or record clean gates.

## Context

The current typed configuration has one project flavor, one canonical-document inventory, and one optional test-review checklist. Flavor-specific prompt branches and required brief sections assume one project kind. SwiftAnalytics currently declares `python-lib`, although it contains a Swift SDK, a TypeScript Worker, and a Python reporting CLI.

SwiftAnalytics already documents its shared wire contracts and database responsibilities in repository instructions and protocol documentation. Duplicating those relationships as a second maintained dependency model would add configuration work and risk stale assumptions. The existing repository-wide workflow and storage model already provide the appropriate unit for cross-package briefs and review evidence.

The dedicated testing-practices assessment currently ships a Python-library standard. Adding flavor-aware workflow guidance does not establish equivalent versioned testing standards for the three new flavors.

## Edge Cases

- A root Swift package and nested server and CLI packages require different guidance despite their overlapping directory ancestry.
- A change touches shared documentation, schemas, or migrations outside a nested package root, or affects another package without changing its files. Agents must consider those consequences without a configured dependency graph.
- A brief initially identifies one component but implementation reveals another affected component. Update the recorded impact and resolve material changes without creating a second brief automatically.
- A repository-wide change such as instruction or configuration maintenance may have no single affected component. Do not force a package assignment.
- A component subsection conflicts with a shared requirement or duplicates a cross-component contract with a different meaning. Brief review reports the material conflict instead of treating the local section as an override. A brief refers to an unknown component ID or lacks local requirements for an affected component; validation and review identify the faulty reference or missing coverage respectively.
- Component documents can have the same local names or documentation IDs as documents for another component. Preserve scope in rendered context and review coverage instead of silently replacing one document with another.
- Missing or malformed component roots, unsupported flavors, invalid checklist selections, and source paths escaping the checkout produce actionable errors. Nested roots and `.` are valid context locations rather than ambiguous ownership claims.
- A selected stealth config lives in an external work repository. Component paths and source documentation still resolve against the source checkout, and inspection or sync must not install workflow files in that checkout.
- A component has no local documents or checklist. Root-wide guidance still applies, and agents inspect the package's applicable repository instructions without requiring agent-flow to generate instruction files.
- Only package documentation is configured, only shared documentation is configured, or neither is configured. Those are valid configuration shapes. Alignment review can use a component-only inventory; without any canonical documents it retains its existing diagnostic instead of fabricating authorities. Explicit references to missing documents still fail validation.
- An assessment lacks a bundled standard for a component flavor, including when the legacy root flavor remains `python-lib`. The monorepo assessment still inspects every component against available guidance and reports the missing standards as coverage limitations. Never select the legacy root standard as a repository-wide fallback or claim `satisfied` with missing standard coverage. Existing single-project unsupported-standard errors remain unchanged.
- A monorepo has neither shared testing docs nor component testing docs, or only some components have them. Assess available evidence and applicable bundled standards, disclose missing guidance and standards, and preserve the same coverage-based result rules; do not invent documentation or require it merely to launch the review.
- A provider returns a version-1 report for a monorepo, omits a configured component, duplicates an ID, invents a standard, or claims full coverage with missing component standards. Fail version-2 validation rather than converting that response into a clean assessment. Shared scopes with no applicable testing concerns require evidence for their non-applicability.
- A test area lives under an overlapping root, lives outside package roots, or tests several packages. Classify it by the behavior it verifies and report it once; references from relevant components preserve coverage without duplicating findings. A component has only shared tests: require evidence explaining how referenced shared areas cover it rather than fabricating local areas or declaring the component unreviewed solely because its local list is empty.

## Behavioral Test Scenarios

- In a disposable project containing a root Swift package, `server/`, and `cli/`, configure all three components through one root config. From each package directory, inspect discovery and paths and confirm one configuration, brief queue, and lifecycle workspace are selected.
- Render clarification, brief-review, implementation, implementation-review, configuration, and alignment prompts through the installed CLI. Confirm component roots and relevant guidance are available, root guidance remains applicable, and a Swift library does not receive Swift application UI/build-completion rules merely because it is written in Swift.
- Clarify and activate a valid brief that covers SDK request production, backend acceptance, and CLI reporting. Confirm one brief, one active snapshot and workbook, and the existing repository-level gate lifecycle rather than per-component records.
- Create and validate a monorepo brief with one shared contract and affected-component subsections containing local behavior, compatibility, acceptance criteria, and focused scenarios. Confirm generated guidance keeps cross-component contracts and end-to-end scenarios shared, and review receives both scopes as one contract. Reject unknown component references. Confirm a shared-only repository maintenance brief remains valid and unrelated components need no placeholder sections.
- Render guidance for a brief affecting SDK and server behavior while the CLI needs no change. Confirm the workflow requests detailed sections for the affected components and a short impact note for the relevant unchanged CLI, and that independent review is instructed to flag a local/shared conflict or missing affected-component coverage without allowing a local override.
- Exercise a single-component brief and a change affecting unassigned shared files. Confirm prompts require checking cross-component consequences without requiring dependency declarations or treating the initially named components as an exclusion boundary.
- Supply root and component canonical docs and component checklists, including repeated documentation IDs across components. Confirm scoped inventories and provider-facing context preserve every configured authority and allow repository-wide alignment coverage validation. Provider fakes record the actual review prompt and return controlled coverage; they do not simulate model understanding.
- Exercise shared-only, package-only, combined, and absent documentation/checklist settings in both storage modes. Confirm valid configuration and ordinary workflows do not require the omitted scopes or create documents. With package-only canonical docs, verify alignment inventories and review coverage; with no canonical docs anywhere, retain the existing alignment diagnostic. Confirm explicitly configured missing files still fail and implementation review uses package testing docs even for flavors without a bundled testing-practices standard.
- Reject invalid component data with component-qualified diagnostics before provider launch or workflow-state mutation; prove valid nested roots and `.` remain accepted. Cover missing roots, unsupported flavors, invalid document/checklist references, and paths escaping the checkout.
- Add components to an initialized single-project config while preserving its existing project flavor and explicit surface list. Confirm component guidance is used without a flavor-change rejection or silent surface migration.
- Omit the enabled-surface list in a component-aware config and confirm the ordered union of component flavor defaults appears without duplicates. Supply an explicit list and confirm its values and order remain unchanged. Verify that brief guidance still selects only surfaces actually changed by the brief, and that no-component configs retain their existing defaults.
- Repeat representative discovery, prompt, configuration validation, and lifecycle scenarios in stealth mode. Assert source checkout contents remain untouched by workflow setup and all component/document paths still identify source files.
- Exercise each testing-review entry point and its on-demand prompt from a monorepo root and nested package directory without `--flavor`, including a retained `python-lib` root flavor with Swift-library, TypeScript-backend, and Python-CLI components. Confirm one repository-wide prompt includes shared testing, every component's applicable guidance and standards, and cross-component scenarios without selecting the legacy root flavor as a global rubric. An explicit `--flavor` must fail before provider launch with the component-guidance diagnostic.
- Use a recording provider fake to return one monorepo testing assessment with shared findings, per-component coverage, standard inventory, and missing-standard limitations. Verify human and structured output preserve the scopes; partial component coverage or a missing standard cannot validate as `satisfied`. Material findings retain `needs work` precedence; otherwise incomplete coverage produces `incomplete`. Confirm no component is silently skipped and the review writes no docs, workflow state, or gates. Keep transcript protection effective for both documentation scopes.
- Validate the exact version-2 report shape and source-qualified checklist references. Reject version 1 for a component-aware configuration, omitted/duplicate/unknown components, mismatched roots or flavors, invented standards or invalid checklist sources, and inconsistent scoped or aggregate status. Exercise evidence-backed shared non-applicability, documentation-only component assessment, material findings taking precedence over coverage gaps, and provider unavailability, nonzero exits, or malformed results. Confirm single-project success remains version 1 and existing error envelopes are preserved.
- In a disposable monorepo with a package at `.`, nested packages, and tests outside package roots, verify that the testing-review prompt attributes by tested behavior and requires one result per area. Return a fixture with component-specific areas in their component, one cross-component area and finding under `shared`, and references from affected components. Confirm both report presentations preserve references without duplicating the finding. Reject unknown or duplicate `shared_areas` references and status that ignores a referenced shared failure or unverified area. Accept evidence-backed coverage entirely through shared areas, while still reporting missing standards. Distinct scoped areas may reuse a label without being collapsed.
- Retain the existing single-project scenarios, testing-review flavor selection and output behavior, and single-project unsupported-flavor errors. For changed prompt behavior, record review of representative rendered prompts as evidence; deterministic tests prove supplied context and workflow mechanics, not the quality of an LLM's conclusions.

## Non-Goals

- Package-level configuration files, automatic recursive configuration discovery, or layered configuration merging in this first version. Inline declarations should leave room for explicitly referenced component files in a later change.
- Configured shared-protocol, database, dependency, build, or deployment graphs; file-ownership patterns; or automatic change-impact calculation.
- Per-component brief queues, workbooks, active changes, executions, provider policies, or review gates.
- A build orchestrator or automatic execution of language-specific verification commands. Existing repository instructions remain authoritative for tooling and verification.
- New bundled versioned testing-practices standards for every new flavor, or a new cross-language testing-assessment command.
- Automatic migration of SwiftAnalytics or edits to that sibling repository as part of implementing this brief.

## Open Questions

None currently; independent brief review may identify further material choices.

## Accepted Assumptions / Risks

- The user approved component package roots without a file-ownership model and built-in guidance for Swift libraries, TypeScript backends, and Python CLIs.
- The agreed first delivery keeps component declarations inline in the root configuration; separating component files is a future organizational option.
- The user confirmed one configuration with independently optional repository-wide and package-specific canonical documentation and testing guidance. Documentation files remain in their natural locations and local rules supplement shared ones.
- The user requires testing-practices review to cover the entire monorepo. They approved automatic selection of shared/component guidance and applicable standards, rejection of a single-flavor override, and reporting missing-standard coverage limits while inspecting all components. Shipping three dedicated new standards is deferred.
- The user approved shared brief sections with focused sections for affected components and short impact notes for relevant components requiring no change. They approved combining component surface defaults when an explicit enabled list is absent, while selecting only actually changed surfaces in each brief.
- The user approved `[components.<id>]` with `path`, `flavor`, and optional nested canonical-document and test-review settings, with the new IDs `swift-lib`, `typescript-backend`, and `python-cli`. They approved version-2 monorepo testing reports with shared and per-component assessments while preserving version-1 single-project reports.
- The user approved reporting each test area once, attributing component-specific behavior locally and cross-component or common behavior to shared, with component coverage referencing shared results. Directory overlap does not determine attribution.
- Cross-package completeness depends on repository evidence and agent review. Component declarations deliberately do not provide a mechanical proof of dependency coverage.
- Preserve existing explicit contact-surface preferences and the embedded/stealth storage contract. New component guidance must not silently change those policies.

## High-Level Implementation Notes

- Extend the typed configuration, strict validation, configuration help, and rendered setup prompts together. Keep repository composition separate from flavor-specific guidance instead of introducing one monorepo flavor that loses the component kinds.
- Resolve component context from the selected repository configuration, not by independently initializing packages or changing discovery to select nested component state. Keep path interpretation independent of the configuration file's physical directory in stealth mode.
- Compose shared workflow instructions once and add clearly scoped component guidance. Extend brief templates, validation, clarification, and review together to support the shared contract and component subsections without replicating a complete brief template per package. Preserve the existing enabled-surface authority and single-project branch when no components are declared. Document ordered combined defaults without changing existing explicit preferences.
- Include component canonical documents and checklists wherever config validation, review inventories, output-file protection, and relevant configuration/evidence freshness currently account for root authorities. Preserve repository-wide implementation fingerprinting; component impact is advisory context, not a narrowing of evidence.
- Extend testing-review selection, prompt context, assessment validation, and both report presentations for a composite repository inventory while preserving existing single-project behavior. Verify full configured component coverage and standard provenance mechanically wherever possible; the provider's conclusion alone cannot establish completeness. Keep the existing dedicated testing-review reviewer policy and read-only controls.
- Update canonical prompt-workflow, contact-surface, storage, and testing-review documentation where this change extends their contracts. Keep all changed CLI guidance under `agent_flow/assets/templates` in sync.
- Use installed-entry-point subprocess scenarios in throwaway projects, stateful external-world fakes at existing side-effect boundaries, and the required local verification steps from `AGENTS.md`. Do not use the sibling SwiftAnalytics checkout as a mutable fixture.

## Acceptance Criteria

- One root config represents the root Swift library, nested TypeScript backend, and nested Python CLI with appropriate guidance, optional component authorities, and package-root context only.
- Configuration authors can use the specified `[components.<id>]` fields and exact new flavor IDs, with strict component-qualified validation and independently optional root and component documentation settings.
- One brief and its existing execution and review lifecycle can cover any combination of components or repository-wide changes.
- Shared sections describe the complete change and cross-component contracts once; affected-component sections describe local behavior, compatibility, acceptance criteria, and focused verification. Relevant unchanged components receive short impact notes, unrelated components need no placeholders, and conflicting local requirements do not silently override shared ones.
- Root and nested invocations select the same repository workflow; configuration help and inspection expose component context and actionable validation failures.
- Clarification, implementation, and review require considering cross-package impact from repository evidence without a configured dependency model or ownership map.
- Root authorities remain applicable, component authorities retain scope, and alignment coverage includes the complete configured inventory without silently dropping duplicate local IDs.
- Shared and package documentation/checklist settings work independently, together, or absent without creating or requiring omitted documents; alignment review accepts a component-only canonical inventory and preserves its existing diagnostic for an entirely empty one.
- The new flavors provide appropriate library, backend, and CLI guidance without claiming new dedicated testing-practices standards.
- Monorepo testing-practices review automatically assesses shared testing and every component in one report, uses applicable scoped guidance and standards, rejects a single `--flavor` override before launch, and reports missing-standard coverage as `incomplete` unless material findings require `needs work`. It cannot claim `satisfied` with incomplete component or standard coverage. Single-project assessment behavior remains compatible.
- The monorepo assessment follows the specified version-2 schema, validates configured component and standard inventories and scoped checklist provenance, and retains version-1 single-project reports and existing failure behavior. Provider failures cannot silently narrow or satisfy the whole-repository assessment.
- Each test area and its findings appear once, attributed by tested behavior. Component `shared_areas` references preserve applicable cross-component coverage and affect component readiness without duplicating results; invalid references fail validation and evidence-backed shared-only component coverage remains representable.
- Existing single-project behavior, explicit surface preferences, repository-level gate evidence, and embedded/stealth storage guarantees are preserved.
- Absent surface preferences combine declared component flavor defaults in declaration order without duplicates; explicit preferences remain unchanged and briefs select only actually affected contact surfaces.
- Required checks pass, and representative rendered prompt evidence is recorded before claiming the component-aware workflow is ready.

## Review Checklist

- Is repository composition independent of component flavor guidance, and is the root-package overlap handled without introducing file ownership?
- Can one brief describe a complete product change across packages without multiplying lifecycle state or restricting review to a package filter?
- Do shared sections and affected-component sections have clear responsibilities, with local acceptance and verification, shared end-to-end scenarios, and no duplicated or silently overridden contracts?
- Are all root and component authorities included with their scopes in validation, review context, coverage, and output protection?
- Do source-relative paths, nested invocations, and configuration diagnostics work consistently in both storage modes?
- Does testing-practices review inspect the entire monorepo and preserve scoped standard provenance and result precedence without a legacy root-flavor fallback or hidden component gaps?
- Are explicit surface preferences and existing single-project behavior preserved, including single-project unsupported testing-assessment behavior?
- Do tests exercise installed CLI behavior in disposable projects and controlled provider boundaries, with prompt evidence and every required verification result recorded?
