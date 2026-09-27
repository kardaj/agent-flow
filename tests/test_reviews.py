"""Provider reviews exercised through disposable embedded installations."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from agent_flow.project import Project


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
            ": > provider-args\n"
            'while [ "$#" -gt 1 ]; do printf "%s\\n" "$1" >> provider-args; shift; done\n'
            'if [ "$1" = "-" ]; then cat > provider-prompt; else printf "%s" "$1" > provider-prompt; fi\n'
            "touch provider-launched\n"
            'printf "%s\\n" "session-id: review-123" "progress: inspecting workspace"\n'
            'printf "%s\\n" "provider diagnostic" >&2\n'
            'if [ "${REVIEW_LARGE_OUTPUT:-}" ]; then head -c 200000 /dev/zero | tr "\\000" x; fi\n'
            'printf "%s\\n" "review findings: complete"\n'
            "touch provider-finished\n"
            'exit "${REVIEW_EXIT:-0}"\n'
        )
        executable.chmod(0o755)
    configure_review(tmp_path)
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
    return subprocess.run(
        [str(root / ".agent-flow" / "cli.sh"), *args],
        cwd=cwd or root,
        env={**os.environ, **env},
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
    assert "Do not edit files." in prompt
    assert "mark gates clean" in prompt
    assert "spawn further agents" in prompt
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
            "legacy model",
            "-c",
            'model_reasoning_effort="medium"',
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


def test_configured_default_override_settings_and_sync_are_durable(review_project: Path) -> None:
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
        assert saved["review"] == data["review"]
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
    assert args[-4:] == ["--model", "codex dedicated", "-c", 'model_reasoning_effort="max"']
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
        "outside-target",
        "missing-command",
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
    elif scenario == "outside-target":
        outside = root.parent / "outside.md"
        outside.write_text("outside")
        command += ["--target", str(outside)]
    elif scenario == "missing-command":
        data["adapters"]["codex"]["command"] = str(root / "unavailable executable")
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
    assert f"configured {provider} command not found: {missing}" in result.stderr
    assert log.read_text() == "preserve"
    assert not (root / "provider-launched").exists()


@pytest.mark.parametrize("gate", ["brief", "implementation"])
def test_brief_requires_target_but_implementation_allows_ad_hoc(review_project: Path, gate: str) -> None:
    result = invoke(review_project, *review_command(gate))
    assert result.returncode == (2 if gate == "brief" else 0)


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


@pytest.mark.parametrize("alias", ["equal", "symlink", "hardlink"])
@pytest.mark.parametrize(
    "scenario",
    [
        "brief-target",
        "implementation-target-only",
        "implementation-current-no-target",
        "implementation-current-distinct-target",
        "implementation-target-distinct-current",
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
PROTECTED_CASES = [
    (provider, form)
    for provider, flags in (("codex", CODEX_PROTECTED), ("claude", CLAUDE_PROTECTED))
    for flag in flags
    for form in (
        [flag, "value"],
        [flag + "=value"],
        [flag + "value"] if flag.startswith("-") and not flag.startswith("--") else [flag],
    )
]
PROTECTED_CASES += [
    ("codex", form)
    for key in ("model", "model_reasoning_effort", "sandbox_mode", "sandbox_permissions", "approval_policy")
    for form in (
        ["--config", f'{key}="value"'],
        [f'--config={key}="value"'],
        ["-c", f'{key}="value"'],
        [f'-c{key}="value"'],
        [f'-c={key}="value"'],
    )
]
PROTECTED_CASES += [
    ("codex", ["-ymlegacy model"]),
    ("claude", ["-dp"]),
    ("codex", ["--sandbox", "read-only"]),
    ("claude", ["--permission-mode=plan"]),
]


@pytest.mark.parametrize(("provider", "extra_args"), PROTECTED_CASES)
def test_protected_review_options_are_rejected_before_truncation(
    review_project: Path, provider: str, extra_args: list[str]
) -> None:
    root = review_project
    data = tomllib.loads((root / "agent-flow.config").read_text())
    data["adapters"][provider]["args"] = extra_args
    write_config_text(root / "agent-flow.config", data)
    # Sync must preserve owner configuration rather than migrate or reject it globally.
    assert invoke(root, "sync").returncode == 0
    assert tomllib.loads((root / "agent-flow.config").read_text())["adapters"][provider]["args"] == extra_args
    log = root / "review.log"
    log.write_text("previous review")
    result = invoke(root, "agent", "review", "implementation", "--agent", provider, "-o", str(log))
    assert result.returncode == 1
    assert "conflicts with the review invocation" in result.stderr
    assert f"dedicated review.{provider}" in result.stderr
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
sys.path.insert(0, str(Path.cwd() / ".agent-flow" / "agent-flow.pyz"))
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
cli.SubprocessAgentCliAdapter = lambda: SubprocessAgentCliAdapter(log_opener=FailingWriter)
cli.embedded_main()
""")
    result = subprocess.run(
        [sys.executable, str(driver), "agent", "review", "implementation", "--agent", provider, "-o", "partial.log"],
        cwd=root,
        env={**os.environ, "REVIEW_LARGE_OUTPUT": "1", "REVIEW_EXIT": str(exit_code)},
        capture_output=True,
        text=True,
        check=False,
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
    for name, command in (("clarify", "brief --target <brief>"), ("implement", "implementation")):
        prompt = invoke(root, "agent", "prompt", name).stdout
        assert f"agent review {command} -o <log>" in prompt
        assert "--agent codex|claude" in prompt
        assert "-o/--output" in prompt
        assert "configured separate independent read-only review agent" in prompt
        assert "reviewer prompt, provider, model, reasoning effort" in prompt
        assert "Self-review, a lower-tier reviewer" in prompt
        assert "Wait for the reviewer result" in prompt
        assert "agent gate mark-clean" in prompt
        assert "report a blocker and do not claim" in prompt


@pytest.mark.parametrize(
    ("table", "field", "value"),
    [
        ("review", "provider", "other"),
        ("review.codex", "model", 42),
        ("review.codex", "effort", ""),
        ("review.claude", "model", ""),
        ("review.claude", "effort", "unsupported"),
        ("adapters", "default", "gemini"),
        ("adapters.claude", "mode", "batch"),
        ("adapters.claude", "command", ""),
        ("adapters.claude", "args", [3]),
    ],
)
def test_new_settings_are_validated_without_rewriting_configuration(
    review_project: Path, table: str, field: str, value: object
) -> None:
    root = review_project
    data = tomllib.loads((root / "agent-flow.config").read_text())
    settings = data
    for key in table.split("."):
        settings = settings.setdefault(key, {})
    settings[field] = value
    intended = root / "intended.config"
    write_config_text(intended, data)
    before = (root / "agent-flow.config").read_bytes()
    result = invoke(root, "agent", "validate", "config", "--intended", str(intended))
    validation = json.loads(result.stdout)
    assert not validation["ok"]
    assert any(error["path"] == f"{table}.{field}" for error in validation["errors"])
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
        "gpt-5.5",
        "-c",
        'model_reasoning_effort="high"',
    ]
    assert log.read_text() == result.stdout
    assert (root / "agent-flow.config").read_bytes() == before
    saved_log = log.read_bytes()
    # The default still selects Claude, requires its own model, and preserves the prior log.
    result = invoke(root, *command, "--target", str(target), "-o", str(log))
    assert result.returncode == 1
    assert "model is required when Claude is selected" in result.stderr
    assert log.read_bytes() == saved_log
