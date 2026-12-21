# Behavior documentation workflow

`agent-flow document behaviors [request]` runs Sol through Codex exec. The author consolidates current behavior in `<project>/docs/behaviors/README.md` and `<project>/docs/behaviors/`, retires superseded guides, links mixed documents to the new sections and repairs incoming references. Use the optional request to narrow scope or restrict edits. For an agent managing its own loop, `agent-flow agent behaviors [request]` prints the manual workflow.

## Current workflow

```mermaid
flowchart TD
    Plan[Sol maps the scope] --> Archive[Sol inventories existing guidance]
    Archive --> Draft[Sol drafts and migrates]
    Draft --> Validate[CLI validates the submission]
    Validate --> Investigate[Read-only Sol investigators derive cases from source]
    Investigate --> Reconcile[Sol compares cases with the draft and revises]
    Reconcile --> Check[CLI checks coverage, destinations and references]
    Check --> Facts[Independent Sol fact-checkers]
    Check --> Migration[Independent Sol migration auditor]
    Facts --> Audit{Both checks clear?}
    Migration --> Audit
    Audit -->|Findings| Fix
    Audit -->|Pass| Freeze[Freeze the draft]
    Audit -->|Repair limit| Stop
    Freeze --> Domain[Luna checks domain comprehension]
    Freeze --> Behavior[Luna checks behavioral reasoning]
    Domain --> Decision{Combined review}
    Behavior --> Decision
    Decision -->|Revise| Fix[Sol verifies findings and revises]
    Fix --> Check
    Decision -->|Blind confirmation required| Freeze
    Decision -->|Pass| Ready[Ready]
    Decision -->|Unresolved decision or review limit| Stop[Unfinished]
```

The diagram follows a successful submission through review. A failed validation requires correction before that handoff can proceed. A fresh run includes discovery even when a reference already exists. A revision within the same review chain skips discovery.

### Who owns each decision?

These are responsibilities. One Sol session can fill several roles, and several investigators can divide a large domain.

| Role | Question | Evidence or handoff today |
|---|---|---|
| Cartographer · Sol | What could affect a reader's prediction? | A source inventory and domain assignments for the author and investigators. |
| Domain investigator · Sol | What do the concepts mean and how do they interact? | A scenario, a variation and evidence from code or tests. |
| Lifecycle investigator · Sol | Who writes this state, when does it change and who reads it? | Persistence and background scenarios tracing producers and consumers across time. |
| Decision investigator · Sol | Which input changes the outcome? | Contrasting cases with input origins, timing and precedence. |
| Archivist · Sol | What knowledge must survive? | Original passages, applicable authorities and a migration account. |
| Author · Sol | Where should a reader find the rule and its consequences? | The edited reference, retained guidance, scenario decisions and private source report. |
| Fact-checker · Sol audit | Can a valid case contradict the draft? | Fresh investigators probe each domain and report counterexamples to the coordinator. |
| Migration auditor · Sol | Did a rule disappear or retain a competing home? | Comparison of removed and retained guidance with the final reference. |
| Domain reader · Luna | Can a newcomer explain and classify the concepts? | Domain findings against the frozen pages. |
| Behavior reader · Luna | Can a reader predict outcomes, exceptions and failures? | Behavioral findings against the same pages. |
| Coordinator · CLI | Which work remains and which draft passed? | Checkpoints, validation results, review records and a draft fingerprint. |

**What ready means.** Both reader perspectives passed and the reference checks cleared for the reviewed draft. Luna sees the published text. A plausible but false claim can pass both readers. The CLI can check that each inventoried decision has cases and a destination, but it cannot establish that the inventory is exhaustive or that each prediction matches the implementation.

## Independent verification

For a new automated run, the coordinator captures the archivist's section inventory in private workflow storage before drafting. After consolidation and each author revision, up to three read-only Sol sessions run concurrently. One checks migration and one per domain checks facts. Fact-checkers receive source leads from independent discovery and instructions to derive predictions before opening the draft. The migration auditor must account for each archived ID exactly once with evidence. The checks cover the following risks.

