---
id: 0022-pennybird-migration-readiness
sequence: 22
slug: pennybird-migration-readiness
status: done
created_at: 2026-09-27T09:10:00+02:00
started_at: 2026-09-27T16:09:48+02:00
finished_at: 2026-09-27T20:08:24+02:00
branch: change/0022-pennybird-migration-readiness
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
---
# Change Brief

## Request

Give agent-flow everything PennyBird's own brief-and-implement process relies on, so PennyBird can move onto agent-flow without its workflow getting weaker. After this change, PennyBird migrates by running `configure`, and deletes `prompts/*-feature-brief.md`, `<PennyBird>/prompts/review-feature-implementation.md`, and `tools/feature-workflow`.

## Desired Behavior

A PennyBird maintainer runs `configure` in the PennyBird repository and writes the next feature as `changes/briefs/0001-<slug>.md`. PennyBird's existing `docs/features/` folders stay where they are, as ordinary project files. From then on, clarifying, implementing, and reviewing a feature holds agents to the same bar PennyBird's prompts do today. The change has six parts.

**1. A clean implementation review covers the code that exists now.** Once a review is marked clean, adding, editing, or removing a tracked file or an untracked file Git does not ignore, a prompt override, or the brief makes the gate required again, and `gate status` says which files changed. Workbook entries and other files in the current change directory, other untracked ignored files, and a `sync` rebuild of the embedded CLI do not unless one of those files is the explicit review target; a changed target always makes its gate required.

**2. The change layout is fixed.** Queued briefs, the current change, and finished changes always live in `changes/briefs/`, `changes/current/`, and `changes/done/`. The `workflow.briefs_dir`, `workflow.current_dir`, and `workflow.done_dir` settings are retired: a config that still sets them keeps working, `doctor` warns, and `configure` removes them. Sequence numbers are read at any digit width, so `workflow.sequence_digits` values other than 4 work.

**3. App briefs show today and tomorrow.** `swift-app` and `web-app` briefs gain a required `Current Behavior` section right after `Request`. Their UI contract lives in `Copy` and `Design And Layout`, and `### ui` refers to those sections instead of repeating them.

**4. Visual moments are opt-in.** A project turns them on with one instruction in `agent-flow.config` saying how to capture a moment. Briefs then name the moments a reviewer must see, the implementer captures and registers one screenshot per moment, and the reviewer opens each one. Without the instruction, prompts have no visual-moment guidance and brief and artifact validation impose no moment requirements; `agent config help` still documents the optional setting.

**5. Implementation and review hold PennyBird's bar, for every flavor.** Agents keep going on large briefs, reproduce a bug found in review or reported in a PR with a failing test before fixing it, account for every behavioral test scenario, and write workbook entries with fixed sections. Reviews list test gaps apart from findings. When an ongoing implementation request asks to check, handle, or address PR feedback, agents fix confirmed in-scope findings and record each comment's disposition; a standalone investigation or explicit read-only request gets a report without edits.

**6. The swift-app flavor fits iOS work.** Implementation of a swift-app change is not done until the app builds, and new source files are part of the Xcode project. Project-specific rules, such as PennyBird's `xcodebuild` prefix, test naming, and SwiftUI conventions, stay in PennyBird's canonical docs, which the reviewer already enforces.

## Context

The pieces below are what PennyBird's prompts and `tools/feature-workflow` do today that agent-flow does not:

