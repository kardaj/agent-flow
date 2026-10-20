#!/bin/sh

verify() {
    uv run --active ruff format --check agent_flow tests &&
    uv run --active ruff check agent_flow tests &&
    uv run --active mypy agent_flow &&
    uv run --active pytest tests
}

verify > changes/current/artifacts/implementation-recovery-checks.log 2>&1
task_verification_status=$?
printf '%s\n' "$task_verification_status" > changes/current/artifacts/implementation-recovery-checks.exit
exit "$task_verification_status"
