"""Check that the real provider CLIs still accept the flags agent-flow passes them.

Provider stubs on `PATH` replay output; they cannot notice a provider renaming or dropping a flag. This opt-in check
runs the installed `codex` and `claude` executables' help output, which needs no credentials. Enable it with
`AGENT_FLOW_PROVIDER_CONTRACT=codex,claude` (or a subset).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from agent_flow.adapters import PROVIDERS
from agent_flow.adapters.structured_review import structured_output_args
from agent_flow.workflow import add_dir_args

# Captured at import, before the autouse fixture puts provider stubs first on PATH.
HOST_PATH = os.environ.get("PATH", "")
SELECTED = {name.strip() for name in os.environ.get("AGENT_FLOW_PROVIDER_CONTRACT", "").split(",") if name.strip()}
HELP_FLAG = re.compile(r"(?<![\w-])(--?[A-Za-z][\w-]*)")


def _flags(args: list[str]) -> set[str]:
    return {arg for arg in args if arg.startswith("-")}


@pytest.mark.parametrize("provider", sorted(PROVIDERS))
def test_real_provider_cli_lists_every_flag_agent_flow_passes(provider: str, tmp_path: Path) -> None:
    if provider not in SELECTED:
        pytest.skip(f"set AGENT_FLOW_PROVIDER_CONTRACT to include {provider} to check the real CLI")
    spec = PROVIDERS[provider]
    executable = shutil.which(spec.default_command, path=HOST_PATH)
    assert executable is not None, f"{spec.default_command} is not on the host PATH"
    subcommand = [arg for arg in spec.exec_args if not arg.startswith("-")]
    passed_flags = (
        _flags(spec.launch_args("exec", add_dir_args([tmp_path])))
        | _flags(spec.review_args([], "contract-check-model", "high"))
        | _flags(structured_output_args(provider, {}, tmp_path))
    )

    help_text = subprocess.run(
        [executable, *subcommand, "--help"], capture_output=True, text=True, check=True, timeout=60
    ).stdout

    missing = sorted(passed_flags - set(HELP_FLAG.findall(help_text)))
    assert missing == [], f"{provider} --help no longer lists: {missing}"