- `mark-clean` hashes only the `--target` file, and `agent status` checks the implementation gate without a target, so it reports `QUALITY_GATE_FRESH` whenever the last review was `ready`. PennyBird's tool fingerprints source, tests, docs, and prompts.
- `_SEQ_RE` in `brief.py` matches only four-digit prefixes, even though new briefs use `workflow.sequence_digits`, so briefs written with another width are not counted when the next number is chosen.
- `workflow.briefs_dir`, `current_dir`, and `done_dir` let a project move the change folders. PennyBird keeps its history in `docs/features/`, but that history stays in place rather than becoming agent-flow's.
- `CANONICAL_SLOT_HEADINGS` already recognises `Current Behavior`, but no template renders it.
- The artifact registry exists but is not linked to briefs; the swift-app implement prompt mentions visual moments in one line.
- `workbook append` writes a bare heading, and `workbook validate` only checks that the file exists. PennyBird's entries have fixed sections and are validated.
- The implementation workflow partial has no completion rules, the review output has no `Test Gaps` section, and there is no PR-comment intake.

## Critical Contact Surfaces

### public_api

- `agent gate mark-clean --gate implementation-review --target <path> --review-agent-id <id>`
  - purpose: the owner records that an independent reviewer found the current project state ready.
  - inputs: unchanged.
  - outputs: unchanged record path. The record now also holds the target hash, an active-brief hash when a current brief exists, an aggregate workspace fingerprint, and one hash per fingerprinted file.
    - Fingerprinted files: every file Git tracks plus untracked files Git does not ignore, plus every file under `.agent-flow/templates/` even when Git ignores it.
    - Excluded from the workspace fingerprint: `changes/current/` and the rest of `.agent-flow/`, such as `agent-flow.pyz` and `cli.sh`. Untracked files Git ignores are never fingerprinted; a tracked file is fingerprinted even when it matches an ignore pattern. An explicitly selected `--target` is hashed separately even if excluded here.
    - Each file's hash covers its content and its executable bit. A symlink is hashed by its link text without being followed, as Git stores it, so a link to a directory or a missing target still fingerprints. A tracked file missing from disk counts as removed.
    - The active brief lives in the excluded `changes/current/`, so its separate hash covers it even when `--target` names another path.
  - errors: when the project is not a Git repository, `git` cannot run, or a fingerprinted file exists but cannot be read, it fails with `workspace_unfingerprintable` naming the cause (for an unreadable file, its path and the OS error), and writes no record.
  - compatibility: `brief-review` records are unchanged.
  - side effects: writes the gate record under the current change's gate directory, as today.
- `agent gate status --gate implementation-review [--target <path>]` and `agent status`
  - purpose: anyone checking workflow state learns whether the recorded clean review still covers the current project.
  - inputs: unchanged; `--target` stays optional and defaults to the recorded target.
  - outputs:
    - `QUALITY_GATE_FRESH` only when the record is `ready` and the target hash, active-brief hash, and workspace fingerprint still match.
    - Otherwise `QUALITY_GATE_REQUIRED` with `reason` set to `no_record`, `not_ready`, `target_changed`, `workspace_changed`, `record_outdated`, or `workspace_unfingerprintable`. When the target is also fingerprinted and both hashes change, `workspace_changed` takes precedence and lists the target path; `target_changed` applies when the target or active brief changes without a workspace fingerprint change.
    - The gate object always gains two keys. `reason` holds the code above, or `null` when fresh. `workspace_changes` is `null` unless `reason` is `workspace_changed`; then it contains sorted project-root-relative paths with `/` separators:
      - `added: string[]`: paths present now but absent from the clean record.
      - `changed: string[]`: paths present in both states whose content or executable bit changed.
      - `removed: string[]`: paths present in the clean record but absent now.
    - `agent status` embeds the same object, with the same keys and path lists, under `checks.implementation_review_gate`.
    - `brief-review` status objects, including `checks.brief_review_gate`, also gain `reason`, limited to `no_record`, `not_ready`, or `target_changed`, and always have `workspace_changes: null`.
  - errors: none new; an unfingerprintable workspace is reported as a required gate.
  - compatibility: records written before this change report `record_outdated`, and one new clean review makes the gate fresh again. Existing keys stay; `reason` and `workspace_changes` are added.
  - side effects: none.
