---
id: 0030-add-typescript-backend-testing-review-standard
sequence: 30
slug: add-typescript-backend-testing-review-standard
status: done
created_at: 2026-11-07T19:30:00+01:00
started_at: 2026-11-08T07:16:23+01:00
finished_at: 2026-11-08T08:32:48+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
---
# Change Brief

## Request

Add `typescript-backend` to the testing-practices review. No existing TypeScript backend is a clear reference, so derive the standard from the bundled `python-backend` standard and adapt it to TypeScript services.

## Desired Behavior

`agent-flow testing-review --flavor typescript-backend` assesses a TypeScript backend against a bundled `typescript-backend-testing` standard, version 1, instead of failing as an unsupported flavor. Monorepo components declared as `typescript-backend` gain that standard in the composite assessment instead of reporting a missing-standard limitation.

The standard keeps the fourteen `python-backend` items and their philosophy. Scenarios build worlds through product events and act through public interfaces (HTTP, queue or cron consumers, scripts). They use a shared harness and stateful fakes at outside-world boundaries, assert the behavioral contract, validate API contracts, cover an exhaustive authorization matrix, and place coverage by responsibility. Each item is adapted to TypeScript and stays neutral about framework, runtime and test runner:

- **Naming:** scenarios use nested `describe("<component>")` / `describe("when <condition>")` / `it("should <behavior>")` blocks. The `should` and `when` parts are optional but preferred, as in the Python convention. A repository's existing equivalent convention is respected.
- **Harness:** it covers application composition with injected bindings, such as database, key-value, object storage, queue, secrets and clock, plus per-test isolation, synchronous or awaited background work, and cleanup. It works whether the runtime is Node, Bun, Deno or a Workers-style platform.
- **World building:** worlds are not built by hand-written SQL inserts, query-builder or ORM internals, or direct binding writes that stand in for product events.
- **Simulation:** module mocking (`vi.mock`, `jest.mock`, `mock.module`) and global patching of `fetch`, timers or `Date` replace injected controls only for an unreachable environment failure, with a minimal, justified surface. Fake timers are allowed only through the harness's clock control.
- **Contract validation:** responses are validated against the published contract (OpenAPI or the repository's schema definitions) rather than re-declared shapes. Validation is disabled only to send deliberately malformed requests.
- **Infrastructure suites:** migrations, binding adapters, and query or round-trip budgets live in focused suites.
- **Type checking:** it is part of the verification path. Type-level assertions do not replace behavioral scenarios.

The repository-guide section lists the same kinds of local bindings as `python-backend`: runner and assertion conventions, the harness and client factories, the world-builder API, approved exceptions, matrix and infrastructure suite locations, and legacy suites.

## Critical Contact Surfaces

### public_api

A CLI user runs `agent-flow testing-review --flavor typescript-backend`, `agent testing-review --flavor typescript-backend`, or `agent prompt testing-review --flavor typescript-backend`. Each succeeds like the other supported flavors: an initialized `typescript-backend` project needs no flag, and the report carries standard `typescript-backend-testing` version 1, with checklist items `1` to `14`. The unsupported-flavor diagnostic no longer lists `typescript-backend` as missing, and its list of supported flavors includes it. In a monorepo report, a `typescript-backend` component's `standards` inventory contains this standard, and the component no longer carries a missing-standard limitation. Other flavors' standards, versions and reports are unchanged.

## Context

The flavor catalog already contains `typescript-backend` for workflow guidance and monorepo components, with python-backend's contact surfaces, but `testing-review` has no standard for it. Each existing standard was added as a self-contained template plus a registry entry: `python-backend`, then `swift-app`, then `web-app`. The `python-backend` standard was distilled from a set of Flask services. Its principles do not depend on Python, but its wording mentions ORM sessions, `setUp`, and snake_case test names.

## Edge Cases

- A TypeScript backend using a runner other than the one the standard's examples suggest is assessed against its own conventions; neither the runner nor the naming syntax is a gap on its own.
- A Workers-style backend whose platform bindings can only be simulated by a local emulator: the emulator counts as real isolated infrastructure for adapter contracts. Ordinary scenarios still use the harness's injected fakes where they decide behavior.
- A repository with no published API contract gets item 12 recorded as a gap or as not applicable with a reason, depending on whether it serves external clients.

## Behavioral Test Scenarios

- From a throwaway project, run each testing-review entry point with `--flavor typescript-backend` against the provider fake. Confirm the prompt contains the `typescript-backend-testing` v1 checklist with fourteen items, and that a valid report is accepted in human and JSON form.
- Reject a report whose checklist lacks an item, uses the `python-backend-testing` id, or uses a wrong version.
- An initialized `typescript-backend` project without `--flavor` selects the standard.
- A monorepo fixture with a `typescript-backend` component requires that standard in the component's inventory, and validates the composite report without a missing-standard limitation for it. Other components without standards still require one.
- Existing flavors' scenarios and the unsupported-flavor diagnostic for remaining flavors (`swift-lib`, `python-cli`) still pass.
- Record a review of the rendered prompt as evidence that the standard reads correctly.

## Non-Goals

- Standards for `swift-lib` or `python-cli`.
- Changing the `python-backend` standard or its version.
- Distilling the standard from a specific TypeScript repository, or prescribing a runtime, framework or test runner.

## Open Questions

None currently; independent brief review may identify further material choices.

## Accepted Assumptions / Risks

- The user asked for a typescript-backend testing standard in a brief separate from 0029. They stated that no clear TypeScript example exists and that the standard should be inferred from `python-backend`.
- The `describe`/`it` naming adaptation is a direct translation of the Python convention, adopted under that instruction. It is low-risk because repositories' existing equivalent conventions are respected.
- Without a reference repository, some adapted items may need revision after the first real assessment; that would be a version bump.

## High-Level Implementation Notes

- Add `agent_flow/assets/templates/standards/typescript-backend-testing.md.j2`, and register it in `STANDARDS` and `CHECKLIST_SIZES` in [agent_flow/testing_review.py before the refactor](https://github.com/kardaj/agent-flow/blob/2bc4cc42eecfb3197af6386b3546f61439266192/agent_flow/testing_review.py) with 14 items.
- Update `docs/testing-review.md` and the flavor lists in `docs/contact-surfaces.md` and `docs/harness-integration.md`, following the web-app standard commit. Update the monorepo tests that currently use `typescript-backend` as the example of a missing standard so they use a flavor that remains unsupported.
- If brief 0029 lands first and generalizes the review mechanism, register the standard through the generalized registry instead.

## Acceptance Criteria

- `typescript-backend` is a supported testing-review flavor, with a bundled `typescript-backend-testing` v1 standard of fourteen numbered items, adapted from `python-backend` and neutral about runtime and runner.
- Single-project and monorepo assessments use and validate the standard, and existing flavors' behavior is unchanged.
- Documentation lists the new standard and its derivation.
- The required local verification steps pass, and rendered-prompt evidence is recorded.

## Review Checklist

- Does each of the fourteen items keep the python-backend intent while removing Python- and ORM-specific wording?
- Is the standard free of a required runtime, framework, runner or library?
- Are monorepo tests that relied on `typescript-backend` lacking a standard updated without losing coverage of the missing-standard path?
