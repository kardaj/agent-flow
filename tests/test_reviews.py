"""Provider reviews exercised through disposable embedded installations."""

from __future__ import annotations

import json
import os
import select
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from agent_flow.adapters import PROVIDERS
from agent_flow.config import validate_config
from agent_flow.defaults import REVIEW
from agent_flow.project import Project
from agent_flow.user_settings import load_user_settings


def toml_text(data: dict[str, object]) -> str:
    """Render a small config document as TOML text without a TOML writer dependency."""

    lines: list[str] = []
    _emit_table(lines, (), data)
    return "\n".join(lines).rstrip() + "\n"


def write_config_text(path: Path, data: dict[str, object]) -> None:
    path.write_text(toml_text(data))


def _emit_table(lines: list[str], prefix: tuple[str, ...], table: dict[str, object]) -> None:
    scalars = {key: value for key, value in table.items() if not isinstance(value, dict)}
    nested = {key: value for key, value in table.items() if isinstance(value, dict)}
    if prefix:
        lines.append(f"[{'.'.join(prefix)}]")
    for key, value in scalars.items():
        lines.append(f"{key} = {_emit_value(value)}")
    if scalars:
        lines.append("")
    for key, value in nested.items():
        _emit_table(lines, (*prefix, key), value)


def _emit_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_emit_value(item) for item in value) + "]"
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


@pytest.fixture
def review_project(tmp_path: Path) -> Path:
    Project.init(tmp_path, name="Review project", flavor="python-lib", update_agents_md=False)
    for provider in ("codex", "claude"):
        executable = tmp_path / "provider tools" / provider
        executable.parent.mkdir(exist_ok=True)
        executable.write_text(
            "#!/bin/sh\n"
            "pwd > provider-cwd\n"
            'printf "%s\\n" "${CODEX_HOME-}" "${CLAUDE_CONFIG_DIR-}" "${AGENT_FLOW_TEST_PROVIDER-}" > provider-environment\n'
            ": > provider-args\n"
            'structured=""\n'
            'while [ "$#" -gt 1 ]; do case "$1" in --json|--json-schema) structured=1;; esac; printf "%s\\n" "$1" >> provider-args; shift; done\n'
            'if [ "$1" = "-" ]; then cat > provider-prompt; else printf "%s" "$1" > provider-prompt; fi\n'
            "touch provider-launched\n"
            'if [ "$structured" ]; then if [ -f provider-finished ] && [ -f repaired-events ]; then cat repaired-events; else cat structured-events; fi; printf "%s\\n" "provider diagnostic" >&2; touch provider-finished; exit "${REVIEW_EXIT:-0}"; fi\n'
            'printf "%s\\n" "session-id: review-123" "progress: inspecting workspace"\n'
            'printf "%s\\n" "provider diagnostic" >&2\n'
            'if [ "${REVIEW_LARGE_OUTPUT:-}" ]; then head -c 200000 /dev/zero | tr "\\000" x; fi\n'
            'printf "%s\\n" "review findings: complete"\n'
            "touch provider-finished\n"
            'exit "${REVIEW_EXIT:-0}"\n'
        )
        executable.chmod(0o755)
    configure_review(tmp_path)
    write_alignment_events(tmp_path)
    return tmp_path


def configure_review(root: Path, **overrides: object) -> None:
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data.update(
        {
            "review": {
                "codex": {"model": "legacy model", "effort": "medium"},
                "claude": {"model": "claude review model"},
            },
            "adapters": {
                provider: {"command": str(root / "provider tools" / provider), "args": []}
                for provider in ("codex", "claude")
            },
        }
    )
    data.update(overrides)
    write_config_text(root / "agent-flow.config", data)


