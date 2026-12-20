## agent-flow Project Maintenance

For context on workflow design, see the [product philosophy](docs/philosophy.md) and [Engineering Principles](docs/engineering-principles.md).

- When changing CLI commands, keep `agent_flow/assets/templates` prompts in sync.
- Use the default system temporary location for review runs (`/private/tmp` on macOS). For a preview that should survive temporary-file cleanup, explicitly select a fresh directory under the Git-ignored `experiments/reviews/`.

## Local Verification

- For changes limited to Change Briefs under `changes/briefs/`, skip the local CI sequence. Follow the clarification workflow for brief validation, independent review and gate recording.
- After every other change, run the same steps as `.github/workflows/ci.yml`, in this order, and stop on the first failure:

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

- The workflow supports embedded configuration at the repository root and stealth configuration in an external work home selected by Git remote. The personal home is the default fallback. Configured organization or repository routes can select a shared home for matching projects. See [storage modes](docs/storage-modes.md) for routing details. Embedded files remain derivable from the committed `agent-flow.config`. Stealth must leave no workflow files or setup changes in the source checkout. Portable project and branch configuration and briefs belong in the external work repository. Checkout, local and execution overlays stay machine-local alongside checkout bindings and verification state.

## Design Guidelines

- Embedded current-work artifacts and state belong under `changes/current/`; committed project configuration lives in `agent-flow.config`; embedded mode commits only `agent-flow.config` and `changes/`. Use resolved workflow paths in shared code so stealth can store durable execution artifacts externally and local verification records separately. See `docs/storage-modes.md`.

## Testable Boundaries

- Treat anything the application does not fully control as the outside world, including Git, network calls, clocks, filesystems outside the workflow contract, package indexes, subprocesses, and hosted services.
- CLI behavior must be tested against mock throwaway projects created in temporary test directories and deleted with the test session; perform CLI interactions through subprocess calls from those project directories using the installed `agent-flow` entry point so rendered prompts and project-local state are exercised as users and agents will use them. In-process `CliRunner` tests are the exception for argument parsing, output, error paths, and launches through an injected fake adapter; see `docs/testing.md`. Deterministic watch and activity I/O failure scenarios may run the real Click command in process with an injected clock or file opener. Keep installed-entry-point coverage for ordinary outcomes.
- Put each outside-world concern behind a small, dedicated interface that describes the behavior the application needs instead of leaking transport, subprocess, SDK, or CLI details through workflow code.
- Production code should use concrete adapters for those interfaces; tests should use the thinnest useful stateful fake that replaces side effects with in-memory behavior.
- Share as much safe logic as possible between real adapters and fakes; keep the split at the actual side-effect boundary so tests exercise the same parsing, decisions, validation, and state transitions as production code whenever practical.
- Fakes should model the external conditions the workflow cares about, such as existing and missing branches, command failures, unavailable tools, stale records, bad responses, partial failures, and timeout-like outcomes.
- When a production failure reveals a new outside-world condition, encode that condition in the fake, write a focused failing test for the workflow behavior, then fix the implementation.
- Keep fake behavior compact and executable; prefer extending the fake to document learned external behavior over scattering ad hoc monkeypatches through tests.
