---
id: 0020-provider-aware-review-output
sequence: 20
slug: provider-aware-review-output
status: done
created_at: 2026-09-18T15:52:49+02:00
started_at: 2026-09-18T17:06:50+02:00
finished_at: 2026-09-18T17:47:05+02:00
branch: change/0020-provider-aware-review-output
project_flavor: python-lib
contact_surfaces:
  - public_api
  - packaging
  - configuration
  - observability
  - tests
  - external_integrations
---
# Change Brief

## Request

Wrap independent brief and implementation reviews in provider-aware CLI commands with `-o/--output`, replacing caller-side prompt and output redirection.

## Desired Behavior

Agents should request a review, optionally choose Codex or Claude, and save the complete reviewer output with one agent-flow command. The wrapper launches the reviewer in the local project folder with the configured canned prompt; the reviewer explores the workspace and does its own review, just as Codex did in the sampled “Implement historical indexation jobs” session.

The change makes those existing review calls easier to invoke and inspect. Provider differences belong in the small invocation adapter. Both reviewers receive workspace access and the same review authority; agent-flow does not construct a separate evidence handoff or inspection workflow for Claude.

## Critical Contact Surfaces

### public_api

- `.agent-flow/cli.sh agent review brief`
  - purpose: launch the independent `brief-review` reviewer with its configured canned prompt.
  - inputs:
    - `--target: Path`, required; existing brief inside the project, using existing gate target validation/context.
    - `--agent: "codex" | "claude"`, optional; selects a provider for this call.
    - `-o/--output: Path`, optional; save full reviewer output under the shared output contract.
  - outputs: streamed reviewer output and diagnostics, plus the resolved saved-log path when requested.
  - errors: invalid target/configuration, unavailable prompt/provider, output failure, or reviewer failure.
  - compatibility: same prompt and gate semantics as existing brief review.
  - side effects: launch a separate non-interactive read-only reviewer and optionally write a log; never mark a gate clean automatically.

- `.agent-flow/cli.sh agent review implementation`
  - purpose: launch the independent `implementation-review` reviewer with its configured canned prompt.
  - inputs:
    - `--target: Path?`; preserve the existing implementation gate's optional target context.
    - `--agent: "codex" | "claude"`, optional; same selection contract.
    - `-o/--output: Path`, optional; same output contract.
  - outputs: streamed reviewer output and diagnostics, plus the resolved saved-log path when requested.
  - errors: same prompt/provider/output failure classes; a target or managed current change is not required.
  - compatibility: same project filesystem review and objective discovery as existing implementation review.
  - side effects: launch the reviewer and optionally write a log; finding resolution and clean-gate recording stay with the owner.

- `.agent-flow/cli.sh agent gate review --gate <gate>`
  - purpose: retain the existing command as an alternative entrypoint to the same runner.
  - inputs: existing `--gate` and `--target`, plus the same optional `--agent` and `-o/--output`.
  - outputs: same review output and optional log.
  - errors: same input/provider/output failures; brief review still requires a target.
  - compatibility: existing calls and legacy Codex model/effort settings remain usable without new configuration; configured protected extra arguments are subject to the intentional rejection rule below.
  - side effects: reviewer launch and optional log only; no gate-record mutation.

- Shared output contract
  - purpose: replace `> log 2>&1` with internal file handling.
  - inputs:
    - Relative output paths resolve against the caller's working directory; absolute paths are accepted.
    - Load the configured prompt and validate ordinary command/configuration inputs before opening/truncating a log.
  - outputs:
    - Without `--output`, stream output as today.
    - With `--output`, stream and save all child stdout/stderr, including emitted session ID, progress, findings, and failure diagnostics.
    - Preserve the provider's emitted format rather than saving only its final answer.
    - Print the resolved saved-log path through wrapper diagnostics.
  - errors:
    - Before any truncation or reviewer launch, reject an output path that identifies any protected input, including resolved symlinks and existing hard links. Preserve those input files and any existing log on rejection.
      - Every review protects its configured canned prompt and its explicitly supplied target, if present.
      - Implementation review also protects the current active brief at the configured current directory's `CHANGE.md`, when that file exists, whether or not `--target` is supplied; current and explicit target are both protected when distinct.
      - Brief review protects its required target and canned prompt. Do not discover additional source briefs or try to predict every file the reviewer might explore; the queued source brief is protected only when it is the explicit target.
    - Open/create failure prevents reviewer launch.
    - A mid-run log-write failure is reported and stops further log writes, but continues draining/streaming reviewer output and waits for the reviewer to finish; do not terminate it because logging failed. Retain the successfully written partial log.
    - Return the exact child exit code on reviewer failure, including when logging also fails. If the reviewer succeeds but logging fails, return an ordinary CLI nonzero wrapper error; log failure never produces success.
  - compatibility: saved output does not imply readiness or a clean gate.
  - side effects: create missing parent directories and overwrite the selected log; callers choose distinct filenames to retain iterations.

