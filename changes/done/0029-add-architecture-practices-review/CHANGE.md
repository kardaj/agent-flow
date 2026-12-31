---
id: 0029-add-architecture-practices-review
sequence: 29
slug: add-architecture-practices-review
status: done
created_at: 2026-11-07T19:13:28+01:00
started_at: 2026-11-08T08:33:13+01:00
finished_at: 2026-11-08T09:29:29+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
  - external_integrations
---
# Change Brief

## Request

Add an architecture counterpart to the testing-practices review. The owner builds applications with hexagonal architecture, and UIs with MVVM on top of a hexagonal core. Setting up and aligning that architecture should be easier, depending on the project flavor. Reference projects are the campsite builder (playground), dashboard-web and client-web (web), PennyBird and Creatine Coach (Swift apps), job-service, notification-service and identity-service (Python backends), and the kardaj templates repository (Python and Swift CLIs).

## Desired Behavior

A user can run a read-only architecture review of any repository and get an evidence-backed assessment against a bundled, versioned architecture standard for its flavor. The review lists every layer and boundary, records each checklist item's outcome, and proposes concrete changes to `<project-root>/ARCHITECTURE.md` and the automatic boundary checks the repository should adopt. This mirrors `testing-review`: the review proposes repository architecture documentation, an owner task adopts it and registers it in `canonical_docs`, and from then on the existing alignment review keeps the code aligned with that document.

Each standard consists of one hexagonal core shared by every flavor plus a flavor-specific overlay:

- Core:
  - The domain is free of frameworks.
  - The application layer owns narrow, capability-sized ports expressed in domain terms.
  - Adapters translate technology and vendor failures into domain values and errors.
  - Framework and vendor values never cross a port.
  - Each process has exactly one composition root, and there are no service locators.
  - Clock, identifiers and configuration are injected.
  - Use cases return plain read models.
  - Every port has a thin stateful fake, and no test double ships in a production module.
  - Each domain rule is defined once.
  - Features grow as vertical slices without speculative layers.
  - The repository's boundary rules run automatically in its normal verification path.
- The application layer is a required role, not a required folder. Orchestration across several ports, invariants, retries or compensation, authorization decisions, and logic shared across entry points belongs in framework-free use cases. A view model or inbound adapter may call a single port directly for a rule-free read or write.
- Ports are named after their capability with no `Port` suffix. Adapters are named `<Technology><Capability>`, and fakes `Fake<Capability>` or `InMemory<Capability>`. A repository that consistently uses another convention is not given a finding for that preference alone; mixed conventions and adapter names that hide their technology are.
- `swift-app` overlay:
  - View models are `@MainActor` and fully initialized before a view uses them. Each one is the single owner of its screen's state, with no snapshot feedback loops.
  - First load is distinct from refresh, and a refresh never clears shown values.
  - Stale async results are discarded.
  - Domain and Application are free of Combine. Ports expose `async` functions and `AsyncSequence` streams, with one owner per multicast stream. Observable state lives only in UI view models, preferring Observation (`@Observable`) where the deployment target allows. Combine stays inside adapters that wrap a Combine-publishing API.
  - `MainActor` is for UI only.
  - No code polls for internal readiness or state changes with sleep-and-check loops; it waits on events, async streams or observation instead. Scheduled remote refresh is allowed only as an explicit, cancellable timer owned by one adapter or use case and driven by an injected clock.
  - UIKit bridges are documented with the condition for removing them.
  - Debug fixtures do not navigate.
  - Existing `ObservableObject` use is reported as a bounded migration backlog, not a blocking failure.
- `web-app` overlay:
  - Dependencies flow from views to view models to ports and model.
  - View models are testable without rendering, whether they are classes or hooks.
  - User-navigable state lives in the URL.
  - Loading, empty and error states are required.
  - The latest request wins.
  - Only the design-system layer imports UI primitives.
  - No adapter or browser I/O happens outside adapters.