def invoke(root: Path, *args: str, cwd: Path | None = None, **env: str) -> subprocess.CompletedProcess[str]:
    controlled_environment = {
        key: value for key, value in os.environ.items() if key not in {"REVIEW_EXIT", "REVIEW_LARGE_OUTPUT"}
    }
    return subprocess.run(
        ["agent-flow", *args],
        cwd=cwd or root,
        env={**controlled_environment, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def brief_provider(root: Path, provider: str = "codex"):
    from fakes import StructuredReviewProvider

    pair = StructuredReviewProvider(root / "brief-tools")
    pair.brief_pair(provider=provider)
    pair.await_lenses("general", "feasibility")
    config = root / "agent-flow.config"
    config.write_text(
        config.read_text().replace(str(root / "provider tools" / provider), str(pair.directory / provider))
    )
    return pair


def review_command(gate: str, legacy: bool = False) -> list[str]:
    if legacy:
        return ["agent", "gate", "review", "--gate", gate + "-review"]
    return ["agent", "review", gate]


def make_target(root: Path) -> Path:
    target = root / "target brief.md"
    target.write_text("# Explicit target\n")
    return target


ALIGNMENT_COMMANDS = [("alignment-review",), ("agent", "alignment-review"), ("agent", "review", "alignment")]


def add_documentation_rules(root: Path, rules: str) -> None:
    with (root / "agent-flow.config").open("a") as out:
        out.write("\n" + rules)


@pytest.mark.parametrize(
    "rule",
    [
        'label="testing"',
        'format="openapi"',
        'role="invalid"',
        'role="reference",format="other"',
        'role="reference",format=true',
        'exclude=true,format="openapi"',
        'role="guide",label="feature"',
        'role="guide",label=["testing"]',
        'role="guide",label=false',
        'role="guide",labels=["testing"]',
        'role="guide",label="testing",labels=["testing"]',
        'exclude=true,role="standard",label="testing"',
        'exclude=true,role="guide"',
    ],
)
def test_invalid_primary_authority(review_project: Path, rule: str) -> None:
    root = review_project
    (root / "sdk").mkdir()
    config = root / "agent-flow.config"
    original = config.read_bytes()
    for prefix, scope in [
        ("", "documentation"),
        ('[components.sdk]\npath="sdk"\nflavor="python-lib"\n', "components.sdk.documentation"),
    ]:
        candidate = root / "candidate.toml"
        candidate.write_text(config.read_text() + f'\n{prefix}[{scope}]\n"policy.md"={{{rule}}}\n')
        result = invoke(root, "agent", "validate", "config", "--intended", str(candidate))
        assert not json.loads(result.stdout)["ok"]
        assert scope in result.stdout and "policy.md" in result.stdout
        assert config.read_bytes() == original


@pytest.mark.parametrize("legacy_path", ["sdk/guide.md", "sdk/other.md"])
@pytest.mark.parametrize("component", [False, True])
def test_same_scope_rejects_mixed_authority_formats(review_project: Path, component: bool, legacy_path: str) -> None:
    root = review_project
    (root / "sdk").mkdir()
    (root / legacy_path).touch()
    (root / "sdk/guide.md").touch()
    prefix = "components.sdk." if component else ""
    if component:
        add_documentation_rules(root, '[components.sdk]\npath="sdk"\nflavor="python-lib"')
    add_documentation_rules(
        root,
        f'[{prefix}canonical_docs.api]\npaths=["{legacy_path}"]\n[{prefix}documentation]\n"sdk/guide.md"={{role="guide"}}',
    )
    result = invoke(root, "agent", "docs", "map")
    assert result.returncode != 0
    error = json.loads(result.stdout)["error"]
    assert f"{prefix}documentation" in error["message"] and "canonical_docs" in error["message"]


def register_sdk_behavior(config: Path, component: bool) -> None:
    import tomlkit

    data = tomlkit.parse(config.read_text())
    owner = data["components"]["sdk"] if component else data
    owner["documentation"]["sdk/c.md"]["label"] = "behavior"
    config.write_text(tomlkit.dumps(data))


@pytest.mark.parametrize("component", [False, True])
def test_primary_authority_preserves_architecture_prompt(review_project: Path, component: bool) -> None:
    root = review_project
    (root / "sdk").mkdir()
    table = "[documentation]"
    if component:
        table = '[components.sdk]\npath="sdk"\nflavor="python-lib"\n[components.sdk.documentation]'
    for letter in "abc":
        (root / f"sdk/{letter}.md").touch()
    add_documentation_rules(
        root,
        table
        + """
"sdk/a.md"={role="standard",label="architecture"}
"sdk/b.md"={role="standard",label="testing"}
"sdk/c.md"={role="reference",label="architecture"}
""",
    )

    def prompt(mode: str) -> str:
        result = invoke(root, "agent", "prompt", mode)
        assert result.returncode == 0, result.stderr
        return result.stdout

    before = prompt("architecture-review")
    assert all(f"sdk/{letter}.md" in before for letter in "abc")
    for mode in ("alignment-review", "review"):
        assert '"role": "reference", "label": "architecture"' in prompt(mode)
    register_sdk_behavior(root / "agent-flow.config", component)
    assert prompt("architecture-review") == before
    for mode in ("alignment-review", "review"):
        changed = prompt(mode)
        assert '"role": "reference", "label": "behavior"' in changed
        assert '"role": "reference", "label": "architecture"' not in changed
    # Role-only context remains discoverable in the map without registering
    # another canonical source in the standalone assessment.
    (root / "sdk/context.md").touch()
    add_documentation_rules(root, '"sdk/context.md"={role="guide"}')
    assert prompt("architecture-review") == before
    testing = prompt("testing-review")
    assert "Prioritize testing standards" in testing and '"label": "testing"' in testing
    entries = json.loads(invoke(root, "agent", "docs", "map").stdout)["entries"]
    assert all("labels" not in entry for entry in entries)
    assert [entry["label"] for entry in entries] == ["architecture", "testing", "behavior", None]


def configure_documentation_provider(root: Path, tools: Path, rule: str) -> None:
    add_documentation_rules(
        root,
        f"""
[project]
name="test-review"
flavor="python-lib"
[adapters.codex]
command="{tools}/codex"
[documentation]
{rule}
""",
    )


@pytest.mark.parametrize("legacy", [False, True])
def test_documentation_before_diff_selects_named_module_and_its_migrations(review_project: Path, legacy: bool) -> None:
    root = review_project
    (root / "shared.md").write_text("# Shared contract")
    add_documentation_rules(
        root,
        '[canonical_docs.shared]\npaths=["shared.md"]'
        if legacy
        else '[documentation]\n"shared.md"={role="standard",label="canonical"}',
    )
    for name in ("routing", "other"):
        (root / name).mkdir()
        (root / name / "migration.md").write_text("# Compatibility")
        registration = (
            f'[components.{name}.canonical_docs.compatibility]\npaths=["{name}/migration.md"]'
            if legacy
            else f'[components.{name}.documentation]\n"{name}/migration.md"={{role="plan"}}'
        )
        add_documentation_rules(
            root,
            f"""
[components.{name}]
path="{name}"
flavor="python-lib"
{registration}
""",
        )
    objective = "Remove the old field in routing"
    pair = brief_provider(root)
    target = make_target(root)
    target.write_text(objective)
    clarify = invoke(root, "agent", "clarify", "--ad-hoc", objective)
    assert clarify.returncode == 0, clarify.stderr
    review = invoke(root, "agent", "review", "brief", "--target", str(target))
    assert review.returncode == 0, review.stderr
    for prompt in [
        clarify.stdout,
        *((pair.directory / f"prompt-{role}").read_text() for role in ("general", "feasibility")),
    ]:
        assert "Distinguish an intentional contract revision from an accidental contradiction" in prompt
        assert "surface unresolved decisions" in prompt
        assert "routing/migration.md" in prompt
        assert "other/migration.md" not in prompt
        assert "shared.md" in prompt
        assert '"scope": "component:routing"' in prompt
        if legacy:
            assert '"role": null, "label": null' in prompt


def test_documentation_discovers_unmapped_examples_and_groups_only_configuration_repairs(review_project: Path) -> None:
    root = review_project
    (root / "examples").mkdir()
    for name in ["loader", "reader", "writer"]:
        (root / f"examples/{name}.py").touch()
    (root / "loader.py").touch()
    (root / "guide.md").write_text("# Stale")
    add_documentation_rules(root, '[documentation]\n"guide.md"={role="guide"}')
    entries = invoke(root, "agent", "docs", "map")
    assert {row["path"] for row in json.loads(entries.stdout)["entries"] if row["status"] == "unmapped"} == {
        "examples/loader.py",
        "examples/reader.py",
        "examples/writer.py",
    }

    def finding(category, location, action):
        return {
            "category": category,
            "scope": "repository",
            "location": location,
            "evidence": "Stale condition",
            "next_action": action,
            "verification": "Check the guide",
        }

    write_alignment_events(
        root,
        {
            "summary": "Review",
            "uninspected": [],
            "limitations": [],
            "findings": [
                finding("content", "guide.md", "Edit the runtime"),
                finding("missing-guidance", "migration", "Ask the owner about retirement"),
            ],
        },
    )
    result = invoke(root, "documentation-review")
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("agent-flow agent prompt configure") == 1
    assert all(
        text in result.stdout
        for text in [
            "Edit the runtime",
            "Ask the owner about retirement",
            "examples/loader.py",
            "examples/reader.py",
            "examples/writer.py",
            "usage-example",
        ]
    )


@pytest.mark.parametrize("category", ["uncategorized", "migration"])
def test_documentation_partial_provider_preserves_complete_handoff(review_project: Path, category: str) -> None:
    root = review_project
    if category == "migration":
        configure_alignment(root)
        paths = ["docs/policy.md", "docs/unavailable.md"]
        (root / paths[1]).write_text("# Additional policy")
    else:
        paths = ["examples/loader.py", "examples/reader.py", "examples/writer.py"]
        (root / "examples").mkdir()
        for path in paths:
            (root / path).touch()
    partial = {
        "category": category,
        "scope": "repository",
        "location": paths[0],
        "evidence": "Reviewed first path",
        "next_action": "Preserve its interface guidance",
        "verification": "Check the first page",
    }
    write_alignment_events(root, {"summary": "Partial", "uninspected": [], "limitations": [], "findings": [partial]})
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    (finding,) = json.loads(result.stdout)["findings"]
    assert finding["location"] == ", ".join(paths)
    assert partial["evidence"] in finding["evidence"]
    assert partial["next_action"] in finding["next_action"]
    human = invoke(root, "documentation-review")
    assert human.stdout.count("agent-flow agent prompt configure") == 1
    assert all(path in human.stdout for path in paths)


def label_architecture_policy(config: Path) -> None:
    import tomlkit

    data = tomlkit.parse(config.read_text())
    data["documentation"]["docs/policy.md"]["label"] = "architecture"
    config.write_text(tomlkit.dumps(data))


def guide_and_examples_candidate(config: Path) -> Path:
    candidate = config.with_name("candidate.config")
    candidate.write_text(config.read_text() + '"guide.md"={role="guide"}\n"examples/*.py"={role="usage-example"}\n')
    return candidate


def test_documentation_label_grants_authority_only_after_configuration(review_project: Path) -> None:
    root = review_project
    (root / "docs").mkdir()
    (root / "docs/policy.md").write_text("# CLI\nReject invalid arguments.")
    add_documentation_rules(root, '[documentation]\n"docs/policy.md"={role="standard"}')
    config = root / "agent-flow.config"
    original = config.read_text()

    def canonical_section():
        result = invoke(root, "agent", "prompt", "review")
        assert result.returncode == 0, result.stderr
        return result.stdout.split("Configured canonical documents:")[1].split("- Before returning")[0]

    assert "docs/policy.md" not in canonical_section()
    alignment = invoke(root, "agent", "alignment-review")
    assert alignment.returncode == 1
    assert "label" in alignment.stderr and "[documentation]" in alignment.stderr
    recommendation = {
        "category": "missing-guidance",
        "scope": "repository",
        "location": "docs/policy.md",
        "evidence": "CLI rules lack standing authority",
        "next_action": "Add the architecture label",
        "verification": "Check alignment coverage",
    }
    write_alignment_events(
        root, {"summary": "Policy", "uninspected": [], "limitations": [], "findings": [recommendation]}
    )
    review = invoke(root, "agent", "documentation-review")
    assert recommendation in json.loads(review.stdout)["findings"]
    assert config.read_text() == original
    label_architecture_policy(config)
    section = canonical_section()
    assert "architecture" in section and "docs/policy.md" in section
    report = complete_alignment_report()
    report["coverage"] = report["coverage"][:1]
    report["documentation_coherence"]["documents"] = ["docs/policy.md"]
    write_alignment_events(root, report)
    alignment = invoke(root, "agent", "alignment-review")
    assert alignment.returncode == 0, alignment.stderr
    assert json.loads(alignment.stdout)["coverage"] == report["coverage"]


def test_documentation_legacy_scopes_share_one_migration_finding(review_project: Path) -> None:
    root = review_project
    (root / "shared.md").touch()
    add_documentation_rules(root, '[canonical_docs.shared]\npaths=["shared.md"]\n')
    for member in ("routing", "scheduler"):
        (root / member).mkdir()
        (root / member / "rules.md").touch()
        add_documentation_rules(
            root,
            f"""
[components.{member}]
path="{member}"
flavor="python-lib"
[components.{member}.canonical_docs.rules]
paths=["{member}/rules.md"]
""",
        )
    write_alignment_events(root, {"summary": "Legacy", "findings": [], "uninspected": [], "limitations": []})
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    (finding,) = json.loads(result.stdout)["findings"]
    assert finding["category"] == "migration" and finding["scope"] == "repository"
    for scope, path in [
        ("repository", "shared.md"),
        ("component:routing", "routing/rules.md"),
        ("component:scheduler", "scheduler/rules.md"),
    ]:
        assert f"{scope}: {path}" in finding["location"]
    assert invoke(root, "documentation-review").stdout.count("agent-flow agent prompt configure") == 1


def test_documentation_repair_preserves_exclusions_and_verifies_selection(review_project: Path) -> None:
    root = review_project
    (root / "vendor").mkdir()
    (root / "vendor/guide.md").touch()
    (root / "examples").mkdir()
    (root / "examples/client.py").write_text("import client")
    (root / "guide.md").write_text("# Usage")
    add_documentation_rules(root, '[documentation]\n"vendor/*.md"={exclude=true}\n')
    write_alignment_events(
        root, {"summary": "Checked", "uninspected": ["vendor/guide.md"], "limitations": [], "findings": []}
    )

    def review():
        result = invoke(root, "agent", "documentation-review")
        assert result.returncode == 0, result.stderr
        report = json.loads(result.stdout)
        assert report["exclusions"] == [{"path": "vendor/guide.md", "scope": "repository", "rule": "vendor/*.md"}]
        assert report["status"] == ("needs work" if report["findings"] else "clean")
        return report["findings"]

    (finding,) = review()
    human = invoke(root, "documentation-review")
    assert human.returncode == 0, human.stderr
    assert "Excluded repository vendor/guide.md via vendor/*.md" in human.stdout
    assert finding["category"] == "uncategorized"
    assert finding["location"] == "examples/client.py, guide.md"
    command = finding["next_action"].split(" — ")[0]
    assert command == "agent-flow agent prompt configure"
    prompt = invoke(root, *command.split()[1:])
    assert prompt.returncode == 0 and "usage-example" in prompt.stdout and "validate config --intended" in prompt.stdout
    config = root / "agent-flow.config"
    candidate = guide_and_examples_candidate(config)
    validation = invoke(root, "agent", "validate", "config", "--intended", str(candidate))
    assert validation.returncode == 0 and not json.loads(validation.stdout)["errors"], validation.stdout
    candidate.replace(config)
    for path, expected in [("client.py", True), ("MANIFEST.in", False)]:
        result = invoke(root, "agent", "docs", "map", "--changed", path)
        assert ("examples/client.py" in {row["path"] for row in json.loads(result.stdout)["entries"]}) is expected
    assert review() == []


def test_documentation_identical_globs_coalesce_within_each_scope(review_project: Path) -> None:
    root = review_project
    (root / "routing").mkdir()
    (root / "routing/guide.md").write_text("# Routing")
    add_documentation_rules(
        root,
        """
[documentation]
"routing/*.md" = {role="reference", label="behavior"}
"routing/g*.md" = {role="reference", label="behavior"}
[components.routing]
path="routing"
flavor="python-lib"
[components.routing.documentation]
"routing/guide.md" = {role="standard", label="architecture"}
""",
    )
    for args in [(), ("--changed", "routing/service.py")]:
        result = invoke(root, "agent", "docs", "map", *args)
        assert result.returncode == 0, result.stderr
        shared, local = json.loads(result.stdout)["entries"]
        assert shared["path"] == local["path"] == "routing/guide.md"
        assert shared["scope"] == "repository" and shared["label"] == "behavior"
        assert shared["rules"] == ["routing/*.md", "routing/g*.md"]
        assert local["scope"] == "component:routing" and local["label"] == "architecture"
        assert local["rules"] == ["routing/guide.md"]


def test_shared_change_selects_documented_migrations_without_leaking_component_labels(
    review_project: Path, isolated_git_config
) -> None:
    root = review_project

    def git(*args):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    git("init", "-q")
    for folder in ("routing", "other", "shared", "plans"):
        (root / folder).mkdir()
    (root / "contract.md").write_text("# Shared contract")
    (root / "plans/vehicle.md").write_text("Migrate `shared/truck.py` after adoption.")
    (root / "plans/architecture.md").write_text("[Projection](../shared/truck.py)")
    (root / "plans/other.md").write_text("Migrate `shared/truck.py.bak`.")
    add_documentation_rules(
        root,
        """
[documentation]
"contract.md"={role="reference",label="behavior"}
[components.routing]
path="routing"
flavor="python-lib"
[components.routing.documentation]
"plans/vehicle.md"={role="plan"}
"plans/architecture.md"={role="plan"}
[components.other]
path="other"
flavor="python-lib"
[components.other.documentation]
"contract.md"={role="standard",label="design"}
"plans/other.md"={role="plan"}
""",
    )
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test@example.org", "commit", "-qm", "test base")
    (root / "shared/truck.py").write_text("projection = 2")
    prompt = invoke(root, "agent", "prompt", "review")
    assert prompt.returncode == 0, prompt.stderr
    assert '"label": "behavior"' in prompt.stdout and '"label": "design"' not in prompt.stdout
    result = invoke(root, "agent", "docs", "map", "--changed", "shared/truck.py")
    entries = json.loads(result.stdout)["entries"]
    assert {row["path"] for row in entries} == {"contract.md", "plans/architecture.md", "plans/vehicle.md"}
    for row in entries:
        assert row["path"] in prompt.stdout and row["scope"] != "component:other"
        assert "shared/truck.py" in row["selection_reasons"][0]
    assert "plans/other.md" not in prompt.stdout


def test_documentation_map_overrides_and_scoped_selection(review_project: Path) -> None:
    root = review_project
    for name in ["features", "routing", "other"]:
        (root / name).mkdir()
        (root / name / "README.md").write_text("# Overview")
    (root / "features/upcoming.md").write_text("# Proposed")
    add_documentation_rules(
        root,
        """
[documentation]
"features/*.md" = { role="reference", label="behavior" }
"features/upcoming.md" = { role="plan" }
"vendor/**" = { exclude=true }
[components.routing]
path="routing"
flavor="python-lib"
[components.routing.documentation]
"routing/README.md" = { role="reference", label="architecture" }
[components.other]
path="other"
flavor="python-lib"
[components.other.documentation]
"other/README.md" = { role="guide" }
""",
    )
    result = invoke(root, "agent", "docs", "map")
    assert result.returncode == 0, result.stdout + result.stderr
    entries = {r["path"]: r for r in json.loads(result.stdout)["entries"]}
    assert entries["features/upcoming.md"]["label"] is None
    assert entries["features/README.md"]["label"] == "behavior"
    assert entries["other/README.md"]["scope"] == "component:other"
    assert entries["routing/README.md"]["scope"] == "component:routing"
    result = invoke(root, "agent", "docs", "map", "--changed", "routing/test.py")
    assert result.returncode == 0, result.stdout + result.stderr
    selected = {r["path"]: r for r in json.loads(result.stdout)["entries"]}
    assert selected["routing/README.md"]["selection_reasons"] == [
        "routing/test.py: component:routing guidance via routing/README.md"
    ]
    assert "other/README.md" not in selected
    invalid = invoke(root, "agent", "docs", "map", "--changed", "../outside.py")
    assert invalid.returncode != 0
    diagnostic = json.loads(invalid.stdout)
    assert diagnostic["schema_version"] == 1
    assert diagnostic["error"]["code"] == "documentation_map_failed"
    assert "--changed" in diagnostic["error"]["message"]


@pytest.mark.parametrize("limitations,status", [([], "clean"), (["unavailable"], "incomplete")])
def test_documentation_review_distinguishes_coverage_from_provider_failure(
    review_project: Path, limitations: list[str], status: str
) -> None:
    write_alignment_events(
        review_project, {"summary": "Checked", "findings": [], "uninspected": [], "limitations": limitations}
    )
    result = invoke(review_project, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == status
    human = invoke(review_project, "documentation-review")
    assert human.returncode == 0 and status in human.stdout
    failed = invoke(review_project, "agent", "documentation-review", REVIEW_EXIT="7")
    assert failed.returncode == 7
    assert json.loads(failed.stdout)["error"]["code"] == "documentation_review_failed"


@pytest.mark.parametrize("uninspected", [[], ["setup.md"]])
def test_inspected_ambiguity_is_distinct_from_missing_guidance_content_and_coverage(
    review_project: Path, uninspected: list[str]
) -> None:
    root = review_project
    (root / "rollout.md").write_text("Use v2 for migrated customers. Migration may begin next month.")
    (root / "guide.md").write_text("Use Python 3.9.")
    (root / "setup.md").write_text("Install the package.")
    (root / ".python-version").write_text("3.12")
    add_documentation_rules(root, '[documentation]\n"*.md"={role="guide"}\n"rollout.md"={role="plan"}')
    issues = [
        ("needs-sorting", "rollout.md", "It is unclear whether v2 applies now.", "Identify migrated customers"),
        ("missing-guidance", "rollout.md", "No retirement condition for v1.", "Ask the rollout owner"),
        ("content", "guide.md", "The runtime is 3.12.", "Update the version"),
    ]
    findings = [
        {
            "category": category,
            "scope": "repository",
            "location": path,
            "evidence": evidence,
            "next_action": action,
            "verification": f"Recheck {path} against the release requirements",
        }
        for category, path, evidence, action in issues
    ]
    write_alignment_events(
        root, {"summary": "Rollout review", "findings": findings, "limitations": [], "uninspected": uninspected}
    )
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == ("incomplete" if uninspected else "needs work")
    assert report["findings"] == findings
    assert report["limitations"] == (["Uninspected: setup.md"] if uninspected else [])
    assert {row["path"]: row["status"] for row in report["coverage"]} == {
        "rollout.md": "mapped",
        "guide.md": "mapped",
        "setup.md": "uninspected" if uninspected else "mapped",
    }
    human = invoke(root, "documentation-review")
    assert human.returncode == 0, human.stderr
    assert "rollout.md (needs-sorting)" in human.stdout and "rollout.md (missing-guidance)" in human.stdout
    assert "guide.md (content)" in human.stdout and "agent-flow agent prompt configure" not in human.stdout


def test_conflicting_globs_identify_scope_and_exact_exception_resolves_conflict(review_project: Path) -> None:
    root = review_project
    (root / "guide.md").write_text("# Instructions")
    with (root / "agent-flow.config").open("a") as out:
        out.write('[documentation]\n"*.md"={role="standard",label="testing"}\n"g*.md"={role="plan"}\n')
    failed = invoke(root, "agent", "docs", "map")
    assert failed.returncode != 0
    message = json.loads(failed.stdout)["error"]["message"]
    assert all(key in message for key in ["documentation", "guide.md", "*.md", "g*.md"])
    add_documentation_rules(root, '"guide.md"={exclude=true}\n')
    result = invoke(root, "agent", "docs", "map")
    assert result.returncode == 0
    [excluded] = [row for row in json.loads(result.stdout)["entries"] if row["path"] == "guide.md"]
    assert excluded["status"] == "excluded"
    assert excluded["label"] is None and excluded["role"] is None
    alignment = invoke(root, "agent", "alignment-review")
    assert alignment.returncode != 0 and "requires canonical guidance" in alignment.stderr


@pytest.mark.parametrize("path", ["guide.md", "external/guide.txt"])
def test_documentation_uninspected_path_prevents_clean_report(review_project: Path, path: str) -> None:
    root = review_project
    (root / "guide.md").write_text("# Setup")
    add_documentation_rules(root, '[documentation]\n"guide.md"={role="guide"}')
    write_alignment_events(root, {"summary": "Partial", "findings": [], "uninspected": [path], "limitations": []})
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "incomplete"
    assert report["limitations"] == [f"Uninspected: {path}"]
    (entry,) = report["coverage"]
    assert entry["status"] == ("uninspected" if path == "guide.md" else "mapped")
    human = invoke(root, "documentation-review")
    assert human.returncode == 0 and human.stdout.startswith("incomplete")
    assert path in human.stdout


def test_documentation_without_git_includes_hidden_project_guides(review_project: Path) -> None:
    root = review_project
    (root / ".github").mkdir()
    (root / ".github/contributing.md").write_text("[Install](install.md)")
    (root / ".guides").mkdir()
    (root / ".guides/setup.md").write_text("# Setup")
    add_documentation_rules(root, '[documentation]\n".guides/*.md"={role="guide"}')
    inventory = json.loads(invoke(root, "agent", "docs", "map").stdout)
    assert {row["path"]: row["status"] for row in inventory["entries"]} == {
        ".github/contributing.md": "unmapped",
        ".guides/setup.md": "mapped",
    }
    write_alignment_events(root, {"summary": "Checked", "findings": [], "uninspected": [], "limitations": []})
    report = json.loads(invoke(root, "agent", "documentation-review").stdout)
    assert report["status"] == "needs work"
    assert {f["category"] for f in report["findings"]} == {"uncategorized", "missing-file"}


@pytest.mark.parametrize("tracked", [False, True])
def test_documentation_reports_failed_traversal(review_project: Path, isolated_git_config, tracked: bool) -> None:
    root = review_project
    restricted = root / "restricted"
    restricted.mkdir()
    (restricted / "guide.md").touch()
    gap = "restricted/guide.md" if tracked else "restricted"
    if tracked:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", gap], cwd=root, check=True)
    (root / "overview.md").write_text("# Overview")
    add_documentation_rules(root, '[documentation]\n"overview.md"={role="guide"}')
    write_alignment_events(root, {"summary": "Checked", "findings": [], "uninspected": [], "limitations": []})
    restricted.chmod(0)
    try:
        if os.access(restricted, os.R_OK):
            pytest.skip("This account bypasses directory read permissions")
        result = invoke(root, "agent", "documentation-review")
        assert result.returncode == 0, result.stderr
        report = json.loads(result.stdout)
        assert report["status"] == "incomplete"
        assert any(gap in note for note in report["limitations"])
        assert report["coverage"] == [{"path": "overview.md", "scope": "repository", "status": "mapped"}]
        inventory = json.loads(invoke(root, "agent", "docs", "map").stdout)
        assert any(gap in note for note in inventory["limitations"])
        check = invoke(root, "agent", "validate", "docs")
        assert check.returncode == 1
        assert any(f["kind"] == "scan_error" and f["source"] == gap for f in json.loads(check.stdout)["findings"])
    finally:
        restricted.chmod(0o700)


def test_documentation_scan_error_retains_confirmed_findings(review_project: Path) -> None:
    root = review_project
    (root / "broken.py").write_bytes(b"# coding: test-unknown\n# docs/setup.md\n")
    (root / "guide.md").write_text("[Install](missing.md)")
    write_alignment_events(root, {"summary": "Checked", "findings": [], "uninspected": [], "limitations": []})
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "incomplete"
    assert "broken.py: incomplete Python comment scan" in report["limitations"]
    assert any(f["category"] == "missing-file" and "missing.md" in f["evidence"] for f in report["findings"])
    human = invoke(root, "documentation-review")
    assert human.returncode == 0 and human.stdout.startswith("incomplete")
    assert "broken.py" in human.stdout and "missing.md" in human.stdout


def test_documentation_missing_executable_reports_launch_failure(review_project: Path) -> None:
    root = review_project
    executable = root / "provider tools" / "codex"
    executable.unlink()
    message = f"configured codex command not found: {executable}"
    human = invoke(root, "documentation-review", "--agent", "codex")
    assert human.returncode != 0 and message in human.stderr
    result = invoke(root, "agent", "documentation-review", "--agent", "codex")
    assert result.returncode != 0
    error = json.loads(result.stdout)
    assert error["schema_version"] == 1
    assert error["error"]["code"] == "documentation_review_failed"
    assert message in error["error"]["message"]
    assert not (root / "provider-launched").exists()


def assert_documentation_rubric(prompt: str) -> None:
    for passage in (
        "observable behavior in present language",
        "intent and transition conditions",
        "Labels designate standing authority within scope",
        "An unlabeled standard provides context",
        "Check shipped slices against their canonical home",
        "missing external evidence for retirement conditions",
        "Keep outstanding transition conditions in the plan",
        "Compare consumer adoption evidence with the retirement threshold",
        "name what is missing and leave retirement open",
        "Check for moved or renamed guidance",
        "missing-file targets, missing-guidance questions and stale content",
    ):
        assert passage in prompt


def test_documentation_rollout_reports_only_the_missing_delivered_rule(review_project: Path) -> None:
    root = review_project
    (root / "rollout.md").write_text(
        "# Delivered\nAccept v1 and v2. Default to v2.\n# Pending\nRetire v1 after adoption."
    )
    (root / "api.md").write_text("# Versions\nAccept v1 and v2.")
    add_documentation_rules(
        root, '[documentation]\n"rollout.md"={role="plan"}\n"api.md"={role="reference",label="behavior"}'
    )
    gap = {
        "category": "missing-guidance",
        "scope": "repository",
        "location": "api.md#versions",
        "evidence": "rollout.md#delivered alone describes the v2 default. api.md#versions covers accepted versions.",
        "next_action": "Document the v2 default in api.md. Keep retirement pending consumer adoption in rollout.md.",
        "verification": "Check the default and confirm both versions remain supported.",
    }
    write_alignment_events(
        root, {"summary": "Partial rollout", "findings": [gap], "uninspected": [], "limitations": []}
    )
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    prompt = (root / "provider-prompt").read_text()
    assert_documentation_rubric(prompt)
    assert "rollout.md" in prompt and "api.md" in prompt
    report = json.loads(result.stdout)
    assert report["status"] == "needs work" and report["findings"] == [gap]
    assert {row["path"]: row["status"] for row in report["coverage"]} == {"rollout.md": "mapped", "api.md": "mapped"}


@pytest.mark.parametrize("role", ["guide", "plan"])
def test_documentation_moved_exact_entry_distinguishes_replacement_and_patterns(
    review_project: Path, role: str
) -> None:
    root = review_project
    (root / "routing").mkdir()
    original = root / "routing/setup.md"
    original.write_text("# Setup\nInstall the routing client.")
    add_documentation_rules(
        root,
        f"""
# "routing/setup.md" was moved during the rollout
[documentation]
"routing/setup.md"={{exclude=true}}
[components.routing]
path="routing"
flavor="python-lib"
[components.routing.documentation]
"routing/setup.md"={{role="{role}"}}
"routing/examples/*.py"={{role="usage-example"}}
"routing/vendor.md"={{exclude=true}}
""",
    )
    original.rename(root / "routing/install.md")
    inventory = json.loads(invoke(root, "agent", "docs", "map").stdout)
    assert inventory["limitations"] == ["Missing file: routing/setup.md"]
    check = invoke(root, "agent", "validate", "docs")
    assert check.returncode == 1
    (issue,) = json.loads(check.stdout)["findings"]
    assert issue["target"] == "routing/setup.md" and issue["blocking"]
    assert issue["source"] == "agent-flow.config"
    lines = (root / "agent-flow.config").read_text().splitlines()
    key_line = lines.index(f'"routing/setup.md"={{role="{role}"}}') + 1
    assert issue["line"] == key_line
    write_alignment_events(
        root, {"summary": "Found the moved page", "findings": [], "uninspected": [], "limitations": []}
    )
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "needs work"
    findings = {f["category"]: f for f in report["findings"]}
    assert set(findings) == {"missing-file", "uncategorized"}
    missing = findings["missing-file"]
    assert missing["location"] == f"agent-flow.config:{key_line}"
    assert missing["scope"] == "component:routing"
    assert json.loads(missing["evidence"]) == issue
    assert "replacement" in missing["next_action"]
    assert findings["uncategorized"]["location"] == "routing/install.md"
    prompt = (root / "provider-prompt").read_text()
    assert "Check for moved or renamed guidance" in prompt
    assert "routing/setup.md" in prompt and "routing/install.md" in prompt


def test_documentation_checks_incoming_links_and_groups_unmapped_files(review_project: Path) -> None:
    root = review_project
    (root / "guide.md").write_text("# New heading")
    (root / "index.md").write_text("[old](guide.md#old)\n[file](missing.md)")
    write_alignment_events(root, {"summary": "Read pages", "findings": [], "uninspected": [], "limitations": []})
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "needs work"
    assert {item["category"] for item in report["findings"]} == {"content", "uncategorized", "missing-file"}
    assert "guide.md#old" in result.stdout
    assert invoke(root, "documentation-review").stdout.count("agent-flow agent prompt configure") == 1


@pytest.mark.parametrize(
    "failure", ["none", "provider", "doc-provider", "stale", "blocked", "needs work", "incomplete", "scan"]
)
def test_implementation_requires_both_passes_on_same_checkout(
    tmp_path: Path, isolated_git_config, failure: str
) -> None:
    from fakes import StructuredReviewProvider

    root = tmp_path / "checkout"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    provider = StructuredReviewProvider(tmp_path / "tools")
    verdict = failure if failure in ("blocked", "needs work") else "ready"
    provider.complete({"readiness": verdict, "report": "Test assessment"}, returncode=7 if failure == "provider" else 0)
    if failure == "none":
        provider.complete_documentation(report="Optional advice only. Consider a shorter title.")
    else:
        provider.complete_documentation(
            inspection="incomplete" if failure == "incomplete" else "complete",
            returncode=7 if failure == "doc-provider" else 0,
        )
    configure_documentation_provider(root, provider.directory, '"README.md"={role="reference",label="architecture"}')
    (root / ".gitignore").write_text("changes/current/")
    (root / "README.md").write_text("# Contract")
    target = make_target(root)
    if failure == "stale":
        provider.change_during_review(root / "README.md", "changed")
    if failure == "scan":
        (root / "broken.py").write_bytes(b"# coding: test-unknown\n# docs/setup.md\n")
    result = invoke(root, "agent", "review", "implementation", "--target", str(target))
    assert provider.calls.read_text().splitlines() == ["launch"] * 2, result.stderr
    if failure == "doc-provider":
        assert "documentation-review failed" in result.stderr
        assert provider.lens_launches("doc-repair") == 0
    if failure == "none":
        assert result.returncode == 0, result.stderr
        assert "## Documentation" in result.stdout
        args = (provider.directory / "documentation-args").read_text().splitlines()
        assert args[args.index("--model") + 1] == "gpt-6-luna"
        assert 'model_reasoning_effort="xhigh"' in args
        assert args[args.index("--sandbox") + 1] == "read-only"
        assert result.stdout.strip().endswith("ready")
    elif failure == "scan":
        assert result.returncode == 0 and result.stdout.strip().endswith("blocked")
        assert "broken.py: incomplete Python comment scan" in result.stdout
    elif failure == "incomplete":
        assert result.returncode == 0 and result.stdout.strip().endswith("blocked")
        assert "Documentation inspection incomplete" in result.stdout
    elif failure in ("blocked", "needs work"):
        assert result.returncode == 0 and result.stdout.strip().endswith(failure)
    else:
        assert result.returncode != 0
        assert "retry" in result.stderr.lower()
    mark = invoke(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )
    assert (mark.returncode == 0) == (failure == "none"), mark.stderr


@pytest.mark.parametrize(
    "initial",
    [
        "valid",
        "ready",
        "blocked",
        "blank detail",
        "blank prose",
        "missing inspection",
        "missing evidence",
        "incomplete",
    ],
)
def test_documentation_corrections(tmp_path: Path, isolated_git_config, initial: str) -> None:
    from fakes import StructuredReviewProvider

    root = tmp_path / "checkout"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    provider = StructuredReviewProvider(tmp_path / "tools")
    provider.complete({"readiness": "ready", "report": "Checked"})
    configure_documentation_provider(root, provider.directory, '"README.md"={role="reference",label="behavior"}')
    (root / ".gitignore").write_text("changes/current/")
    (root / "README.md").write_text("Run old-command")
    target = make_target(root)
    finding = {
        "location": "README.md:1",
        "problem": "Stale example",
        "evidence": "old-command was removed",
        "correction": "Use new-command",
    }
    corrected = {
        "inspection": "complete",
        "readiness": "needs work",
        "report": "Reviewed guidance",
        "findings": [finding],
    }
    report = corrected.copy()
    if initial in ("ready", "blocked"):
        report["readiness"] = initial
    elif initial == "incomplete":
        report.update(inspection="incomplete", readiness="ready", report="Missing guide")
    elif initial == "blank detail":
        report["findings"] = [{**finding, "correction": "  "}]
    elif initial == "blank prose":
        report["report"] = " "
    elif initial == "missing inspection":
        del report["inspection"]
    elif initial == "missing evidence":
        report["findings"] = [{key: value for key, value in finding.items() if key != "evidence"}]
    provider.documentation_response(report)
    provider.complete_lens("doc-repair", corrected)
    result = invoke(root, "agent", "review", "implementation", "--target", str(target))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("blocked" if initial == "incomplete" else "needs work")
    assert all(detail in result.stdout for detail in finding.values())
    assert provider.lens_launches("doc-repair") == (0 if initial in ("valid", "incomplete") else 1)
    mark = invoke(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )
    assert mark.returncode != 0


@pytest.mark.parametrize("legacy", [True, False])
def test_documentation_verdict_repair(tmp_path: Path, isolated_git_config, legacy: bool) -> None:
    from fakes import StructuredReviewProvider

    root = tmp_path / "checkout"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    provider = StructuredReviewProvider(tmp_path / "tools")
    provider.complete({"readiness": "ready", "report": "Checked"})
    narrative = "Expected generated output. Walkthrough deferred to release."
    if legacy:
        provider.documentation_response({"inspection": "complete", "readiness": "needs work", "report": narrative})
    else:
        provider.complete_documentation(readiness="needs work", report=narrative)
    provider.complete_lens(
        "doc-repair", {"inspection": "complete", "readiness": "ready", "report": "No corrections.", "findings": []}
    )
    configure_documentation_provider(root, provider.directory, '"README.md"={role="reference",label="behavior"}')
    (root / ".gitignore").write_text("changes/current/")
    (root / "README.md").write_text("# Contract")
    target = make_target(root)
    log = tmp_path / "review.log"
    result = invoke(root, "agent", "review", "implementation", "--target", str(target), "-o", str(log))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("ready"), result.stdout
    assert provider.lens_launches("doc-repair") == 1
    assert len(provider.calls.read_text().splitlines()) == 3
    assert "requesting one repair" in result.stderr
    prompt = (provider.directory / "prompt-doc-repair").read_text()
    assert narrative in prompt
    assert "findings" in prompt.split("## Rejected report")[0]
    metadata = json.loads((root / "changes/current/documentation-pass.json").read_text())["documentation"]
    assert metadata["session_id"] == "test-doc-session"
    assert metadata["repair"]["session_id"] == "test-doc-repair-session-1"
    assert narrative in log.read_text() and "No corrections." in log.read_text()
    mark = invoke(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )
    assert mark.returncode == 0, mark.stderr


@pytest.mark.parametrize("delayed,other", [("implementation", "documentation"), ("documentation", "implementation")])
@pytest.mark.parametrize("outcome", ["ready", "timeout"])
def test_combined_review_waits_for_required_pass(
    tmp_path: Path, isolated_git_config, delayed: str, other: str, outcome: str
) -> None:
    from fakes import StructuredReviewProvider

    root = tmp_path / "checkout"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    provider = StructuredReviewProvider(tmp_path / "tools")
    provider.complete({"readiness": "ready", "report": "Checked"})
    provider.complete_documentation()
    configure_documentation_provider(root, provider.directory, '"README.md"={role="reference",label="behavior"}')
    (root / ".gitignore").write_text("changes/current/")
    (root / "README.md").write_text("# Contract")
    target = make_target(root)
    hold = provider.directory / f"hold-{delayed}"
    replied = provider.directory / "replied"
    os.mkfifo(hold)
    os.mkfifo(replied)
    receipt = root / "changes/current/documentation-pass.json"
    gate = ("--gate", "implementation-review", "--target", str(target))

    def mark():
        return invoke(root, "agent", "gate", "mark-clean", *gate, "--review-agent-id", "test-review-session")

    output = tmp_path / "combined.log"
    with hold.open("r+b", buffering=0) as release, replied.open("r+b", buffering=0) as signal:
        with (
            output.open("w") as log,
            subprocess.Popen(
                ["agent-flow", "agent", "review", "implementation", "--target", str(target)],
                cwd=root,
                stdout=log,
                stderr=subprocess.PIPE,
                text=True,
            ) as process,
        ):
            try:
                assert select.select([signal], [], [], 15)[0]
                assert signal.readline().strip() == other.encode()
                assert process.poll() is None
                assert json.loads(receipt.read_text()) == {"required": True}
                pending = mark()
                assert pending.returncode != 0 and "Missing or stale combined verdict" in pending.stderr
                assert "## Readiness" not in output.read_text()
            finally:
                release.write(f"{outcome}\n".encode())
            _, stderr = process.communicate(timeout=15)
    if outcome == "timeout":
        assert len(provider.calls.read_text().splitlines()) == 2
        assert process.returncode != 0 and delayed in stderr and "retry" in stderr
        assert "## Readiness" not in output.read_text()
        assert json.loads(receipt.read_text()) == {"required": True}
        assert mark().returncode != 0
    else:
        assert process.returncode == 0, stderr
        assert output.read_text().strip().endswith("Review agent ID: test-review-session\n## Readiness\nready")
        completed = mark()
        assert completed.returncode == 0, completed.stderr
        status = invoke(root, "agent", "gate", "status", *gate)
        assert json.loads(status.stdout)["state"] == "QUALITY_GATE_FRESH"


def test_map_selects_unmapped_checklist_only_in_its_component(review_project: Path) -> None:
    root = review_project
    (root / "scheduler").mkdir()
    (root / "rules.md").write_text("# Test cases\nCheck parity.")
    add_documentation_rules(
        root,
        """
[components.scheduler]
path="scheduler"
flavor="python-lib"
[components.scheduler.test_review]
checklist_path="rules.md"
checklist_section="Test cases"
""",
    )
    changed = "scheduler/tartu/test_scheduler.py"
    result = invoke(root, "agent", "docs", "map", "--changed", changed)
    assert result.returncode == 0, result.stderr
    (entry,) = json.loads(result.stdout)["entries"]
    assert entry["path"] == "rules.md" and entry["scope"] == "component:scheduler"
    assert entry["status"] == "unmapped" and entry["label"] is None and entry["role"] is None
    assert entry["jobs"] == ["test checklist: Test cases"]
    assert entry["selection_reasons"] == [f"{changed}: component:scheduler via test checklist: Test cases"]
    other = invoke(root, "agent", "docs", "map", "--changed", "routing/test_routes.py")
    assert json.loads(other.stdout)["entries"] == []


def test_map_selects_migrations_module_and_examples_by_change(review_project: Path) -> None:
    root = review_project
    for folder in ("scheduler", "scheduler/tartu", "scheduler/other"):
        (root / folder).mkdir()
        (root / folder / "README.md").write_text("# Constraints")
    for path in ["vehicle.md", "architecture.md", "usage.py", "guide.md", "unmapped.md"]:
        (root / path).write_text("# Guidance")
    add_documentation_rules(
        root,
        """
[documentation]
"scheduler/**/README.md" = {role="reference",label="architecture"}
"usage.py" = {role="usage-example"}
"guide.md" = {role="standard"}
[components.scheduler]
path="scheduler"
flavor="python-lib"
[components.scheduler.documentation]
"vehicle.md"={role="plan"}
"architecture.md"={role="plan"}
""",
    )

    def selected(path: str) -> set[str]:
        result = invoke(root, "agent", "docs", "map", "--changed", path)
        assert result.returncode == 0, result.stderr
        return {r["path"] for r in json.loads(result.stdout)["entries"]}

    assert selected("scheduler/tartu/test_scheduler.py") == {
        "vehicle.md",
        "architecture.md",
        "scheduler/README.md",
        "scheduler/tartu/README.md",
        "usage.py",
        "guide.md",
    }
    assert "scheduler/tartu/README.md" not in selected("scheduler/other/test_scheduler.py")
    assert "usage.py" in selected("loader.py")
    assert "usage.py" not in selected("pyproject.toml")
    assert "unmapped.md" in selected("unmapped.md")


def test_single_reviewer_protects_expanded_guide_before_launch(review_project: Path, isolated_git_config) -> None:
    root = review_project

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    git("init", "-q")
    (root / "docs").mkdir()
    guide = root / "docs/guide.md"
    guide.write_text("# Installation\nInstall the package.")
    add_documentation_rules(root, '[documentation]\n"docs/*.md"={role="guide"}')
    target = make_target(root)
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test@example.org", "commit", "-qm", "test base")
    (root / "unrelated_task.py").write_text("value = 1")
    command = ("agent", "review", "implementation", "--target", str(target))
    before = guide.read_bytes()
    rejected = invoke(root, *command, "--output", "docs/guide.md")
    assert rejected.returncode != 0 and "protected review input" in rejected.stderr
    assert guide.read_bytes() == before and not (root / "provider-launched").exists()
    accepted = invoke(root, *command, "--output", "review.log")
    assert accepted.returncode == 0, accepted.stderr
    assert "## Documentation" not in accepted.stdout
    assert "docs/guide.md" in (root / "provider-prompt").read_text()
    assert guide.read_bytes() == before


@pytest.mark.parametrize("registered", [True, False])
def test_documentation_transcript_protects_legacy_and_changed_unmapped_inputs(
    review_project: Path, isolated_git_config, registered: bool
) -> None:
    root = review_project
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    guide = root / "guide.md"
    guide.write_text("# Guide")
    if registered:
        configure_review(root, canonical_docs={"testing": {"paths": ["guide.md"]}})
    result = invoke(root, "agent", "review", "implementation", "-o", str(guide))
    assert guide.read_text() == "# Guide"
    assert result.returncode != 0 and not (root / "provider-launched").exists()


@pytest.mark.parametrize("command", ["documentation-review", "alignment-review"])
def test_standalone_transcript_preserves_combined_receipt(review_project: Path, command: str) -> None:
    root = review_project
    configure_alignment(root)
    gates = Path(json.loads(invoke(root, "agent", "paths").stdout)["gates"])
    receipt = gates.parent / "documentation-pass.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text('{"required": true}')
    result = invoke(root, command, "--output", str(receipt))
    assert receipt.read_text() == '{"required": true}'
    assert result.returncode != 0 and "protected review input" in result.stderr
    assert not (root / "provider-launched").exists()


def test_clean_standalone_documentation_review_grants_no_gate_credit(review_project: Path, isolated_git_config) -> None:
    root = review_project
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    target = make_target(root)
    add_documentation_rules(root, '[documentation]\n"target brief.md"={role="plan"}')
    write_alignment_events(root, {"summary": "Clean", "findings": [], "uninspected": [], "limitations": []})
    report = json.loads(invoke(root, "agent", "documentation-review").stdout)
    assert report["status"] == "clean"
    result = invoke(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        report["reviewer"]["session_id"],
    )
    assert result.returncode != 0 and "documentation" in result.stderr


def test_documentation_legacy_gate_needs_review_before_marking(review_project: Path, isolated_git_config) -> None:
    root = review_project
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    target = make_target(root)
    configure_review(root, canonical_docs={"testing": {"paths": [target.name]}})
    result = invoke(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-missing",
    )
    assert result.returncode != 0 and "documentation" in result.stderr


def test_documentation_fallback_preserves_component_scope(review_project: Path) -> None:
    root = review_project
    (root / "package").mkdir()
    (root / "package/notes.md").write_text("# Notes")
    add_documentation_rules(root, '[components.cli]\npath="package"\nflavor="python-lib"\n')
    write_alignment_events(root, {"summary": "Read pages", "findings": [], "uninspected": [], "limitations": []})
    result = invoke(root, "agent", "documentation-review")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["findings"][0]["scope"] == "component:cli"


def test_documentation_unavailable_base_preserves_limitations(tmp_path: Path, isolated_git_config) -> None:
    from agent_flow.config import default_config
    from agent_flow.documentation import affected

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "code.py").touch()
    report = affected(default_config(tmp_path), "test-missing")
    assert "test-missing" in report["references"]["limitations"][0]


@pytest.mark.parametrize(
    "change", ["loader.py", "pyproject.toml", "guide.md", "unrelated_task.py", "parser.py", "client/send.py"]
)
def test_documentation_change_pass_uses_code_and_incoming_link_evidence(
    tmp_path: Path, isolated_git_config, change: str
) -> None:
    from fakes import StructuredReviewProvider

    root = tmp_path / "checkout"
    root.mkdir()

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    git("init", "-q")
    provider = StructuredReviewProvider(tmp_path / "tools")
    provider.complete({"readiness": "ready", "report": "No findings."})
    provider.complete_documentation()
    configure_documentation_provider(
        root,
        provider.directory,
        """
"example.py"={role="usage-example"}
"policy.md"={role="standard", label="architecture"}
"client/README.md"={role="reference"}
""",
    )
    (root / "policy.md").write_text("The parser contract lives in `parser.py`.")
    (root / "client").mkdir()
    (root / "client/README.md").write_text("# Public interface")
    (root / "unrelated.md").write_text("[old](old-target.md)")
    (root / "guide.md").write_text("# Before")
    (root / "index.md").write_text("[before](guide.md#before)")
    (root / "example.py").write_text("from loader import load")
    target = make_target(root)
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test@example.org", "commit", "-qm", "baseline")
    (root / change).write_text("# After")
    result = invoke(root, "agent", "review", "implementation", "--target", str(target))
    assert result.returncode == 0, result.stderr
    if change in {"pyproject.toml", "unrelated_task.py"}:
        assert provider.calls.read_text().splitlines() == ["launch"]
        assert "policy.md" in provider.prompt.read_text()
    else:
        assert provider.calls.read_text().splitlines() == ["launch", "launch"]
        assert "## Documentation" in result.stdout
        prompt = (provider.directory / "documentation-prompt").read_text()
        assert_documentation_rubric(prompt)
        assert "example.py" in prompt
        assert "old-target.md" not in prompt
        provider.complete({"summary": "Complete", "findings": [], "uninspected": [], "limitations": []})
        standalone = invoke(root, "agent", "documentation-review")
        assert standalone.returncode == 0 and "old-target.md" in standalone.stdout
        if change == "guide.md":
            assert "guide.md#before" in prompt and "missing heading" in prompt


@pytest.mark.parametrize("events", ["missing", "invalid"])
def test_documentation_provider_must_deliver_valid_output(review_project: Path, events: str) -> None:
    if events == "missing":
        (review_project / "structured-events").write_text("")
    else:
        write_alignment_events(review_project, {"wrong": True})
    result = invoke(review_project, "agent", "documentation-review")
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "documentation_review_failed"
    assert invoke(review_project, "documentation-review").returncode != 0


def alignment_report() -> dict[str, object]:
    return {
        "schema_version": 1,
        "status": "blocked",
        "summary": "One configured document is missing.",
        "findings": [],
        "coverage": [
            {
                "document": "docs/policy.md",
                "status": "reviewed",
                "areas": ["CLI"],
                "evidence": "Inspected CLI errors.",
                "limitations": [],
            },
            {
                "document": "docs/unavailable.md",
                "status": "unavailable",
                "areas": [],
                "evidence": "Missing file.",
                "limitations": ["Missing document."],
            },
        ],
        "documentation_coherence": {
            "reviewer": "docs-reviewer",
            "status": "incomplete",
            "documents": ["docs/policy.md", "docs/unavailable.md"],
            "comparisons": ["CLI rules"],
            "limitations": ["Missing document."],
        },
        "test_checklist": {"path": None, "section": None, "areas": [], "limitations": []},
        "limitations": ["Tests were not run."],
    }


def complete_alignment_report(status: str = "aligned") -> dict[str, object]:
    """Return a report claiming full document coverage and a coherent documentation set."""

    report = alignment_report()
    report["status"] = status
    report["limitations"] = []
    for entry in report["coverage"]:
        entry["status"] = "reviewed"
        entry["limitations"] = []
    report["documentation_coherence"]["status"] = "coherent"
    report["documentation_coherence"]["limitations"] = []
    return report


def write_alignment_events(root: Path, report: object | None = None, provider: str = "codex") -> None:
    report = alignment_report() if report is None else report
    if provider == "codex":
        events = [
            {"type": "thread.started", "thread_id": "review-123"},
            {
                "type": "item.completed",
                "item": {"type": "command_execution", "aggregated_output": "WHOLE REPO TRANSCRIPT\n" * 1000},
            },
            {"type": "item.completed", "item": {"type": "agent_message", "text": "Progress: reading documents."}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(report)}},
            {"type": "turn.completed"},
        ]
    else:
        events = [
            {"type": "system", "subtype": "init", "session_id": "review-123"},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "WHOLE REPO TRANSCRIPT"}]}},
            {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "session_id": "review-123",
                "structured_output": report,
            },
        ]
    (root / "structured-events").write_text("".join(json.dumps(event) + "\n" for event in events))


