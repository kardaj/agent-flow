"""Installed catalog operations with disposable Git origins and recorded provider events."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from test_workspaces import create_origin, git, write_catalog
from test_workspaces import operator as operator_fixture

from agent_flow.cli import CliAdapters, cli
from agent_flow.storage import digest, state_home, work_home
from agent_flow.trunk import CatalogGit

operator = operator_fixture
API = "example/api"
LIB = "example/library"
BASIC = 'project.name="candidate"\nproject.flavor="python-lib"\n'


def response(directory, name, config=BASIC, decisions=()):
    result = json.dumps({"configuration": config, "decisions": decisions})
    event = {"type": "item.completed", "item": {"type": "agent_message", "text": result}}
    (directory / name).write_text(json.dumps(event) + '\n{"type":"turn.completed"}\n')


@pytest.fixture
def catalog(operator):
    root = operator.parent
    write_catalog(
        operator,
        '[orgs.other]\ntrunk="main"\n[repos."example/api"]\ntrunk="develop"\n[repos."example/library"]\n[repos."other/tool"]\n',
    )
    for name in ("api", "library", "tool"):
        remote = create_origin(root, name, "develop" if name == "api" else "main")
        if name == "tool":
            git(root, "config", "--global", f"url.{remote}.insteadOf", "ssh://git@github.com/other/tool.git")
        response(root, name)
    (root / "bin/codex").write_text("""#!/bin/sh
d="$TEST_OPERATOR_DIRECTORY"
name=$(basename "$PWD")
echo "$PWD" >> "$d/launches"
cat > "$d/prompt-$name"
if [ -f dep/dep/tracked ]; then git -C dep/dep rev-parse HEAD > "$d/nested-head"; fi
if [ -f "$d/check-mobile" ] && [ "$name" = api ]; then
    git symbolic-ref --short HEAD > "$d/mobile-branch"
    git rev-parse HEAD > "$d/mobile-revision"
    if [ -e BEHAVIORS.md ] || grep -q Testing AGENTS.md || [ "$(cat tracked)" != initial ]; then exit 3; fi
fi
if [ -f "$d/stall-$name" ]; then
    echo "$$" > "$d/stalled-provider"
    (sleep 5; echo survived > "$d/child-survived") &
    wait
