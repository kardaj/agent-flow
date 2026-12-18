"""Observe complete task selections at the native provider process boundary."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from fakes import StructuredReviewProvider
from test_architecture_review import assessment as architecture_assessment
from test_reviews import alignment_report
from test_testing_review import assessment

from agent_flow.defaults import ModelDefaults, codex_task_selection

TASKS = {
    "BRIEF": [("agent", "review", "brief"), ("agent", "gate", "review", "--gate", "brief-review")],
    "IMPLEMENTATION": [
        ("agent", "review", "implementation"),
        ("agent", "gate", "review", "--gate", "implementation-review"),
    ],
    "ALIGNMENT": [("alignment-review",), ("agent", "alignment-review"), ("agent", "review", "alignment")],
    "TESTING": [("testing-review",), ("agent", "testing-review"), ("agent", "review", "testing")],
    "ARCHITECTURE": [("architecture-review",), ("agent", "architecture-review"), ("agent", "review", "architecture")],
}
OVERRIDES = {
    "BRIEF": "gpt-6-luna:high",
    "IMPLEMENTATION": "gpt-6.1-sol:medium",
    "TESTING": "gpt-6-astra:high",
    "ARCHITECTURE": "gpt-6-astra:medium:fast",
}
REPORTS = {"TESTING": assessment, "ARCHITECTURE": architecture_assessment}


def report(task: str) -> dict[str, object]:
    return REPORTS.get(task, alignment_report)()


def invoke(root: Path, *args: str, **environment: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["agent-flow", *args], cwd=root, env={**os.environ, **environment}, capture_output=True, text=True
    )


@pytest.fixture
def policy_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, StructuredReviewProvider]:
    provider = StructuredReviewProvider(tmp_path / "providers")
    monkeypatch.setenv("PATH", f"{provider.directory}{os.pathsep}{os.environ['PATH']}")
    root = tmp_path / "project"
    root.mkdir()
    assert invoke(root, "init", "--no-agent").returncode == 0
    (root / "agent-flow.config").write_text(
        '[project]\nflavor="python-lib"\n[review.codex]\nmodel="legacy"\neffort="arbitrary"\n'
        '[alignment_review]\nmodel="old-alignment"\neffort="old-effort"\n'
        '[review.claude]\nmodel="test-claude"\neffort="medium"\n'
        '[canonical_docs.policy]\npaths=["docs/policy.md", "docs/unavailable.md"]\n'
    )
    (root / "docs").mkdir()
    (root / "docs/policy.md").write_text("# Policy\n")
    (root / "target.md").write_text("# Target\n")
    return root, provider


def command_arguments(task: str, command: tuple[str, ...]) -> list[str]:
    return [*command, "--agent", "codex", *(["--target", "target.md"] if task in {"BRIEF", "IMPLEMENTATION"} else [])]


def assert_selection(provider: StructuredReviewProvider, model: str, effort: str, tier: str | None) -> None:
    args = provider.args.read_text().splitlines()
    assert args[args.index("--model") + 1] == model
    assert f'model_reasoning_effort="{effort}"' in args
    assert args[args.index("--sandbox") + 1] == "read-only"
    tiers = [arg for arg in args if arg.startswith("service_tier=")]
    assert tiers == ([f'service_tier="{tier}"'] if tier else [])


@pytest.mark.parametrize(
    ("task", "command"), [(task, command) for task, commands in TASKS.items() for command in commands]
)
def test_task_aliases_launch_with_their_own_model_selection(
    policy_project: tuple[Path, StructuredReviewProvider], task: str, command: tuple[str, ...]
) -> None:
    root, provider = policy_project
    provider.complete(report(task))
    if task == "BRIEF":
        provider.brief_pair()
    before = (root / "agent-flow.config").read_bytes()
    other_tasks = {f"AGENT_FLOW_CODEX_{other}_REVIEW": "invalid-other-task" for other in TASKS if other != task}
    override = OVERRIDES.get(task, "ignored-model:medium:fast")
    environment = {**other_tasks, f"AGENT_FLOW_CODEX_{task}_REVIEW": override}
    result = invoke(root, *command_arguments(task, command), **environment)
    assert result.returncode == 0, result.stdout + result.stderr
    fields = ("gpt-6.2-sol:high" if task == "ALIGNMENT" else override).split(":")
    model, effort = fields[:2]
    tier = fields[2] if len(fields) == 3 else None
    assert_selection(provider, model, effort, tier)
    assert "model=" not in result.stderr and "effort=" not in result.stderr
    assert (root / "agent-flow.config").read_bytes() == before
    if task in {"ALIGNMENT", "TESTING", "ARCHITECTURE"} and command[0] == "agent":
        assert json.loads(result.stdout)["reviewer"] == {
            "provider": "codex",
            "model": model,
            "effort": effort,
            "session_id": "test-review-session",
            "repair": None,
        }
    if task == "ALIGNMENT":
        args = provider.args.read_text().splitlines()
        assert f'agents.default_subagent_model="{model}"' in args
        assert f'agents.default_subagent_reasoning_effort="{effort}"' in args
        prompt = provider.prompt.read_text()
        assert f"Documentation reviewer: model `{model}`, reasoning effort `{effort}`" in prompt
        assert f"Repository-alignment reviewer: model `{model}`, reasoning effort `{effort}`" in prompt
        assert "before waiting for either" in prompt
        assert "Code/test checklist workers:" not in prompt  # No checklist is configured here.
        rendered = invoke(root, "agent", "prompt", "alignment-review", **environment)
        assert rendered.returncode == 0 and rendered.stdout.rstrip() in prompt

    if command == TASKS[task][0]:
        restored = invoke(root, *command_arguments(task, command), **other_tasks)
        assert restored.returncode == 0, restored.stderr
        if task in {"ALIGNMENT", "TESTING", "ARCHITECTURE"}:
            assert_selection(provider, "gpt-6.2-sol", "high", None)
        else:
            assert_selection(provider, "gpt-6-luna", "xhigh", None)
        assert (root / "agent-flow.config").read_bytes() == before


@pytest.mark.parametrize("value", ["", "not:a:valid:value"])
def test_alignment_ignores_invalid_model_overrides(value: str) -> None:
    assert codex_task_selection("alignment-review", {"AGENT_FLOW_CODEX_ALIGNMENT_REVIEW": value}) == ModelDefaults(
        "gpt-6.2-sol", "high"
    )


@pytest.mark.parametrize(
    "value",
    ["", " ", "gpt-6-luna", ":high", "model:", "model:high:", "model:high:fast:extra", "model:unknown", "model::fast"],
)
def test_model_selection_rejects_malformed_overrides(value: str) -> None:
    with pytest.raises(ValueError, match=r"AGENT_FLOW_CODEX_TESTING_REVIEW: expected model:effort"):
        codex_task_selection("testing-review", {"AGENT_FLOW_CODEX_TESTING_REVIEW": value})


@pytest.mark.parametrize("task", OVERRIDES)
def test_invalid_task_selection_fails_before_launch_or_input_and_transcript_changes(
    policy_project: tuple[Path, StructuredReviewProvider], tmp_path: Path, task: str
) -> None:
    root, provider = policy_project
    transcript = tmp_path / "transcript.log"
    transcript.write_text("previous transcript")
    config = (root / "agent-flow.config").read_bytes()
    variable = f"AGENT_FLOW_CODEX_{task}_REVIEW"
    result = invoke(
        root, *command_arguments(task, TASKS[task][1]), "-o", str(transcript), **{variable: "model:unknown"}
    )
    assert result.returncode != 0
    assert variable in result.stderr and "model:effort[:tier]" in result.stderr
    assert not provider.args.exists()
    assert transcript.read_text() == "previous transcript"
    assert (root / "agent-flow.config").read_bytes() == config


@pytest.mark.parametrize("task", TASKS)
def test_provider_rejection_propagates_once_without_selection_fallback(
    policy_project: tuple[Path, StructuredReviewProvider], tmp_path: Path, task: str
) -> None:
    root, provider = policy_project
    provider.complete(report(task), returncode=29)
    transcript = tmp_path / "rejection.log"
    result = invoke(
        root,
        *command_arguments(task, TASKS[task][1]),
        "-o",
        str(transcript),
        **{f"AGENT_FLOW_CODEX_{task}_REVIEW": "unknown-model:high:unknown-tier"},
    )
    assert result.returncode == 29
    if task == "ALIGNMENT":
        assert_selection(provider, "gpt-6.2-sol", "high", None)
    else:
        assert_selection(provider, "unknown-model", "high", "unknown-tier")
    assert provider.calls.read_text().splitlines() == ["launch"] * (2 if task == "BRIEF" else 1)
    assert "provider diagnostic" in transcript.read_text()
    assert "PRIVATE EXPLORATION" in transcript.read_text()


@pytest.mark.parametrize("task", TASKS)
def test_claude_reviews_ignore_malformed_codex_task_environment(
    policy_project: tuple[Path, StructuredReviewProvider], task: str
) -> None:
    root, provider = policy_project
    provider.complete(report(task), provider="claude")
    if task == "BRIEF":
        provider.brief_pair(provider="claude")
    arguments = command_arguments(task, TASKS[task][1])
    arguments[arguments.index("codex")] = "claude"
    environment = {f"AGENT_FLOW_CODEX_{other}_REVIEW": "" for other in TASKS}
    result = invoke(root, *arguments, **environment)
    assert result.returncode == 0, result.stdout + result.stderr
    args = provider.args.read_text().splitlines()
    assert args[args.index("--model") + 1] == "test-claude"
    assert args[args.index("--effort") + 1] == "medium"
    assert args[args.index("--permission-mode") + 1] == "plan"


def test_owner_launch_ignores_malformed_codex_task_environment(
    policy_project: tuple[Path, StructuredReviewProvider],
) -> None:
    root, provider = policy_project
    provider.complete({})
    result = invoke(
        root, "configure", "--provider", "codex", **{f"AGENT_FLOW_CODEX_{task}_REVIEW": "" for task in TASKS}
    )
    assert result.returncode == 0, result.stderr
    args = provider.args.read_text().splitlines()
    assert "--model" not in args
    assert not any("model_reasoning_effort=" in arg for arg in args)


@pytest.mark.parametrize("effort", ["none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"])
def test_model_selection_accepts_supported_efforts(effort: str) -> None:
    selection = codex_task_selection(
        "testing-review", {"AGENT_FLOW_CODEX_TESTING_REVIEW": f" future-model : {effort} : fast "}
    )
    assert selection == ModelDefaults("future-model", effort, "fast")


def test_uninitialized_testing_accepts_effort_and_whitespace_without_creating_files(
    policy_project: tuple[Path, StructuredReviewProvider], tmp_path: Path
) -> None:
    _, provider = policy_project
    root = tmp_path / "uninitialized"
    root.mkdir()
    provider.complete(assessment())
    result = invoke(
        root,
        "agent",
        "testing-review",
        "--flavor",
        "python-lib",
        AGENT_FLOW_CODEX_TESTING_REVIEW=" future-model : persistent : fast ",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert_selection(provider, "future-model", "persistent", "fast")
    assert json.loads(result.stdout)["reviewer"]["model"] == "future-model"
    assert list(root.iterdir()) == []


def test_native_model_and_effort_text_remains_unfiltered_in_gate_output_and_transcript(
    policy_project: tuple[Path, StructuredReviewProvider], tmp_path: Path
) -> None:
    root, provider = policy_project
    native_text = "Provider findings: model=native-model effort=native-effort"
    provider.complete({"summary": native_text})
    transcript = tmp_path / "native.log"
    result = invoke(root, "agent", "review", "implementation", "--target", "target.md", "-o", str(transcript))
    assert result.returncode == 0, result.stderr
    assert native_text in result.stdout and native_text in transcript.read_text()
    assert "model=" not in result.stderr and "effort=" not in result.stderr
