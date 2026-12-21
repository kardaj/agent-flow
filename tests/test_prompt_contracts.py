"""Composition is observable at the rendered output, including nested and repeated includes."""

import pytest
from jinja2 import UndefinedError
from prompt_checks import REVIEW_ROLES, PromptProbe

from agent_flow.behaviors import reviewer_prompts
from agent_flow.config import config_from_data, default_config
from agent_flow.workflow import render_prompt

RECIPIENTS = {
    "clarify": [
        "design-principles",
        "testable-boundaries",
        "material-ambiguity",
        "brief-deployments",
        "contact-surface-contract",
        "workspace-conversation",
    ],
    "review-brief": ["testable-boundaries", "brief-deployments", "contact-surface-contract"],
    "implement": [
        "testable-boundaries",
        "workspace-conversation",
        "judgement-consultation",
        "compliance-completion",
        "external-feedback",
    ],
    "configure": ["setup-reference"],
    "review": ["testable-boundaries", "review-scope", "completion-review", "review-output"],
    "alignment-review": ["alignment-children"],
    "review-docs": [],
    "judgement": ["design-principles", "judgement-role", "engineering-principles"],
}


@pytest.mark.parametrize("mode", RECIPIENTS)
def test_each_recipient_gets_its_instruction_blocks_once(tmp_path, mode):
    names = {block for blocks in RECIPIENTS.values() for block in blocks}
    names.update(["workspace-assignments", "workspace-member"])
    resources = {name: f"partials/{name}.md.j2" for name in sorted(names)}
    config = default_config(tmp_path)
    probe = PromptProbe(*resources.values())
    prompt = render_prompt(config, mode, render=probe)
    probe.assert_blocks(prompt, *(resources[name] for name in RECIPIENTS[mode]))
    if mode == "review":
        assert prompt.index("<<partials/completion-review.md.j2>>") < prompt.index("<<partials/review-output.md.j2>>")
    assert render_prompt(config, mode, render=PromptProbe()) == render_prompt(config, mode)


FLAVORS = ("python-lib", "python-backend", "typescript-backend", "swift-app", "web-app")


@pytest.mark.parametrize("flavor", FLAVORS)
@pytest.mark.parametrize("kind", ["architecture", "testing"])
def test_practice_review_selects_one_standard_and_its_nested_guidance(tmp_path, flavor, kind):
    config = default_config(tmp_path, flavor=flavor)
    mode = f"{kind}-review"
    standards = [f"standards/{f}-{kind}.md.j2" for f in FLAVORS]
    selected = f"standards/{flavor}-{kind}.md.j2"
    marked = render_prompt(config, mode, render=PromptProbe(*standards))
    for path in standards:
        assert marked.count(f"<<{path}>>") == int(path == selected)
    core = "standards/partials/architecture-core.md.j2"
    overlays = {f: f"standards/partials/{f}-architecture-overlay.md.j2" for f in FLAVORS}
    probe = PromptProbe(core, *overlays.values(), "partials/design-principles.md.j2")
    nested = render_prompt(config, mode, render=probe)
    if kind == "architecture":
        probe.assert_blocks(nested, core, overlays[flavor])
        assert nested.index(f"<<{core}>>") < nested.index(f"<<{overlays[flavor]}>>")
    else:
        probe.assert_blocks(nested)
    boundaries = "partials/testable-boundaries.md.j2"
    assert render_prompt(config, mode, render=PromptProbe(boundaries)).count(f"<<{boundaries}>>") == 1
    assert render_prompt(config, mode, render=PromptProbe()) == render_prompt(config, mode)


@pytest.mark.parametrize(("enabled", "section"), [(False, None), (True, None), (True, "Probe section 571")])
def test_checklist_selection_and_binding(tmp_path, enabled, section):
    path = "docs/probe-571.md"
    data = {"project": {"flavor": "python-lib"}}
    if enabled:
        (tmp_path / "docs").mkdir()
        (tmp_path / path).write_text("# Probe\n\n## Probe section 571\n\n- Check.\n")
        data["test_review"] = {"checklist_path": path}
        if section:
            data["test_review"]["checklist_section"] = section
    probe = PromptProbe()
    prompt = render_prompt(config_from_data(tmp_path, data), "review", render=probe)
    selected = probe.contexts["prompts/review.md.j2"]["test_review"]
    if enabled:
        assert selected.checklist_path == path
        assert selected.checklist_section == section
    else:
        assert selected is None
    assert (path in prompt) == enabled
    assert ("Probe section 571" in prompt) == bool(section)
    config = config_from_data(tmp_path, data)
    checklist = "partials/review-checklist.md.j2"
    marked = render_prompt(config, "review", render=PromptProbe(checklist))
    assert marked.count(f"<<{checklist}>>") == int(enabled)
    workers = "partials/alignment-checklist-workers.md.j2"
    alignment = render_prompt(config, "alignment-review", render=PromptProbe(workers))
    assert alignment.count(f"<<{workers}>>") == int(enabled)


