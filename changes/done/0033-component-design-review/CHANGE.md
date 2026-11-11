---
id: 0033-component-design-review
sequence: 33
slug: component-design-review
status: done
created_at: 2026-11-11T14:22:50+01:00
started_at: 2026-11-11T16:20:34+01:00
finished_at: 2026-11-11T17:37:21+01:00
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

A `web-app` component of a monorepo, such as PennyBird, should be able to run its own design review, scoped to that component. For now the design review stays out of the implementation loop: it is a self-contained design alignment review, like the architecture and testing reviews.

## Desired Behavior

A monorepo author can give each `web-app` component its own design review: its own capture command, design documents, themes and viewports. An agent asked to review a component's design runs `agent-flow agent design-review --component <id>`, fixes the findings and reviews again until the report is `satisfied`. Every iteration recaptures. An image the reviewer cannot read is reported as a `defect` finding, and a missing state as a `missing state` finding, so both keep the report at `needs work` and are fixed like any other finding. `pattern` findings do not block and are reported as backlog. The loop stops before `satisfied` in two cases, after the agent fixes everything else: a finding that needs a product decision, such as a `guidance conflict`, which it puts to the user; and an `incomplete` report, which now means only that a configured document could not be read, an access problem rather than a design defect, so the agent tells the user which document to make readable. Each component's screenshots and report stay separate from every other scope, and the reviewer judges only that component's UI.

The design review is no longer part of the implementation workflow. Implementing a brief that enables the `ui` surface no longer requires a design review loop before the implementation quality gate, whether the table is at the root or on a component. The design review becomes a standalone loop that the user starts, alongside the architecture and testing reviews.

A root `[design_review]` table keeps its configuration, capture and review behavior, and remains the default scope; its reports gain `component: null`.

## Critical Contact Surfaces

### configuration

- A monorepo config author adds `[components.<id>.design_review]` with the same keys, defaults and validation as the root table. Everything in it is relative to the source checkout, like every other component setting:
  - `capture`: required argv, run from the source root exactly as the root table's is, so a component's command names its own directory, for example `["bun", "--cwd", "web", "run", "contact-sheet"]`.
  - `docs`: optional checkout-relative Markdown paths inside the checkout; a missing document fails when the review runs, before capture.
  - `themes`: optional, defaulting to `["light", "dark"]`.
  - `viewports`: optional, defaulting to desktop 1440×900 and mobile 390×844.
- The component's ID must be a safe directory name, because it names the component's screenshots directory: it matches `[A-Za-z0-9][A-Za-z0-9._-]*` and is neither `.` nor `..`. Otherwise configuration loading fails with a diagnostic naming the component. Components without a design review table are unaffected.
- The table is accepted only when that component's flavor is `web-app`. On any other component it fails configuration loading with a diagnostic naming the component and the key, as other component settings do.
- Root and component tables can coexist, and several components can each have one. Today's rejection of component tables is removed.
- `[architecture_review] design_review = false` still disables the recommendation for the whole repository.

### public_api

- An agent or user running a design review in a monorepo picks the scope with `--component <id>`; one in a single-project repository keeps running the same commands without it. Every scope failure happens before capture, so they never lose screenshots or wait for a provider on a wrong selection.
- `agent-flow design-review`, `agent-flow agent design-review`, `agent-flow agent review design` and `agent-flow agent prompt design-review` accept `--component <id>`.
- **Selecting a scope:** with `--component`, the command uses that component's table. Without it, the command uses the root table. With no root table and exactly one component table, it uses that component. Otherwise it fails before capture and lists the choices, as `root` and/or the component IDs.
- **Errors:** an unknown component ID, a component without a table, or a request with no table anywhere fails before capture. Agent entry points print the versioned JSON `error` object with code `design_review_failed`; the root command prints a human diagnostic.
- **Report:** the JSON report keeps `schema_version: 1` and gains `component`: the component ID, or `null` for the root.
- **Unreadable images become defects**, for every scope including the root: a screenshot the reviewer cannot open is still marked `unreadable` in `screenshots`, and the report must also carry a `defect` finding citing it, with the failure as evidence and a correction to the capture. Such a finding is the only one that may cite an unreadable screenshot. The report is then `needs work`; `incomplete` remains only for unreadable configured documents. A report that marks an image `unreadable` without that defect is invalid and, if not repaired, fails with `design_review_failed`.
- **Prompt:** `agent prompt design-review --component <id>` renders the prompt for that scope, with its current inventory and without capture.
- **Implementation:** the implementation prompt no longer contains a design review section, for any configuration or brief.