- `agent-flow new`
  - purpose: a maintainer gets the next number after existing changes, in the configured width.
  - inputs: unchanged.
  - outputs: the next sequence is one more than the highest sequence found in `changes/briefs/` and `changes/done/`, reading folder and file prefixes of any digit width, and is written with `workflow.sequence_digits` digits. For `swift-app` and `web-app`, the brief has `## Current Behavior` directly after `## Request`.
  - errors: unchanged.
  - compatibility: projects that already use four digits see no difference.
  - side effects: creates the brief, as today.
- `agent validate brief <path>` and `agent validate all`
  - purpose: brief authors learn about missing sections and bad moment names.
  - inputs: unchanged.
  - outputs:
    - App-flavor briefs without `Current Behavior` fail with `required_slot_missing` for `current_behavior`. Validation checks presence only, not position, as for every other section.
    - With visual moments enabled, each `Visual moments:` list under a scenario is read as bullets of the form `` - `slug`: what to check ``. A slug must be lowercase ASCII letters and digits separated by single hyphens (`[a-z0-9]+(?:-[a-z0-9]+)*`) and is never normalized; any other slug or malformed item in that list fails with `visual_moment_slug_invalid`; a slug used twice in the brief fails with `visual_moment_slug_duplicate`.
  - errors: the codes above, each naming the section or slug.
  - compatibility: `python-lib` and `python-backend` briefs are unaffected. Queued app-flavor briefs written before this change fail until `Current Behavior` is added. With visual moments not configured, `Visual moments:` lists are ignored.
  - side effects: none.
- `agent artifacts validate` with visual moments enabled
  - purpose: the implementer and the reviewer learn whether every moment in the active brief has a screenshot.
  - inputs: unchanged.
  - outputs: fails with `visual_moment_missing` for each moment in the active brief with no artifact registered as `--kind visual-moment --name <slug>`, and keeps `artifact_missing` for a registered file that no longer exists.
  - errors: the codes above, each naming the slug or path.
  - compatibility: unchanged when visual moments are not configured or there is no active brief.
  - side effects: none.
- `agent workbook append --kind <kind> --title <title>` and `agent workbook validate`
  - purpose: the owner writes workbook entries with the sections their kind needs, and learns when the latest entry is incomplete.
  - inputs: unchanged.
  - outputs:
    - `append` writes the entry heading as today, followed by one empty `####` heading per required section for the kind:
      - `implementation`: `What Changed`, `Canonical And Brief Alignment`, `Tests And Verification`, `Surprises And Struggles`, `Workflow Learnings`, `Follow-Ups`.
      - `review`: `Review`, `Findings`, `Scope Notes`.
      - `review-resolution`: `Dispositions`, `Changes`, `Verification`.
      - `pr-comment`: `Comments And Dispositions`, `Changes`, `Verification`.
      - Any other kind: no required sections.
    - `validate` fails with `workbook_entry_incomplete` when the latest entry of a structured kind has a missing or empty required section. `None` counts as content.
  - errors: `workbook_entry_incomplete` naming the entry and section, plus today's `workbook_missing`.
  - compatibility: entries written before this change and entries of unstructured kinds are not checked.
  - side effects: `append` writes to the current workbook, as today.
- `agent doctor`
  - purpose: a maintainer learns that the config still sets a retired path setting.
  - outputs: one `setting_retired` warning for each of `workflow.briefs_dir`, `workflow.current_dir`, and `workflow.done_dir` the config sets, whatever its value. When the value points somewhere other than the fixed path, the warning names that directory, which agent-flow no longer reads.
  - errors: unchanged; the warning does not make `ok` false.
  - side effects: none.
- `agent prompt configure` and `agent prompt init-config`
  - purpose: a maintainer ends up with a config that has no retired settings.
  - outputs: `configure` tells the agent to remove the three retired path settings without asking, as with the retired `tests` surface; `init-config` never writes them. Neither prompt looks for, adopts, or moves history kept outside `changes/`.
  - compatibility: all other configure and init-config guidance stays as it is.
  - side effects: none from rendering.
