---
id: 0021-user-centered-contact-surfaces
sequence: 21
slug: user-centered-contact-surfaces
status: done
created_at: 2026-09-27T07:55:25+02:00
started_at: 2026-09-27T13:32:35+02:00
finished_at: 2026-09-27T14:52:00+02:00
branch: change/0021-user-centered-contact-surfaces
project_flavor: python-lib
contact_surfaces:
  - public_api
  - configuration
---
# Change Brief

## Request

Make `Critical Contact Surfaces` describe the surfaces a user of the change cares about, written from that user's point of view, instead of every repository boundary the implementation touches. Retire `tests` as a contact surface.

## Desired Behavior

Briefs become readable again because their contact surfaces only contain what someone outside the change will notice. A contact surface is something a named user depends on: the person running a CLI command, the author of `agent-flow.config`, code importing a library, an API client, or an app user. A brief lists a surface only when the change alters what that user sees or relies on, and each entry says, in plain sentences, what the user does, what they observe, and what fails and how.

Mechanics that no outside user can observe, such as adapters, seams, argument tables, retry internals, and test fakes, stop appearing as contact-surface entries. When they matter, they go in `High-Level Implementation Notes` in a few sentences; otherwise the implementer decides. The raw DBML grammar for `### persistence` and the strict bullet grammar for `### api` stay as they are, because the CLI validates them and their users read schemas.

The brief reviewer checks the same rule. An entry that cannot be tied to a user who would notice the change, or internal detail inside an entry, is a finding, and the reviewer names what to remove instead of asking for more detail.

`tests` stops being a contact surface because tests have no outside user in this sense. The behavior a change must prove lives in `Behavioral Test Scenarios`, and how a test harness is built, when that matters, lives in `High-Level Implementation Notes`. Existing projects that still list it keep working.

## Context

`docs/contact-surfaces.md` defines a contact surface as "the repository boundary a change touches", selected by ownership. The contract partial gives each surface a list of fields to fill in, most of them implementer concerns: `tests` asks for the "fixture/fake boundary", `background_jobs` for the "transaction boundary" and "retry/backoff", `backend_integration` for the "adapter boundary" and "test fake expectations". Recent briefs follow this literally. In `0020-provider-aware-review-output`, `Critical Contact Surfaces` is 1,914 of 2,677 words and covers all six enabled surfaces, including flag-parsing tables, a log-writer seam, and fake provider executables.

Every flavor's default surfaces include `tests`. `sync` and `validate config` reject unknown surface IDs, so removing `tests` from the catalog without a migration would stop `sync` in every existing project.

## Critical Contact Surfaces

### public_api

- `agent prompt <mode>` for `clarify`, `review-brief`, `implement`, and `review`
  - purpose: an agent writing or reviewing a brief through `clarify` or `review-brief` gets the user-centered definition of a contact surface. The `implement` and `review` prompts keep listing enabled surfaces without a definition, as today. None of the four offers `tests` as a surface.
  - inputs: unchanged.
  - outputs: the rendered prompt. Its enabled-surface list omits `tests` and never labels it "Unknown configured surface (requires repair)"; for a config that still lists `tests`, the output is identical to the same config without it.
  - errors: unchanged.
  - compatibility: projects that still list `tests` render these prompts without any repair step.
  - side effects: none.
- `agent prompt configure`
  - purpose: the person running `configure` on a config that still lists `tests` ends up with a config that no longer lists it.
  - inputs: unchanged. The prompt is built from the raw `[surfaces].enabled` list as written in `agent-flow.config`, so it can still see `tests` even though other commands ignore it.
  - outputs: the enabled-surface list omits `tests`, like the other prompts. When the raw list contains `tests`, the prompt additionally tells the configure agent that `tests` is retired and no longer supported, that the intended config it writes must drop `tests` while keeping every other entry in its original order, and that it should tell the user it removed `tests` without asking first. If `tests` was the only entry, the prompt tells the agent to ask the user which surfaces to enable instead, because the only configured surface is retired and the config stays invalid until the user picks replacements. All other surface-preservation rules stay as they are.
  - errors: unchanged.
  - compatibility: configs without `tests` render exactly as today.
  - side effects: none from rendering; the configure agent writes the config through the existing validate-then-replace flow.
