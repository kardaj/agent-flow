---
id: 0034-two-lens-design-review-with-design-system-alignment
sequence: 34
slug: two-lens-design-review-with-design-system-alignment
status: done
created_at: 2026-11-12T16:08:58+01:00
started_at: 2026-11-12T16:45:33+01:00
finished_at: 2026-11-13T08:50:02+01:00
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

Design review should cover two independent judgments from one command: design taste, and alignment with the repository's design system, wherever that design system lives (Figma or anything else its docs link to). dashboard-web cannot yet replace its two parallel reviews (`<dashboard-web>/prompts/design-review.md` and `<dashboard-web>/prompts/design-system-review.md`) with `agent-flow agent design-review`: there is one reviewer, nothing enforces that the design system was inspected, and an unreachable Figma library never affects the status.

## Desired Behavior

A design review now runs two independent reviewers in parallel on the same captured screenshots: a taste lens, which is today's canned rubric, and a design-system alignment lens, which compares the UI with the design system described by the repository's design-system docs. The alignment lens runs only when the repository configures design-system docs. The overall report is `satisfied` only when both lenses are, so an agent's design review loop cannot finish while either the product critique or the design-system fidelity still has material findings.

The design system is declared through docs, not a URL setting or a reference-capture script. Docs may link to external sources such as a Figma library; reviewers open them with their own tools, and the repository is responsible for giving its reviewers that access. When a reviewer needs an external source that a configured doc links as an authority and cannot open it, the reviewer records it as inaccessible and stops judging what depended on it. That lens is then `incomplete` instead of silently passing, so the loop stops and tells the user what to make accessible. This applies to both lenses.

Repositories steer each lens with docs in three buckets: shared docs (features, behaviors, screen graph, journeys, shared UI conventions) go to both reviewers; taste docs add local rules to the taste rubric; alignment docs describe the design system, its links, which themes it covers directly, how other themes translate, its component families, and the repository's local components and deliberate deviations. A deviation that an alignment doc declares is intentional. Documenting local components is optional: a component with no design-system equivalent is still judged against the design system's visual language, but its absence from the design system is never a finding by itself.

The alignment report states, per component family it saw, whether the UI is aligned, drifts, has no design-system equivalent, or could not be assessed because its source was inaccessible, citing the doc section or external source it used. Among those verdicts, only drift and inaccessible sources block `satisfied`; the alignment lens otherwise follows the same finding and status rules as the taste lens. Agent-flow cannot prove a reviewer opened an external source, but it rejects cited sources that no configured doc links, so a reviewer cannot invent its authority.

Existing configurations keep working: their `docs` become shared docs and only the taste lens runs, with today's findings and status rules plus the inaccessible-reference rule, in the new report shape. A taste-only review whose docs link an external source the reviewer needs but cannot open therefore becomes `incomplete`, where today it is only a limitation.

## Critical Contact Surfaces

### configuration

- A config author keeps `[design_review]` and `[components.<id>.design_review]` as they are. Their `docs` are now the shared docs, given to both lenses.
- The author adds optional subtables `[design_review.taste]` and `[design_review.alignment]`, or `[components.<id>.design_review.taste]` and `[components.<id>.design_review.alignment]`. Each accepts only `docs`: checkout-relative Markdown paths inside the source checkout, validated like the existing `docs`. `[design_review.alignment]` needs a non-empty `docs` list. Unknown keys, invalid paths and an empty alignment `docs` fail configuration loading with the qualified key, such as `components.web.design_review.alignment.docs`. Missing or directory doc paths fail when the review runs, before capture.
- Without an alignment subtable, only the taste lens runs. The taste lens always runs; there is no setting to disable it.
- A path listed in more than one bucket is given once to each lens that receives it.

### public_api

