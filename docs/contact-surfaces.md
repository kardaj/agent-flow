# Contact Surface Selection

Contact surfaces describe the repository boundary a change touches. Select them by ownership, not merely by transport or technology.

## HTTP And Service Boundaries

- Use `api` when the change owns, introduces, or modifies an HTTP contract. A brief that selects `api` uses the strict structured `### api` grammar so the owned endpoint contract is explicit and mechanically validated.
- Use `backend_integration` when a client application consumes its first-party application backend without owning or changing that backend contract. Describe only material client-consumption behavior and name the authoritative backend API specification rather than copying unchanged request schemas, response schemas, or server-side validation rules.
- Use `external_integrations` when the application talks directly to a third-party provider or service, such as a payment, mapping, or analytics provider. Provider-specific transport, failures, retries, timeouts, and test fakes belong there.

A change may select both `api` and `backend_integration` when it changes an owned endpoint contract and has independently material client-adapter behavior. Keep each subsection focused on its ownership boundary and do not duplicate unchanged schemas.

## Backend Integration Detail

When material, a `backend_integration` contract identifies the client/backend adapter boundary, links the authoritative API specification, records endpoint selection or routing, distinguishes inherited and endpoint-specific request headers, and describes request serialization, response/domain-model mapping, client-side error mapping, caching, retries, timeouts, and test fake expectations.

For example, a client may route global filter requests to `/filters` and system-scoped requests to `/systems/{system_id}/filters`. The brief records that routing decision, the established headers it forwards, mapping and failure behavior, and fake expectations. The backend API specification remains authoritative for unchanged endpoint schemas and validation rules.

## Authentication Boundary

Forwarding an established authentication header exactly as the backend specification defines it, or mapping an existing backend authentication failure into a client error, stays within `backend_integration`. Select `auth` in addition only when the change modifies login or session behavior, credentials, authorization policy, permissions, or another authentication contract.