- `python-backend` overlay:
  - Inbound adapters (HTTP, tasks, command line) only parse, authenticate, call one use case, and translate results and domain errors to their transport.
  - Route-entry authentication is separate from business authorization, which is owned by the use case.
  - No HTTP exceptions are raised inside services or adapters.
  - Each inbound call is one unit of work. Persistence never commits on its own initiative and never triggers side effects.
  - Enqueueing, email and audit side effects happen after commit or through an outbox.
  - Background tasks are thin wrappers around a use case.
  - Serialization is query-free, and query budgets are tested.
  - Authorization and audit coverage hold across the whole API.
  - Layer contracts and SDK or framework import bans are enforced mechanically.
  - When ORM models also serve as the domain, the review records that as a repository decision instead of demanding a rewrite. It enforces the other items around that decision.
- `typescript-backend` overlay: derived from `python-backend`, because no reference TypeScript backend exists. It stays neutral about runtime and framework.
  - Inbound handlers (HTTP routes, queue and cron consumers, scripts) only parse, authenticate, call one use case, and translate results and domain errors.
  - Platform resources such as database, key-value, object storage, queues and secrets are reached only through ports implemented by adapters. Platform binding or environment objects never enter domain or application code.
  - Each inbound call is one unit of work, and side effects happen after commit or through an outbox.
  - Request and response schemas live at the inbound boundary.
  - Layer contracts and framework or SDK import bans are enforced mechanically with the repository's lint or module-boundary tooling.
- `python-lib` overlay: the Python CLI template's rules apply:
  - inbound and outbound adapter separation;
  - presenters as the only output writers;
  - capabilities granted per use case;
  - public API stability at the package boundary.

Findings are classified as material gaps, guidance conflicts or optional suggestions. Each finding names locations, affected checklist items, structure to preserve, the smallest correction, and how to verify it. Findings form a finite backlog. Naming, file size or layer labels alone never justify a refactoring finding, and the review never requires a wholesale migration. When a boundary rule can be checked automatically and is not, the review proposes the concrete check for the repository's existing tooling (an import contract, a banned-API lint rule, compiler-enforced targets, or an import-restriction rule) instead of only describing the rule.

## Critical Contact Surfaces

### public_api

The command surface is new. It has these entry points:

- `agent-flow architecture-review [--flavor F]` prints a concise human report.
- `agent-flow agent architecture-review` and its `agent-flow agent review architecture` alias return one validated JSON object.
- `agent-flow agent prompt architecture-review [--flavor F]` prints the rendered prompt.

A user runs these from any repository, initialized or not. Flavor selection, root discovery, read-only configuration loading, and the monorepo `--flavor` rejection behave exactly as in `testing-review`. An unsupported flavor fails before launching a provider and lists the supported flavors.

A single-project JSON report has these fields:

- `schema_version`: integer `1`.
- `flavor`: the selected flavor.
- `standard`: the bundled standard.
  - `id`: `<flavor>-architecture`.
  - `version`: integer.
- `status`: `satisfied`, `needs work` or `incomplete`.
- `summary`: assessment summary.
- `areas`: one entry per layer or boundary area, such as domain, application, an inbound or outbound adapter group, the composition root, or the UI layer.
  - `area`: unique area name.
  - `responsibilities`: what the area owns.
  - `dependencies`: what the area imports or reaches.
  - `checklist`: exactly one entry for each standard item.
    - `item`: the item number as a string.
    - `status`: `satisfied`, `needs work`, `not applicable` or `unverified`.
    - `evidence`: evidence, or the reason the item does not apply.
  - `preserve`: structure that must survive changes.
  - `limitations`: what was not verified.
- `findings`: the actionable backlog.
  - `id`: a unique, stable identifier.
  - `kind`: `gap`, `guidance conflict` or `suggestion`.
  - `severity`: `high`, `medium` or `low`.
  - `area`: the name of an inventoried area.
  - `checklist_items`: item numbers.
  - `title`: short statement of the problem.
  - `locations`: the repository paths, and lines where useful, that show it.
  - `evidence`: what was observed.
  - `correction`: the smallest change that resolves it.
  - `preserve`: behavior or structure the correction must keep.
  - `verification`: how to confirm the correction worked.
