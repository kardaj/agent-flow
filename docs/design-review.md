# Design review

`agent-flow design-review` runs a repository's screenshot capture, then has an independent read-only reviewer judge every captured image, in every configured theme and viewport variant, against a canned design rubric and the repository's configured design and behavior documents. The result is a validated report of visible defects, missing screens or states, and conflicts with the documented design, so an agent can repeat a capture-review-fix loop until no material finding remains.

The repository owns how screenshots or contact sheets are produced: journeys, Playwright, sheet composition. Agent-flow owns where they go: it resolves the screenshots directory, declares it and the variant matrix to the capture command, runs the command once, checks that every variant produced images, and reviews them.

## Configuration

Design review requires an initialized repository with one root `[design_review]` table:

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
- `docs`: optional list of repository-relative Markdown (`.md`) paths inside the source root. They need not be registered in `canonical_docs`.
- `themes`: optional non-empty list of unique identifiers; defaults to `["light", "dark"]`. An app without a dark theme sets `["light"]`.
- `viewports`: optional non-empty list of tables with a unique `id` and positive integer `width` and `height`; defaults to the desktop 1440×900 and mobile 390×844 entries shown.

Theme and viewport identifiers match `[a-z][a-z0-9-]*`. The variant matrix is every viewport combined with every theme, with id `<viewport>-<theme>`. Invalid shapes, unknown keys (including `screenshots`), identifiers outside the grammar, absolute or escaping `docs` paths, duplicate identifiers and colliding variant directories fail configuration loading with the offending key. Missing or directory document paths fail when the review runs, before capture. Component-scoped `[components.<id>.design_review]` tables are rejected. `[visual_moments]` is unrelated and unchanged: visual moments verify a change's named states, while design review judges the whole captured UI.

There is no screenshots setting. The directory is `changes/current/design-review/screenshots` in embedded mode (already ignored by Git) and `design-review/screenshots` under the machine-local state directory in stealth mode, so no screenshots land in the source checkout. See [storage modes](storage-modes.md).

## Capture contract

Unless `--no-capture` is given, agent-flow empties the screenshots directory (refusing one reached through a symbolic link, so cleanup never leaves its own storage), creates one directory per variant, and runs the capture command once with:

- `AGENT_FLOW_SCREENSHOTS_DIR`: the absolute screenshots directory.
- `AGENT_FLOW_DESIGN_VARIANTS`: a JSON array with one object per variant: `id`, `theme`, `viewport`, `width`, `height` and the absolute `directory` where that variant's images must be written.

A script that writes to its own fixed location leaves the variants empty and fails the review. Agent-flow waits for the command with no timeout. Images are `.png`, `.jpg`, `.jpeg` and `.webp` files anywhere under a variant directory. `.md` and `.json` files anywhere under the screenshots directory, such as a journey index or capture context with fixed time, timezone and locale, are listed to the reviewer as context. Any other files the command writes are the repository's responsibility.

The review fails before launching a provider when the repository is not initialized, `[design_review]` is absent, a configured document is missing, capture is not found or exits nonzero, or any variant directory is missing or has no images. A capture failure names the command and exit status and includes the final 20 lines of its output; the missing-variant failure names each variant.

`--no-capture` reviews the screenshots already in the directory. It is for standalone runs; the implementation loop never uses it.

## Invocation

```sh
agent-flow design-review
agent-flow agent design-review
agent-flow agent review design --agent claude -o "$TMPDIR/design-review.log"
agent-flow agent prompt design-review
```

The root command prints a concise human report and is operator-only. `agent design-review` and its `agent review design` alias return one validated JSON object. Both review entry points accept `--no-capture`, `--agent codex|claude`, `-o/--output <path>` and `--verbose`. `-o` saves capture output followed by the complete provider transcript, outside the source repository and outside the screenshots directory; `--verbose` streams both to stderr. Stdout stays the final report or JSON error. `agent prompt design-review` renders the prompt with the current inventory, without capture, and accepts none of those options.

