---
id: 0017-add-backend-integration-contact-surface
sequence: 17
slug: add-backend-integration-contact-surface
status: done
created_at: 2026-07-22T16:31:15+02:00
started_at: 2026-07-22T17:46:01+02:00
finished_at: 2026-07-22T18:00:53+02:00
branch: change/0017-add-backend-integration-contact-surface
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - tests
---
# Change Brief

## Request

Add a canonical `backend_integration` contact surface for client applications that consume an existing first-party backend API without owning or changing that API contract. Keep `api` for changes that introduce or modify HTTP contracts, keep `external_integrations` for third-party providers and services, and teach configuration, clarification, and review flows to apply this distinction consistently.

## Desired Behavior

Agent-flow should distinguish consuming a backend API from defining one. Client-application briefs should be able to describe routing, headers, adapters, serialization, response mapping, errors, caching, retries, and test fakes without restating an unchanged backend contract in the strict `### api` grammar. This reduces duplicated schemas and makes ownership explicit: the backend's canonical API specification remains authoritative.

New `web-app` and `swift-app` projects should enable `backend_integration` instead of `api` by default. `api` remains a recognized, selectable surface for client or server changes that actually own, introduce, or modify an HTTP contract, while `external_integrations` continues to describe third-party provider boundaries.

The first-run and later configuration prompts should understand this intent, not merely list the new surface. They should guide surface selection based on repository boundaries: use `backend_integration` for a client consuming its first-party application backend, `api` for owned HTTP contracts, and `external_integrations` for third-party providers. Clarification and brief-review prompts should apply the same distinction when authoring or assessing a brief.

Existing explicit configurations remain valid and unchanged. A client project that already enables `api` continues to receive the current strict API-contract authoring and validation behavior until a user intentionally changes its configured surfaces.

## Critical Contact Surfaces

### public_api

- canonical contact-surface catalog
  - purpose: expose `backend_integration` as a supported surface anywhere agent-flow enumerates or validates surface identifiers.
  - inputs:
    - `backend_integration`: canonical surface identifier.
    - project flavor: one of the existing supported flavor identifiers.
  - outputs:
    - catalog metadata includes a human-readable Backend integration label and aliases that describe first-party backend/API consumption without implying API ownership.
    - default surfaces for `web-app` and `swift-app` include `backend_integration` in place of `api`.
    - default surfaces for `python-backend` and `python-lib` remain unchanged.
  - errors: `backend_integration` no longer produces an unknown-surface configuration error or brief-validation warning/error; other unknown identifiers preserve current behavior.
  - compatibility: `api` and `external_integrations` remain canonical identifiers with their existing validation behavior; existing explicit `surfaces.enabled` lists are not automatically migrated or reinterpreted.
  - side effects: init, config help, prompt rendering, and brief validation expose the expanded catalog and updated client-flavor defaults through their existing commands.

- `.agent-flow/cli.sh agent config help`
  - purpose: enumerate configuration-supported contact-surface identifiers.
  - inputs: none beyond the current project installation.
  - outputs: `surfaces.enabled` includes `backend_integration` among its allowed identifiers.
  - errors: command and JSON error behavior remain unchanged.
  - compatibility: output schema and existing identifiers remain unchanged apart from the additive catalog value.
  - side effects: none.

### configuration

- contact-surface ownership model
  - `backend_integration`: a client application's consumption of its first-party/application backend, including endpoint selection, request construction, adapters, mapping, and client-side operational behavior.
  - `api`: an HTTP contract owned, introduced, or modified by the change; selecting it continues to require the strict structured `### api` contract.
  - `external_integrations`: a third-party provider or service boundary, including provider-specific transport and failure behavior.
  - `auth`: selected in addition to `backend_integration` when login/session behavior, authorization policy, credentials, or permissions change; merely forwarding established auth headers or mapping existing backend authentication failures stays within `backend_integration`.

- `backend_integration` brief contract guidance
  - location: durable clarify and brief-review prompt templates and their synced rendered prompts.
  - expected details when material:
    - client/backend adapter boundary.
    - authoritative API specification link or repository path.
    - selection or routing among existing endpoints without reproducing unchanged request and response schemas.
    - inherited and endpoint-specific authentication/request headers.
    - request serialization and response/domain-model mapping.
    - client-side error mapping.
    - caching, retries, and timeouts.
    - test fake expectations.
  - validation behavior: `backend_integration` is not added to the structured-surface validator and does not invoke the strict `### api` endpoint grammar.
  - ownership rule: briefs defer unchanged endpoint schemas and server-side validation rules to the named authoritative API specification; they include only client-consumption details that are material to the requested change.

- configuration and initialization guidance
  - location: durable configure and init-config prompt templates and their synced rendered prompts.
  - behavior: configuration agents distinguish `api`, `backend_integration`, and `external_integrations` by ownership and recommend the surface matching the inspected repository boundary.
  - client defaults: newly initialized `web-app` and `swift-app` configurations use `backend_integration` instead of `api`.
  - migration behavior: explicit existing `surfaces.enabled` lists survive sync unchanged, including lists that contain `api`; no automatic migration edits existing client configs.

