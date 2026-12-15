# Design review

`agent-flow design-review` runs a repository's screenshot capture once, then has independent read-only reviewers judge every captured image, in every configured theme and viewport variant, through two lenses in parallel: a taste lens, applying a canned design rubric and the repository's design and behavior documents, and, when the repository describes its design system, a design-system alignment lens comparing the UI with that design system. The result is one validated report with each lens's visible defects, missing screens or states, conflicts with the documented design and, for alignment, a verdict per component family, so an agent can repeat a capture-review-fix loop until neither lens has a material finding. In a monorepo, each `web-app` component can have its own design review, scoped to that component.

The repository owns how screenshots or contact sheets are produced: journeys, Playwright, sheet composition. Agent-flow owns where they go: it resolves the screenshots directory, declares it and the variant matrix to the capture command, runs the command once, checks that every variant produced images, and reviews them.

## Configuration

Design review requires an initialized repository with a root `[design_review]` table, a `[components.<id>.design_review]` table on a `web-app` component, or both:

```toml
[design_review]
capture = ["bun", "run", "contact-sheet"]
docs = ["web/docs/BEHAVIORS.md", "web/docs/JOURNEYS.md"]
themes = ["light", "dark"]
viewports = [
  { id = "desktop", width = 1440, height = 900 },
  { id = "mobile", width = 390, height = 844 },
]

[design_review.taste]
docs = ["web/docs/TASTE.md"]

[design_review.alignment]
docs = ["web/docs/DESIGN-SYSTEM.md"]
```

- `capture`: required non-empty list of non-empty strings, run as argv from the source checkout root without a shell.
- `docs`: optional list of checkout-relative Markdown (`.md`) paths inside the source checkout, shared by both lenses: features, behaviors, screen graph, journeys and shared UI conventions. Lens selection is independent of the [documentation map](documentation-map.md). A design input can serve a lens without a canonical label.
- `taste.docs`: optional documents only the taste lens receives, such as local taste rules.
- `alignment.docs`: documents describing the design system. A `[design_review.alignment]` table needs a non-empty `docs` list, and its presence enables the alignment lens; without it only the taste lens runs. The taste lens always runs.
- `themes`: optional non-empty list of unique identifiers; defaults to `["light", "dark"]`. An app without a dark theme sets `["light"]`.
- `viewports`: optional non-empty list of tables with a unique `id` and positive integer `width` and `height`; defaults to the desktop 1440×900 and mobile 390×844 entries shown.

The `taste` and `alignment` subtables accept only `docs`, validated like the shared `docs`. A path listed in more than one bucket is given once to each lens that receives it. Existing tables without subtables keep working: their `docs` are the shared docs and only the taste lens runs.

Theme and viewport identifiers match `[a-z][a-z0-9-]*`. The variant matrix is every viewport combined with every theme, with id `<viewport>-<theme>`. Invalid shapes, unknown keys (including `screenshots`, or anything but `docs` in a lens subtable), an empty `alignment.docs`, identifiers outside the grammar, absolute or escaping document paths, duplicate identifiers and colliding variant directories fail configuration loading with the offending key, such as `design_review.alignment.docs`. Missing or directory document paths fail when the review runs, before capture, naming the bucket key. `[visual_moments]` is unrelated and unchanged: visual moments verify a change's named states, while design review judges the whole captured UI.

### Design-system documents

The design system is declared through documents, not a URL setting or a reference-capture script. Alignment documents describe where the design system lives, linking external sources such as a Figma library; which themes it covers directly and how other themes translate; its component families; and the repository's local components and deliberate deviations. A deviation an alignment document declares is intentional. Documenting local components is optional: a component with no design-system equivalent is still judged against the design system's visual language, but its absence from the design system is never a finding by itself.

