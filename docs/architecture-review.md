# Architecture review

`agent-flow architecture-review` assesses a repository's architecture against a bundled hexagonal standard and proposes `<project-root>/ARCHITECTURE.md` changes, automatic boundary checks and a finite improvement backlog. It works before agent-flow initialization. Bundled standards support `python-lib`, `python-backend`, `swift-app`, `web-app`, and `typescript-backend`; monorepo assessment also inspects components without a bundled standard and reports that coverage limit.

The review is the first step of a three-part loop. The review proposes architecture documentation and checks. A separate owner task adopts them and registers the document with the `architecture` label. From then on, [alignment review](contact-surfaces.md#installed-review-providers-external_integrations) keeps the code aligned with that document, and the adopted checks run in the repository's normal verification path. Repository templates are the complement for new projects.

## Invocation

```sh
cd /path/to/repository
agent-flow architecture-review --flavor swift-app
agent-flow agent architecture-review --flavor python-backend
agent-flow agent review architecture --flavor web-app
agent-flow agent prompt architecture-review --flavor typescript-backend
```

Flavor selection, root discovery, read-only configuration loading and monorepo behavior match [testing review](testing-review.md): an explicit `--flavor` selects the standard for that invocation, an initialized repository otherwise uses `[project].flavor`, an uninitialized repository must supply the flag, and a component configuration selects every component's standard automatically and rejects `--flavor`. An unsupported flavor fails before launching a provider and lists the supported flavors.

Codex is the default reviewer, using the package-owned `ARCHITECTURE_REVIEW` policy: `gpt-6.2-sol` with `high` reasoning effort. `AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW` replaces its complete selection using `model:effort[:tier]`, independently of the other review tasks, with the same validation as the other [task controls](contact-surfaces.md#installed-review-providers-external_integrations). Explicit `--agent claude` uses the configured `review.claude` selection. No `agent-flow.config` model setting is added.

## Standards

Each standard is one shared hexagonal core plus a flavor overlay. The core lives once in `agent_flow/assets/templates/standards/partials/architecture-core.md.j2`; each flavor file in `agent_flow/assets/templates/standards/` includes it and adds its overlay and a repository guide. Every standard has its own id and version; increment a standard's version when changing its rules, including core rules.

For item 9, trace which production decisions remain executable without a device or live service. A fake that supplies a preselected record can serve a caller test while leaving the adapter's selection logic untested. In that case, supply raw records beneath the adapter and verify its selection locally. Use real systems to characterize external behavior and revisit assumptions when they change.

The core has twelve items: a framework-free domain; the application layer as a required role rather than a folder; narrow capability-sized ports named after their capability without a `Port` suffix; adapters named `<Technology><Capability>` that translate technology and vendor failures; no framework or vendor values crossing a port; one composition root per process with no service locators; injected clock, identifiers and configuration; plain read models from use cases; a thin stateful fake per port with no test doubles in production modules; each domain rule defined once; vertical slices without speculative layers; and boundary rules that run automatically in the normal verification path.

- `python-lib` uses `python-lib-architecture` version 2, with sixteen items. It follows the hexagonal Python CLI template: separate inbound and outbound adapters, presenters as the only output writers, capabilities granted per use case, and public API stability at the package boundary.
- `python-backend` uses `python-backend-architecture` version 2, with twenty-one items: thin inbound adapters, authentication separate from use-case authorization, no transport exceptions in the core or adapters, one unit of work per inbound call, side effects after commit or through an outbox, thin background tasks, query-free serialization with tested query budgets, whole-API authorization and audit coverage, and mechanically enforced layer contracts. ORM models serving as the domain are recorded as a repository decision rather than a rewrite.
- `swift-app` uses `swift-app-architecture` version 2, with nineteen items: `@MainActor` view models that solely own screen state, first load distinct from refresh with stale results discarded, Combine-free domain and application code using Swift concurrency and Observation, `MainActor` for UI only, waiting on events instead of polling (a cancellable, single-owner timer driven by an injected clock may schedule remote refresh), documented UIKit bridges, and passive debug fixtures. Existing `ObservableObject` use is a bounded migration backlog.
- `web-app` uses `web-app-architecture` version 4, with twenty items: inward dependencies from views to view models to ports and model, view models testable without rendering, user-navigable state in the URL, loading, empty and error states, latest-request-wins, UI primitives confined to the design system, I/O only in adapters, and item 20, which recommends the [design review](design-review.md) loop: runner-independent user journeys driving both behavior tests and deterministic screenshot capture over the same controlled world, reviewed through `[design_review]` at the root or `[components.<id>.design_review]` for a `web-app` component.
- `typescript-backend` uses `typescript-backend-architecture` version 3, with seventeen items. It is derived from `python-backend`, neutral about runtime and framework: thin inbound handlers, platform resources only through ports, one unit of work per inbound call, schemas at the inbound boundary, and mechanically enforced layer contracts.

Web version 3 and TypeScript backend version 2 include the shared-server recommendation only when `[components]` declares both a `web-app` and a `typescript-backend`. Rendering uses the configured component flavors, independently of the retained root flavor or source-language files. Standalone projects and other component combinations keep ordinary port-fake guidance. For the selected layout, prefer one reusable in-memory fake-server and server-owned world builder per connected server and its clients, after checking their actual integration and runtime compatibility. The fake-server composes real server behavior over controlled external dependencies; server contract tests and every client, including CLI and web tests, reuse it to build isolated worlds. The production client reaches the real handlers through a controlled transport. This satisfies web backend fake requirements without duplicating server policy in client fakes. Behavior tests and screenshot capture reuse this same composition; separate web-port fakes remain appropriate for focused tests, external servers, or incompatible runtimes. Testing modules stay out of production imports and bundles. See the [shared-world testing recommendation](testing-review.md) and its Bramble v2 references.

The standards are distilled from the owner's reference applications and templates. Those repositories' current violations informed the rules but are not endorsed, and their stacks, helper names and folder layouts are not requirements.

### Design review recommendation

The `web-app` design review item is enabled by default. A repository disables it in `agent-flow.config`, which applies to the root and every `web-app` component:

```toml
[architecture_review]
design_review = false
```

`design_review` is an optional boolean defaulting to `true`; any other value fails configuration loading. Repositories without configuration, or a single invocation, use `--no-design-review` on `architecture-review`, `agent architecture-review`, `agent review architecture` or `agent prompt architecture-review`. When disabled, the prompt instructs the reviewer to mark the item `not applicable` with that reason in every `web-app` area, including monorepo component scopes, and validation rejects reports that mark it otherwise or reference it from findings, documentation or enforcement proposals. Other flavors and the testing review are unaffected.

## Assessment

The reviewer inventories every layer and boundary area, such as the domain, the application role, adapter groups, composition roots and the UI layer, with each area's responsibilities and dependencies. Each area accounts for every numbered item of the selected standard with evidence, a reason for non-applicability, or an explicit verification gap. Static inspection cannot prove that an import rule holds everywhere; unsampled areas are disclosed.

Findings distinguish material gaps, guidance conflicts and optional suggestions, and form a finite backlog. Each names locations, affected checklist items, structure to preserve, the smallest correction and how to verify it. Naming, file size or layer labels alone never justify a refactoring finding, and no finding requires a wholesale migration. A consistently applied alternative convention, an application role without its own folder, or a recorded decision is not a gap by itself. Repository rules that conflict with the bundled standard are reported as guidance conflicts needing a decision. Documented paths that no longer exist are reported with the correct paths.

Existing mechanical checks are assessment evidence. A missing check, or one that exists but does not run in the normal verification path, is a gap. For each rule that can be checked automatically and is not, the report proposes a concrete check in the repository's existing tooling, such as an import-linter contract, a ruff banned-API rule, SwiftPM targets, an ESLint import restriction or an existing architecture test file.

Documentation proposals name repository-relative Markdown paths, purposes and concrete changes. For an unregistered architecture document, the proposal recommends adding its path with the `architecture` label to the applicable root or component [documentation map](documentation-map.md). A classified role-only entry supplies context. Alignment review uses labeled documents and unmigrated `canonical_docs` registrations as canonical guidance. Legacy registrations retain their standing even though the resolved map shows a null role and label. The review never writes documentation, configuration, workflow state or gates, never installs or runs checks, and never refactors code.

## Results

The root command prints a concise report. `agent architecture-review` and its `agent review architecture` alias return one validated JSON object with `schema_version: 1`, `flavor`, `standard`, `status`, `summary`, `areas` (with `responsibilities`, `dependencies`, `checklist`, `preserve` and `limitations`), `findings`, `documentation`, `enforcement`, `limitations` and wrapper-owned `reviewer` metadata, including `repair`. Each enforcement proposal has a unique `id`, the existing `tool`, the `rule` it rejects, the `checklist_items` it enforces, repository-relative `targets`, and the `verification_path` where it would run. Outcomes follow the testing review: `needs work` with material gaps or conflicts, otherwise `incomplete` with incomplete coverage, and `satisfied` only with complete coverage and no actionable findings. Suggestions and enforcement proposals alone do not change the status.

Monorepo reports use the version-2 composite contract from [monorepo workflows](monorepos.md). Each scoped assessment also carries its own `enforcement` list whose `checklist_items` are source-qualified (`source` and `item`) references to items inventoried in that scope. Checks that span components belong to `shared`.

Provider, failure, transcript and report-repair behavior match the testing review: the command waits until the provider exits, nonzero provider exits propagate, a contract-breaking report gets one repair run, and invalid results fail with a nonzero exit. Agent entry points print a versioned JSON `error` object with code `architecture_review_failed`; the root command prints a human diagnostic. `-o/--output` saves the provider transcript outside the source repository and refuses hard-linked targets, and `--verbose` streams it to stderr. A valid assessment exits zero whatever its verdict.