- `documentation`: proposals in the testing-review form, not complete drafts.
  - `path`: a repository-relative Markdown path, such as `"ARCHITECTURE.md"`.
  - `purpose`: what the document is for.
  - `changes`: the concrete changes to make. When the architecture document is not listed in the applicable root or component `canonical_docs` settings, the changes also recommend registering it there, because alignment review only reads configured documents.
- `enforcement`: proposed automatic boundary checks. None of them is installed or run by the review.
  - `id`: a unique identifier.
  - `tool`: the repository's existing tool or mechanism, such as an import-linter contract, a ruff banned-API rule, SwiftPM targets, an ESLint import restriction, or an existing architecture test file.
  - `rule`: what the check rejects.
  - `checklist_items`: the item numbers it enforces.
  - `targets`: the repository-relative paths it applies to.
  - `verification_path`: where it runs, such as the existing test command or CI job.
- `limitations`: repository-wide limitations.
- `reviewer`: wrapper-owned metadata with the same meaning as in testing-review, including `repair`.

For a configuration with components, the successful report uses the existing version-2 composite contract from `docs/monorepos.md`. It has `schema_version: 2`, a `shared` scoped assessment, one `components` entry per declared component with `shared_areas` references, repository-wide `limitations`, and `reviewer`. Each scoped assessment uses the version-2 scoped shape with architecture standards in `standards`. It also carries its own `enforcement` list, whose entries use the fields above, except that `checklist_items` are source-qualified references (`source` and `item`), exactly like version-2 finding references. Checks that span components belong to `shared`.

Result precedence and failure handling match `testing-review`:

- Nonzero provider exits propagate.
- A contract-breaking report gets one repair run.
- Invalid results fail with a nonzero exit. The agent JSON entry points print a versioned JSON `error` object with code `architecture_review_failed`; the root command prints a human diagnostic, as `testing-review` does.
- A valid assessment exits zero whatever its verdict.

`-o/--output` and `--verbose` have the same transcript rules as `testing-review`. The review never writes documentation, configuration, workflow state or gates, and never refactors code. Existing `testing-review` output, schemas and behavior are unchanged.

### configuration

A user who wants a different reviewer for architecture reviews sets `AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW=model:effort[:tier]`. If unset, the default is the package-owned `ARCHITECTURE_REVIEW` policy, `gpt-6.1-sol:high`. Empty or malformed values fail before launching a provider or changing any transcript, exactly like the other task controls. Explicit `--agent claude` uses the configured `review.claude` selection. No `agent-flow.config` setting is added. The review only recommends registering the architecture document under the existing `canonical_docs` settings; it never edits configuration. Ongoing alignment checks apply only once the owner registers the document.

### external_integrations

A user requesting an architecture review relies on the configured independent provider to inspect the repository read-only and return the report contract. As with every existing review, the command waits until the provider exits; there is no timeout. During a long run, the transcript stays visible with `--verbose`. Provider unavailability or a nonzero exit gives an actionable failure with the propagated exit status, and there are no retries or fallback provider. An invalid or incomplete report fails validation after one repair attempt and never turns into a successful assessment.

## Context

`testing-review` already provides per-flavor versioned standards, a report schema with per-area checklist accounting, the monorepo version-2 composite report, a dedicated model policy, and report repair. The architecture review needs the same mechanics with a different rubric and one additional output: proposals for automatic checks.

The reference repositories show the same need. Their architecture is mostly documented but rarely checked automatically:

- The campsite builder has no boundary checks.
- dashboard-web and client-web have partial ESLint import restrictions.
- PennyBird's static rule scripts are not in CI.
- The Swift apps rely on a manually started LLM audit.
- Among the Python backends, only job-service has AST layer tests.

Documents drift from code in several places: dashboard-web and identity-service reference files that no longer exist. The recurring backend violations are:

- HTTP exceptions raised inside services;
- side effects inside DAOs, sometimes before commit;
- service locators;
- test doubles shipped in production modules;
- no clock injection;
- inward-pointing import cycles.

