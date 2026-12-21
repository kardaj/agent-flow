---
id: 0031-add-design-review-loop
sequence: 31
slug: add-design-review-loop
status: done
created_at: 2026-11-10T06:14:33+01:00
started_at: 2026-11-10T08:52:50+01:00
finished_at: 2026-11-11T10:44:11+01:00
branch: main
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - external_integrations
---
# Change Brief

## Request

Extract the dashboard-web design review loop (user journeys, screenshots, design docs, design alignment review) into agent-flow. Agent-flow should have a hook for generating the screenshots, then run the design review from a canned, configurable prompt that can include project docs such as behavior and design documents. The UI variants (dark and light themes, desktop and mobile sizes) should be configurable, and the captured screenshots or contact sheets should cover each of them. The architecture review should recommend this loop for web apps by default, with a switch to disable that recommendation.

## Desired Behavior

A UI repository can configure how its screenshots are produced, which theme and viewport variants they must cover, and which documents define its design and behavior. Agent-flow then runs that capture and has an independent read-only reviewer judge every resulting screenshot, in every variant, against a canned design-review rubric and those documents. The result is a validated report of visible design defects, missing screens or states, and conflicts with the documented design, so agents can repeat a capture-review-fix loop until no material finding remains instead of each repository maintaining its own prompts and loop instructions.

- The repository owns how screenshots or contact sheets are produced (journeys, Playwright, sheet composition). Agent-flow owns where screenshots go: it resolves a workflow screenshots directory, declares it and the variant matrix to the capture command, runs the command once, checks that every variant produced images, and reviews them.
- The canned prompt carries the generic visual rubric, including cross-variant comparison of the same routes and states. Project-specific rules (timestamp conventions, tokens, design-system links) live in the configured documents, which the reviewer treats as authorities.
- When design review is configured and a managed brief enables the `ui` surface, the implementation workflow requires the design review loop before the implementation quality gate. The loop ends at `satisfied`; `pattern` findings do not block it and are reported as backlog in the workbook and final report. If a review is still `incomplete` after one recapture and re-review with no material finding, the agent records the limitation in the workbook and its final report and may proceed. When a remaining finding needs a product decision, such as any `guidance conflict`, the agent fixes everything else, then stops and asks the user; it does not run the implementation quality gate until the decision is made and the loop has been run again. The loop is recorded in workbook review entries; no new gate type is added.
- The `web-app` architecture standard gains an item recommending this loop: user journeys that drive both behavior tests and deterministic screenshot capture over the same port fakes the behavior tests use, reviewed through `[design_review]`. A repository disables that recommendation explicitly in configuration, or per invocation with a flag. Other flavors are unchanged.

## Critical Contact Surfaces

### public_api

A UI developer or agent in an initialized repository with `[design_review]` configured uses these entry points:

- `agent-flow design-review [--no-capture]` prints a concise human report.
- `agent-flow agent design-review [--no-capture]` and its `agent-flow agent review design` alias return one validated JSON object.
- `agent-flow agent prompt design-review` prints the rendered prompt with the current screenshot and document inventory, without running capture.

The two review entry points accept `--agent codex|claude`, `-o/--output <path>` and `--verbose`, as the practice reviews do; `-o` and `--verbose` also carry capture output, as described under observability. `agent prompt design-review` only renders and accepts none of them. By default the command runs the configured capture command, then reviews. `--no-capture` reviews the screenshots already in the directory; it is for standalone runs, and the implementation loop never uses it.

The command fails before launching a provider, with an actionable diagnostic, when the repository is not initialized, `[design_review]` is absent, a configured document is missing, capture exits nonzero, or any declared variant directory is missing or contains no images. Agent entry points print a versioned JSON `error` object with code `design_review_failed`; the root command prints a human diagnostic that names each missing variant. A valid review exits zero whatever its status.

The JSON report has these fields:

- `schema_version`: integer `1`.
- `status`: `satisfied`, `needs work` or `incomplete`.
- `summary`: assessment summary.
- `capture`: wrapper-owned.
  - `ran`: whether capture ran in this invocation.
  - `directory`: the absolute screenshots directory used, which differs between embedded and stealth mode.
  - `command`: the configured argv.
- `variants`: wrapper-owned, one entry per declared variant.
  - `id`: `<viewport>-<theme>`.
  - `theme`: the theme id.
  - `viewport`: the viewport id.
  - `width`: the viewport width in pixels.
  - `height`: the viewport height in pixels.
  - `image_count`: inventoried images in its directory.
