# Prompt Workflow Philosophy

This document is the durable policy for future agent-flow prompt and configuration work. It extracts the prompt workflow principles from `brainstorm/CLARIFIED.md`; brainstorm notes can remain historical context, but this file should be the concise reference.

## Principles

- Keep rendered prompts simple and directly actionable. Model-facing owner prompts must contain the short operational rules needed for completion, while long rationale belongs in docs.
- Compose prompt templates from shared partials plus flavor-specific additions. Universal behavior such as implementation workflow, finding resolution, quality-gate loops, and review output shape should not be duplicated across every flavor.
- Add flavor-specific text only where behavior truly differs, such as public API compatibility for Python libraries, route and accessibility concerns for web apps, backend operational concerns, or Swift UI visual moments.
- Prefer mechanical CLI commands over repeated procedural detail when the CLI owns the behavior. Prompts should point to commands such as `.agent-flow/cli.sh agent status`, `.agent-flow/cli.sh agent validate brief <path>`, and `.agent-flow/cli.sh agent gate status` instead of reimplementing those checks in prose.
- Prompts are rendered on demand with `.agent-flow/cli.sh agent prompt <mode>` so agents and humans can inspect the exact model-facing contract; durable behavior belongs in `agent-flow.config`, package templates, and project-local template overrides.
- Treat repository `prompts/agent-flow-*.md` files as retired generated artifacts. Configuration flows must not create or refresh them; when a legacy repository still tracks them, explain that they are unused and recommend a separate explicit cleanup change rather than silently deleting them during configuration.
- Keep canned review prompts as the review authority. Owner-loop prompts should tell agents to invoke the configured independent read-only reviewer with the configured canned prompt, model, and reasoning effort, then wait for and act on the result instead of substituting self-review or ad hoc review instructions.
- Separate owner-agent and reviewer-agent responsibilities. The owner agent clarifies or implements, investigates findings, edits files when appropriate, verifies, and records clean gates only after an independent reviewer reports `ready`. The reviewer remains read-only and must not edit files, implement fixes, mark gates clean, or spawn further agents.
- Review the final filesystem state independently of Git mutation. Git status and diffs are useful discovery inputs, but a quality gate must inspect relevant untracked files directly and must never require staging, committing, or other Git mutation as a condition of readiness.
- Preserve concise rendered prompts even when linking to this policy. A prompt may name this document as background for prompt work, but it must still include the mandatory mechanics required to prevent self-review.