The kardaj templates repository already defines the hexagonal Python and Swift CLI shapes that the `python-lib` overlay follows.

## Edge Cases

- An uninitialized repository without `--flavor` fails with the same diagnostic as `testing-review`. An initialized one uses `[project].flavor`.
- A repository that consistently uses the `Port` suffix, has no separate application folder, or uses ORM models as its domain gets no gap finding for that choice alone. A gap is reported only where evidence shows orchestration in a view or hook, mixed conventions, or rules duplicated across entry points.
- A repository with existing mechanical checks has them assessed as evidence, and missing coverage is reported as a gap. A check that exists but is not run in the normal verification path is a gap, not satisfied enforcement.
- The architecture document names paths that do not exist. This is reported as a documentation finding with the correct paths.
- The repository's own architecture rules conflict with the bundled standard (for example, Combine allowed in the application layer). This is reported as a guidance conflict needing a decision, not silently overridden.
- A monorepo with components gets one composite report covering shared and per-component scopes. Components whose flavor has no bundled architecture standard are inspected against available guidance and disclosed as limitations.
- A provider returns a testing-review-shaped report, invents a standard version, omits checklist items, or lists `needs work` items without matching findings. Validation fails.

## Behavioral Test Scenarios

- From a throwaway uninitialized project, run each entry point with `--flavor` for each supported flavor, using a fake provider. Confirm the rendered prompt contains the shared core and that flavor's overlay at the expected standard id and version, and that the validated report prints in human and JSON form.
- Omit `--flavor` in an uninitialized project and pass an unsupported flavor. Both fail before the provider launches, with actionable diagnostics.
- An initialized project without `--flavor` uses its configured flavor. In a component-aware config, `--flavor` is rejected, and the composite prompt and version-2 report cover shared and every component scope. Each scope carries its own enforcement proposals with source-qualified checklist references, and cross-component checks sit in `shared`. A component without a bundled architecture standard (for example `swift-lib`) is reported as a missing-standard limitation.
- The fake provider returns a valid report with gaps, conflicts, suggestions, documentation and enforcement proposals. Confirm status precedence: needs work, then incomplete, then satisfied.
- Invalid reports trigger one repair run and then fail: the agent entry points report `architecture_review_failed` as JSON, and the root command prints a human diagnostic. The invalid reports to cover:
  - a wrong standard version;
  - missing checklist items;
  - `needs work` without a matching finding;
  - findings that reference unknown areas or checklist items;
  - enforcement proposals that reference unknown checklist items;
  - in version 2, finding or enforcement references whose `source` or `item` does not resolve within their scope.
- Check `AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW` unset, valid, empty and malformed. Confirm the selection is passed to the Codex launch and that it is independent of the testing-review control.
- A repository whose `canonical_docs` lists no architecture document is given a documentation proposal recommending its registration, with the component scope in a monorepo. An already registered document gets no such recommendation. Neither case changes configuration.
- Check transcript protection (`-o` inside the source repository, a hard-linked target) and confirm no files change in the reviewed project.
- Existing testing-review scenarios still pass unchanged.
- Review the rendered prompts for each flavor as recorded evidence that the standards read correctly. Deterministic tests prove context and mechanics, not the quality of the provider's conclusions.

## Non-Goals

- Running or installing boundary checks in reviewed repositories, or editing their documentation. Adoption is a separate owner task.
- Changes to the kardaj templates repository, shared backend libraries or CI, or the `kardaj-hq/github-actions` architecture audit workflow. Follow-ups may add swift-app, web-app and python-backend templates whose `<project-root>/ARCHITECTURE.md` and boundary checks satisfy these standards, and may align the CI audit prompt with them.
- Bundled architecture standards for `swift-lib` and `python-cli` in this first version.
- New `agent-flow.config` settings, or architecture enforcement inside the implementation-review gate beyond the existing canonical-document alignment.

## Open Questions

None currently; independent brief review may identify further material choices.

## Accepted Assumptions / Risks