- `agent prompt clarify`, `agent prompt implement`, `agent prompt review`, `agent prompt review-brief`
  - purpose: agents follow the bar described in Desired Behavior parts 4–6.
  - outputs:
    - `implement`, all flavors:
      - Keep implementing a brief with no open questions until it is complete; size, missing infrastructure, or many coordinated changes are not blockers.
      - A blocker names the specific requirement that cannot be implemented or verified and why.
      - Unimplemented or unverified brief scope is a blocker, never a follow-up.
      - A bug found in review or reported in a PR is reproduced with a focused failing test before the fix, or the workbook explains why that was not practical.
      - The `implementation` workbook entry accounts for every behavioral test scenario as covered directly, covered by an executed test of the same code path, or not applicable with a reason. Unfinished work is never not applicable.
      - PR-comment intake: find the active brief from the current change, diff, or PR; treat each comment as a proposed change checked against the brief and canonical docs; record each disposition (valid, already addressed, invalid, out of scope, or blocked) in a `pr-comment` entry; ask the user when a comment needs behavior the brief does not settle; run a new review only when files changed.
    - PR-comment authority: within ongoing implementation work, a request to check, handle, address, or fix comments authorizes the agent to fix confirmed valid, in-scope findings. A standalone request only to investigate, inspect, look at, or triage comments, or an explicit request for a status report, summary, inventory, or no edits, authorizes reporting without changes. Investigation alone is not edit authority. Findings outside the active brief or ad hoc objective require a scope decision before edits.
    - `implement`, `swift-app`: the change is not complete until the app builds and every new source file is part of the Xcode project.
    - `review`, all flavors: output gains a `## Test Gaps` section between `## Findings` and `## Scope Notes`. Missing coverage for a scenario or acceptance criterion is a blocking test gap. A missing pre-fix reproducer is blocking unless the workbook explains why one was impractical. Each scope note is labelled `introduced-by-current-diff`, `pre-existing-blocking`, `pre-existing-non-blocking`, or `needs-user-scope-decision`; blocking notes also appear in `Findings`.
    - `clarify` and `review-brief`, `swift-app` and `web-app`: the UI contract is written in `Copy` and `Design And Layout`; a `### ui` entry refers to those sections and adds only what they cannot express, such as an accessibility identifier tests depend on.
    - Visual moments, only when `[visual_moments].instruction` is set:
      - `clarify` asks for named moments under scenarios whose outcome needs visual inspection, in the brief format above.
      - `review-brief` checks that scenarios needing visual inspection name unique moments and say what each screenshot must show.
      - `implement` tells the agent to capture every moment in the active brief using the configured instruction, quoted exactly, inspect each screenshot, and register it with `agent artifacts add <path> --kind visual-moment --name <slug>`.
      - `review` tells the reviewer to run `agent artifacts validate`, open every registered visual-moment screenshot, and judge it against the moment's instruction; a missing, stale, or unconvincing screenshot is a blocking test gap.
      - When the instruction is unset, no prompt mentions visual moments, including today's swift-app one-liner.
  - errors: unchanged.
  - compatibility: all other prompt content stays as it is.
  - side effects: none.

### configuration

The project maintainer writes `agent-flow.config` and sees optional visual-moment guidance when enabled. When the maintainer sets a retired workflow path, agent-flow warns and continues to use the fixed `changes/` layout, leaving files at the old path untouched.

- `[visual_moments].instruction: string?`
  - The project's own instruction for capturing a moment. agent-flow quotes it exactly and adds nothing tool-specific. PennyBird's will be "Capture with captureVisualMoment(_:in:); files land in Build/UITestScreenshots/<test file>/<testname>/<moment>.png".
  - Absent or empty disables moment guidance and requirements in prompts and validation; `agent config help` still documents the setting.
  - Available in every flavor.
  - Listed in `agent config help`, accepted by `validate config --intended`, and preserved by `sync`.