- `documents`: one entry per configured document.
  - `path`: the configured repository-relative path.
  - `status`: `read` or `unreadable`.
- `screenshots`: exactly one entry per inventoried image.
  - `path`: image path relative to the screenshots directory.
  - `variant`: the variant id whose directory holds it.
  - `status`: `reviewed` or `unreadable`.
  - `notes`: what the image shows, or why it could not be judged.
- `findings`: the actionable backlog.
  - `id`: a unique identifier.
  - `kind`: `defect`, `missing state`, `guidance conflict` or `pattern`.
  - `impact`: `high`, `medium` or `low`.
  - `title`: short statement of the problem.
  - `variants`: the affected variant ids, or empty when the finding is not variant-specific.
  - `screenshots`: inventoried image paths showing it; required for `defect` and `pattern`.
  - `screen`: the screen, card or state title within those images.
  - `evidence`: the visible evidence.
  - `authority`: a configured document path and section, or `design rubric`.
  - `correction`: the smallest coherent correction.
- `limitations`: what could not be assessed, such as interaction, keyboard, animation or clipboard behavior, external design tools the reviewer could not access, and missing capture context.
- `reviewer`: wrapper-owned provider metadata, including `repair`.

Status is `needs work` when any `defect`, `missing state` or `guidance conflict` finding exists; otherwise `incomplete` when any document or screenshot is `unreadable`; otherwise `satisfied`. `pattern` findings (repeated drift that should become a reusable component or documented rule) do not change status. A route or state captured in one variant but absent from another is a `missing state` finding. No capture manifest is required: a `missing state` finding must either cite the inventoried images where the state exists and list the variants lacking it in `variants`, or cite a configured document section requiring the state in `authority`. Validation rejects a `missing state` finding with neither. A `guidance conflict` is a configured document rule that conflicts with the canned rubric or with another configured document and needs a decision. Its `authority` must be a configured document section, never `design rubric`, and it cites screenshots when the conflict is visible. Validation rejects a `guidance conflict` without a configured document authority.

A user of the architecture review gets one new option on `agent-flow architecture-review`, `agent architecture-review`, `agent review architecture` and `agent prompt architecture-review`: `--no-design-review` disables the design review recommendation for that invocation. Other flags and the report contract are unchanged.

### configuration

A configuration author of a UI repository adds a root table:

```toml
[design_review]
capture = ["bun", "run", "contact-sheet"]
docs = ["web/docs/DESIGN.md", "web/docs/BEHAVIORS.md"]
themes = ["light", "dark"]
viewports = [
  { id = "desktop", width = 1440, height = 900 },
  { id = "mobile", width = 390, height = 844 },
]
```

- `capture`: required non-empty list of non-empty strings, run as argv from the source repository root without a shell.
- `docs`: optional list of repository-relative Markdown paths inside the source root. They need not be registered in `canonical_docs`.
- `themes`: optional non-empty list of unique identifiers; defaults to `["light", "dark"]`. An app without a dark theme sets `["light"]`.
- `viewports`: optional non-empty list of tables with a unique identifier `id` and positive integer `width` and `height`; defaults to the desktop 1440×900 and mobile 390×844 entries shown.

There is no screenshots setting. Agent-flow resolves the screenshots directory itself, following the storage contract: `design-review/screenshots` under the current workflow directory in embedded mode (`changes/current/design-review/screenshots`, which is already ignored by Git), and `design-review/screenshots` under the machine-local state directory in stealth mode, so no screenshots land in the source checkout.

Theme and viewport identifiers match `[a-z][a-z0-9-]*`, so they cannot contain path separators or traversal segments. The variant matrix is every viewport combined with every theme, each stored in `<screenshots directory>/<viewport>-<theme>/`, which must resolve inside the screenshots directory. Invalid shapes, unknown keys (including a `screenshots` key), identifiers outside the grammar, absolute `docs` paths, `docs` paths escaping the root, duplicate identifiers, or two variants mapping to the same directory fail configuration loading with the offending key. Missing document files fail when the review runs, not at load. Component-scoped `[components.<id>.design_review]` tables are not accepted. `[visual_moments]` is unchanged.

The same author can disable the architecture recommendation:

```toml
[architecture_review]
design_review = false
```

`design_review` is an optional boolean defaulting to `true`; any other value fails configuration loading. It applies to the root and every `web-app` component. Repositories without configuration use the `--no-design-review` flag.