- The user approved the overall direction: a testing-review counterpart for architecture, a shared hexagonal core with per-flavor overlays, automatic boundary checks as a central assessed item, alignment review as the ongoing check after adoption, and templates as the complement for new projects.
- The user approved treating the application layer as a required role rather than a folder, capability-named ports without a `Port` suffix as the default convention, Combine-free Domain and Application with Swift concurrency and Observation, and recording ORM-as-domain as a repository decision in Python backends.
- The user approved the remaining choices:
  - The first version supports monorepo component configurations through the existing version-2 composite contract.
  - The command is `architecture-review`, with the `agent review architecture` alias.
  - Architecture review has its own `ARCHITECTURE_REVIEW` policy and `AGENT_FLOW_CODEX_ARCHITECTURE_REVIEW` control, defaulting to `gpt-6.1-sol:high`.
  - The first-version flavors are `python-lib`, `python-backend`, `swift-app`, `web-app` and `typescript-backend`. The `typescript-backend` section is derived from `python-backend`, because no reference TypeScript backend exists.
- The user approved scoping the swift-app polling rule to readiness and state polling. Scheduled remote refresh through an explicit, cancellable, single-owner timer driven by an injected clock is allowed.
- The user approved that, when the architecture document is not registered under `canonical_docs`, the documentation proposal recommends registering it. The review itself never changes configuration.
- The standards are distilled from imperfect reference repositories. Their current violations inform the rules but are not endorsed. Repository-specific stacks, helper names and folder names stay out of the generic standards.
- Static inspection cannot prove that import rules hold everywhere. Unsampled areas must be disclosed as limitations.

## High-Level Implementation Notes

- Generalize [agent_flow/testing_review.py before the refactor](https://github.com/kardaj/agent-flow/blob/2bc4cc42eecfb3197af6386b3546f61439266192/agent_flow/testing_review.py) and `monorepo_review.py` into a practice-review mechanism parameterized by kind (testing or architecture): the standards registry, checklist sizes, prompt template, schema extras and error code. Do not copy the module. Keep testing-review behavior and output byte-compatible.
- Add `standards/<flavor>-architecture.md.j2` per supported flavor. Compose the shared core from a partial so the core text exists once, while each flavor standard keeps its own id and version.
- Add `ARCHITECTURE_REVIEW` to `agent_flow/defaults.py`, with its environment control, and document it in the central review policy table.
- Add `docs/architecture-review.md`, update `docs/contact-surfaces.md`, `docs/harness-integration.md` and agent help, and keep the prompts under `agent_flow/assets/templates` in sync with the CLI.
- Test through the installed entry point in throwaway projects, with the existing provider fake at the provider boundary.

## Acceptance Criteria

- `architecture-review`, its agent JSON form, its alias and its prompt entry point exist for `python-lib`, `python-backend`, `swift-app`, `web-app` and `typescript-backend`, with the same selection, discovery, read-only and failure semantics as `testing-review`.
- Each bundled standard contains the shared hexagonal core and its flavor overlay, including the approved rules on the application role, port naming, Swift concurrency and Observation, and ORM-as-domain. Each is versioned and numbered.
- Single-project reports follow the version-1 contract and monorepo reports the version-2 composite contract with scoped enforcement proposals. Reports account for every checklist item in every area, findings and enforcement proposals reference valid (source-qualified in version 2) items, documentation proposals use path, purpose and changes, and status precedence is validated.
- Missing or unrun boundary checks are assessed explicitly, and concrete enforcement proposals use the repository's existing tooling.
- The architecture review has its own model policy and environment control, independent of testing review.
- Testing-review behavior and reports are unchanged.
- The required local verification steps pass, and the rendered prompt evidence is recorded.

## Review Checklist

- Is the review read-only and clearly separate from adoption and from the alignment review?
- Does the shared core exist once, with overlays carrying only flavor-specific rules?
- Do the standards avoid baking in reference-repository stacks, helper names, folder layouts or naming as hard requirements?
- Are mechanical enforcement gaps assessed and proposed concretely without the review executing anything?
- Is testing-review shared machinery reused without changing its contracts?
- Do tests exercise installed CLI behavior in throwaway projects with a controlled provider boundary?
