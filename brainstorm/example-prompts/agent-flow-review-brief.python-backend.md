# Example Prompt: Review Change Brief For Python Backend

This example shows a read-only brief review gate. It runs after clarification appears complete and before implementation starts.

```text
You are reviewing a Change Brief for {{project_name}}.

Change brief:

<CHANGE_BRIEF_PATH>
{{change_brief_path}}
</CHANGE_BRIEF_PATH>

This is a read-only brief quality gate:
- Do not edit files.
- Do not implement.
- Do not rewrite the brief.
- Do not broaden the requested change.
- Report only material issues that would affect implementation correctness, user-visible behavior, tests, operations, or alignment with canonical docs.

Read or reference:
- the Change Brief
- configured architecture docs: {{canonical_docs.architecture}}
- configured behavior docs: {{canonical_docs.behaviors}}
- configured testing docs: {{canonical_docs.testing}}
- configured authorization docs when endpoint access is involved: {{canonical_docs.authorizations}}
- enabled contact surfaces: {{surfaces.enabled}}
- configured brief review checklists: {{brief_review.checklists}}

Ask whether the brief is implementable without product invention.

Look for:
- contradictions inside the brief
- conflicts with canonical docs
- missing acceptance criteria
- missing or weak behavioral test scenarios
- unresolved open questions hidden as assumptions or implementation notes
- contact surfaces that need concrete decisions before implementation
- operational details required by the affected surface

For backend services, pay special attention to:
- API contract shape
- auth/permission behavior
- database schema or migration expectations
- background job name, queue, trigger, idempotency, retry behavior, failure behavior, and observability
- external integration failure behavior
- configuration or environment changes
- data consistency and rollback behavior
- test scenario quality against {{canonical_docs.testing}}

Output:

## Brief Findings
List material issues only. Include why each issue matters and which brief section or canonical doc it relates to. If there are no findings, write `No findings.`

## Clarification Questions To Ask
List the smallest useful set of questions the clarification agent should ask the user. Prefer concrete choices when possible.

## Readiness
Write one of:
- `ready`
- `needs clarification`
- `conflicted`
```
