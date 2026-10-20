# Align test practices with the testing policy

Replace test-time patches of agent-flow's own attributes with production seams (CliAdapters as the root Click context object; sync_project package_source), move the agent CLI fake into tests/fakes.py with per-instance state, and update docs/testing.md to allow CliRunner for parsing/output/fake-adapter launches, prefer real git in throwaway repositories, and restrict monkeypatch to process-environment boundaries.
