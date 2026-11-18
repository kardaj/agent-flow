---
id: 0037-journey-contact-sheets-and-scoped-runs
sequence: 37
slug: journey-contact-sheets-and-scoped-runs
status: todo
created_at: 2026-11-18T12:04:50+01:00
started_at:
finished_at:
branch:
project_flavor: python-lib
contact_surfaces:
  - public_api
  - external_integrations
---
# Change Brief

## Request

Make clear in the design review documentation, and in the `web-app` architecture recommendation, how user journeys and their screenshots relate: ideally one contact sheet per journey for a given variant, not a loose collection of screenshots. Let a design review run on one variant or a combination of variants instead of always capturing every variant. Journey filtering was dropped during clarification.

## Desired Behavior

A design review captures user journeys, so its images should be one contact sheet per journey per variant: one image showing a journey's steps in order, at that variant's theme and viewport. Documentation, the item 20 recommendation and the reviewer prompt describe this shape, so repositories build it and reviewers read each image as a journey instead of an unrelated screen. Agent-flow does not enforce it, because it does not know a repository's journeys; loose screenshots remain valid input.

A design review can also be scoped to part of the variant matrix for fast iteration. The caller selects variants by exact id, by theme, or by viewport. Agent-flow declares only the selected variants to the capture command, inventories and reviews only those, records the selection in the report, and tells reviewers the capture is partial so they do not report unselected variants as missing. Every journey is always captured. An unscoped run behaves as today. The design review loop may iterate with scoped runs but can only conclude `satisfied` after a full run: one whose report has `partial: false`, whether the options were omitted or selected every variant.

In this brief, "flavor" in the request means a design review variant (a theme × viewport pair), not a project flavor.

## Critical Contact Surfaces

### public_api

A CLI user or agent running `agent-flow design-review`, `agent-flow agent design-review`, `agent-flow agent review design` or `agent-flow agent prompt design-review` can add these repeatable options, alongside the existing `--component`:

- `--variant <id>`: an exact variant id such as `mobile-dark`.
- `--theme <id>`: every configured viewport in that theme.
- `--viewport <id>`: every configured theme at that viewport.

Values within one option combine as a union; `--theme` and `--viewport` together select their intersection. `--variant` cannot be combined with `--theme` or `--viewport`. Without these options every variant is selected. A capturing scoped run still empties the whole scope screenshots directory first, so images left by an earlier run for unselected variants are removed. Duplicates collapse. Because every theme is combined with every viewport, valid ids always select at least one variant. An id not configured for the selected scope or a forbidden combination fails before capture and before any provider launch, naming the option and listing the scope's valid ids.

The JSON report gains a wrapper-owned `selection` object:

- `partial`: boolean, true when the selected variants are a strict subset of the scope's variants.
- `variants`: array of the selected variant ids in configuration order.

The existing top-level `variants` array lists only the selected variants. Adding a field bumps `schema_version` to 3. The human report names a partial run and its variants in the scope line, such as `Design review (root, partial: mobile-dark): needs work`. Status rules are unchanged: a partial run is `satisfied`, `incomplete` or `needs work` from its own findings, documents and references, so `satisfied` with `partial: true` means the selected variants are clean and says nothing about unselected variants or comparisons with them. `agent prompt design-review` renders the same selection the review would use.

### external_integrations

A repository maintainer whose capture command agent-flow runs sees only the selected variants requested, so the command can capture just those and return quickly; a command that already honors the declared variants needs no change. If the command exits nonzero or leaves a selected variant without images, the review fails before any provider launch, as capture failures do today, naming the command or the empty variant. As today, a missing command fails before capture, and agent-flow waits for capture with no timeout, so a stalled command keeps the review waiting. The documentation recommends one contact sheet per journey per variant, named by journey id, with a journey index, and a script that accepts the same variant filter when run directly.

## Context

`docs/design-review.md` already says the repository owns screenshots "or contact sheets" and agent-flow owns where they go. Images are inventoried per variant with no journey notion, and the prompt lists flat image paths. Each run empties the scope directory, declares the full theme × viewport matrix and requires every variant to produce images. Narrowing is currently by component only. `web-app-architecture` version 3 item 20 recommends journeys driving behavior tests and screenshot capture, without saying what a journey produces. The `web-app-testing` standard already treats contact sheets as visual evidence.

## Edge Cases

- `--theme dark --viewport mobile` selects only `mobile-dark`; `--theme dark --theme light` selects every variant in either theme.
- Selecting every variant explicitly is equivalent to a full run, so `partial` is false.
- `--no-capture` with a selection inventories only the selected variant directories and still fails when one is missing or empty; other variant directories left by an earlier run are ignored.
- Selection options with a component scope validate against that component's themes and viewports.
- The taste lens compares across variants only within the selection; a route present in one selected variant and missing from another selected variant is still a `missing state`.

## Behavioral Test Scenarios