- An agent or user runs the same entry points as today: `agent-flow design-review`, `agent-flow agent design-review`, `agent-flow agent review design`, all with `--component`, `--no-capture`, `--agent`, `-o` and `--verbose`. Capture runs once; both lenses then review the same inventory in parallel.
- **Report:** `agent design-review` returns one JSON object; the schema-1 report is no longer produced. Its fields:
  - `schema_version`: `2`.
  - `status`: the aggregate status, defined below.
  - `summary`: the aggregate summary.
  - `component`: wrapper-owned, as described in the [design review report](../../../docs/design-review.md#report).
  - `capture`: wrapper-owned, as today.
  - `variants`: wrapper-owned, as today.
  - `reviews`:
    - `taste`: a lens report.
    - `alignment`: a lens report, or `null` when no alignment docs are configured.
- **Lens report fields:**
  - `status`: the lens status, defined below.
  - `summary`: the lens summary.
  - `documents`: as today, listing the docs that lens received.
  - `screenshots`: as today.
  - `findings`: as today, with the authority extension below.
  - `limitations`: as today.
  - `references`: external sources the lens needed, described below.
  - `families`: alignment only, described below.
  - `reviewer`: wrapper-owned provider, model, effort, session and `repair` metadata for that lens.
- **Aggregate status:** `needs work` when either lens is `needs work`; otherwise `incomplete` when either lens is `incomplete`; otherwise `satisfied`. A valid review exits zero whatever its status.
- **Coverage:** each lens lists every inventoried image exactly once with notes, and every document it received exactly once, under the existing rules.
- **References:** each lens lists in `references` every external source it needed, one entry each, with:
  - `url`: exactly a link that appears in that lens's configured docs (shared plus its bucket). Node or page detail within that source goes in notes, evidence and family entries.
  - `status`: `opened` or `inaccessible`.
  - `notes`: what it showed, or why it could not be opened.

  An `inaccessible` reference makes the lens `incomplete` unless a material finding makes it `needs work`; no finding may rest on it, and only an `unassessed` family may cite it. A finding's `authority` may be a configured doc path with its section, `design rubric` for taste, or an `opened` reference URL.
- **Families (alignment only):** one entry per component family the reviewer saw, with:
  - `family`: the component family name, such as `buttons`.
  - `verdict`: one of the verdicts below.
  - `screenshots`: the inventoried images compared.
  - `sources`: configured doc sections or reference URLs.
  - `notes`: what was compared.

  Every family appears exactly once with one verdict:
  - `aligned`: matches its design-system reference, a doc-declared local component or deviation, or, with no direct equivalent, the design system's visual language. Cites at least one `opened` reference or doc section. No finding; no status effect.
  - `drift`: visibly departs from its reference, or clashes with the design system's visual language (radius, typography, spacing, density, emphasis). Cites at least one `opened` reference or doc section and is backed by a `defect` finding citing that family's screenshots, so the lens is `needs work`.
  - `unreferenced`: no design-system equivalent and no visible clash. Listed for visibility; may have empty `sources`; no finding and no status effect.
  - `unassessed`: depends on a reference the reviewer could not open. Cites that `inaccessible` reference URL and no finding; the lens is already `incomplete` because of that reference.
- **Lens status:** each lens is `needs work` when it has a `defect`, `missing state` or `guidance conflict` finding; otherwise `incomplete` when a document is `unreadable` or a reference is `inaccessible`; otherwise `satisfied`. `pattern` findings do not change status.
- **Errors:** a lens report that breaks these rules gets its own single repair run, then fails. If either lens fails (provider failure, nonzero exit, or a report still invalid after repair), the command fails naming the failing lens and prints no partial report. If any inventoried image or context file changed between capture and the end of both reviews, the command fails the same way, naming the changed files. As today, agent entry points print the versioned JSON `error` object with code `design_review_failed`, and the operator-only root `design-review` prints a human diagnostic.
- **Prompt:** `agent prompt design-review` accepts `--lens taste|alignment`, defaulting to `taste`, and renders that lens's prompt for the selected scope and current inventory. `--lens alignment` without alignment docs fails, naming the missing table.

### observability

- The person reading the human report sees the scope and aggregate status first, such as `Design review (component web): incomplete`, then each lens's status, summary and findings, the inaccessible references and unreadable documents and images, and the limitations. A repository without alignment docs shows that only the taste lens ran.
- With `-o <path>`, the capture output goes to `<path>` and each lens transcript to a sibling file, `<stem>.taste<suffix>` and `<stem>.alignment<suffix>`, each including its repair run. All three must lie outside the source repository and the screenshots directory. With `--verbose`, both provider streams go to stderr with each line prefixed `[taste]` or `[alignment]`; stdout stays the report or JSON error.

### external_integrations

- The user relying on the reviewer provider gets two runs of the same provider and model selection: Codex by default with the `DESIGN_REVIEW` policy and `AGENT_FLOW_CODEX_DESIGN_REVIEW`, or Claude with `--agent claude`. There is no per-lens selection.
- Reviewers reach external sources linked from docs, such as a Figma library, only through the tools, credentials and network access their provider environment already has. Agent-flow does not fetch, authenticate or proxy them. An unreachable source surfaces as an `inaccessible` reference and an `incomplete` lens; the fix is the provider environment, not the UI.
- Agent-flow waits for both providers with no added timeout, as today. If either provider fails to start, exits nonzero or returns no valid report after its repair run, the user gets no report: the command fails naming that lens, with the error formats in `public_api`, and both lens transcripts remain under `-o`.

## Context

Brief 0031 added design review with one reviewer, a canned rubric and configured docs as authorities; brief 0033 added component scopes and made the design review a standalone loop that stops at `satisfied`, at a finding needing a product decision, or at an `incomplete` report. Today `docs/design-review.md` says there is no project prompt override and that unreachable external design tools are reported as limitations, which never change status.

dashboard-web configures both of its review prompts as `docs`, so the single reviewer receives both instruction sets. That expresses coverage intent but loses independent judgment, does not show which design-system components were compared, and lets an unavailable Figma library leave the report `satisfied`. Its design-system prompt treats Figma as the light-mode visual language and dark mode as a semantic translation, maps palette tokens itself, checks component families and says to claim no alignment when Figma is unavailable; those rules fit the alignment docs bucket.

Structured reviews already validate reports, collect every violation and allow one repair run. Agent-flow does not prepare evidence other than the screenshot capture, and reviewers run read-only with their provider's own access.

## Edge Cases

- Only shared docs configured: only the taste lens runs, `reviews.alignment` is `null`, and the aggregate equals the taste status.
- Alignment docs link no external source: the alignment lens judges against the docs alone; `references` may be empty.
- An alignment doc links a Figma library the provider cannot reach: that reference is `inaccessible`, families depending on it are `unassessed`, families judged against docs alone still get real verdicts, and the alignment lens is `incomplete` unless it has a material finding.
- Taste is `satisfied` and alignment `incomplete`: the aggregate is `incomplete`.
- Taste is `needs work` and alignment `incomplete`: the aggregate is `needs work`.
- A reference URL that differs from every link in that lens's docs, including a node-specific variant of a linked URL, is a violation and triggers the repair run.
- A taste lens citing a link that only appears in alignment docs is a violation.
- A local component with no design-system equivalent and no doc entry is `unreferenced` when it fits the design system's language and `drift` when it visibly clashes; it never blocks merely for being undocumented.
- A `drift` without a `defect`, an `unassessed` family citing no `inaccessible` reference, or an `inaccessible` URL cited anywhere but an `unassessed` family is a violation.
- One lens's provider exits nonzero while the other succeeds: the command fails naming that lens, with both transcripts kept under `-o`.
- The capture's images change while the reviewers run: the command fails, naming the changed files.
- `--no-capture`: both lenses review the existing screenshots, still hashed and rechecked.
- A component scope with its own alignment subtable while the root has none: only that component's review runs alignment.

## Behavioral Test Scenarios

- In a throwaway repository with only `[design_review]` and a fake provider returning a valid taste report, `agent design-review` returns a schema-2 report with `reviews.alignment` null and the aggregate equal to the taste status; the existing finding and coverage rules still reject invalid taste reports.
- With `[design_review.alignment]` configured, the fake provider is launched twice, once per lens, both before either finishes, with prompts naming the same inventory: the taste prompt with shared and taste docs and the canned taste rubric, the alignment prompt with shared and alignment docs and the canned alignment rubric.
- Each aggregate combination: both `satisfied`, one `needs work`, one `incomplete`, `needs work` with `incomplete`, yields the status above, exit zero.
- An `inaccessible` reference whose URL is linked from that lens's docs makes the lens `incomplete`; the same reference with a URL linked nowhere, or only in the other lens's docs, gets one repair run, then fails with `design_review_failed`.
- A finding whose authority is an `opened` reference is accepted; one resting on an `inaccessible` reference is rejected.
- Alignment family rules: `drift` without a `defect`, `aligned` or `drift` without an `opened` reference or doc section, `unassessed` without an `inaccessible` reference, and an `inaccessible` URL cited outside an `unassessed` family each trigger repair, then fail.
- An alignment report with a `missing state` or `guidance conflict` finding is `needs work`, as for taste, whatever its family verdicts.
- An alignment report with `unreferenced` families and otherwise no material findings is `satisfied`; one with `unassessed` families citing an `inaccessible` reference is `incomplete`.
- A taste-only configuration whose shared doc links an external source: a fake taste report marking it `inaccessible` makes the aggregate `incomplete`. The JSON report and the operator `design-review` human report both name the inaccessible URL and the lens, so the loop can tell the user what to make accessible.
- The documented design review loop in `docs/design-review.md` stops at an `incomplete` report and names the unreadable documents and inaccessible references to make accessible.
- One lens's fake provider exits nonzero: the command fails with `design_review_failed` naming that lens, prints no partial report, and both sibling transcripts exist under `-o`.
- A fake provider that modifies an inventoried image during its run: the command fails, naming the file. The same holds for a modified inventoried context file.
- `--verbose` prefixes each streamed line with its lens, and stdout stays JSON.
- Configuration: unknown keys in a subtable, an empty alignment `docs`, and absolute or escaping paths fail loading with qualified keys, at the root and on a component; a missing alignment doc fails before capture without launching a provider.
- `agent prompt design-review --lens alignment` renders the alignment prompt; without alignment docs it fails naming the table; no `--lens` renders taste.
- A component scope with an alignment subtable runs both lenses; the root without one runs only taste.
- The operator-only `design-review` prints the aggregate and each lens in its human report.

## Non-Goals

- Reference-capture commands, a design-system URL setting, or agent-flow fetching or authenticating external sources.
- Per-lens provider or model selection, or disabling the taste lens.
- Project prompt overrides.
- Running design review in the implementation workflow.
- Changing dashboard-web's configuration, docs or prompts.
- Keeping a schema-1 report.

## Open Questions

## Accepted Assumptions / Risks

- The user decided that design review has two lenses, taste and design-system alignment, run as independent parallel reviewers on one capture from one command, and that the aggregate is `satisfied` only when both are (2026-11-12).
- The user decided that the design system is declared through docs, which may link to external sources, with no reference-capture scripts and no URL setting; reviewers use their own tools and the repository is trusted to grant access (2026-11-12).
- The user decided that a needed but inaccessible external reference linked from a configured doc blocks `satisfied` for both lenses, recorded as an `inaccessible` reference that makes the lens `incomplete` (2026-11-12).
- The user approved shared, taste and alignment doc buckets; alignment running only with alignment docs; existing tables unchanged with `docs` as shared docs (2026-11-12).
- The user decided that alignment family verdicts are `aligned`, `drift`, `unreferenced` and `unassessed`: a component without a design-system equivalent never blocks by itself, to avoid noise, and families depending on an inaccessible reference are listed as `unassessed` (2026-11-12).
- The user approved the schema-2 report shape, the same provider selection for both lenses, sibling transcripts and prefixed verbose streams, failing the whole command when either lens fails, per-family alignment verdicts with `drift` backed by `defect`, full screenshot coverage per lens, `--lens` on the prompt command, and the inventory hash check (2026-11-12).
- Risk: agent-flow cannot verify that a reviewer opened an external source; it only rejects sources no configured doc links. A dishonest or confused reviewer could still claim `opened`.
- Risk: two provider runs roughly double design review cost and provider load.

## High-Level Implementation Notes

- Keep one `Scope` and inventory; add per-lens prompt rendering, schema and validation in `design_review.py`, sharing the existing coverage and evidence checks. The alignment schema adds `families`.
- Extract links from configured Markdown docs (inline links, autolinks and bare `http(s)` URLs) per lens for reference validation.
- Run the two structured reviews concurrently through the existing structured review adapter, each with its own repair run and transcript, then aggregate. Hash the inventory after capture and recheck after both finish.
- The canned alignment rubric compares each visible component family with its closest design-system reference and state; applies the alignment docs' theme coverage and translation rules, preserving anatomy, hierarchy, density, sizing and emphasis in translated themes without demanding equal colors; treats declared local components and deviations as intentional; judges components without a direct equivalent against the design system's visual language; and marks what depends on an inaccessible source `unassessed`.
- Update `docs/design-review.md` (configuration, references rule replacing the limitation rule, both rubrics, report, loop), `docs/contact-surfaces.md`, `docs/harness-integration.md`, `docs/monorepos.md`, the configure prompt and `agent config help`.

## Acceptance Criteria

- Design review runs a taste lens always and an alignment lens when alignment docs are configured, in parallel, on one frozen inventory, from every existing entry point.
- The schema-2 report carries per-lens results and the aggregate status rule, and is validated as specified, including reference and family rules.
- A needed but inaccessible external reference keeps its lens and the aggregate from `satisfied`.
- Existing configurations load and run unchanged apart from the report shape and the inaccessible-reference rule, which can make a taste-only review `incomplete`.
- Lens failures, inventory changes and invalid configurations fail as specified, before capture where stated.
- Docs and prompts describe both lenses, the doc buckets and the references rule, and installed CLI tests cover the scenarios above.

## Review Checklist

- Neither lens sees the other lens's bucket docs or rubric.
- No path lets a report be `satisfied` while a lens has an inaccessible reference or a material finding.
- Configuration and scope failures happen before capture and provider launch.