### observability

- The user or agent reading a design review result can tell which scope was reviewed from the report's `component` field.
- The human report and the JSON `capture.directory` show which scope's screenshots were reviewed. Each component has its own screenshots directory, so a component review never empties another scope's images.

### external_integrations

- The user relying on the reviewer provider (Codex by default, Claude with `--agent claude`) gets findings about one scope only: the prompt names the component, its path and its configured documents, and tells the reviewer to judge only that component's UI. Provider outcomes are unchanged: images the provider cannot open produce `defect` findings and a `needs work` report with exit zero; a report the provider cannot make valid fails with `design_review_failed`; provider failures and nonzero exits fail with `design_review_failed`. Agent-flow waits for a slow provider with no added timeout, as today.

## Context

Brief 0031 added a design review configured only by a root `[design_review]` table, and configuration loading rejects component tables. It also made the implementation workflow require the design review loop before the quality gate whenever the table exists and the active brief enables `ui`.

In a monorepo, component settings use paths relative to the source checkout (`docs/monorepos.md`). App UI is described under `Component Changes › ### <id>`, and briefs, workbooks and gates stay repository-wide. Item 20 of the `web-app` architecture standard already recommends design review in every `web-app` scope, including components, but it can only point at the root table.

The architecture and testing reviews are standalone agent commands. They are not part of the implementation workflow: an agent asked to use one runs it, acts on the report and runs it again.

## Edge Cases

- A component table on a component that is not `web-app` fails configuration loading, naming the component.
- A root table only and no `--component`: the root is reviewed, exactly as today.
- Root and component tables, and no `--component`: the root is reviewed.
- No root table and two component tables, and no `--component`: fails, listing both IDs.
- `--component` naming an unknown ID or a component without a table fails, listing the available scopes.
- `--component` in a repository without components fails the same way.
- A component at path `.`: its screenshots still live in its own component directory.
- `--no-capture` with `--component` reviews that component's existing screenshots only.
- A brief enabling `ui` in a repository with `[design_review]`: the implementation prompt has no design review section and the quality gate does not wait for one.

## Behavioral Test Scenarios

- In a throwaway monorepo with two `web-app` components, each with a design review table and a fake capture command that records its working directory and environment: `agent design-review --component web` runs that component's capture from the source root with that component's variants and screenshots directory, and the fake provider's report is validated with `component: "web"`. The other component's screenshots are untouched.
- A root table only: `agent design-review` without `--component` behaves as before, with `component: null`.
- No root table and one component table: no `--component` selects that component.
- Root and component tables together: no `--component` selects the root, and `--component web` selects the component.
- The operator-only `design-review` command and the `agent review design` alias accept `--component web` and review the same scope as `agent design-review --component web`; the root command prints its human report, which names the component.
- No root table and two component tables: no `--component` fails with `design_review_failed`, listing both IDs, and launches no capture or provider.
- An unknown ID, a component without a table, and `--component` without components each fail before capture and list the scopes.
- No root table and no component table, without `--component`: fails with `design_review_failed` before capture, launching no capture or provider.
- A component table on a component whose ID is `..`, contains `/`, or starts with `.` fails configuration loading, naming the component, before any capture or cleanup; the same ID without a design review table still loads.
- A component table on a `python-lib` component fails configuration loading, naming the component, and the root table's existing validation cases also fail inside a component table, component-qualified.
- Component `docs` relative to the source checkout are read and listed in the report, and a missing one fails before capture.
- `agent prompt design-review --component web` renders that component's scope and inventory without running capture.
- `--no-capture --component web` reviews only that component's existing screenshots.
- With root and component tables, a root review leaves the component's screenshots intact and a component review leaves the root's intact.
- A fake provider reporting a `missing state` finding keeps that kind, and the report is `needs work`.
- A fake provider that cannot open one image returns it `unreadable` with a `defect` finding citing it: the report is `needs work` and exits zero. The same report without the defect gets one repair run, then fails with `design_review_failed`. An unreadable document alone still yields `incomplete`.
- In embedded and stealth mode, component screenshots land in their per-component directory and never in the source checkout in stealth.
- The rendered implementation prompt, with `[design_review]` configured and a brief enabling `ui`, contains no design review section, in both modes.
- The architecture review prompt for a monorepo with a `web-app` component points its design review recommendation at that component's own table, and with `design_review = false` the item is still marked not applicable.

