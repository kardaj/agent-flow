<!-- agent-flow:start -->
## Agent Workflow

This section is managed by `agent-flow sync`; do not edit it directly. Add project-specific instructions outside the `agent-flow` markers.

- Before making implementation changes, checking PR state, addressing PR comments, or running PR checks, run `.agent-flow/cli.sh agent prompt implement` and follow its output.
- For requests to change quality gates, prompts, or project knowledge, treat it as configuration work: update durable hooks in `agent-flow.config` after inspecting `.agent-flow/cli.sh agent config help`, validate with `.agent-flow/cli.sh agent validate config --intended <path>`, then run `.agent-flow/cli.sh sync`; durable prompt behavior lives in package templates and `.agent-flow/templates` overrides; inspect prompts with `.agent-flow/cli.sh agent prompt <mode>`.
<!-- agent-flow:end -->

## agent-flow Project Maintenance

- When changing CLI commands, keep `agent_flow/assets/templates` prompts in sync.
- `agent-flow sync` run from this source checkout also refreshes the global `uv tool` install when all three hold: the package is imported from source files under the checkout (not from the embedded zipapp), the embedded artifact bytes changed during that sync, and an `agent-flow` executable outside the checkout is on `PATH`. It runs `uv tool install --force --reinstall <checkout>`; a missing `uv` or a failed install prints a `Warning: could not refresh global agent-flow tool` line and never changes sync's exit status.

## Design Philosophy

- The workflow should support repositories where the generated workflow install and active change state are not committed. Treat workflow files and current change files as derivable from committed configuration whenever practical; keep `agent-flow.config` at the repo root as the durable contract so a user can commit only that file and later run `agent-flow sync` to restore a working local workflow.

## Design Guidelines

- Current-work-related artifacts and state belong under `changes/current/`; committed project configuration lives in `agent-flow.config`; keep `.agent-flow/` focused on regenerable embedded installation assets and templates.

## Testable Boundaries

- Treat anything the application does not fully control as the outside world, including Git, network calls, clocks, filesystems outside the workflow contract, package indexes, subprocesses, and hosted services.
- CLI behavior must be tested against mock throwaway projects created in temporary test directories and deleted with the test session; perform CLI interactions through subprocess calls from those project directories so installed assets, rendered prompts, wrappers, and project-local state are exercised as users and agents will use them.
- Put each outside-world concern behind a small, dedicated interface that describes the behavior the application needs instead of leaking transport, subprocess, SDK, or CLI details through workflow code.
- Production code should use concrete adapters for those interfaces; tests should use the thinnest useful stateful fake that replaces side effects with in-memory behavior.
- Share as much safe logic as possible between real adapters and fakes; keep the split at the actual side-effect boundary so tests exercise the same parsing, decisions, validation, and state transitions as production code whenever practical.
- Fakes should model the external conditions the workflow cares about, such as existing and missing branches, command failures, unavailable tools, stale records, bad responses, partial failures, and timeout-like outcomes.
- When a production failure reveals a new outside-world condition, encode that condition in the fake, write a focused failing test for the workflow behavior, then fix the implementation.
- Keep fake behavior compact and executable; prefer extending the fake to document learned external behavior over scattering ad hoc monkeypatches through tests.
