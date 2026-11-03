# Testing practices review

`agent-flow testing-review` assesses a repository's tests against a bundled standard and proposes documentation and a finite improvement backlog. It works before agent-flow initialization. Supported flavors are `python-lib` and `python-backend`; other flavors are not yet supported. Alignment review checks conformance with repository documentation; testing review evaluates practices against the bundled standard while reporting conflicts with existing guidance.

## Invocation

```sh
cd /path/to/repository
agent-flow testing-review --flavor python-lib
agent-flow agent testing-review --flavor python-lib
agent-flow agent prompt testing-review --flavor python-lib
```

An explicit `--flavor` selects the standard for that invocation without changing configuration. When omitted, an initialized repository's `[project].flavor` is used; an uninitialized repository must supply the flag. Root discovery follows the existing configured-project/Git-checkout rules, falling back to the working directory outside Git. Embedded and registered stealth configurations are read without initializing, synchronizing or repairing them. An explicit missing or malformed configuration is an error. Missing testing documents remain assessment inputs rather than preventing the review from starting.

Codex is the default reviewer, using the package-owned `TESTING_REVIEW` policy: `gpt-6.1-sol` with `high` reasoning effort. `AGENT_FLOW_CODEX_TESTING_REVIEW` replaces its complete selection using `model:effort[:tier]`, independently of the other review tasks. Unset restores the default; empty or malformed values fail before provider launch or transcript modification. Fields must be non-empty, with surrounding whitespace ignored. An omitted tier retains Codex's preference; explicit `fast` is passed through, and provider rejections propagate without fallback. No selection is persisted. The [central review policy](contact-surfaces.md) lists the three task controls, fixed alignment roles, effort values, and legacy cleanup. Routine human-facing Codex progress messages omit model/effort announcements; existing reviewer JSON metadata and unfiltered native transcripts retain their contracts. Configured executable/extra arguments and user provider-environment defaults still apply. Wrapper-owned model, effort, service tier, sandbox and output flags cannot be overridden through extra arguments. Explicit `--agent claude` uses the configured `review.claude` model/effort and native read-only controls; it requires a configured Claude model. Owner launches are unchanged.

## Assessment

Each flavor has one bundled standard in `agent_flow/assets/templates/standards/`, named after its id. Increment a standard's version when changing its rules.

- `python-lib` uses `python-lib-testing` version 2, with eleven checklist items. Version 2 adds the test-naming convention: `test_<component>[_should_<behavior>][_when_<condition>]` in snake_case, with optional `_should_` and `_when_` parts.
- `python-backend` uses `python-backend-testing` version 1, with fourteen checklist items. It adapts the library items to services, where scenarios build worlds through product events and act through HTTP, scripts and task entry points, and adds API contract validation, the authorization matrix and placement of coverage by responsibility. It ends with the bindings a repository's own testing guide records: framework conventions, harness and clients, the world-builder API, approved exceptions and legacy suites.

The reviewer inventories every test area, public entry points, shared harnesses, dependency seams, fakes, adapter verification and existing instructions, including unchanged tests. Each area accounts for every numbered item of the selected standard with evidence, a reason for non-applicability, or an explicit verification gap. Representative static inspection does not establish execution correctness; unsampled or unverified behavior must be disclosed. The reviewer does not run suites that write files, start services or use live dependencies.

Findings distinguish material gaps, guidance conflicts and optional suggestions. Each names concrete locations, affected checklist items, coverage to preserve, the smallest correction and how to verify its benefit. Existing behavioral contracts are not silently overridden. Style preferences alone do not create a refactoring obligation. Prior findings, when available, are reconciled to support bounded sequential improvements.

Documentation proposals name repository-relative Markdown paths, purposes and concrete changes. They reuse existing destinations, cross-link the generic checklist and repository-specific harness/boundary/verification guidance, and distinguish implemented helpers from proposed capabilities. A separate owner task can adopt those changes, configure `[test_review]`, and implement the findings. The review itself writes no documentation, configuration, workflow files or gates and never refactors tests.

## Results

The root command prints a concise report. `agent testing-review` and its `agent review testing` alias return one validated JSON object with `schema_version: 1`, `flavor`, `standard`, `status`, `summary`, `areas`, `findings`, `documentation`, `limitations` and wrapper-owned reviewer metadata, including `repair`. Outcomes are `needs work` when material gaps or conflicts remain, `incomplete` when there are no actionable findings but coverage is incomplete, and `satisfied` only with complete assessment coverage and no actionable findings. Optional suggestions alone do not prevent `satisfied`. No outcome claims that the suite passed or satisfies a quality gate.

Provider exploration is hidden by default; `--verbose` streams the native transcript to stderr. `-o/--output` saves the complete provider transcript to an explicitly selected path outside the source repository, including in embedded/uninitialized mode. Protected configured inputs and existing hard-linked files cannot be overwritten. Redirect stdout to save the final report. Nonzero provider exits are propagated, and invalid/missing results or transcript failures return nonzero without falling back to raw output. A report that breaks its contract gets one [repair run](contact-surfaces.md#installed-review-providers-external_integrations) before failing. Agent failures produce a versioned JSON `error` object. A valid assessment returns zero regardless of its verdict; automation should inspect `status`.