An operator who wants a different reviewer model sets `AGENT_FLOW_CODEX_DESIGN_REVIEW` to `model:effort[:tier]`. It replaces the default Codex selection, `gpt-6.1-sol` at `high`, for design review only, and invalid values fail like the other task controls. Explicit `--agent claude` uses the existing `review.claude` settings. No `agent-flow.config` model setting is added.

`agent-flow agent config help` and the configure prompt document both tables.

### observability

The operator running the review sees capture progress only with `--verbose`, which streams capture output and then the provider transcript to stderr. `-o` saves capture output followed by the complete provider transcript. On capture failure, the diagnostic names the command and exit status and includes the final 20 lines of capture output. Stdout stays the final report or JSON error. The `capture` and `variants` fields and per-image statuses show what was regenerated and reviewed in each variant.

### external_integrations

Two outside processes affect what the UI developer sees:

- **The repository's capture command.** The author of the capture script reads where to write and which variants to render from agent-flow, rather than choosing its own output location, and writes each variant's images where it is told in both storage modes. A script that writes to its own fixed location leaves the variants empty, and the developer sees the missing-variant failure. Agent-flow waits until the command exits, with no timeout. If it fails, is not found, or leaves a variant empty, the developer gets the capture diagnostic described under `public_api` and `observability`, and no review runs. Any other files the command writes are the repository's own responsibility.
- **The review provider, which must open local images.** The developer gets the report from Codex by default, or from Claude with `--agent claude`. Images the provider cannot open appear as `unreadable` and keep the report `incomplete` instead of being guessed. As with the other reviews, the command waits until the provider exits, with no timeout, so a slow or hung provider keeps the command running until the operator interrupts it. If the provider fails or exits nonzero, the developer gets the `design_review_failed` error rather than a partial report.

### packaging

A developer who installs or upgrades agent-flow relies on the design review prompt and the updated `web-app` architecture standard being shipped inside the package. No extra install step or project file is needed. If an asset were missing from the package, the review would fail before launching a provider rather than running with a partial prompt.

## Context

The dashboard application runs this loop by hand from `AGENTS.md`:

- Runner-neutral user journeys in `src/user-journeys/` drive both Bun behavior tests and Playwright capture.
- `bun run contact-sheet` renders every variant (desktop 1440×900 and mobile 390×844, in light and dark) in one browser session and writes contact sheets under `artifacts/contact-sheets/`, with `<capture-output>/JOURNEYS.md`, `JOURNEYS.json` and capture context such as a fixed time, timezone and locale.
- Two read-only reviewers then run: `<dashboard-web>/prompts/design-review.md`, a generic visual rubric, and `<dashboard-web>/prompts/design-system-review.md`, a Figma comparison. The agent fixes, regenerates every sheet and repeats until no material findings remain.

Most of `<dashboard-web>/prompts/design-review.md` is generic: clutter and redundant copy, hierarchy and legibility, alignment and rhythm, header balance, list-item composition, action ordering and continuity, component continuity, state clarity, navigation clarity, screen continuity, coverage of reachable states, and comparison of the same routes and states across widths and themes. Its timestamp and Figma rules are project-specific.

campsite-platform already registers `<campsite-platform>/web/docs/DESIGN.md` and `<campsite-platform>/web/docs/BEHAVIORS.md` and uses `[visual_moments]`, which asks the implementing agent to capture per-brief screenshots that the implementation reviewer judges. Visual moments verify a change's named states; design review judges the whole captured UI. Agent-flow's canonical-doc alignment review already covers dashboard-web's separate alignment prompt.

dashboard-web's generator writes to a fixed default directory, so adopting this review there needs a small script change to honor the capture environment variables; that change belongs to dashboard-web, not this brief.

Agent-flow's storage contract keeps embedded current-work artifacts under the Git-ignored `changes/current/` and stealth records outside the source checkout, which is why agent-flow owns the screenshots directory.

`web-app-architecture` version 1 has nineteen items. The architecture review already loads configuration read-only and works in uninitialized repositories, so the recommendation switch needs both a setting and a flag.

## Edge Cases

