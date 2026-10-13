<!-- agent-flow:start -->
## Agent Workflow

This section is managed by `agent-flow sync`; do not edit it directly. Add project-specific instructions outside the `agent-flow` markers.

- Before making implementation changes, checking PR state, addressing PR comments, or running PR checks, run `.agent-flow/cli.sh agent prompt implement` and follow its output.
- Before drafting or editing a Change Brief (`changes/briefs/*.md` or `changes/current/CHANGE.md`), run `.agent-flow/cli.sh agent prompt clarify` and follow its output.
<!-- agent-flow:end -->

## agent-flow Project Maintenance

- When changing CLI commands, keep `agent_flow/assets/templates` prompts in sync.
- `agent-flow sync` run from this source checkout also refreshes the global `uv tool` install when all three hold: the package is imported from source files under the checkout (not from the embedded zipapp), the embedded artifact bytes changed during that sync, and an `agent-flow` executable outside the checkout is on `PATH`. It runs `uv tool install --force --reinstall <checkout>`; a missing `uv` or a failed install prints a `Warning: could not refresh global agent-flow tool` line and never changes sync's exit status.

## Local Verification

- After every change, run the same steps as `.github/workflows/ci.yml`, in this order, and stop on the first failure:

  ```sh
  uv sync --python 3.12
  uv run --active ruff format --check agent_flow tests
  uv run --active ruff check agent_flow tests
  uv run --active mypy agent_flow
  uv run --active pytest tests
  ```

- Exception: run `uv sync --python 3.12` only when the change touches dependency metadata (`pyproject.toml`, including the Python floor).
- Keep this list identical to the per-change steps in `ci.yml`; change both together. The weekly provider CLI check in `ci.yml` is not a per-change step.

## Design Philosophy

- The workflow supports embedded configuration at the repository root and stealth configuration in a personal work repository, selected by Git remote. Embedded files remain derivable from the committed `agent-flow.config`. Stealth must leave no workflow files or setup changes in the source checkout; configuration and briefs belong in the external work repository, while checkout bindings and verification state remain machine-local.

## Design Guidelines

- Embedded current-work artifacts and state belong under `changes/current/`; committed project configuration lives in `agent-flow.config`; keep `.agent-flow/` focused on regenerable installation assets and templates. Use resolved workflow paths in shared code so stealth can store durable execution artifacts externally and local verification records separately. See `docs/storage-modes.md`.

## Testable Boundaries

- Treat anything the application does not fully control as the outside world, including Git, network calls, clocks, filesystems outside the workflow contract, package indexes, subprocesses, and hosted services.
- CLI behavior must be tested against mock throwaway projects created in temporary test directories and deleted with the test session; perform CLI interactions through subprocess calls from those project directories so installed assets, rendered prompts, wrappers, and project-local state are exercised as users and agents will use them. In-process `CliRunner` tests are the exception for argument parsing, output, error paths, and launches through an injected fake adapter; see `docs/testing.md`.
- Put each outside-world concern behind a small, dedicated interface that describes the behavior the application needs instead of leaking transport, subprocess, SDK, or CLI details through workflow code.
- Production code should use concrete adapters for those interfaces; tests should use the thinnest useful stateful fake that replaces side effects with in-memory behavior.
- Share as much safe logic as possible between real adapters and fakes; keep the split at the actual side-effect boundary so tests exercise the same parsing, decisions, validation, and state transitions as production code whenever practical.
- Fakes should model the external conditions the workflow cares about, such as existing and missing branches, command failures, unavailable tools, stale records, bad responses, partial failures, and timeout-like outcomes.
- When a production failure reveals a new outside-world condition, encode that condition in the fake, write a focused failing test for the workflow behavior, then fix the implementation.
- Keep fake behavior compact and executable; prefer extending the fake to document learned external behavior over scattering ad hoc monkeypatches through tests.