| Gap | Current handoff | How to test it |
|---|---|---|
| A confident explanation can be wrong | Give fresh fact-checkers source entry points first. Have them derive predictions before seeing the draft, then return counterexamples with evidence and the affected passage. | Distinguish an attribute that supports filtering from one visible by default. Change a linked snapshot after creation and check which value readers see. |
| A migration can lose knowledge or leave competing rules | Have an independent archivist inventory legacy sections before editing. A separate auditor checks migrated, retained, redirected, obsolete and unresolved sections, including untouched files. | Preserve a procedure and a bookmarked entry point while moving the rule to one maintained section. Detect a duplicate in an untouched guide. |
| A valid link can promise the wrong destination | Ask the migration auditor to follow links from reader and contributor entry points and check what the destination actually provides. | Flag a link labeled “API specification” that opens a general index. |

The coordinator records the independent reports in `run.json`. Material findings block Luna. Optional examples and supporting test links are advisories when the reader already has the correct rule and can reach the required guidance. The CLI prints advisories and retains them in the audit report. A missing prediction, lost procedure or misleading link still blocks review.

Each repair cycle starts with the number of open blockers. After each repair the coordinator counts both remaining issues and new regressions. A new low resets the stall count. Two consecutive repairs without a new low stop the cycle, as do five repairs with blockers still open. For example, 34 → 5 → 2 earns another repair, while 5 → 6 → 5 stops. Zero always advances to Luna, including on the fifth repair. A later Luna revision can start its own cycle.

The checkpoint preserves the reason for stopping and the outstanding findings. An explicit `--resume` gives those findings a fresh repair budget. Incomplete audit responses stop before reader review. Resuming that stage repeats the audit round. A standalone `agent review behaviors` checks the readers only and does not launch these automated audits.

After a repair, each auditor replays its own pending counterexamples. Each ID needs an evidence-backed outcome of resolved, refuted, advisory or open. An advisory must identify where readers can already find the answer. Open findings keep their IDs. All auditors check for regressions caused by the repairs, including cross-domain effects. After a Luna revision the reader findings guide the same regression checks. A follow-up can add an issue only when it demonstrates a regression caused by the repair. Start a new run for another broad investigation.

## Proposed improvements

Record the verified source revision and dependencies. Trace changes through consumers and recheck affected claims. Fall back to broader discovery when coverage is uncertain. Test by relaxing a load restriction and independently checking creation, later edits, history and downstream pickup limits.

An incremental run should reuse verified results only where inputs and dependencies are unchanged.

## Maintaining this workflow

Update the diagram, responsibilities and relevant contract below in the same change as the workflow. Move a proposal into current behavior when it ships, distinguishing prompt instructions from checks the CLI enforces. Use the [coordinator](../agent_flow/behaviors.py), [discovery code](../agent_flow/behavior_discovery.py), [author instructions](../agent_flow/assets/templates/prompts/behaviors.md.j2) and [workflow tests](../tests/test_behaviors.py) to verify the description.

For each iteration, compare the same starting revision and run count. Keep known defects out of the investigators' assignments. Record which defects were found and corrected, which correct rules were lost, which competing descriptions remain and what a second run changes. Keep repository-specific results in experiment records.

## Current operating details

### Scope and authorship