- Capture succeeds but a declared variant directory is missing or has no images: fail before launching the provider, naming each missing variant.
- Images outside declared variant directories, including undeclared subdirectories: excluded from the inventory and not reviewed.
- Before each capture, agent-flow empties the screenshots directory it owns, so a review never mixes images from earlier runs. `--no-capture` reviews whatever the last capture left, with `capture.ran` false so the reader knows nothing was regenerated; with no earlier capture it fails with the missing-variant diagnostic.
- Non-image files: `.md` and `.json` files anywhere under the screenshots directory are listed in the prompt as capture context; other files are ignored. Images are `.png`, `.jpg`, `.jpeg` and `.webp`, found recursively within each variant directory in a sorted inventory.
- A theme-only or single-viewport configuration yields a one-dimensional matrix; cross-variant comparison covers only the declared variants.
- A configured document is missing, or is a directory: fail before capture.
- The capture command is not found on PATH: report it as a capture failure with the command name.
- A document links to an external design tool the reviewer cannot reach: reported as a limitation, not as alignment.
- The provider omits an inventoried image, invents one, assigns the wrong variant, cites an unknown image or variant in a finding, omits a configured document, or reports `satisfied` with a material finding: one repair run, then failure.
- A capture script that ignores the environment variables and writes into its own location, in the checkout or elsewhere, leaves the resolved variant directories empty, so the review fails with the missing-variant diagnostic in either storage mode.
- A brief enabling `ui` in a repository without `[design_review]`: the implementation workflow is unchanged.
- Architecture review with the recommendation disabled by setting or flag: the `web-app` design review item is reported `not applicable` with the reason, and no finding, documentation or enforcement proposal may reference it. In a monorepo this applies to every `web-app` component scope.
- A `web-app` repository that already configures `[design_review]` and has journeys driving capture over its port fakes: the item is satisfied with that evidence. Capture against a live backend or ad hoc fixtures that bypass the port fakes is a gap.

## Behavioral Test Scenarios

- In a throwaway initialized project, configure a fake capture command that writes images into each variant directory from `AGENT_FLOW_DESIGN_VARIANTS`, plus a `<capture-output>/JOURNEYS.md` and two docs. Run each entry point with a fake provider. Confirm capture ran once from the source root, that `AGENT_FLOW_SCREENSHOTS_DIR` is the absolute `changes/current/design-review/screenshots` directory and the source checkout outside `changes/current/` gains no files, and that `AGENT_FLOW_DESIGN_VARIANTS` holds exactly the configured matrix with each variant's id, theme, viewport, width, height and absolute directory, using non-default sizes so defaults cannot pass by accident. Confirm the prompt lists every variant, image, context file and document, and the human and JSON reports render with per-variant counts.
- Default variants apply when `themes` and `viewports` are omitted; a `themes = ["light"]` configuration requires only light directories.
- A second capture run starts from an emptied screenshots directory, so an image only the first run wrote is not inventoried. `--no-capture` reviews the last capture's images without running the command, with `capture.ran` false, and fails with the missing-variant diagnostic when nothing was captured. The rendered implementation loop always regenerates screenshots and never uses `--no-capture`.
- Capture exits nonzero, is not on PATH, or leaves one variant empty or missing; a configured doc is missing. Each fails before the provider launches with `design_review_failed` for agent callers and a human diagnostic for the root command. The capture failure includes the exit status and the final output lines; the missing-variant failure names each variant.
- Images in undeclared directories are excluded from the inventory.
- Without `[design_review]`, and in an uninitialized repository, the commands fail with an actionable diagnostic.
- Invalid config shapes fail loading and name the key: missing or empty `capture`, non-string entries, absolute or escaping `docs` paths, unknown keys including `screenshots`, a component-scoped table, empty or duplicate themes or viewport ids, non-positive sizes, colliding variant directories, and a non-boolean `architecture_review.design_review`.
- The fake provider returns reports that exercise status precedence: a material finding together with unreadable images (`needs work`), a route missing from one variant, then unreadable images only, then patterns only, then clean.
- Theme or viewport ids containing `/`, `..`, uppercase letters or a leading digit fail configuration loading.
- A report marking a configured document `unreadable`, with no material finding, is `incomplete`. A configured document path that is a directory fails before capture, like a missing one.
- A `missing state` finding citing the desktop image of a screen absent from mobile, with the mobile variants listed, validates; one citing a configured document section validates; one citing neither triggers repair. A `guidance conflict` whose authority is a configured document section validates with or without screenshots; one whose authority is `design rubric` or an unconfigured path triggers repair.
- Invalid reports trigger one repair run, then fail: a missing or invented image, a wrong variant, an unknown image or variant cited in a finding, a missing document, a `defect` without screenshots, and a status contradicting findings.
- Check `AGENT_FLOW_CODEX_DESIGN_REVIEW` unset, valid, empty and malformed, and confirm independence from other task controls.
- `--verbose` streams capture and provider output to stderr while stdout stays the report. `-o` saves both and refuses targets inside the source repository or hard-linked targets.
- In a stealth project whose fake capture honors the environment variables, both variables point under the machine-local state directory, the review succeeds, `capture.directory` reports that location, and the source checkout gains no files. In both modes, a fake capture that writes to its own fixed location instead fails with the missing-variant diagnostic.
- Rendered implementation prompts include the design review loop only when `[design_review]` is configured and the active brief enables `ui`, in embedded and stealth modes. Stealth leaves the source checkout without agent-flow files. When included, the rendered loop places design review before the implementation quality gate, requires `review` and `review-resolution` workbook entries for each iteration, ends at `satisfied` with remaining `pattern` findings reported as backlog, allows proceeding after one retry that stays `incomplete` without material findings only with the limitation recorded and reported, and tells the agent to stop and ask the user, without running the implementation gate, when a remaining finding such as a `guidance conflict` needs a product decision.
- `agent prompt design-review` renders the canned rubric, the configured docs, the variants and the inventory without running capture.
- Architecture review for `web-app` renders version 2 with the design review item and its enabled instruction by default. With `design_review = false` or `--no-design-review`, the prompt instructs `not applicable`, and validation rejects reports that mark it otherwise or reference it from findings, documentation or enforcement proposals. The same holds for `web-app` component scopes in a monorepo. Other flavors render unchanged, and testing review is unaffected.
- Review the rendered design review prompt for a dashboard-web-like configuration and the rendered `web-app` architecture prompt as recorded evidence. Deterministic tests prove context and mechanics, not the quality of the provider's judgments.

