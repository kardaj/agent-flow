"""Testing assessments through the installed CLI in disposable repositories."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fakes import StructuredReviewProvider
from test_stealth import Workspace

COMMANDS = [("testing-review",), ("agent", "testing-review"), ("agent", "review", "testing")]
STANDARDS = {
    "python-lib": ({"id": "python-lib-testing", "version": 2}, 11),
    "python-backend": ({"id": "python-backend-testing", "version": 1}, 14),
    "swift-app": ({"id": "swift-app-testing", "version": 1}, 16),
    "web-app": ({"id": "web-app-testing", "version": 2}, 16),
    "typescript-backend": ({"id": "typescript-backend-testing", "version": 2}, 14),
}


def assessment(flavor: str = "python-lib", items: int | None = None) -> dict[str, Any]:
    standard, size = STANDARDS[flavor]
    return {
        "schema_version": 1,
        "flavor": flavor,
        "standard": dict(standard),
        "status": "satisfied",
        "summary": "Test scenarios use focused public workflows and controlled dependencies.",
        "areas": [
            {
                "area": "public API",
                "public_entry_points": ["package.load"],
                "dependencies": [
                    "Recording storage fake; real parser and validation; adapter contract in test_storage.py."
                ],
                "checklist": [
                    {
                        "item": str(number),
                        "status": "satisfied",
                        "evidence": f"tests/test_api.py: item {number} inspected.",
                    }
                    for number in range(1, (items or size) + 1)
                ],
                "preserve": ["Invalid input is rejected before storage writes."],
                "limitations": [],
            }
        ],
        "findings": [],
        "documentation": [
            {
                "path": "docs/testing.md",
                "purpose": "Describe the adopted library checklist.",
                "changes": ["Cross-link the existing storage harness and verification commands."],
            }
        ],
        "limitations": [],
    }


def gap() -> dict[str, Any]:
    return {
        "id": "T1",
        "kind": "gap",
        "severity": "medium",
        "area": "public API",
        "checklist_items": ["7"],
        "title": "Tests use the live clock",
        "locations": ["tests/test_api.py:10"],
        "evidence": "Expiry setup uses datetime.now().",
        "correction": "Inject the clock at the time boundary.",
        "preserve": ["Existing expiry rejection coverage."],
        "verification": "Prove before/at/after expiry without sleeps.",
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
    root = tmp_path / "library"
    root.mkdir()
    (root / "pyproject.toml").write_text('[project]\nname = "test-library"\n')
    (root / "AGENTS.md").write_text("Preserve the public API.\n")
    (root / "tests").mkdir()
    (root / "tests/test_api.py").write_text("def test_invalid_input_is_rejected(): pass\n")
    return root


@pytest.mark.parametrize("command", COMMANDS)
def test_uninitialized_assessment_uses_sol_high_and_leaves_repository_unchanged(
    repository: Path, provider: StructuredReviewProvider, command: tuple[str, ...]
) -> None:
    before = snapshot(repository)

    result = invoke(repository, *command, "--flavor", "python-lib")

    assert result.returncode == 0, result.stderr
    assert snapshot(repository) == before
    args = provider.args.read_text().splitlines()
    assert args[args.index("--model") + 1] == "gpt-6.2-sol"
    assert 'model_reasoning_effort="high"' in args
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert "--output-schema" in args and "--ephemeral" in args
    assert provider.cwd.read_text().strip() == str(repository)
    assert "PRIVATE EXPLORATION" not in result.stdout + result.stderr
    assert "provider diagnostic" not in result.stdout + result.stderr
    if command[0] == "agent":
        report = json.loads(result.stdout)
        assert report["standard"] == {"id": "python-lib-testing", "version": 2}
        assert report["reviewer"] == {
            "provider": "codex",
            "model": "gpt-6.2-sol",
            "effort": "high",
            "session_id": "test-review-session",
            "repair": None,
        }
    else:
        assert "Testing: satisfied" in result.stdout
        assert "docs/testing.md" in result.stdout


@pytest.mark.parametrize("initialized", [False, True])
def test_missing_flavor_and_unsupported_configured_flavor_fail_before_launch(
    repository: Path, provider: StructuredReviewProvider, initialized: bool
) -> None:
    if initialized:
        (repository / "agent-flow.config").write_text('[project]\nflavor = "swift-lib"\n')
    before = snapshot(repository)

    result = invoke(repository, "agent", "testing-review")

    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "testing_review_failed"
    assert ("does not yet support" if initialized else "requires --flavor") in result.stderr
    assert not provider.args.exists()
    assert snapshot(repository) == before


@pytest.mark.parametrize("flavor", ["swift-lib", "python-cli"])
@pytest.mark.parametrize("configured", [False, True])
def test_unsupported_flavor_should_fail_before_launch_and_list_supported_flavors(
    repository: Path, provider: StructuredReviewProvider, flavor: str, configured: bool
) -> None:
    if configured:
        (repository / "agent-flow.config").write_text(f'[project]\nflavor = "{flavor}"\n')
    before = snapshot(repository)

    result = invoke(repository, "agent", "testing-review", *([] if configured else ["--flavor", flavor]))

    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "testing_review_failed"
    assert f"does not yet support flavor {flavor!r}" in result.stderr
    assert "supported: python-lib, python-backend, swift-app, web-app, typescript-backend" in result.stderr
    assert not provider.args.exists()
    assert snapshot(repository) == before


@pytest.mark.parametrize("flavor,override", [("python-lib", []), ("python-backend", ["--flavor", "python-lib"])])
def test_configured_flavor_can_be_overridden_without_changing_config_or_review_policy(
    repository: Path, provider: StructuredReviewProvider, flavor: str, override: list[str]
) -> None:
    (repository / "agent-flow.config").write_text(
        f'[project]\nflavor = "{flavor}"\n[review]\nprovider = "claude"\n[review.codex]\nmodel = "other"\neffort = "low"\n[test_review]\nchecklist_path = "docs/missing.md"\n'
    )
    before = snapshot(repository)

    result = invoke(repository, "agent", "testing-review", *override)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["reviewer"]["model"] == "gpt-6.2-sol"
    assert snapshot(repository) == before
    assert "docs/missing.md" in provider.prompt.read_text()


@pytest.mark.parametrize("mode", ["uninitialized", "embedded", "stealth"])
@pytest.mark.parametrize("flavor", ["python-lib", "swift-app", "web-app", "typescript-backend"])
def test_prompt_contains_bundled_standard_and_assessment_contract_without_creating_files(
    tmp_path: Path, repository: Path, mode: str, flavor: str
) -> None:
    if mode == "stealth":
        directory = tmp_path / "stealth"
        directory.mkdir()
        world = Workspace(directory)
        world.init()
        root = world.source
        before = snapshot(world.base)
        result = world.run("agent", "prompt", "testing-review", "--flavor", flavor)
        assert snapshot(world.base) == before
    else:
        root = repository
        if mode == "embedded":
            (root / "agent-flow.config").write_text(f'[project]\nflavor = "{flavor}"\n')
        before = snapshot(root)
        result = invoke(root, "agent", "prompt", "testing-review", "--flavor", flavor)
        assert snapshot(root) == before
    assert result.returncode == 0, result.stderr
    assert f"Repository: `{root}`" in result.stdout
    assert "the outcome its assertions can distinguish" in result.stdout
    assert "Consider introducing or extending a fake" in result.stdout
    standard, size = STANDARDS[flavor]
    assert f"{standard['id']} v{standard['version']}" in result.stdout
    assert f"Apply all {size} numbered checklist items" in result.stdout
    assert f"checklist items `1` through `{size}` exactly once" in result.stdout
    assert "## Shared Server World" not in result.stdout
    assert "fake-server" not in result.stdout
    assert "shared server" not in result.stdout.lower()
    if flavor == "python-lib":
        assert "test_<component>[_should_<behavior>][_when_<condition>]" in result.stdout
        assert "11. **Cover variations" in result.stdout
        assert "The `test_` prefix is required; `_should_` and `_when_` are optional" in result.stdout
        assert "Keep production parsing, validation, decisions, and state transitions real" in result.stdout
    elif flavor == "swift-app":
        assert "test_<component>[_should_<behavior>][_when_<condition>]" in result.stdout
        assert "12. **Choose the cheapest layer that can falsify the contract.**" in result.stdout
        assert "13. **Make UI tests faithful user journeys.**" in result.stdout
        assert "14. **Control time and asynchronous lifecycles.**" in result.stdout
        assert "16. **Make verification coverage explicit.**" in result.stdout
        assert "Swift Testing scenarios use descriptive names" in result.stdout
        assert "authentic historical schemas or frozen fixtures" in result.stdout
        assert "opt-in smoke or physical-device checks" in result.stdout
        assert "guidance conflicts requiring a decision" in result.stdout
        assert "python-lib-testing" not in result.stdout
    elif flavor == "typescript-backend":
        assert 'describe("when <condition>")' in result.stdout
        assert 'it("should <behavior>")' in result.stdout
        assert "4. **Build worlds through product events.**" in result.stdout
        assert "7. **Keep simulation mechanics in the harness.**" in result.stdout
        assert "12. **Validate every exchange against the API contract.**" in result.stdout
        assert "14. **Place coverage by responsibility.**" in result.stdout
        assert "Node, Bun, Deno, or a Workers-style platform" in result.stdout
        assert "`vi.mock`, `jest.mock`, `mock.module`" in result.stdout
        assert "Type checking belongs to the verification path" in result.stdout
        assert "python-backend-testing" not in result.stdout
        assert "test_<component>" not in result.stdout
    else:
        assert 'describe("when <condition>")' in result.stdout
        assert "12. **Control asynchronous conditions at the boundary.**" in result.stdout
        assert "14. **Use a real browser for browser-dependent contracts.**" in result.stdout
        assert "16. **Account for the actual verification path.**" in result.stdout
        assert "global and per-operation request gates" in result.stdout
        assert "browser back/forward, reload, login/logout" in result.stdout
        assert "DOM role queries alone do not prove focus trapping" in result.stdout
        assert "does not require React, Bun, Happy DOM, Playwright" in result.stdout
        assert "python-lib-testing" not in result.stdout
    assert "finite refactoring backlog" in result.stdout
    assert "Do not edit files, initialize agent-flow" in result.stdout


def test_backend_flavor_reviews_against_the_backend_standard(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    provider.complete(assessment("python-backend"))

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-backend")

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["standard"] == {"id": "python-backend-testing", "version": 1}
    prompt = provider.prompt.read_text()
    assert "python-backend-testing v1" in prompt
    assert "Apply all 14 numbered checklist items" in prompt
    assert "checklist items `1` through `14` exactly once" in prompt
    assert "4. **Build worlds through product events.**" in prompt
    assert "14. **Place coverage by responsibility.**" in prompt
    assert "python-lib-testing" not in prompt


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("initialized", [False, True])
@pytest.mark.parametrize("flavor", ["swift-app", "web-app"])
def test_apps_should_review_with_explicit_or_configured_flavor_without_changing_source(
    repository: Path, provider: StructuredReviewProvider, command: tuple[str, ...], initialized: bool, flavor: str
) -> None:
    if flavor == "swift-app":
        (repository / "Example.xctestplan").write_text('{"testTargets": []}\n')
        (repository / "Package.swift").write_text("// swift-tools-version: 6.0\n")
    else:
        (repository / "package.json").write_text('{"name": "example-web-app", "scripts": {"test": "bun test"}}\n')
    if initialized:
        (repository / "agent-flow.config").write_text(f'[project]\nflavor = "{flavor}"\n')
    provider.complete(assessment(flavor))
    before = snapshot(repository)

    result = invoke(repository, *command, *([] if initialized else ["--flavor", flavor]))

    assert result.returncode == 0, result.stderr
    assert snapshot(repository) == before
    assert f"{flavor}-testing v{STANDARDS[flavor][0]['version']}" in provider.prompt.read_text()
    assert "--sandbox\nread-only\n" in provider.args.read_text()
    if command[0] == "agent":
        report = json.loads(result.stdout)
        assert report["flavor"] == flavor
        assert report["standard"] == STANDARDS[flavor][0]
        assert [entry["item"] for entry in report["areas"][0]["checklist"]] == [str(number) for number in range(1, 17)]
    else:
        assert "Testing: satisfied" in result.stdout
        assert f"{flavor}-testing v{STANDARDS[flavor][0]['version']}" in result.stdout


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("initialized", [False, True])
def test_typescript_backend_should_review_against_its_standard_without_changing_source(
    repository: Path, provider: StructuredReviewProvider, command: tuple[str, ...], initialized: bool
) -> None:
    (repository / "package.json").write_text('{"name": "example-service", "scripts": {"test": "vitest run"}}\n')
    if initialized:
        (repository / "agent-flow.config").write_text('[project]\nflavor = "typescript-backend"\n')
    provider.complete(assessment("typescript-backend"))
    before = snapshot(repository)

    result = invoke(repository, *command, *([] if initialized else ["--flavor", "typescript-backend"]))

    assert result.returncode == 0, result.stderr
    assert snapshot(repository) == before
    prompt = provider.prompt.read_text()
    assert "typescript-backend-testing v2" in prompt
    assert "Apply all 14 numbered checklist items" in prompt
    assert "python-backend-testing" not in prompt
    if command[0] == "agent":
        report = json.loads(result.stdout)
        assert report["standard"] == {"id": "typescript-backend-testing", "version": 2}
        assert [entry["item"] for entry in report["areas"][0]["checklist"]] == [str(number) for number in range(1, 15)]
    else:
        assert "Testing: satisfied" in result.stdout
        assert "typescript-backend-testing v2" in result.stdout


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda report: report["areas"][0]["checklist"].pop(),
        lambda report: report.update(standard={"id": "python-backend-testing", "version": 1}),
        lambda report: report.update(standard={"id": "typescript-backend-testing", "version": 1}),
    ],
    ids=["missing item", "python-backend id", "wrong version"],
)
def test_typescript_backend_should_reject_a_report_for_another_standard(
    repository: Path, provider: StructuredReviewProvider, corrupt: Any
) -> None:
    report = assessment("typescript-backend")
    corrupt(report)
    provider.complete(report)

    result = invoke(repository, "agent", "testing-review", "--flavor", "typescript-backend")

    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "testing_review_failed"


@pytest.mark.parametrize(
    "flavor,items",
    [("python-backend", 11), ("python-lib", 14), ("swift-app", 14), ("web-app", 14), ("typescript-backend", 16)],
)
def test_report_sized_for_another_standard_fails_with_json_error(
    repository: Path, provider: StructuredReviewProvider, flavor: str, items: int
) -> None:
    provider.complete(assessment(flavor, items))

    result = invoke(repository, "agent", "testing-review", "--flavor", flavor)

    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "testing_review_failed"


@pytest.mark.parametrize(
    "failure",
    [
        "version",
        "missing-item",
        "duplicate-item",
        "empty-evidence",
        "unknown-area",
        "failure-without-finding",
        "false-satisfied",
        "unverified",
        "unsafe-document",
        "malformed",
    ],
)
def test_invalid_or_false_completion_reports_fail_with_json_error(
    repository: Path, provider: StructuredReviewProvider, failure: str
) -> None:
    report = assessment()
    checklist = report["areas"][0]["checklist"]
    if failure == "version":
        report["standard"]["version"] = 1
    elif failure == "missing-item":
        checklist.pop()
    elif failure == "duplicate-item":
        checklist[-1] = checklist[0]
    elif failure == "empty-evidence":
        checklist[0]["evidence"] = ""
    elif failure == "unknown-area":
        report["findings"] = [{**gap(), "area": "unknown"}]
    elif failure == "failure-without-finding":
        checklist[6]["status"] = "needs work"
    elif failure == "false-satisfied":
        report["findings"] = [gap()]
    elif failure == "unverified":
        checklist[6]["status"] = "unverified"
    elif failure == "unsafe-document":
        report["documentation"][0]["path"] = "../testing.md"
    else:
        report = {"unexpected": True}
    provider.complete(report)

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib")

    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "testing_review_failed"
    assert "PRIVATE EXPLORATION" not in result.stdout + result.stderr


@pytest.mark.parametrize("status", ["needs work", "incomplete", "satisfied"])
def test_valid_reports_distinguish_gaps_incomplete_coverage_and_optional_suggestions(
    repository: Path, provider: StructuredReviewProvider, status: str
) -> None:
    report = assessment()
    report["status"] = status
    if status == "needs work":
        report["findings"] = [gap()]
        report["areas"][0]["checklist"][6]["status"] = "needs work"
    elif status == "incomplete":
        report["areas"][0]["checklist"][6]["status"] = "unverified"
    else:
        report["findings"] = [{**gap(), "kind": "suggestion"}]
    provider.complete(report)

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib")

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == status


def test_inconsistent_report_is_repaired_once_with_its_located_violations(
    repository: Path, provider: StructuredReviewProvider, tmp_path: Path
) -> None:
    inconsistent = assessment()
    inconsistent["areas"][0]["checklist"][6]["status"] = "needs work"
    inconsistent["findings"] = [{**gap(), "kind": "suggestion"}]
    repaired = assessment()
    repaired["status"] = "needs work"
    repaired["areas"][0]["checklist"][6]["status"] = "needs work"
    repaired["findings"] = [gap()]
    provider.complete(inconsistent, repaired)
    log = tmp_path / "transcripts/testing.log"

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib", "-o", str(log))

    assert result.returncode == 0, result.stderr
    assert provider.calls.read_text().splitlines() == ["launch", "launch"]
    violation = (
        "area 'public API', item 7: needs work without a gap or guidance-conflict finding for that area and item"
    )
    repair_prompt = provider.prompt.read_text()
    assert f"- {violation}" in repair_prompt
    assert json.dumps(inconsistent, indent=2) in repair_prompt
    assert "python-lib-testing v2" in repair_prompt
    assert "Review report has 1 contract violation; requesting one repair." in result.stderr
    report = json.loads(result.stdout)
    assert report["findings"] == [gap()]
    assert report["reviewer"]["session_id"] == "test-review-session"
    assert report["reviewer"]["repair"] == {"session_id": "test-review-session-2", "violations": [violation]}
    assert "test-review-session" in log.read_text() and "test-review-session-2" in log.read_text()


def test_report_still_inconsistent_after_repair_fails_with_every_violation(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    report = assessment()
    report["areas"][0]["checklist"][6]["status"] = "needs work"
    report["documentation"][0]["path"] = "../testing.md"
    provider.complete(report)

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib")

    assert result.returncode == 1
    assert provider.calls.read_text().splitlines() == ["launch", "launch"]
    message = json.loads(result.stdout)["error"]["message"]
    assert message.startswith("report repair failed: testing report violates its contract:")
    assert "- area 'public API', item 7: needs work without a gap" in message
    assert "- documentation proposal '../testing.md' requires a repository-relative Markdown path" in message


def test_transcript_and_verbose_mode_keep_machine_stdout_clean(
    repository: Path, provider: StructuredReviewProvider, tmp_path: Path
) -> None:
    log = tmp_path / "transcripts/testing.log"

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib", "--verbose", "-o", str(log))

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "satisfied"
    assert "PRIVATE EXPLORATION" in log.read_text() and "provider diagnostic" in log.read_text()
    assert "PRIVATE EXPLORATION" in result.stderr and "provider diagnostic" in result.stderr


@pytest.mark.parametrize("target", ["source", "symlink", "hardlink"])
def test_transcripts_cannot_overwrite_source_through_paths_or_aliases(
    repository: Path, provider: StructuredReviewProvider, tmp_path: Path, target: str
) -> None:
    source = repository / "tests/test_api.py"
    log = source if target == "source" else tmp_path / "outside.log"
    if target == "symlink":
        log.symlink_to(source)
    elif target == "hardlink":
        os.link(source, log)
    before = source.read_bytes()

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib", "-o", str(log))

    assert result.returncode != 0
    assert source.read_bytes() == before
    assert not provider.args.exists()


def test_provider_failure_propagates_exit_code_without_exposing_transcript(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    provider.complete(assessment(), returncode=7)

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib")

    assert result.returncode == 7
    assert "exited with status 7" in json.loads(result.stdout)["error"]["message"]
    assert provider.calls.read_text().splitlines() == ["launch"]
    assert "PRIVATE EXPLORATION" not in result.stdout + result.stderr


def test_explicit_claude_uses_its_configured_model_and_native_permissions(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    (repository / "agent-flow.config").write_text(
        '[project]\nflavor = "python-lib"\n[review.claude]\nmodel = "test-claude"\neffort = "medium"\n'
    )
    provider.complete(assessment(), provider="claude")

    result = invoke(repository, "agent", "testing-review", "--agent", "claude")

    assert result.returncode == 0, result.stderr
    args = provider.args.read_text().splitlines()
    assert args[args.index("--permission-mode") + 1] == "plan"
    assert "--json-schema" in args
    assert json.loads(result.stdout)["reviewer"]["model"] == "test-claude"


def test_conflicting_model_arguments_fail_before_provider_launch(
    repository: Path, provider: StructuredReviewProvider
) -> None:
    (repository / "agent-flow.config").write_text(
        '[project]\nflavor = "python-lib"\n[adapters.codex]\nargs = ["--model", "other"]\n'
    )

    result = invoke(repository, "agent", "testing-review")

    assert result.returncode != 0
    assert "conflicts with the review invocation" in json.loads(result.stdout)["error"]["message"]
    assert not provider.args.exists()


def test_testing_prompt_identifies_selected_standard_without_project_name(repository: Path) -> None:
    (repository / "agent-flow.config").write_text('[project]\nname = "Sensitive Name"\nflavor = "python-backend"\n')
    before = snapshot(repository)

    result = invoke(repository, "agent", "prompt", "testing-review", "--flavor", "python-lib")

    assert result.returncode == 0, result.stderr
    assert "python-lib-testing v2" in result.stdout
    assert "Sensitive Name" not in result.stdout and "python-backend" not in result.stdout
    assert snapshot(repository) == before


def test_registered_stealth_assessment_leaves_source_and_workflow_state_unchanged(
    tmp_path: Path, provider: StructuredReviewProvider
) -> None:
    directory = tmp_path / "stealth"
    directory.mkdir()
    world = Workspace(directory)
    world.init()
    world.env["PATH"] = f"{provider.directory}{os.pathsep}{world.env['PATH']}"
    before = snapshot(world.base)

    result = world.run("agent", "testing-review")

    assert json.loads(result.stdout)["reviewer"]["model"] == "gpt-6.2-sol"
    assert snapshot(world.base) == before
    assert provider.cwd.read_text().strip() == str(world.source)


@pytest.mark.parametrize("configuration", ['[project]\nflavor = "python-lib"\nunknown = true\n', "invalid toml ["])
def test_explicit_flavor_does_not_bypass_broken_configuration(
    repository: Path, provider: StructuredReviewProvider, configuration: str
) -> None:
    (repository / "agent-flow.config").write_text(configuration)
    before = snapshot(repository)

    result = invoke(repository, "agent", "testing-review", "--flavor", "python-lib")

    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["code"] == "testing_review_failed"
    assert snapshot(repository) == before
    assert not provider.args.exists()
