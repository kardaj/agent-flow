#!/bin/sh
set -eu
artifact_dir=changes/current/artifacts
trap 'result=$?; printf "%s\n" "$result" > "$artifact_dir/prompt-audit-checks.exit"' EXIT
uv run --active ruff format --check agent_flow tests > "$artifact_dir/prompt-audit-format.log" 2>&1
uv run --active ruff check agent_flow tests > "$artifact_dir/prompt-audit-lint.log" 2>&1
uv run --active mypy agent_flow > "$artifact_dir/prompt-audit-types.log" 2>&1
uv run --active pytest tests > "$artifact_dir/prompt-audit-tests.log" 2>&1