def configure_alignment(root: Path) -> Path:
    document = root / "docs" / "policy.md"
    document.parent.mkdir()
    document.write_text("# Policy\nCLI errors must be actionable.\n")
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["canonical_docs"] = {"policy": {"paths": ["docs/policy.md", "docs/unavailable.md"]}}
    write_config_text(root / "agent-flow.config", data)
    return document


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("mode", ["implement", "clarify", "configure", "review", "logged-review", "alignment"])
def test_user_provider_environment_defaults_reach_every_launch(
    review_project: Path, monkeypatch: pytest.MonkeyPatch, provider: str, mode: str
) -> None:
    root = review_project
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    settings = Path(os.environ["AGENT_FLOW_USER_CONFIG"])
    settings.write_text(
        '[adapters.codex.env]\nCODEX_HOME = "~/$HOME/codex home"\nAGENT_FLOW_TEST_PROVIDER = "codex"\n'
        '[adapters.claude.env]\nCLAUDE_CONFIG_DIR = "~/${HOME}/claude home"\nAGENT_FLOW_TEST_PROVIDER = "claude"\n'
    )
    original = settings.read_bytes()
    if mode in {"implement", "clarify", "configure"}:
        data = tomllib.loads((root / "agent-flow.config").read_text())
        data.setdefault("workflow", {})["start_launches_agent"] = True
        write_config_text(root / "agent-flow.config", data)
        args = [mode, "--provider", provider]
        if mode == "implement":
            args.append("Use my personal home")
    elif mode == "alignment":
        configure_alignment(root)
        write_alignment_events(root, provider=provider)
        args = ["agent", "review", "alignment", "--agent", provider]
    else:
        args = ["agent", "review", "implementation", "--agent", provider, "--target", str(make_target(root))]
        if mode == "logged-review":
            args.extend(["-o", str(root / "review.log")])

    result = invoke(root, *args)

    assert result.returncode == 0, result.stderr
    expected = ["~/$HOME/codex home", "", "codex"] if provider == "codex" else ["", "~/${HOME}/claude home", "claude"]
    assert (root / "provider-environment").read_text().splitlines() == expected
    assert settings.read_bytes() == original
    assert "AGENT_FLOW_TEST_PROVIDER" not in os.environ


