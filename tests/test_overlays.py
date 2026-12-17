"""Installed CLI contracts for scoped configuration."""

import json
from pathlib import Path

import pytest
from fakes import WorkflowWorkspace


def test_detached_explicit_execution_selects_only_its_own_override(world):
    w = world
    patch(w, 'project.name="checkout"', "checkout")
    patch(w, 'project.name="main"', "local")
    brief = w.reviewed_brief()
    first = w.implement_and_read_current(brief.stem)["execution"]["id"]
    patch(w, 'project.name="first"', "execution")
    w.switch_branch("feature")
    w.mark("brief-review", brief)
    second = w.implement_and_read_current(brief.stem)["execution"]["id"]
    patch(w, 'project.name="second"', "execution")
    w.switch_branch("")
    assert effective(w)["project"]["name"] == "checkout"
    for attempt, expected in [(first, "first"), (second, "second")]:
        args = ("agent", "--execution", attempt, "config")
        assert w.json(*args, "diff", "--scope", "execution")["settings"]["project"]["name"] == expected
        assert w.json(*args, "show", "--effective")["settings"]["project"]["name"] == expected
        for scope in ("branch", "local"):
            assert "detached" in w.run(*args, "diff", "--scope", scope, ok=False).stderr
    w.switch_branch("main")
    assert effective(w)["project"]["name"] == "first"


@pytest.fixture
def world(tmp_path):
    w = WorkflowWorkspace(tmp_path)
    w.init()
    return w


def apply(w, *args, cwd=None):
    preview = w.json("agent", *args, cwd=cwd)
    assert not preview["applied"]
    assert w.json("agent", *args, "--approve", preview["approval"], cwd=cwd)["applied"]
    return preview


def patch(w, text, scope="local", cwd=None):
    file = w.base / "patch.toml"
    file.write_text(text)
    return apply(w, "configure", "--scope", scope, "--patch", str(file), cwd=cwd)


def effective(w, cwd=None):
    return w.json("agent", "config", "show", "--effective", cwd=cwd)["settings"]


def rule_source(w):
    sources = w.json("agent", "config", "show", "--effective")["sources"]
    return next(row for row in sources if row["key"] == ["components", "sdk", "documentation", "sdk/doc.md"])


def test_agent_help_includes_scoped_invocations_and_outputs(world):
    page = " ".join(world.run("agent", "--help").stdout.split())
    for example, keys in [
        ("config show --effective", "context settings sources"),
        ("config diff --scope local", "context scope target diff settings"),
        ("config clear --scope local", "context scope target diff impact approval applied"),
        ("config promote --to project", "context scope target diff impact approval applied retirable"),
        ("configure --patch candidate.toml", "context scope target diff impact approval applied"),
    ]:
        leaf = example.split(" --")[0]
        help_text = " ".join(world.run("agent", *leaf.split(), "--help").stdout.split())
        for output in (page, help_text):
            assert f"agent-flow agent {example}" in output
            assert keys in output
    for option in (
        "--member",
        "--effective",
        "--scope",
        "--to",
        "--only",
        "--retire",
        "--patch",
        "--intended",
        "--remove",
        "--provider",
        "--approve",
    ):
        assert option in page


@pytest.mark.parametrize("scope", ["branch", "project", "checkout", "local"])
def test_launched_configure_preserves_requested_scope(world, scope):
    w = world
    w.run("configure", "--scope", scope)
    prompt = json.loads((w.base / "provider.json").read_text())["args"][-1]
    assert f"config diff --scope {scope}\u0060" in prompt
    assert f"configure --scope {scope} --patch FILE" in prompt
    if scope != "local":
        assert "--scope local" not in prompt