def test_alignment_binds_each_worker_policy_to_its_own_role(tmp_path):
    probe = PromptProbe()
    render_prompt(default_config(tmp_path), "alignment-review", render=probe)
    roles = probe.contexts["prompts/alignment-review.md.j2"]["alignment_roles"]
    assert {name: (policy.model, policy.effort) for name, policy in roles.items()} == {
        "documentation": ("gpt-6.2-sol", "high"),
        "repository": ("gpt-6.2-sol", "high"),
        "checklist": ("gpt-6-luna", "high"),
    }


@pytest.mark.parametrize("configured", [True, False])
def test_configuration_preserves_the_origin_of_selected_values(tmp_path, configured):
    data = {"project": {"flavor": "swift-app"}}
    if configured:
        data["surfaces"] = {"enabled": ["accessibility", "ui"]}
    probe = PromptProbe()
    render_prompt(config_from_data(tmp_path, data), "configure", render=probe)
    context = probe.contexts["prompts/configure.md.j2"]
    assert context["flavor_source"] == "explicit"
    assert context["surface_source"] == ("explicit" if configured else "default")
    if configured:
        assert [row["id"] for row in context["surfaces"]] == ["accessibility", "ui"]


def test_missing_required_binding_identifies_the_input(tmp_path):
    probe = PromptProbe()
    render_prompt(default_config(tmp_path), "clarify", render=probe)
    name = "prompts/clarify.md.j2"
    context = probe.contexts[name].copy()
    del context["agent_cli"]
    with pytest.raises(UndefinedError, match="agent_cli"):
        probe(name, context)


def test_reviewers_receive_distinct_contracts_and_common_planning_inputs(tmp_path):
    config = default_config(tmp_path)
    roles = PromptProbe(*REVIEW_ROLES.values())
    for feasibility in (True, False):
        marked = render_prompt(config, "review-brief", feasibility=feasibility, render=roles)
        roles.assert_blocks(marked, REVIEW_ROLES["feasibility" if feasibility else "general"])
        probe = PromptProbe("partials/brief-deployments.md.j2", "partials/contact-surface-contract.md.j2")
        rendered = render_prompt(config, "review-brief", feasibility=feasibility, render=probe)
        role = "review-feasibility" if feasibility else "review-brief"
        assert f"prompts/{role}.md.j2" in probe.contexts
        assert rendered.count("<<partials/brief-deployments.md.j2>>") == 1
        assert rendered.count("<<partials/contact-surface-contract.md.j2>>") == int(not feasibility)
        assert render_prompt(config, "review-brief", feasibility=feasibility, render=PromptProbe()) == render_prompt(
            config, "review-brief", feasibility=feasibility
        )


@pytest.mark.parametrize("standalone", [False, True])
def test_documentation_provider_receives_only_its_role(standalone):
    roles = PromptProbe(*REVIEW_ROLES.values())
    context = {"standalone": standalone, "evidence": "test-evidence"}
    marked = roles("prompts/documentation-review.md.j2", context)
    roles.assert_blocks(marked, REVIEW_ROLES["documentation"])
    assert marked.count("test-evidence") == 1


@pytest.mark.parametrize("mode", ["configure", "init-config", "behaviors"])
def test_real_instructions_bind_all_required_inputs(tmp_path, mode):
    config = default_config(tmp_path)
    assert render_prompt(config, mode, render=PromptProbe()) == render_prompt(config, mode)


def test_documentation_and_pr_review_embed_their_respective_rubrics(tmp_path):
    config = default_config(tmp_path)
    for name, block, context in [
        ("prompts/documentation-review", "documentation", {"standalone": True, "evidence": "probe"}),
        ("partials/pr-test-design", "testable-boundaries", {"config": config}),
    ]:
        path = f"partials/{block}.md.j2"
        assert PromptProbe(path)(f"{name}.md.j2", context).count(f"<<{path}>>") == 1
        assert PromptProbe()(f"{name}.md.j2", context)


def test_reader_assignments_bind_the_corresponding_lens_once(tmp_path):
    paths = {lens: f"partials/reader-{lens}.md.j2" for lens in ("domain", "behavior")}
    probe = PromptProbe(*paths.values())
    roles = reviewer_prompts(render=probe)
    assert roles.keys() == paths.keys()
    for lens, path in paths.items():
        probe.assert_blocks(roles[lens], path)
    combined = render_prompt(default_config(tmp_path), "review-behaviors", render=probe)
    probe.assert_blocks(combined, *paths.values())
    assert reviewer_prompts(render=PromptProbe()) == reviewer_prompts()
