# Why agent-flow exists

Agent-flow captures how its operator solves engineering problems and turns that approach into one development process. The operator supplies the objective, constraints and decisions that require their authority. The harness adapts the work to the problem.

## Designing the workflow

- Keep one owner and one objective across components, repositories and release steps. Make dependencies visible and keep independent work moving.
- Scale investigation, review and coordination with the consequences of a mistake and the uncertainty in the evidence. A one-line change to a shared permission check can warrant more scrutiny than a large mechanical rename.
- Before adding a mode, ask what evidence would let the workflow choose well on its own. Reserve settings for real preferences and constraints the workflow cannot infer.
- Make progress and decisions inspectable. Someone returning to a long run should be able to tell what changed, what remains uncertain and what needs their attention.
- Learn from repeated decisions and corrections. Propose a change to shared guidance when a lesson generalizes. Keep a project-specific convention with its project.

## Where guidance belongs

The [Engineering Principles](engineering-principles.md) capture the reasoning behind the workflow. The [prompt workflow policy](prompt-workflow-philosophy.md) describes how particular tasks work. Explicit permissions, review requirements and completion checks belong in the workflow that enforces them.

Preserve behavior that works. Before changing a prompt, identify a concrete case where the current workflow falls short and test the smallest change that addresses it. For example, an unnecessary interruption during implementation is a reason to examine that decision point while preserving clarification and independent review.
