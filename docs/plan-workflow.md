# Deployment plans

Run `agent-flow document plans [request]` from a configured repository. The optional request can restrict scope. `agent-flow document behaviors` independently maintains [current behavior](behavior-workflow.md). Neither command requires the other. The generated documentation must work for contributors without agent-flow.

## What belongs in a plan

Create a plan when a change spans deployments and intermediate states matter. For example, an old reader must tolerate a new schema before a writer starts populating it. Routine migration scripts, implementation checklists and recurring runbooks stay in their usual homes.

Keep `docs/plans.md` even with no active plans. It links directly to each plan in `docs/plans/`, shows the current phase and next gate, and explains how contributors maintain and retire plans. Existing contributor instructions should point here.

A prerequisite such as obtaining approval before deployment belongs in a permanent procedure. Its existence alone cannot establish that approval is still pending. Require independent evidence of remaining coordination before opening a plan. Reviewers receive leads about lasting requirements to verify against original sources. During repairs the author receives prior decisions and findings to avoid reversing a fix when addressing an unrelated issue.

Each plan identifies the goal, the state of each environment, ordered changes and dependencies, unsafe combinations, verification gates, rollback boundaries, cleanup and the next action. Cite evidence separately for implementation, deployment, verification and retirement. When evidence is missing, record how to obtain it. Keep the plan usable without prior conversations.

Update the plan at each transition. Update permanent documentation in the same change as the implementation. Behaviors own current business rules, architecture owns design constraints, testing owns repeatable checks and operations owns recurring procedures. Link to these sources. Before retiring a completed or superseded plan, verify outstanding obligations are closed, transfer remaining durable guidance and repair incoming links. Preserve registered entry points. Git retains prior versions.

## Workflow

1. Sol inventories potential transitions and historical remnants, then investigates each candidate read-only with up to three concurrent sessions. It classifies active, completed, obsolete, historical, uncertain, permanent and ordinary material. Require evidence of cross-deployment coordination and a remaining action to create a plan. Missing historical records alone do not qualify. If a retirement recommendation lists outstanding obligations, preserve the case as uncertain and send those obligations to both reviewers.
2. A Sol writer reconciles the evidence with the checkout and accounts for every candidate. The writer and both readers receive registered paths from the effective configuration. Preserve required entry points with short links after retirement. The writer may edit documentation only. A satisfactory checkout should receive no edits.
3. The CLI checks the index, plan links and repository references. Existing link debt outside the plan tree is advisory.
4. Two independent Luna sessions review transition safety and knowledge preservation in parallel. They see the original candidate leads without the writer's verdicts. A safe next check for an unknown deployment is a valid outcome.
5. Sol gets up to three repair turns. Both reviewers see the shared findings during focused rechecks. They apply the same rollback standard as the author. Document known stop conditions and identify the operator decision where no verified procedure exists. Fresh blind confirmation receives no earlier verdicts. Unresolved findings stop the command with a nonzero exit. Inspect the printed record and working tree before rerunning. Each invocation starts a new discovery.

Records live under `changes/current/plan-reviews/` in embedded projects or beside the checkout binding in stealth mode. A ready result describes documentation quality. It does not certify deployment or authorize a cutover.

## Checking convergence

Run the same command against an isolated copy three times without seeding expected results. Compare the entire working tree including untracked pages after each pass. Check preserved obligations and durable guidance against the original sources. New evidence or repaired omissions explain meaningful edits. Repeated renaming, reordering or rewritten summaries indicate churn.