def test_registered_configure_prompt_preserves_selection(world):
    w = world
    args = ("prompt", "configure")
    prompt = w.run("agent", *args).stdout
    assert "--approve TOKEN" in prompt and "Validate, replace, and sync" not in prompt
    assert "Configure agent-flow at" not in prompt
    assert "recover explicit choices from that raw file" not in prompt
    assert "config clear --scope local" in prompt
    config = w.json("agent", "paths")["config"]
    for selection in (("--config", config), ("--mode", "embedded")):
        assert "Validate, replace, and sync" in w.run("agent", *selection, *args).stdout


def test_exact_scope_order_and_execution_ownership(world):
    w = world
    other = w.base / "other"
    w.add_checkout(other)
    original = (w.source / "source.txt").read_bytes()
    patch(w, 'project.name="branch"', "branch")
    patch(w, 'project.name="checkout"', "checkout")
    local = patch(w, 'project.name="local"')
    assert Path(local["target"]).is_relative_to(w.state)
    assert list(w.source.iterdir()) == [w.source / "source.txt"]
    assert (w.source / "source.txt").read_bytes() == original
    assert effective(w, other)["project"]["name"] == "branch"
    assert effective(w)["project"]["name"] == "local"
    w.switch_branch("feature")
    assert effective(w)["project"]["name"] == "checkout"
    w.switch_branch("main")
    assert effective(w)["project"]["name"] == "local"
    assert "execution" in w.run("config", "diff", "--scope", "execution", ok=False).stderr
    brief = w.reviewed_brief()
    w.implement_and_read_current(brief.stem)
    patch(w, 'project.name="attempt"\nworkflow.sequence_digits=5', "execution")
    for scope in ("branch", "checkout", "local"):
        report = w.json("agent", "config", "diff", "--scope", scope)
        assert report["scope"] == scope
        assert report["settings"]["project"]["name"] == scope
        assert "workflow" not in report["settings"]
        assert report["diff"] == [{"key": ["project", "name"], "value": scope}]
    assert w.json("config", "diff", "--scope", "execution")["diff"] == [
        {"key": ["project", "name"], "value": "attempt"},
        {"key": ["workflow", "sequence_digits"], "value": 5},
    ]
    assert effective(w)["project"]["name"] == "attempt"
    assert effective(w, other)["project"]["name"] == "branch"
    assert (
        "another checkout"
        in w.run(
            "agent", "--execution", w.json("agent", "current")["execution"]["id"], "config", "diff", cwd=other, ok=False
        ).stderr
    )


def test_runtime_defaults_explain_effective_values_without_persisting_them(world):
    w = world
    report = w.json("agent", "config", "show", "--effective")
    assert report["settings"]["workflow"]["sequence_digits"] == 4
    key = ["workflow", "sequence_digits"]
    assert {"key": key, "scope": "default", "removed": False} in report["sources"]
    brief = w.reviewed_brief()
    preview = patch(w, "workflow.sequence_digits=4")
    assert set(preview["impact"]["gates"].values()) == {"unaffected"}
    assert (
        w.json("agent", "gate", "status", "--gate", "brief-review", "--target", str(brief))["state"]
        == "QUALITY_GATE_FRESH"
    )
    assert {"key": key, "scope": "local", "removed": False} in w.json("config", "show", "--effective")["sources"]


def test_empty_sparse_tables_preserve_inherited_siblings_and_rules(world):
    w = world
    (w.source / "guide.md").write_text("guide")
    patch(
        w,
        '[workflow]\nsequence_digits=5\nstart_launches_agent=false\n[documentation]\n"guide.md"={role="guide"}',
        "branch",
    )
    before = effective(w)
    preview = patch(w, "[workflow]\n[documentation]\n[adapters.codex]")
    assert preview["diff"] == []
    assert effective(w) == before
    assert not Path(preview["target"]).exists()
    apply(w, "configure", "--remove", "workflow.sequence_digits")
    assert effective(w)["workflow"]["start_launches_agent"] is False
    report = w.json("agent", "config", "show", "--effective")
    assert report["settings"]["workflow"]["sequence_digits"] == 4
    assert {
        (row["scope"], row["removed"]) for row in report["sources"] if row["key"] == ["workflow", "sequence_digits"]
    } == {("local", True), ("default", False)}