- `workflow.briefs_dir`, `workflow.current_dir`, `workflow.done_dir`: retired. agent-flow always uses `changes/briefs/`, `changes/current/`, and `changes/done/`.
  - A config that sets any of them still loads; the value is ignored and `doctor` and `validate config --intended` warn with `setting_retired`.
  - `agent config help` no longer lists them, and `sync` leaves `agent-flow.config` as it is.
- `workflow.sequence_digits` is unchanged: it sets the width of new sequence numbers.

## Edge Cases

A renamed file shows as one removed and one added path. Setting or clearing a file's executable bit is a change even when its content is identical; other permission bits are ignored, as Git ignores them.

The artifact registry and screenshots usually sit outside the fingerprint, so registering screenshots after a clean review does not invalidate it unless a changed artifact is the explicit target; staleness is otherwise the reviewer's judgment.

When visual moments are configured, a brief with no `Visual moments:` lists is still valid; not every change has UI.

When a retired path setting pointed elsewhere, agent-flow uses the fixed path anyway and leaves files in the old directory untouched; queued briefs or an active change there must be moved by hand, which the `doctor` warning makes visible.

A workbook whose latest entry predates this change passes validation; the next structured entry is checked.

## Behavioral Test Scenarios

Gate freshness:
- Given a clean implementation gate in a Git project, when a tracked source file is edited, then `gate status` reports `QUALITY_GATE_REQUIRED` with `reason: "workspace_changed"` and `workspace_changes.changed` holding that file's root-relative path, and `agent status` shows the same object under `checks.implementation_review_gate`.
- Given a fresh implementation gate and a fresh brief-review gate, when the user runs `agent status`, then both gate objects have `reason: null` and `workspace_changes: null`.
- Given a clean gate, when an untracked, non-ignored file is created or a tracked file is deleted, then the gate is required and the file is listed as added or removed.
- Given a clean gate, when the executable bit of a tracked script is set without changing its content, then the gate is required with `workspace_changed` and lists that file as changed.
- Given a clean gate, when an untracked, Git-ignored file outside `.agent-flow/templates/` changes, a workbook entry is appended, a non-target file such as `<project-root>/changes/current/notes.md` is added or edited in the current change directory, or `sync` rebuilds `<project-root>/.agent-flow/agent-flow.pyz` and `<project-root>/.agent-flow/cli.sh`, then the gate stays fresh.
- Given a clean gate and a tracked file that matches a `.gitignore` pattern, when that file is edited, then the gate is required and the file is listed as changed.
- Given a clean gate and a Git-ignored `.agent-flow/`, when a file under `.agent-flow/templates/` is added, edited, or removed, then the gate is required and the file is listed.
- Given a clean gate recorded with `--target changes/current/CHANGE.md`, when the active brief is edited, then the gate is required with `target_changed`.
- Given a clean gate whose explicit target is a workbook, another file under `changes/current/`, or `<project-root>/.agent-flow/cli.sh`, when that target changes, then the gate is required with `target_changed` even though the file is excluded from the workspace fingerprint.
- Given a clean gate recorded with `--target source.py` where `source.py` is fingerprinted, when that file is edited, then status reports `workspace_changed` with `source.py` in `workspace_changes.changed`, even though the target hash also changed.
- Given a clean gate recorded with `--target source.py` while `<project-root>/changes/current/CHANGE.md` exists, when only that active brief is edited, then status reports `target_changed` with `workspace_changes: null`.
- Given a clean gate, when the user runs `agent status` before and after a source edit, then `checks.implementation_review_gate.state` goes from `QUALITY_GATE_FRESH` to `QUALITY_GATE_REQUIRED`.
- Given no gate record, when the user runs `gate status`, then the gate is required with `reason: "no_record"`; given a record whose readiness is not `ready`, it is required with `reason: "not_ready"`.
- Given a directory that is not a Git repository, or a Git repository where the `git` command fails, when the owner runs `mark-clean` for the implementation gate, then it fails with `workspace_unfingerprintable` naming the cause and writes no record; `gate status` in the same situation reports `QUALITY_GATE_REQUIRED` with `workspace_unfingerprintable`.
- Given a clean gate, when a fingerprinted file is made unreadable, then `mark-clean` fails with `workspace_unfingerprintable` naming that path and writes no record, and `gate status` reports `QUALITY_GATE_REQUIRED` with `workspace_unfingerprintable`.
- Given a tracked symlink to a directory and another to a missing target, when the owner runs `mark-clean`, then it succeeds; retargeting either link makes the gate required with the link listed as changed.
- Given a gate record from the previous version, when the user runs `gate status`, then it reports `record_outdated`.

