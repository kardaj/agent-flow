#!/bin/sh
set -eu
artifact_dir=changes/current/artifacts
trap 'result=$?; printf "%s\n" "$result" > "$artifact_dir/prompt-tweak-checks.exit"' EXIT
uv sync --python 3.12 > "$artifact_dir/prompt-tweak-sync.log" 2>&1
uv run --active ruff format --check agent_flow tests > "$artifact_dir/prompt-tweak-format.log" 2>&1
uv run --active ruff check agent_flow tests > "$artifact_dir/prompt-tweak-lint.log" 2>&1
uv run --active mypy agent_flow > "$artifact_dir/prompt-tweak-types.log" 2>&1
uv run --active pytest tests > "$artifact_dir/prompt-tweak-tests.log" 2>&1
