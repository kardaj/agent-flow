# Library documentation

Run either command from a configured library checkout. Both accept an optional request to focus the work. When starting both collections, run features first so the integration writer can consult the maintainer reference. Either command works alone.

```sh
agent-flow document features
agent-flow document integration-guidelines --consumer ../worker --consumer ../api "Cover queued jobs and retries"
```

| Command | Entry point | Audience |
| --- | --- | --- |
| `document features` | `docs/features/README.md` | Contributors tracing a contract through design decisions, implementation and tests |
| `document integration-guidelines` | `docs/integration-guidelines/README.md` | Agents using the installed dependency in another application |

Each index links to focused pages and explains maintenance. A single integration can span several features. The root README routes readers and AGENTS.md directs contributors to consult, verify and update the affected guidance with each change.

## Discover consumer tasks

Integration discovery searches the checkout for applications, dependency declarations and calls. In a managed workspace, enter the library clone and select its configuration with `--mode stealth` or `--mode embedded` before `document`. Discovery also checks the other recorded member clones read-only, including references. A sibling counts as a consumer only when usage is evidenced. Outside a workspace the default search stays inside the library repository.

Pass `--consumer PATH` once per local checkout to replace automatic sibling discovery with an explicit selection. Use representative consumers that exercise different public interfaces. The discovery agent records search limits and distinguishes observed usage from scenarios derived from library examples and tests. The command reports when all scenarios come from the library.

Consumer usage determines which tasks to explain. The current public interface and tests establish support. For example, an application changing a private batching constant suggests a need to explain request splitting. Publishing that override as a supported configuration option would mislead callers.

## Verify and maintain

The workflow checks an existing index before editing. A clean review ends without a writer. After writing, local link validation checks navigation and each collection needs at least one topic page. An independent consumer receives only scenario questions and the integration Markdown in a fresh temporary working directory. It must answer every question and report gaps. A separate reviewer checks the answers and documentation against the implementation and tests. Feature reviews go directly to this source check.

The accuracy reviewer checks each consumer finding. It can classify a request for an unavailable capability or guarantee as a documented limitation only when it cites the guide and the source and explains how the guide covers the supported options. Uncertainty and missing instructions stay open. The record retains the reader's original findings and each decision.

After the first consumer and accuracy reviews of a new or revised integration draft, a separate editor resolves the remaining findings while consolidating repeated examples and replacing long fixtures with short checks. Each check identifies an input or failure, where to observe the outcome and what to expect. The editor preserves unique instructions and constraints. Page length is recorded for comparison without a target size.

The final guides must pass link validation, a fresh consumer review using the original questions and another accuracy review. The draft and final phases each allow up to three repairs. A repair receives fresh review without restarting consolidation. Feature references and unchanged guides that pass their initial review skip consolidation.

Inspect the printed JSON record for discovery evidence, page lengths by round, findings and unresolved issues. Embedded runs use `changes/current/library-reviews/`. Stealth runs use `library-reviews/` beside the local checkout binding. Run the command again to reassess the current files. Review generated examples before use. The reviews do not exercise live services.