Layout and numbering:
- Given `workflow.sequence_digits = 3` and queued briefs `<brief-directory>/001-a.md` and `<brief-directory>/0003-b.md`, when the user runs `agent-flow new`, then the new brief is `changes/briefs/004-<slug>.md`.
- Given `workflow.sequence_digits = 3` and an archived folder `changes/done/0007-old-change/`, when the user runs `agent-flow new`, then the new brief is `changes/briefs/008-<slug>.md`.
- Given `workflow.sequence_digits = 3` and an existing brief file `<project-root>/changes/briefs/0008-next-feature.md` whose frontmatter sequence is `8` and id is `0008-next-feature`, when the user runs `validate brief`, then it passes the identity checks despite the four-digit filename prefix.
- Given a PennyBird-shaped project whose config sets `workflow.done_dir = "docs/features"` and whose `docs/features/` holds folders `001-…` to `030-…`, when the user runs `agent-flow new`, then the new brief is `changes/briefs/0001-<slug>.md`, and `agent doctor` reports `ok: true` with a `setting_retired` warning naming `workflow.done_dir` and `docs/features`.
- Given non-default retired `workflow.briefs_dir` and `workflow.current_dir` settings with a queued brief and active `CHANGE.md` in those old directories, when the maintainer runs `agent current` and `agent-flow new`, then no old active change is detected, numbering uses only `changes/`, the new brief appears under `changes/briefs/`, and the old files remain untouched.
- Given that project with a started change, when the owner runs `finish`, then the change is archived under `changes/done/<id>/` and `docs/features/` is untouched.
- Given a config that sets all three retired path settings to their old defaults, when the user runs `agent doctor` and `validate config --intended`, then each reports one `setting_retired` warning per setting and `ok: true`; `agent config help` lists none of them.
- Given such a config, when the user runs `agent-flow sync`, then it succeeds and `agent-flow.config` is byte-for-byte unchanged.
- Given such a config, when the user renders `configure`, then it tells the agent to remove the three settings without asking; `init-config` never mentions them.

Briefs and prompts:
- Given `swift-app` or `web-app` briefs without `Current Behavior`, when the user runs `validate brief`, then it fails with `required_slot_missing`; a `python-lib` brief without it passes.
- Given a new `swift-app` project, when the user runs `agent-flow new`, then `## Current Behavior` follows `## Request`.
- Given any flavor, when the user renders `implement`, then it contains the completion rules, scenario accounting, the pre-fix reproducer rule with its workbook exception, and the PR-comment intake with all five dispositions; within ongoing implementation it fixes confirmed valid in-scope findings for requests to check or handle comments, treats standalone investigation and explicit read-only requests as reporting, and asks before expanding scope. For `swift-app` it also requires a successful build and Xcode project membership.
- Given any flavor, when the user renders `review`, then its output format has `## Test Gaps` between `## Findings` and `## Scope Notes` and the four scope-note labels; it treats missing scenario or acceptance-criteria coverage as blocking and a missing pre-fix reproducer as blocking unless the workbook explains why one was impractical.
- Given `swift-app` or `web-app`, when the user renders `clarify` and `review-brief`, then they place the UI contract in `Copy` and `Design And Layout` and limit `### ui` to what those cannot express.