### configuration

- Root `agent-flow.config` reviewer settings
  - `[quality_gate].review_agent: "codex" | "claude" default "codex"`.
  - Selection precedence: explicit `--agent`, configured default, then compatibility Codex default; per-call overrides do not rewrite config.
  - `[quality_gate.providers.codex].model: string?`; fall back to existing `quality_gate.review_agent_model` and its package default.
  - `[quality_gate.providers.codex].reasoning_effort: string?`; fall back to existing `quality_gate.review_agent_reasoning_effort` and its package default.
  - `[quality_gate.providers.claude].model: string`, required when selected; do not reuse a Codex model identifier.
  - `[quality_gate.providers.claude].reasoning_effort: "low" | "medium" | "high" | "xhigh" | "max"?`; pass `--effort` when configured, otherwise use the provider default.
- Retain existing Codex executable/arguments/enabled settings; use existing Claude executable/arguments/enabled settings for reviews, preserving disabled-by-default compatibility.
  - `[adapters.claude]` executable, arguments, and enabled settings become durable, validated, config-help-documented settings preserved through normalization and repeated sync; `enabled` defaults to `false`.
- Preserve and validate new provider settings through config normalization and sync, and expose them through config help; provider-specific review settings do not change owner launches.
- Keep `brief_review.prompt_path` and `review.diff.prompt_path` as both providers' canned-prompt authorities.
- Reviewer launch contract
  - Launch a separate non-interactive process from the discovered project root using an argument array; paths and arguments containing spaces stay literal.
  - Codex retains existing `exec --ephemeral --sandbox read-only --model <model>` and configured reasoning effort, with prompt text on stdin and the `-` marker.
  - Claude uses `--print --permission-mode plan --output-format stream-json --verbose --model <model>`, optional configured effort, and the prompt as a literal positional argument; no Codex `-` marker.
  - Use native read-only controls and the canned prompt's prohibition on edits, implementation, clean-gate recording, and spawning agents. Do not add permission-bypass flags.
  - Both reviewers independently read project instructions, canonical docs, source, tests, and relevant workspace state, and run permitted inspection/validation commands required by the canned prompt.
  - Retain normal provider instruction discovery; no safe mode, custom tool allowlist, capability matrix/help parser, document snapshots, diff injection, or wrapper-side review validation gates.
  - Missing/disabled executables and provider startup/model/flag failures are explicit errors. No automatic fallback, retry, new timeout setting, or weaker alternative review.
  - Reject configured extra arguments that conflict with wrapper-owned invocation options, including model and read-only mode, with a clear error before reviewer launch or output truncation; implement ordinary argument handling rather than a new policy engine.
    - This intentionally changes review compatibility for existing configurations containing protected extra arguments, even identical values. Explain the rejected argument and direct users to dedicated reviewer model/effort settings or removal of the protected argument; do not silently migrate configuration or change owner-launch behavior.
    - Codex protected flags: `--model`/`-m`, `--sandbox`/`-s`, `--cd`/`-C`, `--ephemeral`, `--json`, `--output-schema`, and `--output-last-message`/`-o`; reject `--config`/`-c` assignments overriding `model`, `model_reasoning_effort`, `sandbox_mode`, `sandbox_permissions`, or `approval_policy`.
    - Codex permission-bypass flags: `--dangerously-bypass-approvals-and-sandbox` and its `--yolo`/`-y` aliases, `--dangerously-bypass-hook-trust`, `--approve-for-me`, and legacy `--full-auto`.
    - Claude protected flags: `--print`/`-p`, `--permission-mode`, `--output-format`, `--input-format`, `--verbose`, `--model`, and `--effort`; permission-bypass flags: `--dangerously-skip-permissions` and `--allow-dangerously-skip-permissions`.
    - Recognize separate-value, `--flag=value`, and equivalent short-option forms for these flags; reject even an identical protected option rather than relying on provider option ordering. Keep the list local to each provider adapter; no capability discovery or policy framework.

### external_integrations