## Non-Goals

- Journey authoring, a journey runner, a journey-definition prompt, or any screenshot or contact-sheet generation by agent-flow itself.
- Figma or other design-system tool comparison as a separate reviewer.
- Changes to dashboard-web, campsite-platform or other reviewed repositories.
- Component-scoped design review configuration, several design reviews per repository, or a new quality gate type.
- A design review recommendation for `swift-app` or any flavor other than `web-app`.
- Changes to `[visual_moments]` or to the alignment review.

## Open Questions

None currently; independent brief review may identify further material choices.

## Accepted Assumptions / Risks

- The user approved: agent-flow runs a required, configured argv capture hook, with `--no-capture` to skip it in standalone runs only; one canned rubric plus configured document paths, with no project prompt override; a validated JSON report accounting for every image; the `design-review` command family with its own `DESIGN_REVIEW` policy and environment control; the implementation-workflow loop for `ui` briefs recorded in workbook review entries without a new gate; journeys, Figma and repository changes as non-goals; and one root `[design_review]` table per repository.
- The user approved the variant matrix of themes and viewports with light/dark and desktop 1440×900 / mobile 390×844 defaults, passed to one capture run, with images required under `<screenshots directory>/<viewport>-<theme>/`. The user approved that agent-flow owns the screenshots directory in both storage modes (`changes/current/design-review/screenshots` embedded, machine-local state in stealth), with no `screenshots` setting and capture scripts required to honor the environment variables. The repository, not agent-flow, composes contact sheets.
- The user approved a `web-app`-only architecture standard item recommending the loop by default, disabled explicitly by `[architecture_review] design_review = false` or `--no-design-review`.
- The user approved ending the implementation loop at `satisfied`, or after one retry that remains `incomplete` without material findings, with the limitation recorded and reported; and theme and viewport ids matching `[a-z][a-z0-9-]*`; and `missing state` evidence from counterpart images or configured document sections rather than a capture manifest; and `guidance conflict` findings requiring a configured document section as authority, with screenshots only when the conflict is visible.
- The user approved that a finding needing a product decision stops the loop for the user's decision before the implementation gate, and that the `web-app` item requires capture over the same port fakes the behavior tests use.
- Because agent-flow owns the screenshots directory, it empties it before each capture so one review reflects one capture.
- Capture has no agent-flow timeout, matching how providers are awaited; the operator interrupts a hung capture.
- A large image set may strain one reviewer's context. The first version uses a single reviewer without delegation; images it cannot judge must be reported `unreadable`, which keeps the report `incomplete` rather than falsely satisfied.
- Still images cannot prove interaction, focus, clipboard or live-update behavior; the rubric requires such checks to be reported as limitations and left to behavior tests or alignment review.

