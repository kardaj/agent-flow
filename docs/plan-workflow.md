# Deployment and architecture plans

Run `agent-flow document plans [request]` from a configured repository. The optional request can restrict scope. `agent-flow document behaviors` independently maintains [current behavior](behavior-workflow.md). Neither command requires the other. The generated documentation must work for contributors without agent-flow.

## What belongs in a plan

Create a plan when independently delivered changes need coordination across intermediate states. A deployment plan might require an old reader to tolerate a new schema before a writer starts populating it. An architecture plan might keep a temporary adapter until several callers move to a new interface. Routine scripts, isolated refactors, unscoped design preferences and recurring procedures stay in their usual homes.

Keep `docs/plans.md` even with no active plans. It links directly to each plan in `docs/plans/`, shows the current phase and next gate, and explains how contributors maintain and retire plans. Existing contributor instructions should point here.

An accepted decision to remove an adapter after consumers migrate can be active while the adapter still exists. Check the original decision, current callers and any superseding changes. A proposal alone does not establish a commitment. Investigators record the evidence for coordination, outstanding actions and documentation gaps separately. An active classification with no commitment or no remaining action is downgraded to uncertain for review.

A prerequisite such as obtaining approval before deployment belongs in a permanent procedure. Its existence alone cannot establish that approval is still pending. Require independent evidence of remaining coordination before opening a plan. Reviewers receive leads about lasting requirements to verify against original sources. During repairs the author receives prior decisions and findings to avoid reversing a fix when addressing an unrelated issue.

Use the checkout and existing contributor work as the baseline for preservation. History can explain why a temporary interface still exists. Material that disappeared before this baseline does not count as a loss caused by the current migration. Treat unmerged work as context unless the checkout explicitly depends on it. Reopen an existing plan for a concrete incorrect decision, missing obligation, unsafe step or broken entry point. Leave optional improvements in the review record.

Each plan identifies the goal, current and target states, ordered changes and dependencies, unsafe combinations, verification gates, cleanup and the next action. For deployments, distinguish implementation from rollout per environment, verification and retirement. Document rollback boundaries. When evidence is missing, record how to obtain it. Keep the plan usable without prior conversations.

For architectural migrations, check current registrations, imports, callers and tests against each slice's exit criteria. Keep durable rules and reusable migration procedures in permanent guides. Move temporary scope, sequencing, live exceptions, removal conditions and quality gates to the plan. Preserve headings and links used by instructions and tools. Retire completed slices as their obligations close. Coexisting designs alone do not mandate a rewrite.

Update the plan at each transition. Update permanent documentation in the same change as the implementation. Behaviors own current business rules, architecture owns design constraints, testing owns repeatable checks and operations owns recurring procedures. Link to these sources. Before retiring a completed or superseded plan, verify outstanding obligations are closed, transfer remaining durable guidance and repair incoming links. Preserve registered entry points. Git retains prior versions.

## Workflow

1. Two read-only Sol sessions search in parallel. One follows deployment dependencies. The other looks for architectural work in mixed guides, contributor prompts, test allowlists and partially converted resource families. Combine same-name candidates and investigate up to three candidates concurrently. Classify active, completed, obsolete, historical, uncertain, permanent and ordinary material. Require a remaining action and a dependency between deliveries. If a retirement recommendation lists outstanding obligations, preserve the case as uncertain and send those obligations to both reviewers.
2. With an existing index, validate links and ask both Luna readers to assess the current checkout before editing. If validation, investigations and readers find no gaps, finish without launching a writer. The run record contains the initial review and no author rounds. Otherwise Sol addresses the identified gaps and accounts for every candidate. On first generation Sol creates the index directly. Writers and readers receive registered paths from the effective configuration. Preserve required entry points with short links after retirement. Limit permanent documentation edits to affected contracts, knowledge transfers and navigation.
3. The CLI checks the index, plan links and repository references. Existing link debt outside the plan tree is advisory.
4. Two independent Luna sessions review transition safety and knowledge preservation in parallel. They see the original candidate leads without the writer's verdicts. A safe next check for an unknown deployment is a valid outcome. For structural plans, check whether a contributor can resume the next slice and whether permanent guides still contain temporary assignments or outdated exceptions.
5. Before requesting edits, the CLI checks claims about broken Markdown anchors against the checkout. It records a verified link only when the cited line has a single explicit link matching the intended target and its heading resolves. Ambiguous references and concerns about the content still require review.
6. Sol can dispute numbered findings with specific evidence. A fresh read-only Luna session checks each dispute against the checkout. An upheld or uncertain ruling goes back to Sol with evidence and remains blocking. Missing, duplicate or unrecognized rulings stop the run. A dismissal still requires blind confirmation. Validation failures cannot be disputed.
7. Sol gets up to three repair turns. Both reviewers see the shared findings during focused rechecks. They apply the same rollback standard as the author. Document known stop conditions and identify the operator decision where no verified procedure exists. Fresh blind confirmation receives no earlier verdicts. Unresolved findings stop the command with a nonzero exit. Inspect the printed record and working tree before rerunning. Each invocation starts a new discovery.

Records live under `changes/current/plan-reviews/` in embedded projects or beside the checkout binding in stealth mode. A ready result describes documentation quality. It does not certify deployment or authorize a cutover.

## Checking convergence

Run the same command against an isolated copy three times without seeding expected results. Compare the entire working tree including untracked pages after each pass. Check preserved obligations and durable guidance against the original sources. New evidence or repaired omissions explain meaningful edits. Repeated renaming, reordering or rewritten summaries indicate churn.