- Installed Codex and Claude CLIs
  - Boundary: the existing dedicated agent-process adapter launches the selected installed executable with literal argv, project-root working directory, and the configured canned prompt; provider-specific invocation is defined under configuration above.
  - Request: one separate non-interactive review process per call; no pagination or hosted-provider API contract is owned by agent-flow.
  - Response: emitted stdout/stderr, reviewer/session identifier, review findings, and process exit status; retain each CLI's native output format in the saved log.
  - Failures: missing/disabled executable, bad arguments or unavailable model, startup/authentication/transport failure reported by the CLI, and nonzero process exit. Surface diagnostics and preserve partial output; do not invent readiness.
  - Retries/timeouts: no automatic wrapper retry, fallback, or new deadline; inherit each CLI's existing execution/transport behavior and wait for process completion. Hosted authentication and transport remain CLI-owned.
  - Fakes: thin executable/process fakes capture argv, prompt, and cwd and emit a session ID, review text/events, diagnostics, and selected exit codes; no live provider account is needed for workflow tests.

### observability

- Launch diagnostics identify gate, selected provider, model, and optional output path.
- Saved logs retain complete emitted output, including reviewer/session ID and partial failures; the owner reads findings and records a clean gate only after `ready`, then verifies freshness.
- Execution approval or startup errors remain visible; eliminating redirection does not promise to eliminate every environment approval prompt.

### packaging

- Expose the new commands/options in package and regenerated embedded CLI installations; no additional script or provider SDK dependency.
- Update durable package owner prompt templates to point to provider-aware wrapper commands and output options; regenerate project prompts through sync during implementation.
- Preserve existing gate calls, prompt authority, legacy Codex reviewer model/effort settings, non-conflicting extra arguments, and owner launch behavior; review rejection of protected extra arguments is the explicit compatibility exception.
- Preserve the owner prompts' existing independent read-only reviewer, configured canned prompt/model/effort, wait-and-iterate loop, no-self-review, separate clean-gate recording, and block-on-unavailability instructions required by [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md).
- Document the installed-provider boundary compactly under `external_integrations`; this classification does not introduce an integration framework or change provider-owned hosted authentication/transport.

### tests

- Review invocation
  - Behavior: both gates and entrypoint forms select default/overridden provider, configured model/effort, canned prompt, project-root working directory, and target context.
  - Boundary: installed CLI subprocesses in disposable projects with thin fake provider executables capturing argv/prompt and emitting selectable review output/exits.
  - Negative cases: invalid/missing brief target, unavailable prompt, missing/disabled provider, missing Claude model, and provider failures; no fallback or automatic gate recording. Conflicting configured extra arguments fail clearly before launch and preserve an existing output log.
  - Assert provider-native read-only invocation while both providers receive workspace access and the canned prompt without prepared evidence or tool restrictions.
- Output lifecycle
  - Behavior: full stdout/stderr and session ID capture, streaming, paths with spaces, parent creation, overwrite, resolved-path diagnostics, exact child exit code, and partial failed logs.
  - Boundary: fake provider output/exits; a thin output-writer seam for deterministic write failures when filesystem permissions are unreliable.
  - Negative cases: open failure prevents launch; mid-run log-write failure preserves written bytes while the reviewer finishes and output continues streaming; successful reviewer plus log failure returns a wrapper error, while reviewer exit 7 plus log failure still returns 7; invalid prelaunch inputs preserve an existing log.
  - Cover each provider's protected and permission-bypass flags, aliases, and equivalent value forms; rejection happens before reviewer launch or log truncation.
  - Collision scenarios: output equal to, symlinked to, or hard-linked to a protected explicit target, current active brief, or canned prompt is rejected before launch/truncation; input bytes remain unchanged. Cover implementation reviews with no target, with only a target, and with distinct current and explicit targets, including a configured nondefault current directory.
  - Invoke from a nested project directory to verify relative logs belong to the caller directory while the reviewer runs from project root.
- Compatibility and durability
  - Behavior: legacy Codex calls/model/effort and non-conflicting extra arguments, custom prompts/executables, both commands from embedded installations after sync, and stable new provider settings and Claude executable/arguments/enabled settings through validation and repeated sync; omitted Claude enabled settings remain false. Existing protected extra arguments receive the same explicit rejection as newly configured ones, without changing owner launches.
  - Assert rendered owner prompts reference the new review commands and provider/output options, and config help exposes every new reviewer and Claude adapter setting.
  - Assert rendered owner prompts retain the canonical independent read-only reviewer, configured prompt/model/effort, wait-and-iterate, no-self-review, separate clean-gate recording, and block-on-unavailability mechanics.
  - Boundary: disposable installed projects and fake providers; no paid sessions required.
  - Verification: focused subprocess workflow tests plus applicable repository checks through `uv run --active`; edited Python receives required Ruff check/fix and formatting.