- human documentation
  - behavior: durable repository documentation explains when to select `api`, `backend_integration`, or `external_integrations`, including the auth-header distinction and at least one client endpoint-selection example.
  - source of truth: documentation must agree with the catalog defaults and model-facing prompt guidance.

### packaging

- package-owned catalog and prompt assets
  - dependencies: no new runtime or development dependency.
  - entrypoints/scripts: no new CLI entrypoint or command; existing init, sync, configuration, validation, and help commands expose the new behavior.
  - generated assets: package prompt templates are the durable source and repository prompts are refreshed through `.agent-flow/cli.sh sync`.
  - compatibility constraints: preserve Python `>=3.11`, the existing structured `api` validator, config file schema, and supported flavor identifiers.
  - release/backward-compatibility expectations: downstream projects receive the new catalog and prompt guidance through the normal package/update and sync flow; explicit existing surface lists remain valid.

### tests

- catalog and flavor defaults
  - behavior under test: `backend_integration` is canonical; `web-app` and `swift-app` default to it instead of `api`; backend and library defaults remain unchanged.
  - fixture/fake boundary: direct catalog/default helpers for focused assertions, plus throwaway projects for user-visible init behavior.
  - command or gate expectation: run through `uv run --active`; include subprocess-style CLI coverage where generated configuration is the contract.
  - material negative cases: `api` disappears from the catalog, `external_integrations` changes meaning/default placement, or an unrelated flavor gains `backend_integration` by default.

- configuration validation and compatibility
  - behavior under test: intended configs and briefs accept `backend_integration` without unknown-surface findings, while unrelated unknown surface identifiers still fail as before.
  - fixture/fake boundary: mock throwaway projects with web, Swift, backend, and library configurations; no external services.
  - command or gate expectation: exercise existing config and brief validation commands from the throwaway project directory.
  - material negative cases: sync rewrites an explicit existing `api` surface list, or `backend_integration` is treated as a structured `api` payload.

- prompt and documentation behavior
  - behavior under test: rendered init-config, configure, clarify, and brief-review prompts consistently distinguish API ownership, first-party backend consumption, and third-party integration; clarification/review guidance names the proportional `backend_integration` contract details.
  - fixture/fake boundary: render or sync package templates in throwaway projects with applicable enabled surfaces rather than invoking a model.
  - command or gate expectation: verify package templates and synced rendered prompt output; documentation assertions may target stable selection guidance rather than whole-file snapshots.
  - material negative cases: configuration prompts merely list the new identifier without explaining intent, client consumption still requires `### api`, guidance encourages duplicating unchanged OpenAPI schemas, or auth guidance requires `auth` for simple forwarding of established headers.

## Context

The canonical surface catalog and per-flavor defaults live in `agent_flow/flavors.py`. `api` is currently labeled “API contracts,” but both client flavors include it by default, so a client-only integration change is driven into the structured API-contract format validated by `agent_flow/structured_surfaces.py` and `agent_flow/api_surface.py`.

The prompt templates already have distinct authoring rules for `api` and `external_integrations`, while configure and init-config currently render only enabled identifiers and labels without ownership-selection guidance. Adding the catalog entry alone would therefore make the identifier legal but would not resolve the conceptual ambiguity during setup or reconfiguration.

Configuration persists `surfaces.enabled`, and existing values overlay defaults. This makes an additive catalog change plus updated client defaults compatible with explicit existing configurations: new projects get the better default, while existing projects keep their selected surfaces unless a user changes them.

Configured canonical docs `<project-root>/ARCHITECTURE.md` and `<project-root>/docs/behaviors.md` were absent during clarification on July 22, 2026. Available guidance was `docs/testing.md` and [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md).

## Edge Cases

- A UI changes from `/filters` to `/systems/{system_id}/filters` based on resource scope while backend schemas remain unchanged. The brief uses `backend_integration`, links to the authoritative backend specification, and records only routing, header, mapping, error, cache/retry, and fake behavior material to the client change.
- A client and backend change an endpoint request or response schema together. The change selects `api` for the owned contract and may also select `backend_integration` when client adapter behavior is independently material.
- A client calls a payment, mapping, analytics, or other third-party provider directly. The change uses `external_integrations`, not `backend_integration`, unless a first-party backend boundary is also touched.
- A client forwards an established DomainAuth header exactly as documented. This belongs under `backend_integration`; `auth` is added only if credentials, sessions, authorization policy, permissions, or other auth behavior changes.
- An existing `web-app` or `swift-app` config explicitly lists `api`. Validation and sync preserve it, and briefs using it continue to require the strict API grammar.
- A config omits `surfaces.enabled`. Existing default-resolution behavior applies, so a client flavor receives the new `backend_integration` default when defaults are materialized.
- A brief lists both `api` and `backend_integration`. Each surface describes its own ownership boundary; the API section remains strict, while the client-integration section does not duplicate unchanged schemas.

## Behavioral Test Scenarios

