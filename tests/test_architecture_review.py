"""Architecture assessment workflows and report validation in disposable repositories."""

from __future__ import annotations

import copy
import json
import os
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import tomlkit
from fakes import StructuredReviewProvider, WorkflowWorkspace
from test_monorepo import monorepo
from test_stealth import Workspace

from agent_flow.config import default_config, load_config
from agent_flow.practice_review import ARCHITECTURE, validate_review_report
from agent_flow.review_schema import ReportViolations

COMMANDS = [("architecture-review",), ("agent", "architecture-review"), ("agent", "review", "architecture")]
SIZES = {"python-lib": 16, "python-backend": 21, "swift-app": 19, "web-app": 20, "typescript-backend": 17}
OVERLAYS = {
    "python-lib": ("## Python Library Overlay", "16. **Keep the public API stable at the package boundary.**"),
    "python-backend": ("## Python Backend Overlay", "21. **Enforce layer contracts mechanically.**"),
    "swift-app": ("## Swift App Overlay", "19. **Keep debug fixtures passive.**"),
    "web-app": ("## Web App Overlay", "20. **Drive behavior tests and screenshots from the same journeys.**"),
    "typescript-backend": ("## TypeScript Backend Overlay", "17. **Enforce layer contracts mechanically.**"),
}


def standard(flavor: str) -> dict[str, Any]:
    return {"id": f"{flavor}-architecture", "version": {"web-app": 4, "typescript-backend": 3}.get(flavor, 2)}


def enforcement(items: list[Any]) -> dict[str, Any]:
    return {
        "id": "E1",
        "tool": "import-linter contract",
        "rule": "Domain modules must not import adapters or frameworks.",
        "checklist_items": items,
        "targets": ["src/package/domain"],
        "verification_path": "The default test command in CI.",
    }


def assessment(flavor: str = "python-lib", items: int | None = None) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "flavor": flavor,
        "standard": standard(flavor),
        "status": "satisfied",
        "summary": "The domain is framework-free and adapters sit behind capability ports.",
        "areas": [
            {
                "area": "domain",
                "responsibilities": ["Entry values, policies and errors."],
                "dependencies": ["Standard library only."],
                "checklist": [
                    {"item": str(number), "status": "satisfied", "evidence": f"src/domain: item {number} inspected."}
                    for number in range(1, (items or SIZES[flavor]) + 1)
                ],
                "preserve": ["Domain errors stay transport-free."],
                "limitations": [],
            }
        ],
        "findings": [],
        "documentation": [
            {
                "path": "ARCHITECTURE.md",
                "purpose": "Record the layer map and boundary checks.",
                "changes": ["Add the dependency rule.", "Register ARCHITECTURE.md under canonical_docs."],
            }
        ],
        "enforcement": [enforcement(["1", "12"])],
        "limitations": [],
    }


def gap(kind: str = "gap") -> dict[str, Any]:
    return {
        "id": "A1",
        "kind": kind,
        "severity": "medium",
        "area": "domain",
        "checklist_items": ["7"],
        "title": "Domain reads the wall clock",
        "locations": ["src/domain/expiry.py:12"],
        "evidence": "Expiry calls datetime.now() directly.",
        "correction": "Inject a clock capability through the use case.",
        "preserve": ["Expiry rejection behavior."],
        "verification": "A fake clock drives before, at and after expiry.",
    }


def invoke(root: Path, *args: str, **environment: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["agent-flow", *args],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1]), **environment},
        capture_output=True,
        text=True,
    )


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}


@pytest.fixture
def provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> StructuredReviewProvider:
    fake = StructuredReviewProvider(tmp_path / "provider tools")
    fake.complete(assessment())
    monkeypatch.setenv("PATH", f"{fake.directory}{os.pathsep}{os.environ['PATH']}")
    return fake


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "service"
    root.mkdir()
    (root / "AGENTS.md").write_text("Keep the domain framework-free.\n")
    (root / "src/domain").mkdir(parents=True)
    (root / "src/domain/entry.py").write_text("class Entry: pass\n")
    return root