@pytest.mark.parametrize("provider,variable", [("codex", "CODEX_HOME"), ("claude", "CLAUDE_CONFIG_DIR")])
@pytest.mark.parametrize("value", ["/inherited/home", ""])
def test_inherited_provider_home_wins_even_when_empty(
    review_project: Path, monkeypatch: pytest.MonkeyPatch, provider: str, variable: str, value: str
) -> None:
    Path(os.environ["AGENT_FLOW_USER_CONFIG"]).write_text(f'[adapters.{provider}.env]\n{variable} = "/default/home"\n')
    monkeypatch.setenv(variable, value)
    result = invoke(
        review_project,
        "agent",
        "review",
        "implementation",
        "--agent",
        provider,
        "--target",
        str(make_target(review_project)),
    )
    assert result.returncode == 0, result.stderr
    captured = (review_project / "provider-environment").read_text().splitlines()
    assert captured[0 if provider == "codex" else 1] == value


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ("adapters = []", "invalid adapters table"),
        ("[adapters.codex]\nenv = []", "invalid adapters.codex.env table"),
        ("[adapters.codex.env]\nCODEX_HOME = 3", "invalid environment entry"),
        ('[adapters.codex.env]\n"BAD=NAME" = "value"', "invalid environment entry"),
        ('[adapters.codex.env]\nCODEX_HOME = "bad\\u0000value"', "invalid environment entry"),
    ],
)
def test_invalid_provider_settings_identify_the_problem_and_file(content: str, problem: str) -> None:
    settings = Path(os.environ["AGENT_FLOW_USER_CONFIG"])
    settings.write_text(content)
    with pytest.raises(ValueError) as error:
        load_user_settings()
    assert problem in str(error.value)
    assert str(settings) in str(error.value)