def test_glob_replacement_preserves_exact_winner_and_provenance(world):
    w = world
    (w.source / "docs").mkdir()
    for path in ("docs/a.md", "docs/b.md"):
        (w.source / path).write_text("guide")
    w.set_files("docs/a.md", "docs/b.md")
    patch(
        w,
        '[documentation]\n"docs/*.md"={role="guide",label="behavior"}\n"docs/a.md"={role="standard",label="testing"}',
        "branch",
    )
    patch(w, 'documentation."docs/*.md"={role="reference"}')
    entries = {row["path"]: row for row in w.json("agent", "docs", "map")["entries"]}
    assert entries["docs/a.md"]["label"] == "testing"
    assert entries["docs/b.md"]["role"] == "reference" and entries["docs/b.md"]["label"] is None
    origins = {row["key"][-1]: row["scope"] for row in w.json("config", "show", "--effective")["sources"]}
    assert origins["docs/*.md"] == "local" and origins["docs/a.md"] == "branch"
    apply(w, "configure", "--remove", "documentation.docs/*.md")
    assert set(effective(w)["documentation"]) == {"docs/a.md"}
    apply(w, "config", "clear", "--scope", "local")
    assert effective(w)["documentation"]["docs/*.md"]["label"] == "behavior"


def test_rule_replacement_removal_clear_and_conflict(world):
    w = world
    (w.source / "sdk").mkdir()
    (w.source / "sdk/doc.md").write_text("guide")
    patch(
        w,
        '[components.sdk]\npath="sdk"\nflavor="python-lib"\n[components.sdk.documentation]\n"sdk/doc.md"={role="guide",label="behavior"}\n[adapters.codex]\nargs=["first","second"]\ncommand="test-cli"',
        "branch",
    )
    patch(w, '[components.sdk.documentation]\n"sdk/doc.md"={role="reference"}\n[adapters.codex]\nargs=["new"]')
    assert rule_source(w)["scope"] == "local" and not rule_source(w)["removed"]
    data = effective(w)
    assert data["components"]["sdk"]["documentation"]["sdk/doc.md"] == {"role": "reference"}
    assert data["adapters"]["codex"]["args"] == ["new"]
    assert data["adapters"]["codex"]["command"] == "test-cli"
    assert data["adapters"]["codex"]["mode"] == "interactive"
    apply(w, "configure", "--remove", "components.sdk.documentation.sdk/doc.md")
    assert rule_source(w)["scope"] == "local" and rule_source(w)["removed"]
    assert "documentation" not in effective(w)["components"]["sdk"]
    assert w.json("config", "diff", "--scope", "local")["diff"] == [
        {"key": ["adapters", "codex", "args"], "value": ["new"]},
        {"key": ["components", "sdk", "documentation", "sdk/doc.md"], "value": None},
    ]
    args = ("config", "clear", "--scope", "local")
    preview = w.json(*args)
    patch(w, 'project.name="competing"', "checkout")
    assert "Refresh preview" in w.run(*args, "--approve", preview["approval"], ok=False).stderr
    apply(w, *args)
    assert rule_source(w)["scope"] == "branch" and not rule_source(w)["removed"]
    assert effective(w)["components"]["sdk"]["documentation"]["sdk/doc.md"]["label"] == "behavior"


def test_missing_overlay_heading_identifies_owner_and_preserves_saved_layers(world):
    w = world
    project = Path(w.json("agent", "paths")["config"])
    checkout = Path(patch(w, 'project.name="broader"', "checkout")["target"])
    guide = w.source / "AGENTS.md"
    guide.write_text("# Testing\n")
    local = Path(patch(w, 'test_review.checklist_path="AGENTS.md"\ntest_review.checklist_section="Testing"')["target"])
    saved = {path: path.read_bytes() for path in (project, checkout, local)}
    guide.write_text("# Other\n")
    error = w.run("agent", "prompt", "review", ok=False).stderr
    for part in (
        "example/project",
        str(w.source),
        "branch main",
        "AGENTS.md",
        "Testing",
        "Restore",
        "'test_review.checklist_section': 'local'",
    ):
        assert part in error, error
    assert {path: path.read_bytes() for path in saved} == saved


