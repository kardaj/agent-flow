"""Check that the real provider CLIs still accept the flags agent-flow passes them.

Provider stubs on `PATH` replay output; they cannot notice a provider renaming or dropping a flag. This opt-in check
runs the installed `codex` and `claude` executables' help output, which needs no credentials. Enable it with
`AGENT_FLOW_PROVIDER_CONTRACT=codex,claude` (or a subset).
"""

from __future__ import annotations

import itertools
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from agent_flow.adapters import PROVIDERS
from agent_flow.adapters.commit_subject import subject_args
from agent_flow.adapters.structured_review import structured_output_args
from agent_flow.workflow import add_dir_args

# Captured at import, before the autouse fixture puts provider stubs first on PATH.
HOST_PATH = os.environ.get("PATH", "")
SELECTED = {name.strip() for name in os.environ.get("AGENT_FLOW_PROVIDER_CONTRACT", "").split(",") if name.strip()}
HELP_FLAG = re.compile(r"(?<![\w-])(--?[A-Za-z][\w-]*)")


def _flags(argv: list[str]) -> set[str]:
    return {arg for arg in argv if arg.startswith("-") and arg != "-"}


def _subcommand(argv: list[str]) -> tuple[str, ...]:
    return tuple(itertools.takewhile(lambda arg: not arg.startswith("-"), argv))


@pytest.mark.parametrize("provider", sorted(PROVIDERS))
def test_real_provider_cli_lists_every_flag_agent_flow_passes(provider: str, tmp_path: Path) -> None:
    if provider not in SELECTED:
        pytest.skip(f"set AGENT_FLOW_PROVIDER_CONTRACT to include {provider} to check the real CLI")
    spec = PROVIDERS[provider]
    executable = shutil.which(spec.default_command, path=HOST_PATH)
    assert executable is not None, f"{spec.default_command} is not on the host PATH"
    invocations = [
        *(spec.launch_args(mode, add_dir_args([tmp_path])) for mode in ("interactive", "exec")),
        [*spec.review_args([], "contract-check-model", "high"), *structured_output_args(provider, {}, tmp_path)],
    ]
    if provider == "codex":
        invocations += [
            ["queue", "--thread", "test-thread", "--message", "test-message", "--resume"],
            subject_args(tmp_path / "subject.schema.json", tmp_path / "response.json"),
            spec.review_args(["--skip-git-repo-check"], "contract-check-model", "high"),
        ]
    help_flags: dict[tuple[str, ...], set[str]] = {}
    missing: list[str] = []

    for argv in invocations:
        subcommand = _subcommand(argv)
        if subcommand not in help_flags:
            help_text = subprocess.run(
                [executable, *subcommand, "--help"], capture_output=True, text=True, check=True, timeout=60
            ).stdout
            help_flags[subcommand] = set(HELP_FLAG.findall(help_text))
        missing += [" ".join([*subcommand, arg]) for arg in _flags(argv) - help_flags[subcommand]]

    assert sorted(set(missing)) == [], f"{provider} --help no longer lists: {sorted(set(missing))}"