Visual moments:
- Given a config with `[visual_moments].instruction` set, when the user runs `agent config help`, `validate config --intended`, and `sync`, then help lists the setting, validation returns `ok: true`, and the setting is still present after sync.
- Given no `[visual_moments].instruction`, when the user renders every prompt, then none mentions visual moments.
- Given `[visual_moments].instruction = ""`, when the user renders every prompt and validates a brief and artifacts containing unregistered or malformed moment lists, then prompts have no moment guidance and validation imposes no moment errors.
- Given the instruction is set, when the user renders `implement`, then it contains the instruction exactly and the `agent artifacts add ... --kind visual-moment` step; `clarify` asks for moments and `review` requires opening every registered screenshot.
- Given the instruction is set, when the user renders `review-brief`, then it tells the reviewer to check that scenarios needing visual inspection name unique moments and specify what each screenshot must show.
- Given visual moments are configured and a brief repeats a slug or uses a slug such as `Account_Rows`, `rows--zero`, or `a/b`, when the user runs `validate brief`, then it fails with `visual_moment_slug_duplicate` or `visual_moment_slug_invalid`; the same brief passes when the setting is absent.
- Given visual moments are configured and a `Visual moments:` list contains an item outside the required bullet form, when the user runs `validate brief`, then it fails with `visual_moment_slug_invalid` naming that item.
- Given visual moments are configured and the active brief names a moment with no registered screenshot, when the user runs `agent artifacts validate`, then it fails with `visual_moment_missing`; a registered screenshot whose file was deleted fails with `artifact_missing`.

Workbook:
- Given a current change, when the owner runs `workbook append` with each of `--kind implementation`, `review`, `review-resolution`, and `pr-comment`, then each entry has that kind's section headings in the order listed under `public_api`; `--kind note` writes no section headings.
- Given the latest entry is any structured kind with a missing or empty required section, when the owner runs `workbook validate`, then it fails with `workbook_entry_incomplete` naming that kind and section; filling every section, even with `None`, makes validation pass.
- Given the latest entry has an unstructured kind or predates this change, when the owner runs `workbook validate`, then no section is required.

## Non-Goals

- Change how the `brief-review` gate judges freshness or what it covers; its status object gains the common `reason` and `workspace_changes` fields specified above.
- Exclude a future `changes/briefs/.gates/` directory from the implementation fingerprint; change `0023-per-brief-review-records` introduces that directory and its matching exclusion after this change.
- Fingerprint without Git, reimplement `.gitignore` matching, or add fingerprint include or exclude settings.
- Detect stale screenshots mechanically, or make `mark-clean` check artifacts or workbooks.
- Ship tool-specific or Xcode-specific commands; those belong in each project's canonical docs.
- Add a separate migration command.
- Read, number from, move, or rewrite history kept outside `changes/`, such as PennyBird's `docs/features/`.
- Add a starting-sequence setting.
- Extend the pre-fix reproducer rule to bugs found during implementation or named in the request; it covers review findings and PR reports, as in PennyBird.
- Add `Current Behavior` to `python-lib` or `python-backend` briefs.
- Perform the PennyBird migration itself; that happens in the PennyBird repository after this lands.

## Open Questions

None.

## Accepted Assumptions / Risks

- PennyBird's first agent-flow change is `0001`, numbered independently of its `docs/features/` folders `001`–`030`.
- Hashing every fingerprinted file on `mark-clean` and `gate status` is acceptable for repositories of PennyBird's size, as PennyBird's tool already does it.
- The new prompt rules make rendered prompts longer. They follow [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) by stating short operational rules and leaving rationale to docs.
- Queued app-flavor briefs in other projects will need a `Current Behavior` section before they can start.
- The pre-fix reproducer rule deliberately keeps PennyBird's exception: when a failing test is not practical, the workbook explains why. The user chose this over a strict rule with no exception.
- This brief is written for the contact-surface rules of `0021-user-centered-contact-surfaces`, which lands first: `tests` is not a contact surface, and test coverage is specified in `Behavioral Test Scenarios`.