@pytest.mark.parametrize("mode", ["review", "implement", "alignment"])
def test_invalid_user_settings_prevent_launch_with_clear_error(review_project: Path, mode: str) -> None:
    root = review_project
    settings = Path(os.environ["AGENT_FLOW_USER_CONFIG"])
    settings.write_text("[broken")
    if mode == "implement":
        data = tomllib.loads((root / "agent-flow.config").read_text())
        data.setdefault("workflow", {})["start_launches_agent"] = True
        write_config_text(root / "agent-flow.config", data)
        args = ["implement", "Check settings"]
    elif mode == "alignment":
        configure_alignment(root)
        args = ["agent", "review", "alignment"]
    else:
        args = ["agent", "review", "implementation", "--target", str(make_target(root)), "-o", str(root / "review.log")]
    result = invoke(root, *args)
    assert result.returncode != 0
    assert str(settings) in result.stderr
    assert "Traceback" not in result.stderr
    assert not (root / "provider-launched").exists()
    assert not (root / "review.log").exists()


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("command", ALIGNMENT_COMMANDS)
def test_alignment_review_covers_repository_without_active_change(
    review_project: Path, provider: str, command: tuple[str, ...]
) -> None:
    root = review_project
    configure_alignment(root)
    write_alignment_events(root, provider=provider)
    nested = root / "nested"
    nested.mkdir()
    result = invoke(root, *command, "--agent", provider, "-o", "alignment.log", cwd=nested)
    assert result.returncode == 0, result.stderr
    transcript = (nested / "alignment.log").read_text()
    assert "WHOLE REPO TRANSCRIPT" in transcript and "provider diagnostic" in transcript
    assert "WHOLE REPO TRANSCRIPT" not in result.stdout + result.stderr
    assert "provider diagnostic" not in result.stdout + result.stderr
    if command[0] == "agent":
        report = json.loads(result.stdout)
        assert report["status"] == "blocked"
        assert report["reviewer"]["session_id"] == "review-123"
        assert report["documentation_coherence"]["reviewer"] == "docs-reviewer"
    else:
        assert result.stdout.startswith("Alignment: blocked")
        assert "Documentation coherence: incomplete" in result.stdout
        assert len(result.stdout.splitlines()) < 15
    assert (root / "provider-cwd").read_text().strip() == str(root.resolve())
    assert f"provider={provider}" in result.stderr
    args = (root / "provider-args").read_text().splitlines()
    assert ("--sandbox" in args and "read-only" in args) if provider == "codex" else "plan" in args
    if provider == "codex":
        assert args[:-3] == [
            "exec",
            "--ephemeral",
            "--sandbox",
            "read-only",
            "--model",
            "gpt-6.2-sol",
            "-c",
            'model_reasoning_effort="high"',
            "-c",
            "agents.enabled=true",
            "-c",
            'agents.default_subagent_model="gpt-6.2-sol"',
            "-c",
            'agents.default_subagent_reasoning_effort="high"',
        ]
        assert args[-3:-1] == ["--json", "--output-schema"]
        assert not Path(args[-1]).exists()
    else:
        assert args[-2] == "--json-schema"
        assert json.loads(args[-1])["properties"]["status"]["enum"] == ["aligned", "needs work", "blocked"]
    authority = invoke(root, "agent", "prompt", "alignment-review")
    assert authority.returncode == 0, authority.stderr
    prompt = (root / "provider-prompt").read_text()
    assert prompt.startswith(authority.stdout.rstrip())
    assert "docs/policy.md" in prompt and "docs/unavailable.md" in prompt
    assert "Review: alignment-review" in prompt
    assert "Gate:" not in prompt
    assert "Documentation reviewer: model `gpt-6.2-sol`, reasoning effort `high`" in prompt
    assert "Repository-alignment reviewer: model `gpt-6.2-sol`, reasoning effort `high`" in prompt
    assert "Do not edit files" in prompt
    assert "Always launch one dedicated read-only documentation coherence sub-agent" in prompt
    assert not (root / "changes" / "current" / "CHANGE.md").exists()
    assert not list((root / "changes" / "current" / "gates").glob("*.json"))


@pytest.mark.parametrize("command", ALIGNMENT_COMMANDS)
def test_alignment_review_requires_configured_docs_before_opening_log(
    review_project: Path, command: tuple[str, ...]
) -> None:
    root = review_project
    log = root / "review.log"
    log.write_text("previous review")
    result = invoke(root, *command, "-o", str(log))
    assert result.returncode == 1
    assert "label" in result.stderr and "[documentation]" in result.stderr
    assert log.read_text() == "previous review"
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize("input_name", ["config", "document", "missing-document", "active-brief", "checklist"])
def test_alignment_log_cannot_overwrite_review_inputs(review_project: Path, input_name: str) -> None:
    root = review_project
    document = configure_alignment(root)
    active = root / "changes" / "current" / "CHANGE.md"
    active.write_text("# Active brief\n")
    checklist = root / "docs" / "test-checklist.md"
    checklist.write_text("# Test checklist\n- Test observable behavior.\n")
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["test_review"] = {"checklist_path": "docs/test-checklist.md"}
    write_config_text(root / "agent-flow.config", data)
    inputs = {
        "config": root / "agent-flow.config",
        "document": document,
        "missing-document": root / "docs" / "unavailable.md",
        "active-brief": active,
        "checklist": checklist,
    }
    target = inputs[input_name]
    before = target.read_bytes() if target.exists() else None
    result = invoke(root, "agent", "alignment-review", "-o", str(target))
    assert result.returncode != 0
    assert "protected review input" in result.stderr
    assert (target.read_bytes() if target.exists() else None) == before
    assert not (root / "provider-launched").exists()