def test_inherited_missing_map_stays_visible_with_unrelated_overlay(world):
    w = world
    base = Path(w.json("agent", "paths")["config"])
    base.write_text('documentation."moved.md"={role="guide"}')
    patch(w, 'project.name="local"')
    entries = w.json("agent", "docs", "map")["entries"]
    assert any(row["path"] == "moved.md" for row in entries)
    assert effective(w)["project"]["name"] == "local"


def test_feature_guidance_is_offline_and_never_leaks_to_develop_or_explicit_files(world):
    w = world
    config = Path(w.json("agent", "paths")["config"])
    original = config.read_bytes()
    docs = ["BEHAVIORS.md", *[f"docs/testing/{n}.md" for n in range(3)]]
    (w.source / "docs/testing").mkdir(parents=True)
    for path in docs:
        (w.source / path).write_text("feature only")
    (w.source / "AGENTS.md").write_text("# Testing\n")
    patch(
        w,
        '[test_review]\nchecklist_path="AGENTS.md"\nchecklist_section="Testing"\n[documentation]\n'
        + "".join(f'"{d}"={{role="guide",label="testing"}}\n' for d in docs),
    )
    assert "BEHAVIORS.md" in w.run("agent", "prompt", "review").stdout
    brief = Path(w.run("new", "policy").stdout.strip())
    gate = Path(w.mark("brief-review", brief)["record"])
    before = gate.read_bytes()
    (w.source / docs[0]).unlink()
    for kind in ("brief", "implementation"):
        refused = w.run("agent", "review", kind, "--target", str(brief), ok=False)
        assert "BEHAVIORS.md" in refused.stderr
        assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
        assert gate.read_bytes() == before
    error = w.run("agent", "prompt", "review", ok=False).stderr
    assert all(v in error for v in ("local", "main", "BEHAVIORS.md", "example/project"))
    (w.source / "agent-flow.config").write_bytes(original)
    assert w.json("agent", "discover")["storage"]["mode"] == "embedded"
    assert "BEHAVIORS.md" in w.run("agent", "--mode", "stealth", "discover", ok=False).stderr
    assert "BEHAVIORS.md" not in w.run("agent", "--config", str(config), "prompt", "review").stdout
    for path in [*docs[1:], "AGENTS.md"]:
        (w.source / path).unlink()
    w.switch_branch("develop")
    for mode in ("review-brief", "review"):
        assert "BEHAVIORS.md" not in w.run("agent", "--mode", "stealth", "prompt", mode).stdout
    assert config.read_bytes() == original


@pytest.mark.parametrize(
    "value",
    [
        'documentation."../outside.md"={role="guide"}',
        'test_review.checklist_path="source.txt"\ntest_review.checklist_section="Testing"',
    ],
)
def test_invalid_or_detached_update_preserves_saved_layers(world, value):
    w = world
    project = Path(w.json("agent", "paths")["config"])
    broader = Path(patch(w, 'project.name="broader"', "checkout")["target"])
    brief = Path(w.run("new", "preserved").stdout.strip())
    gate = Path(w.mark("brief-review", brief)["record"])
    before = project.read_bytes(), broader.read_bytes(), gate.read_bytes()
    file = w.base / "bad.toml"
    file.write_text(value)
    target = Path(w.json("config", "diff")["target"])
    w.run("configure", "--patch", str(file), ok=False)
    w.switch_branch("")
    assert "named branch" in w.run("configure", "--patch", str(file), ok=False).stderr
    file.write_text('project.name="must not publish"')
    missing = "b" * 32
    refused = w.run(
        "agent",
        "--execution",
        missing,
        "configure",
        "--scope",
        "execution",
        "--patch",
        str(file),
        "--approve",
        "test-token",
        ok=False,
    )
    assert missing in refused.stderr and "execution" in refused.stderr
    assert (project.read_bytes(), broader.read_bytes(), gate.read_bytes()) == before
    assert not target.exists()