## High-Level Implementation Notes

Build this in the order of the six parts, with each part's tests passing before the next begins.

Add a read-only file-listing method to the existing Git adapter, returning tracked files and untracked, non-ignored files, and extend its fake to model a missing repository and a failing `git`. Add files under `.agent-flow/templates/` by walking that directory directly, since Git may ignore it. Hash listed files outside `changes/current/` and the rest of `.agent-flow/`, derive the aggregate from sorted path-and-hash pairs, and store both beside the target and active-brief hashes in the implementation gate record; `gate_status` compares them and falls back to the recorded target.

State the fingerprint boundary in [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) beside the rule on reviewing the final filesystem state: fingerprinted are tracked files, untracked files Git does not ignore, and `.agent-flow/templates/` overrides; excluded are the current change directory, the rest of `.agent-flow/`, and other untracked ignored files.

Make sequence parsing accept any digit width in one shared helper used by allocation and validation. Make the three change paths constants, drop the retired settings from the config model and help, and report them as `setting_retired` through the mechanism `0021` adds for retired surfaces.

Add `current_behavior` to the app flavors' required slots and to the app branch of [briefs/change.md.j2](../../../agent_flow/assets/templates/briefs/change.md.j2). Add the optional `[visual_moments].instruction` setting to the config model, help, and validation, pass it to templates, and guard every visual-moment passage with it. Share one `Visual moments:` parser between brief and artifact validation.

Keep workbook section lists by kind in one table used by both `append` and `validate`. Put the completion rules, scenario accounting, reproducer rule, and PR-comment intake in [partials/implementation-workflow.md.j2](../../../agent_flow/assets/templates/partials/implementation-workflow.md.j2), the `Test Gaps` section and scope-note labels in [partials/review-output.md.j2](../../../agent_flow/assets/templates/partials/review-output.md.j2), the `### ui` rule in the app-flavor part of the contact-surface partial, and the swift-app build rule in the implement prompt's swift-app branch.

Dependencies, entrypoints, and wheel and sdist targets stay unchanged. Edited prompt templates live under `agent_flow/assets/templates/`, which the wheel already ships, and `sync` rebuilds the embedded CLI without adding another generated asset.

## Acceptance Criteria

- A clean implementation gate becomes required after any added, changed, or removed fingerprinted file, names those paths, and counts `.agent-flow/templates/` overrides even when Git ignores them, and survives workbook edits, embedded CLI rebuilds, and changes to other untracked ignored files; `agent status` agrees with `gate status`.
- The change folders are fixed under `changes/`; configs that set the retired path settings keep working with a `setting_retired` warning, and `configure` removes them; sequence numbers of any digit width are read.
- App-flavor briefs require `Current Behavior`, and the template places it after `Request`.
- Without the setting, prompts have no visual-moment guidance and validation imposes no moment requirements; with it, moments are fully enforced.
- Structured workbook entries are written and checked by kind.
- Rendered `implement` and `review` prompts contain the completion rules, scenario accounting, reproducer rule, PR-comment intake, `Test Gaps`, and scope-note labels; swift-app prompts contain the build rule; swift-app and web-app `clarify` and `review-brief` prompts contain the `### ui` rule.
- Focused subprocess tests in disposable projects cover the scenarios above, and the full test suite and Ruff checks pass through `uv run --active`.

## Review Checklist

- Confirm nothing PennyBird's current prompts and `tools/feature-workflow` enforce is lost, other than rules that belong in PennyBird's own docs.
- Confirm no edit to fingerprinted files can leave the gate fresh, and workbook-only edits never force another review.
- Confirm an unset visual-moments instruction leaves no trace in rendered prompts.
- Confirm the Git access used for fingerprinting is read-only.
