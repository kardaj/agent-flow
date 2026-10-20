# Objective

Match the user's dotfiles setup: set `tool.uv.upgrade = true`, ignore `uv.lock`, and remove the tracked lockfile. Keep normal uv project management and the existing harness-factory `main` branch source for `harness-manifest`. Future resolutions must refresh dependencies rather than reuse locked commits. This is an ad hoc user request; leave managed brief and execution state unchanged.

Verification evidence and the first review's disposition are in the adjacent `unlocked-dependencies-review-resolution.md`, `unlocked-dependencies-smoke.log`, and `unlocked-dependencies-smoke.exit` artifacts. The scoped final files are `pyproject.toml`, `.gitignore`, and `docs/harness-integration.md`, with `uv.lock` removed from tracking. The implementation is already committed by an external actor; review the final files against this objective even when `git diff` is empty.