Codex is the default reviewer, using the package-owned `DESIGN_REVIEW` policy: `gpt-6.1-sol` with `high` reasoning effort. `AGENT_FLOW_CODEX_DESIGN_REVIEW` replaces its complete selection using `model:effort[:tier]`, with the same validation as the other [task controls](contact-surfaces.md#installed-review-providers-external_integrations). Explicit `--agent claude` uses the configured `review.claude` selection. In stealth mode the screenshots directory lies outside the source root: Claude receives it through `--add-dir`, while Codex gets no extra flag (its `--add-dir` grants write access) and reads it through the machine-local state access its installed home configuration grants, as stealth brief and implementation reviews read external briefs; see [provider homes](storage-modes.md#provider-homes). An image the provider cannot open is reported `unreadable` and keeps the report `incomplete`. No `agent-flow.config` model setting is added.

## Rubric

The canned prompt carries a generic visual rubric: clutter and redundant copy, hierarchy and legibility, alignment and rhythm, header balance, list-item composition, action ordering and continuity, component and screen continuity, state clarity, navigation clarity, coverage of reachable states, and comparison of the same routes and states across viewports and themes. Project rules such as timestamp conventions, tokens or design-system links belong in the configured documents, which the reviewer treats as authorities. There is no project prompt override. External design tools the reviewer cannot reach are reported as limitations.

## Report

The JSON report has `schema_version: 1`, `status`, `summary`, wrapper-owned `capture` (`ran`, `directory`, `command`) and `variants` (`id`, `theme`, `viewport`, `width`, `height`, `image_count`), `documents` (`path`, `status`: `read` or `unreadable`), exactly one `screenshots` entry per inventoried image (`path` relative to the screenshots directory, `variant`, `status`: `reviewed` or `unreadable`, `notes`), `findings`, `limitations` and wrapper-owned `reviewer` metadata, including `repair`.

Each finding has a unique `id`, `kind` (`defect`, `missing state`, `guidance conflict` or `pattern`), `impact` (`high`, `medium` or `low`), `title`, affected `variants`, inventoried `screenshots`, `screen`, `evidence`, `authority` (a configured document path and section, or `design rubric`) and the smallest coherent `correction`.

- `defect` and `pattern` findings cite screenshots.
- A `missing state` finding either cites the images where the state exists and lists the variants lacking it, or cites a configured document section requiring the state.
- A `guidance conflict` is a configured document rule conflicting with the rubric or another configured document. Its authority must be a configured document section, and it cites screenshots when the conflict is visible.
- An authority names an exact configured path followed by its section, such as `docs/DESIGN.md#Tokens`.
- No finding may cite a screenshot, or rest on a document, that the report marks `unreadable`.

Status is `needs work` when any `defect`, `missing state` or `guidance conflict` exists; otherwise `incomplete` when any document or screenshot is `unreadable`; otherwise `satisfied`. `pattern` findings, repeated drift that should become a reusable component or documented rule, do not change status.

A report that omits or invents an image, assigns a wrong variant, cites an unknown image or variant, omits a configured document, breaks the evidence rules or contradicts its status gets one repair run, then fails. Provider failures and nonzero exits fail too. Agent entry points print a versioned JSON `error` object with code `design_review_failed`; the root command prints a human diagnostic. A valid review exits zero whatever its status.

## Implementation loop

When `[design_review]` is configured and the current managed brief enables the `ui` surface, the implementation workflow requires the design review loop before the implementation quality gate. An explicit ad hoc objective does not inherit it from an unrelated active brief. Each iteration runs `agent design-review -o <log>`, records a `review` workbook entry, fixes findings and records a `review-resolution` entry. The loop ends at `satisfied`; `pattern` findings are reported as backlog. If a review is still `incomplete` after one recapture and re-review with no material finding, the agent records the limitation and may proceed. When a remaining finding needs a product decision, such as a `guidance conflict`, the agent fixes everything else and asks the user before running the quality gate. No gate type is added.

The `web-app` [architecture standard](architecture-review.md) recommends this loop: user journeys that drive both behavior tests and deterministic screenshot capture over the same port fakes.