The author checks applicable registered behavior sources before editing, including legacy registrations. A missing or unreadable source within scope blocks authoring. The author moves in-scope service rules from registered guides into the behavior reference. [Retire obsolete registrations](documentation-map.md#retiring-documents) and preserve procedures and wire specifications. See [behavior source selection](documentation-map.md#reviews).

Before drafting, the author models each domain's relationships, lifecycles, rules, decisions, business processes and data flows where relevant. Each model pairs a worked scenario with a change to one input and explains why the outcome differs or stays the same. Use these models to plan the pages. A complex workflow may need an overview and several linked explanations. For large services parallel read-only Sol 6.2 High investigators trace domains and handoffs, then fresh auditors challenge the published explanations against source and tests. The author separately compares the original passages with the migrated rules.

### Discovery and consolidation

Before drafting, a read-only Sol session inventories persistence, background work and business decisions in scope, then groups workflows into one to three domain assignments. The author uses the inventory to explain relationships, lifecycle and the timing of asynchronous effects. After draft validation, each nonempty inventory receives a dedicated investigation alongside the domain assignments. At most three investigators run concurrently. They work in the checkout and receive instructions to avoid the reference and derive predictions independently from code and tests.

Each storage item and background process must appear in an evidence-backed scenario with a producer and consumer. Sol investigates business decisions in batches of up to 16. Each decision needs a condition, source evidence and contrasting predictions for distinct inputs. Thresholds require cases below, at and above the cutoff. Discrete choices require at least two alternatives. The CLI checks the shape and coverage of the reported cases. Sol verifies their meaning against the source and checks whether readers can predict them from the published section. The inventory may itself have omissions.

Each decision includes an input trace identifying the caller search, authoritative origin, capture time, transformation, precedence and a comparison across triggers or timing. Sol distinguishes one path, multiple paths sharing a source and timing, and paths with different sources or timing. Only differences that help a reader predict behavior belong in the reference.

Sol records whether each scenario was already covered, added, corrected, merged or dismissed. Merged scenarios must identify a retained case at the same existing section. Above 64 scenarios, Sol edits sequentially in domain batches of at most 64, then reconciles cross-domain handoffs using the batch summaries. The private `run.json` retains the plan, completed batches and author decisions. Resuming retries missing investigations and continues from the first unfinished consolidation batch. The CLI rechecks the combined decisions and their section links before the two Luna readers review the draft in parallel. Discovery runs once per new workflow, outside the Luna retry loop.

### Submission and review

Initial and follow-up reports start with `# Source check: VERIFIED`. Under `## Behavior models` include one fenced JSON array of objects with nonempty string fields `domain`, `kind`, `rule`, `scenario`, `change`, `evidence` and `home`. Each home must resolve to a reference page and heading in the target project. For example, the `home` value for a retry policy could be `"docs/behaviors/jobs.md#retries"`. The CLI checks structure and destinations on every submission. It also requires nonempty `## Source coverage`, `## Domain audits`, `## Documentation migration` and `## Migration verification` sections. The author verifies the evidence. Reader reviews use the published pages without the private models.

Behavior sign-off blocks on broken references in the behavior pages and on newly broken links anywhere, including links to retired pages and headings. Existing unrelated broken references remain visible as advisories. The repository-wide `agent-flow agent validate docs` command retains its full checks.

Sol first builds a private `## Domain model` in the author report and publishes a conceptual introduction with relationships and classifications. Sol owns editorial decisions and verifies each correction against the source. `agent review behaviors --author-report <file>` launches two read-only Luna reviewers in parallel in separate temporary workspaces. Both read the same frozen draft. Domain comprehension (D IDs) tests whether newcomers can explain the concepts and classify cases. Behavioral reasoning (B IDs) tests decisions, outcomes and failure paths. Inspect `reviews.domain` and `reviews.behavior` for the individual reports and `report.findings` for all blockers. Both must pass. Start a fresh review for an old single-reviewer record.

For revisions, put `## Reader-facing response` before source coverage with one line per open finding such as `D01: Defined the two categories.` and use `--follow-up <review-id>` with the updated report. Each reader gets its own open findings and responses, the index, changed pages and pages identified by its findings. Index changes, page additions or removals trigger a full read. A passing perspective checks changed pages only for regressions and retains its pass on an unchanged draft. Only perspectives that raised blockers need blind confirmation.

After the first passing follow-up use `--blind-after <review-id>` once on the same draft. Any remaining findings go through focused follow-ups. A chain permits four follow-ups in total. If blockers remain at the limit, `review_limit` preserves them and the review stays unfinished. `agent review behaviors --status` checks the entire draft fingerprint and revalidates links on passing records. Reports and review history live in resolved workflow storage.

### Decisions and recovery

Reader questions go back to Sol for source verification before escalation. Sol can stop for a product decision, and Luna can flag one on an open recheck after receiving the author's response. Resuming an older initial or blind reader decision on an unchanged draft returns the question to Sol within the existing review limit.

Use `agent-flow document behaviors --resume` after an interrupted run. The CLI saves the active author step in `run.json` before launching Sol. If interrupted mid-turn, a fresh author inspects the edits and any partial report while retaining the original request and review chain. A completed submission resumes at validation. The CLI retries an unsuccessful reader round once and can resume from a verified draft without repeating the author turn. Starting without `--resume` starts a new run. Resolve product decisions before starting a new request with the answer. Check the last review with `agent-flow agent review behaviors --status`.