@pytest.mark.parametrize("flavor", list(SIZES))
def test_architecture_review_should_assess_each_flavor_read_only_without_initialization(
    repository: Path, provider: StructuredReviewProvider, flavor: str
) -> None:
    provider.complete(assessment(flavor))
    before = snapshot(repository)

    result = invoke(repository, "agent", "architecture-review", "--flavor", flavor)

    assert result.returncode == 0, result.stderr
    assert snapshot(repository) == before
    args = provider.args.read_text().splitlines()
    assert args[args.index("--model") + 1] == "gpt-6.2-sol"
    assert 'model_reasoning_effort="high"' in args
    assert args[args.index("--sandbox") + 1] == "read-only"
    prompt = provider.prompt.read_text()
    assert f"{flavor}-architecture v{standard(flavor)['version']}" in prompt
    assert f"Apply all {SIZES[flavor]} numbered checklist items" in prompt
    assert "## Hexagonal Core" in prompt and OVERLAYS[flavor][0] in prompt
    assert "lowest practical side-effect boundary" in prompt
    assert "a port fake hides production adapter decisions" in prompt
    report = json.loads(result.stdout)
    assert report["standard"] == standard(flavor)
    assert report["enforcement"] == [enforcement(["1", "12"])]
    assert report["reviewer"] == {
        "provider": "codex",
        "model": "gpt-6.2-sol",
        "effort": "high",
        "session_id": "test-review-session",
        "repair": None,
    }


