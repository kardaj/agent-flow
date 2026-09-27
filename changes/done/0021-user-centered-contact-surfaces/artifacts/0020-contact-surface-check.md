# Uncommitted contact-surface rewrite check for 0020

This is a trial rewrite of `changes/done/0020-provider-aware-review-output/CHANGE.md`. The archived brief remains unchanged.

## Critical Contact Surfaces

### public_api

- A maintainer runs `agent review brief --target <brief>` or `agent review implementation`, optionally choosing `--agent codex|claude` and `-o/--output <log>`. They see the selected independent reviewer's complete output streamed live and, when requested, saved at the resolved path. The existing `agent gate review --gate <gate>` form still works. A missing provider, invalid target, or reviewer failure is reported; a saved log never marks a gate clean.
- A maintainer may choose a relative log path from their working directory. The command creates parent directories and overwrites that log while streaming output. If the path aliases a protected prompt or brief, it refuses to launch and preserves that file. If opening the log fails, no reviewer starts. If writing fails mid-review, the maintainer still sees the remaining output and a failure; the partial log remains. A reviewer failure returns its exact exit status, even when logging also fails.

### configuration

- A config author selects the default review provider and provider-specific model and effort. A one-call `--agent` choice overrides the default without changing the file. Existing Codex settings keep working, and Claude requires its own model when selected. A missing executable or conflicting review argument produces a clear error before the review starts or an existing log is truncated. Owner agent launches keep their existing settings.

### external_integrations

- A maintainer who uses an installed Codex or Claude CLI gets its native review output, session identifier, and failure diagnostics in the stream and optional saved log. Provider startup, authentication, or transport failures remain visible, including partial output. The command waits for that reviewer and does not silently switch providers, retry, or claim readiness.

### observability

- A maintainer can see which gate, provider, model, and output path a review uses, then read the full emitted log to diagnose a partial or failed run. The owner still records a clean gate only after a `ready` review and verifies freshness.

### packaging

- A project maintainer receives the same review commands, options, and prompt guidance through the packaged and embedded CLI after sync. No provider SDK or extra script is required. Existing supported calls remain usable; conflicting protected extra arguments now fail with guidance to use reviewer settings or remove the argument.

## High-Level Implementation Notes to retain

Share one runner between the review entrypoints. Invoke each reviewer from the project root with its canned prompt and native read-only controls: Codex uses `exec --ephemeral --sandbox read-only --model <model>` with the prompt on stdin and `-`; Claude uses `--print --permission-mode plan --output-format stream-json --verbose --model <model>`, optional `--effort`, and a literal positional prompt. Both independently inspect the workspace. Do not add wrapper evidence gathering, custom tool restrictions, fallback, retry, or a new deadline.

Keep provider-specific argument construction in the process adapter. Reject wrapper-owned flags before launch or log truncation, including separate-value, `--flag=value`, and equivalent short forms. Codex protects `--model`/`-m`, `--sandbox`/`-s`, `--cd`/`-C`, `--ephemeral`, `--json`, `--output-schema`, `--output-last-message`/`-o`, and `--config`/`-c` assignments for `model`, `model_reasoning_effort`, `sandbox_mode`, `sandbox_permissions`, and `approval_policy`; deny `--dangerously-bypass-approvals-and-sandbox`, `--yolo`/`-y`, `--dangerously-bypass-hook-trust`, `--approve-for-me`, and `--full-auto`. Claude protects `--print`/`-p`, `--permission-mode`, `--output-format`, `--input-format`, `--verbose`, `--model`, and `--effort`; deny `--dangerously-skip-permissions` and `--allow-dangerously-skip-permissions`. Existing non-conflicting arguments remain usable, and owner launches do not change.

Resolve relative output paths against the caller's directory while the reviewer process runs from the project root. Before opening a log, protect the configured canned prompt, any explicit target, and the current active brief for implementation reviews, including symlink and hard-link aliases. Create parent directories and overwrite the chosen log. On mid-run write failure, retain the written bytes, continue draining and streaming, and wait for reviewer completion; its exact nonzero exit code outranks the log failure. Test the process boundary with disposable projects and thin fake executables; test write failures with a narrow output-writer seam. The unchanged Behavioral Test Scenarios, Non-Goals, and Acceptance Criteria in the archived brief continue to apply.
