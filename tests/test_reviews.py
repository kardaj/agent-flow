"""Provider reviews exercised through disposable embedded installations."""

from __future__ import annotations

import json
import os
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


def review_command(gate: str, legacy: bool = False) -> list[str]:
    if legacy:
        return ["agent", "gate", "review", "--gate", gate + "-review"]
    return ["agent", "review", gate]


def make_target(root: Path) -> Path:
    target = root / "target brief.md"
    target.write_text("# Explicit target\n")
    return target


ALIGNMENT_COMMANDS = [("alignment-review",), ("agent", "alignment-review"), ("agent", "review", "alignment")]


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
    assert "canonical_docs.<id>.paths" in result.stderr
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
    marked = invoke(root, "agent", "gate", "mark-clean", "--target", str(brief), "--review-agent-id", "brief-reviewer")
    assert marked.returncode == 0, marked.stderr
    project.implement(brief.stem)
    current = project.config.paths.current
    before = {path: path.read_bytes() for path in current.rglob("*") if path.is_file()}
    target = root / "Ad hoc objective.md"
    target.write_text("# Objective\n\nFix the separate frobnicator.\n")

    result = invoke(root, *review_command("implementation", legacy), "--target", str(target), "--agent", provider)

    assert result.returncode == 0, result.stderr
    prompt = (root / "provider-prompt").read_text()
    assert "Target: Ad hoc objective.md" in prompt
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
    result = invoke(
        root, *command, "--target", str(target), "--agent", provider, "-o", "new logs/review transcript.log", cwd=nested
    )

    assert result.returncode == 0, result.stderr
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
    before = (root / "agent-flow.config").read_bytes()
    log = root / "override.log"
    log.write_text("old transcript")
    command = review_command(gate, legacy)
    result = invoke(root, *command, "--target", str(target), "--agent", "codex", "-o", str(log))
    assert result.returncode == 0, result.stderr
    assert "provider=codex" in result.stderr
    assert (root / "provider-args").read_text().splitlines() == [
        "exec",
        "--ephemeral",
        "--sandbox",
        "read-only",
        "--model",
        "gpt-6-luna",
        "-c",
        'model_reasoning_effort="xhigh"',
    ]
    assert log.read_text() == result.stdout
    assert (root / "agent-flow.config").read_bytes() == before
    saved_log = log.read_bytes()
    # The default still selects Claude, requires its own model, and preserves the prior log.
    result = invoke(root, *command, "--target", str(target), "-o", str(log))
    assert result.returncode == 1
    assert "model is required when Claude is selected" in result.stderr
    assert log.read_bytes() == saved_log
