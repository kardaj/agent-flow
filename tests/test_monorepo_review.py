"""Composite reports through disposable CLI projects and native provider event fakes."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

import pytest
import tomlkit
from fakes import StructuredReviewProvider, WorkflowWorkspace
from test_monorepo import monorepo
from test_testing_review import assessment as standalone_assessment

from agent_flow.config import default_config, load_config
from agent_flow.practice_review import TESTING, validate_review_report
from agent_flow.review_schema import ReportViolations


def area(name: str, document: str) -> dict[str, Any]:
    return {
        "area": name,
        "public_entry_points": ["public operation"],
        "dependencies": ["stateful fake"],
        "checklist": [
            {
                "source": f"document:{document}",
                "item": "Scenarios" if document != "SHARED.md" else "Shared rules",
                "status": "satisfied",
                "evidence": "Inspected the public scenario and controlled dependencies.",
            }
        ],
        "preserve": ["Compatibility coverage"],
        "limitations": [],
    }


def scope(areas: list[dict[str, Any]], *, flavor: str | None = None) -> dict[str, Any]:
    return {
        "status": "incomplete" if flavor else "satisfied",
        "summary": "The declared testing area was inspected.",
        "coverage": {"status": "reviewed", "evidence": ["Reviewed local behavior and the referenced wire flow."]},
        "standards": [],
        "areas": areas,
        "findings": [],
        "documentation": [],
        "limitations": [f"No bundled standard for {flavor}."] if flavor else [],
    }


TYPESCRIPT_BACKEND = {"id": "typescript-backend-testing", "version": 2}


def standard_scope(identifier: str, standard: dict[str, Any], size: int) -> dict[str, Any]:
    """A component whose bundled standard was fully assessed in its local area."""
    local = scope([area("public interface", f"{identifier}-TESTING.md")])
    local["standards"] = [standard]
    local["areas"][0]["checklist"].extend(
        {
            "source": f"standard:{standard['id']}@{standard['version']}",
            "item": str(number),
            "status": "satisfied",
            "evidence": "Reviewed the component's public test entry points.",
        }
        for number in range(1, size + 1)
    )
    return local


def assessment() -> dict[str, Any]:
    return {
        "schema_version": 2,
        "status": "incomplete",
        "summary": "Repository-wide coverage includes shared and package tests.",
        "shared": scope([area("wire flow", "SHARED.md")]),
        "components": [
            {
                "id": "sdk",
                "path": ".",
                "flavor": "swift-lib",
                "shared_areas": ["wire flow"],
                "assessment": scope([area("public interface", "sdk-TESTING.md")], flavor="swift-lib"),
            },
            {
                "id": "server",
                "path": "server",
                "flavor": "typescript-backend",
                "shared_areas": [],
                "assessment": standard_scope("server", TYPESCRIPT_BACKEND, 14),
            },
            {
                "id": "cli",
                "path": "cli",
                "flavor": "python-cli",
                "shared_areas": ["wire flow"],
                "assessment": scope([area("public interface", "cli-TESTING.md")], flavor="python-cli"),
            },
        ],
        "limitations": [],
    }


def provider(
    world: WorkflowWorkspace, tmp_path: Path, report: dict[str, Any], *, returncode: int = 0
) -> StructuredReviewProvider:
    fake = StructuredReviewProvider(tmp_path / "review-provider")
    fake.complete(report, returncode=returncode)
    world.env["PATH"] = f"{fake.directory}{os.pathsep}{world.env['PATH']}"
    return fake


def shared_failure(report: dict[str, Any]) -> None:
    shared = report["shared"]
    reference = {"source": "document:SHARED.md", "item": "Shared rules"}
    shared["areas"][0]["checklist"][0]["status"] = "needs work"
    shared["findings"] = [
        {
            "id": "T1",
            "kind": "gap",
            "severity": "high",
            "area": "wire flow",
            "checklist_items": [reference],
            "title": "Wire compatibility is untested",
            "locations": ["protocol/tests.py:1"],
            "evidence": "No compatibility assertion.",
            "correction": "Exercise the cross-package contract.",
            "preserve": ["Existing coverage"],
            "verification": "Observe rejection of an incompatible event.",
        }
    ]
    shared["status"] = report["status"] = "needs work"
    for row in report["components"]:
        if "wire flow" in row["shared_areas"]:
            row["assessment"]["status"] = "needs work"


@pytest.mark.parametrize(
    ("mode", "command"),
    [
        ("embedded", ("testing-review",)),
        ("stealth", ("agent", "testing-review")),
        ("embedded", ("agent", "review", "testing")),
    ],
)
def test_testing_review_should_assess_the_whole_monorepo_and_preserve_source_state(
    tmp_path: Path, mode: str, command: tuple[str, ...]
) -> None:
    world, _ = monorepo(tmp_path, mode, documents=True)
    report = assessment()
    fake = provider(world, tmp_path, report)
    before = {str(path): path.read_bytes() for path in world.source.rglob("*") if path.is_file()}
    result = world.run(*command, cwd=world.source / "cli")
    prompt = fake.prompt.read_text()
    assert "whole monorepo" in prompt
    assert "according to tested behavior" in prompt
    assert "the outcome its assertions can distinguish" in prompt
    assert "Consider introducing or extending a fake" in prompt
    for identifier in ("sdk", "server", "cli"):
        assert f"{identifier}-TESTING.md" in prompt
    assert "python-lib-testing" not in prompt
    assert fake.cwd.read_text().strip() == str(world.source)
    if command[0] == "agent":
        import json

        result_report = json.loads(result.stdout)
        assert {key: value for key, value in result_report.items() if key != "reviewer"} == report
        assert result_report["reviewer"]["model"] == "gpt-6.2-sol"
    else:
        assert "Testing: incomplete" in result.stdout
        assert "Shared areas: wire flow" in result.stdout
        assert "No bundled standard for swift-lib" in result.stdout
    assert {str(path): path.read_bytes() for path in world.source.rglob("*") if path.is_file()} == before


def test_testing_review_should_reject_single_flavor_overrides_before_provider_launch(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded")
    fake = provider(world, tmp_path, assessment())
    for command in (("agent", "testing-review"), ("agent", "review", "testing"), ("agent", "prompt", "testing-review")):
        result = world.run(*command, "--flavor", "python-lib", ok=False)
        assert "all component declarations" in result.stderr
    assert not fake.calls.exists()


@pytest.mark.parametrize(
    "flavors,root_flavor,shared_server,review,mode",
    [
        (("web-app", "typescript-backend", "python-cli"), "python-lib", True, "testing-review", "embedded"),
        (("typescript-backend", "web-app"), "python-lib", True, "architecture-review", "stealth"),
        (("web-app",), "typescript-backend", False, "architecture-review", "embedded"),
        (("typescript-backend",), "web-app", False, "testing-review", "stealth"),
        (("web-app", "python-backend"), "python-lib", False, "testing-review", "stealth"),
        (("swift-app", "typescript-backend"), "python-lib", False, "architecture-review", "embedded"),
        ((), "web-app", False, "testing-review", "embedded"),
        ((), "typescript-backend", False, "architecture-review", "stealth"),
    ],
    ids=[
        "web-server-cli",
        "reversed-pair",
        "web-only",
        "server-only",
        "python-server",
        "swift-client",
        "standalone-web",
        "standalone-server",
    ],
)
def test_practice_prompts_should_select_shared_server_guidance_from_declared_components(
    tmp_path: Path, mode: str, review: str, flavors: tuple[str, ...], root_flavor: str, shared_server: bool
) -> None:
    world, config = monorepo(tmp_path, mode)
    data = tomlkit.parse(config.read_text())
    data["project"]["flavor"] = root_flavor
    data["components"] = {
        name: {"path": path, "flavor": flavor}
        for (name, path), flavor in zip(
            (("portal", "."), ("worker", "server"), ("terminal", "cli")), flavors, strict=False
        )
    }
    config.write_text(tomlkit.dumps(data))
    before = {str(path): path.read_bytes() for path in world.base.rglob("*") if path.is_file()}

    prompt = world.run("agent", "prompt", review).stdout

    assert ("## Shared Server World" in prompt) is shared_server
    if shared_server:
        assert "one reusable in-memory fake-server composition" in prompt
        assert "Every client, including the server's own tests" in prompt
        assert "Server contract tests exercise the real request handlers" in prompt
        assert "CLI tests invoke the real CLI entry point and production client" in prompt
        assert "Share builder code, never mutable worlds" in prompt
        assert "they do not establish that every web component uses every server" in prompt
        if review == "architecture-review":
            assert "That composition satisfies core item 9 for web backend ports" in prompt
            assert "same controlled world those tests use" in prompt
    else:
        assert "fake-server" not in prompt
        assert "shared server" not in prompt.lower()
        assert "shared in-memory" not in prompt
        if "web-app" in flavors or (not flavors and root_flavor == "web-app"):
            if review == "architecture-review":
                assert "same port fakes those tests use" in prompt
            else:
                assert "create them through shared fake-adapter seed helpers" in prompt
    assert {str(path): path.read_bytes() for path in world.base.rglob("*") if path.is_file()} == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("kind", ["document", "checklist", "instruction"])
@pytest.mark.parametrize("linked", [False, True])
def test_testing_review_should_limit_shared_package_sources_to_referencing_components(
    tmp_path: Path, mode: str, kind: str, linked: bool
) -> None:
    world, config = monorepo(tmp_path, mode, documents=True)
    data = tomlkit.parse(config.read_text())
    source = "cli-TESTING.md"
    if kind == "document":
        source = "cli-LOCAL.md"
        (world.source / source).write_text("# Scenarios\nPreserve CLI behavior.\n")
        data["components"]["cli"]["canonical_docs"]["architecture"]["paths"] = [source]
    elif kind == "checklist":
        del data["components"]["cli"]["canonical_docs"]
    else:
        source = "cli/AGENTS.md"
        (world.source / source).write_text("# Scenarios\nPreserve CLI behavior.\n")
    config.write_text(tomlkit.dumps(data))
    report = assessment()
    report["shared"]["areas"][0]["checklist"][0].update(source=f"document:{source}", item="Scenarios")
    report["components"][2]["shared_areas"] = ["wire flow"] if linked else []
    fake = provider(world, tmp_path, report)
    result = world.run("agent", "testing-review", ok=linked)
    if linked:
        assert '"schema_version": 2' in result.stdout
        assert "only when that component references the shared area" in fake.prompt.read_text()
    else:
        assert "not in scope for shared area" in result.stderr
        assert len(fake.calls.read_text().splitlines()) == 2


def test_testing_review_should_allow_repository_authorities_without_a_package_reference(tmp_path: Path) -> None:
    world, config = monorepo(tmp_path, "embedded", documents=True)
    data = tomlkit.parse(config.read_text())
    data["canonical_docs"]["shared_cli_rule"] = {"paths": ["cli-TESTING.md"]}
    config.write_text(tomlkit.dumps(data))
    report = assessment()
    report["shared"]["areas"][0]["checklist"][0].update(source="document:cli-TESTING.md", item="Scenarios")
    report["components"][2]["shared_areas"] = []
    provider(world, tmp_path, report)
    assert world.json("agent", "testing-review")["status"] == "incomplete"


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize(
    "identifier,directory", [("cli", "cli/src"), ("server", "server/src"), ("sdk", "Sources/Internal")]
)
def test_testing_review_should_admit_nested_component_instructions(
    tmp_path: Path, mode: str, identifier: str, directory: str
) -> None:
    world, _ = monorepo(tmp_path, mode, documents=True)
    nested = world.source / directory
    nested.mkdir(parents=True)
    (nested / "AGENTS.md").write_text("# Scenarios\nPreserve behavior in this directory.\n")
    report = assessment()
    row = next(row for row in report["components"] if row["id"] == identifier)
    source = f"document:{directory}/AGENTS.md"
    row["assessment"]["areas"][0]["checklist"][0].update(source=source, item="Scenarios")
    row["assessment"]["areas"][0]["public_entry_points"] = [f"{directory}/public_operation"]
    row["assessment"]["coverage"]["evidence"] = [f"Reviewed the testing area beneath {directory}."]
    fake = provider(world, tmp_path, report)
    result = world.json("agent", "testing-review")
    assert result["status"] == "incomplete"
    assert source in fake.prompt.read_text()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_testing_review_should_keep_nested_package_instructions_out_of_the_root_component(
    tmp_path: Path, mode: str
) -> None:
    world, _ = monorepo(tmp_path, mode, documents=True)
    nested = world.source / "cli/src"
    nested.mkdir()
    (nested / "AGENTS.md").write_text("# Scenarios\nCLI-specific rules.\n")
    report = assessment()
    report["components"][0]["assessment"]["areas"][0]["checklist"][0]["source"] = "document:cli/src/AGENTS.md"
    provider(world, tmp_path, report)
    result = world.run("agent", "testing-review", ok=False)
    assert "invalid rule source" in result.stderr


def test_testing_review_should_not_discover_generated_or_escaping_instruction_sources(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded")
    for name in (".git", ".venv", "node_modules", ".build", "__pycache__"):
        folder = world.source / "cli" / name
        folder.mkdir()
        (folder / "AGENTS.md").write_text("Generated dependency instructions.\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "AGENTS.md").write_text("External instructions.\n")
    (world.source / "cli/linked").symlink_to(outside, target_is_directory=True)
    (world.source / "cli/AGENTS.md").symlink_to(outside / "AGENTS.md")
    prompt = world.run("agent", "prompt", "testing-review").stdout
    for name in (".git", ".venv", "node_modules", ".build", "__pycache__"):
        assert f"document:cli/{name}/AGENTS.md" not in prompt
    assert "document:cli/linked/AGENTS.md" not in prompt
    assert "document:cli/AGENTS.md" not in prompt


def test_testing_review_should_resolve_internal_package_aliases_for_instruction_scope(tmp_path: Path) -> None:
    world, config = monorepo(tmp_path, "embedded", documents=True)
    (world.source / "cli-alias").symlink_to(world.source / "cli", target_is_directory=True)
    nested = world.source / "cli/src"
    nested.mkdir()
    (nested / "AGENTS.md").write_text("# Scenarios\nPreserve CLI behavior.\n")
    data = tomlkit.parse(config.read_text())
    data["components"]["cli"]["path"] = "cli-alias"
    config.write_text(tomlkit.dumps(data))
    report = assessment()
    row = report["components"][2]
    row["path"] = "cli-alias"
    row["assessment"]["areas"][0]["checklist"][0].update(source="document:cli/src/AGENTS.md", item="Scenarios")
    provider(world, tmp_path, report)
    assert world.json("agent", "testing-review")["status"] == "incomplete"


@pytest.mark.parametrize(
    "fault,diagnostic",
    [
        ("legacy version", "report.schema_version"),
        ("omitted component", "component inventory must match"),
        ("duplicate component", "component inventory must match"),
        ("unknown component", "component inventory must match"),
        ("wrong path", "component 'sdk': path and flavor must match"),
        ("invented standard", "component 'sdk': standard inventory must contain unique applicable bundled standards"),
        ("missing limitation", "component 'sdk': disclose the missing bundled standard"),
        ("unknown source", "invalid rule source or item 'document:unconfigured.md'"),
        ("unknown shared area", "component 'sdk': shared_areas must resolve uniquely"),
        ("duplicate reference", "component 'sdk': shared_areas must resolve uniquely"),
        ("false satisfaction", "repository findings and coverage require status 'incomplete'"),
        ("ignored shared failure", "component 'sdk': findings and local/shared coverage require status 'needs work'"),
        ("omitted typescript-backend standard", "component 'server': standard inventory does not match"),
    ],
)
def test_monorepo_testing_report_validation_locates_scope_violations(
    tmp_path: Path, fault: str, diagnostic: str
) -> None:
    world, _ = monorepo(tmp_path, "embedded", documents=True)
    config = load_config(world.source)
    report = invalid_assessment(fault)

    with pytest.raises(ReportViolations) as error:
        validate_review_report(TESTING, report, config)

    assert any(diagnostic in violation for violation in error.value.violations), error.value.violations


def test_monorepo_testing_review_rejects_a_valid_standalone_report(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded", documents=True)
    standalone = default_config(world.source, flavor=load_config(world.source).flavor)
    report = standalone_assessment(standalone.flavor)
    assert validate_review_report(TESTING, report, standalone) == report
    provider(world, tmp_path, report)

    result = world.run("agent", "testing-review", ok=False)

    error = json.loads(result.stdout)["error"]
    assert error["code"] == "testing_review_failed"
    assert "monorepo testing report fields: report" in error["message"]


def test_monorepo_testing_review_refuses_a_report_that_still_ignores_shared_failures(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded", documents=True)
    fake = provider(world, tmp_path, invalid_assessment("ignored shared failure"))

    result = world.run("agent", "testing-review", ok=False)

    assert result.returncode == 1
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "testing_review_failed"
    assert "report repair failed: monorepo testing report" in error["message"]
    assert "component 'sdk': findings and local/shared coverage require status 'needs work'" in error["message"]
    assert fake.calls.read_text().splitlines() == ["launch", "launch"]


def invalid_assessment(fault: str) -> dict[str, Any]:
    """Provider-delivered conditions; the fake does not implement workflow decisions."""
    report = assessment()
    row = report["components"][0]
    malformed = {
        "legacy version": lambda: report.update(schema_version=1),
        "omitted component": lambda: report["components"].pop(),
        "duplicate component": lambda: report["components"].append(copy.deepcopy(row)),
        "unknown component": lambda: row.update(id="unknown"),
        "wrong path": lambda: row.update(path="server"),
        "invented standard": lambda: row["assessment"].update(standards=[{"id": "made-up", "version": 1}]),
        "missing limitation": lambda: row["assessment"].update(limitations=[]),
        "unknown source": lambda: row["assessment"]["areas"][0]["checklist"][0].update(
            source="document:unconfigured.md"
        ),
        "unknown shared area": lambda: row.update(shared_areas=["unknown"]),
        "duplicate reference": lambda: row.update(shared_areas=["wire flow", "wire flow"]),
        "false satisfaction": lambda: report.update(status="satisfied"),
        "ignored shared failure": lambda: ignored_shared_failure(report),
        "omitted typescript-backend standard": lambda: report["components"][1]["assessment"].update(
            scope([area("public interface", "server-TESTING.md")], flavor="typescript-backend")
        ),
    }
    malformed[fault]()
    return report


def ignored_shared_failure(report: dict[str, Any]) -> None:
    shared_failure(report)
    report["components"][0]["assessment"]["status"] = "incomplete"


def test_testing_review_should_report_shared_findings_once_and_propagate_their_status(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded", documents=True)
    report = assessment()
    shared_failure(report)
    provider(world, tmp_path, report)
    result = world.run("testing-review")
    assert "Testing: needs work" in result.stdout
    assert result.stdout.count("Wire compatibility is untested") == 1
    for identifier in ("sdk", "server", "cli"):
        assert f"Component {identifier}" in result.stdout


def test_testing_review_should_accept_shared_only_component_coverage(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "stealth", documents=True)
    report = assessment()
    report["components"][0]["assessment"]["areas"] = []
    provider(world, tmp_path, report)
    assert world.json("agent", "testing-review")["status"] == "incomplete"


def test_testing_review_should_preserve_provider_failure_status_and_error_envelope(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "stealth", documents=True)
    provider(world, tmp_path, assessment(), returncode=7)
    result = world.run("agent", "testing-review", ok=False)
    assert result.returncode == 7
    assert '"schema_version": 1' in result.stdout
    assert '"testing_review_failed"' in result.stdout


def alignment_report(documents: list[str]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "aligned",
        "summary": "Shared and scoped rules were reviewed.",
        "findings": [],
        "coverage": [
            {
                "document": path,
                "status": "reviewed",
                "areas": ["repository behavior"],
                "evidence": "Repository child inspected the rule and its public behavior.",
                "limitations": [],
            }
            for path in documents
        ],
        "documentation_coherence": {
            "reviewer": "independent-doc-child",
            "status": "coherent",
            "documents": documents,
            "comparisons": ["Compared shared and local rules with their scopes."],
            "limitations": [],
        },
        "test_checklist": {
            "path": None,
            "section": None,
            "areas": [
                {
                    "area": f'"component:{identifier}": public behavior',
                    "checked_items": ["Scenarios"],
                    "evidence": "Checklist worker inspected public behavior and dependencies.",
                    "not_applicable": [],
                    "unverified": [],
                }
                for identifier in ("sdk", "server", "cli")
            ],
            "limitations": [],
        },
        "limitations": [],
    }


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_alignment_should_cover_component_only_authorities_and_checklists(tmp_path: Path, mode: str) -> None:
    world, config = monorepo(tmp_path, mode, documents=True)
    data = tomlkit.parse(config.read_text())
    del data["canonical_docs"]
    config.write_text(tomlkit.dumps(data))
    report = alignment_report(["sdk-TESTING.md", "server-TESTING.md", "cli-TESTING.md"])
    fake = provider(world, tmp_path, report)
    result = world.json("agent", "alignment-review")
    assert result["status"] == "aligned"
    prompt = fake.prompt.read_text()
    assert "Code/test checklist workers" in prompt
    assert "scoped area entries establish all component checklist coverage" in prompt
    assert "cli-TESTING.md" in prompt


def test_alignment_should_reject_an_aligned_result_with_missing_component_checklist_coverage(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded", documents=True)
    report = alignment_report(["SHARED.md", "sdk-TESTING.md", "server-TESTING.md", "cli-TESTING.md"])
    report["test_checklist"]["areas"].pop()
    provider(world, tmp_path, report)
    result = world.run("agent", "alignment-review", ok=False)
    assert "complete independent documentation and checklist coverage" in result.stderr


def test_alignment_should_preserve_the_missing_canonical_inventory_diagnostic(tmp_path: Path) -> None:
    world, config = monorepo(tmp_path, "embedded", documents=True)
    data = tomlkit.parse(config.read_text())
    del data["canonical_docs"]
    for component in data["components"].values():
        del component["canonical_docs"]
    config.write_text(tomlkit.dumps(data))
    fake = provider(world, tmp_path, {})
    result = world.run("agent", "alignment-review", ok=False)
    assert "requires canonical guidance" in result.stderr
    assert "label" in result.stderr and "[components.<name>.documentation]" in result.stderr
    assert not fake.calls.exists()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_alignment_should_protect_component_authority_aliases_before_launch(tmp_path: Path, mode: str) -> None:
    world, _ = monorepo(tmp_path, mode, documents=True)
    output = tmp_path / "report.log"
    authority = world.source / "cli-TESTING.md"
    output.hardlink_to(authority)
    before = authority.read_bytes()
    fake = provider(world, tmp_path, {})
    world.run("agent", "alignment-review", "-o", str(output), ok=False)
    assert not fake.calls.exists()
    assert authority.read_bytes() == before


@pytest.mark.parametrize(
    "flavor,standard,size",
    [
        ("python-lib", {"id": "python-lib-testing", "version": 2}, 11),
        ("python-backend", {"id": "python-backend-testing", "version": 1}, 14),
        ("swift-app", {"id": "swift-app-testing", "version": 1}, 16),
        ("web-app", {"id": "web-app-testing", "version": 2}, 16),
        ("typescript-backend", TYPESCRIPT_BACKEND, 14),
    ],
)
@pytest.mark.parametrize("missing_item", [False, True])
def test_testing_review_should_apply_the_actual_component_standard_with_complete_item_accounting(
    tmp_path: Path, flavor: str, standard: dict[str, Any], size: int, missing_item: bool
) -> None:
    world, config = monorepo(tmp_path, "embedded", documents=True)
    data = tomlkit.parse(config.read_text())
    data["components"]["sdk"]["flavor"] = flavor
    config.write_text(tomlkit.dumps(data))
    report = assessment()
    row = report["components"][0]
    row["flavor"] = flavor
    row["shared_areas"] = []
    local = row["assessment"]
    local.update(status="satisfied", standards=[standard], limitations=[])
    local["areas"][0]["checklist"] = [
        {
            "source": f"standard:{standard['id']}@{standard['version']}",
            "item": str(number),
            "status": "satisfied",
            "evidence": "Reviewed the component's public test entry points.",
        }
        for number in range(1, size + 1)
    ]
    if missing_item:
        local["areas"][0]["checklist"].pop()
    fake = provider(world, tmp_path, report)
    result = world.run("agent", "testing-review", ok=not missing_item)
    if missing_item:
        assert "account for every" in result.stderr
    else:
        assert '"schema_version": 2' in result.stdout
        assert standard["id"] in fake.prompt.read_text()


def test_testing_review_should_report_absent_guidance_without_refusing_the_repository(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "stealth")
    report = assessment()
    for local in [report["shared"], *(row["assessment"] for row in report["components"])]:
        local.update(status="incomplete", areas=[], coverage={"status": "unverified", "evidence": []})
        local["limitations"].append("No configured testing guidance is available.")
    for row in report["components"]:
        row["shared_areas"] = []
    provider(world, tmp_path, report)
    result = world.json("agent", "testing-review")
    assert result["status"] == "incomplete"
    assert len(result["components"]) == 3