def test_architecture_review_human_report_shows_coverage_and_proposed_enforcement(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    result = invoke(repository, "architecture-review", "--flavor", "python-lib")

    assert result.returncode == 0, result.stderr
    assert "Architecture: satisfied" in result.stdout
    assert "Standard: python-lib-architecture v2 (python-lib)" in result.stdout
    assert "Proposed enforcement:" in result.stdout
    assert "- E1: Domain modules must not import adapters or frameworks. (import-linter contract)" in result.stdout
    assert "Coverage: 1 architecture areas." in result.stdout


@pytest.mark.parametrize("flavor", list(SIZES))
def test_architecture_prompt_should_compose_the_shared_core_with_only_its_flavor_overlay(
    repository: Path, flavor: str
) -> None:
    before = snapshot(repository)

    result = invoke(repository, "agent", "prompt", "architecture-review", "--flavor", flavor)

    assert result.returncode == 0, result.stderr
    assert snapshot(repository) == before
    prompt = result.stdout
    assert f"Repository: `{repository}`" in prompt
    assert f"checklist items `1` through `{SIZES[flavor]}` exactly once" in prompt
    assert prompt.count("## Hexagonal Core") == 1
    assert "2. **Treat the application layer as a required role, not a required folder.**" in prompt
    assert "without a `Port` suffix" in prompt
    assert "12. **Run the boundary rules automatically.**" in prompt
    assert "## Shared Server World" not in prompt
    assert "fake-server" not in prompt
    assert "shared in-memory" not in prompt
    if flavor == "web-app":
        assert "over the same port fakes the behavior tests use" in prompt
    heading, last_item = OVERLAYS[flavor]
    assert heading in prompt and last_item in prompt
    assert all(other[0] not in prompt for key, other in OVERLAYS.items() if key != flavor)
    assert "Do not edit files, initialize agent-flow, change configuration, refactor code" in prompt
    assert "testing-review" not in prompt and "-testing" not in prompt


@pytest.mark.parametrize("flavor", ["swift-app", "typescript-backend"])
def test_architecture_prompt_should_render_in_stealth_mode_without_changing_any_state(
    tmp_path: Path, flavor: str
) -> None:
    directory = tmp_path / "stealth"
    directory.mkdir()
    world = Workspace(directory)
    world.init()
    before = snapshot(world.base)

    result = world.run("agent", "prompt", "architecture-review", "--flavor", flavor)

    assert result.returncode == 0, result.stderr
    assert snapshot(world.base) == before
    assert f"Repository: `{world.source}`" in result.stdout
    assert f"{flavor}-architecture v{standard(flavor)['version']}" in result.stdout
    assert OVERLAYS[flavor][0] in result.stdout and OVERLAYS[flavor][1] in result.stdout
    assert result.stdout.count("## Hexagonal Core") == 1


def test_architecture_standards_should_carry_the_approved_flavor_rules(repository: Path) -> None:
    def prompt(flavor: str) -> str:
        return invoke(repository, "agent", "prompt", "architecture-review", "--flavor", flavor).stdout

    swift = prompt("swift-app")
    assert "Keep Combine out of the domain and application." in swift
    assert "preferring Observation (`@Observable`)" in swift
    assert "explicit, cancellable timer owned by one adapter or use case and driven by an injected clock" in swift
    assert "bounded migration backlog" in swift
    backend = prompt("python-backend")
    assert "When ORM models also serve as the domain, record that as a repository decision" in backend
    assert "Run side effects after commit." in backend
    typescript = prompt("typescript-backend")
    assert "Platform binding or environment objects never enter domain or application code." in typescript
    assert "Node, Bun, Deno, or a Workers-style platform" in typescript
    assert "Let presenters alone write output." in prompt("python-lib")
    assert "Put user-navigable state in the URL." in prompt("web-app")


def test_architecture_review_alias_uses_the_configured_flavor(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    (repository / "agent-flow.config").write_text('[project]\nflavor = "swift-app"\n')
    provider.complete(assessment("swift-app"))
    before = snapshot(repository)

    result = invoke(repository, "agent", "review", "architecture")

    assert result.returncode == 0, result.stderr
    assert snapshot(repository) == before
    assert json.loads(result.stdout)["standard"] == standard("swift-app")
    assert "swift-app-architecture v2" in provider.prompt.read_text()


@pytest.mark.parametrize(
    "command,arguments,configuration,message",
    [
        (COMMANDS[1], [], None, "architecture-review requires --flavor"),
        (COMMANDS[0], ["--flavor", "swift-lib"], None, "architecture-review does not yet support flavor 'swift-lib'"),
        (
            COMMANDS[2],
            [],
            '[project]\nflavor = "python-cli"\n',
            "architecture-review does not yet support flavor 'python-cli'",
        ),
    ],
    ids=["missing flavor", "unsupported flavor", "unsupported configured flavor"],
)
def test_missing_or_unsupported_flavor_should_fail_before_launch(
    repository: Path,
    provider: StructuredReviewProvider,
    command: tuple[str, ...],
    arguments: list[str],
    configuration: str | None,
    message: str,
) -> None:
    if configuration:
        (repository / "agent-flow.config").write_text(configuration)
    before = snapshot(repository)

    result = invoke(repository, *command, *arguments)

    assert result.returncode != 0
    assert message in result.stderr
    if "support" in message:
        assert "supported: python-lib, python-backend, swift-app, web-app, typescript-backend" in result.stderr
    if command[0] == "agent":
        assert json.loads(result.stdout)["error"]["code"] == "architecture_review_failed"
    else:
        assert result.stdout == ""
    assert not provider.args.exists()
    assert snapshot(repository) == before


@pytest.mark.parametrize("status", ["needs work", "incomplete", "satisfied"])
def test_valid_reports_should_order_gaps_then_incomplete_coverage_then_satisfied(
    repository: Path, provider: StructuredReviewProvider, status: str
) -> None:
    report = assessment()
    report["status"] = status
    checklist = report["areas"][0]["checklist"]
    if status == "needs work":
        conflict = {**gap("guidance conflict"), "id": "A2", "checklist_items": ["15"]}
        report["findings"] = [gap(), conflict, {**gap("suggestion"), "id": "A3"}]
        checklist[6]["status"] = checklist[14]["status"] = "needs work"
        checklist[11]["status"] = "unverified"
    elif status == "incomplete":
        checklist[11]["status"] = "unverified"
        report["findings"] = [{**gap("suggestion"), "id": "A3"}]
    else:
        report["findings"] = [{**gap("suggestion"), "id": "A3"}]
    provider.complete(report)

    result = invoke(repository, "agent", "architecture-review", "--flavor", "python-lib")

    assert result.returncode == 0, result.stderr
    delivered = json.loads(result.stdout)
    assert delivered["status"] == status
    assert delivered["documentation"] == report["documentation"]
    assert delivered["enforcement"] == report["enforcement"]


def _area(report: dict[str, Any]) -> dict[str, Any]:
    return report["areas"][0]


CORRUPTIONS: dict[str, tuple[Callable[[dict[str, Any]], object], str]] = {
    "wrong version": (lambda report: report["standard"].update(version=1), "report.standard.version"),
    "testing standard": (
        lambda report: report["standard"].update(id="python-lib-testing"),
        "report.standard.id",
    ),
    "missing item": (lambda report: _area(report)["checklist"].pop(), "(missing: 16; repeated: none)"),
    "needs work without finding": (
        lambda report: _area(report)["checklist"][6].update(status="needs work"),
        "item 7: needs work without a gap or guidance-conflict finding for that area and item",
    ),
    "finding with unknown area": (
        lambda report: report.update(findings=[{**gap(), "area": "presentation"}]),
        "'presentation' is not an inventoried area",
    ),
    "finding with unknown item": (
        lambda report: report.update(findings=[{**gap(), "checklist_items": ["17"]}]),
        "report.findings[0].checklist_items[0]",
    ),
    "enforcement with unknown item": (
        lambda report: report.update(enforcement=[enforcement(["17"])]),
        "report.enforcement[0].checklist_items[0]",
    ),
    "enforcement without items": (
        lambda report: report.update(enforcement=[enforcement([])]),
        "'E1' must reference inventoried checklist items",
    ),
    "enforcement escaping target": (
        lambda report: report.update(enforcement=[{**enforcement(["12"]), "targets": ["../other"]}]),
        "'E1' requires repository-relative targets",
    ),
    "testing-shaped areas": (
        lambda report: _area(report).update(public_entry_points=_area(report).pop("responsibilities")),
        "report.areas[0]",
    ),
    "missing enforcement": (
        lambda report: report.pop("enforcement"),
        "report fields: report",
    ),
}


def invalid(failure: str) -> dict[str, Any]:
    report = assessment()
    corrupt, _ = CORRUPTIONS[failure]
    corrupt(report)
    return report


@pytest.mark.parametrize("failure", list(CORRUPTIONS))
def test_architecture_report_validation_identifies_the_violation(repository: Path, failure: str) -> None:
    config = default_config(repository, flavor="python-lib")
    _, diagnostic = CORRUPTIONS[failure]

    with pytest.raises(ReportViolations) as error:
        validate_review_report(ARCHITECTURE, invalid(failure), config)

    assert any(violation.endswith(diagnostic) for violation in error.value.violations), error.value.violations


@pytest.mark.parametrize("command", COMMANDS[:2], ids=["human", "json"])
def test_architecture_review_refuses_a_report_that_still_omits_a_checklist_item(
    repository: Path, provider: StructuredReviewProvider, command: tuple[str, ...]
) -> None:
    provider.complete(invalid("missing item"))

    result = invoke(repository, *command, "--flavor", "python-lib")

    assert result.returncode == 1
    assert provider.calls.read_text().splitlines() == ["launch", "launch"]
    assert "report repair failed: architecture report violates its contract:" in result.stderr
    assert "missing: 16" in result.stderr
    if command[0] == "agent":
        error = json.loads(result.stdout)["error"]
        assert error["code"] == "architecture_review_failed"
        assert "missing: 16" in error["message"]
    else:
        assert result.stdout == ""
    assert "PRIVATE EXPLORATION" not in result.stdout + result.stderr


def test_inconsistent_report_should_be_repaired_once_with_its_violations(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    broken = invalid("enforcement with unknown item")
    repaired = assessment()
    provider.complete(broken, repaired)

    result = invoke(repository, "agent", "architecture-review", "--flavor", "python-lib")

    assert result.returncode == 0, result.stderr
    assert provider.calls.read_text().splitlines() == ["launch", "launch"]
    prompt = provider.prompt.read_text()
    assert "python-lib-architecture v2" in prompt
    assert json.dumps(broken, indent=2) in prompt
    diagnostic = "report.enforcement[0].checklist_items[0]"
    assert diagnostic in prompt
    report = json.loads(result.stdout)
    repair = report["reviewer"]["repair"]
    assert repair["session_id"] == "test-review-session-2"
    [violation] = repair["violations"]
    assert diagnostic in violation


@pytest.mark.parametrize("registered", [False, True])
def test_prompt_should_recommend_registering_an_unregistered_architecture_document(
    repository: Path, provider: StructuredReviewProvider, registered: bool
) -> None:
    (repository / "docs").mkdir()
    (repository / "docs/ARCHITECTURE.md").write_text("# Architecture\n")
    documents = '[canonical_docs.architecture]\npaths = ["docs/ARCHITECTURE.md"]\n' if registered else ""
    (repository / "agent-flow.config").write_text(f'[project]\nflavor = "python-lib"\n{documents}')
    before = snapshot(repository)

    result = invoke(repository, "agent", "architecture-review")

    assert result.returncode == 0, result.stderr
    prompt = provider.prompt.read_text()
    if registered:
        assert "Registered canonical documents:\n   - `docs/ARCHITECTURE.md`" in prompt
        assert "Do not recommend registering a document that is already listed." in prompt
    else:
        assert "No canonical documents are registered" in prompt
        assert "recommends registering it with the `architecture` label" in prompt
    assert snapshot(repository) == before


@pytest.mark.parametrize("target", ["source", "hardlink"])
def test_transcripts_should_not_overwrite_the_reviewed_project(
    repository: Path, provider: StructuredReviewProvider, tmp_path: Path, target: str
) -> None:
    source = repository / "src/domain/entry.py"
    log = source if target == "source" else tmp_path / "outside.log"
    if target == "hardlink":
        os.link(source, log)
    before = snapshot(repository)

    result = invoke(repository, "agent", "architecture-review", "--flavor", "python-lib", "-o", str(log))

    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "architecture_review_failed"
    assert snapshot(repository) == before
    assert not provider.args.exists()


def test_transcript_and_verbose_mode_should_keep_machine_stdout_clean(
    repository: Path, provider: StructuredReviewProvider, tmp_path: Path
) -> None:
    log = tmp_path / "transcripts/architecture.log"

    result = invoke(repository, "agent", "architecture-review", "--flavor", "python-lib", "--verbose", "-o", str(log))

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "satisfied"
    assert "PRIVATE EXPLORATION" in log.read_text() and "PRIVATE EXPLORATION" in result.stderr


def test_provider_failure_should_propagate_its_exit_status(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    provider.complete(assessment(), returncode=7)

    result = invoke(repository, "agent", "architecture-review", "--flavor", "python-lib")

    assert result.returncode == 7
    assert json.loads(result.stdout)["error"]["code"] == "architecture_review_failed"
    assert provider.calls.read_text().splitlines() == ["launch"]


def test_explicit_claude_should_use_its_configured_selection(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    (repository / "agent-flow.config").write_text(
        '[project]\nflavor = "python-lib"\n[review.claude]\nmodel = "test-claude"\neffort = "medium"\n'
    )
    provider.complete(assessment(), provider="claude")

    result = invoke(repository, "agent", "architecture-review", "--agent", "claude")

    assert result.returncode == 0, result.stderr
    args = provider.args.read_text().splitlines()
    assert args[args.index("--permission-mode") + 1] == "plan"
    assert json.loads(result.stdout)["reviewer"]["model"] == "test-claude"


# Composite monorepo reports: sdk (swift-lib) has no architecture standard, server (typescript-backend) has one,
# cli (python-cli) has none.

SERVER = {"id": "typescript-backend-architecture", "version": 3}


def area(name: str, document: str, item: str = "Scenarios") -> dict[str, Any]:
    return {
        "area": name,
        "responsibilities": ["Owns the declared boundary."],
        "dependencies": ["Domain values only."],
        "checklist": [
            {
                "source": f"document:{document}",
                "item": item,
                "status": "satisfied",
                "evidence": "Inspected imports and composition.",
            }
        ],
        "preserve": ["Compatibility of the wire format."],
        "limitations": [],
    }


def scope(areas: list[dict[str, Any]], *, flavor: str | None = None) -> dict[str, Any]:
    return {
        "status": "incomplete" if flavor else "satisfied",
        "summary": "The declared architecture area was inspected.",
        "coverage": {"status": "reviewed", "evidence": ["Reviewed imports and composition roots."]},
        "standards": [],
        "areas": areas,
        "findings": [],
        "documentation": [],
        "enforcement": [],
        "limitations": [f"No bundled architecture standard for {flavor}."] if flavor else [],
    }


def composite() -> dict[str, Any]:
    server = scope([area("server core", "server-TESTING.md")])
    server["standards"] = [SERVER]
    server["areas"][0]["checklist"].extend(
        {
            "source": "standard:typescript-backend-architecture@3",
            "item": str(number),
            "status": "satisfied",
            "evidence": "Reviewed server handlers and adapters.",
        }
        for number in range(1, 18)
    )
    server["enforcement"] = [
        {
            **enforcement([{"source": "standard:typescript-backend-architecture@3", "item": "17"}]),
            "tool": "ESLint import restriction",
            "targets": ["server/src/domain"],
        }
    ]
    server["documentation"] = [
        {
            "path": "server/ARCHITECTURE.md",
            "purpose": "Record the server layer map.",
            "changes": ["Register server/ARCHITECTURE.md under the server component's canonical_docs."],
        }
    ]
    shared = scope([area("wire contract", "SHARED.md", "Shared rules")])
    shared["enforcement"] = [
        {
            **enforcement([{"source": "document:SHARED.md", "item": "Shared rules"}]),
            "id": "E-shared",
            "tool": "architecture test",
            "targets": ["protocol", "server", "cli"],
        }
    ]
    return {
        "schema_version": 2,
        "status": "incomplete",
        "summary": "Shared contracts and every component were inspected.",
        "shared": shared,
        "components": [
            {
                "id": "sdk",
                "path": ".",
                "flavor": "swift-lib",
                "shared_areas": ["wire contract"],
                "assessment": scope([area("sdk core", "sdk-TESTING.md")], flavor="swift-lib"),
            },
            {
                "id": "server",
                "path": "server",
                "flavor": "typescript-backend",
                "shared_areas": [],
                "assessment": server,
            },
            {
                "id": "cli",
                "path": "cli",
                "flavor": "python-cli",
                "shared_areas": ["wire contract"],
                "assessment": scope([area("cli core", "cli-TESTING.md")], flavor="python-cli"),
            },
        ],
        "limitations": [],
    }


def monorepo_provider(world: WorkflowWorkspace, tmp_path: Path, *reports: dict[str, Any]) -> StructuredReviewProvider:
    fake = StructuredReviewProvider(tmp_path / "review-provider")
    fake.complete(*reports)
    world.env["PATH"] = f"{fake.directory}{os.pathsep}{world.env['PATH']}"
    return fake


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("command", COMMANDS)
def test_monorepo_should_return_a_composite_report_with_scoped_enforcement(
    tmp_path: Path, mode: str, command: tuple[str, ...]
) -> None:
    world, _ = monorepo(tmp_path, mode, documents=True)
    report = composite()
    fake = monorepo_provider(world, tmp_path, report)
    before = snapshot(world.source)

    result = world.run(*command, cwd=world.source / "cli")

    prompt = fake.prompt.read_text()
    assert "whole monorepo" in prompt
    assert "typescript-backend-architecture version 3 (typescript-backend)" in prompt
    assert "Checks that span components belong to `shared`." in prompt
    assert '"server": ["server-TESTING.md"]' in prompt
    assert "-testing version" not in prompt
    if command[0] == "agent":
        delivered = json.loads(result.stdout)
        assert {key: value for key, value in delivered.items() if key != "reviewer"} == report
    else:
        assert "Architecture: incomplete" in result.stdout
        assert "- E-shared: Domain modules must not import adapters or frameworks. (architecture test)" in result.stdout
        assert "No bundled architecture standard for swift-lib" in result.stdout
        assert "Coverage: reviewed; 1 local architecture areas." in result.stdout
    assert snapshot(world.source) == before


def test_monorepo_should_reject_single_flavor_overrides_before_launch(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded")
    fake = monorepo_provider(world, tmp_path, composite())
    for command in COMMANDS + [("agent", "prompt", "architecture-review")]:
        result = world.run(*command, "--flavor", "typescript-backend", ok=False)
        assert "monorepo architecture-review selects guidance from all component declarations" in result.stderr
    assert not fake.calls.exists()


def unresolved_finding(report: dict[str, Any]) -> None:
    server = report["components"][1]["assessment"]
    server["areas"][0]["checklist"][1]["status"] = "needs work"
    server["findings"] = [
        {
            **gap(),
            "area": "server core",
            "checklist_items": [{"source": "standard:typescript-backend-architecture@3", "item": "18"}],
        }
    ]
    server["status"] = report["status"] = "needs work"


def misplaced_enforcement(report: dict[str, Any]) -> None:
    report["shared"]["enforcement"][0]["checklist_items"] = [
        {"source": "standard:typescript-backend-architecture@3", "item": "17"}
    ]


@pytest.mark.parametrize(
    "corrupt,diagnostic",
    [
        pytest.param(
            unresolved_finding,
            "finding 'A1': reference inventoried areas and rule items",
            id="finding with unresolved item",
        ),
        pytest.param(
            lambda report: report["components"][1]["assessment"]["enforcement"][0].update(
                checklist_items=[{"source": "standard:typescript-backend-architecture@3", "item": "18"}]
            ),
            "component 'server', enforcement proposal 'E1' must reference inventoried checklist items",
            id="enforcement with unresolved item",
        ),
        pytest.param(
            lambda report: report["components"][1]["assessment"]["enforcement"][0].update(
                checklist_items=[{"source": "document:unknown.md", "item": "Scenarios"}]
            ),
            "component 'server', enforcement proposal 'E1' must reference inventoried checklist items",
            id="enforcement with unresolved source",
        ),
        pytest.param(
            misplaced_enforcement,
            "shared, enforcement proposal 'E-shared' must reference inventoried checklist items",
            id="enforcement referencing another scope",
        ),
        pytest.param(
            lambda report: report["components"][1]["assessment"].update(standards=[]),
            "component 'server': standard inventory does not match configured flavor",
            id="omitted component standard",
        ),
        pytest.param(
            lambda report: report["components"][0]["assessment"].update(limitations=[]),
            "component 'sdk': disclose the missing bundled standard",
            id="undisclosed missing standard",
        ),
        pytest.param(
            lambda report: report["components"][1]["assessment"].pop("enforcement"),
            "report.components[1].assessment",
            id="missing scoped enforcement",
        ),
    ],
)
def test_monorepo_architecture_report_validation_locates_scope_violations(
    tmp_path: Path, corrupt: Callable[[dict[str, Any]], object], diagnostic: str
) -> None:
    world, _ = monorepo(tmp_path, "embedded", documents=True)
    config = load_config(world.source)
    report = copy.deepcopy(composite())
    corrupt(report)

    with pytest.raises(ReportViolations) as error:
        validate_review_report(ARCHITECTURE, report, config)

    assert any(diagnostic in violation for violation in error.value.violations), error.value.violations


def test_monorepo_architecture_review_refuses_a_report_that_still_references_another_scope(tmp_path: Path) -> None:
    world, _ = monorepo(tmp_path, "embedded", documents=True)
    report = composite()
    misplaced_enforcement(report)
    fake = monorepo_provider(world, tmp_path, report)

    result = world.run("agent", "architecture-review", ok=False)

    assert result.returncode == 1
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "architecture_review_failed"
    assert "report repair failed: monorepo architecture report" in error["message"]
    assert "shared, enforcement proposal 'E-shared' must reference inventoried checklist items" in error["message"]
    assert fake.calls.read_text().splitlines() == ["launch", "launch"]


def test_monorepo_prompt_should_list_registered_documents_per_scope(tmp_path: Path) -> None:
    world, config = monorepo(tmp_path, "embedded", documents=True)
    data = tomlkit.parse(config.read_text())
    del data["components"]["cli"]["canonical_docs"]
    config.write_text(tomlkit.dumps(data))
    before = config.read_bytes()

    prompt = world.run("agent", "prompt", "architecture-review").stdout

    assert '"shared": ["SHARED.md"]' in prompt
    assert '"sdk": ["sdk-TESTING.md"]' in prompt and '"cli": []' in prompt
    assert "recommends registering it with that scope's `architecture` label" in prompt
    assert "cli-TESTING.md" not in prompt.split("Registered canonical documents per scope")[1]
    assert config.read_bytes() == before


# The web-app design review recommendation (item 20) and its configuration and per-invocation switch.

ENABLED = "recommends agent-flow's design review loop"
DISABLED = "the design review recommendation, is disabled for this repository"


def without_design_review(report: dict[str, Any]) -> dict[str, Any]:
    for entry in report["areas"][0]["checklist"]:
        if entry["item"] == "20":
            entry.update(status="not applicable", evidence="The design review recommendation is disabled.")
    return report


def test_web_app_prompt_should_recommend_design_review_unless_disabled(repository: Path) -> None:
    enabled = invoke(repository, "agent", "prompt", "architecture-review", "--flavor", "web-app")
    assert enabled.returncode == 0, enabled.stderr
    assert "web-app-architecture v4" in enabled.stdout and ENABLED in enabled.stdout
    assert "same port fakes those tests use" in enabled.stdout and DISABLED not in enabled.stdout

    flagged = invoke(repository, "agent", "prompt", "architecture-review", "--flavor", "web-app", "--no-design-review")
    assert DISABLED in flagged.stdout and ENABLED not in flagged.stdout

    (repository / "agent-flow.config").write_text(
        '[project]\nname = "ui"\nflavor = "web-app"\n\n[architecture_review]\ndesign_review = false\n'
    )
    configured = invoke(repository, "agent", "prompt", "architecture-review")
    assert configured.returncode == 0, configured.stderr
    assert DISABLED in configured.stdout


@pytest.mark.parametrize("flavor", ["python-lib", "python-backend", "swift-app", "typescript-backend"])
def test_other_flavors_render_without_the_design_review_recommendation(repository: Path, flavor: str) -> None:
    default = invoke(repository, "agent", "prompt", "architecture-review", "--flavor", flavor)
    flagged = invoke(repository, "agent", "prompt", "architecture-review", "--flavor", flavor, "--no-design-review")
    assert default.stdout == flagged.stdout
    assert "Design review recommendation" not in default.stdout
    testing = invoke(repository, "agent", "prompt", "testing-review", "--flavor", "web-app", "--no-design-review")
    assert testing.returncode != 0 and "only for the architecture-review prompt" in testing.stderr
    assert "Design review" not in invoke(repository, "agent", "prompt", "testing-review", "--flavor", "web-app").stdout


@pytest.mark.parametrize(
    "corrupt,diagnostic",
    [
        pytest.param(
            lambda report: _area(report)["checklist"][19].update(status="satisfied"),
            "item 20: the design review recommendation is disabled",
            id="item still satisfied",
        ),
        pytest.param(
            lambda report: report["findings"].append({**gap("suggestion"), "checklist_items": ["20"]}),
            "finding 'A1' must not reference the disabled design review",
            id="finding",
        ),
        pytest.param(
            lambda report: report["enforcement"].append({**enforcement(["20"]), "id": "E2"}),
            "enforcement proposal 'E2' must not reference the disabled design review",
            id="enforcement",
        ),
        pytest.param(
            lambda report: report["documentation"][0]["changes"].append("Configure the design review."),
            "documentation proposal 'ARCHITECTURE.md' must not recommend the disabled design review",
            id="documentation",
        ),
    ],
)
def test_disabled_design_review_item_must_be_not_applicable_and_unreferenced(
    repository: Path, corrupt: Callable[[dict[str, Any]], None], diagnostic: str
) -> None:
    config = replace(default_config(repository, flavor="web-app"), architecture_design_review=False)
    broken = without_design_review(assessment("web-app"))
    corrupt(broken)

    with pytest.raises(ReportViolations) as error:
        validate_review_report(ARCHITECTURE, broken, config)

    assert any(diagnostic in violation for violation in error.value.violations), error.value.violations


def test_architecture_review_flag_rejects_assessing_the_disabled_item(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    provider.complete(assessment("web-app"))

    result = invoke(repository, "agent", "architecture-review", "--flavor", "web-app", "--no-design-review")

    assert result.returncode == 1
    assert provider.calls.read_text().splitlines() == ["launch", "launch"]
    assert "item 20: the design review recommendation is disabled" in json.loads(result.stdout)["error"]["message"]


def test_disabled_design_review_accepts_a_not_applicable_item(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    provider.complete(without_design_review(assessment("web-app")))
    result = invoke(repository, "architecture-review", "--flavor", "web-app", "--no-design-review")
    assert result.returncode == 0, result.stderr
    assert DISABLED in provider.prompt.read_text()

    provider.complete(assessment("web-app"))
    enabled = invoke(repository, "architecture-review", "--flavor", "web-app")
    assert enabled.returncode == 0, enabled.stderr


WEB = {"id": "web-app-architecture", "version": 4}


def web_monorepo_report(item20: str) -> dict[str, Any]:
    web = scope(
        [
            {
                "area": "web ui",
                "responsibilities": ["Views, view models and adapters."],
                "dependencies": ["Ports only."],
                "checklist": [
                    {
                        "source": "standard:web-app-architecture@4",
                        "item": str(number),
                        "status": item20 if number == 20 else "satisfied",
                        "evidence": "Reviewed views, view models and adapters.",
                    }
                    for number in range(1, 21)
                ],
                "preserve": [],
                "limitations": [],
            }
        ]
    )
    web["standards"] = [WEB]
    shared = scope([])
    shared["coverage"] = {"status": "not applicable", "evidence": ["One component owns all code."]}
    return {
        "schema_version": 2,
        "status": "satisfied",
        "summary": "The web component was inspected.",
        "shared": shared,
        "components": [{"id": "web", "path": "web", "flavor": "web-app", "shared_areas": [], "assessment": web}],
        "limitations": [],
    }


@pytest.mark.parametrize("disable", ["setting", "flag"])
def test_monorepo_web_components_apply_the_disabled_recommendation(tmp_path: Path, disable: str) -> None:
    world = WorkflowWorkspace(tmp_path)
    (world.source / "web").mkdir()
    world.run("init", "--mode", "embedded", "--no-agent")
    config = Path(world.json("agent", "paths")["config"])
    data = tomlkit.parse(config.read_text())
    if "surfaces" in data:
        del data["surfaces"]
    data["components"] = {"web": {"path": "web", "flavor": "web-app"}}
    if disable == "setting":
        data["architecture_review"] = {"design_review": False}
    config.write_text(tomlkit.dumps(data))
    flag = ["--no-design-review"] if disable == "flag" else []
    broken = web_monorepo_report("satisfied")
    fake = monorepo_provider(world, tmp_path, broken, broken)

    enabled_prompt = world.run("agent", "prompt", "architecture-review").stdout
    assert (ENABLED in enabled_prompt) == (disable == "flag")
    assert DISABLED in world.run("agent", "prompt", "architecture-review", *flag).stdout
    rejected = world.run("agent", "architecture-review", *flag, ok=False)
    assert "design review recommendation is disabled" in rejected.stderr

    fake.complete(web_monorepo_report("not applicable"))
    accepted = world.json("agent", "architecture-review", *flag)
    assert accepted["components"][0]["assessment"]["areas"][0]["checklist"][19]["status"] == "not applicable"
