#!/bin/sh
set -eu
artifact_dir=changes/current/artifacts
trap 'result=$?; printf "%s\n" "$result" > "$artifact_dir/prompt-audit-review.exit"' EXIT
.agent-flow/cli.sh agent review implementation --target "$artifact_dir/prompt-audit-fixes-objective.md" -o "$artifact_dir/prompt-audit-review.log" > "$artifact_dir/prompt-audit-review-driver.log" 2>&1