- An installed-CLI review with `--variant mobile-dark` and a fake capture command that records its environment: the command sees one variant, only that variant directory exists, only its images are inventoried and the report's `selection` and `variants` list only it with `partial: true`.
- `--theme dark` expands to every viewport in dark; `--theme dark --viewport mobile` yields the intersection; repeated values union and duplicates collapse.
- An unknown variant, theme or viewport id, or `--variant` combined with `--theme` fails before capture and before provider launch, naming the option and the valid ids; no capture marker is written.
- A selected variant that produces no images fails, naming it; an unselected variant's absence is not an error.
- A scoped capturing run over a directory holding images from an earlier full run leaves only the selected variant directories.
- `--no-capture --variant desktop-light` over a directory holding several variants inventories only `desktop-light`. `--no-capture --variant desktop-light` fails, naming the variant, when that directory is missing or holds no images.
- A clean partial run returns `satisfied` with `partial: true`, and the human report shows `partial` with that status; the documented loop does not stop on it.
- Selecting every variant explicitly, for example with every `--variant` id, reports `partial: false` and the capture command sees the full matrix.
- A full run without options produces schema version 3 with `partial: false` and all variants, and the capture command sees the full matrix.
- A component-scoped selection validates against that component's table.
- The same selection and the same invalid selections behave identically through `agent-flow design-review` (human report naming the partial scope, or a human diagnostic before capture), `agent-flow agent design-review` and `agent-flow agent review design` (JSON report, or a versioned JSON error before capture), and `agent-flow agent prompt design-review` (rendered prompt, or an error).
- `agent prompt design-review --variant desktop-light` lists only that variant's images and states the partial scope and instructs the reviewer not to report unselected variants as missing.
- Rendered documentation and the `web-app` architecture prompt describe one contact sheet per journey per variant, in both the shared-server and port-fake recommendation branches, and the architecture schema accepts `web-app-architecture` version 4.

## Non-Goals

- Journey selection or filtering, and any journey-related environment variable.
- Enforcing contact sheet shape, image counts per journey or file naming.
- Composing contact sheets or running journeys in agent-flow.
- New configuration keys, new variant dimensions such as app brands, or per-lens selection.
- Keeping images from earlier runs for unselected variants during a capturing run.

## Open Questions

None.

## Accepted Assumptions / Risks

- The user approved on 2026-11-18: "flavor" means a variant, selectable by exact id, theme or viewport; one contact sheet per journey per variant is documented and prompted guidance, not enforced; agent-flow exposes selection options and narrows `AGENT_FLOW_DESIGN_VARIANTS`; empty selected variants still fail; partial runs empty the directory, review only the subset, record the selection and tell reviewers the capture is partial; the design review loop concludes `satisfied` only after a full run; and the item 20 rewording bumps `web-app-architecture` to version 4.
- The user then removed journey filtering from scope on 2026-11-18.
- The user approved on 2026-11-18 that a clean partial run returns `satisfied` for its selected variants under the existing status rules, with `partial: true` distinguishing it; only the loop requires a full run.

## High-Level Implementation Notes

- Selection resolves in `agent_flow/design_review.py` next to `select_scope` and `variants`, before capture, and feeds capture, inventory, prompt rendering and report assembly from one resolved value.
- The `--no-capture` and prompt paths reuse the same resolution so prompt and review never disagree.
- Capture contract: `AGENT_FLOW_DESIGN_VARIANTS` keeps its object shape but lists only the selected variants. Agent-flow still empties the scope's screenshots directory and creates only the selected variant directories. Recommended contact sheet path: `<variant directory>/<journey-id>.<ext>`, with the journey index as a `.md` or `.json` context file.
- Update `docs/design-review.md` (capture contract, invocation, report, loop), `docs/architecture-review.md`, `agent_flow/assets/templates/prompts/design-review.md.j2`, `agent_flow/assets/templates/partials/design-review-recommendation.md.j2` (both the shared-server and port-fake wording), and the `web-app` version in `agent_flow/practice_review.py`. Also align `docs/contact-surfaces.md` (schema version and reviewed variants), `docs/harness-integration.md` (selection options) and the variant-requirement wording in `agent_flow/config.py`.

## Acceptance Criteria

- Documentation, the reviewer prompt and the item 20 recommendation state that a journey produces one contact sheet per variant, with the recommended file naming and journey index.
- The four entry points accept `--variant`, `--theme` and `--viewport` with the selection rules above and fail early on invalid selections.
- The capture command receives only the selected variants; only selected variants are inventoried, required and reviewed.
- The report is schema version 3 with `selection`; the human report names partial runs.
- Reviewer prompts for partial runs state the selection and forbid reporting unselected variants as missing.
- The design review loop documentation requires a full run, a report with `partial: false`, before concluding `satisfied`.
- `web-app-architecture` is version 4; unscoped runs otherwise behave as before.

## Review Checklist

- Selection rules, failure messages and report fields match across all four entry points.
- Capture commands that already honor `AGENT_FLOW_DESIGN_VARIANTS` work unchanged.
- No enforcement of contact sheet shape slipped in.
