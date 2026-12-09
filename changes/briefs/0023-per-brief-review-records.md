---
id: 0023-per-brief-review-records
sequence: 23
slug: per-brief-review-records
status: todo
created_at: 2026-09-27T12:43:42+02:00
started_at: 2026-09-27T20:19:58+02:00
finished_at:
branch: change/0023-per-brief-review-records
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
---
# Change Brief

## Request

Let every queued brief keep its own clean brief review, so reviewing one brief never makes another one need reviewing again before it can start.

## Desired Behavior

Each queued brief keeps its own clean review record, so a maintainer can clarify several ahead of time and start them in any order. Marking one brief clean never affects another.

A queued brief's review record lives next to the queued briefs, in `changes/briefs/.gates/`, and is ignored by Git like `changes/current/`. When a brief starts, its record moves into the current change, so an active change and its archive look as they do today.

Projects that already have a clean review recorded for a queued brief keep it: `sync` moves it to the new place.

Recording a queued brief review does not invalidate a clean implementation review whose explicit target is unchanged.

## Critical Contact Surfaces

### public_api

- `agent gate mark-clean --gate brief-review --target <brief> --review-agent-id <id> [--readiness <r>]`
  - purpose: the clarification owner records a ready review for one brief.
  - inputs: unchanged. `<brief>` must be a queued brief, meaning a `.md` file directly inside `changes/briefs/`, or the current change's `<project-root>/changes/current/CHANGE.md`.
  - outputs: for a queued brief, writes `changes/briefs/.gates/<name>.json`, where `<name>` is the brief's file name without `.md`. The file name, not the frontmatter `id`, keys the record, so the record path is always a single file inside `.gates/` whatever the frontmatter holds; for the current change, writes `<project-root>/changes/current/gates/brief-review.json` as today. The record's fields are unchanged. The command prints the record path as today.
  - errors: any other target fails with `brief_review_target_invalid` naming it, and writes nothing.
  - compatibility: marking a queued brief clean does not stale the implementation gate unless that queued record is itself the gate's explicit target; the existing explicit-target hash rule continues.
  - side effects: creates `changes/briefs/.gates/` when needed.
- `agent gate status --gate brief-review [--target <brief>]` and `agent validate brief-review <brief>`
  - purpose: anyone checking a brief learns whether its own review is fresh.
  - inputs: unchanged.
  - outputs: with a queued-brief target, the state comes from that brief's record only. With the current change's brief as target, or with no target, it comes from `<project-root>/changes/current/gates/brief-review.json`, as today. The moved record remains unchanged: an explicit current-brief target compares the new current file with the queued brief's recorded hash and reports `target_changed` until the current brief is reviewed again; no-target status reports that the moved ready record is fresh, as today. Output keys are unchanged.
  - errors: unchanged; a queued brief without a record reports `QUALITY_GATE_REQUIRED`.
  - side effects: none.
- `agent status`
  - purpose: a maintainer checks the current change's review state.
  - outputs: `checks.brief_review_gate` still describes the current change's record. Queued briefs' records are not listed; a maintainer checks one with `agent gate status --gate brief-review --target <brief>`.
- `agent gate invalidate --gate brief-review --reason <reason> [--target <brief>]`
  - purpose: the owner withdraws one brief's clean review.
  - inputs: new optional `--target`, accepting the same targets as `mark-clean`. Without it, the current change's record is invalidated, as today.
  - outputs: writes an invalidated record at the target's record path.
  - errors: `brief_review_target_invalid` for any other target.
- `agent-flow start <brief>`
  - purpose: a maintainer starts a brief whose own review is fresh.
  - outputs: `start` checks the brief's record in `changes/briefs/.gates/`. After `<project-root>/changes/current/CHANGE.md` is written, the record moves unchanged to `<project-root>/changes/current/gates/brief-review.json`.
  - errors: a brief with no fresh record fails as today, and nothing moves. If `<project-root>/changes/current/gates/brief-review.json` already exists, `start` fails before changing the queued brief or branch and preserves both records. A later failure restores workflow files and the queued brief while leaving any already completed Git branch creation or switch in place, as today.
  - compatibility: other queued briefs' records are untouched.
- `agent-flow sync` and `agent-flow init`
  - purpose: a maintainer installs or refreshes local workflow files and preserves a queued brief's existing review.
  - outputs: with `.gitignore` management on, `.gitignore` gains `changes/briefs/.gates/` beside `changes/current/`.
  - migration: when `<project-root>/changes/current/CHANGE.md` does not exist and `<project-root>/changes/current/gates/brief-review.json` names a queued brief as its `target`, `sync` moves that record to `changes/briefs/.gates/<name>.json` for that brief's file name, unchanged, unless a record already exists there. Any other legacy record is left alone.
  - errors: existing setup errors are unchanged; migration never overwrites an existing per-brief record.
  - side effects: as above; nothing else changes.
