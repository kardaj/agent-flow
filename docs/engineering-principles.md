# Engineering Principles

The packaged [design principles](../agent_flow/assets/templates/partials/design-principles.md.j2) guide managed clarification, execution feasibility, implementation and fixes, independent Judgement, Architecture and Correctness. Start from the facts that determine valid behavior. Compare designs by the failures they prevent and the coordination and recovery they still require.

For example, retrying a reservation request should preserve one reservation while a second intentional booking remains possible. A database transaction can keep related writes together. If a notification times out after commit, the system may still need durable evidence to determine what happened and recover safely. Removing that evidence would weaken the guarantee.

Only the independent Judgement Agent receives the additional [engineering tradeoff guidance](../agent_flow/assets/templates/partials/engineering-principles.md.j2) and child instructions. They confer no authority to alter product behavior, expand scope or grant approval. See [the implementation workflow](prompt-workflow-philosophy.md#independent-judgement) for when to consult it.