def test_scoped_brief_review_fails_closed_for_file_only_readers(world):
    import hashlib

    w = world
    patch(w, 'project.name="local"')
    brief = w.reviewed_brief()
    gate = ("agent", "gate", "status", "--gate", "brief-review", "--target", str(brief))
    status = w.json(*gate)
    assert status["state"] == "QUALITY_GATE_FRESH"
    # The pre-overlay reader only compared target_hash to the plain brief digest.
    assert status["record"]["target_hash"] != hashlib.sha256(brief.read_bytes()).hexdigest()
    patch(w, 'project.name="changed"')
    assert w.json(*gate)["reason"] == "configuration_changed"


def test_stealth_disabled_settings_do_not_change_evidence(world):
    w = world
    brief = w.reviewed_brief()
    target = Path(w.implement_and_read_current(brief.stem)["brief_path"])
    w.mark("implementation-review", target)
    keys = (
        "instructions.update_agents_md",
        "integration.update_pyproject",
        "integration.manage_gitignore",
        "git.create_branch_on_start",
    )
    for value in ("true", "false"):
        preview = patch(w, "\n".join(f"{key}={value}" for key in keys))
        data = effective(w)
        for key in keys:
            group, setting = key.split(".")
            assert data[group][setting] is False
        assert set(preview["impact"]["gates"].values()) == {"unaffected"}
        for gate, path in (("brief-review", brief), ("implementation-review", target)):
            assert (
                w.json("agent", "gate", "status", "--gate", gate, "--target", str(path))["state"]
                == "QUALITY_GATE_FRESH"
            )


def test_only_changed_effective_inputs_invalidate_evidence(world):
    w = world
    other = w.base / "second"
    w.add_checkout(other)
    brief = w.reviewed_brief()
    target = w.implement_and_read_current(brief.stem)["brief_path"]
    w.mark("implementation-review", Path(target))
    gate = ("agent", "gate", "status", "--gate", "implementation-review", "--target", target)
    unrelated = patch(w, 'project.name="other"', cwd=other)
    assert "unaffected" in unrelated["impact"]["gates"].values()
    assert w.json(*gate)["state"] == "QUALITY_GATE_FRESH"
    (w.source / "guide.md").write_text("policy")
    changed = patch(w, 'documentation."guide.md"={role="guide",label="canonical"}')
    assert "stale" in changed["impact"]["gates"].values()
    result = w.json(*gate)
    assert result["reason"] == "workspace_changed"
    assert "@configuration" in result["workspace_changes"]["changed"]


def test_invalid_saved_overlay_is_isolated_and_can_be_cleared(world):
    w = world
    file = Path(patch(w, 'project.name="custom"')["target"])
    brief = Path(w.run("new", "policy").stdout.strip())
    gate = Path(w.mark("brief-review", brief)["record"])
    before = gate.read_bytes()
    file.write_text(json.dumps({"target": {}, "changes": []}))
    for kind in ("brief", "implementation"):
        result = w.run("agent", "review", kind, "--target", str(brief), ok=False)
        assert "Invalid local" in result.stderr
        assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
        assert gate.read_bytes() == before
    assert "Invalid local" in w.run("agent", "prompt", "review", ok=False).stderr
    other = w.base / "other"
    w.add_checkout(other)
    w.run("agent", "prompt", "review", cwd=other)
    assert effective(w, other)["project"]["name"] != "custom"
    w.switch_branch("develop")
    w.run("agent", "prompt", "review")
    w.switch_branch("main")
    apply(w, "config", "clear", "--scope", "local")
    assert not file.exists()