- `agent validate brief <path>`
  - purpose: a brief author who still lists `tests` learns where that content belongs now.
  - inputs: unchanged.
  - outputs: for a brief whose `contact_surfaces` lists `tests`, `ok: true` with a `surface_retired` warning saying `tests` is retired and its behavior belongs in `Behavioral Test Scenarios`.
  - errors: unchanged; other unknown surfaces keep today's `surface_unknown` warning.
  - compatibility: briefs that list `tests` still validate, so `start` is not blocked.
  - side effects: none.
- `agent doctor`
  - purpose: a maintainer whose config still lists `tests` learns it is retired and how it goes away.
  - inputs: unchanged.
  - outputs: when `[surfaces].enabled` lists `tests`, a `surface_retired` warning naming it and saying that `configure` will remove it, or that the user can delete it.
  - errors: unchanged; the warning does not make `ok` false.
  - compatibility: projects without `tests` see no new output.
  - side effects: none; the config file is not modified.
- `agent-flow sync` and `.agent-flow/cli.sh sync`
  - purpose: a maintainer upgrading agent-flow keeps a working install even though their config still lists `tests`.
  - inputs: unchanged.
  - outputs: unchanged. A config that lists `tests` next to at least one other surface syncs successfully instead of failing config validation.
  - errors: a config whose only surface is `tests` fails with `surfaces_retired_only`, saying `tests` is retired and asking the maintainer to choose other surfaces, for example by running `configure`. Every other invalid configuration, including other unknown surface IDs, fails as today.
  - compatibility: this is the upgrade path for every existing project, since every flavor's defaults listed `tests`.
  - side effects: unchanged; `agent-flow.config` is never rewritten.
- `agent validate config --intended <path>`
  - purpose: the configure agent, or a maintainer, can validate an intended config that still lists `tests`.
  - inputs: unchanged.
  - outputs: `ok: true` for an otherwise valid config that lists `tests` next to at least one other surface.
  - errors: a config whose only surface is `tests` fails with `surfaces_retired_only`. Other unknown surface IDs still fail with `surface_id_invalid`.
  - compatibility: accepting `tests` alongside other surfaces means a partially migrated config never blocks the validate-then-replace flow.
  - side effects: none.

### configuration

- `[surfaces].enabled`
  - `tests` is accepted and ignored when at least one other surface is listed. `sync`, `validate config --intended`, and every other command keep working, and the remaining IDs keep their order.
  - A list whose only entry is `tests` is invalid with `surfaces_retired_only` until the maintainer chooses other surfaces. Commands that validate the config, such as `sync`, fail with that error; `configure` asks the user which surfaces to enable.
  - `sync` and the other non-interactive commands never rewrite `agent-flow.config`. The configure flow removes `tests` the next time it writes the config.
  - New projects and flavor defaults no longer include `tests`.
  - Any other unknown ID keeps today's behavior: validation fails and the configure flow asks the user how to resolve it.

## Edge Cases

A config that lists only `tests` would have no surfaces left once `tests` is removed. That config is invalid until the maintainer chooses other surfaces, so no brief can be created from an empty surface list. Configs with an explicitly empty list keep today's behavior; this change does not alter them.

Archived briefs under `changes/done/` keep their `tests` subsections. They are history and are not revalidated.

Queued briefs `0012-clarify-loop-integration-test-harness` and `0016-address-valid-in-scope-pr-findings` list `tests`. This change moves their test content into each brief's `Behavioral Test Scenarios` and `High-Level Implementation Notes`, without changing what either brief asks for, so no queued brief lists a retired surface. `0012` is a change to the test harness itself: the test behavior it must prove goes to its scenarios, and how the harness is built goes to its implementation notes.

## Behavioral Test Scenarios