## Context

The existing gate wrapper already reads its prompt and sends it to Codex without shell redirection. The reviewer plan is Codex-specific, and the subprocess result currently exposes only the return code. Claude has default configuration and a placeholder adapter. These are the existing seams for the small extension.

The sampled session used separate Codex processes with local folder access and canned prompts, then inspected redirected logs. The repository's prompt philosophy likewise delegates judgment and exploration to an independent reviewer and prefers mechanical CLI invocation over repeated shell construction. Tests exercise installed workflow behavior through disposable projects and fake outside-world processes.

Configured `<project-root>/ARCHITECTURE.md` and `<project-root>/docs/behaviors.md` are absent in this checkout; available canonical guidance includes `docs/testing.md`, [docs/prompt-workflow-philosophy.md](https://github.com/kardaj/agent-flow/blob/fafc55262c6a7091d09782f6d766d893346d2c9f/docs/prompt-workflow-philosophy.md), and `docs/contact-surfaces.md`.

## Edge Cases

Distinct output filenames retain review history; reusing one filename intentionally retains only the latest invocation. A readable partial log is still useful when the provider fails.

## Behavioral Test Scenarios

- A brief review selects Codex and an output path containing spaces; the reviewer receives the local project and configured prompt, and its full output is saved without caller redirection.
- An implementation review defaults to configured Claude; an explicit Codex override affects only one call. Both independently inspect the local workspace using native review controls.
- A child exiting with code 7 leaves its partial transcript and makes the wrapper exit 7; output-write failure also cannot produce success.
- Legacy gate calls continue working with Codex and streamed output; repeated sync preserves the new provider settings.

## Non-Goals

- Implement the change being reviewed, alter readiness criteria, or mark gates clean automatically.
- Add wrapper-owned evidence gathering, validation handoffs, document snapshots, provider capability discovery, custom tool restrictions, or approval policy engines.
- Add Claude owner launches/install assets, report registries, automatic workbook entries, log retention, fallback/retry policy, or unrelated test-command redirection wrappers.

## Open Questions

None. The user approved the thin local-folder-plus-prompt wrapper, complete output capture and configured/per-call provider selection, compact external-integration documentation, rejecting output paths that overwrite review inputs, durable Claude adapter settings with disabled-by-default compatibility, rejecting protected and permission-bypass extra arguments including equivalent forms, and letting reviews finish after log failure with nonzero reviewer exit codes taking precedence.

## Accepted Assumptions / Risks

- The user's latest instruction supersedes the earlier Claude-specific inspection restrictions and snapshot/prevalidation recommendations: provide local folder access and the canned prompt, then let either reviewer do its job.
- Native provider modes and emitted formats differ; the adapter translates invocation without creating a separate review workflow.
- Full emitted logs can be verbose; preserving them matches the sampled session.
- Environment startup/approval requirements remain independent of shell redirection.

## High-Level Implementation Notes

Share one thin review runner between the existing gate command and convenience commands. Keep provider invocation and output capture at the small agent-process adapter boundary, and update package owner prompt templates to match the commands.

## Acceptance Criteria

- The two review commands and existing gate command accept configured/default provider selection, per-call override, and optional output without caller-side redirection.
- Both providers receive the project folder and authoritative canned prompt and independently perform the review; no Claude-specific handoff machinery is introduced.
- Complete logs, partial failures, parent creation, overwrite, path diagnostics, and exact child failure codes follow the stated output contract.
- Legacy Codex calls/model/effort and non-conflicting extra arguments remain usable; protected extra arguments are intentionally rejected for reviews. New settings survive sync, owner launches retain their existing behavior, and clean-gate recording remains owner-controlled.
- Focused installed-CLI tests and relevant quality checks pass; generated prompts match the commands.

## Review Checklist

- Confirm the wrapper preserves the sampled local-folder-plus-prompt workflow for either provider.
- Confirm complete output capture and failure behavior work without shell redirection.
- Confirm provider defaults/overrides and config durability preserve compatibility.
- Confirm reviewers remain independent and the owner retains finding resolution and clean-gate responsibility.
