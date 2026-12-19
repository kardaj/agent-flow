# Testing

Tests run the real agent-flow against a controlled stand-in for everything it does not own, act through the CLI the way users and agents do, and check what they observe and what the outside world recorded. Design rules for adapters and seams live in `AGENTS.md` under "Testable Boundaries"; this document is the review checklist for test scenarios.

## Model

- **World**: state agent-flow does not own. That means Git repositories, the stealth work repository, provider CLIs (`codex`, `claude`), GitHub through `gh`, `uv`, the process environment, and the clock.
- **Checkout**: one source checkout and its machine-local state, such as embedded `changes/current/`, stealth bindings, and gate records. Several checkouts may share one world and disagree with it.
- **Driver**: how a scenario acts. Prefer the installed CLI through subprocess calls from a throwaway project. In-process `CliRunner` is acceptable for argument parsing, output, error paths, and launches through an injected fake adapter, including the prompt the fake receives. Use the real Click command with an injected clock for timed watch scenarios, including the same checks settlement window during provider-only direct-push recovery in `agent finish` or an injected file opener for deterministic activity I/O failures. Keep installed CLI coverage for ordinary outcomes.
- **Probe**: how a scenario observes. World probes read what the world accepted, such as work-repository files, provider invocations, and Git state. Checkout probes read what the checkout shows, such as status JSON, local records, and exit codes.

## Fakes

- Fake at the lowest practical boundary so production code above it still runs. Provider stub executables on `PATH` and real `git` in throwaway repositories are the defaults; adapter-level fakes such as `FakeAgentCli` skip invocation building and output handling, so keep subprocess coverage for those paths.
- Keep shared fakes in `tests/fakes.py` with per-instance state. Inject them through production seams: keyword parameters such as `launch operations with an injected adapter`, or `CliAdapters` passed as the root Click context object (`CliRunner().invoke(cli, args, obj=CliAdapters(agent_cli=fake))`).
- Reserve a fake `GitAdapter` for conditions real Git cannot cheaply produce, such as a missing executable, malformed output, or timeouts. Where the code under test constructs `SubprocessGitAdapter` directly, add a seam before writing such a test.
- Provider runs are one-shot processes, so provider stubs replay provider output (review text, structured events) and faults (non-zero exits, malformed or oversized output) selected by the scenario. Keep workflow decisions out of stubs; fakes with state, such as a work repository shared by several checkouts, derive their responses from that state.
- Use `monkeypatch` only for the process environment at its real boundary: environment variables, the working directory, `PATH`, or `sys.modules` to simulate a missing package. Do not replace agent-flow's own functions, classes, or module attributes; add a seam instead.

## Prompt tests

Test which instructions reach each recipient. For composition, substitute unique markers for selected resources in a test renderer and count the markers in the output. This catches nested, skipped and repeated includes even when Jinja caches a template. Check order when it affects the contract. Exercise the real packaged bodies separately with strict undefined handling in tests, including optional and disabled branches.

Specify the selected paths, roles, scopes and configuration values independently of the renderer. Use distinct inputs to trace their bindings and check for leakage across recipients. For delivery, compare the complete captured payload with the installed command's output for equivalent inputs, accounting explicitly for transport framing and launch-specific fields. Agreement between the two paths alone cannot establish that either selected the right inputs.

An editorial rewrite should leave deterministic tests green. Reviewers assess whether the advice is sound. A test can prove that a reviewer received guidance, but cannot establish whether a model will follow it.

## Review Checklist

Apply each item to every new or edited test scenario.

- What user-visible regression would escape the existing suite without this scenario? For a parameterized case, identify the behavior or input rule each row protects. Exercise shared rules directly and keep command-level cases for outcomes that depend on the command.
- The test name states the behavior, not the function under test.
- The test body shows only what differs from shared setup. Setup that edits workflow files by string surgery lives in a named helper that states the domain fact it creates; an inline edit is acceptable only when it is the malformed or corrupt input under test.
- Use real commands or the `Project` API to create normal current state. Seed explicit historical, partial, stale or corrupt records when their stored representation is the input under test. In focused adapter tests, supply the inputs that the external interface can actually return.
- External conditions are named in setup, such as a missing provider, a failed exit, or an unavailable package, rather than implied by hard-coded values.
- Assertions cover user-visible outcomes: created and preserved files, rendered prompt text, status JSON, gate state, exit codes, and project-local metadata. For sync, init, and migration, assert the project filesystem contract.
- When a scenario changes the world, check the world and the checkout with separate assertions.
- Expected values are written out or derived independently; they are not computed with the production helper under test.
- For prompt tests, check block selection, multiplicity and meaningful order, independently expected inputs, their bindings and full delivery where applicable. Flag quoted instructions used to infer inclusion and explain which behavior the test should protect. Keep exact checks for executable syntax, paths, identifiers and required protocol tokens. Compare structured data by value. Check fake routing for the same dependence on editorial wording.
- Idempotency claims compare byte content or hashes of managed outputs across repeated commands.
- Material negative cases are covered when they guard plausible regressions, such as stale metadata, corrupt artifacts, missing config, an unchanged version with changed source, or a repeated command dirtying generated files.
- Template changes are verified through the installed CLI serving `agent-flow agent prompt <mode>` from disposable projects in both modes. Prompts and brief templates always use package resources.
- A check that cannot run in the current environment fails or skips with a stated reason; it never passes silently.
- The workbook, or the objective artifact for ad hoc work, records the result of each `AGENTS.md` "Local Verification" step for the reviewed change. A missing or failing step is a blocking test gap.

## Evidence

| Evidence | Covers | Status |
|---|---|---|
| Scenario suite | Every workflow scenario, every change | Exists (`tests/`) |
| Provider CLI check | The real `codex` and `claude` still list the flags agent-flow passes for owner launches, reviews, structured output and commit subjects; Codex also exposes the queue wake-up options (`tests/test_provider_cli_contract.py`) | Weekly in CI; locally with `AGENT_FLOW_PROVIDER_CONTRACT=codex,claude` |
| Release artifact check | The sdist builds a wheel that, installed outside the source tree, serves the packaged manifest and prompts; dependency metadata is not resolved (`tests/test_release_artifact.py`) | Every change; skips with a stated reason when `uv` or its offline cache is unavailable |
| Real submodule check | A real local submodule's gitlink and checkout drive gate freshness, and ignored files do not (`tests/test_gate_submodules.py`) | Every change |
| gh adapter contract | `GhGitHubAdapter` requests every pull-request state across all pages of the routed repository (`tests/test_github_adapter.py`) | Every change; no network or credentials |