- `agent doctor`
  - purpose: a maintainer checks whether queued review records are excluded from Git and still belong to queued briefs, while these cleanup warnings leave the project diagnosis successful.
  - outputs:
    - a `brief_gates_not_gitignored` warning when `changes/briefs/.gates/` is not listed in `.gitignore`, like `current_not_gitignored`;
    - a `brief_review_record_orphaned` warning for each record in `changes/briefs/.gates/` whose name matches no queued brief file.
  - errors: unchanged; neither warning makes `ok` false.

### configuration

- `integration.manage_gitignore` in `agent-flow.config` and `agent config help`
  - purpose: a maintainer configuring local workflow sees which change-state paths the setting keeps out of Git.
  - inputs: the existing boolean setting is unchanged.
  - outputs: `agent config help` names both `changes/current/` and `changes/briefs/.gates/`; with management enabled, `init` and `sync` list both paths in `.gitignore`, while disabled management leaves that file untouched.
  - errors: unchanged; `doctor` warns when the queued-record entry is missing without failing the diagnosis.

## Context

- Every gate record is written to `changes/current/gates/<gate>.json` (`_gate_record_path` in `workflow.py`), so there is one brief-review record for the whole project.
- `start` checks that record against the brief's hash, so marking a second brief clean makes the first one fail `start` until it is reviewed again. Today `0021` holds the record and `0022` is `ready` but cannot be marked without making `0021` stale.
- `changes/current/` is ignored by Git and holds only current work, so it is the wrong place for records about briefs that have not started.
- The clarify prompt already passes `--target <brief>` to `mark-clean` and `gate status`, so it needs no change.

## Edge Cases

A brief file renamed after its review gets a new record name; its old record becomes orphaned and `doctor` reports it. The renamed brief needs a new review.

A brief deleted from the queue leaves its record behind, reported the same way; agent-flow never deletes records itself.

Editing a queued brief after its review makes only that brief's record stale, through the existing hash check.

If `start` fails after its checks, the record stays in `changes/briefs/.gates/`. If failure occurs after writing `<project-root>/changes/current/CHANGE.md` but before moving the record, `start` removes the current brief and any workbook it created, restores the queued brief's prior content, and preserves any files already present in `changes/current/`. A Git branch created or selected before the failure remains in place; retrying `start` can reuse it.

## Behavioral Test Scenarios

- Given two queued briefs A and B, when the owner marks A clean and then B clean, then `gate status --target` reports `QUALITY_GATE_FRESH` for both and `start A` succeeds.
- Given A has a fresh record, when the owner runs `start A`, then `<project-root>/changes/briefs/.gates/A.json` no longer exists, `<project-root>/changes/current/gates/brief-review.json` holds the same content, and `agent status` reports `checks.brief_review_gate` as fresh; B's record is untouched.
- Given A has started with its unchanged moved record, when the owner runs `gate status --gate brief-review --target changes/current/CHANGE.md`, then it reports `QUALITY_GATE_REQUIRED` with `target_changed` until that current file is reviewed again, while no-target status remains fresh.
- Given A has started with its moved review record, when the owner runs `finish`, then the archived change includes the same record under its `changes/done/<change-id>/gates/brief-review.json`.
- Given a started change, when the owner runs `mark-clean --gate brief-review --target changes/current/CHANGE.md`, then it writes `<project-root>/changes/current/gates/brief-review.json` as today.
- Given a queued brief without a record, when the owner runs `start`, then it fails as today and no file moves.
- Given A has a fresh record and the Git fake fails the branch step, when the owner runs `start A`, then it fails, `<project-root>/changes/briefs/.gates/A.json` is unchanged, and no `<project-root>/changes/current/gates/brief-review.json` is created.
- Given A has a fresh record, Git creates A's branch, and workbook creation fails after `<project-root>/changes/current/CHANGE.md` is written, when the owner runs `start A`, then the queued brief and its review record are byte-for-byte unchanged, the new current brief and workbook are absent, files already present in `changes/current/` remain, and A's branch remains created and selected.
- Given A has a fresh queued record and `<project-root>/changes/current/gates/brief-review.json` already exists without a current brief, when the owner runs `start A`, then it fails before the branch step, preserves the queued brief and both records byte-for-byte, and creates no current brief.
- Given A and B are marked clean, when A is edited, then A reports `QUALITY_GATE_REQUIRED` and B stays fresh.
- Given A and B are marked clean, when the owner runs `agent validate brief-review` for each and then edits A, then validation initially reports both fresh and afterward reports A required with `target_changed` while B remains fresh.
- Given A and B are marked clean, when the owner runs `gate invalidate --gate brief-review --target A --reason r`, then A reports required and B stays fresh.
- Given a queued brief whose frontmatter `id` is `../escape`, when the owner marks it clean, then the record is written as `changes/briefs/.gates/<file name>.json` and nothing is written outside `.gates/`.
- Given a target outside `changes/briefs/`, inside a subdirectory of it, or other than `<project-root>/changes/current/CHANGE.md`, when the owner runs `mark-clean` or `invalidate` for `brief-review`, then it fails with `brief_review_target_invalid` and writes nothing.
- Given no current change and a legacy `<project-root>/changes/current/gates/brief-review.json` whose target is queued brief A, when the user runs `sync`, then the record moves to `<project-root>/changes/briefs/.gates/A.json` unchanged and `start A` succeeds; running `sync` again changes nothing.
- Given no current change, a legacy record whose target is queued brief A, and an existing `<project-root>/changes/briefs/.gates/A.json`, when the user runs `sync`, then `A.json` is byte-for-byte unchanged and the legacy record stays where it is.
- Given a current change and a legacy record, or a legacy record whose target is not a queued brief, when the user runs `sync`, then the record stays where it is.
- Given `.gitignore` management on, when the user runs `init` or `sync`, then `.gitignore` lists `changes/briefs/.gates/`; given it off and the entry missing, `doctor` warns with `brief_gates_not_gitignored` and `ok` stays true.
- Given a record in `changes/briefs/.gates/` for a name with no queued brief file, when the user runs `doctor`, then it warns with `brief_review_record_orphaned` naming the record and `ok` stays true.
- Given a clean implementation gate and `.gitignore` management off, when the owner marks a queued brief clean, then the implementation gate stays fresh.
- Given Git reports a queued review record under `changes/briefs/.gates/` as tracked, when the owner marks that brief clean, then the implementation gate stays fresh despite the tracked record's change.
- Given a clean implementation gate explicitly targets a queued review record, when the owner marks that brief clean again, then the implementation gate reports `target_changed` because its explicit target changed, while the record remains excluded from the workspace fingerprint.
- Given a maintainer runs `agent config help`, when they inspect `integration.manage_gitignore`, then its description names both `changes/current/` and `changes/briefs/.gates/` as managed ignore entries.