## High-Level Implementation Notes

- Reuse the practice-review provider plumbing (prompt rendering, schema-guided launch, single repair, transcript handling, error envelope) rather than copying it. The design review is not flavor-standard based, so it should not be forced into `PracticeKind` if that distorts the abstraction.
- Run capture once with `AGENT_FLOW_SCREENSHOTS_DIR`, the absolute screenshots directory, and `AGENT_FLOW_DESIGN_VARIANTS`, a JSON array with one object per variant:
  - `id`: `<viewport>-<theme>`.
  - `theme`: the theme id.
  - `viewport`: the viewport id.
  - `width`: the viewport width in pixels.
  - `height`: the viewport height in pixels.
  - `directory`: the absolute directory for its images.
- Resolve the screenshots directory from the resolved workflow paths (the current workflow directory when embedded, machine-local state when stealth) rather than hard-coding `changes/current`.
- Provider launch, nonzero exits and the single report repair run behave as in the practice reviews.
- Put the capture subprocess behind a small dedicated interface with a stateful fake modeling success, nonzero exit, missing command, and missing or empty variant output.
- Port the generic rubric from dashboard-web's `<dashboard-web>/prompts/design-review.md`, removing timestamp, Figma and repository-specific references; point the reviewer to configured documents for project rules and to the capture context files for fixtures, time, timezone and locale.
- Add item 20 to [standards/web-app-architecture.md.j2](../../../agent_flow/assets/templates/standards/web-app-architecture.md.j2) and bump it to version 2 with twenty items. Phrase it generically: journeys independent of the test runner drive behavior tests and deterministic screenshot capture over the same port fakes the behavior tests use, across the declared variants, reviewed through a configured design review. Render the disabled instruction from the setting or flag, and validate the item's status in both report versions.
- Add the loop to [partials/implementation-workflow.md.j2](../../../agent_flow/assets/templates/partials/implementation-workflow.md.j2): capture and review, append a `review` workbook entry titled as a design review iteration with the reviewer id, status and findings, fix confirmed findings, append a `review-resolution` entry, and repeat until the review is `satisfied` (or still `incomplete` without material findings after one retry, recorded as a limitation), before running the implementation quality gate. A finding that needs a product decision makes the agent stop and ask the user before the gate; limitations are reported, not silently accepted.
- Add `DESIGN_REVIEW` (`gpt-6.1-sol` at `high`) with its `AGENT_FLOW_CODEX_DESIGN_REVIEW` control to `agent_flow/defaults.py`, and add the operator-only deny rule for the root command in `tool-manifest.toml`.
- Add `docs/design-review.md`, and update `docs/architecture-review.md`, `docs/contact-surfaces.md`, `docs/harness-integration.md`, config help and the configure prompt.

## Acceptance Criteria

- `design-review`, its agent JSON form, its alias and its prompt entry point exist with the approved capture, variant, inventory, failure and output semantics.
- `[design_review]` accepts `capture`, `docs`, `themes` and `viewports` with the specified defaults and validation, and agent-flow resolves the screenshots directory per storage mode, and `[architecture_review]` accepts `design_review`; both are documented in config help and the configure prompt.
- Reports account for every inventoried image in every variant and every configured document, findings cite inventoried images and variants, and status precedence is validated with one repair run.
- The design review has its own model policy and environment control.
- The implementation workflow requires the design review loop only for `ui` briefs in configured repositories.
- `web-app-architecture` version 2 recommends the loop by default, and the setting or flag makes the item `not applicable` with validated reports; other flavors and testing review are unchanged.
- Existing reviews, `[visual_moments]` and stealth guarantees are otherwise unchanged.
- The required local verification steps pass, and the rendered prompt evidence is recorded.

## Review Checklist

- Is the review read-only, with capture the only side effect and owned by the repository's command?
- Does the canned rubric stay generic, with project rules coming only from configured documents?
- Does coverage validation make it impossible to report `satisfied` without judging every image in every declared variant?
- Is the architecture recommendation limited to `web-app`, enabled by default, and disabled only explicitly?
- Is shared review machinery reused without changing existing review contracts?
- Do tests exercise installed CLI behavior in throwaway projects with fakes at the capture and provider boundaries?