fi
cat "$d/$name"
""")
    return root


def invoke(root, *args, ok=True):
    import subprocess

    result = subprocess.run(["agent-flow", *args], cwd=root, text=True, capture_output=True)
    assert (result.returncode == 0) == ok, (result.stdout, result.stderr)
    assert "test-private-note" not in result.stderr
    report = json.loads(result.stdout)
    assert report["ok"] is ok and report["schema_version"] == 1
    assert ("filters" in report) == bool(report["run_id"])
    assert type(report["schema_version"]) is int and type(report["dry_run"]) is bool
    assert report["operation"] in ("configure", "audit")
    assert report["run_id"] is None or isinstance(report["run_id"], str)
    assert report["retry_of"] is None or isinstance(report["retry_of"], str)
    assert report["totals"]["selected"] == len(report["results"])
    assert isinstance(report["errors"], list)
    for status in ("applied", "unchanged", "validated", "audited", "failed"):
        assert type(report["totals"][status]) is int
        assert report["totals"][status] == sum(r["status"] == status for r in report["results"])
    for row in report["results"]:
        assert isinstance(row["repository"], str) and isinstance(row["trunk"], str)
        for key in ("diff", "backup", "revision"):
            assert row[key] is None or isinstance(row[key], str)
        assert isinstance(row["coverage"], list)
        for entry in row["coverage"]:
            assert set(entry) == {"scope", "path", "status"} and all(isinstance(v, str) for v in entry.values())
        assert isinstance(row["errors"], list) and isinstance(row["findings"], list)
        for item in row["errors"] + row["findings"] + report["errors"]:
            assert all(isinstance(v, str) for v in item.values())
            assert set(item) == {"code", "phase", "message"}
    return report


def config(name):
    return work_home() / "config/projects" / digest("github.com/" + name) / "agent-flow.config"


class FailedClone(CatalogGit):
    def clone(self, root, repo):
        if repo.key == API:
            raise OSError("test clone failure")
        super().clone(root, repo)


def test_failed_clone_after_resolution_skips_agent_and_continues(catalog, monkeypatch):
    monkeypatch.chdir(catalog)
    result = CliRunner().invoke(
        cli, ["agent", "configure", "--all", "--org", "example"], obj=CliAdapters(trunk_git=FailedClone())
    )
    assert result.exit_code == 1, result.exception
    report = json.loads(result.stdout)
    failed, success = report["results"]
    assert failed["repository"] == API and failed["revision"] == git(catalog / "seed-api", "rev-parse", "HEAD")
    assert failed["status"] == "failed" and failed["errors"][0]["phase"] == "clone"
    assert success["status"] == "applied", success
    assert [Path(path).name for path in (catalog / "launches").read_text().splitlines()] == ["library"]
    assert not config(API).exists() and config(LIB).is_file()


def test_catalog_clone_uses_pinned_nested_submodules_and_isolates_failure(catalog):
    from test_workspaces import nested_dependency

    create_origin(catalog, "infra")
    pinned = nested_dependency(catalog)
    invoke(catalog, "configure", "--all", "--repo", LIB)
    assert (catalog / "nested-head").read_text().strip() == pinned
    (catalog / "leaf.git").rename(catalog / "unavailable")
    rows = invoke(catalog, *APPLY, "--repo", LIB, ok=False)["results"]
    assert rows[0]["status"] == "applied"
    assert rows[1]["status"] == "failed" and rows[1]["errors"][0]["phase"] == "clone"
    assert [Path(path).name for path in (catalog / "launches").read_text().splitlines()] == ["library", "api"]


def test_preview_apply_audit_retry(catalog):
    args = ("agent", "configure", "--all", "--org", "example")
    dry = invoke(catalog, *args, "--dry-run")
    assert dry["totals"]["validated"] == 2
    assert not work_home().exists()
    (catalog / "api").write_text("bad")
    mixed = invoke(catalog, *args, ok=False)
    assert mixed["totals"]["applied"] == mixed["totals"]["failed"] == 1
    assert not config(API).exists()
    preview = invoke(catalog, *args, "--dry-run", ok=False)
    audit = invoke(catalog, "agent", "config", "audit", "--all", "--org", "example", ok=False)
    assert audit["totals"]["audited"] == 1
    assert audit["results"][0]["errors"][0]["code"] == "missing_registration"
    assert len({preview["run_id"], audit["run_id"], mixed["run_id"]}) == 3
    for run in (preview, audit):
        assert invoke(catalog, *args, "--retry-failed", run["run_id"], ok=False)["run_id"] is None
    response(catalog, "api")
    retry = invoke(catalog, *args, "--retry-failed")
    assert retry["retry_of"] == mixed["run_id"] and retry["totals"]["applied"] == 1
    empty = invoke(catalog, *args, "--retry-failed")
    assert empty["retry_of"] == retry["run_id"] and empty["run_id"] and not empty["results"]
    assert invoke(catalog, *args, "--retry-failed")["retry_of"] == empty["run_id"]
    assert invoke(catalog, *args)["totals"]["unchanged"] == 2
    assert invoke(catalog, "config", "audit", "--all", "--org", "example")["totals"]["audited"] == 2
    launches = (catalog / "launches").read_text().splitlines()
    assert len(set(launches)) == len(launches) == 9 and all(not Path(path).exists() for path in launches)


@pytest.mark.parametrize("agent", [(), ("agent",)])
def test_selectors(catalog, agent):
    for action in (("configure", "--dry-run"), ("config", "audit")):
        for filters, count in [
            (("--org", "example", "--org", "other", "--org", "example"), 3),
            (("--repo", API, "--repo", API, "--repo", "other/tool"), 2),
            (("--org", "example", "--repo", API, "--repo", "other/tool"), 1),
        ]:
            report = invoke(catalog, *agent, *action, "--all", *filters, ok=action[0] == "configure")
            assert report["totals"]["selected"] == count
            assert [r["repository"] for r in report["results"]] == {
                3: [API, LIB, "other/tool"],
                2: [API, "other/tool"],
                1: [API],
            }[count]
            for flag in ("org", "repo"):
                assert report["filters"][flag] == sorted(
                    {v for k, v in zip(filters[::2], filters[1::2], strict=True) if k == "--" + flag}
                )
    assert len((catalog / "launches").read_text().splitlines()) == 6


def test_invalid_selections(catalog):
    for args in [
        ("--workers", "2", "--workers", "3"),
        ("--workers", "0"),
        ("--workers", "-1"),
        ("--workers", "x"),
        ("--org", "absent"),
        ("--repo", "other/bad"),
        ("--org", "other", "--repo", API),
        ("--retry-failed",),
    ]:
        report = invoke(catalog, "agent", "configure", "--all", *args, ok=False)
        assert ("latest" if len(args) == 1 else args[-1]) in str(report["errors"])
        assert not report["results"] and report["errors"] and report["run_id"] is None and report["retry_of"] is None
    assert not (catalog / "launches").exists()


def commit_inputs(root, name, files):
    seed = root / ("seed-" + name)
    for path, text in files.items():
        dest = seed / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
    git(seed, "add", ".")
    git(seed, "commit", "-m", "Test trunk inputs")
    git(seed, "push")


def registered(name, text=BASIC):
    path = config(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    directory = work_home() / "projects" / path.parent.name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "project.json").write_text(
        json.dumps({"schema_version": 1, "id": directory.name, "remotes": ["github.com/" + name]})
    )
    return path


AUDIT = ("agent", "config", "audit", "--all", "--repo", API)
APPLY = ("agent", "configure", "--all", "--repo", API)
CHECK = 'test_review.checklist_path="AGENTS.md"\ntest_review.checklist_section="Testing"\n'
GUIDE = 'documentation."AGENTS.md"={role="standard",label="testing"}\n'


def test_saved_jobs_conflict_backup_migration_and_recovery(catalog):
    other = CHECK.replace("Testing", "Other")
    commit_inputs(
        catalog,
        "api",
        {"AGENTS.md": "# Testing\n# Other\n", "agent-flow.config": BASIC + other, "guide.md": "[old](broken.md)"},
    )
    original = (
        BASIC
        + CHECK
        + 'canonical_docs.testing.paths=["AGENTS.md"]\ndesign_review.capture=["capture"]\ndesign_review.taste.docs=["AGENTS.md"]\n'
    )
    base = registered(API, original)
    proposal = BASIC + other + GUIDE + 'documentation."guide.md"={role="guide"}\n'
    response(catalog, "api", proposal)
    preview = invoke(catalog, *APPLY, "--dry-run")["results"][0]
    assert base.read_text() == original and preview["backup"] is None
    applied = invoke(catalog, *APPLY)["results"][0]
    assert preview["diff"] == applied["diff"] and "candidate" not in applied["diff"]
    assert Path(applied["backup"]).read_text() == original
    assert applied["trunk"] == "develop" and applied["status"] == "applied"
    assert {"embedded_precedence", "embedded_conflict", "content_reference"} <= {i["code"] for i in applied["findings"]}
    import tomllib

    saved = tomllib.loads(base.read_text())
    assert saved["test_review"]["checklist_section"] == "Testing"
    assert saved["design_review"]["taste"]["docs"] == ["AGENTS.md"]
    assert "canonical_docs" not in saved and saved["documentation"]["AGENTS.md"]["label"] == "testing"
    before = base.read_bytes()
    stamp = base.stat().st_mtime_ns
    assert invoke(catalog, *APPLY)["results"][0]["status"] == "unchanged"
    assert base.stat().st_mtime_ns == stamp
    assert not invoke(catalog, *APPLY, "--retry-failed")["results"]
    warning = invoke(catalog, *AUDIT)["results"][0]
    assert warning["status"] == "audited" and warning["findings"] and not warning["errors"]
    commit_inputs(catalog, "api", {"AGENTS.md": "# Other\n"})
    for command in (APPLY, AUDIT):
        row = invoke(catalog, *command, ok=False)["results"][0]
        assert "Testing" in str(row["errors"]) and "embedded_conflict" in str(row["findings"])
        assert base.read_bytes() == before
    commit_inputs(catalog, "api", {"AGENTS.md": "# Testing\n# Other\n"})
    assert invoke(catalog, *APPLY, "--retry-failed")["totals"]["unchanged"] == 1


def test_audit_mobile_and_partial_coverage(catalog):
    commit_inputs(
        catalog,
        "api",
        {
            "AGENTS.md": "# Other",
            "sdk/README.md": "sdk",
            "examples/no.py": "",
            "examples/skip.py": "",
            "agent-flow.config": BASIC,
        },
    )
    base = registered(
        API,
        BASIC
        + CHECK
        + GUIDE
        + 'documentation."BEHAVIORS.md"={role="guide"}\ndocumentation."examples/skip.py"={exclude=true}\n[components.sdk]\npath="sdk"\nflavor="python-lib"\ndocumentation."sdk/*.md"={role="guide"}\n',
    )
    registered(LIB)
    report = invoke(catalog, *AUDIT, "--repo", LIB, ok=False)
    assert report["totals"]["audited"] == report["totals"]["failed"] == 1
    row = report["results"][0]
    assert "BEHAVIORS.md" in str(row["errors"]) and "Testing" in str(row["errors"])
    assert "embedded_precedence" in str(row["findings"])
    coverage = {(r["path"], r["scope"]): r["status"] for r in row["coverage"]}
    assert coverage["sdk/README.md", "component:sdk"] == "mapped"
    assert coverage["examples/skip.py", "repository"] == "excluded"
    assert coverage["examples/no.py", "repository"] == "unmapped"
    for extra, expected in [
        ("project.unknown=true", "unknown"),
        (CHECK.replace("AGENTS", "missing"), "missing.md"),
        ('design_review.capture=["capture"]\ndesign_review.docs=["design.md"]', "design.md"),
        ('documentation."lost.md"={role="guide"}', "lost.md"),
    ]:
        base.write_text(BASIC + extra)
        errors = invoke(catalog, *AUDIT, ok=False)["results"][0]["errors"]
        assert expected in str(errors)
    (catalog / "api.git").rename(catalog / "unavailable")
    row = invoke(catalog, *AUDIT, ok=False)["results"][0]
    assert row["coverage"] == [] and row["errors"][0]["phase"] == "resolve"
    assert row["registered"] is row["embedded"] is row["impact"] is None
    assert row["revision"] is None and row["diff"] is None and row["backup"] is None
    assert not (catalog / "launches").exists()


def controlled_run(adapters, *, ok=False, args=APPLY):
    result = CliRunner().invoke(cli, list(args), obj=adapters)
    assert result.exit_code == (0 if ok else 1), result.exception
    report = json.loads(result.stdout)
    assert report["ok"] is ok
    return report


def test_latest_retry_survives_clock_rollback(catalog, monkeypatch):
    from fakes import CatalogProvider, FakeClock

    monkeypatch.chdir(catalog)
    provider = CatalogProvider(BASIC)
    first = CliAdapters(clock=FakeClock(), trunk_git=FailedClone(), structured_review=provider)
    second = CliAdapters(clock=FakeClock("2025-12-31T23:59:00+00:00"), structured_review=provider)
    assert controlled_run(first)["results"][0]["errors"][0]["phase"] == "clone"
    assert not config(API).exists() and not provider.calls
    success = controlled_run(second, ok=True)
    assert config(API).exists() and len(provider.calls) == 1
    retry = invoke(catalog, *APPLY, "--retry-failed")
    assert retry["retry_of"] == success["run_id"] and retry["results"] == []


def test_retry_matching_order_and_unreadable_latest(catalog):
    args = ("configure", "--all", "--repo", API, "--repo", LIB)
    (catalog / "api").write_text("bad")
    one = invoke(catalog, *args, ok=False)
    response(catalog, "api")
    (catalog / "library").write_text("bad")
    two = invoke(catalog, *args, ok=False)
    invoke(catalog, "configure", "--all", "--org", "other")
    response(catalog, "library")
    latest = invoke(
        catalog, "agent", "configure", "--all", "--repo", LIB, "--repo", API, "--repo", LIB, "--retry-failed"
    )
    assert latest["retry_of"] == two["run_id"] and [r["repository"] for r in latest["results"]] == [LIB]
    older = invoke(catalog, *args, "--retry-failed", one["run_id"])
    assert [r["repository"] for r in older["results"]] == [API]
    next(work_home().rglob(older["run_id"] + ".json")).write_text("{")
    calls = (catalog / "launches").read_bytes()
    for command in [
        (*args, "--retry-failed"),
        (*APPLY, "--retry-failed", one["run_id"]),
        (*args, "--retry-failed", "unknown"),
    ]:
        assert invoke(catalog, *command, ok=False)["run_id"] is None
    assert calls == (catalog / "launches").read_bytes()


@pytest.mark.parametrize(("workers", "bound"), [((), 4), (("--workers", "2"), 2)])
def test_six_isolated_agents(catalog, workers, bound, monkeypatch):
    from fakes import CatalogProvider

    monkeypatch.chdir(catalog)

    for name in ("extra", "mobile", "demo"):
        create_origin(catalog, name)
        with (catalog / "repos.toml").open("a") as out:
            out.write(f'[repos."example/{name}"]\n')
    commit_inputs(catalog, "api", {"agent-flow.config": BASIC})
    base = registered(API)
    adapter = CatalogProvider(BASIC, bound)
    result = CliRunner().invoke(
        cli, ["agent", "configure", "--all", *workers], obj=CliAdapters(structured_review=adapter)
    )
    assert result.exit_code == 0, result.exception
    report = json.loads(result.stdout)
    assert report["ok"], report
    assert report["totals"]["selected"] == 6 and adapter.peak == bound
    assert len(set(adapter.calls)) == len(adapter.calls) == 6
    assert not any(path.exists() for path in adapter.calls)
    assert base.read_text() == BASIC


def test_timed_out_and_stale_siblings(catalog, monkeypatch):
    from fakes import CatalogProvider

    monkeypatch.chdir(catalog)

    base = registered(API)
    adapter = CatalogProvider(BASIC + "workflow.sequence_digits=6\n")

    def timeout():
        raise TimeoutError

    adapter.events = {"api": lambda: base.write_text('project.name="newer"'), "tool": timeout}

    def batch(retry=None, ok=False):
        args = ("agent", "configure", "--all")
        if retry is not None:
            args += ("--retry-failed",)
        return controlled_run(CliAdapters(structured_review=adapter), args=args, ok=ok)

    first = batch()
    assert first["totals"]["failed"] == 2 and first["totals"]["applied"] == 1
    assert base.read_text() == 'project.name="newer"'
    assert "provider_timeout" in str(first["results"]) and "registration or configuration changed" in str(
        first["results"]
    )
    adapter.events = {"api": lambda: commit_inputs(catalog, "api", {"tracked": "advance"})}
    second = batch("")
    assert second["totals"]["selected"] == 2 and second["totals"]["failed"] == 1
    assert "trunk or snapshot changed" in str(second["results"])
    adapter.events = {}
    third = batch("", ok=True)
    assert (
        third["ok"]
        and third["totals"]["selected"] == 1
        and third["results"][0]["revision"] != second["results"][0]["revision"]
    )


def test_uninspected_retains_confirmed_rows(catalog):
    from fakes import CatalogProvider

    from agent_flow.catalog_config import run
    from agent_flow.catalog_runs import Selection
    from agent_flow.documentation import inventory

    commit_inputs(catalog, "api", {"AGENTS.md": "guide"})
    registered(API, BASIC + GUIDE)

    def partial(config, errors):
        errors.append(OSError(5, "test read failure", str(config.paths.root / "missing.md")))
        return inventory(config, errors)

    provider = CatalogProvider(BASIC)
    report = run("audit", Selection((), (API,)), CatalogGit(), provider, lambda message: None, scan=partial)
    assert not provider.calls and not report["ok"]
    assert report["results"][0]["coverage"] == [
        {"scope": "repository", "path": "AGENTS.md", "status": "mapped"},
        {"scope": "repository", "path": "missing.md", "status": "uninspected"},
    ]


def test_interrupted_publication_retry(catalog, monkeypatch):
    from fakes import CatalogProvider

    monkeypatch.chdir(catalog)

    class Interrupted(CatalogGit):
        def revision(self, root, repo):
            if config(repo.key).exists():
                raise KeyboardInterrupt
            return super().revision(root, repo)

    report = controlled_run(CliAdapters(trunk_git=Interrupted(), structured_review=CatalogProvider(BASIC)))
    assert not report["ok"] and not config(API).exists()
    assert not list(work_home().rglob("project.json"))
    retry = invoke(catalog, *APPLY, "--retry-failed")
    assert retry["retry_of"] == report["run_id"] and retry["totals"]["applied"] == 1


def test_bulk_uses_develop_and_leaves_dirty_feature_untouched(catalog, monkeypatch):
    from test_workspaces import add_member_contracts, create_workspace, draft_workspace_brief, flow, mark_ready

    clones = catalog / "clones"
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(clones))
    create_origin(catalog, "infra")
    (catalog / "repos.toml").write_text(
        'schema_version=1\n[orgs.example]\ntrunk="master"\n[repos."example/api"]\ntrunk="develop"\ndepends_on=["example/library"]\ndeploys=["example/infra"]\n[repos."example/library"]\ntrunk="main"\n[repos."example/infra"]\ntrunk="main"\n'
    )
    commit_inputs(catalog, "api", {"AGENTS.md": "# Development\n"})
    root = Path(create_workspace(clones)["path"])
    feature = root / "api"
    (feature / "BEHAVIORS.md").write_text("feature rules")
    (feature / "AGENTS.md").write_text("# Testing\n")
    (feature / "tracked").write_text("dirty")
    before = git(feature, "status", "--porcelain")
    shared = registered(API, BASIC + CHECK + GUIDE + 'documentation."BEHAVIORS.md"={role="guide"}\n')
    audit = invoke(feature, *AUDIT, ok=False)["results"][0]
    assert audit["trunk"] == "develop" and "BEHAVIORS.md" in str(audit["errors"]) and "Testing" in str(audit["errors"])
    assert not (catalog / "launches").exists()
    # Simulate the operator correcting incompatible explicit requirements before generation.
    shared.write_text(BASIC)
    brief = draft_workspace_brief(root)
    add_member_contracts(brief)
    mark_ready(root, "brief-review", brief)
    state = Path(json.loads(flow(root, "agent", "discover").stdout)["storage"]["local_state"])
    gate = state / "brief-gates" / (brief.stem + ".json")
    saved_gate = gate.read_bytes()
    response(catalog, "api", BASIC + GUIDE)
    (catalog / "check-mobile").touch()
    applied = invoke(feature, *APPLY)
    [row] = applied["results"]
    [provider_root] = (catalog / "launches").read_text().splitlines()
    assert not Path(provider_root).is_relative_to(clones) and not Path(provider_root).exists()
    assert (catalog / "mobile-branch").read_text().strip() == "develop"
    assert (
        (catalog / "mobile-revision").read_text().strip()
        == row["revision"]
        == audit["revision"]
        == git(catalog / "seed-api", "rev-parse", "HEAD")
    )
    assert row["trunk"] == "develop" and row["status"] == "applied"
    assert row["impact"]["workspaces"] == [root.name]
    assert str(gate) in row["impact"]["gates"] and gate.read_bytes() == saved_gate
    assert row["registered"] is True and row["embedded"] is False
    context = next(item for item in row["impact"]["contexts"] if item["gate"] == str(gate))
    record = next(work_home().rglob(applied["run_id"] + ".json"))
    original = record.read_bytes()
    calls = (catalog / "launches").read_bytes()
    saved = config(API).read_bytes()
    del context["branch"]
    record.write_text(json.dumps(applied))
    assert invoke(feature, *APPLY, "--retry-failed", ok=False)["run_id"] is None
    context["branch"] = 42
    record.write_text(json.dumps(applied))
    assert invoke(feature, *APPLY, "--retry-failed", ok=False)["run_id"] is None
    assert (catalog / "launches").read_bytes() == calls and config(API).read_bytes() == saved
    record.write_bytes(original)
    assert invoke(feature, *APPLY, "--retry-failed")["retry_of"] == applied["run_id"]
    assert all(isinstance(row["impact"][key], str) for key in ("input_hash", "other_machines"))
    assert "BEHAVIORS.md" not in config(API).read_text()
    assert "BEHAVIORS.md" not in flow(root, "agent", "prompt", "review").stdout
    assert git(feature, "status", "--porcelain") == before and (feature / "tracked").read_text() == "dirty"
    assert not (feature / "agent-flow.config").exists()


def test_preserve_workflow_and_registration_on_competing_change(catalog, monkeypatch):
    from fakes import CatalogProvider

    monkeypatch.chdir(catalog)

    base = registered(API)
    project = work_home() / "projects" / base.parent.name
    record = project / "project.json"
    state = state_home() / digest(str(work_home())) / project.name
    gate = state / "executions/test/gates/implementation-review.json"
    gate.parent.mkdir(parents=True)
    saved = b'{"review_agent_id": "test-review"}\n'
    gate.write_bytes(saved)
    files = [
        project / "briefs/test.md",
        base.parent / "overlays/branch/test.json",
        project / "executions/test/CHANGE.md",
    ]
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test-sentinel")
    adapter = CatalogProvider(BASIC + "workflow.sequence_digits=6\n")
    adapter.events["api"] = lambda: record.write_text(record.read_text() + "\n")
    failed = controlled_run(CliAdapters(structured_review=adapter))
    assert not failed["ok"] and base.read_text() == BASIC
    assert gate.read_bytes() == saved
    response(catalog, "api", BASIC + "workflow.sequence_digits=6\n")
    assert invoke(catalog, *APPLY, "--retry-failed")["totals"]["applied"] == 1
    assert all(f.read_text() == "test-sentinel" for f in files)
    assert gate.read_bytes() == saved


def test_catalog_provider_selection_for_preview_apply_and_retry(catalog, monkeypatch):
    from test_workspaces import flow

    claude = catalog / "bin/claude"
    claude.write_text("""#!/bin/sh