- Given a project whose config lists `["public_api", "tests", "configuration"]`, when the user runs `sync`, then sync succeeds and rendered prompts list `public_api` and `configuration` in that order, with no `tests` entry and no "requires repair" label.
- Given the same project, when the user runs `agent doctor`, then it reports a warning naming `tests` as retired, and the config file is unchanged.
- Given the same config written to an intended path, when the user runs `validate config --intended`, then validation returns `ok: true`.
- Given a config that lists an unknown ID other than `tests`, when the user runs `validate config --intended`, then it still fails with `surface_id_invalid`.
- Given a config that lists `["public_api", "tests"]`, when the user runs `configure`, then the configure prompt names `tests` as retired, tells the agent to drop it from the intended config while keeping `public_api`, and does not label it as requiring repair.
- Given a config whose `[surfaces].enabled` is `["tests"]`, when the user runs `sync` or `validate config --intended`, then it fails with `surfaces_retired_only` and a message asking the maintainer to choose other surfaces.
- Given the same config, when the user runs `configure`, then the configure prompt names `tests` as retired and tells the agent to ask the user which surfaces to enable before writing the config.
- Given a newly initialized project of any flavor, when the user reads `agent-flow.config`, then `tests` is not among the enabled surfaces.
- Given a brief whose frontmatter lists `tests`, when the user runs `validate brief`, then validation succeeds with a warning that names `tests` as retired and points to `Behavioral Test Scenarios`.
- Given any flavor, when the user renders the clarify and review-brief prompts, then they define a contact surface by the user who depends on it, direct internal mechanics to `High-Level Implementation Notes`, and contain no `tests` surface guidance.

## Non-Goals

- Split the brief into a human layer and a contract layer, or move `Critical Contact Surfaces`.
- Change the `### persistence` or `### api` grammar or their validators.
- Add `Current Behavior` to non-app templates, add example excerpts to prompts, or change workbook structure; those are separate proposals.
- Rewrite archived briefs.
- Rewrite `agent-flow.config` from `sync` or any other non-interactive command.

## Open Questions

None.

## Accepted Assumptions / Risks

- "Drop `tests` at load and print a notice" is implemented by ignoring the retired ID when computing effective surfaces, warning from `doctor`, and having the configure flow remove it. Non-interactive commands do not rewrite the config, because `sync` never writes it today.
- [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) and the configure prompt gain one exception to "preserve surface preferences exactly": a surface that agent-flow itself retired is removed by the configure flow, and ignored by every other command until then, rather than treated as invalid.
- Briefs written by agents may still drift back toward implementer detail; the brief reviewer's new check is the guard against that.

## High-Level Implementation Notes

Keep a small set of retired surface IDs next to the surface catalog in `flavors.py`, and use it in four places: filtering effective surfaces when the config loads, skipping them in config validation, warning in `doctor` and brief validation, and telling the configure prompt which raw configured IDs to drop. The loaded config keeps both lists: the raw configured IDs exactly as written, and the effective surfaces with retired IDs removed. Every prompt, brief creation, and validation uses the effective list. The configure prompt also receives the raw list, both when the config loads normally and on the existing repair path, so it can detect `tests` and give the removal guidance. Rewrite `docs/contact-surfaces.md` around the user who depends on each surface, keeping its ownership guidance for `api`, `backend_integration`, `external_integrations`, and `auth`, but written from each surface's user's side. Reframe the per-surface field lists in [partials/contact-surface-contract.md.j2](../../../agent_flow/assets/templates/partials/contact-surface-contract.md.j2) as the questions that surface's user would ask, and add the "can you name who would notice?" check to the review voice. Update the surface-preservation rule in [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) and [prompts/configure.md.j2](../../../agent_flow/assets/templates/prompts/configure.md.j2) with the single exception for surfaces agent-flow itself retired. Update tests that use `tests` as a sample valid ID to use another surface.

## Acceptance Criteria

- `docs/contact-surfaces.md`, the contract partial, and the clarify and review-brief prompts define a contact surface by the user who depends on it and send unobservable mechanics to `High-Level Implementation Notes`.
- [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md) and the configure prompt state the retired-surface exception, and the configure prompt handles a config that still lists `tests` as described under `public_api`.
- The brief reviewer treats entries with no identifiable outside user, and internal detail inside entries, as findings and names what to remove.
- `tests` is absent from the catalog, flavor defaults, and every rendered enabled-surface list. The configure prompt is the only one that mentions it, and only to remove it. Configs that still list it keep working, with a `doctor` warning and no rewrite by non-interactive commands.
- Briefs listing `tests` validate with a retirement warning; queued briefs `0012` and `0016` no longer list it, still validate, and keep the same requested behavior.
- Rewriting `0020`'s contact surfaces under the new rules, as an uncommitted check, shrinks that section from about 1,900 words to under 600 without losing anything an implementer needs.
- Focused subprocess tests cover the scenarios above, and the full test suite and Ruff checks pass through `uv run --active`.

## Review Checklist

- Confirm each contact-surface entry in this brief names what its user observes.
- Confirm existing projects that list `tests` keep syncing without a config rewrite.
- Confirm unknown IDs other than `tests` still go through the repair flow.