- Initializing a `web-app` or `swift-app` throwaway project writes `backend_integration` in the default enabled surfaces and does not include `api` there.
- Initializing backend and library throwaway projects preserves their current default surface lists.
- Config help lists `backend_integration`, and intended-config validation accepts it while rejecting an unrelated unknown identifier.
- Syncing a client project whose explicit surface list contains `api` preserves that list byte-for-byte at the configuration-value level and keeps `api` available in rendered prompts.
- Validating a brief with `contact_surfaces: [backend_integration, tests]` and ordinary nested bullets under `### backend_integration` succeeds without invoking the strict API grammar.
- Validating a brief with `api` preserves all current structured API checks.
- Rendered configuration and initialization prompts explain the selection distinction among owned API contracts, first-party backend consumption, and third-party integrations.
- Rendered clarification and brief-review prompts define proportional `backend_integration` contract guidance, allow references to authoritative API specifications, and do not require unchanged endpoint schemas to be restated.
- Repository documentation gives the same three-way selection guidance and the global-versus-system filter routing example.

## Non-Goals

- Do not change, replace, or relax the strict `### api` grammar for briefs that select `api`.
- Do not generate, import, or validate OpenAPI specifications through `backend_integration`.
- Do not automatically migrate explicit existing project configurations or archived briefs from `api` to `backend_integration`.
- Do not add new project flavors or rename `swift-app` to a broader native-app flavor.
- Do not define client library architecture, HTTP transport implementations, caching policy, retry policy, or error taxonomies beyond the proportional brief-authoring guidance.
- Do not merge first-party backend consumption with third-party `external_integrations`.

## Open Questions

None.

## Accepted Assumptions / Risks

- Accepted decision: `backend_integration` replaces `api` in the default surfaces for new `web-app` and `swift-app` projects.
- Accepted decision: `backend_integration` represents first-party/application-backend consumption; `external_integrations` remains the third-party provider boundary.
- Accepted decision: existing explicit client configurations that enable `api` remain unchanged and retain strict API validation.
- Accepted decision: forwarding established authentication headers and mapping existing backend authentication failures are part of `backend_integration`; `auth` is additionally selected only for material auth behavior changes.
- Accepted decision: configuration and initialization prompts must explain surface intent and selection, not only enumerate identifiers.
- Risk: projects that intentionally omit `surfaces.enabled` receive the updated client-flavor defaults when defaults are resolved; this is the intended default evolution rather than an explicit-config migration.
- Risk: a single change can touch both API ownership and client consumption. Guidance must allow both surfaces without encouraging schema duplication.

## High-Level Implementation Notes

- Extend `SURFACE_CATALOG` and update `FLAVOR_SURFACES` in `agent_flow/flavors.py`; choose aliases that reinforce backend consumption and avoid reusing API-ownership wording.
- Keep `STRUCTURED_SURFACES` limited to `persistence` and `api` so `backend_integration` uses ordinary proportional nested bullets.
- Add the selection model and `backend_integration` contract guidance to durable prompt templates, including init-config, configure, clarify, and review-brief, then run `.agent-flow/cli.sh sync` to refresh generated prompts and embedded assets.
- Add or update durable human documentation for contact-surface selection; do not rely only on rendered prompts as documentation.
- Extend existing workflow tests at catalog, config, prompt-rendering, sync, and brief-validation boundaries, using throwaway project directories for CLI-visible behavior.

## Acceptance Criteria

- `backend_integration` is a recognized canonical contact surface and is accepted by config and brief validation without unknown-surface findings.
- New `web-app` and `swift-app` defaults include `backend_integration` instead of `api`; other flavor defaults remain unchanged.
- `backend_integration` does not invoke the strict structured `### api` validator, while existing `api` validation remains unchanged.
- Explicit existing configurations containing `api` remain valid and are not automatically rewritten by sync.
- Init-config and configure prompts explain when to choose `api`, `backend_integration`, or `external_integrations` and apply that distinction when recommending surfaces.
- Clarify and brief-review prompts distinguish API ownership from first-party backend consumption and define proportional `backend_integration` contract guidance.
- Auth guidance distinguishes forwarding existing backend headers/failures from changes to authentication, session, authorization, credential, or permission behavior.
- Durable documentation explains the three-way surface selection and includes a client routing example that defers unchanged schemas to the authoritative backend API specification.
- Package templates, rendered prompts, embedded workflow assets, and CLI help remain in sync through the supported sync workflow.
- Focused tests cover catalog recognition, flavor defaults, config compatibility, structured-validator isolation, prompt guidance, documentation, and throwaway-project CLI behavior.

## Review Checklist

- The new surface describes API consumption and does not imply that the client owns the backend contract.
- Client defaults change only for `web-app` and `swift-app`.
- Existing explicit `api` configurations and strict API brief validation remain backward compatible.
- Configuration/init, clarification, review, and human documentation use the same ownership terminology.
- `external_integrations` remains clearly third-party and `auth` remains independently selectable for material auth changes.
- Tests exercise generated configuration and prompts through user-visible throwaway-project boundaries where practical.
- Edited Python and Markdown files satisfy repository formatting rules, and generated prompts are updated through sync rather than hand edits.
