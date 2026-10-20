#!/bin/sh
set -eu
artifact_dir=changes/current/artifacts
trap 'result=$?; printf "%s\n" "$result" > "$artifact_dir/prompt-tweak-review.exit"' EXIT
.agent-flow/cli.sh agent review implementation --target "$artifact_dir/prompt-tweak-objective.md" -o "$artifact_dir/prompt-tweak-review.log" > "$artifact_dir/prompt-tweak-review-driver.log" 2>&1
