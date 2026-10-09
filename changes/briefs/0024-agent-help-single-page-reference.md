---
id: 0024-agent-help-single-page-reference
sequence: 24
slug: agent-help-single-page-reference
status: todo
created_at: 2026-10-01T20:07:47+02:00
started_at:
finished_at:
branch: change/0024-agent-help-single-page-reference
project_flavor: python-lib
contact_surfaces:
  - public_api
---
# Change Brief

## Request

Make `agent --help` a single page that lets an agent use every `agent` command correctly without further `--help` calls, following the approach of `openapi-tools-cli --help` (https://github.com/kardaj/openapi-tools-mcp/commit/cf323226cb88aa9fda11033f59bb0eb7e14174a0). Remove the duplicate `agent` commands the page would otherwise list twice, and record the help rule in canonical guidance so future arguments and subcommands keep it.

## Desired Behavior

One `agent --help` call now shows every `agent` leaf command with its full usage, arguments, options, description, an example, and, for JSON commands, the top-level keys it returns. Agents stop guessing option names, stop running two or three more `--help` calls to reach nested commands, and learn what `status`, `current`, `paths`, and similar commands return before parsing them.

Help stays a command reference. Workflow order (when to clarify, review, mark a gate clean) remains owned by the rendered prompts; the page closes with one section listing each `agent prompt <mode>` with a one-line purpose and says those prompts are the authority for workflow.

Each leaf command's own `--help` shows the same detail for that command. The human-facing commands (`agent-flow --help`, `new`, `clarify`, `start`, …) keep their layout but stop truncating descriptions mid-sentence.

The cleanup leaves one command per job:

- Reviewer launches live under `agent review`: `agent review brief`, `agent review implementation`, and `agent review alignment`. `agent gate review` and `agent alignment-review` are removed; the `gate` group only reads and records gate state.
- Freshness checks live under `agent gate status`. `agent validate brief-review` is removed; `validate` only checks file contents. `agent gate status --gate brief-review --target` now accepts a brief id or slug as well as a path, so looking up a brief's review freshness by id or slug remains available after `validate brief-review` is removed.

The rule is written into `docs/prompt-workflow-philosophy.md`, a configured canonical doc, so implementation and alignment reviews hold future changes to it, and a test fails whenever an `agent` command, argument, or option ships without help text.

## Critical Contact Surfaces

### public_api

- `agent-flow agent --help` and `.agent-flow/cli.sh agent --help`
  - purpose: an agent learns the whole `agent` command set from one call.
  - outputs: the group description, then one section per leaf command named by its full path (for example `agent gate mark-clean`) with its usage line, full description, arguments, options with their help text and defaults, the top-level JSON keys for JSON commands, and at least one example invocation; then one section listing each `agent prompt` mode with a one-line purpose and stating that prompts own workflow sequencing. Descriptions are never truncated.
  - errors: unchanged; `--help` exits 0.
- `agent <group> <command> --help` for every `agent` leaf command
  - purpose: an agent checks one command in detail.
  - outputs: the same description, argument and option help, returned keys, and examples as that command's section on the single page.
- `agent-flow --help` and `agent <group> --help`
  - purpose: a human or agent scans the available commands.
  - outputs: the same layout as today, with each command's full one-line description instead of a description truncated with `...`.
- `agent gate status --gate brief-review --target <brief>`
  - purpose: an owner checks a brief's review freshness by id, slug, or path.
  - inputs: `--target` accepts a path, or the id or slug of a queued brief or the current brief. A value that names an existing path is used as that path. A value that matches no queued or current brief, including an archived brief's id, is treated as a raw path, as today.
  - outputs: unchanged JSON.
  - compatibility: other gates' `--target` stays path-only.
- `agent gate review`, `agent alignment-review`, `agent validate brief-review`
  - purpose: a script or agent still calling a removed command learns it no longer exists.
  - errors: click's usage error for an unknown command, exit status 2. The replacements are `agent review brief --target <brief>` or `agent review implementation`, `agent review alignment`, and `agent gate status --gate brief-review --target <brief>`.
  - compatibility: no deprecated aliases are kept. Rendered prompts never used these commands, so prompt-driven agents are unaffected.

## Context

- The `agent` group has 13 entries, six of them groups (`validate`, `config`, `workbook`, `artifacts`, `gate`, `review`), so reaching a leaf command takes several `--help` calls, and click cuts descriptions at about 45 characters in command listings.
- Many options have no help text, including `gate mark-clean --target/--review-agent-id/--readiness`, `gate status --gate/--target`, `workbook append --kind/--title/--body`, `artifacts add --kind/--name`, and review `--agent/-o/--output`.
- JSON-printing commands do not say what they return, although agents branch on `status`, `current`, `paths`, `doctor`, and `gate status` output.
- `agent gate review --gate <gate>` and `agent review brief|implementation` call the same `_run_review`; `agent alignment-review` is the same function registered again as `agent review alignment`; `agent validate brief-review <brief>` calls the same `gate_status` as `agent gate status --gate brief-review`. `docs/contact-surfaces.md` documents the first two pairs, and only tests use the removed forms.
- The top-level `agent-flow alignment-review` prints a human report and is not a duplicate of `agent review alignment`, which returns JSON; it stays.
- `docs/prompt-workflow-philosophy.md` already says prompts should point to CLI commands instead of restating their mechanics; the help rule is the matching half of that split.

## Edge Cases

`agent current` prints `{}` when no change is active; its help names the keys returned for an active change and says it prints an empty object otherwise.

Commands whose output is not JSON (`agent prompt`, `agent review brief`, `agent review implementation`) describe what they print instead of listing keys; `agent review alignment` lists its JSON keys.

Click arguments take no `help=` parameter, so arguments get the same compact treatment as options: a one-line entry in an arguments list, in the two-column style of the options list (for example `BRIEF  brief id, slug, or path`), with no extra prose.

A `--target` value for `brief-review` that is both an existing file and a brief id is used as the file, matching `resolve_brief_path`.

## Behavioral Test Scenarios

- Given a disposable project, when the user runs `.agent-flow/cli.sh agent --help`, then the output contains a section for every leaf command under `agent`, each with its full command path, usage line, options, and at least one example line, plus the closing section naming every `agent prompt` mode; it exits 0.
- Given that output, when it is checked for `agent gate review`, `agent alignment-review`, and `agent validate brief-review`, then none appears, and no line ends a description with `...`.
- Given a disposable project, when the user runs `agent gate mark-clean --help`, then each of `--gate`, `--target`, `--review-agent-id`, and `--readiness` has help text and an example invocation is shown.
- Given a disposable project, when the user runs `--help` on every `agent` leaf command, then each output contains that command's description, help for each of its options, and an example, and matches its section on the single page.
- Given a disposable project, when the user runs `agent-flow --help` and `--help` on each `agent` group, then each listed command's full first-line description appears without `...` truncation.
- Given a disposable project with an active change, when the documented top-level keys for `agent status`, `agent current`, `agent paths`, `agent doctor`, and `agent gate status` are compared with each command's actual JSON output, then they match exactly.
- Given a disposable project, when the click command tree is used only to enumerate every `agent` leaf command and each one's rendered `--help` is captured through a subprocess call, then each command has a description and an example, each option has help text, and each argument has a non-empty one-line entry in its command's arguments list; a newly added option or argument without help would fail this test.
- Given an archived brief's id, when the owner runs `agent gate status --gate brief-review --target <id>`, then the result matches today's behavior for that raw value.
- Given a disposable project with no active change, when the user runs `agent current` and `agent current --help`, then the command prints `{}` and its help says it prints an empty object when no change is active.
- Given a queued brief marked clean, when the owner runs `agent gate status --gate brief-review --target <id>` and `--target <slug>`, then both report the same JSON as `--target changes/briefs/<file>.md`.
- Given `--target` names no existing path and no brief, when the owner runs `agent gate status --gate brief-review --target <value>`, then the result matches today's behavior for that path.
- Given a disposable project, when the user runs `agent gate review --gate brief-review`, `agent alignment-review`, or `agent validate brief-review <id>`, then each exits 2 with click's no-such-command error.
- Given a disposable project, when the user runs `agent review brief`, `agent review implementation`, and `agent review alignment` with the review fake, then they behave as today, including the alignment JSON output.

## Non-Goals

- Change any kept command's behavior, options, exit codes, or JSON shape, beyond `gate status` accepting brief ids for `brief-review`.
- Let `--target` accept brief ids on `gate mark-clean` or `gate invalidate`.
- Document nested JSON fields.
- Move workflow sequencing into help text or change the rendered prompts.
- Change the human-facing commands beyond untruncated descriptions.

## Open Questions

None.

## Accepted Assumptions / Risks

- Removing `agent gate review`, `agent alignment-review`, and `agent validate brief-review` without aliases breaks any external script calling them; the user accepted this to keep one command per job, and prompts never referenced them.
- `gate status --gate brief-review` still falls back to the project-level record for a target that is neither a queued nor the current brief; this existing behavior is kept and not addressed here.
- Help stays compact, like the referenced `openapi-tools-cli` help: one-line option and argument entries, a short description per command, and short example lines, without explanatory paragraphs.
- Documented JSON keys are guarded by tests only for `status`, `current`, `paths`, `doctor`, and `gate status`; other commands' documented keys rely on review.

## High-Level Implementation Notes

Generate the single page from the click command tree, with a custom group `format_help` for `agent` that walks leaf commands, so it cannot drift from the real options. Keep per-command detail in each command's docstring, option `help=`, and click `epilog` for examples, and reuse them for both the single page and per-command help. Use full first-line descriptions in group command listings. Give `agent` arguments a small click `Argument` subclass that accepts `help=` and render them as a two-column arguments list. Resolve `gate status --target` against queued and current briefs only for the `brief-review` gate, falling back to the raw path otherwise. Update `docs/contact-surfaces.md` to name only the kept review commands, and add a "CLI help" principle to `docs/prompt-workflow-philosophy.md`: `agent --help` is the single-page command reference; every `agent` command, argument, and option has help text; JSON commands name their top-level keys; each leaf command has an example; workflow sequencing stays in prompts. Port tests that used removed commands to the kept ones.

## Acceptance Criteria

- `agent --help` lists every `agent` leaf command with full usage, help text for every argument and option, returned keys for JSON commands, and an example, plus the prompt-mode section; group listings never truncate descriptions.
- `agent gate review`, `agent alignment-review`, and `agent validate brief-review` no longer exist; `agent gate status --gate brief-review --target` accepts brief ids and slugs.
- `docs/prompt-workflow-philosophy.md` states the CLI help rule, and `docs/contact-surfaces.md` names only kept commands.
- A test fails when any `agent` command, option, or argument lacks help, and a test checks documented keys against real output for the listed commands.
- Focused subprocess tests in disposable projects cover the scenarios above, and the full test suite and Ruff checks pass through `uv run --active`.

## Review Checklist

- Confirm the single page is generated from the command tree rather than hand-written.
- Confirm no help text describes workflow order that the prompts own.
- Confirm every removed command has a kept replacement named in this brief and in `docs/contact-surfaces.md`.
