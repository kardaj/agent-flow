# Contact Surface Selection

A contact surface is a part of the change that someone outside the change depends on. Name that person, then describe what they do, what they observe, and what fails and how. A brief lists a surface only when the change alters that person's experience or contract. Select the surface by whose contract changes, not merely by transport or technology.

The person may run a CLI command, write configuration, import a library, call an API, operate a service, or use an app. An adapter, test fake, argument table, or internal retry loop is not a contact surface by itself. Put material implementation choices in `High-Level Implementation Notes` and behavior to prove in `Behavioral Test Scenarios`.

## HTTP And Service Boundaries

- Use `api` when the change owns, introduces, or modifies an HTTP contract that an API client calls. Describe what the client sends, receives, and sees on failure. The strict structured `### api` grammar remains required so that client can read the schema and the CLI can validate it.
- Use `backend_integration` when a client application consumes its first-party application backend without owning or changing that backend contract. Describe what the app user sees when the client selects data, displays it, or handles a failure. Name the authoritative backend API specification instead of copying unchanged schemas or server-side validation rules.
- Use `external_integrations` when an application user depends on a direct third-party provider or service, such as a payment, mapping, or analytics provider. Describe what that user sees when provider data arrives, is delayed, or fails. Put provider transport and test fake details in implementation notes only when material.

A change may select both `api` and `backend_integration` when it changes an owned endpoint contract and independently changes what the app user sees. Keep each subsection focused on its user and do not duplicate unchanged schemas.

## Installed Review Providers (`external_integrations`)

Agent-flow launches installed Codex or Claude CLIs as separate non-interactive reviewers from the project root with the canned review prompt rendered in memory from package templates and `.agent-flow/templates` overrides, plus native read-only controls. The provider owns workspace exploration, hosted authentication, transport, and its emitted format. Agent-flow owns literal process arguments, streaming and optional complete stdout/stderr logs, and exit-status propagation; it does not retry, fall back, prepare evidence, or record clean gates automatically.

Use `agent review brief --target <brief>` or `agent review implementation`, optionally with `--agent codex|claude` and `-o/--output <log>`; `agent gate review --gate <gate>` supports the same options. Relative log paths belong to the caller's directory. Logs overwrite existing content and protect the explicit target and implementation review's existing current brief (including symlink/hard-link aliases). Open failure prevents launch; write failure preserves partial output and drains the reviewer to completion, with a nonzero child status taking precedence over logging errors.

`review.provider` selects the reviewer and follows `adapters.default` when omitted; `--agent codex|claude` overrides it for one call. `review.codex.model` and `review.codex.effort` default to a Codex model at high reasoning effort, and `review.claude.model` is required whenever Claude is selected, with optional `review.claude.effort` passed as `--effort`. Configure each provider executable and extra arguments under `adapters.codex` and `adapters.claude`. Provider availability is inferred from the configured command on `PATH`; a missing executable fails the review with `configured <provider> command not found: <command>`. Review-only model/effort settings do not affect owner launches. Extra arguments conflicting with wrapper-owned model, read-only, output, or permission options are rejected even when identical; remove those arguments or use the dedicated reviewer settings. Non-conflicting arguments remain usable.

## Backend Integration Detail

When material, a `backend_integration` entry links the authoritative API specification and explains which existing data the app user receives, when it changes, and what error they see if the backend fails. Endpoint selection belongs here when it changes the user's result. Header forwarding, serialization, mapping, caching, and test fake design belong in implementation notes only if they guide a material implementation choice.

For example, a user asking for global filters sees results from `/filters`, while a user asking for one system sees results from `/systems/{system_id}/filters`. The brief records that visible selection and what happens if either request fails. The backend API specification remains authoritative for unchanged endpoint schemas and validation rules.

## Authentication Boundary

Forwarding an established authentication header exactly as the backend specification defines it, or showing an existing backend authentication failure to the app user, stays within `backend_integration`. Select `auth` in addition only when a user sees changed login or session behavior, credentials, authorization policy, permissions, or another authentication contract.
