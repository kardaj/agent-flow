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

## Choosing the smallest faithful scenario

Start with the failure a user would observe. Exercise a shared input rule directly with its distinct good and bad inputs. Keep installed command cases for discovery, error reporting, persistence, recovery, transport and interactions between them. For example, a malformed target type is invalid in either store. A full checkout per store for each invalid type repeats work. In contrast, the meaning of `@head` depends on storage. Exercise that interaction explicitly.

Use the shared project and review builders in `tests/support_*.py` and `tests/fakes.py`. A `LocalProject` has a real local Git checkout. The installed workspace scenarios in `tests/test_workspaces.py` import their shared helpers from `tests/support_workspaces.py`. Use that support module for local bare remotes, private clones, transport failures and `workspace_with_guides` for embedded or mixed workspaces. Copy immutable seeds into the test directory before giving any process write access. Reserve the scripted `WorkflowWorkspace` for scenarios that need control of synthetic histories, refs, invalid responses or checkout state. Keep shared setup independent of test modules.

For a journey across commands, let the next command read the previous action's effects. For example, attach the hosted repository to its bare remote, publish, and inspect the resulting PR before simulating feedback. Never invent a successful push or recreate the PR after publication to make the next assertion pass. Identify PRs by repository and number. Model a check retry by identifying the attempt it replaces. Equal display names alone tell us nothing about whether two checks are independent.

Keep the fake's own contract tests separate from workflow tests. Use independently known outcomes, disposable Git repositories and sanitized observations to check the production adapter against the stand-in. When an observed discrepancy exposes a missing condition, reproduce it at that boundary first. Use explicit readiness signals for concurrency. Verify cancellation, child cleanup, queued work and retry separately from any elapsed-time requirement. Keep a bounded watchdog for hung tests.

## Checking cost and sensitivity locally

For a performance change, run `uv run --active pytest tests --durations=0 -vv` before and after on the same host with the same worker count, coverage and cache policy. Record commands, revisions, host load, skipped and failed cases, setup and call costs, and the last work assigned to each worker. Compare individual successful runs and medians. If timings conflict or host load varies enough to obscure the result, report the comparison as inconclusive. Investigate the variation and repeat the same workload under similar conditions before claiming a speedup. To investigate scheduling, vary only `--dist` between `loadscope`, `load` and `worksteal`. Check isolation serially and concurrently before changing defaults. Count expensive operations alongside test cases. Keep an account of which checks protect each removed scenario.

For a focused mutation check, copy `agent_flow/` and `tests/` into a fresh temporary directory outside the checkout. Exclude bytecode caches. Run the selected test there with that directory first on `PYTHONPATH` for both pytest and installed CLI children. Use the project's active environment and `uv run --active pytest -n 0 --no-cov --tb=short <node-id>` for this focused experiment. Confirm a passing control and verify imports resolve to the copy. Change one decision in that copy, rerun and inspect the failing assertion. A collection, setup or import error gives no evidence of detection. Discard the copy after each experiment. Run normal verification on unchanged sources.

For example, omit the initial approval invalidation during a failed workspace receipt reset, admit an unrelated component's guidance, write old bytes during atomic replacement, or ignore both a provider's nonzero exit status and the corresponding provider error while preserving log error handling. Expect the stale approval, incorrect scope, wrong persisted bytes or failed launch handling to be detected respectively. Keep the results in the implementation workbook. Routine CI needs no mutation or live provider runs.

## Prompt tests

Test which instructions reach each recipient. For composition, substitute unique markers for selected resources in a test renderer and count the markers in the output. This catches nested, skipped and repeated includes even when Jinja caches a template. Check order when it affects the contract. Exercise the real packaged bodies separately with strict undefined handling in tests, including optional and disabled branches.

Specify the selected paths, roles, scopes and configuration values independently of the renderer. Use distinct inputs to trace their bindings and check for leakage across recipients. For delivery, compare the complete captured payload with the installed command's output for equivalent inputs, accounting explicitly for transport framing and launch-specific fields. Agreement between the two paths alone cannot establish that either selected the right inputs.

An editorial rewrite should leave deterministic tests green. Reviewers assess whether the advice is sound. A test can prove that a reviewer received guidance, but cannot establish whether a model will follow it.

Managed implementation review scenarios should capture each independent provider prompt and selection. Check cumulative scope against real local histories and use controlled overlap and failures to verify consolidation, gate invalidation and recovery.

## Review Checklist

Apply each item to every new or edited test scenario.

- What user-visible regression would escape the existing suite without this scenario? For a parameterized case, identify the behavior or input rule each row protects. Exercise shared rules directly and keep command-level cases for outcomes that depend on the command.
- Flag repeated costly setup when a cheaper test would detect the same defect. Name the surviving check and the distinct interaction, if any, that still needs a command. Keep cases independently diagnosable.
- Can a fake hide a failure by sharing writable state across tests, treating distinct resources as identical or reconstructing a successful result between commands? Check its fidelity and the independent external and checkout probes. Use shared controls for recurring faults and synchronization.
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
