# Prompt authoring

Write each prompt for the agent performing the task. Include the decisions, commands and stopping conditions it needs to complete the work. Put extended rationale in the relevant guide.

## Compose the prompt

Use shared partials for the implementation loop, finding resolution, quality gates and review output. Add flavor-specific instructions only when the work differs, such as checking public API compatibility in a Python library or route accessibility in a web app.

Render only enabled [contact surfaces](contact-surfaces.md) in clarification and brief review. Configuration prompts describe the available choices. Preserve [component scope](monorepos.md) when composing guidance. Flavor hints cannot create new canonical requirements.

State a rule once unless evaluation shows that repetition improves compliance. When CLI validation, a read-only sandbox or an output schema enforces a constraint, keep the short instruction the agent needs to act.

## Divide work between prompts and commands

Prompts own workflow sequencing. Use `agent-flow agent status`, `agent-flow agent validate brief <path>` and `agent-flow agent gate status` for mechanical checks. Keep reference material in command help. Include new agent commands, options, examples and top-level JSON keys on the main help page and keep leaf help consistent. For guarded completion, document both forms, the brief reference and option defaults in both places.

## Preserve independent review

Include the [design principles](engineering-principles.md) once in each relevant managed prompt. Clarification separates outcomes from mechanisms while preserving explicit constraints. Feasibility challenges material obligations. The owner revisits the representation before adding state during implementation or fixes. Judgement compares which failures each design prevents under the same constraints.

Apply design checks in individual Architecture and Correctness assignments for repositories and changed workspace members. Keep them out of General, Verification, coordination, standalone specialist and explicit ad hoc prompts. Design preferences alone cannot block readiness. No additional report or consultation is required.

The owner clarifies or implements, investigates findings, makes appropriate edits and verifies the result. Tell the owner to invoke the configured independent reviewer with the packaged prompt, model and reasoning effort, wait for the verdict and act on the findings. Only the owner records a clean gate after an independent `ready` verdict. Brief and implementation gate reviewers remain read-only. They cannot fix findings, record approval or delegate.

Request one [paired brief review](gate-records.md#brief-review) per clarification round. The CLI controls parallel assessments, deadlines, the combined verdict and approval identity. Never require evidence that can only exist after the gate passes. Follow [rollout planning](contact-surfaces.md#rollout-planning) for later obligations. Keep [independent judgement](harness-integration.md#independent-judgement) separate from signoff.

## Verify the result

Inspect the rendered instructions with `agent-flow agent prompt <mode>` using the selected configuration and installed templates. Check representative flavors and [storage modes](storage-modes.md). Verify that the agent can follow the sequence and identify who approves each step without relying on background links. Evaluate changes on the configured model and workload before claiming equivalent quality.