## Non-Goals

- Change the brief-review record fields, the review prompt, or how freshness is judged.
- List queued briefs' review states in `agent status`.
- Delete orphaned records automatically.
- Change the implementation gate beyond excluding `changes/briefs/.gates/`.

## Open Questions

None.

## Accepted Assumptions / Risks

- This brief lands after `0021-user-centered-contact-surfaces` and `0022-pennybird-migration-readiness`, so change folders are fixed under `changes/` and the implementation-gate fingerprint exists.
- Brief-review records are local evidence, like `changes/current/`, so they are not committed; a fresh clone must review a brief again before starting it.
- `brief_gates_not_gitignored` intentionally checks the literal `changes/briefs/.gates/` entry in the root `.gitignore`, matching `current_not_gitignored`. The broader effective-ignore allowance in archived change 0019 concerns local-install files; this new diagnostic follows the explicit brief-review-record contract even when another Git exclude rule happens to cover the directory.
- A moved queued review record retains its original hash and target. An explicit current-brief status check therefore requires a new review; no-target status and `agent status` continue to report the moved ready record without rehashing a target, matching the prior gate behavior.
- A pre-existing current brief-review record is preserved even when no current brief exists; `start` stops before branch or workflow-file changes rather than replacing that evidence.

## High-Level Implementation Notes

Replace `_gate_record_path` with a function that takes the gate and target: the brief-review gate maps a queued brief to `changes/briefs/.gates/<file stem>.json` and the current brief, or no target, to `<project-root>/changes/current/gates/brief-review.json`; every other gate keeps today's path. Use it in `mark_gate_clean`, `gate_status`, and `invalidate_gate`. Move the record at the end of `start_change`, after `<current-change>/CHANGE.md` is written. Put the legacy migration and the `.gitignore` entry in the same sync step that manages `changes/current/`, and add the two `doctor` warnings next to `current_not_gitignored`. Ensure the implementation fingerprint applies the documented `changes/briefs/.gates/` exclusion.

## Acceptance Criteria

- Each queued brief keeps its own brief-review record, and marking or invalidating one never changes another's state.
- `start` requires and moves the started brief's own record; `finish` archives it as today.
- `sync` migrates a legacy record for a queued brief once, ignores records under `changes/briefs/.gates/` in Git, and `doctor` reports orphaned records and a missing ignore entry.
- Marking a queued brief clean never makes the implementation gate stale through the workspace fingerprint; the existing explicit-target hash still detects a change when the queued record itself is the implementation review target.
- `agent config help` describes both ignore entries managed by `integration.manage_gitignore`.
- Focused subprocess tests in disposable projects cover the scenarios above, and the full test suite and Ruff checks pass through `uv run --active`.

## Review Checklist

- Confirm no path lets one brief's review record make another brief fresh or stale.
- Confirm the current change and its archive keep today's gate layout.
- Confirm the legacy migration never overwrites an existing record or moves a record that belongs to the current change.