echo "$PWD" >> "$TEST_OPERATOR_DIRECTORY/claude-launches"
printf '%s\\n' "$@" > "$TEST_OPERATOR_DIRECTORY/claude-args"
cat "$TEST_OPERATOR_DIRECTORY/claude-response"
""")
    claude.chmod(0o755)
    event = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "structured_output": {"configuration": BASIC, "decisions": []},
    }
    (catalog / "claude-response").write_text(json.dumps(event) + "\n")
    assert "--provider" not in flow(catalog, "agent", "config", "audit", "--help").stdout
    assert invoke(catalog, *APPLY, "--provider", "claude", "--dry-run")["totals"]["validated"] == 1
    assert not config(API).exists()
    monkeypatch.setenv("CLAUDECODE", "test-host")
    (catalog / "api").write_text("bad")
    failed = invoke(catalog, *APPLY, "--provider", "codex", ok=False)
    assert failed["totals"]["failed"] == 1
    monkeypatch.delenv("CLAUDECODE")
    retry = invoke(catalog, *APPLY, "--provider", "claude", "--retry-failed")
    assert retry["retry_of"] == failed["run_id"] and retry["totals"]["applied"] == 1
    assert invoke(catalog, *AUDIT)["totals"]["audited"] == 1
    args = (catalog / "claude-args").read_text().splitlines()
    assert "--model" not in args and "--effort" not in args and args[args.index("--permission-mode") + 1] == "plan"
    assert len((catalog / "claude-launches").read_text().splitlines()) == 2
    config(API).write_text(BASIC + 'review.claude.model="test-model"\nreview.claude.effort="medium"\n')
    monkeypatch.setenv("CLAUDECODE", "test-host")
    assert invoke(catalog, *APPLY, "--dry-run")["totals"]["validated"] == 1
    args = (catalog / "claude-args").read_text().splitlines()
    assert args[args.index("--model") + 1] == "test-model" and args[args.index("--effort") + 1] == "medium"
    assert len((catalog / "launches").read_text().splitlines()) == 1


def test_provider_output_redaction_and_help(catalog):
    from test_workspaces import flow

    for args in (("agent", "--help"), ("agent", "configure", "--help"), ("agent", "config", "audit", "--help")):
        page = " ".join(flow(catalog, *args).stdout.split())
        assert "--all" in page and "--repo" in page and "--org" in page
        assert (
            "Use --home . to select the current directory for this command. Omit --home to use the configured default. No marker is required. Keep work homes outside catalog source checkouts."
            in page
        )
        assert "schema_version" in page and "retry_of" in page and "filters" in page
    response(catalog, "api", BASIC + 'visual_moments.instruction="test-private-note"\n')
    result = invoke(catalog, *APPLY)
    assert "test-private-note" not in json.dumps(result)
    assert "test-private-note" not in next(work_home().rglob(result["run_id"] + ".json")).read_text()
    assert "visual_moments.instruction" in result["results"][0]["diff"]
    assert "test-private-note" in config(API).read_text()
    assert "Inspect only this isolated checkout" in (catalog / "prompt-api").read_text()


@pytest.mark.parametrize("kind", ["directory", "git", "unlisted", "subdirectory"])
def test_explicit_dot_home_is_temporary_and_omission_uses_configured_home(catalog, kind):
    home = catalog / "temporary"
    home.mkdir()
    if kind != "directory":
        git(home, "init")
    if kind == "unlisted":
        git(home, "remote", "add", "origin", "https://github.com/other/unlisted.git")
    if kind == "subdirectory":
        home = home / "nested"
        home.mkdir()
    assert invoke(home, *APPLY)["totals"]["applied"] == 1
    assert config(API).is_file()
    assert not (home / "configure-runs").exists() and not (home / "config").exists()
    assert invoke(home, "--home", ".", *APPLY[1:])["totals"]["applied"] == 1
    assert (home / config(API).relative_to(work_home())).is_file()
    assert not (home / "agent-flow.toml").exists()
    assert invoke(home, "agent", "--home", ".", *AUDIT[1:])["totals"]["audited"] == 1
    assert invoke(home, *APPLY)["totals"]["unchanged"] == 1


@pytest.mark.parametrize("url", ["ssh://git@GitHub.com/example/api.git", "HTTPS://GITHUB.COM:443/Example/API.git"])
def test_case_variant_catalog_remote_protects_source(catalog, url):
    source = catalog / "source"
    git(catalog, "init", str(source))
    git(source, "remote", "add", "origin", url)
    before = set(source.iterdir())
    report = invoke(source, "--home", ".", *APPLY[1:], ok=False)
    assert report["run_id"] is None and "checkout" in str(report["errors"])
    assert set(source.iterdir()) == before and not (catalog / "launches").exists()


def test_catalog_home_rejects_catalog_remote_even_with_marker(catalog):
    source = catalog / "catalog-source"
    git(catalog, "init", str(source))
    (source / "agent-flow.toml").write_text("schema_version = 1\n")
    git(source, "remote", "add", "origin", "ssh://git@github.com/example/api.git")
    assert invoke(source, "agent", "--home", ".", *APPLY[1:], ok=False)["run_id"] is None
    git(source, "remote", "set-url", "origin", "test-alias:api")
    git(source, "config", "url.https://github.com/Example/.insteadOf", "test-alias:")
    assert invoke(source, "agent", "--home", ".", *APPLY[1:], ok=False)["run_id"] is None
    assert not (source / "configure-runs").exists() and not (catalog / "launches").exists()


def test_initialized_git_home_nested_inside_catalog_source_is_rejected(catalog):
    from test_workspaces import flow

    source = catalog / "seed-api"
    git(source, "remote", "set-url", "origin", "ssh://git@github.com/example/api.git")
    home = source / "nested" / "work"
    git(source, "init", str(home))
    flow(catalog, "home", "init", str(home))
    before = {path.name for path in home.iterdir()}
    assert before == {".git", "agent-flow.toml"}
    result = invoke(catalog, "agent", "--home", str(home), *APPLY[1:], ok=False)
    assert result["run_id"] is None and "checkout" in str(result["errors"])
    assert {path.name for path in home.iterdir()} == before
    assert not (catalog / "launches").exists()


@pytest.mark.parametrize("source_home", [True, False])
def test_state_home_in_catalog_checkout_rejected_before_locks(catalog, monkeypatch, source_home):
    source = catalog / "seed-api"
    git(source, "remote", "set-url", "origin", "ssh://git@github.com/example/api.git")
    monkeypatch.setenv("AGENT_FLOW_STATE_HOME", str(source / "local-state"))
    home = source if source_home else work_home()
    report = invoke(catalog, "agent", "--home", str(home), *APPLY[1:], ok=False)
    assert report["run_id"] is None and "checkout" in str(report["errors"])
    assert not (source / "local-state").exists() and not git(source, "status", "--porcelain")
    assert not (catalog / "launches").exists() and not work_home().exists()


def test_home_inside_source_rejected_before_history(catalog):
    git(catalog / "seed-api", "remote", "set-url", "origin", "ssh://git@github.com/example/api.git")
    home = catalog / "seed-api" / "nested" / "work"
    report = invoke(catalog, "agent", "--home", str(home), *APPLY[1:], ok=False)
    assert report["run_id"] is None and "checkout" in str(report["errors"])
    assert not home.exists() and not (catalog / "launches").exists()


@pytest.mark.parametrize(
    ("candidate", "decisions"),
    [
        ("[", ()),
        ('project.name="incomplete"', ()),
        (BASIC, ("project.flavor", "surfaces.enabled", "token=test-private-note\nsource snippet")),
    ],
)
def test_bad_proposal_does_not_block_sibling(catalog, candidate, decisions):
    response(catalog, "api", candidate, decisions)
    if decisions:
        preview = invoke(catalog, *APPLY, "--repo", LIB, "--dry-run", ok=False)
        blocked, validated = preview["results"]
        assert preview["dry_run"] and blocked["status"] == "failed" and validated["status"] == "validated"
        assert [error["code"] for error in blocked["errors"]] == ["unresolved_decision"] * len(decisions)
        assert "test-private-note" not in str(preview) and "source snippet" not in str(preview)
        assert not work_home().exists()
    report = invoke(catalog, *APPLY, "--repo", LIB, ok=False)
    bad, good = report["results"]
    assert bad["status"] == "failed" and bad["backup"] is None and bad["errors"]
    assert not config(API).exists() and good["status"] == "applied"
    assert not (work_home() / "projects" / config(API).parent.name / "project.json").exists()
    if decisions:
        assert len(bad["errors"]) == 3
        assert all(key in str(bad["errors"]) for key in decisions[:2])
        assert "test-private-note" not in str(report) and "source snippet" not in str(report)
        assert "unresolved_decision" not in str(good)


def test_absent_defaults_can_be_tailored_explicit_surface_order_is_preserved(catalog):
    import tomllib

    from agent_flow.config import initial_config_text

    original = initial_config_text("saved", "python-lib")
    saved = registered(API, original)
    omitted = registered(LIB, 'project.name="inferred"\n')
    for name in ("api", "library"):
        response(catalog, name, 'project.name="new"\nproject.flavor="python-cli"\nsurfaces.enabled=["configuration"]\n')
    invoke(catalog, *APPLY, "--repo", LIB)
    assert saved.read_text() == original
    data = tomllib.loads(omitted.read_text())
    assert data["surfaces"]["enabled"] == ["configuration"]
    assert data["project"] == {"name": "inferred", "flavor": "python-cli"}


def test_parseable_incomplete_history_is_rejected(catalog):
    (catalog / "api").write_text("bad")
    original = invoke(catalog, *APPLY, ok=False)
    record = next(work_home().rglob(original["run_id"] + ".json"))
    row = original["results"][0]
    calls = (catalog / "launches").read_bytes()
    for field in ("registered", "embedded", "impact", "revision"):
        broken = row.copy()
        del broken[field]
        record.write_text(json.dumps({**original, "results": [broken]}))
        result = invoke(catalog, *APPLY, "--retry-failed", ok=False)
        assert result["run_id"] is None and (catalog / "launches").read_bytes() == calls, field
    incomplete = {
        "workspaces": [],
        "gates": {"test-gate": "unavailable"},
        "contexts": [{"gate": "test-gate", "status": "unavailable"}],
        "input_hash": "test-hash",
        "other_machines": "test-note",
    }
    for invalid in ({"registered": 1}, {"embedded": "false"}, {"impact": {}}, {"impact": []}, {"impact": incomplete}):
        record.write_text(json.dumps({**original, "results": [{**row, **invalid}]}))
        result = invoke(catalog, *APPLY, "--retry-failed", ok=False)
        assert result["run_id"] is None and (catalog / "launches").read_bytes() == calls, invalid


def test_audit_invalid_rules_preserve_exact_glob_and_scope(catalog):
    commit_inputs(catalog, "api", {"sdk/a.md": "A", "sdk/b.md": "B", "other.md": "C", "bad.md": "D"})
    data = (
        BASIC
        + 'documentation."other.md"={role="guide"}\ndocumentation."bad.md"={role="wrong"}\n[components.sdk]\npath="sdk"\nflavor="bad"\ndocumentation."sdk/*.md"={role="guide"}\ndocumentation."sdk/b.md"={exclude=true}\n'
    )
    base = registered(API, data)
    result = invoke(catalog, *AUDIT, ok=False)
    by_path = {r["path"]: (r["scope"], r["status"]) for r in result["results"][0]["coverage"]}
    assert by_path["other.md"] == ("repository", "mapped")
    assert by_path["sdk/a.md"] == ("component:sdk", "mapped")
    assert by_path["sdk/b.md"] == ("component:sdk", "excluded")
    base.write_text(data.replace('flavor="bad"', 'flavor="python-lib"').replace('role="wrong"', 'role="guide"'))
    clean = invoke(catalog, *AUDIT)
    assert any(r["path"] == "sdk/b.md" and r["status"] == "excluded" for r in clean["results"][0]["coverage"])


def test_operator_and_agent_home_selection(catalog):
    home = str(catalog / "selected-home")
    applied = invoke(catalog, "--home", home, *APPLY[1:])
    assert applied["totals"]["applied"] == 1
    assert invoke(catalog, "agent", "--home", home, *AUDIT[1:])["totals"]["audited"] == 1
    assert invoke(catalog, "agent", "--home", home, *APPLY[1:])["totals"]["unchanged"] == 1
    assert not work_home().exists()


def test_subprocess_provider_timeout_is_retryable(catalog, monkeypatch):
    import os
    from dataclasses import replace

    from agent_flow.adapters.structured_review import SubprocessStructuredReviewAdapter

    class ShortDeadline(SubprocessStructuredReviewAdapter):
        def review(self, invocation, schema, **kwargs):
            if invocation.cwd.name == "api":
                invocation = replace(invocation, timeout_seconds=1)
            return super().review(invocation, schema, **kwargs)

    monkeypatch.chdir(catalog)
    marker = catalog / "stall-api"
    marker.touch()
    args = (*APPLY, "--repo", LIB)
    result = CliRunner().invoke(cli, args, obj=CliAdapters(structured_review=ShortDeadline()))
    assert result.exit_code == 1
    report = json.loads(result.stdout)
    failed, healthy = report["results"]
    assert failed["status"] == "failed" and failed["errors"][0]["code"] == "provider_timeout"
    assert healthy["status"] == "applied" and not config(API).exists()
    with pytest.raises(ProcessLookupError):
        os.kill(int((catalog / "stalled-provider").read_text()), 0)
    assert not (catalog / "child-survived").exists()
    marker.unlink()
    retried = invoke(catalog, *args, "--retry-failed")
    assert retried["retry_of"] == report["run_id"] and retried["totals"]["selected"] == 1
    assert retried["results"][0]["repository"] == API


def test_pending_checkpoint_has_failed_status_and_incomplete_error(catalog):
    from agent_flow.catalog_runs import Selection, envelope

    selected = Selection((), (API,))
    report = envelope("configure", False)
    selected.start(report, None)
    [pending] = selected.previous("")["results"]
    assert pending["status"] == "failed"
    assert pending["errors"][0]["code"] == "incomplete" and pending["errors"][0]["phase"] == "prepare"
    assert invoke(catalog, *APPLY, "--retry-failed")["retry_of"] == report["run_id"]


def test_invalid_audit_selection(catalog):
    for args in (("--repo", "other/absent"), ("--org", "absent"), ("--org", "other", "--repo", API)):
        report = invoke(catalog, "agent", "config", "audit", "--all", *args, ok=False)
        assert args[-1] in str(report["errors"])
        assert report["operation"] == "audit" and not report["results"]
        assert report["run_id"] is report["retry_of"] is None
        assert not any(report["totals"].values())
    assert not (catalog / "launches").exists() and not work_home().exists()


def test_unavailable_provider_isolated_and_retryable(catalog):
    base = registered(API, BASIC + 'adapters.codex.command="test-no-such-agent-flow-provider"\n')
    before = base.read_bytes()
    args = (*APPLY, "--repo", LIB)
    first = invoke(catalog, *args, ok=False)
    failed, healthy = first["results"]
    assert failed["repository"] == API and failed["errors"][0]["phase"] == "provider"
    assert "command not found" in str(failed["errors"])
    assert base.read_bytes() == before and failed["backup"] is None
    assert healthy["status"] == "applied"
    base.write_text(BASIC)
    retry = invoke(catalog, *args, "--retry-failed")
    assert retry["retry_of"] == first["run_id"] and [r["repository"] for r in retry["results"]] == [API]


def test_multi_group_authority_uses_content_not_group_names(catalog):
    import tomllib

    commit_inputs(catalog, "api", {"GUIDE.md": "# Contract\nThe supported command emits JSON."})
    base = registered(
        API,
        BASIC
        + 'canonical_docs.architecture.paths=["GUIDE.md"]\ncanonical_docs.policy.paths=["GUIDE.md"]\ntest_review.checklist_path="GUIDE.md"\ntest_review.checklist_section="Contract"\n',
    )
    response(catalog, "api", BASIC + 'documentation."GUIDE.md"={role="reference",label="behavior"}')
    assert invoke(catalog, *APPLY)["totals"]["applied"] == 1
    data = tomllib.loads(base.read_text())
    assert data["documentation"]["GUIDE.md"] == {"role": "reference", "label": "behavior"}
    assert data["test_review"] == {"checklist_path": "GUIDE.md", "checklist_section": "Contract"}
    assert "canonical_docs" not in data


def test_stealth_bootstrap_surfaces_remain_defaults_until_explicitly_saved(catalog):
    import tomllib

    from test_workspaces import flow

    from agent_flow.config import initial_config_text

    checkout = catalog / "seed-api"
    git(checkout, "remote", "set-url", "origin", "https://github.com/example/api.git")
    flow(checkout, "--mode", "stealth", "init", "--no-agent", "--flavor", "python-lib")
    explicit = registered(LIB, initial_config_text("explicit", "python-lib"))
    before = explicit.read_bytes()
    implicit = json.loads(flow(checkout, "agent", "config", "show", "--effective").stdout)
    assert implicit["settings"]["surfaces"] == tomllib.loads(before.decode())["surfaces"]
    for name in ("api", "library"):
        response(catalog, name, BASIC + 'surfaces.enabled=["configuration"]\n')
    invoke(catalog, *APPLY, "--repo", LIB)
    assert explicit.read_bytes() == before
    assert tomllib.loads(config(API).read_text())["surfaces"]["enabled"] == ["configuration"]
    assert {"key": ["surfaces", "enabled"], "scope": "default", "removed": False} in implicit["sources"]