## Non-Goals

- Running the design review in the implementation workflow, or gating implementation on it.
- Reviewing several scopes in one invocation, or combining reports.
- A loop prompt, skill or workbook records for the design review loop.
- Component tables for flavors other than `web-app`, or a flavor check on the root table.
- Changes to the rubric, the capture contract or the provider policy, and report rule changes beyond the unreadable-image defect.

## Open Questions

## Accepted Assumptions / Risks

- The user decided that a `web-app` component is enough to be eligible and that the review then applies to that component (2026-11-11).
- The user decided to keep the design review out of the implementation loop: a self-contained design alignment review, like the architecture and testing reviews (2026-11-11).
- The user approved: component tables only on `web-app` components, coexisting with the root table; the `--component` selection rules; per-component screenshots directories and the `component` report field (2026-11-11).
- The user decided that unreadable or missing images are findings that need fixing: the reviewer reports an unreadable image as a `defect` (missing states keep their `missing state` kind), and the standalone loop has no `incomplete` limitation exit (2026-11-11).
- The user decided that an `incomplete` report (an unreadable configured document) stops the loop: the agent fixes everything else and tells the user which document to make readable (2026-11-11).
- The user decided that a component with a design review table must have an ID that is a safe directory name, rejected at configuration loading otherwise, rather than encoding IDs into directory names (2026-11-11).
- The user decided that everything in a component table is relative to the source checkout, `capture` included, for one path rule across the configuration; component commands name their own directory (2026-11-11).

## High-Level Implementation Notes

- Screenshots directories: the root keeps `changes/current/design-review/screenshots` (embedded) and `design-review/screenshots` under local state (stealth). Components use `.../design-review/components/<id>/screenshots` under the same base.
- The prompt names the component and its path, and tells the reviewer to judge only that component's UI.
- Remove the `design_review_loop` context and the implementation-workflow section, with their tests. Update `docs/design-review.md` (configuration, invocation, report, replacing the implementation loop section with the standalone loop), `docs/monorepos.md`, `docs/storage-modes.md`, `docs/contact-surfaces.md`, `docs/harness-integration.md`, `docs/architecture-review.md`, the configure prompt and the design review recommendation partial.
- Invalid reports, including an unreadable image without its defect, keep the existing single repair run before failing.
- `docs/design-review.md` describes the standalone loop from Desired Behavior, replacing the implementation loop section and its `incomplete` limitation exit. The report's status rules are unchanged.

## Acceptance Criteria

- Component design review tables for `web-app` components load, run and report as specified, and are rejected elsewhere.
- `--component` works on all four design review entry points, with the selection rules and failures above.
- Component screenshots and reports are isolated per scope, in both storage modes.
- The implementation workflow contains no design review loop.
- The documented standalone loop recaptures every iteration, ends only at `satisfied`, at a finding needing a product decision, or at an `incomplete` report naming the unreadable document, reports unreadable images as `defect` findings and missing states as `missing state` findings, both blocking `satisfied`, and reports `pattern` findings as backlog.
- Docs and prompts describe the standalone loop and component scopes, and the installed CLI tests cover the scenarios above.

## Review Checklist

- Root-only repositories behave as before, except that the implementation loop is gone.
- Every failure happens before capture and before a provider launch.
- No component review touches another scope's screenshots.