Reviewers open linked sources with their own tools, credentials and network access. Agent-flow does not fetch, authenticate or proxy them; the repository is responsible for giving its reviewers access, and an unreachable source surfaces as an `inaccessible` reference (see [References](#references)).

### Component tables

A `web-app` [component](monorepos.md) declares its own table, with the same keys, subtables, defaults and validation, reported with component-qualified keys such as `components.web.design_review.themes` or `components.web.design_review.alignment.docs`. Everything in it is relative to the source checkout, like every other component setting: `capture` runs from the source checkout root exactly as the root table's does, so a component's command names its own directory, and `docs` are checkout-relative paths.

```toml
[components.web]
path = "web"
flavor = "web-app"

[components.web.design_review]
capture = ["bun", "--cwd", "web", "run", "contact-sheet"]
docs = ["web/docs/DESIGN.md"]
themes = ["light"]

[components.web.design_review.alignment]
docs = ["web/docs/DESIGN-SYSTEM.md"]
```

The table is accepted only on `web-app` components; on any other component it fails configuration loading, naming the component. Because the component ID names its screenshots directory, a component with a table needs an ID matching `[A-Za-z0-9][A-Za-z0-9._-]*` (so neither `.` nor `..`); components without a table are unaffected. Root and component tables coexist, and several components can each have one. `[architecture_review] design_review = false` disables only the architecture recommendation, for the whole repository.

### Screenshots directory

There is no screenshots setting. The root directory is `changes/current/design-review/screenshots` in embedded mode (already ignored by Git) and `design-review/screenshots` under the machine-local state directory in stealth mode, so no screenshots land in the source checkout. A component uses `design-review/components/<id>/screenshots` under the same base, so reviewing one scope never empties another scope's images. See [storage modes](storage-modes.md).

## Capture contract

Unless `--no-capture` is given, agent-flow empties the selected scope's screenshots directory (refusing one reached through a symbolic link, so cleanup never leaves its own storage), creates one directory per variant, and runs the capture command once with:

- `AGENT_FLOW_SCREENSHOTS_DIR`: the absolute screenshots directory.
- `AGENT_FLOW_DESIGN_VARIANTS`: a JSON array with one object per variant: `id`, `theme`, `viewport`, `width`, `height` and the absolute `directory` where that variant's images must be written.

A script that writes to its own fixed location leaves the variants empty and fails the review. Agent-flow waits for the command with no timeout. Images are `.png`, `.jpg`, `.jpeg` and `.webp` files anywhere under a variant directory. `.md` and `.json` files anywhere under the screenshots directory, such as a journey index or capture context with fixed time, timezone and locale, are listed to the reviewer as context. Any other files the command writes are the repository's responsibility.

Capture runs once per review; both lenses then review the same inventory. The review fails before launching a provider when the repository is not initialized, no design review table matches the selected scope, a configured document is missing, the selected provider command is not found (checked before capture, so neither lens starts), capture is not found or exits nonzero, or any variant directory is missing or has no images. A capture failure names the command and exit status and includes the final 20 lines of its output; the missing-variant failure names each variant.

`--no-capture` reviews the screenshots already in the selected scope's directory. The design review loop never uses it.

## Invocation

```sh
agent-flow design-review
agent-flow agent design-review
agent-flow agent review design --agent claude -o "$TMPDIR/design-review.log"
agent-flow agent prompt design-review
agent-flow agent prompt design-review --lens alignment
agent-flow agent design-review --component web
```

The root command prints a concise human report and is operator-only. `agent design-review` and its `agent review design` alias return one validated JSON object. All four entry points accept `--component <id>`; both review entry points also accept `--no-capture`, `--agent codex|claude`, `-o/--output <path>` and `--verbose`. `-o <path>` saves capture output to `<path>` and each lens transcript, including its repair run, to a sibling file: `<stem>.taste<suffix>` and `<stem>.alignment<suffix>`, so `-o design.log` also writes `design.taste.log` and `design.alignment.log`. All three must lie outside the source repository and outside the screenshots directory. `--verbose` streams capture output and both provider streams to stderr, each provider line prefixed `[taste] ` or `[alignment] `. Stdout stays the final report or JSON error. `agent prompt design-review` renders one lens's prompt for the selected scope with its current inventory, without capture; it accepts `--lens taste|alignment`, defaulting to `taste`, and none of the other options. `--lens alignment` fails when the scope has no alignment table, naming the missing table, and `--lens` is rejected on every other prompt.

The scope is selected before capture. With `--component <id>`, the command uses that component's table. Without it, the command uses the root table; with no root table and exactly one component table, it uses that component. Otherwise, including an unknown ID, a component without a table, `--component` in a repository without components, or no table anywhere, it fails before capture and before a provider launch, listing the available scopes as `root` and `--component <id>`. For a component, the prompt names the component and its path and tells the reviewer to judge only that component's UI.

Both lenses use the same provider and model selection; there is no per-lens selection. Codex is the default reviewer, using the package-owned `DESIGN_REVIEW` policy: `gpt-6.2-sol` with `high` reasoning effort. `AGENT_FLOW_CODEX_DESIGN_REVIEW` replaces its complete selection using `model:effort[:tier]`, with the same validation as the other [task controls](contact-surfaces.md#installed-review-providers-external_integrations). Explicit `--agent claude` uses the configured `review.claude` selection. In stealth mode the screenshots directory lies outside the source root: Claude receives it through `--add-dir`, while Codex gets no extra flag (its `--add-dir` grants write access) and reads it through the machine-local state access its installed home configuration grants, as stealth brief and implementation reviews read external briefs; see [provider homes](storage-modes.md#provider-homes). An image the provider cannot open is reported `unreadable` with a `defect` finding citing it, so that lens is `needs work`. Agent-flow waits for both providers with no added timeout. No `agent-flow.config` model setting is added.

## Rubrics

Each lens has its own canned prompt and receives the shared documents plus its own bucket. There is no project prompt override; project rules belong in the configured documents, which the reviewers treat as authorities.

The taste lens carries a generic visual rubric: clutter and redundant copy, hierarchy and legibility, alignment and rhythm, header balance, list-item composition, action ordering and continuity, component and screen continuity, state clarity, navigation clarity, coverage of reachable states, and comparison of the same routes and states across viewports and themes.

The alignment lens identifies each component family in the screenshots and compares it with its closest design-system reference and the relevant state or variant: anatomy, hierarchy, density, sizing, typography, radius, border and shadow weight, spacing, icon treatment and state emphasis. It applies the documents' theme rules, comparing themes the design system covers directly and judging other themes as semantic translations that preserve anatomy, hierarchy and emphasis without demanding equal colors. It judges declared local components and deviations against their documented rule, and components with no equivalent against the design system's visual language.

### References

Both prompts list the links found in that lens's documents. When a document links an external source the reviewer needs as an authority, the reviewer opens it with its own tools and lists it in `references`. A source it cannot open is `inaccessible`: the reviewer records the failure, stops judging whatever depends on it, and the lens becomes `incomplete`. This replaces the earlier rule that unreachable external design tools were only limitations, so a taste-only review whose shared documents link a source the reviewer needs but cannot open is now `incomplete`.

## Report

The JSON report has `schema_version: 2`, the aggregate `status` and `summary`, wrapper-owned `component` (the component ID, or `null` for the root), wrapper-owned `capture` (`ran`, `directory`, `command`) and `variants` (`id`, `theme`, `viewport`, `width`, `height`, `image_count`), and `reviews`, with a `taste` lens report and an `alignment` lens report, or `null` when no alignment documents are configured. The schema-1 report is no longer produced.

Each lens report has its `status` and `summary`, `documents` (`path`, `status`: `read` or `unreadable`) listing every document that lens received exactly once, exactly one `screenshots` entry per inventoried image (`path` relative to the screenshots directory, `variant`, `status`: `reviewed` or `unreadable`, `notes`), `references`, `findings`, `limitations`, `families` for alignment only, and wrapper-owned `reviewer` metadata (provider, model, effort, session and `repair`).

Each reference has a `url` exactly matching a link in that lens's documents (shared plus its bucket; node or page detail goes in notes, evidence and family entries), a `status` of `opened` or `inaccessible`, and `notes` on what it showed or why it could not be opened. Each URL appears once.

Each finding has a unique `id`, `kind` (`defect`, `missing state`, `guidance conflict` or `pattern`), `impact` (`high`, `medium` or `low`), `title`, affected `variants`, inventoried `screenshots`, `screen`, `evidence`, `authority` and the smallest coherent `correction`. The authority is a configured document path and section, the URL of an `opened` reference, or, for the taste lens only, `design rubric`.

- `defect` and `pattern` findings cite screenshots.
- A `missing state` finding either cites the images where the state exists and lists the variants lacking it, or cites a configured document section requiring the state.
- A `guidance conflict` is a configured document rule conflicting with the rubric or another configured document. Its authority must be a configured document section, and it cites screenshots when the conflict is visible.
- An authority names an exact configured path followed by its section, such as `"docs/DESIGN.md#Tokens"`.
- A screenshot marked `unreadable` must be cited by a `defect` finding, with the failure as evidence and a correction to the capture; only such a defect may cite it.
- No finding may rest on a document that the report marks `unreadable` or a reference it marks `inaccessible`.

The alignment lens lists each component family it saw exactly once in `families`, with `family`, `verdict`, the inventoried `screenshots` compared, `sources` (configured document sections or reference URLs) and `notes`:

- `aligned`: matches its design-system reference, a declared local component or deviation, or, with no direct equivalent, the design system's visual language. Cites at least one `opened` reference or document section. No finding and no status effect.
- `drift`: visibly departs from its reference or clashes with the design system's visual language. Cites at least one `opened` reference or document section and is backed by a `defect` finding citing that family's screenshots, so the lens is `needs work`.
- `unreferenced`: no design-system equivalent and no visible clash. Listed for visibility; `sources` may be empty. No finding and no status effect.
- `unassessed`: depends on a reference the reviewer could not open. Cites that `inaccessible` reference and no finding; the lens is already `incomplete` because of the reference. Only an `unassessed` family may cite an inaccessible reference.

Agent-flow cannot prove a reviewer opened an external source, but it rejects references, authorities and family sources that no document of that lens links, so a reviewer cannot invent its authority.

A lens is `needs work` when any `defect`, `missing state` or `guidance conflict` exists; otherwise `incomplete` when any of its documents is `unreadable` or any reference is `inaccessible`; otherwise `satisfied`. `pattern` findings, repeated drift that should become a reusable component or documented rule, do not change status. The aggregate is `needs work` when either lens is; otherwise `incomplete` when either lens is; otherwise `satisfied`.

A lens report that marks an image `unreadable` without its defect, omits or invents an image, assigns a wrong variant, cites an unknown image or variant, omits a document, cites a link its documents do not contain, breaks the evidence or family rules or contradicts its status gets its own repair run, then fails. If either lens fails, through a provider failure, a nonzero exit or a report still invalid after repair, the command fails naming that lens and prints no partial report; both transcripts remain under `-o`. Both lenses receive prompts rendered from the same inventory. If any image or context file changed, appeared or disappeared between capture and the end of both reviews, the command fails the same way, naming those files. Agent entry points print a versioned JSON `error` object with code `design_review_failed`; the root command prints a human diagnostic. Its human report names the reviewed scope and aggregate status first, such as `Design review (component web): incomplete`, then each lens's status, summary, findings, families, inaccessible references, unreadable documents and images, and limitations; without alignment documents it states that only the taste lens ran. A valid review exits zero whatever its status.

## Design review loop

Design review is a standalone loop, like the architecture and testing reviews; it is not part of the implementation workflow and does not gate it. An agent asked to review a scope's design runs `agent design-review` (with `--component <id>` for a component), fixes the findings of both lenses and reviews again, recapturing every iteration, until the aggregate report is `satisfied`. Unreadable images are `defect` findings and missing states are `missing state` findings, so both keep the report at `needs work` and are fixed like any other finding. `pattern` findings do not block and are reported as backlog. The loop stops before `satisfied` in two cases, after the agent fixes everything else: a finding that needs a product decision, such as a `guidance conflict`, which the agent puts to the user; and an `incomplete` report, meaning a configured document could not be read or a linked external source could not be opened, where the agent tells the user, per lens, which unreadable documents to make readable and which inaccessible references, such as a Figma library, to make accessible to the reviewer's provider environment. No workbook records or gates are added.

The `web-app` [architecture standard](architecture-review.md) recommends this loop: user journeys drive both behavior tests and deterministic screenshot capture over the same controlled world. When `[components]` declares both a `web-app` and a `typescript-backend`, the rendered guidance prefers a shared in-memory fake-server and its world builder for connected components with compatible runtimes. Other configured layouts and standalone projects receive the usual recommendation to reuse the same web-port fakes.