def test_alignment_review_uses_default_provider_and_package_prompt(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["review"]["provider"] = "claude"
    write_alignment_events(root, provider="claude")
    write_config_text(root / "agent-flow.config", data)
    result = invoke(root, "alignment-review")
    assert result.returncode == 0, result.stderr
    assert "provider=claude" in result.stderr
    assert (root / "provider-prompt").read_text().startswith("You are reviewing the whole repository")


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_verbose_alignment_keeps_stdout_machine_readable(review_project: Path, provider: str) -> None:
    configure_alignment(review_project)
    write_alignment_events(review_project, provider=provider)
    result = invoke(review_project, "agent", "alignment-review", "--agent", provider, "--verbose")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "blocked"
    assert "WHOLE REPO TRANSCRIPT" in result.stderr
    assert "provider diagnostic" in result.stderr


@pytest.mark.parametrize(
    ("provider", "failure"),
    [
        ("codex", "malformed"),
        ("codex", "missing-result"),
        ("claude", "missing-result"),
        ("codex", "wrong-schema"),
        ("codex", "false-aligned"),
        ("codex", "wrong-inventory"),
        ("codex", "provider-failure"),
    ],
)
def test_agent_alignment_returns_json_errors_without_transcript(
    review_project: Path, provider: str, failure: str
) -> None:
    root = review_project
    configure_alignment(root)
    report = alignment_report()
    if failure == "wrong-schema":
        report["findings"] = "not an array"
    elif failure == "false-aligned":
        report["status"] = "aligned"
    elif failure == "wrong-inventory":
        report["coverage"] = []
    write_alignment_events(root, report, provider)
    if failure == "malformed":
        (root / "structured-events").write_text("not JSON\n")
    elif failure == "missing-result":
        (root / "structured-events").write_text('{"type":"tool","text":"WHOLE REPO TRANSCRIPT"}\n')
    result = invoke(
        root,
        "agent",
        "alignment-review",
        "--agent",
        provider,
        REVIEW_EXIT="7" if failure == "provider-failure" else "0",
    )
    assert result.returncode == (7 if failure == "provider-failure" else 1)
    error = json.loads(result.stdout)
    assert error["schema_version"] == 1
    assert error["error"]["code"] == "alignment_review_failed"
    assert "status" not in error
    assert "WHOLE REPO TRANSCRIPT" not in result.stdout + result.stderr
    assert (root / "provider-finished").exists()


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_alignment_report_with_contradictory_status_is_repaired_once(review_project: Path, provider: str) -> None:
    root = review_project
    configure_alignment(root)
    contradictory = alignment_report()
    contradictory["status"] = "aligned"
    write_alignment_events(root, alignment_report(), provider)
    (root / "structured-events").rename(root / "repaired-events")
    write_alignment_events(root, contradictory, provider)
    transcript = root.parent / f"{root.name}-alignment.log"

    result = invoke(root, "agent", "alignment-review", "--agent", provider, "-o", str(transcript))

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "blocked"
    violations = report["reviewer"]["repair"]["violations"]
    assert "missing canonical document prevents aligned: docs/unavailable.md" in violations
    repair_prompt = (root / "provider-prompt").read_text()
    assert "agent-flow rejected your alignment report" in repair_prompt
    assert "- missing canonical document prevents aligned: docs/unavailable.md" in repair_prompt
    assert "Review: alignment-review" in repair_prompt
    assert transcript.read_text().count("WHOLE REPO TRANSCRIPT") >= 2


def test_alignment_human_report_shows_findings_and_coverage_limits(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    report = alignment_report()
    report["status"] = "needs work"
    report["findings"] = [
        {
            "category": "documentation",
            "severity": "high",
            "title": "Conflicting rules",
            "rule": "Both rules apply to CLI errors",
            "document_locations": ["docs/policy.md:3", "docs/unavailable.md:4"],
            "repository_locations": [],
            "expected": "One rule",
            "observed": "The rules conflict.",
            "evidence": "Both apply to every CLI error.",
            "correction": "Clarify the required behavior.",
        }
    ]
    write_alignment_events(root, report)
    result = invoke(root, "alignment-review")
    assert result.returncode == 0, result.stderr
    assert "Alignment: needs work" in result.stdout
    assert "[high] Conflicting rules" in result.stdout
    assert "docs/policy.md:3; docs/unavailable.md:4" in result.stdout
    assert "Next: Clarify the required behavior." in result.stdout
    assert "Coverage: 1/2 documents" in result.stdout
    assert "Limitation: Tests were not run." in result.stdout
    assert len(result.stdout.splitlines()) < 20


@pytest.mark.parametrize("status", ["aligned", "blocked"])
def test_alignment_validates_complete_coherent_report_status(review_project: Path, status: str) -> None:
    root = review_project
    configure_alignment(root)
    (root / "docs/unavailable.md").write_text("# More policy\nCLI errors must be clear.\n")
    report = complete_alignment_report(status)
    report["summary"] = "All configured rules were reviewed."
    write_alignment_events(root, report)
    result = invoke(root, "agent", "alignment-review")
    if status == "aligned":
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["status"] == "aligned"
    else:
        assert result.returncode == 1
        assert "blocked requires incomplete verification" in json.loads(result.stdout)["error"]["message"]


def test_alignment_rejects_false_complete_coverage_of_missing_document(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    report = complete_alignment_report()
    write_alignment_events(root, report)
    result = invoke(root, "agent", "alignment-review")
    assert result.returncode == 1
    assert "missing canonical document" in json.loads(result.stdout)["error"]["message"]


def test_alignment_allows_empty_evidence_when_independent_review_is_unavailable(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    report = alignment_report()
    report["documentation_coherence"].update(
        reviewer=None, comparisons=[], limitations=["Documentation reviewer unavailable."]
    )
    for entry in report["coverage"]:
        entry.update(status="partial", evidence="", limitations=["Review not completed."])
    write_alignment_events(root, report)

    result = invoke(root, "agent", "alignment-review")

    assert result.returncode == 0, result.stderr
    received = json.loads(result.stdout)
    assert received["status"] == "blocked"
    assert received["documentation_coherence"]["comparisons"] == []
    assert received["documentation_coherence"]["reviewer"] is None
    assert all(not entry["evidence"] for entry in received["coverage"])
    prompt = (root / "provider-prompt").read_text()
    assert "For an incomplete pass, leave unproduced evidence or comparisons empty and explain the limitation" in prompt


@pytest.mark.parametrize("gap", ["comparisons", "blank-comparison", "checklist-items", "document-evidence"])
def test_alignment_rejects_empty_completion_evidence(review_project: Path, gap: str) -> None:
    root = review_project
    configure_alignment(root)
    (root / "docs/unavailable.md").write_text("# Policy\nErrors must be clear.\n")
    report = complete_alignment_report()
    if gap in {"comparisons", "blank-comparison"}:
        report["documentation_coherence"]["comparisons"] = [] if gap == "comparisons" else ["   "]
    elif gap == "document-evidence":
        report["coverage"][0]["evidence"] = "   "
    else:
        data = tomllib.loads((root / "agent-flow.config").read_text())
        data["test_review"] = {"checklist_path": "docs/policy.md"}
        write_config_text(root / "agent-flow.config", data)
        report["test_checklist"] = {
            "path": "docs/policy.md",
            "section": None,
            "areas": [{"area": "tests", "checked_items": [], "evidence": "", "not_applicable": [], "unverified": []}],
            "limitations": [],
        }
    write_alignment_events(root, report)
    result = invoke(root, "agent", "alignment-review")
    assert result.returncode == 1
    assert "complete independent documentation and checklist coverage" in json.loads(result.stdout)["error"]["message"]


@pytest.mark.parametrize("accounting", ["checked_items", "not_applicable"])
def test_alignment_accepts_completed_checklist_evidence(review_project: Path, accounting: str) -> None:
    root = review_project
    configure_alignment(root)
    (root / "docs/unavailable.md").write_text("# Policy\nErrors must be clear.\n")
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["test_review"] = {"checklist_path": "docs/policy.md"}
    write_config_text(root / "agent-flow.config", data)
    report = complete_alignment_report()
    area = {
        "area": "tests",
        "checked_items": [],
        "evidence": "tests/test_cli.py reviewed, or no tests found in the repository inventory.",
        "not_applicable": [],
        "unverified": [],
    }
    area[accounting] = [
        "CLI scenarios exercise the subprocess boundary."
        if accounting == "checked_items"
        else "No test scenarios exist; scenario requirements do not apply."
    ]
    report["test_checklist"] = {
        "path": "docs/policy.md",
        "section": None,
        "areas": [area],
        "limitations": [],
    }
    write_alignment_events(root, report)
    result = invoke(root, "agent", "alignment-review")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "aligned"


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("command", [("alignment-review",), ("agent", "alignment-review")])
@pytest.mark.parametrize("verbose", [False, True])
def test_alignment_failure_diagnostics_are_opt_in(
    review_project: Path, provider: str, command: tuple[str, ...], verbose: bool
) -> None:
    root = review_project
    configure_alignment(root)
    write_alignment_events(root, provider=provider)
    args = [*command, "--agent", provider, "-o", "failure.log"]
    if verbose:
        args.append("--verbose")
    result = invoke(root, *args, REVIEW_EXIT="7")
    assert result.returncode == 7
    if command[0] == "agent":
        assert "status 7" in json.loads(result.stdout)["error"]["message"]
        assert "provider diagnostic" not in result.stdout
    else:
        assert result.stdout == ""
    assert ("provider diagnostic" in result.stderr) == verbose
    log = (root / "failure.log").read_text()
    assert "provider diagnostic" in log and "WHOLE REPO TRANSCRIPT" in log
    assert (root / "provider-finished").exists()


def test_alignment_rejects_claude_schema_override_before_launch(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["adapters"]["claude"]["args"] = ["--json-schema", "{}"]
    write_config_text(root / "agent-flow.config", data)
    result = invoke(root, "agent", "alignment-review", "--agent", "claude")
    assert result.returncode == 1
    assert "conflicts" in json.loads(result.stdout)["error"]["message"]
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("exit_code", [0, 7])
def test_alignment_transcript_failure_drains_provider_and_keeps_machine_error(
    review_project: Path, provider: str, exit_code: int
) -> None:
    root = review_project
    configure_alignment(root)
    write_alignment_events(root, provider=provider)
    driver = root / "alignment_log_driver.py"
    driver.write_text("""import sys
from pathlib import Path
import agent_flow.cli as cli
from agent_flow.adapters.structured_review import SubprocessStructuredReviewAdapter
class FailingWriter:
    def __init__(self, path, append=False):
        self.file = path.open("ab" if append else "wb")
    def write(self, chunk):
        self.file.write(chunk[:10])
        raise OSError("fake disk full")
    def flush(self):
        self.file.flush()
    def close(self):
        self.file.close()
cli.cli(obj=cli.CliAdapters(structured_review=SubprocessStructuredReviewAdapter(log_opener=FailingWriter)))
""")
    result = subprocess.run(
        [sys.executable, str(driver), "agent", "alignment-review", "--agent", provider, "-o", "partial.log"],
        cwd=root,
        env={**os.environ, "REVIEW_EXIT": str(exit_code)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == (exit_code or 1)
    error = json.loads(result.stdout)["error"]["message"]
    assert ("status 7" if exit_code else "fake disk full") in error
    assert (root / "provider-finished").exists()
    assert 0 < (root / "partial.log").stat().st_size < (root / "structured-events").stat().st_size


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_alignment_native_failure_is_not_a_successful_report(review_project: Path, provider: str) -> None:
    root = review_project
    configure_alignment(root)
    write_alignment_events(root, provider=provider)
    event_path = root / "structured-events"
    if provider == "codex":
        event_path.write_text(event_path.read_text() + '{"type":"turn.failed"}\n')
    else:
        events = [json.loads(line) for line in event_path.read_text().splitlines()]
        events[-1]["is_error"] = True
        event_path.write_text("".join(json.dumps(event) + "\n" for event in events))
    result = invoke(root, "agent", "alignment-review", "--agent", provider)
    assert result.returncode == 1
    assert "failed" in json.loads(result.stdout)["error"]["message"]


def test_global_alignment_review_entrypoint(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    result = subprocess.run(
        ["agent-flow", "alignment-review", "--agent", "codex"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "provider=codex" in result.stderr
    assert "Review: alignment-review" in (root / "provider-prompt").read_text()


@pytest.mark.parametrize("section", [None, "Behavior"])
def test_alignment_applies_test_checklist_to_unchanged_tests(review_project: Path, section: str | None) -> None:
    root = review_project
    configure_alignment(root)
    checklist = root / "docs" / "test-checklist.md"
    checklist.write_text("# Checklist\n## Behavior\n- Test observable outcomes.\n## Style\n- Keep fixtures small.\n")
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["test_review"] = {"checklist_path": "docs/test-checklist.md"}
    if section is not None:
        data["test_review"]["checklist_section"] = section
    write_config_text(root / "agent-flow.config", data)
    report = alignment_report()
    report["test_checklist"] = {
        "path": "docs/test-checklist.md",
        "section": section,
        "areas": [
            {
                "area": "tests",
                "checked_items": ["Behavior"],
                "evidence": "Read tests.",
                "not_applicable": [],
                "unverified": [],
            }
        ],
        "limitations": [],
    }
    write_alignment_events(root, report)
    result = invoke(root, "agent", "alignment-review")
    assert result.returncode == 0, result.stderr
    prompt = (root / "provider-prompt").read_text()
    assert "Checklist file: `docs/test-checklist.md`" in prompt
    assert "including unchanged tests" in prompt
    if section is None:
        assert "Apply the entire checklist file" in prompt
        assert "Checklist section:" not in prompt
    else:
        assert "Checklist section: `Behavior`" in prompt
        assert "Apply only the configured section and its nested content" in prompt


def test_alignment_rejects_missing_checklist_before_opening_log(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["test_review"] = {"checklist_path": "docs/missing-checklist.md"}
    write_config_text(root / "agent-flow.config", data)
    log = root / "review.log"
    log.write_text("previous review")
    result = invoke(root, "alignment-review", "-o", str(log))
    assert result.returncode == 1
    assert "test_review_checklist_missing" in result.stderr
    assert log.read_text() == "previous review"
    assert not (root / "provider-launched").exists()


def test_alignment_ignores_former_override_and_keeps_quality_gate_policy_separate(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["alignment_review"] = {"model": "alignment model", "effort": "medium"}
    write_config_text(root / "agent-flow.config", data)
    assert invoke(root, "alignment-review", AGENT_FLOW_CODEX_ALIGNMENT_REVIEW="gpt-6-astra:high").returncode == 0
    alignment_args = (root / "provider-args").read_text().splitlines()
    assert "gpt-6.2-sol" in alignment_args
    assert 'model_reasoning_effort="high"' in alignment_args
    assert 'agents.default_subagent_model="gpt-6.2-sol"' in alignment_args
    assert 'agents.default_subagent_reasoning_effort="high"' in alignment_args
    assert invoke(root, "agent", "review", "implementation").returncode == 0
    gate_args = (root / "provider-args").read_text().splitlines()
    assert "gpt-6-luna" in gate_args
    assert 'model_reasoning_effort="xhigh"' in gate_args
    assert not any("agents." in arg for arg in gate_args)


def test_documentation_coherence_prompt_serves_an_isolated_complete_doc_contract(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["canonical_docs"]["workflow"] = {"paths": ["docs/workflow.md"]}
    write_config_text(root / "agent-flow.config", data)
    (root / "docs/workflow.md").write_text("# Workflow\nCLI errors are optional.\n")
    result = invoke(root, "agent", "prompt", "review-docs")
    assert result.returncode == 0, result.stderr
    prompt = result.stdout
    for path in ("docs/policy.md", "docs/unavailable.md", "docs/workflow.md"):
        assert f"`{path}`" in prompt
    assert "Read every listed document." in prompt
    assert (
        "Do not use implementation, tests, Git diffs, Change Briefs, or unconfigured documents to settle documentation meaning"
        in prompt
    )
    assert not (root / "provider-launched").exists()


def test_documentation_coherence_contract_ignores_retired_templates(review_project: Path) -> None:
    root = review_project
    configure_alignment(root)
    override = root / ".agent-flow/templates/prompts/review-docs.md.j2"
    override.parent.mkdir(parents=True)
    override.write_text("Documentation only: {{ canonical_docs.policy.paths | join(', ') }}\n")
    served = invoke(root, "agent", "prompt", "review-docs")
    assert served.returncode == 0, served.stderr
    assert "Documentation only:" not in served.stdout
    assert "docs/policy.md" in served.stdout
    assert invoke(root, "alignment-review").returncode == 0
    parent_prompt = (root / "provider-prompt").read_text()
    assert "canned contract from `agent-flow agent prompt review-docs`" in parent_prompt


@pytest.mark.parametrize(
    "key", ["agents", "agents.enabled", "agents.default_subagent_model", "agents.default_subagent_reasoning_effort"]
)
def test_alignment_rejects_conflicting_delegation_arguments(review_project: Path, key: str) -> None:
    root = review_project
    configure_alignment(root)
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["adapters"]["codex"]["args"] = ["-c", f'{key}="override"']
    write_config_text(root / "agent-flow.config", data)
    log = root / "review.log"
    log.write_text("previous review")
    result = invoke(root, "alignment-review", "-o", str(log))
    assert result.returncode == 1
    assert "conflicts with the review invocation" in result.stderr
    assert "AGENT_FLOW_CODEX_*" in result.stderr
    assert log.read_text() == "previous review"
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("legacy", [False, True])
def test_implementation_review_uses_explicit_objective_without_replacing_current_brief(
    review_project: Path, provider: str, legacy: bool
) -> None:
    root = review_project
    project = Project.discover(root)
    brief = project.new_change("unrelated-managed-change").path
    brief_provider(root)
    review = invoke(root, "agent", "review", "brief", "--target", str(brief), "--agent", "codex")
    assert review.returncode == 0, review.stderr
    approval = review.stdout.split("Review agent ID: ")[1].splitlines()[0]
    marked = invoke(root, "agent", "gate", "mark-clean", "--target", str(brief), "--review-agent-id", approval)
    assert marked.returncode == 0, marked.stderr
    project.implement(brief.stem)
    configure_review(root)
    current = project.config.paths.current
    before = {path: path.read_bytes() for path in current.rglob("*") if path.is_file()}
    target = root / "Ad hoc objective.md"
    target.write_text("# Objective\n\nFix the separate frobnicator.\n")

    result = invoke(root, *review_command("implementation", legacy), "--target", str(target), "--agent", provider)

    assert result.returncode == 0, result.stderr
    prompt = (root / "provider-prompt").read_text()
    assert "Target: Ad hoc objective.md" in prompt
    assert "In the workbook identify" not in prompt
    assert (
        "An explicit `Target` in the review invocation is the contract, even when a current Change Brief exists"
        in prompt
    )
    assert "Without an explicit target, use the current Change Brief" in prompt
    assert {path: path.read_bytes() for path in current.rglob("*") if path.is_file()} == before
    assert target.read_text() == "# Objective\n\nFix the separate frobnicator.\n"


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("gate", ["brief", "implementation"])
@pytest.mark.parametrize("legacy", [False, True])
def test_review_entrypoints_preserve_prompt_workspace_output_and_gate_state(
    review_project: Path, provider: str, gate: str, legacy: bool
) -> None:
    root = review_project
    target = make_target(root)
    nested = root / "nested caller"
    nested.mkdir()
    output = nested / "new logs" / "review transcript.log"
    command = review_command(gate, legacy)
    if gate == "brief":
        pair = brief_provider(root, provider)
    result = invoke(
        root, *command, "--target", str(target), "--agent", provider, "-o", "new logs/review transcript.log", cwd=nested
    )

    assert result.returncode == 0, result.stderr
    if gate == "brief":
        assert pair.cwd.read_text().strip() == str(root.resolve())
        assert result.stdout.count("## Readiness") == 1
        for role in ("general", "feasibility"):
            assert f"Checked {role}" in result.stdout and f"Checked {role}" in output.read_text()
            prompt = (pair.directory / f"prompt-{role}").read_text()
            assert "Target: target brief.md" in prompt
            assert "Gate: brief-review" in prompt
            assert "Never require proof" in prompt
            assert ("independent execution feasibility reviewer" in prompt) == (role == "feasibility")
            args = (pair.directory / f"args-{role}").read_text().splitlines()
            assert ("read-only" if provider == "codex" else "plan") in args
        assert "provider diagnostic" in output.read_text()
        assert not list((root / "changes/current/gates").glob("*.json"))
        return
    assert output.read_text() == result.stdout
    for text in (
        "session-id: review-123",
        "progress: inspecting workspace",
        "provider diagnostic",
        "review findings: complete",
    ):
        assert text in output.read_text()
    assert str(output.resolve()) in result.stderr
    assert f"provider={provider}" in result.stderr
    assert (root / "provider-cwd").read_text().strip() == str(root.resolve())
    prompt = (root / "provider-prompt").read_text()
    authority = invoke(root, "agent", "prompt", "review-brief" if gate == "brief" else "review")
    assert prompt.startswith(authority.stdout.rstrip())
    assert f"Gate: {gate}-review" in prompt
    assert "Target: target brief.md" in prompt
    args = (root / "provider-args").read_text().splitlines()
    if provider == "codex":
        assert args == [
            "exec",
            "--ephemeral",
            "--sandbox",
            "read-only",
            "--model",
            "gpt-6-luna",
            "-c",
            'model_reasoning_effort="xhigh"',
        ]
    else:
        assert args == [
            "--print",
            "--permission-mode",
            "plan",
            "--output-format",
            "stream-json",
            "--verbose",
            "--model",
            "claude review model",
        ]
    assert not list((root / "changes" / "current" / "gates").glob("*.json"))


def test_sync_refreshes_codex_policy_and_preserves_provider_and_adapter_choices(review_project: Path) -> None:
    root = review_project
    configure_review(
        root,
        review={
            "provider": "claude",
            "codex": {"model": "codex dedicated", "effort": "max"},
            "claude": {"model": "claude dedicated", "effort": "high"},
        },
    )
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["adapters"]["codex"]["args"] = ["--profile", "review team", "-c", 'features.example="literal value"']
    data["adapters"]["claude"]["args"] = ["--settings", "settings with spaces.json"]
    write_config_text(root / "agent-flow.config", data)
    validation = invoke(root, "agent", "validate", "config", "--intended", str(root / "agent-flow.config"))
    assert json.loads(validation.stdout)["ok"], validation.stdout
    for _ in range(2):
        result = invoke(root, "sync")
        assert result.returncode == 0, result.stderr
        saved = tomllib.loads((root / "agent-flow.config").read_text())
        assert saved["review"] == {key: value for key, value in data["review"].items() if key != "codex"}
        for provider in ("codex", "claude"):
            assert saved["adapters"][provider] == data["adapters"][provider]
    before = (root / "agent-flow.config").read_bytes()
    result = invoke(root, "agent", "review", "implementation")
    assert result.returncode == 0
    args = (root / "provider-args").read_text().splitlines()
    assert args[:2] == ["--settings", "settings with spaces.json"]
    assert args[-4:] == ["--model", "claude dedicated", "--effort", "high"]
    result = invoke(root, "agent", "review", "implementation", "--agent", "codex")
    assert result.returncode == 0
    args = (root / "provider-args").read_text().splitlines()
    assert args[:5] == ["exec", "--profile", "review team", "-c", 'features.example="literal value"']
    assert args[-4:] == ["--model", REVIEW.model, "-c", f'model_reasoning_effort="{REVIEW.effort}"']
    assert (root / "agent-flow.config").read_bytes() == before


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("output", [False, True])
def test_review_failure_keeps_exact_exit_code_and_partial_output(
    review_project: Path, provider: str, output: bool
) -> None:
    root = review_project
    log = root / "review.log"
    log.write_text("old transcript")
    result = invoke(
        root,
        "agent",
        "review",
        "implementation",
        "--agent",
        provider,
        *(["--output", str(log)] if output else []),
        REVIEW_EXIT="7",
    )
    assert result.returncode == 7
    assert "provider diagnostic" in result.stdout + result.stderr
    assert "session-id: review-123" in result.stdout
    assert "exited with status 7" in result.stderr
    assert (root / "provider-finished").exists()
    assert log.read_text() == (result.stdout if output else "old transcript")


@pytest.mark.parametrize(
    "scenario",
    [
        "missing-target",
        "brief-without-target",
        "outside-target",
        "missing-claude-model",
        "invalid-effort",
        "invalid-agent",
    ],
)
def test_invalid_inputs_preserve_existing_log_and_do_not_launch(review_project: Path, scenario: str) -> None:
    root = review_project
    data = tomllib.loads((root / "agent-flow.config").read_text())
    command = ["agent", "review", "implementation"]
    if scenario == "missing-target":
        command = ["agent", "review", "brief", "--target", "missing.md"]
    elif scenario == "brief-without-target":
        command = ["agent", "review", "brief"]
    elif scenario == "outside-target":
        outside = root.parent / "outside.md"
        outside.write_text("outside")
        command += ["--target", str(outside)]
    elif scenario == "missing-claude-model":
        del data["review"]["claude"]["model"]
        command += ["--agent", "claude"]
    elif scenario == "invalid-effort":
        data["review"]["claude"]["effort"] = "invalid"
        command += ["--agent", "claude"]
    elif scenario == "invalid-agent":
        command += ["--agent", "unknown"]
    write_config_text(root / "agent-flow.config", data)
    log = root / "review.log"
    log.write_text("preserve me")
    result = invoke(root, *command, "-o", str(log))
    assert result.returncode != 0
    assert "Error" in result.stderr
    if scenario == "brief-without-target":
        assert result.returncode == 2
        assert "Missing option '--target'" in result.stderr
    assert log.read_text() == "preserve me"
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_provider_without_installed_command_blocks_review_and_survives_sync(
    review_project: Path, provider: str
) -> None:
    root = review_project
    data = tomllib.loads((root / "agent-flow.config").read_text())
    missing = str(root / "provider tools" / f"uninstalled {provider}")
    data["adapters"][provider]["command"] = missing
    write_config_text(root / "agent-flow.config", data)
    assert invoke(root, "sync").returncode == 0
    before = (root / "agent-flow.config").read_bytes()
    for _ in range(2):
        assert invoke(root, "sync").returncode == 0
        saved = tomllib.loads((root / "agent-flow.config").read_text())
        assert saved["adapters"][provider]["command"] == missing
        assert (root / "agent-flow.config").read_bytes() == before
    log = root / "existing.log"
    log.write_text("preserve")
    result = invoke(root, "agent", "review", "implementation", "--agent", provider, "-o", str(log))
    assert result.returncode == 1
    assert f"Error: configured {provider} command not found: {missing}" in result.stderr
    assert log.read_text() == "preserve"
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_output_open_failure_prevents_provider_launch(review_project: Path, provider: str) -> None:
    root = review_project
    parent = root / "file-as-parent"
    parent.write_text("unchanged")
    result = invoke(root, "agent", "review", "implementation", "--agent", provider, "-o", str(parent / "review.log"))
    assert result.returncode != 0
    assert "Error" in result.stderr
    assert parent.read_text() == "unchanged"
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize(
    ("alias", "scenario"),
    [
        ("equal", "brief-target"),
        ("equal", "implementation-target-only"),
        ("equal", "implementation-current-no-target"),
        ("equal", "implementation-current-distinct-target"),
        ("equal", "implementation-target-distinct-current"),
        ("symlink", "brief-target"),
        ("hardlink", "implementation-current-no-target"),
    ],
)
def test_logs_cannot_overwrite_review_inputs(review_project: Path, alias: str, scenario: str) -> None:
    root = review_project
    target = make_target(root)
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["workflow"] = {"current_dir": "custom current"}
    write_config_text(root / "agent-flow.config", data)
    active = root / "changes" / "current" / "CHANGE.md"
    command = review_command("brief" if scenario.startswith("brief") else "implementation")
    if "current" in scenario:
        active.parent.mkdir(exist_ok=True)
        active.write_text("# Current brief\n")
    if scenario.startswith("brief") or "target" in scenario and "no-target" not in scenario:
        command += ["--target", str(target)]
    protected = target
    if "current" in scenario and "target-distinct-current" not in scenario:
        protected = active
    before = {path: path.read_bytes() for path in (target, protected) if path.exists()}
    log = protected if alias == "equal" else root / "alias.log"
    if alias == "symlink":
        log.symlink_to(protected)
    elif alias == "hardlink":
        os.link(protected, log)
    result = invoke(root, *command, "--output", str(log))
    assert result.returncode == 2, result.stderr
    assert "protected review input" in result.stderr
    assert {path: path.read_bytes() for path in before} == before
    assert not (root / "provider-launched").exists()


CODEX_PROTECTED = [
    "--model",
    "-m",
    "--sandbox",
    "-s",
    "--cd",
    "-C",
    "--ephemeral",
    "--json",
    "--output-schema",
    "--output-last-message",
    "-o",
    "--dangerously-bypass-approvals-and-sandbox",
    "--yolo",
    "-y",
    "--dangerously-bypass-hook-trust",
    "--approve-for-me",
    "--full-auto",
]
CLAUDE_PROTECTED = [
    "--print",
    "-p",
    "--permission-mode",
    "--output-format",
    "--input-format",
    "--verbose",
    "--model",
    "--effort",
    "--dangerously-skip-permissions",
    "--allow-dangerously-skip-permissions",
]
# Every protected flag and config key once; the shared parser's argument forms on one long and one short flag.
PROTECTED_CASES = [
    (provider, [flag, "value"])
    for provider, flags in (("codex", CODEX_PROTECTED), ("claude", CLAUDE_PROTECTED))
    for flag in flags
]
PROTECTED_CASES += [("codex", form) for form in (["--model=value"], ["--model"], ["-m=value"], ["-mvalue"])]
PROTECTED_CASES += [
    ("codex", ["--config", f'{key}="value"'])
    for key in (
        "model",
        "model_reasoning_effort",
        "service_tier",
        "sandbox_mode",
        "sandbox_permissions",
        "approval_policy",
    )
]
PROTECTED_CASES += [
    ("codex", form)
    for form in (['--config=model="value"'], ["-c", 'model="value"'], ['-cmodel="value"'], ['-c=model="value"'])
]
PROTECTED_CASES += [
    ("codex", ["-ymlegacy model"]),
    ("claude", ["-dp"]),
    ("codex", ["--sandbox", "read-only"]),
    ("claude", ["--permission-mode=plan"]),
]


@pytest.mark.parametrize(("provider", "extra_args"), PROTECTED_CASES)
def test_provider_refuses_protected_review_arguments(provider: str, extra_args: list[str]) -> None:
    with pytest.raises(ValueError, match="conflicts with the review invocation"):
        PROVIDERS[provider].review_args(extra_args, "test-model", None)


@pytest.mark.parametrize(
    ("provider", "extra_args"), [("codex", ["--sandbox", "read-only"]), ("claude", ["--permission-mode=plan"])]
)
def test_protected_review_options_are_rejected_before_truncation(
    review_project: Path, provider: str, extra_args: list[str]
) -> None:
    root = review_project
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["adapters"][provider]["args"] = extra_args
    write_config_text(root / "agent-flow.config", data)
    if extra_args == ["--sandbox", "read-only"]:
        # Sync must preserve owner configuration rather than migrate or reject it globally.
        assert invoke(root, "sync").returncode == 0
        assert tomllib.loads((root / "agent-flow.config").read_text())["adapters"][provider]["args"] == extra_args
    log = root / "review.log"
    log.write_text("previous review")
    result = invoke(root, "agent", "review", "implementation", "--agent", provider, "-o", str(log))
    assert result.returncode == 1
    assert "conflicts with the review invocation" in result.stderr
    assert ("AGENT_FLOW_CODEX_*" if provider == "codex" else f"dedicated review.{provider}") in result.stderr
    assert log.read_text() == "previous review"
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("exit_code", [0, 7])
def test_log_write_failure_drains_streams_and_waits_preserving_child_failure(
    review_project: Path, provider: str, exit_code: int
) -> None:
    root = review_project
    # Inject only the output-writer boundary into the installed CLI in a separate process.
    driver = root / "failing_writer_driver.py"
    driver.write_text("""import sys
from pathlib import Path
import agent_flow.cli as cli
from agent_flow.adapters.agent_cli import SubprocessAgentCliAdapter
class FailingWriter:
    def __init__(self, path):
        self.file = path.open("wb")
        self.writes = 0
    def write(self, chunk):
        self.writes += 1
        if self.writes > 1:
            raise OSError("fake disk full")
        return self.file.write(chunk)
    def flush(self):
        self.file.flush()
    def close(self):
        self.file.close()
cli.cli(obj=cli.CliAdapters(agent_cli=SubprocessAgentCliAdapter(log_opener=FailingWriter)))
""")
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(driver),
                "agent",
                "review",
                "implementation",
                "--agent",
                provider,
                "-o",
                "partial.log",
            ],
            cwd=root,
            env={**os.environ, "REVIEW_LARGE_OUTPUT": "1", "REVIEW_EXIT": str(exit_code)},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(
            f"{provider} review stalled after the log writer failed: provider output was not "
            f"drained to completion (large-output drainage scenario, provider exit {exit_code})"
        )
    assert result.returncode == (exit_code or 1)
    assert "fake disk full" in result.stderr
    assert "session-id: review-123" in result.stdout
    assert "provider diagnostic" in result.stdout
    assert "review findings: complete" in result.stdout
    partial = (root / "partial.log").read_text()
    assert partial.startswith("session-id: review-123")
    assert 0 < len(partial) < len(result.stdout)
    assert (root / "provider-finished").exists()


def test_config_help_and_rendered_owner_prompts_expose_review_controls(review_project: Path) -> None:
    root = review_project
    result = invoke(root, "agent", "config", "help")
    fields = {entry["table"]: entry["fields"] for entry in json.loads(result.stdout)["extension_points"]}
    assert fields["review"]["provider"] == ["codex", "claude"]
    for provider in ("codex", "claude"):
        assert set(fields[f"review.{provider}"]) == {"model", "effort"}
    assert set(fields["adapters.claude"]) == {"command", "args", "mode"}
    assert fields["adapters"]["default"] == ["codex", "claude"]
    for name in ("clarify", "implement"):
        prompt = invoke(root, "agent", "prompt", name).stdout
        assert "--agent codex|claude" in prompt
        assert "-o/--output" in prompt
        assert "Wait for the reviewer result" in prompt


@pytest.mark.parametrize(
    ("invalid_settings", "field"),
    [
        ({"review": {"provider": "other"}}, "review.provider"),
        ({"review": {"claude": {"model": ""}}}, "review.claude.model"),
        ({"review": {"claude": {"effort": "unsupported"}}}, "review.claude.effort"),
        ({"adapters": {"default": "gemini"}}, "adapters.default"),
        ({"adapters": {"claude": {"mode": "batch"}}}, "adapters.claude.mode"),
        ({"adapters": {"claude": {"command": ""}}}, "adapters.claude.command"),
        ({"adapters": {"claude": {"args": [3]}}}, "adapters.claude.args"),
    ],
)
def test_invalid_review_setting_identifies_its_field(
    tmp_path: Path, invalid_settings: dict[str, object], field: str
) -> None:
    intended = tmp_path / "intended.config"
    write_config_text(intended, {"project": {"flavor": "python-lib"}, **invalid_settings})
    result = validate_config(tmp_path, intended)
    assert not result.ok
    assert field in [error.path for error in result.errors]


def test_invalid_proposed_provider_leaves_installed_configuration_untouched(review_project: Path) -> None:
    root = review_project
    intended = root / "intended.config"
    intended.write_text('[project]\nflavor = "python-lib"\n[review]\nprovider = "other"\n')
    before = (root / "agent-flow.config").read_bytes()
    result = invoke(root, "agent", "validate", "config", "--intended", str(intended))
    validation = json.loads(result.stdout)
    assert not validation["ok"]
    assert any(error["path"] == "review.provider" for error in validation["errors"])
    assert (root / "agent-flow.config").read_bytes() == before


def test_claude_relative_executable_and_native_events(review_project: Path) -> None:
    root = review_project
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["adapters"]["claude"]["command"] = "provider tools/claude"
    write_config_text(root / "agent-flow.config", data)
    provider = root / "provider tools" / "claude"
    provider.write_text(
        provider.read_text().replace(
            "session-id: review-123", '{\\"type\\":\\"system\\",\\"session_id\\":\\"review-123\\"}'
        )
    )
    nested = root / "nested"
    nested.mkdir()
    result = invoke(root, "agent", "review", "implementation", "--agent", "claude", "-o", "events.log", cwd=nested)
    assert result.returncode == 0, result.stderr
    assert (nested / "events.log").read_text() == result.stdout
    assert '{"type":"system","session_id":"review-123"}' in result.stdout
    assert (root / "provider-prompt").read_text().startswith(invoke(root, "agent", "prompt", "review").stdout.rstrip())
    assert (root / "provider-cwd").read_text().strip() == str(root.resolve())


def test_review_argument_rejection_does_not_change_owner_launches(review_project: Path) -> None:
    root = review_project
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["adapters"]["codex"]["args"] = ["--model", "owner model"]
    write_config_text(root / "agent-flow.config", data)
    result = invoke(root, "implement", "Inspect ad hoc objective")
    assert result.returncode == 0, result.stderr
    assert (root / "provider-args").read_text().splitlines() == ["--model", "owner model"]
    assert "ad hoc implementation" in (root / "provider-prompt").read_text()


@pytest.mark.parametrize("gate", ["brief", "implementation"])
@pytest.mark.parametrize("legacy", [False, True])
def test_explicit_codex_overrides_claude_default_without_claude_model(
    review_project: Path, gate: str, legacy: bool
) -> None:
    root = review_project
    configure_review(root, review={"provider": "claude"})
    target = make_target(root)
    if gate == "brief":
        pair = brief_provider(root)
    before = (root / "agent-flow.config").read_bytes()
    log = root / "override.log"
    log.write_text("old transcript")
    command = review_command(gate, legacy)
    result = invoke(root, *command, "--target", str(target), "--agent", "codex", "-o", str(log))
    assert result.returncode == 0, result.stderr
    assert "provider=codex" in result.stderr
    args = (pair.args if gate == "brief" else root / "provider-args").read_text().splitlines()
    assert args[:8] == [
        "exec",
        "--ephemeral",
        "--sandbox",
        "read-only",
        "--model",
        "gpt-6-luna",
        "-c",
        'model_reasoning_effort="xhigh"',
    ]
    if gate == "brief":
        assert "Checked feasibility" in log.read_text() and "Checked general" in result.stdout
    else:
        assert log.read_text() == result.stdout
    assert (root / "agent-flow.config").read_bytes() == before
    saved_log = log.read_bytes()
    # The default still selects Claude, requires its own model, and preserves the prior log.
    result = invoke(root, *command, "--target", str(target), "-o", str(log))
    assert result.returncode == 1
    assert "model is required when Claude is selected" in result.stderr
    assert log.read_bytes() == saved_log


def test_document_format_selection(review_project: Path) -> None:
    root = review_project
    for name in ("sdk", "other"):
        (root / name).mkdir()
        (root / name / "spec.yaml").write_text("openapi: 3.1.0")
    add_documentation_rules(
        root,
        """
[documentation]
"other/*.yaml"={role="reference",label="behavior",format="openapi"}
"other/spec.yaml"={role="reference",label="behavior"}
[components.sdk]
path="sdk"
flavor="python-lib"
[components.sdk.documentation]
"sdk/*.yaml"={role="reference",label="behavior",format="openapi"}
[components.other]
path="other"
flavor="python-lib"
""",
    )
    mapped = invoke(root, "agent", "docs", "map")
    entries = {r["path"]: r for r in json.loads(mapped.stdout)["entries"]}
    assert entries["sdk/spec.yaml"]["format"] == "openapi"
    assert "openapi-tools-cli" in invoke(root, "agent", "prompt", "review").stdout
    assert "format" not in entries["other/spec.yaml"]
    for name in ("sdk", "other"):
        result = invoke(root, "agent", "clarify", "--ad-hoc", name)
        assert result.returncode == 0, result.stderr
        assert ("openapi-tools-cli" in result.stdout) == (name == "sdk")
    add_documentation_rules(
        root,
        '[components.other.documentation]\n"other/*.yaml"={role="reference"}\n"other/spec.*"={role="reference",format="openapi"}',
    )
    result = invoke(root, "agent", "docs", "map")
    assert result.returncode and "Conflicting" in result.stdout + result.stderr


def test_root_openapi_rule_survives_map_and_activates_review_prompt(review_project: Path) -> None:
    root = review_project
    (root / "service.yaml").write_text("openapi: 3.1.0")
    add_documentation_rules(root, '[documentation]\n"*.yaml"={role="reference",label="behavior",format="openapi"}')
    entries = json.loads(invoke(root, "agent", "docs", "map").stdout)["entries"]
    assert next(entry for entry in entries if entry["path"] == "service.yaml")["format"] == "openapi"
    prompt = invoke(root, "agent", "prompt", "review")
    assert prompt.returncode == 0, prompt.stderr
    assert "service.yaml" in prompt.stdout and "openapi-tools-cli" in prompt.stdout
