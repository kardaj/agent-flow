"""Workspace and operator commands through the installed entry point."""

from __future__ import annotations

import io
import json
import os
import select
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from fakes import (
    FailingActivityFile,
    FakeClock,
    FakeGitHub,
    MovingTrunk,
    StructuredReviewProvider,
    complete_workbook_entry,
)
from prompt_checks import PromptProbe, configuration_sources, objects

from agent_flow.cli import CliAdapters, cli
from agent_flow.config import load_config
from agent_flow.workflow import render_prompt


def register_member(root: Path, name: str) -> Path:
    member = root / name
    git(member, "remote", "set-url", "origin", f"https://github.com/example/{name}.git")
    flow(member, "--mode", "stealth", "init", "--no-agent")
    return Path(json.loads(flow(member, "agent", "--mode", "stealth", "paths").stdout)["config"])


def test_reference_overlay_and_promotion_require_compatible_catalog_trunk(workspace_root: Path):
    first = Path(create_workspace(workspace_root)["path"])
    second = Path(create_workspace(workspace_root, "another")["path"])
    base = register_member(first, "infra")
    register_member(first, "api")
    original = base.read_bytes()
    guide = first / "infra" / "BEHAVIORS.md"
    guide.write_text("branch policy")
    patch = workspace_root.parent / "overlay.toml"
    patch.write_text('project.name="keep-local"\ndocumentation."BEHAVIORS.md"={role="guide",label="behavior"}')
    broader = workspace_root.parent / "checkout.toml"
    broader.write_text('project.name="checkout"')
    setup = ("configure", "--scope", "checkout", "--member", "infra", "--patch", str(broader))
    layer = json.loads(flow(first, *setup).stdout)
    flow(first, *setup, "--approve", layer["approval"])
    saved = Path(layer["target"])
    before = saved.read_bytes()
    assert (
        "--member" in flow(first, "configure", "--patch", str(patch), "--approve", layer["approval"], ok=False).stderr
    )
    assert base.read_bytes() == original and saved.read_bytes() == before
    args = ("agent", "configure", "--member", "infra", "--patch", str(patch))
    preview = json.loads(flow(first, *args).stdout)
    flow(first, *args, "--approve", preview["approval"])
    for mode in ("review-brief", "review-docs"):
        assert str(guide) in flow(first, "agent", "prompt", mode).stdout
        assert "BEHAVIORS.md" not in flow(second, "agent", "prompt", mode).stdout
    assert str(guide) not in flow(first, "agent", "prompt", "review").stdout
    assert "BEHAVIORS.md" not in flow(first, "config", "show", "--effective", "--member", "api").stdout
    promote = ("config", "promote", "--member", "infra", "--to", "project", "--only", "documentation.BEHAVIORS.md")
    overlay = Path(preview["target"])
    layers = [base, saved, overlay]
    before_failure = [path.read_bytes() for path in layers]
    error = flow(first, *promote, ok=False).stderr
    assert all(
        value in error
        for value in (
            "BEHAVIORS.md",
            "example/infra",
            "trunk main",
            str(first / "infra"),
            "branch main",
            "local",
            "project",
            "Restore",
        )
    )
    assert [path.read_bytes() for path in layers] == before_failure
    seed = workspace_root.parent / "seed-infra"
    (seed / guide.name).write_text("independent publication")
    git(seed, "add", guide.name)
    git(seed, "commit", "-m", "Publish guide")
    git(seed, "push")
    remote = workspace_root.parent / "infra.git"
    unavailable = remote.with_suffix(".offline")
    remote.rename(unavailable)
    assert "Cannot resolve remote trunk" in flow(first, *promote, ok=False).stderr
    assert [path.read_bytes() for path in layers] == before_failure
    unavailable.rename(remote)
    briefs = {}
    for root in (first, second):
        brief = draft_workspace_brief(root)
        briefs[root] = brief
        add_member_contracts(brief)
        mark_ready(root, "brief-review", brief)
    gate_dir = Path(json.loads(flow(first, "agent", "discover").stdout)["storage"]["local_state"]) / "brief-gates"
    gate = gate_dir / (briefs[first].stem + ".json")
    protected = [gate, base, saved, Path(preview["target"])]
    snapshot = [f.read_bytes() for f in protected]
    ambiguous = flow(first, "agent", "configure", "--patch", str(patch), "--approve", preview["approval"], ok=False)
    assert "--member" in ambiguous.stderr
    assert [f.read_bytes() for f in protected] == snapshot
    assert "share first" in flow(first, *promote, "--retire", ok=False).stderr
    proposal = json.loads(flow(first, *promote).stdout)
    assert "Compatible" in proposal["suggestion"]
    assert proposal["target"] == str(base) and proposal["scope"] == "local"
    assert proposal["diff"] == [
        {"key": ["documentation", "BEHAVIORS.md"], "value": {"role": "guide", "label": "behavior"}}
    ]
    assert proposal["retirable"] == ["documentation.BEHAVIORS.md"]
    assert "other machines" in proposal["impact"]["other_machines"]
    assert sorted(proposal["impact"]["gates"].values()) == ["stale", "unaffected"]
    assert proposal["impact"]["workspaces"] == ["another", "feature-work"]
    contexts = proposal["impact"]["contexts"]
    assert len(contexts) == 2
    for root, expected in [(first, "unaffected"), (second, "stale")]:
        [row] = [item for item in contexts if item["workspace"] == root.name]
        assert row["member"] == "example/infra"
        assert row["root"] == str(root / "infra") and row["branch"] == "main"
        assert row["checkout"] and row["execution"] == ""
        assert row["status"] == proposal["impact"]["gates"][row["gate"]] == expected
    assert [f.read_bytes() for f in protected] == snapshot
    assert base.read_bytes() == original
    mark_ready(second, "brief-review", briefs[second])
    assert "Refresh preview" in flow(first, *promote, "--approve", proposal["approval"], ok=False).stderr
    assert [f.read_bytes() for f in protected] == snapshot
    proposal = json.loads(flow(first, *promote).stdout)
    with base.open("a") as stream:
        stream.write("\n# concurrent edit\n")
    competing = [f.read_bytes() for f in protected]
    assert "Refresh preview" in flow(first, *promote, "--approve", proposal["approval"], ok=False).stderr
    assert [f.read_bytes() for f in protected] == competing
    approval = json.loads(flow(first, *promote).stdout)["approval"]
    flow(first, *promote, "--approve", approval)
    assert guide.name in base.read_text()
    assert Path(preview["target"]).exists()
    retirement = json.loads(flow(first, *promote, "--retire").stdout)
    assert retirement["approval"] != approval
    flow(first, *promote, "--retire", "--approve", retirement["approval"])
    assert json.loads(Path(preview["target"]).read_text())["changes"] == [
        {"key": ["project", "name"], "value": "keep-local"}
    ]
    assert "keep-local" not in base.read_text()
    assert (
        json.loads(
            flow(first, "agent", "gate", "status", "--gate", "brief-review", "--target", str(briefs[first])).stdout
        )["state"]
        == "QUALITY_GATE_FRESH"
    )
    git(second / "infra", "pull", "--ff-only")
    for root in (first, second):
        assert str(root / "infra" / guide.name) in flow(root, "agent", "prompt", "review-docs").stdout


@pytest.mark.parametrize("changed", ["library", "infra"])
def test_workspace_gate_aggregates_all_aliases_independent_of_order(workspace_root: Path, changed: str):
    root = Path(create_workspace(workspace_root)["path"])
    register_member(root, "infra")
    flow(root / "infra", "--mode", "stealth", "remote-alias", "https://github.com/example/library.git")
    brief = draft_workspace_brief(root)
    add_member_contracts(brief)
    mark_ready(root, "brief-review", brief)
    proposal = workspace_root.parent / "proposal.toml"
    proposal.write_text('project.name="replacement"')
    args = ("configure", "--member", changed, "--patch", str(proposal))
    preview = json.loads(flow(root, *args).stdout)
    assert list(preview["impact"]["gates"].values()) == ["stale"]
    sibling = root / ("infra" if changed == "library" else "library")
    sibling.rename(workspace_root.parent / "unavailable")
    assert list(json.loads(flow(root, *args).stdout)["impact"]["gates"].values()) == ["stale"]
    proposal.write_text("")
    assert list(json.loads(flow(root, *args).stdout)["impact"]["gates"].values()) == ["unavailable"]


def test_alias_preserves_workspace_impact_and_ignores_unrelated_members(workspace_root: Path):
    first = Path(create_workspace(workspace_root)["path"])
    flow(
        workspace_root.parent,
        "workspace",
        "create",
        "unrelated",
        "--repo",
        "example/library",
        "--reference",
        "example/api",
    )
    register_member(first, "infra")
    flow(first / "infra", "--mode", "stealth", "remote-alias", "git@github-alias:example/infra.git")
    git(first / "infra", "remote", "set-url", "origin", "git@github-alias:example/infra.git")
    brief = draft_workspace_brief(first)
    add_member_contracts(brief)
    mark_ready(first, "brief-review", brief)
    file = workspace_root.parent / "proposal.toml"
    file.write_text('project.name="replacement"')
    result = json.loads(flow(first, "configure", "--member", "infra", "--patch", str(file)).stdout)
    assert result["impact"]["workspaces"] == ["feature-work"]
    assert list(result["impact"]["gates"].values()) == ["stale"]
    flow(first, "configure", "--member", "infra", "--patch", str(file), "--approve", result["approval"])
    assert json.loads(flow(first, "config", "promote", "--member", "infra", "--to", "project").stdout)["impact"][
        "workspaces"
    ] == ["feature-work"]


def test_explicit_config_transfer_preserves_branch_edits_and_detects_conflicts(repo: Path, operator: Path):
    write_catalog(operator)
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    home = operator.parent / "personal-work"
    flow(repo, "init", "--mode", "embedded", "--no-agent")
    embedded = repo / "agent-flow.config"
    portable = Path(flow(repo, "config", "import").stdout.strip())
    store = next((home / "projects").iterdir())
    assert portable == home / "config/projects" / store.name / embedded.name
    assert portable.read_bytes() == embedded.read_bytes()
    original = embedded.read_bytes()
    git(repo, "switch", "-c", "feature")
    embedded.write_bytes(original + b"\n# feature edits\n")
    assert Path(json.loads(flow(repo, "agent", "paths").stdout)["config"]) == embedded
    assert portable.read_bytes() == original
    portable.write_bytes(original + b"\r\n# portable edits\r\n")
    for action in ("apply", "import"):
        error = flow(repo, "config", action, ok=False).stderr
        assert "# portable edits" in error and "# feature edits" in error
    flow(repo, "config", "apply", "--force")
    assert embedded.read_bytes() == portable.read_bytes() == original + b"\r\n# portable edits\r\n"
    embedded.write_bytes(original)
    flow(repo, "config", "import")
    assert portable.read_bytes() == original
    portable.write_bytes(original + b"# new\n")
    flow(repo, "config", "apply")
    assert embedded.read_bytes() == portable.read_bytes()


def test_import_rejects_branch_only_guidance_even_when_synchronized(repo: Path, operator: Path):
    write_catalog(operator)
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    flow(repo, "init", "--no-agent")
    portable = Path(flow(repo, "config", "import").stdout.strip())
    original = portable.read_bytes()
    git(repo, "switch", "-c", "feature")
    (repo / "BEHAVIORS.md").write_text("feature policy")
    with (repo / "agent-flow.config").open("a") as stream:
        stream.write('\n[documentation]\n"BEHAVIORS.md"={role="guide",label="behavior"}\n')
    for flags in ((), ("--force",)):
        error = flow(repo, "config", "import", *flags, ok=False).stderr
        assert "BEHAVIORS.md" in error and "trunk main" in error
        assert portable.read_bytes() == original


def test_standalone_project_approval_requires_exact_catalog_identity(repo: Path, operator: Path):
    write_catalog(operator, '[repos."example/library-v2"]\n')
    base = register_member(repo.parent, "library")
    before = base.read_bytes()
    file = repo.parent / "project.toml"
    file.write_text('project.name="shared"')
    args = ("agent", "configure", "--scope", "project", "--patch", str(file))
    assert "Expected one catalog trunk" in flow(repo, *args, ok=False).stderr
    write_catalog(operator, '[repos."example/lib"]\n')
    assert "Expected one catalog trunk" in flow(repo, *args, ok=False).stderr
    assert base.read_bytes() == before
    write_catalog(operator)
    preview = json.loads(flow(repo, *args).stdout)
    assert preview["repository"] == "example/library" and preview["trunk"] == "main"
    assert base.read_bytes() == before
    flow(repo, *args, "--approve", preview["approval"])
    assert json.loads(flow(repo, "config", "show", "--effective").stdout)["settings"]["project"]["name"] == "shared"


def test_workspace_member_selection_preserves_embedded_precedence(workspace_root: Path):
    root = Path(create_workspace(workspace_root)["path"])
    base = register_member(root, "infra")
    before = base.read_bytes()
    file = workspace_root.parent / "proposal.toml"
    file.write_text('project.name="local"')
    args = ("configure", "--member", "infra", "--patch", str(file))
    preview = json.loads(flow(root, *args).stdout)
    embedded = root / "infra" / "agent-flow.config"
    embedded.write_text('project.name="embedded"')
    assert "embedded" in flow(root, "config", "show", "--effective", "--member", "infra", ok=False).stderr
    assert "embedded" in flow(root, *args, "--approve", preview["approval"], ok=False).stderr
    assert base.read_bytes() == before and not Path(preview["target"]).exists()
    assert embedded.read_text() == 'project.name="embedded"'
    flow(root / "infra", "--mode", "stealth", "config", "show", "--effective")


def test_workspace_member_precedence_and_execution_isolation(workspace_root: Path):
    first = Path(create_workspace(workspace_root)["path"])
    second = Path(create_workspace(workspace_root, "another")["path"])
    register_member(first, "infra")
    register_member(first, "api")

    def name(root, member="infra"):
        return json.loads(flow(root, "config", "show", "--effective", "--member", member).stdout)["settings"][
            "project"
        ]["name"]

    def configure(scope):
        file = workspace_root.parent / "proposal.toml"
        file.write_text(f'project.name="{scope}"')
        args = ("agent", "configure", "--scope", scope, "--member", "infra", "--patch", str(file))
        token = json.loads(flow(first, *args).stdout)["approval"]
        flow(first, *args, "--approve", token)
        assert name(first) == scope

    for scope in ("project", "branch", "checkout", "local"):
        configure(scope)
    assert name(second) == "branch"
    brief = draft_workspace_brief(first)
    add_member_contracts(brief)
    mark_ready(first, "brief-review", brief)
    flow(first, "agent", "implement", "0001")
    configure("execution")
    assert name(second) == "branch" and name(first, "api") == "api"
    assert "execution" in flow(second, "config", "diff", "--scope", "execution", "--member", "infra", ok=False).stderr


def test_mobile_reference_on_develop_needs_no_feature_files(workspace_root: Path):
    first = Path(create_workspace(workspace_root)["path"])
    second = Path(create_workspace(workspace_root, "another")["path"])
    register_member(first, "infra")
    clone = first / "infra"
    git(clone, "switch", "-c", "testing")
    git(second / "infra", "switch", "-c", "develop")
    docs = ["BEHAVIORS.md", "docs/testing/unit.md", "docs/testing/ui.md", "docs/testing/api.md"]
    (clone / "docs/testing").mkdir(parents=True)
    for path in docs:
        (clone / path).write_text("feature policy")
    (clone / "AGENTS.md").write_text("# Testing\n")
    file = workspace_root.parent / "mobile.toml"
    file.write_text(
        '[test_review]\nchecklist_path="AGENTS.md"\nchecklist_section="Testing"\n[documentation]\n'
        + "".join(f'"{d}"={{role="guide",label="testing"}}\n' for d in docs)
    )
    args = ("configure", "--member", "infra", "--patch", str(file))
    token = json.loads(flow(first, *args).stdout)["approval"]
    flow(first, *args, "--approve", token)
    for mode in ("review-brief", "review-docs"):
        feature = flow(first, "agent", "prompt", mode).stdout
        develop = flow(second, "agent", "prompt", mode).stdout
        reference = flow(second / "infra", "agent", "prompt", mode).stdout
        selected = flow(second / "infra", "agent", "--workspace", "another", "prompt", mode).stdout
        assert all(
            path in feature and path not in develop and path not in reference and path not in selected for path in docs
        )
        assert "example/infra" in selected
    preview = flow(first, "agent", "prompt", "review").stdout
    assert all(path not in preview for path in docs)
    (clone / docs[-1]).unlink()
    assert docs[-1] in flow(first, "agent", "prompt", "review", ok=False).stderr
    flow(second, "agent", "prompt", "review")


@pytest.mark.parametrize(("after_write", "competing"), [(False, False), (True, False), (True, True)])
def test_project_approval_rechecks_remote_during_publication(
    workspace_root: Path, after_write: bool, competing: bool, monkeypatch: pytest.MonkeyPatch
):
    root = Path(create_workspace(workspace_root)["path"])
    base = register_member(root, "infra")
    original = base.read_bytes()
    patch = workspace_root.parent / "rename.toml"
    patch.write_text("workflow.sequence_digits=5")
    local = ("configure", "--member", "infra", "--patch", str(patch))
    preview = json.loads(flow(root, *local).stdout)
    flow(root, *local, "--approve", preview["approval"])
    overlay = Path(preview["target"])
    brief = draft_workspace_brief(root)
    add_member_contracts(brief)
    mark_ready(root, "brief-review", brief)
    state = Path(json.loads(flow(root, "agent", "discover").stdout)["storage"]["local_state"])
    gate = state / "brief-gates" / (brief.stem + ".json")
    saved = overlay.read_bytes(), gate.read_bytes()
    patch.write_text('project.name="new-name"')
    args = ("configure", "--member", "infra", "--scope", "project", "--patch", str(patch))
    token = json.loads(flow(root, *args).stdout)["approval"]
    moving = MovingTrunk(base, after_write, competing)
    monkeypatch.chdir(root)
    result = CliRunner().invoke(cli, [*args, "--approve", token], obj=CliAdapters(trunk_git=moving))
    assert result.exit_code != 0
    assert isinstance(result.exception, ValueError) and "trunk or snapshot changed" in str(result.exception)
    assert moving.observed is not None and (b"new-name" in moving.observed) == after_write
    assert (overlay.read_bytes(), gate.read_bytes()) == saved
    assert base.read_bytes() == (b'project.name="newer"\n' if competing else original)


def test_legacy_overlay_migration(workspace_root: Path):
    seed = workspace_root.parent / "seed-infra"
    (seed / "testing.md").write_text("# Testing\n")
    git(seed, "add", "testing.md")
    git(seed, "commit", "-m", "Add testing standard")
    git(seed, "push")
    root = Path(create_workspace(workspace_root)["path"])
    other = Path(create_workspace(workspace_root, "another")["path"])
    base = register_member(root, "infra")
    jobs = 'test_review.checklist_path="testing.md"\ndesign_review.capture=["capture-ui"]\ndesign_review.taste.docs=["testing.md"]\n'
    base.write_text(jobs + '[canonical_docs.testing]\npaths=["testing.md"]\n')
    original = base.read_bytes()
    (root / "infra/local.md").write_text("local guide")
    patch = workspace_root.parent / "map.toml"
    patch.write_text('documentation."local.md"={role="guide"}')
    args = ("configure", "--member", "infra", "--patch", str(patch))
    assert "migrate" in flow(root, *args, ok=False).stderr
    assert base.read_bytes() == original
    intended = workspace_root.parent / "base.toml"
    intended.write_text(jobs + 'documentation."testing.md"={role="standard",label="testing"}')
    for command in (("configure", "--member", "infra", "--scope", "project", "--intended", str(intended)), args):
        token = json.loads(flow(root, *command).stdout)["approval"]
        flow(root, *command, "--approve", token)
    for checkout in (root, other):
        settings = json.loads(flow(checkout, "config", "show", "--effective", "--member", "infra").stdout)["settings"]
        assert ("local.md" in settings["documentation"]) == (checkout == root)
        assert settings["documentation"]["testing.md"]["label"] == "testing"
        assert settings["test_review"]["checklist_path"] == "testing.md"
        assert settings["design_review"]["taste"]["docs"] == ["testing.md"]


def test_workspace_configure_grants_selected_member(workspace_root: Path, monkeypatch: pytest.MonkeyPatch):
    root = Path(create_workspace(workspace_root)["path"])
    base = register_member(root, "infra")
    base.write_text('project.flavor="python-lib"\nsurfaces.enabled=["public_api"]\n')
    sibling = register_member(root, "api")
    target = json.loads(flow(root, "config", "diff", "--scope", "local", "--member", "api").stdout)["target"]
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    Path(target).write_text("broken")
    state = json.loads(flow(root / "infra", "agent", "--mode", "stealth", "discover").stdout)["storage"]["local_state"]
    log = workspace_root.parent / "owner-args"
    monkeypatch.setenv("TEST_OWNER_ARGS", str(log))
    flow(root, "agent", "configure", "--member", "infra", "--provider", "codex")
    args = log.read_text().splitlines()
    grants = {args[i + 1] for i, arg in enumerate(args) if arg == "--add-dir"}
    assert str(base.parent) in grants and state in grants
    assert str(sibling.parent) not in grants
    prompt = log.read_text()
    assert configuration_sources(prompt)[1:] == ["explicit", "explicit"]
    assert "python-lib" in prompt and "public_api" in prompt


def test_workspace_configure_prompt_uses_preview(workspace_root: Path):
    root = Path(create_workspace(workspace_root)["path"])
    base = register_member(root, "infra")
    help_data = json.loads(flow(root, "agent", "config", "help").stdout)
    guidance = " ".join(help_data["safe_update_flow"])
    assert "workspace.json" not in guidance
    assert "--member example/infra" in guidance and str(base) in guidance and "--scope local" in guidance
    prompt = flow(root, "agent", "prompt", "configure").stdout
    assert "--approve TOKEN" in prompt


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def flow(root: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["agent-flow", *args], cwd=root, capture_output=True, text=True)
    assert (result.returncode == 0) == ok, (result.args, result.stdout, result.stderr)
    return result


def test_agent_workspace_help_explains_when_to_create_a_workspace(tmp_path: Path) -> None:
    assert "explicit request or approval" in flow(tmp_path, "agent", "--help").stdout
    for args in [("workspace",), ("workspace", "create")]:
        help_text = " ".join(flow(tmp_path, "agent", *args, "--help").stdout.split())
        assert "current checkout by default" in help_text
        assert "multiple repositories" in help_text
        assert "user explicitly requests or approves" in help_text


@pytest.fixture
def operator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolated_git_config) -> Path:
    catalog = tmp_path / "repos.toml"
    monkeypatch.setenv("AGENT_FLOW_REPOS_CONFIG", str(catalog))
    monkeypatch.setenv("TEST_OPERATOR_DIRECTORY", str(tmp_path))
    for kind in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{kind}_NAME", "Test Operator")
        monkeypatch.setenv(f"GIT_{kind}_EMAIL", "test-operator@example.invalid")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    codex = bin_dir / "codex"
    codex.write_text(
        """#!/bin/sh
invocation="$*"
if [ -n "$TEST_OWNER_ARGS" ]; then
  printf '%s\\n' "$@" > "$TEST_OWNER_ARGS"
  exit 0
fi
while [ "$#" -gt 0 ]; do
  if [ "$1" = "--output-last-message" ]; then
    response="$2"
    shift
  fi
  shift
done
cat > "$TEST_OPERATOR_DIRECTORY/test-prompt"
case "$invocation" in
    *workspace-write*)
        echo "$invocation" >> "$TEST_OPERATOR_DIRECTORY/resolver-calls"
        if [ -f "$TEST_OPERATOR_DIRECTORY/fail-resolution" ]; then exit 2; fi
        if [ -f "$TEST_OPERATOR_DIRECTORY/resolve-tracked" ]; then cp "$TEST_OPERATOR_DIRECTORY/resolve-tracked" tracked; fi
        if [ -f "$TEST_OPERATOR_DIRECTORY/resolve-policy" ]; then cp "$TEST_OPERATOR_DIRECTORY/resolve-policy" policy; fi
        keep='[]'
        if [ -f "$TEST_OPERATOR_DIRECTORY/resolve-tracked" ] || [ -f "$TEST_OPERATOR_DIRECTORY/keep-tracked" ]; then keep='["tracked"]'; fi
        echo '{"summary":"Combined both branches. Kept the documented policy.","delete":[],"keep":'"$keep"'}' > "$response"
        exit 0 ;;
esac
if [ "${TEST_SUBJECT_FAILURE:-}" = "${PWD##*/}" ]; then
  printf 'Error: test provider unavailable\n' >&2
  exit 2
fi
if [ -n "${TEST_CHANGE_PUSH_URL:-}" ]; then
  git config remote.origin.pushurl "$TEST_CHANGE_PUSH_URL"
fi
if [ -n "${TEST_MUTATE_STAGE:-}" ]; then
  printf 'changed during generation\n' > tracked
  git add tracked
fi
if [ -n "${TEST_SUBJECT_RESPONSE+x}" ]; then
  printf '%s\n' "$TEST_SUBJECT_RESPONSE" > "$response"
else
  printf '{"subject":"Update %s"}\n' "${PWD##*/}" > "$response"
fi
printf 'attempt\n' >> "$TEST_OPERATOR_DIRECTORY/test-attempts"
"""
    )
    codex.chmod(0o755)
    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\n" + Path(__file__).with_name("publication_gh.py").read_text())
    gh.chmod(0o755)
    return catalog


def local_transport(directory: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ssh = directory / "test-ssh"
    ssh.write_text("""#!/bin/sh
case "$*" in *git-upload-pack*) service=git-upload-pack ;; *git-receive-pack*) service=git-receive-pack ;; *) exit 1 ;; esac
case "$*" in
    *example/library.git*) repo=library ;; *example/api.git*) repo=api ;; *example/other.git*) repo=other ;;
    *) exit 1 ;;
esac
echo "$service $repo" >> "$TEST_OPERATOR_DIRECTORY/transport-events"
if [ "$service" = git-upload-pack ] && [ -f "$TEST_OPERATOR_DIRECTORY/deny-read-$repo" ]; then
    echo "test repository access denied" >&2
    exit 1
fi
exec "$service" "$TEST_OPERATOR_DIRECTORY/$repo.git"
""")
    ssh.chmod(0o755)
    monkeypatch.setenv("GIT_SSH_COMMAND", str(ssh))
    monkeypatch.setenv("GIT_SSH_VARIANT", "ssh")


def create_origin(base: Path, name: str, trunk: str = "main") -> Path:
    remote = base / f"{name}.git"
    git(base, "init", "--bare", "--initial-branch", trunk, str(remote))
    seed = base / f"seed-{name}"
    git(base, "clone", str(remote), str(seed))
    (seed / "tracked").write_text("initial\n")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "Seed repository")
    git(seed, "push", "-u", "origin", trunk)
    git(base, "config", "--global", f"url.{remote}.insteadOf", f"ssh://git@github.com/example/{name}.git")
    return remote


@pytest.fixture
def repo(operator: Path) -> Path:
    origin = create_origin(operator.parent, "library")
    root = origin.parent / "library"
    git(origin.parent, "clone", "ssh://git@github.com/example/library.git", str(root))
    return root


def write_catalog(path: Path, repos: str = '[repos."example/library"]\n') -> None:
    path.write_text('schema_version = 1\n[orgs.example]\ntrunk = "main"\nprotected = ["release/*"]\n' + repos)


def test_catalog_follows_selected_home_and_explicit_override(repo, operator, monkeypatch):
    personal = operator.parent / "test-user"
    monkeypatch.setenv("HOME", str(personal))
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    legacy = personal / ".config/agent-flow/repos.toml"
    legacy.parent.mkdir(parents=True)
    write_catalog(legacy)
    selected = operator.parent / "selected-home"
    args = ("--home", str(selected), "commit")
    assert "protected by catalog trunk" in flow(repo, *args, ok=False).stderr
    portable = selected / "config/repos.toml"
    portable.parent.mkdir(parents=True)
    write_catalog(portable, '[repos."example/other"]\n')
    assert "No changes to commit" in flow(repo, *args, ok=False).stderr
    monkeypatch.setenv("AGENT_FLOW_REPOS_CONFIG", str(legacy))
    assert "protected by catalog trunk" in flow(repo, *args, ok=False).stderr


def test_unlisted_commit_and_publish_uses_git_settings(repo: Path, operator: Path) -> None:
    (repo / "tracked").write_text("staged")
    (repo / "extra").write_text("untracked")
    git(repo, "add", "tracked")
    flow(repo, "commit")
    assert git(repo, "show", "HEAD:tracked") == "staged"
    assert git(repo, "status", "--short") == "?? extra"
    write_catalog(operator, '[repos."example/other"]\n')
    git(repo, "switch", "-c", "feature/new")
    flow(repo, "commit-and-publish", "--force")
    assert git(repo, "rev-parse", "@{upstream}") == git(repo, "rev-parse", "HEAD")
    assert git(repo.parent / "library.git", "show", "refs/heads/feature/new:extra") == "untracked"
    assert "No changes to commit" in flow(repo, "commit", ok=False).stderr


@pytest.mark.parametrize("configured_push", ["force", "delete", "mirror"])
def test_unlisted_publish_honors_force_delete_and_mirror_settings(
    repo: Path,
    configured_push: str,
) -> None:
    seed = repo.parent / "seed-library"
    remote = repo.parent / "library.git"
    (seed / "tracked").write_text("remote work")
    git(seed, "commit", "-am", "Work on remote")
    git(seed, "push")
    git(seed, "push", "origin", "HEAD:refs/heads/keep")
    remote_main = git(remote, "rev-parse", "refs/heads/main")
    if configured_push == "mirror":
        git(repo, "config", "remote.origin.mirror", "true")
    else:
        refspec = "+refs/heads/main:refs/heads/main" if configured_push == "force" else ":refs/heads/keep"
        git(repo, "config", "remote.origin.push", refspec)
    (repo / "tracked").write_text("local work")

    flags = ("--force",) if configured_push == "delete" else ()
    flow(repo, "commit-and-publish", *flags)

    head = git(repo, "rev-parse", "HEAD")
    assert git(repo, "show", "HEAD:tracked") == "local work"
    assert git(remote, "rev-parse", "refs/heads/main") == (remote_main if configured_push == "delete" else head)
    assert ("refs/heads/keep" in git(remote, "for-each-ref", "--format=%(refname)", "refs/heads")) == (
        configured_push == "force"
    )


def test_unlisted_publish_honors_the_selected_remotes_safe_refspec(repo: Path) -> None:
    base = repo.parent
    origin = base / "library.git"
    publication = create_origin(base, "publication")
    git(repo, "remote", "add", "publication", str(publication))
    git(repo, "config", "branch.main.pushRemote", "publication")
    git(repo, "config", "remote.origin.push", "+refs/heads/main:refs/heads/main")
    git(repo, "config", "remote.publication.push", "refs/heads/main:refs/heads/published")
    (repo / "tracked").write_text("publish this")
    before = git(origin, "show-ref")

    flow(repo, "commit-and-publish")

    assert git(origin, "show-ref") == before
    assert git(publication, "show", "refs/heads/published:tracked") == "publish this"


@pytest.mark.parametrize("branch", ["main", "release/8.4", "release/8.4/hotfix"])
def test_protected_commit_refuses_before_staging(repo: Path, operator: Path, branch: str) -> None:
    write_catalog(operator)
    if branch != "main":
        git(repo, "switch", "-c", branch)
    (repo / "tracked").write_text("edit")
    original = git(repo, "rev-parse", "HEAD")
    for command in ("commit", "commit-and-publish"):
        assert f"branch {branch!r} is protected" in flow(repo, command, ok=False).stderr
        assert git(repo, "diff", "--cached") == ""
        assert git(repo, "rev-parse", "HEAD") == original
    flow(repo, "commit-and-publish", "--force")
    assert git(repo.parent / "library.git", "show", f"refs/heads/{branch}:tracked") == "edit"


@pytest.mark.parametrize("branch", ["Release/8.4", "release", "releases/8.4"])
def test_branch_patterns_match_the_whole_name_case_sensitively(repo: Path, operator: Path, branch: str) -> None:
    write_catalog(operator)
    git(repo, "switch", "-c", branch)
    (repo / "tracked").write_text("edit")
    flow(repo, "commit")
    assert git(repo, "show", "HEAD:tracked") == "edit"


def test_agent_commit_policy(repo: Path, operator: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    command = "commit-and-publish"
    assert "No such command" in flow(repo, "agent", "commit", ok=False).stderr
    (repo / "tracked").write_text("edit")

    def refused(message: str, *args: str) -> None:
        assert message in flow(repo, "agent", command, *args, ok=False).stderr
        assert git(repo, "diff", "--cached") == ""
        assert not (operator.parent / "test-attempts").exists()

    refused("catalog is missing")
    write_catalog(operator, '[repos."example/other"]\n')
    refused("not listed")
    write_catalog(operator)
    refused("protected by catalog trunk")
    refused("No such option", "--force")
    git(repo, "switch", "-c", "release/1")
    refused("protected pattern")
    git(repo, "switch", "-c", "feature")
    write_catalog(operator, '[repos."example/library"]\nagent_commit = false\n')
    refused("disabled")
    flow(repo, "commit")
    (repo / "tracked").write_text("agent edit")
    current = repo / "changes/current"
    current.mkdir(parents=True)
    (current / "CHANGE.md").write_text("# Active brief\n")
    (repo / ".git/info/exclude").write_text("changes/current/\n")
    write_catalog(operator, '[repos."example/library"]\nagent_commit = "false"\n')
    assert "agent_commit: expected a boolean" in flow(repo, "agent", command, ok=False).stderr
    write_catalog(operator)
    other = create_origin(repo.parent, "other")
    remotes = [repo.parent / "library.git", other]
    for remote in remotes:
        git(repo, "config", "--global", "--unset-all", f"url.{remote}.insteadOf")
    local_transport(operator.parent, monkeypatch)
    original_refs = [git(remote, "show-ref") for remote in remotes]
    original_head = git(repo, "rev-parse", "HEAD")
    git(repo, "remote", "add", "split", "ssh://git@github.com/example/other.git")
    git(repo, "remote", "set-url", "--push", "split", "ssh://git@github.com/example/library.git")
    git(repo, "config", "branch.feature.remote", "split")
    assert "fetch" in flow(repo, "agent", command, ok=False).stderr
    assert git(repo, "rev-parse", "HEAD") == original_head
    assert not git(repo, "diff", "--cached")
    assert [git(remote, "show-ref") for remote in remotes] == original_refs
    git(repo, "remote", "remove", "split")
    git(repo, "remote", "set-url", "--push", "origin", "ssh://git@github.com/example/library.git")
    git(repo, "remote", "set-url", "--add", "--push", "origin", "ssh://git@github.com/example/other.git")
    assert "push destination" in flow(repo, "agent", command, ok=False).stderr
    workbook_path = current / "WORKBOOK.md"
    managed_history = workbook_path.read_bytes()
    objective = current / "objective.md"
    objective.write_text("An independent request.\n")
    assert "push destination" in flow(repo, "agent", command, "--target", str(objective), ok=False).stderr
    assert "push destination" in (current / "objective.md.activity.md").read_text()
    assert workbook_path.read_bytes() == managed_history
    assert git(repo, "rev-parse", "HEAD") == original_head
    assert [git(remote, "show-ref") for remote in remotes] == original_refs
    assert git(repo, "diff", "--cached") == ""
    git(repo, "config", "--unset-all", "remote.origin.pushurl")
    fetch_url = git(repo, "config", "remote.origin.url")
    other_url = "ssh://git@github.com/example/other.git"
    # The journal is tracked, even though other execution artifacts are ignored.
    git(repo, "add", "-f", str(workbook_path))
    git(repo, "commit", "-m", "Track original workbook")
    original_head = git(repo, "rev-parse", "HEAD")
    tracked_workbook = git(repo, "show", "HEAD:changes/current/WORKBOOK.md")
    rewrite = f"url.{other_url}.pushInsteadOf"
    git(repo, "config", rewrite, fetch_url)
    assert "push destination" in flow(repo, "agent", command, ok=False).stderr
    assert git(repo, "rev-parse", "HEAD") == original_head
    assert git(repo, "diff", "--cached") == ""
    assert [git(remote, "show-ref") for remote in remotes] == original_refs
    git(repo, "config", "--unset", rewrite)
    with monkeypatch.context() as generator:
        generator.setenv("TEST_CHANGE_PUSH_URL", other_url)
        assert "push destination" in flow(repo, "agent", command, ok=False).stderr
    assert [git(remote, "show-ref") for remote in remotes] == original_refs
    git(repo, "config", "--unset", "remote.origin.pushurl")
    before_transport = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("fresh transport edit")
    # The first push of this new commit fails. Retry the exact commit.
    with monkeypatch.context() as failed_transport:
        failed_transport.setenv("GIT_SSH_COMMAND", "false")
        flow(repo, "agent", command, ok=False)
    reviewed = git(repo, "rev-parse", "HEAD")
    assert reviewed != before_transport and git(repo, "rev-parse", "HEAD^") == before_transport
    assert [git(remote, "show-ref") for remote in remotes] == original_refs
    assert git(repo, "show", "HEAD:tracked") == "fresh transport edit"
    flow(
        repo,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(current / "CHANGE.md"),
        "--review-agent-id",
        "test-reviewer",
    )
    flow(repo, "agent", command)
    assert git(repo, "show", "HEAD:tracked") == "fresh transport edit"
    assert git(repo, "rev-parse", "HEAD") == reviewed
    assert git(remotes[0], "rev-parse", "feature") == reviewed
    workbook = (current / "WORKBOOK.md").read_text()
    assert f"Committed {reviewed}" in workbook
    assert f"Pushed {reviewed} to origin/feature" in workbook
    assert git(remotes[0], "show", "feature:changes/current/WORKBOOK.md") == tracked_workbook
    assert git(repo, "diff", "--name-only", "HEAD^", "HEAD") == "tracked"
    assert "nothing to publish" in flow(repo, "agent", command).stdout
    assert git(repo, "rev-parse", "HEAD") == reviewed
    assert "Failed" in workbook

    # A Git read used only to describe the newly created commit can fail.
    monkeypatch.setenv("TEST_REAL_GIT", shutil.which("git"))
    wrapper = operator.parent / "bin/git"
    wrapper.write_text("""#!/bin/sh
if [ "$1" = commit ]; then
    "$TEST_REAL_GIT" "$@" || exit $?
    touch "$TEST_OPERATOR_DIRECTORY/after-commit"
    exit 0
fi
if [ -f "$TEST_OPERATOR_DIRECTORY/after-commit" ]; then
    case "$*" in
        "rev-parse --verify --quiet --end-of-options HEAD"|"rev-parse --verify --quiet --end-of-options refs/heads/feature")
            echo "test metadata failure" >&2
            exit 2 ;;
    esac
fi
exec "$TEST_REAL_GIT" "$@"
""")
    wrapper.chmod(0o755)
    (repo / "tracked").write_text("publish despite metadata failure")
    flow(
        repo,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(current / "CHANGE.md"),
        "--review-agent-id",
        "test-reviewer",
    )
    result = flow(repo, "agent", command)
    assert "could not record commit SHA" in result.stderr
    assert git(remotes[0], "show", "feature:tracked") == "publish despite metadata failure"


def test_listed_publish_validates_its_named_destination(repo: Path, operator: Path) -> None:
    write_catalog(operator)
    git(repo, "switch", "-c", "topic", "--track", "origin/main")
    (repo / "tracked").write_text("edit")
    assert "differently named upstream" in flow(repo, "commit-and-publish", "--force", ok=False).stderr
    git(repo, "branch", "--unset-upstream")
    git(repo, "remote", "add", "second", "https://github.com/example/library")
    assert "usable configured remote" in flow(repo, "commit-and-publish", "--force", ok=False).stderr
    assert git(repo, "diff", "--cached") == ""
    git(repo, "config", "branch.topic.remote", "origin")
    git(repo, "config", "remote.origin.push", "refs/heads/topic:refs/heads/main")
    flow(repo, "commit-and-publish")
    remote = repo.parent / "library.git"
    assert git(remote, "show", "refs/heads/main:tracked") == "initial"
    assert git(remote, "show", "refs/heads/topic:tracked") == "edit"
    assert git(repo, "rev-parse", "--abbrev-ref", "@{upstream}") == "origin/topic"


def test_invalid_catalog_prevents_staging(repo: Path, operator: Path) -> None:
    operator.write_text("schema_version = true\n")
    (repo / "tracked").write_text("edit")
    for command in ("commit", "commit-and-publish"):
        assert f"{operator}: schema_version" in flow(repo, command, ok=False).stderr
        assert git(repo, "diff", "--cached") == ""


def test_invalid_subject_retries_and_changed_index_blocks_commit(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (repo / "tracked").write_text("edit")
    head = git(repo, "rev-parse", "HEAD")
    monkeypatch.setenv("TEST_SUBJECT_RESPONSE", '{"subject":"one\\ntwo"}')
    assert "after 4 attempts" in flow(repo, "commit", ok=False).stderr
    assert (repo.parent / "test-attempts").read_text().splitlines() == ["attempt"] * 4
    assert git(repo, "rev-parse", "HEAD") == head
    monkeypatch.delenv("TEST_SUBJECT_RESPONSE")
    monkeypatch.setenv("TEST_MUTATE_STAGE", "1")
    assert "staged changes changed" in flow(repo, "commit", ok=False).stderr
    assert git(repo, "rev-parse", "HEAD") == head


@pytest.fixture
def workspace_root(operator: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = operator.parent / "clones"
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(root))
    for member, trunk in (("library", "main"), ("api", "develop"), ("infra", "main")):
        create_origin(operator.parent, member, trunk)
    write_catalog(
        operator,
        '[repos."example/library"]\n[repos."example/api"]\ntrunk = "develop"\n'
        'depends_on = ["example/library"]\n[repos."example/infra"]\ndeploys = ["example/api"]\n',
    )
    return root


def create_workspace(root: Path, name: str = "feature-work", *, agent: bool = False) -> dict:
    args = ("agent",) if agent else ()
    result = flow(
        root.parent,
        *args,
        "workspace",
        "create",
        name,
        "--repo",
        "example/library",
        "--repo",
        "example/api",
        "--reference",
        "example/infra",
    )
    return json.loads(result.stdout)


def nested_dependency(parent: Path):
    git(parent, "config", "--global", "protocol.file.allow", "always")
    leaf = create_origin(parent, "leaf")
    tools = create_origin(parent, "tools")
    pinned = git(leaf, "rev-parse", "HEAD")
    for member, dependency in (("tools", leaf), ("library", tools), ("infra", tools)):
        seed = parent / f"seed-{member}"
        git(seed, "submodule", "add", str(dependency), "dep")
        git(seed, "commit", "-m", "Add dependency")
        git(seed, "push")
    seed = parent / "seed-leaf"
    (seed / "tracked").write_text("newer")
    git(seed, "commit", "-am", "Advance dependency")
    git(seed, "push")
    return pinned


@pytest.mark.parametrize("agent", [True, False])
def test_create_and_add_pin_nested_submodules_for_both_roles(workspace_root, agent):
    parent = workspace_root.parent
    pinned = nested_dependency(parent)
    create, add = (("agent",), ()) if agent else ((), ("agent",))
    flow(parent, *create, "workspace", "create", "nested", "--repo", "example/library")
    flow(parent, *add, "workspace", "add", "nested", "--reference", "example/infra")
    root = workspace_root / "nested"
    for member, branch in (("library", "feature/nested"), ("infra", "main")):
        clone = root / member
        assert git(clone, "branch", "--show-current") == branch
        assert git(clone / "dep/dep", "rev-parse", "HEAD") == pinned
        assert (clone / "dep/dep/tracked").read_text() == "initial\n"
    edits = root / "infra/dep/dep/tracked"
    edits.write_text("local edits")
    flow(parent, "agent", "workspace", "add", "nested", "--repo", "example/infra")
    assert edits.read_text() == "local edits"


@pytest.mark.parametrize("action", ["create", "add"])
def test_missing_nested_dependency_rolls_back_workspace_operation(workspace_root, action):
    parent = workspace_root.parent
    nested_dependency(parent)
    (parent / "leaf.git").rename(parent / "unavailable.git")
    record = parent / "personal-work/workspaces/nested/workspace.json"
    root = workspace_root / "nested"
    if action == "add":
        flow(parent, "workspace", "create", "nested", "--repo", "example/api")
        before = record.read_bytes()
        (root / "api/tracked").write_text("preserved")
    result = flow(parent, "agent", "workspace", action, "nested", "--repo", "example/library", ok=False)
    assert "example/library" in result.stderr and "leaf.git" in result.stderr
    if action == "add":
        assert before == record.read_bytes()
        assert (root / "api/tracked").read_text() == "preserved"
        assert not (root / "library").exists()
    else:
        assert not record.exists() and not root.exists()


def test_workspace_creation_records_roles_and_uses_each_remote_trunk(workspace_root: Path) -> None:
    creation = create_workspace(workspace_root, agent=True)
    root = workspace_root / "feature-work"
    assert creation["path"] == str(root)
    assert creation["branch"] == "feature/feature-work"
    for name, branch, trunk in (
        ("library", "feature/feature-work", "main"),
        ("api", "feature/feature-work", "develop"),
        ("infra", "main", "main"),
    ):
        clone = root / name
        assert git(clone, "branch", "--show-current") == branch
        assert git(clone, "rev-parse", "HEAD") == git(clone, "rev-parse", f"origin/{trunk}")
        assert {file.name for file in clone.iterdir()} == {".git", "tracked"}
    store = workspace_root.parent / "personal-work" / "workspaces" / root.name
    assert json.loads((store / "workspace.json").read_text())["members"] == [
        {"repository": "example/library", "role": "changed"},
        {"repository": "example/api", "role": "changed"},
        {"repository": "example/infra", "role": "reference"},
    ]


@pytest.mark.parametrize(
    ("catalog_value", "location"),
    [
        ("schema_version = 2", "schema_version"),
        ("schema_version = 1\nextra = []", "extra"),
        ('schema_version = 1\n[orgs.example]\ntrunk = ""', "orgs.example.trunk"),
        ('schema_version = 1\n[orgs.example]\ntrunk = "main"\nprotected = [""]', "orgs.example.protected"),
        ('schema_version = 1\n[repos."example/library"]', "repos.example/library"),
        (
            'schema_version = 1\n[orgs.example]\ntrunk = "main"\n[repos."example/library"]\ndeploys = "other"',
            "repos.example/library.deploys",
        ),
        (
            'schema_version = 1\n[orgs.example]\ntrunk = "main"\n[repos."example/library"]\ndepends_on = ["example/ghost"]',
            "repos.example/library.depends_on",
        ),
        (
            'schema_version = 1\n[orgs.example]\ntrunk = "main"\n[repos."example/library"]\ndepends_on = ["example/library"]',
            "repos.example/library.depends_on",
        ),
        (
            'schema_version = 1\n[orgs.example]\ntrunk = "main"\n[repos."example/library"]\ndepends_on = ["example/api"]\n[repos."example/api"]\ndeploys = ["example/library"]',
            "repos.example/api.deploys",
        ),
    ],
)
def test_invalid_catalog_refuses_workspace_creation_before_writes(
    operator: Path,
    monkeypatch: pytest.MonkeyPatch,
    catalog_value: str,
    location: str,
) -> None:
    operator.write_text(catalog_value)
    clone_root = operator.parent / "clones"
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(clone_root))
    result = flow(operator.parent, "agent", "workspace", "create", "work", "--repo", "example/library", ok=False)
    assert f"{operator}: {location}" in result.stderr
    assert not clone_root.exists()
    assert not (operator.parent / "personal-work").exists()


@pytest.mark.parametrize("nested", [False, True])
def test_workspace_creation_rolls_back_after_clone_or_remote_branch_failure(
    workspace_root: Path, nested, monkeypatch
) -> None:
    parent = workspace_root.parent
    if nested:
        workspace_root = parent / "personal-work/workspaces"
        monkeypatch.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(workspace_root))
    # Keep the second remote URL valid but make its catalog trunk unavailable.
    catalog = parent / "repos.toml"
    original = catalog.read_text()
    catalog.write_text(original.replace('trunk = "develop"', 'trunk = "absent"'))
    args = ("workspace", "create", "rollback", "--repo", "example/library", "--repo", "example/api")
    assert "absent" in flow(parent, *args, ok=False).stderr
    assert not (workspace_root / "rollback").exists()
    assert not (parent / "personal-work" / "workspaces" / "rollback").exists()
    catalog.write_text(original)
    git(parent / "api.git", "branch", "feature/rollback", "develop")
    assert "already exists on the remote" in flow(parent, *args, ok=False).stderr
    assert not (workspace_root / "rollback").exists()
    assert not (parent / "personal-work/workspaces/rollback").exists()
    git(parent / "api.git", "branch", "-D", "feature/rollback")
    flow(parent, *args)
    checkout = workspace_root / "rollback"
    assert ((checkout / "clones" if nested else checkout) / "library/.git").exists()


def test_add_promotes_reference_without_losing_edits_and_clones_members(workspace_root: Path) -> None:
    parent = workspace_root.parent
    flow(parent, "workspace", "create", "work", "--reference", "example/library")
    library = workspace_root / "work" / "library"
    (library / "tracked").write_text("keep this")
    flow(
        parent,
        "agent",
        "workspace",
        "add",
        "work",
        "--repo",
        "example/library",
        "--repo",
        "example/api",
        "--reference",
        "example/infra",
    )
    assert git(library, "branch", "--show-current") == "feature/work"
    assert (library / "tracked").read_text() == "keep this"
    assert git(library.parent / "api", "branch", "--show-current") == "feature/work"
    assert git(library.parent / "infra", "branch", "--show-current") == "main"


def test_second_promotion_failure_restores_first_reference_and_allows_retry(workspace_root: Path) -> None:
    parent = workspace_root.parent
    flow(parent, "workspace", "create", "work", "--reference", "example/library", "--reference", "example/api")
    library, api = (workspace_root / "work" / name for name in ("library", "api"))
    record = parent / "personal-work/workspaces/work/workspace.json"
    original = record.read_bytes()
    (library / "tracked").write_text("keep this edit")
    # This local ref prevents creating feature/work while allowing the remote preflight to pass.
    git(api, "branch", "feature")
    args = ("workspace", "add", "work", "--repo", "example/library", "--repo", "example/api")
    failure = flow(parent, *args, ok=False)
    assert "cannot lock ref" in failure.stderr
    assert record.read_bytes() == original
    assert git(library, "branch", "--show-current") == "main"
    assert git(api, "branch", "--show-current") == "develop"
    assert git(library, "branch", "--list", "feature/work") == ""
    assert (library / "tracked").read_text() == "keep this edit"
    git(api, "branch", "-m", "feature", "previous-feature")
    flow(parent, *args)
    assert all(git(repo, "branch", "--show-current") == "feature/work" for repo in (library, api))
    assert (library / "tracked").read_text() == "keep this edit"
    assert [member["role"] for member in json.loads(record.read_text())["members"]] == ["changed", "changed"]


def remote_branches(remote: Path) -> dict[str, str]:
    """Every branch the origin accepted, mapped to its commit."""
    refs = git(remote, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")
    return dict(line.split(" ", 1) for line in refs.splitlines())


@pytest.mark.parametrize("command", ["catch-up", "commit-and-publish"])
def test_agent_workspace_checks_all_writable_members_before_staging(
    workspace_root: Path, operator: Path, command: str, monkeypatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library, api = root / "library", root / "api"
    (library / "tracked").write_text("edit")
    catalog = operator.read_text()
    git(library, "config", "--global", "--unset-all", f"url.{workspace_root.parent / 'library.git'}.insteadOf")
    local_transport(workspace_root.parent, monkeypatch)

    def snapshot():
        return [
            (
                git(clone, "rev-parse", "HEAD"),
                git(clone, "diff", "--cached"),
                remote_branches(workspace_root.parent / f"{clone.name}.git"),
                (clone / ".git/FETCH_HEAD").read_bytes() if (clone / ".git/FETCH_HEAD").exists() else None,
            )
            for clone in (library, api)
        ]

    before = snapshot()
    operator.write_text(catalog.replace('[repos."example/api"]', '[repos."example/api"]\nagent_commit = false'))
    assert "example/api: agent commits and publishing are disabled" in flow(root, "agent", command, ok=False).stderr
    assert snapshot() == before
    operator.write_text(catalog)
    git(api, "remote", "set-url", "origin", "https://github.com/example/library.git")
    assert "does not match" in flow(root, "agent", command, ok=False).stderr
    assert snapshot() == before
    assert not (workspace_root.parent / "transport-events").exists()
    assert git(library, "diff", "--cached") == ""
    assert not (operator.parent / "test-attempts").exists()


@pytest.mark.parametrize("member_scope,log_failure", [(True, False), (False, False), (False, True)])
def test_agent_publishes_only_resolved_scope(workspace_root, monkeypatch, member_scope, log_failure):
    root = Path(create_workspace(workspace_root)["path"])
    library, api = root / "library", root / "api"
    branch = git(library, "branch", "--show-current")
    for member in (library, api):
        git(
            member,
            "config",
            "--global",
            "--unset-all",
            f"url.{workspace_root.parent / (member.name + '.git')}.insteadOf",
        )
        (member / "tracked").write_text(member.name)
    local_transport(workspace_root.parent, monkeypatch)
    git(api, "add", "tracked")
    sibling = (
        git(api, "rev-parse", "HEAD"),
        git(api, "diff", "--cached"),
        remote_branches(workspace_root.parent / "api.git"),
    )
    if log_failure:
        current = Path(json.loads(flow(library, "agent", "paths").stdout)["current"])
        current.mkdir(parents=True, exist_ok=True)
        objective = current / "objective.md"
        objective.write_text("Publish the workspace changes.")
        monkeypatch.chdir(library)
        result = CliRunner().invoke(
            cli,
            ["agent", "commit-and-publish", "--target", str(objective)],
            obj=CliAdapters(activity_opener=FailingActivityFile("append").open),
        )
        assert result.exit_code == 0, result.exception
        assert "test log write failed" in result.stderr
        assert "Pushed" in result.stdout
        remote_head = remote_branches(workspace_root.parent / "api.git")[branch]
        journal = objective.with_name("objective.md.activity.md").read_text()
        assert f"Committed {remote_head} on {branch}: Update api" in journal
        assert f"Pushed {remote_head} to origin/{branch} (api)" in journal
    else:
        flow(library, "agent", *(["--mode", "embedded"] if member_scope else []), "commit-and-publish")
    assert remote_branches(workspace_root.parent / "library.git")[branch] == git(library, "rev-parse", "HEAD")
    if member_scope:
        assert (
            git(api, "rev-parse", "HEAD"),
            git(api, "diff", "--cached"),
            remote_branches(workspace_root.parent / "api.git"),
        ) == sibling
    else:
        assert remote_branches(workspace_root.parent / "api.git")[branch] == git(api, "rev-parse", "HEAD")


def test_agent_publication_refuses_workspace_promoted_after_resolution(workspace_root, monkeypatch):
    from agent_flow.storage import local_lock

    root = Path(create_workspace(workspace_root)["path"])
    monkeypatch.chdir(root)
    objective = Path(json.loads(flow(root, "agent", "paths").stdout)["current"]) / "objective.md"
    objective.parent.mkdir(parents=True, exist_ok=True)
    objective.write_text("Publish reviewed members")
    (root / "infra/tracked").write_text("reference edit")

    def promote_before_lock(path):
        flow(root, "workspace", "add", "feature-work", "--repo", "example/infra")
        return local_lock(path)

    result = CliRunner().invoke(
        cli,
        ["agent", "commit-and-publish", "--target", str(objective)],
        obj=CliAdapters(acquire_lock=promote_before_lock),
    )
    assert result.exit_code and "workspace changed" in str(result.exception)
    assert not objective.with_name("objective.md.activity.md").exists()
    assert not git(root / "infra", "diff", "--cached")


def test_workspace_publish_refuses_unpublishable_member_before_staging_any_member(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library, api = root / "library", root / "api"
    for member in (library, api):
        (member / "tracked").write_text(member.name)
    origins = {member: remote_branches(workspace_root.parent / f"{member.name}.git") for member in (library, api)}
    heads = {member: git(member, "rev-parse", "HEAD") for member in (library, api)}

    def assert_untouched() -> None:
        for member in (library, api):
            assert git(member, "rev-parse", "HEAD") == heads[member]
            assert git(member, "diff", "--cached") == ""
            assert remote_branches(workspace_root.parent / f"{member.name}.git") == origins[member]

    git(api, "branch", "--set-upstream-to", "origin/develop")
    result = flow(library, "commit-and-publish", "--force", ok=False)
    assert "example/api" in result.stderr and "differently named upstream" in result.stderr
    assert_untouched()
    git(api, "branch", "--unset-upstream")
    git(api, "remote", "add", "backup", str(workspace_root.parent / "api.git"))
    for flags in ((), ("--force",)):
        ambiguous = flow(library, "commit-and-publish", *flags, ok=False)
        assert "example/api" in ambiguous.stderr and "usable configured remote" in ambiguous.stderr
        assert_untouched()


def test_workspace_publish_waits_for_every_commit_then_pushes_the_surviving_local_commit(
    workspace_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library, api, infra = (root / member for member in ("library", "api", "infra"))
    for member in (library, api, infra):
        (member / "tracked").write_text(member.name)
    origins = {member: remote_branches(workspace_root.parent / f"{member.name}.git") for member in (library, api)}
    monkeypatch.setenv("TEST_SUBJECT_FAILURE", "api")
    result = flow(root, "commit-and-publish", ok=False)
    assert "library: committed Update library" in result.stdout
    assert "api: commit failed" in result.stdout
    assert "infra: reference member has local changes, skipped" in result.stdout
    surviving = git(library, "rev-parse", "HEAD")
    assert git(library, "show", f"{surviving}:tracked") == "library"
    for member in (library, api):
        assert remote_branches(workspace_root.parent / f"{member.name}.git") == origins[member]
    monkeypatch.delenv("TEST_SUBJECT_FAILURE")
    result = flow(root, "commit-and-publish")
    assert "library: nothing to commit" in result.stdout
    assert git(library, "rev-parse", "HEAD") == surviving
    assert git(workspace_root.parent / "library.git", "rev-parse", "refs/heads/feature/feature-work") == surviving
    api_head = git(api, "rev-parse", "HEAD")
    assert git(workspace_root.parent / "api.git", "rev-parse", "refs/heads/feature/feature-work") == api_head
    assert git(api, "show", f"{api_head}:tracked") == "api"
    assert git(infra, "show", "HEAD:tracked") == "initial"
    assert (infra / "tracked").read_text() == "infra"


@pytest.mark.parametrize("command", ["commit", "commit-and-publish"])
def test_workspace_commit_preflight_is_all_or_nothing(
    workspace_root: Path,
    command: str,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library, api = root / "library", root / "api"
    (library / "tracked").write_text("library")
    (api / "tracked").write_text("api")
    catalog = workspace_root.parent / "repos.toml"
    original = catalog.read_text()
    before = {member: git(member, "rev-parse", "HEAD") for member in (library, api)}
    remotes = {member: workspace_root.parent / f"{member.name}.git" for member in (library, api)}
    remote_before = {member: remote_branches(remote) for member, remote in remotes.items()}

    def expect_refusal(reason: str, *flags: str) -> None:
        failure = flow(root, command, *flags, ok=False)
        assert reason in failure.stderr and ("example/api" in failure.stderr or str(api) in failure.stderr)
        for member in (library, api):
            assert git(member, "rev-parse", "HEAD") == before[member]
            assert git(member, "diff", "--cached") == ""

    protected = original.replace('trunk = "develop"', 'trunk = "develop"\nprotected = ["feature/*"]')
    catalog.write_text(protected)
    expect_refusal("protected pattern")
    if command == "commit-and-publish":
        git(api, "switch", "-c", "different")
        for flags in ((), ("--force",)):
            expect_refusal("differs from workspace branch", *flags)
        git(api, "switch", "--detach")
        for flags in ((), ("--force",)):
            expect_refusal("detached HEAD", *flags)
        git(api, "switch", "feature/feature-work")
        catalog.write_text(original.split('[repos."example/api"]')[0])
        for flags in ((), ("--force",)):
            expect_refusal("absent from", *flags)
    catalog.write_text(protected.split('[repos."example/infra"]')[0])
    flow(root, command, "--force")
    assert git(library, "show", "HEAD:tracked") == "library"
    assert git(api, "show", "HEAD:tracked") == "api"
    for member, remote in remotes.items():
        expected = remote_before[member].copy()
        if command == "commit-and-publish":
            expected["feature/feature-work"] = git(member, "rev-parse", "HEAD")
        assert remote_branches(remote) == expected


def test_list_and_delete_keep_local_work_and_portable_records(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    parent = workspace_root.parent
    infra = root / "infra"
    (infra / "untracked").write_text("keep")
    (infra / ".git" / "info" / "exclude").write_text("ignored\n")
    (infra / "ignored").write_text("optional")
    report = json.loads(flow(parent, "workspace", "list", "--json").stdout)
    assert report["schema_version"] == 1
    [row] = report["workspaces"]
    assert row["path"] == str(root) and row["last_activity"]
    assert row["deletion"] == {"status": "unsafe", "reasons": ["infra: uncommitted or untracked changes"]}
    assert row["members"][2] == {
        "name": "infra",
        "repository": "example/infra",
        "role": "reference",
        "path": str(infra),
        "findings": ["uncommitted or untracked changes"],
    }
    assert "infra" in flow(parent, "workspace", "delete", root.name, ok=False).stderr
    assert (infra / "untracked").is_file()
    deletion = json.loads(flow(parent, "workspace", "delete", root.name, "--force").stdout)
    assert deletion["members_with_ignored_files"] == 1
    assert not root.exists()
    [row] = json.loads(flow(parent, "workspace", "list", "--all", "--json").stdout)["workspaces"]
    assert row["path"] is None and row["last_activity"] is None and row["deletion"] is None
    assert all(member["path"] is None for member in row["members"])


def draft_workspace_brief(root: Path) -> Path:
    flow(root / "library", "agent", "clarify", "Test workspace contract")
    paths = json.loads(flow(root, "agent", "paths").stdout)
    [brief] = Path(paths["briefs"]).glob("*.md")
    return brief


def public_api_workspace_brief(root: Path) -> Path:
    brief = draft_workspace_brief(root)
    frontmatter, body = brief.read_text().split("contact_surfaces:", 1)
    brief.write_text(frontmatter + "contact_surfaces:\n  - public_api\n---\n" + body.split("\n---\n", 1)[1])
    return brief


def add_member_contracts(brief: Path, order: str = "1. library: release first\n2. api: then deploy") -> None:
    brief.write_text(
        brief.read_text().replace(
            "## Landing Order",
            "### library\n\nLibrary change.\n\n### api\n\nAPI change.\n\n## Landing Order\n\n" + order,
        )
    )


def spec_evidence(finding: str, *pointers: str) -> dict:
    return {"pointers": list(pointers), "finding": finding, "not_applicable_reason": ""}


def inspection(*obligations: str, specs: tuple[str, ...] = ()) -> dict:
    return {
        "coverage": [
            {
                "obligation": key,
                "status": "verified",
                "citations": [{"path": "library/tracked", "line": 1}],
                "evidence": f"{key} checked against tracked and target",
            }
            for key in (*obligations, *specs)
        ],
        "openapi": [
            {
                "obligation": key,
                "method": "fallback",
                "operations": spec_evidence(
                    "GET /filters and GET /favorites, query domain", "#/paths/~1filters/get", "#/paths/~1favorites/get"
                ),
                "security": spec_evidence("Inherited bearer token via session on both operations", "#/security"),
                "components": spec_evidence("Filter.visibility, response 200", "#/components/schemas/Filter"),
                "limitations": "",
                "references": spec_evidence(
                    "#/components/schemas/Filter -> FilterVisibility.parent -> Filter (cycle)",
                    "#/components/schemas/FilterVisibility/properties/parent",
                ),
                "unresolved_required_references": [],
                "fallback_reason": "CLI unavailable, traced local schema references manually",
            }
            for key in specs
        ],
    }


WORKSPACE_READY = {
    "inspection": "complete",
    "readiness": "ready",
    "report": "Source checked",
    **inspection("implementation", "tests", "contracts"),
}
COORDINATED = dict(
    WORKSPACE_READY, **inspection("integration", "acceptance", "workbook and artifacts", "reference:infra")
)


def workspace_provider(
    provider: StructuredReviewProvider,
    *docs: str,
    report: str = "Source checked",
    readiness: str = "ready",
    completion: dict | None = None,
) -> None:
    provider.complete(dict(COORDINATED, report=report, readiness=readiness, **(completion or {})))
    for member in ("library", "api"):
        provider.complete_lens(f"member-{member}", dict(WORKSPACE_READY, report=report, readiness=readiness))
    provider.complete_documentation(evidence=inspection(*docs))


def mark_ready(root: Path, gate: str, target: Path, *, managed: bool = False) -> Path:
    from fakes import review_brief

    reviewer = review_brief(root, target) if gate == "brief-review" else "test-review"
    if gate == "implementation-review":
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as environment:
            provider = StructuredReviewProvider(Path(directory) / "provider")
            environment.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
            workspace_provider(provider, completion={"workbook": "incomplete", "delivery": []} if managed else None)
            flow(root, "agent", "review", "implementation", "--target", str(target))
            reviewer = "test-review-session"
    result = flow(
        root, "agent", "gate", "mark-clean", "--gate", gate, "--target", str(target), "--review-agent-id", reviewer
    )
    return Path(json.loads(result.stdout)["record"])


def test_workspace_recovers_single_approval_before_activation_and_resume(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    queued = public_api_workspace_brief(root)
    add_member_contracts(queued)
    original = queued.read_bytes()

    def recover(target: Path) -> None:
        gate = mark_ready(root, "brief-review", target)
        record = json.loads(gate.read_text())
        del record["assessments"]
        gate.write_text(json.dumps(record))
        status = ("agent", "gate", "status", "--gate", "brief-review", "--target", str(target))
        assert json.loads(flow(root, *status).stdout)["reason"] == "combined_review_required"
        flow(root, "agent", "implement", "0001", ok=False)
        mark_ready(root, "brief-review", target)
        assert json.loads(flow(root, *status).stdout)["state"] == "QUALITY_GATE_FRESH"
        flow(root, "agent", "implement", "0001")

    recover(queued)
    current = json.loads(flow(root, "agent", "current").stdout)
    active = Path(current["brief_path"])
    book = Path(current["workbook_path"])
    flow(
        root, "agent", "workbook", "append", "--kind", "progress", "--title", "Checkpoint", "--body", "Keep this work."
    )
    before = book.read_bytes()
    member = root / "library" / "in-progress.txt"
    member.write_text("pending work")
    recover(active)
    assert json.loads(flow(root, "agent", "current").stdout)["brief_path"] == str(active)
    assert active.read_bytes() == queued.read_bytes() == original
    assert book.read_bytes() == before
    assert member.read_text() == "pending work"


def implementation_gate(root: Path, target: Path) -> dict:
    return json.loads(
        flow(root, "agent", "gate", "status", "--gate", "implementation-review", "--target", str(target)).stdout
    )


@pytest.fixture
def ready_workspace_provider(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> StructuredReviewProvider:
    provider = StructuredReviewProvider(workspace_root.parent / "test-workspace-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    return provider


@pytest.fixture
def guide_provider(ready_workspace_provider: StructuredReviewProvider) -> StructuredReviewProvider:
    provider = ready_workspace_provider
    members = ("library", "api", "infra")
    provider.complete(dict(WORKSPACE_READY, **inspection("integration", "acceptance", "workbook and artifacts")))
    docs = []
    for member in members:
        page = f"{member}/guide.md (repository)"
        docs.extend([f"documentation:{member}", page])
        provider.complete_lens(
            f"member-{member}", dict(WORKSPACE_READY, **inspection("implementation", "tests", "contracts", page))
        )
    provider.complete_documentation(evidence=inspection(*docs))
    return provider


def documentation_evidence(provider: StructuredReviewProvider) -> dict:
    prompt = (provider.directory / "documentation-prompt").read_text()
    return next(row["map"] for row in objects(prompt) if "target" in row and "map" in row)


def workspace_with_guides(workspace_root: Path, *, stealth_api: bool) -> Path:
    members = ("library", "api", "infra")
    args = [arg for name in members for arg in ("--repo", f"example/{name}")]
    root = Path(json.loads(flow(workspace_root.parent, "workspace", "create", "guides", *args).stdout)["path"])
    for name in members:
        member = root / name
        if name == "api" and stealth_api:
            config = register_member(root, name)
        else:
            flow(member, "--mode", "embedded", "init", "--no-agent", "--flavor", "python-lib")
            config = member / "agent-flow.config"
        with config.open("a") as stream:
            stream.write('\n[documentation]\n"guide.md"={role="guide"}\n')
        (member / "guide.md").write_text("# Contract\n")
    return root


@pytest.mark.parametrize("stealth_api", [False, True], ids=["embedded", "mixed"])
def test_workspace_review_validates_each_guide_and_allows_signoff(workspace_root, guide_provider, stealth_api):
    root = workspace_with_guides(workspace_root, stealth_api=stealth_api)
    target = draft_workspace_brief(root)
    if stealth_api:
        direct = flow(root / "api", "agent", "--mode", "stealth", "validate", "docs")
        assert json.loads(direct.stdout)["ok"]
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert "documentation validation is repository-scoped" not in result.stdout
    assert result.stdout.strip().endswith("ready")
    evidence = documentation_evidence(guide_provider)
    for name, trunk in (("library", "main"), ("api", "develop"), ("infra", "main")):
        data = evidence[str(root / name)]
        assert any(row["path"] == "guide.md" for row in data["entries"])
        assert data["references"]["base"] == f"origin/{trunk}"
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"


def test_workspace_root_cannot_validate_docs(workspace_root):
    create_workspace(workspace_root)
    result = flow(workspace_root.parent, "agent", "--workspace", "feature-work", "validate", "docs", ok=False)
    assert "documentation validation is repository-scoped; select a member checkout" in result.stderr


def test_mixed_review_blocks_on_missing_member_base(workspace_root, operator, guide_provider):
    root = workspace_with_guides(workspace_root, stealth_api=True)
    target = draft_workspace_brief(root)
    write_catalog(
        operator, '[repos."example/library"]\n[repos."example/api"]\ntrunk = "unavailable"\n[repos."example/infra"]\n'
    )
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert str(root / "api") in result.stdout and "origin/unavailable" in result.stdout
    assert result.stdout.strip().endswith("blocked")
    mark = flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )
    assert "Missing or stale coordinated implementation and documentation review" in mark.stderr
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"


def test_execution_guide_replaces_deleted_registration_only_for_its_owner(workspace_root, ready_workspace_provider):
    root = Path(create_workspace(workspace_root)["path"])
    config = register_member(root, "api")
    with config.open("a") as stream:
        stream.write('\n[documentation]\n"tracked"={role="guide"}\n')
    configure_member_rollout(root / "library")
    target = draft_workspace_brief(root)
    add_member_contracts(target)
    mark_ready(root, "brief-review", target)
    flow(root, "agent", "implement", "0001")

    # The shared map still names the old file on trunk.
    (root / "api/tracked").rename(root / "api/replacement.md")
    patch = workspace_root.parent / "replacement.toml"
    patch.write_text('documentation."replacement.md"={role="guide",label="behavior"}')
    args = (
        "agent",
        "configure",
        "--scope",
        "execution",
        "--member",
        "api",
        "--patch",
        str(patch),
        "--remove",
        "documentation.tracked",
    )
    token = json.loads(flow(root, *args).stdout)["approval"]
    flow(root, *args, "--approve", token)

    workspace_provider(
        ready_workspace_provider,
        "documentation:library",
        "library/library-plan.md (repository)",
        "library/library-guide.md (repository)",
        "documentation:api",
        "api/replacement.md (repository)",
    )
    flow(root, "agent", "review", "implementation", "--target", str(target))
    evidence = documentation_evidence(ready_workspace_provider)
    api = evidence[str(root / "api")]
    assert any(row["path"] == "replacement.md" and row["label"] == "behavior" for row in api["entries"])
    assert api["references"]["findings"] == []
    assert all(row["path"] != "replacement.md" for row in evidence[str(root / "library")]["entries"])

    other = Path(create_workspace(workspace_root, "another")["path"])
    other_target = draft_workspace_brief(other)
    (other / "api/tracked").rename(other / "api/replacement.md")
    workspace_provider(ready_workspace_provider, "documentation:api", "api/tracked (repository)")
    flow(other, "agent", "review", "implementation", "--target", str(other_target))
    control = documentation_evidence(ready_workspace_provider)[str(other / "api")]
    assert any(
        item["kind"] == "canonical" and item["target"] == "tracked" for item in control["references"]["findings"]
    )
    assert not any(row.get("label") == "behavior" for row in control["entries"])


def test_documentation_missing_catalog_base_blocks_committed_change(
    repo: Path, operator: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_catalog(operator, '[repos."example/library"]\ntrunk = "unavailable"\n')
    configure_member_rollout(repo)
    target = repo / "library-plan.md"
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Document the library rollout")
    assert not git(repo, "status", "--porcelain")
    provider = StructuredReviewProvider(operator.parent / "test-base-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    provider.complete({"readiness": "ready", "report": "Source checked"})
    provider.complete_documentation()
    result = flow(repo, "agent", "review", "implementation", "--target", str(target))
    assert "## Documentation" in result.stdout
    assert "origin/unavailable" in result.stdout and result.stdout.strip().endswith("blocked")
    assert "origin/unavailable" in (provider.directory / "documentation-prompt").read_text()
    mark = flow(
        repo,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )
    assert "combined verdict" in mark.stderr
    assert implementation_gate(repo, target)["state"] == "QUALITY_GATE_REQUIRED"


@pytest.mark.parametrize("with_readme", [True, False])
def test_unconfigured_member_code_change_reports_missing_guidance(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, with_readme: bool
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library = root / "library"
    if with_readme:
        (library / "README.md").write_text("# Library\nCall load()")
        git(library, "add", "README.md")
        git(library, "commit", "-m", "Document the loader")
        git(library, "update-ref", "refs/remotes/origin/main", "HEAD")
    target = draft_workspace_brief(root)
    (library / "loader.py").write_text("def load(path): return path")
    provider = StructuredReviewProvider(workspace_root.parent / "test-unconfigured-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider, "documentation:library", *(["library/README.md (repository)"] if with_readme else []))
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    member_prompt = (provider.directory / "prompt-member-library").read_text()
    member = next(row for row in objects(member_prompt) if row.get("path") == str(library) and "configuration" in row)
    assert member["configuration"] == "none" and member["flavor"] is None
    coverage = next(row for row in objects(member_prompt) if "documentation_map" in row)
    assert coverage["documentation_map"] is None and coverage["limitations"]
    assert "loader.py" in coverage["changes"]
    assert "## Documentation" in result.stdout
    evidence = documentation_evidence(provider)
    assert str(root / "infra") not in evidence
    data = evidence[str(library)]
    assert data["limitations"] == coverage["limitations"]
    assert any(reason in result.stdout and str(library) in result.stdout for reason in data["limitations"])
    assert "loader.py" in data["changes"]
    assert {row["path"] for row in data["entries"]} == ({"README.md"} if with_readme else set())


def test_documentation_unconfigured_member_requires_review(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    (root / "library" / "changed.md").write_text("# Local contract")
    result = subprocess.run(
        [
            "agent-flow",
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            "implementation-review",
            "--target",
            str(target),
            "--review-agent-id",
            "test-missing",
        ],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0 and "documentation" in result.stderr


def configure_member_with_private_records(member: Path) -> None:
    (member / "changes").mkdir()
    for name in ("notes.md", "draft.md"):
        (member / "changes" / name).write_text("# Private\n[Private workflow link](private-only.md)")
    (member / "agent-flow.config").write_text("""
[documentation]
"changes/notes.md"={role="plan"}
"guide.md"={role="guide"}
[components.lib]
path="."
flavor="python-lib"
[components.lib.documentation]
"changes/draft.md"={role="standard", label="canonical"}
""")
    (member / "guide.md").write_text("# Guide")


@pytest.mark.parametrize("stale", [False, True])
def test_workspace_combined_review_excludes_member_records_and_detects_sibling_edits(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, stale: bool
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    configure_member_with_private_records(root / "library")
    target = draft_workspace_brief(root)
    (root / "library/loader.py").write_text("def load(): pass")
    provider = StructuredReviewProvider(workspace_root.parent / "test-member-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider, "documentation:library", "library/guide.md (repository)")
    provider.complete_lens(
        "member-library",
        dict(WORKSPACE_READY, **inspection("implementation", "tests", "contracts", "library/guide.md (repository)")),
    )
    if stale:
        provider.change_during_review(root / "infra/tracked", "changed")
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=not stale)
    prompt = (provider.directory / "documentation-prompt").read_text()
    assert "guide.md" in prompt
    assert "changes/notes.md" not in prompt and "changes/draft.md" not in prompt
    assert "private-only.md" not in prompt
    if stale:
        assert "Stale snapshot" in result.stderr
        flow(
            root,
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            "implementation-review",
            "--target",
            str(target),
            "--review-agent-id",
            "test-review-session",
            ok=False,
        )
    else:
        assert result.stdout.strip().endswith("ready")


def configure_member_rollout(member: Path) -> None:
    flow(member, "--mode", "embedded", "init", "--no-agent", "--flavor", "python-lib")
    (member / f"{member.name}-plan.md").write_text("# Transition")
    (member / f"{member.name}-guide.md").write_text("# Shared rules")
    with (member / "agent-flow.config").open("a") as stream:
        stream.write(
            f'\n[documentation]\n"{member.name}-plan.md"={{role="plan"}}\n'
            f'"{member.name}-guide.md"={{role="standard", label="architecture"}}\n'
        )


def test_workspace_selects_named_member_before_diff(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    for member in ("library", "infra"):
        configure_member_rollout(root / member)
    provider = StructuredReviewProvider(workspace_root.parent / "test-brief-provider")
    provider.brief_pair()
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    objective = "Finish the library rollout"
    target = root / "library" / "objective.md"
    target.write_text(objective)
    clarify = flow(root, "agent", "clarify", "--ad-hoc", objective)
    flow(root, "agent", "review", "brief", "--target", str(target))
    for prompt in [
        clarify.stdout,
        (provider.directory / "prompt-general").read_text(),
        (provider.directory / "prompt-feasibility").read_text(),
    ]:
        assert "library-plan.md" in prompt and "library-guide.md" in prompt
        assert "infra-plan.md" not in prompt and "infra-guide.md" not in prompt
        assert "objective names library" in prompt


def test_workspace_discovers_live_member_configs_and_applies_scoped_review_guidance(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library, api, infra = (root / member for member in ("library", "api", "infra"))
    parent = workspace_root.parent
    create_origin(parent, "notes")
    catalog = parent / "repos.toml"
    with catalog.open("a") as stream:
        stream.write('[repos."example/notes"]\n')
    flow(parent, "agent", "workspace", "add", root.name, "--reference", "example/notes")
    (infra / "AGENTS.md").write_text("Follow infrastructure instructions.\n")
    flow(library, "--mode", "embedded", "init", "--no-agent", "--flavor", "python-lib")
    git(api, "remote", "set-url", "origin", "https://github.com/example/api.git")
    flow(api, "--mode", "stealth", "init", "--no-agent", "--flavor", "web-app")
    stealth = Path(json.loads(flow(api, "agent", "--mode", "stealth", "paths").stdout)["config"])
    for member, config in ((api, stealth), (library, library / "agent-flow.config")):
        (member / "contract.md").write_text(f"# {member.name} contract\n")
        (member / "checklist.md").write_text("# Test rules\n")
        with config.open("a") as stream:
            stream.write(
                '\n[canonical_docs.contract]\npaths = ["contract.md"]\n'
                '[test_review]\nchecklist_path = "checklist.md"\nchecklist_section = "Test rules"\n'
            )
        (member / "AGENTS.md").write_text(f"Follow {member.name} instructions.\n")
    discovered = json.loads(flow(infra, "agent", "discover").stdout)
    assert discovered["configured"] is True
    assert discovered["storage"]["mode"] == "workspace"
    assert [(row["name"], row["flavor"], row["configuration"]) for row in discovered["workspace"]["members"]] == [
        ("library", "python-lib", "embedded"),
        ("api", "web-app", "stealth"),
        ("infra", None, "none"),
        ("notes", None, "none"),
    ]
    explained, _ = json.JSONDecoder().raw_decode(flow(infra, "status", "--explain").stdout)
    owner = flow(infra, "agent", "prompt", "implement").stdout
    assert "prompt judgement" in owner and "# Engineering Principles" not in owner
    assert "# Engineering Principles" in flow(infra, "agent", "prompt", "judgement").stdout
    assert explained["mode"] == "workspace"
    assert explained["workspace"]["members"] == discovered["workspace"]["members"]
    for prompt in ("clarify", "implement", "review-brief", "review", "alignment-review"):
        output = flow(infra, "agent", "prompt", prompt).stdout
        assert all(str(member / "AGENTS.md") in output for member in (api, library, infra))
        assert "### notes (reference)" in output
        assert str(library / "checklist.md") in output and str(api / "contract.md") in output
        assert "`api` depends_on `library`" in output and "`infra` deploys `api`" in output
    new_doc = library / "release.md"
    new_doc.write_text("# Release instructions\n")
    with (library / "agent-flow.config").open("a") as stream:
        stream.write('\n[canonical_docs.release]\npaths = ["release.md"]\n')
    for prompt in ("review-brief", "review", "alignment-review"):
        assert str(new_doc) in flow(infra, "agent", "prompt", prompt).stdout
    documentation = flow(infra, "agent", "prompt", "review-docs").stdout
    assert str(api / "contract.md") in documentation and str(new_doc) in documentation
    from agent_flow.templates import render_template

    focus = render_template("partials/flavor-focus.md.j2", {"focus_flavor": "web-app"}).strip()
    assert "Flavor `web-app`" in documentation and focus not in documentation
    assert focus in flow(infra, "agent", "prompt", "review").stdout
    (api / "contract.md").unlink()
    failure = flow(infra, "agent", "prompt", "review", ok=False)
    assert "example/api" in failure.stderr and "contract.md" in failure.stderr
    alignment = flow(infra, "agent", "prompt", "alignment-review").stdout
    assert str(api / "contract.md") in alignment
    assert str(new_doc) in alignment


def test_workspace_prompts_omit_sibling_guidance_when_its_repositories_have_no_edges(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    catalog = workspace_root.parent / "repos.toml"
    write_catalog(catalog, '[repos."example/library"]\n[repos."example/api"]\n[repos."example/infra"]\n')
    for prompt in ("clarify", "implement", "review-brief", "review"):
        output = flow(root, "agent", "prompt", prompt).stdout
        assert "### Declared relationships" not in output
        assert " depends_on `" not in output and " deploys `" not in output


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_single_repository_prompts_explain_workspace_selection(repo: Path, mode: str) -> None:
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    flow(repo, "init", "--mode", mode, "--no-agent")
    discovered = json.loads(flow(repo, "agent", "discover").stdout)
    assert discovered["storage"]["mode"] == mode

    for prompt in ("clarify", "implement"):
        output = flow(repo, "agent", "prompt", prompt).stdout
        assert "agent-flow agent workspace create <id>" in output
        assert f"agent-flow agent --workspace <id> {prompt}" in output
        assert "agent-flow agent workspace add <id>" in output


@pytest.mark.parametrize("kind", ["absolute", "traversal", "symlink"])
def test_workspace_review_rejects_documents_outside_member_checkout(workspace_root: Path, kind: str) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    member = root / "library"
    outside = root / "outside-policy.md"
    outside.write_text("# Outside policy\n")
    (member / "linked-policy.md").symlink_to(outside)
    declared = {"absolute": str(outside), "traversal": "../outside-policy.md", "symlink": "linked-policy.md"}[kind]
    (member / "agent-flow.config").write_text(f"[canonical_docs.policy]\npaths = [{json.dumps(declared)}]\n")

    failure = flow(root, "agent", "prompt", "review", ok=False)

    assert "example/library" in failure.stderr and "inside the source checkout" in failure.stderr


@pytest.mark.parametrize("mixed", [False, True])
def test_workspace_alignment_requires_disclosure_of_members_without_guidance(
    workspace_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    mixed: bool,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    documents = []
    if mixed:
        library = root / "library"
        (library / "policy.md").write_text("# Policy\n")
        (library / "agent-flow.config").write_text('[canonical_docs.policy]\npaths = ["policy.md"]\n')
        documents.append("library/policy.md")
    provider = StructuredReviewProvider(workspace_root.parent / "alignment-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    report = {
        "schema_version": 1,
        "status": "aligned",
        "summary": "All supplied rules were applied.",
        "findings": [],
        "coverage": [
            {
                "document": document,
                "status": "reviewed",
                "areas": ["policy"],
                "evidence": "Reviewed source against the policy.",
                "limitations": [],
            }
            for document in documents
        ],
        "documentation_coherence": {
            "reviewer": "test-documentation-reviewer",
            "status": "coherent",
            "documents": documents,
            "comparisons": ["Reviewed available policies."],
            "limitations": [],
        },
        "test_checklist": {"path": None, "section": None, "areas": [], "limitations": []},
        "limitations": [],
    }
    provider.complete(report)

    result = flow(root, "agent", "alignment-review", ok=False)

    assert "example/api" in result.stderr and "example/infra" in result.stderr
    report["status"] = "blocked"
    missing = ("api", "infra") if mixed else ("library", "api", "infra")
    report["limitations"] = [f"example/{name}: member has no agent-flow configuration." for name in missing]
    if not mixed:
        report["limitations"].append("Workspace has no configured canonical documents.")
    provider.complete(report)
    accepted = flow(root, "agent", "alignment-review")
    assert json.loads(accepted.stdout)["status"] == "blocked"


def record_verified_workspace_implementation(root: Path, book: Path) -> None:
    flow(root, "agent", "workbook", "append", "--kind", "implementation", "--title", "Scenarios")
    assert not json.loads(flow(root, "agent", "workbook", "validate").stdout)["ok"]
    complete_workbook_entry(
        book,
        "Updated both members.",
        "Both member contracts are covered.",
        "Verified both members.",
        "None.",
        "Both deliveries are required.",
        "None.",
    )
    assert json.loads(flow(root, "agent", "workbook", "validate").stdout)["ok"]


def test_guarded_workspace_finish_requires_every_changed_member(workspace_root, monkeypatch, github):
    root = Path(create_workspace(workspace_root)["path"])
    flow(root / "library", "--mode", "embedded", "init", "--no-agent")
    (root / "library" / "changed.md").write_text("# Changed library contract")
    git(root / "library", "add", ".")
    git(root / "library", "commit", "-m", "Document the changed library contract")
    brief = draft_workspace_brief(root)
    add_member_contracts(brief)
    mark_ready(root, "brief-review", brief)
    flow(root, "agent", "implement", "0001")
    current = json.loads(flow(root, "agent", "current").stdout)
    target = current["brief_path"]
    book = Path(current["workbook_path"])
    record_verified_workspace_implementation(root, book)
    provider = StructuredReviewProvider(workspace_root.parent / "reviewer")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    rows = []
    for member in ("library", "api"):
        repo, head = "example/" + member, git(root / member, "rev-parse", "HEAD")
        rows.append({"repository": repo, "branch": root.name, "head": head, "pr": 3})
        github.open_pull_request(repo, 3, f"example:{root.name}", head=head)
        github.close_pull_request(3, merged=True)
        workspace_provider(
            provider,
            "documentation:library",
            "library/changed.md (repository)",
            report="Reviewed",
            completion={"workbook": "approved", "delivery": rows},
        )
        reviewed = flow(root, "agent", "review", "implementation", "--target", target)
        assert "## Documentation" in reviewed.stdout
        flow(
            root,
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            "implementation-review",
            "--target",
            target,
            "--review-agent-id",
            "test-review-session",
        )
        result = json.loads(flow(root, "agent", "finish", "--check").stdout)
        if member == "library":
            assert not result["eligible"] and "example/api" in str(result["reasons"])
    assert result["eligible"], result
    member_record = root / "library" / "changes" / "briefs" / "0002-member.md"
    member_record.parent.mkdir(parents=True, exist_ok=True)
    member_record.write_text("Separate member workflow")
    assert "changes/" in git(root / "library", "status", "--porcelain")
    assessment = json.loads(flow(root, "agent", "finish", "--check").stdout)
    assert assessment["eligible"], assessment
    source = root / "library" / "changed.md"
    original = source.read_bytes()
    source.write_text("Undelivered source edit")
    assert not json.loads(flow(root, "agent", "finish", "--check").stdout)["eligible"]
    flow(root, "agent", "finish", "0001", ok=False)
    assert book.is_file() and member_record.is_file()
    source.write_bytes(original)
    gates = Path(json.loads(flow(root, "agent", "paths").stdout)["gates"])
    receipt = gates.parent / "completion.json"
    saved = receipt.read_bytes()
    for metadata in ({}, None, {"session_id": "other", "repair": None}):
        receipt.write_text(json.dumps({**json.loads(saved), "documentation": metadata}))
        assessment = json.loads(flow(root, "agent", "finish", "--check").stdout)
        assert not assessment["eligible"] and "documentation" in str(assessment["reasons"])
        flow(root, "agent", "finish", "0001", ok=False)
        assert book.is_file() and "status: todo" in brief.read_text()
    receipt.write_bytes(saved)
    assert json.loads(flow(root, "agent", "finish", "--check").stdout)["eligible"]
    provider.complete_documentation(inspection="incomplete", evidence=inspection())
    blocked = flow(root, "agent", "review", "implementation", "--target", target)
    assert blocked.stdout.strip().endswith("blocked")
    assert not json.loads(flow(root, "agent", "finish", "--check").stdout)["eligible"]
    flow(root, "agent", "finish", "0001", ok=False)
    assert book.is_file() and "status: todo" in brief.read_text()
    provider.complete_documentation(evidence=inspection("documentation:library", "library/changed.md (repository)"))
    flow(root, "agent", "review", "implementation", "--target", target)
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        target,
        "--review-agent-id",
        "test-review-session",
    )
    flow(root, "agent", "finish", "0001")
    assert "status: done" in brief.read_text() and book.is_file()
    assert member_record.read_text() == "Separate member workflow"
    assert all((root / name).is_dir() for name in ("infra", "library", "api"))


def test_workspace_loop_validation_selection_and_gate_coverage(workspace_root: Path) -> None:
    selected = create_workspace(workspace_root)
    root = Path(selected["path"])
    library, api, infra = (root / member for member in ("library", "api", "infra"))
    unrelated = workspace_root.parent
    flow(library, "--mode", "embedded", "init", "--no-agent")
    git(api, "remote", "set-url", "origin", "https://github.com/example/api.git")
    flow(api, "--mode", "stealth", "init", "--no-agent")
    api_config = Path(json.loads(flow(api, "agent", "--mode", "stealth", "paths").stdout)["config"])
    brief = draft_workspace_brief(root)
    assert brief.is_relative_to(unrelated / "personal-work")
    assert "project_flavor:" not in brief.read_text() and "## Current Behavior" not in brief.read_text()
    ad_hoc = flow(unrelated, "agent", "--workspace", root.name, "clarify", "--ad-hoc", "Test")
    assert f"agent-flow agent --workspace {root.name}" in ad_hoc.stdout
    assert str(api) in ad_hoc.stdout
    assert "select" in flow(infra, "agent", "testing-review", ok=False).stderr
    assert (
        "--workspace cannot be combined"
        in flow(api, "agent", "--workspace", root.name, "--mode", "embedded", "status", ok=False).stderr
    )
    assert "unknown workspace" in flow(unrelated, "agent", "--workspace", "absent", "status", ok=False).stderr
    add_member_contracts(brief)
    valid = brief.read_text()
    for invalid, problem in (
        (valid.replace("## Member Changes", "## Changes"), "member_changes_missing"),
        (valid.replace("### library", "### ghost"), "member_unknown"),
        (valid.replace("## Landing Order", "## Order"), "landing_order_missing"),
        (valid.replace("2. api: then deploy", ""), "landing_order_member_missing"),
        (valid.replace("2. api:", "2. library:"), "landing_order_duplicate"),
        (valid.replace("2. api:", "2. infra:"), "landing_order_member_invalid"),
    ):
        brief.write_text(invalid)
        report = json.loads(flow(library, "agent", "validate", "brief", str(brief)).stdout)
        assert not report["ok"] and problem in {error["code"] for error in report["errors"]}
    brief.write_text(valid)
    assert json.loads(flow(library, "agent", "validate", "brief", str(brief)).stdout)["ok"]
    mark_ready(library, "brief-review", brief)
    flow(unrelated, "agent", "--workspace", root.name, "implement", "0001")
    current = json.loads(flow(infra, "agent", "current").stdout)
    active = Path(current["brief_path"])
    assert active.read_text() == brief.read_text()
    mark_ready(api, "implementation-review", active, managed=True)
    assert implementation_gate(root, active)["state"] == "QUALITY_GATE_FRESH"
    for path in (api / "tracked", infra / "tracked", library / "agent-flow.config", api_config):
        old = path.read_text()
        path.write_text(old + ("\n[workflow]\nstart_launches_agent = false\n" if path == api_config else "\n# edit\n"))
        assert implementation_gate(root, active)["reason"] == "workspace_changed"
        path.write_text(old)
        assert implementation_gate(root, active)["state"] == "QUALITY_GATE_FRESH"
    catalog = unrelated / "repos.toml"
    old_catalog = catalog.read_text()
    modifications = [
        old_catalog.replace('trunk = "develop"', 'trunk = "next"'),
        old_catalog.replace('protected = ["release/*"]', 'protected = ["release/*", "next/*"]'),
        old_catalog.replace('depends_on = ["example/library"]', 'depends_on = ["example/infra"]').replace(
            'deploys = ["example/api"]', ""
        ),
        old_catalog + '\n[repos."example/other"]\ndepends_on = ["example/api"]\n',
    ]
    for modified in modifications:
        catalog.write_text(modified)
        assert implementation_gate(library, active)["reason"] == "workspace_changed"
    catalog.write_text(old_catalog + '\n[orgs.another]\ntrunk = "main"\n[repos."another/other"]\n')
    assert implementation_gate(library, active)["state"] == "QUALITY_GATE_FRESH"
    git(api, "switch", "-c", "off-branch")
    assert implementation_gate(library, active)["reason"] == "workspace_changed"
    git(api, "switch", selected["branch"])
    assert implementation_gate(library, active)["state"] == "QUALITY_GATE_FRESH"
    git(api, "commit", "--allow-empty", "-m", "Record member verification")
    assert "api/@head" in implementation_gate(library, active)["workspace_changes"]["changed"]
    assert not (api / "changes").exists() and not (infra / "changes").exists()


def test_workspace_gate_excludes_member_workflow_files(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library, reference = root / "library", root / "infra"
    records = library / "changes" / "current" / "WORKBOOK.md"
    records.parent.mkdir(parents=True)
    records.write_text("# Member workbook\n")
    (library / "agent-flow.config").write_text('[canonical_docs.notes]\npaths = ["changes/current/WORKBOOK.md"]\n')
    brief = draft_workspace_brief(root)
    mark_ready(root, "brief-review", brief)
    flow(root, "agent", "implement", "0001")
    active = Path(json.loads(flow(root, "agent", "current").stdout)["brief_path"])
    mark_ready(root, "implementation-review", active, managed=True)
    assert implementation_gate(root, active)["state"] == "QUALITY_GATE_FRESH"

    records.write_text("# Member workbook\n\nLocal verification notes.\n")

    assert implementation_gate(root, active)["state"] == "QUALITY_GATE_FRESH"
    records.unlink()
    assert implementation_gate(root, active)["state"] == "QUALITY_GATE_FRESH"
    # A member without an embedded configuration keeps no workflow records there; its `changes/` is source.
    (reference / "changes").mkdir()
    (reference / "changes" / "release-notes.md").write_text("# Source file\n")
    assert implementation_gate(root, active)["reason"] == "workspace_changed"


def test_member_workflow_file_cannot_be_a_workspace_target(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    records = root / "library" / "changes" / "current" / "CHANGE.md"
    records.parent.mkdir(parents=True)
    records.write_text("# Member brief\n")
    (root / "library" / "agent-flow.config").write_text("")
    source = root / "infra" / "changes" / "release-notes.md"
    source.parent.mkdir()
    source.write_text("# Source file\n")
    target = ("--target", str(records))

    marked = flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        *target,
        "--review-agent-id",
        "x",
        ok=False,
    )
    reviewed = flow(root, "agent", "review", "implementation", *target, ok=False)
    implemented = flow(root, "agent", "implement", str(records), ok=False)

    assert "outside workspace scope" in marked.stderr
    assert "outside workspace scope" in reviewed.stderr
    assert "outside workspace scope" in implemented.stderr
    assert "Member brief" not in implemented.stdout
    assert implementation_gate(root, root / "library" / "tracked")["reason"] == "no_record"
    # A member without an embedded configuration has no workflow records in its checkout.
    provider = StructuredReviewProvider(workspace_root.parent / "test-documentation-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider, "documentation:infra", "infra/changes/release-notes.md (repository)")
    review = flow(root, "agent", "review", "implementation", "--target", str(source))
    assert "## Documentation" in review.stdout
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(source),
        "--review-agent-id",
        "test-review-session",
    )
    assert implementation_gate(root, source)["state"] == "QUALITY_GATE_FRESH"


def test_delete_abandons_active_execution_but_preserves_workbook(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    brief = draft_workspace_brief(root)
    frontmatter, body = brief.read_text().split("contact_surfaces:", 1)
    brief.write_text(frontmatter + "contact_surfaces:\n  - public_api\n---\n" + body.split("\n---\n", 1)[1])
    mark_ready(root, "brief-review", brief)
    flow(root, "agent", "implement", "0001")
    paths = json.loads(flow(root, "agent", "paths").stdout)
    execution = Path(paths["current"])
    assert (execution / "WORKBOOK.md").exists()
    flow(workspace_root.parent, "workspace", "delete", root.name)
    assert not root.exists() and not Path(paths["gates"]).exists()
    assert json.loads((execution / "execution.json").read_text())["status"] == "abandoned"
    assert (execution / "WORKBOOK.md").is_file() and brief.is_file()
    assert (
        "no clones on this machine"
        in flow(workspace_root.parent, "agent", "--workspace", root.name, "status", ok=False).stderr
    )


@pytest.fixture
def github(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    world = FakeGitHub(workspace_root.parent / "github-tools")
    monkeypatch.setenv("PATH", str(world.directory) + os.pathsep + os.environ["PATH"])
    for key, value in world.env.items():
        monkeypatch.setenv(key, value)
    for name in ("library", "api", "infra"):
        world.repository(f"example/{name}")
    return world


def publish_workspace(root: Path, *members: str) -> dict[str, str]:
    for member in members:
        (root / member / "tracked").write_text(member)
    flow(root, "commit-and-publish")
    return {member: git(root / member, "rev-parse", "HEAD") for member in members}


def test_gc_reports_off_branch_rechecks_safety_and_only_deletes_collectable(
    workspace_root: Path,
    github: FakeGitHub,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    empty = Path(create_workspace(workspace_root, "empty")["path"])
    parent = workspace_root.parent
    flow(parent, "workspace", "create", "context-only", "--reference", "example/infra")
    [tip] = publish_workspace(root, "library").values()
    url = github.open_pull_request("example/library", 11, "example:feature/feature-work", head=tip)
    github.close_pull_request(11, merged=True)
    git(root / "library", "switch", "main")
    rows = json.loads(flow(parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"]
    by_id = {row["id"]: row for row in rows}
    assert by_id["context-only"]["verdict"] == "reference only"
    assert by_id["empty"]["verdict"] == "empty"
    row = by_id[root.name]
    assert row["verdict"] == "off branch" and row["deleted"] is False
    assert [member["state"] for member in row["members"]] == ["off branch", "untouched", None]
    assert row["members"][0]["pull_request"] == url
    assert row["members"][1]["pull_request"] is None
    git(root / "library", "switch", "feature/feature-work")
    (root / "api" / "extra").write_text("keep this")
    rows = json.loads(flow(parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"]
    row = next(item for item in rows if item["id"] == root.name)
    assert row["verdict"] == "unsafe" and not row["deleted"]
    assert row["members"][1]["findings"] == ["uncommitted or untracked changes"]
    (root / "api" / "extra").unlink()
    rows = json.loads(flow(parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"]
    row = next(item for item in rows if item["id"] == root.name)
    assert row["verdict"] == "collectable" and row["deleted"]
    assert not root.exists() and empty.is_dir() and (workspace_root / "context-only").is_dir()


@pytest.mark.parametrize(
    ("left", "right", "verdict"),
    [
        ("in review", "rejected upstream", "in review"),
        ("merged", "unpublished", "unpublished"),
        ("ahead of merge", "merged", "ahead of merge"),
        ("rejected upstream", "merged", "rejected upstream"),
        ("unknown", "in review", "unknown"),
    ],
)
def test_gc_keeps_all_member_states_when_verdict_has_precedence(
    workspace_root: Path,
    github: FakeGitHub,
    left: str,
    right: str,
    verdict: str,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    heads = publish_workspace(root, "library", "api")
    for number, (member, state) in enumerate(zip(("library", "api"), (left, right), strict=True), 11):
        repository = f"example/{member}"
        if state == "unknown":
            github.fail("HTTP 401: Bad credentials", endpoint=f"repos/{repository}")
        elif state != "unpublished":
            head = "b" * 40 if state == "ahead of merge" else heads[member]
            github.open_pull_request(repository, number, "example:feature/feature-work", head=head)
            if state != "in review":
                github.close_pull_request(number, merged=state != "rejected upstream")
    [row] = json.loads(flow(workspace_root.parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"]
    assert row["verdict"] == verdict and row["reason"] and not row["deleted"]
    assert [member["state"] for member in row["members"]] == [left, right, None]
    assert root.is_dir()


def open_workspace_requests(root: Path, github: FakeGitHub) -> dict[str, str]:
    heads = publish_workspace(root, "library", "api")
    for member, head in heads.items():
        github.push(f"example/{member}", "feature/feature-work", head)
    for number, (member, head) in enumerate(heads.items(), 11):
        github.open_pull_request(f"example/{member}", number, "example:feature/feature-work", head=head)
    return heads


@pytest.mark.parametrize(("closed", "verdict"), [(False, "in review"), (True, "rejected upstream")])
def test_gc_keeps_unmerged_requests_even_when_their_tip_is_already_on_trunk(
    workspace_root: Path,
    github: FakeGitHub,
    closed: bool,
    verdict: str,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library_tip = publish_workspace(root, "library")["library"]
    api_tip = git(root / "api", "rev-parse", "origin/develop")
    github.open_pull_request("example/library", 11, "example:feature/feature-work", head=library_tip)
    github.close_pull_request(11, merged=True)
    api_url = github.open_pull_request("example/api", 12, "example:feature/feature-work", head=api_tip)
    if closed:
        github.close_pull_request(12, merged=False)

    [row] = json.loads(flow(workspace_root.parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"]

    assert row["verdict"] == verdict and not row["deleted"]
    assert row["members"][1]["state"] == verdict and row["members"][1]["pull_request"] == api_url
    assert (root / "library" / "tracked").read_text() == "library"


def watch_workspace(root: Path, monkeypatch: pytest.MonkeyPatch, clock: FakeClock):
    monkeypatch.chdir(root)
    return CliRunner().invoke(cli, ["agent", "watch"], obj=CliAdapters(clock=clock))


def test_workspace_watch_waits_for_every_new_head_and_uses_schema_three(
    workspace_root: Path,
    github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    heads = open_workspace_requests(root, github)
    github.check_run("example/api", heads["api"], 2, "test deployment")
    clock = FakeClock()
    clock.at(3, lambda: github.check_run("example/api", heads["api"], 2, "test deployment", conclusion="success"))
    result = watch_workspace(root, monkeypatch, clock)
    assert result.exit_code == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["schema_version"] == 3 and summary["timed_out"] is False
    assert summary["workspace"] == {"id": root.name, "branch": "feature/feature-work"}
    for row in summary["members"]:
        assert row["repository"] == f"example/{row['member']}"
        assert row["summary"]["schema_version"] == 2
        assert row["summary"]["head"] == heads[row["member"]]
        assert row["summary"]["status"] == "checks_finished"


def test_workspace_watch_reports_terminal_state_and_preserves_pending_member_for_later(
    workspace_root: Path,
    github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    heads = open_workspace_requests(root, github)
    github.check_run("example/api", heads["api"], 2, "test deployment")
    github.close_pull_request(11, merged=True)
    result = watch_workspace(root, monkeypatch, FakeClock())
    assert result.exit_code == 0, result.stderr
    first, second = json.loads(result.stdout)["members"]
    assert first["summary"]["status"] == "merged"
    assert second["summary"] is None
    github.check_run("example/api", heads["api"], 2, "test deployment", conclusion="success")
    result = watch_workspace(root, monkeypatch, FakeClock())
    assert result.exit_code == 0, result.stderr
    first, second = json.loads(result.stdout)["members"]
    assert first["summary"] is None
    assert second["summary"]["status"] == "checks_finished"


def test_required_watch_failure_saves_no_member_cursor(
    workspace_root: Path,
    github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    open_workspace_requests(root, github)
    github.close_pull_request(11, merged=True)
    github.fail("HTTP 401: Bad credentials", endpoint="repos/example/api")
    result = watch_workspace(root, monkeypatch, FakeClock())
    assert result.exit_code == 1
    summary = json.loads(result.stdout)
    assert summary["error"]["code"] == "watch_failed" and "api" in summary["error"]["message"]
    assert not list(Path(os.environ["AGENT_FLOW_STATE_HOME"]).rglob("watch/workspace.json"))


@pytest.mark.parametrize(
    ("closed", "marker"),
    [(True, "not a timestamp"), (True, True), (False, "2026-01-01T12:00:00Z")],
)
def test_invalid_merge_marker_fails_watch_and_prevents_collection(
    workspace_root: Path,
    github: FakeGitHub,
    closed: bool,
    marker: object,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    [tip] = publish_workspace(root, "library").values()
    github.push("example/library", "feature/feature-work", tip)
    github.open_pull_request("example/library", 11, "example:feature/feature-work", head=tip)
    if closed:
        github.close_pull_request(11, merged=False)
    github.set_pull_request_merge_marker(11, marker)

    watch = subprocess.run(["agent-flow", "agent", "watch"], cwd=root, capture_output=True, text=True, timeout=15)
    [row] = json.loads(flow(workspace_root.parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"]

    assert row["verdict"] == "unknown" and not row["deleted"]
    assert row["members"][0]["state"] == "unknown"
    assert (root / "library" / "tracked").read_text() == "library"
    assert watch.returncode == 1
    error = json.loads(watch.stdout)["error"]
    assert error["code"] == "watch_failed" and "example/library" in error["message"]
    assert "invalid pull request merge" in error["message"]
    assert not list(Path(os.environ["AGENT_FLOW_STATE_HOME"]).rglob("watch/workspace.json"))


def test_reference_only_workspace_reports_no_work(workspace_root: Path) -> None:
    flow(workspace_root.parent, "agent", "workspace", "create", "context", "--reference", "example/library")
    root = workspace_root / "context"
    for command in ("commit", "commit-and-publish"):
        assert "Nothing to commit" in flow(root, command).stdout
    result = flow(root, "agent", "watch", ok=False)
    assert "no changed member has work to watch" in result.stderr
    assert json.loads(result.stdout)["error"]["code"] == "watch_failed"


@pytest.mark.parametrize("polls", [1, 4, 5])
def test_workspace_watch_does_not_report_during_a_transient_member_failure(
    workspace_root: Path,
    github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    polls: int,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    open_workspace_requests(root, github)
    github.close_pull_request(11, merged=True)
    github.fail("HTTP 502: Bad gateway", endpoint="repos/example/api")
    clock = FakeClock()
    clock.at(polls, lambda: github.fail(""))
    result = watch_workspace(root, monkeypatch, clock)
    state = list(Path(os.environ["AGENT_FLOW_STATE_HOME"]).rglob("watch/workspace.json"))
    assert "api: transient GitHub failure (1/5)" in result.stderr
    if polls == 5:
        assert result.exit_code == 1
        assert clock.elapsed_minutes() == 4
        assert "five consecutive transient GitHub failures" in result.stderr
        assert not state
    else:
        assert result.exit_code == 0, result.stderr
        assert clock.elapsed_minutes() == polls
        assert json.loads(result.stdout)["members"][0]["summary"]["status"] == "merged"
        assert state


def test_workspace_watch_timeout_keeps_every_summary_null(
    workspace_root: Path,
    github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    heads = open_workspace_requests(root, github)
    github.check_run("example/api", heads["api"], 2, "test deployment")
    result = watch_workspace(root, monkeypatch, FakeClock(oversleep_minutes=360))
    assert result.exit_code == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["timed_out"] is True
    assert [member["summary"] for member in summary["members"]] == [None, None]
    assert not list(Path(os.environ["AGENT_FLOW_STATE_HOME"]).rglob("watch/workspace.json"))


def test_workspace_root_precedence_and_checkout_boundaries(
    workspace_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = workspace_root.parent
    settings = Path(os.environ["AGENT_FLOW_USER_CONFIG"])
    configured = parent / "configured-clones"
    settings.write_text(f'workspace_root = "{configured}"\n')
    args = ("agent", "workspace", "create")
    members = ("--reference", "example/library")
    flow(parent, *args, "from-environment", *members)
    assert (workspace_root / "from-environment").is_dir() and not configured.exists()
    monkeypatch.delenv("AGENT_FLOW_WORKSPACE_ROOT")
    flow(parent, *args, "from-settings", *members)
    assert (configured / "from-settings").is_dir()
    settings.unlink()
    assert "AGENT_FLOW_WORKSPACE_ROOT" in flow(parent, *args, "no-setting", *members, ok=False).stderr
    link = parent / "clone-link"
    link.symlink_to(parent / "seed-library")
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(link / "uncreated"))
    assert "outside a Git checkout" in flow(parent, *args, "inside-checkout", *members, ok=False).stderr
    assert not (link / "uncreated").exists()
    link.unlink()
    link.symlink_to(parent / "personal-work")
    assert "separate from the work home" in flow(parent, *args, "inside-work-home", *members, ok=False).stderr
    assert not (link / "uncreated").exists()


def test_work_home_workspace_ignores_only_clones_and_preserves_records(workspace_root, monkeypatch):
    home = Path(os.environ["AGENT_FLOW_HOME"])
    home.mkdir(exist_ok=True)
    git(home, "init", "-q")
    (home / "agent-flow.config").write_text("[project]\n")
    configured = home / "workspaces"
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(configured))
    result = create_workspace(workspace_root)
    store = configured / result["id"]
    clones = store / "clones"
    assert Path(result["path"]) == clones
    for cwd in (clones, clones / "library"):
        assert Path(json.loads(flow(cwd, "agent", "paths").stdout)["root"]) == clones
    brief = store / "briefs/example.md"
    brief.parent.mkdir(exist_ok=True)
    brief.write_text("# Keep me\n")
    assert git(home, "check-ignore", str(clones / "library"))
    visible = git(home, "ls-files", "--others", "--exclude-standard")
    for entry in (brief, store / "workspace.json", store / ".gitignore"):
        assert str(entry.relative_to(home)) in visible.splitlines()
    flow(home, "workspace", "delete", result["id"])
    assert not clones.exists()
    assert brief.is_file() and (store / "workspace.json").is_file()


def test_push_failure_keeps_one_local_commit_and_attempts_other_members(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    hook = workspace_root.parent / "library.git" / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    for member in ("library", "api"):
        (root / member / "tracked").write_text(member)
    library_origin = remote_branches(workspace_root.parent / "library.git")
    outcome = flow(root, "commit-and-publish", ok=False)
    assert "library: committed Update library" in outcome.stdout and "library: push of" in outcome.stdout
    assert "api: committed Update api" in outcome.stdout and "to origin/feature/feature-work (api)" in outcome.stdout
    surviving = git(root / "library", "rev-parse", "HEAD")
    assert git(root / "library", "show", f"{surviving}:tracked") == "library"
    assert remote_branches(workspace_root.parent / "library.git") == library_origin
    api_head = git(root / "api", "rev-parse", "HEAD")
    assert git(workspace_root.parent / "api.git", "rev-parse", "refs/heads/feature/feature-work") == api_head
    assert git(root / "api", "show", f"{api_head}:tracked") == "api"
    hook.unlink()
    flow(root, "commit-and-publish")
    assert git(root / "library", "rev-parse", "HEAD") == surviving
    assert git(workspace_root.parent / "library.git", "rev-parse", "refs/heads/feature/feature-work") == surviving
    assert git(workspace_root.parent / "api.git", "rev-parse", "refs/heads/feature/feature-work") == api_head


@pytest.mark.parametrize("kind", ["stash", "branch", "tag"])
def test_nested_local_history_prevents_delete_and_gc(workspace_root, github, kind):
    parent = workspace_root.parent
    pinned = nested_dependency(parent)
    root = Path(create_workspace(workspace_root)["path"])
    [tip] = publish_workspace(root, "library").values()
    github.open_pull_request("example/library", 11, "example:feature/feature-work", head=tip)
    github.close_pull_request(11, merged=True)
    preview = json.loads(flow(parent, "workspace", "gc", "--json").stdout)["workspaces"][0]
    assert preview["verdict"] == "collectable"
    leaf = root / "infra/dep/dep"
    if kind == "stash":
        (leaf / "tracked").write_text("local")
        git(leaf, "stash", "push")
        ref = "refs/stash"
    else:
        git(leaf, "commit", "--allow-empty", "-m", "unpublished")
        git(leaf, kind, "saved")
        ref = "saved"
        git(leaf, "switch", "--detach", pinned)
    saved = git(leaf, "rev-parse", ref)
    assert not git(root / "infra", "status", "--short")
    row = json.loads(flow(parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"][0]
    assert row["verdict"] == "unsafe" and not row["deleted"]
    report = flow(parent, "workspace", "delete", root.name, ok=False)
    assert "dep/dep" in report.stderr and kind in report.stderr
    assert git(leaf, "rev-parse", ref) == saved


def test_delete_refuses_unverifiable_nested_checkout(workspace_root):
    parent = workspace_root.parent
    nested_dependency(parent)
    flow(parent, "workspace", "create", "nested", "--repo", "example/library")
    root = workspace_root / "nested"
    git(root / "library/dep", "submodule", "deinit", "--", "dep")
    result = flow(parent, "workspace", "delete", "nested", ok=False)
    assert "dep/dep: cannot verify submodule checkout" in result.stderr
    assert root.is_dir()


def test_delete_finds_stash_and_commits_on_another_local_branch(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library, infra = root / "library", root / "infra"
    git(library, "switch", "-c", "extra-branch")
    git(library, "commit", "--allow-empty", "-m", "Unpushed work")
    git(library, "switch", "feature/feature-work")
    (infra / "tracked").write_text("stashed")
    git(infra, "stash", "push")
    report = flow(workspace_root.parent, "workspace", "delete", root.name, ok=False)
    assert "library: local branch extra-branch has commits absent from remote-tracking branches" in report.stderr
    assert "infra: stash" in report.stderr
    assert (root / "library").is_dir() and git(infra, "stash", "list")
    flow(workspace_root.parent, "workspace", "delete", root.name, "--force")
    assert not root.exists()


def test_delete_finds_commits_reachable_only_from_a_tag(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    library = root / "library"
    git(library, "commit", "--allow-empty", "-m", "Tagged work")
    git(library, "tag", "keep-me")
    git(library, "reset", "--hard", "HEAD~1")

    report = flow(workspace_root.parent, "workspace", "delete", root.name, ok=False)

    assert "library: a tag has commits absent from remote-tracking branches" in report.stderr
    assert git(library, "rev-parse", "keep-me")


def test_gc_rechecks_for_local_edits_after_reading_pull_requests(
    workspace_root: Path,
    github: FakeGitHub,
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    [tip] = publish_workspace(root, "library").values()
    github.open_pull_request("example/library", 11, "example:feature/feature-work", head=tip)
    github.close_pull_request(11, merged=True)
    change = root / "infra" / "new-work"
    github.write_during("repos/example/library/pulls", change, "preserve this")
    [row] = json.loads(flow(workspace_root.parent, "workspace", "gc", "--apply", "--json").stdout)["workspaces"]
    assert row["verdict"] == "unsafe" and not row["deleted"]
    assert row["members"][2]["findings"] == ["uncommitted or untracked changes"]
    assert change.read_text() == "preserve this"


def test_catalog_is_optional_for_single_repo_and_discover_lists_neighbours(repo: Path, operator: Path) -> None:
    flow(repo, "init", "--no-agent")
    flow(repo, "agent", "status")
    flow(repo, "agent", "clarify", "--ad-hoc", "Test the repository")
    assert "catalog" not in json.loads(flow(repo, "agent", "discover").stdout)
    missing = flow(repo, "agent", "workspace", "create", "work", "--repo", "example/library", ok=False)
    assert str(operator) in missing.stderr
    write_catalog(operator, '[repos."example/library"]\ndepends_on = ["example/second"]\n[repos."example/second"]\n')
    discovery = json.loads(flow(repo, "agent", "discover").stdout)
    assert discovery["repository"] == {"key": "example/library", "trunk": "main", "neighbours": ["example/second"]}
    assert discovery["catalog"] == {"path": str(operator), "repositories": ["example/library", "example/second"]}


def test_tag_named_like_trunk_cannot_bypass_guard(repo: Path, operator: Path) -> None:
    write_catalog(operator)
    git(repo, "tag", "main")
    (repo / "tracked").write_text("edit")
    assert "branch 'main' is protected" in flow(repo, "commit", ok=False).stderr
    assert git(repo, "diff", "--cached") == ""


def test_create_refuses_invalid_members_before_creating_directories(workspace_root: Path) -> None:
    parent = workspace_root.parent
    catalog = parent / "repos.toml"
    with catalog.open("a") as stream:
        stream.write('\n[orgs.another]\ntrunk = "main"\n[repos."another/library"]\n')
    args = ("agent", "workspace", "create", "work")
    for members, reason in (
        ((), "specify at least one member"),
        (("--repo", "example/absent"), "not in the repository catalog"),
        (("--repo", "example/library", "--reference", "example/library"), "duplicate member directory"),
        (("--repo", "example/library", "--reference", "another/library"), "duplicate member directory"),
        (("--repo", "example/library", "--branch", "release/topic"), "protected pattern"),
    ):
        assert reason in flow(parent, *args, *members, ok=False).stderr
        assert not workspace_root.exists()
        assert not (parent / "personal-work").exists()


def test_workspace_create_refuses_invalid_ids_and_existing_workspace_paths(workspace_root: Path, monkeypatch) -> None:
    parent = workspace_root.parent
    create = ("agent", "workspace", "create", "--reference", "example/library", "--")
    for name in ("", "-leading", ".hidden", "../outside", "space here", "sub/dir", "a" * 65):
        assert "invalid workspace ID" in flow(parent, *create, name, ok=False).stderr
        assert not workspace_root.exists()
        assert not (parent / "personal-work").exists()
    existing = workspace_root / "some-directory"
    existing.mkdir(parents=True)
    marker = existing / "keep"
    marker.write_text("preexisting")
    assert "directory or binding already exists" in flow(parent, *create, existing.name, ok=False).stderr
    assert set(existing.iterdir()) == {marker}
    assert marker.read_text() == "preexisting"
    with monkeypatch.context() as nested:
        stores = parent / "personal-work/workspaces"
        nested.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(stores))
        store = stores / existing.name
        store.mkdir(parents=True)
        ignore = store / ".gitignore"
        ignore.write_bytes(b"personal files\r\n")
        flow(parent, *create, store.name, ok=False)
        assert set(store.iterdir()) == {ignore}
        assert ignore.read_bytes() == b"personal files\r\n"

    name = "Good.ID_9-" + "a" * 54
    assert len(name) == 64
    flow(parent, *create, name)
    flow(parent, "workspace", "delete", name)
    record = parent / "personal-work" / "workspaces" / name / "workspace.json"
    before = record.read_bytes()
    assert "workspace record already exists" in flow(parent, *create, name, ok=False).stderr
    assert record.read_bytes() == before and not (workspace_root / name).exists()


def test_add_refuses_existing_remote_branch_before_promoting_reference(workspace_root: Path) -> None:
    parent = workspace_root.parent
    flow(parent, "workspace", "create", "work", "--reference", "example/library")
    root = workspace_root / "work"
    library = root / "library"
    (library / "tracked").write_text("reference edit")
    git(parent / "api.git", "branch", "feature/work", "develop")
    record = parent / "personal-work/workspaces/work/workspace.json"
    before = record.read_bytes()
    failed = flow(
        parent, "agent", "workspace", "add", "work", "--repo", "example/library", "--repo", "example/api", ok=False
    )
    assert "already exists on the remote" in failed.stderr
    assert record.read_bytes() == before and not (root / "api").exists()
    assert git(library, "branch", "--show-current") == "main"
    assert (library / "tracked").read_text() == "reference edit"


def filter_contract(*, bearer: bool = True, missing_owner: bool = False) -> str:
    scheme = "bearer" if bearer else "basic"
    operations = {}
    for path in ("/filters", "/favorites"):
        operations[path] = {
            "get": {
                "parameters": [{"in": "query", "name": "domain", "schema": {"type": "string"}}],
                "responses": {
                    "200": {
                        "description": "Private filter",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Filter"}}},
                    }
                },
            }
        }
    properties = {"visibility": {"$ref": "#/components/schemas/FilterVisibility"}}
    if missing_owner:
        properties["owner"] = {"$ref": "#/components/schemas/User"}
    return json.dumps(
        {
            "openapi": "3.1.0",
            "info": {"title": "Private filters", "version": "1"},
            "security": [{"session": []}],
            "paths": operations,
            "components": {
                "securitySchemes": {"session": {"type": "http", "scheme": scheme}},
                "schemas": {
                    "Filter": {"type": "object", "properties": properties},
                    "FilterVisibility": {
                        "type": "object",
                        "properties": {"parent": {"$ref": "#/components/schemas/Filter"}},
                    },
                },
            },
        }
    )


def tracked_contracts(member: Path) -> None:
    git(member, "add", ".")
    git(member, "commit", "-m", "Existing consumer contracts")
    git(member, "update-ref", "refs/remotes/origin/main", "HEAD")


@pytest.mark.parametrize(
    "member,path", [("library", "AGENTS.md"), ("library", "src/AGENTS.md"), ("infra", "AGENTS.md")]
)
def test_workspace_requires_member_instruction_evidence(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, member: str, path: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    directory = root / member
    if path.startswith("src/"):
        (directory / "src").mkdir()
        (directory / "agent-flow.config").write_text('[components.lib]\npath="src"\nflavor="python-lib"\n')
        (directory / "src" / "contract.py").write_text("VERSION = 1\n")
    (directory / path).write_text("Verify compatibility with the sibling contract.\n")
    tracked_contracts(directory)
    if path.startswith("src/"):
        (directory / "src" / "contract.py").write_text("VERSION = 2\n")
    provider = StructuredReviewProvider(workspace_root.parent / "instruction-coverage")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    review = ("agent", "review", "implementation", "--target", str(target))
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
    )
    key = f"instruction:{member}/{path}"
    result = flow(root, *review)
    assert result.stdout.strip().endswith("blocked") and f"Missing evidence for {key}" in result.stdout
    flow(root, *mark, "test-review-session", ok=False)
    lens, base = ("coordinator", COORDINATED) if member == "infra" else (f"member-{member}", WORKSPACE_READY)
    row = {
        "obligation": key,
        "status": "verified",
        "citations": [{"path": f"{member}/{path}", "line": 1}],
        "evidence": f"{path} sibling compatibility checked against API",
    }
    provider.complete_lens(lens, dict(base, coverage=[*base["coverage"], row]))
    approved = flow(root, *review).stdout
    assert approved.strip().endswith("ready")
    reviewer = approved.split("Review agent ID: ")[-1].splitlines()[0]
    flow(root, *mark, reviewer)


@pytest.mark.parametrize(
    "citations",
    [
        [],
        [{"path": "checked", "line": 1}],
        [{"path": "library/tracked", "line": 0}],
        [{"path": "library/tracked", "line": 1}, {"path": " ", "line": 2}],
    ],
)
def test_verified_coverage_requires_citations(citations: list[dict]) -> None:
    from agent_flow.workspace_coverage import Requirements

    required = Requirements(["contracts"])
    report = inspection("contracts")
    assert not required.gaps(report)
    report["coverage"][0]["citations"] = citations
    assert required.gaps(report)


def test_workspace_placeholder_coverage_cannot_authorize_signoff(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "placeholder-coverage")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    report = dict(COORDINATED, **inspection("integration", "acceptance", "workbook and artifacts", "reference:infra"))
    report["coverage"][-1]["evidence"] = "checked"
    provider.complete_lens("coordinator", report)
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert result.stdout.strip().endswith("blocked")
    assert "Invalid or incomplete evidence for reference:infra" in result.stdout
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-coordinator-session-1",
        ok=False,
    )


def identity_workspace(workspace_root: Path) -> tuple[Path, Path]:
    root = Path(create_workspace(workspace_root)["path"])
    for name, assumption in (
        ("web", "Show the viewed profile in the future header."),
        ("mobile", "Keep the caller session on future exit."),
    ):
        create_origin(workspace_root.parent, name, "main")
        with (workspace_root.parent / "repos.toml").open("a") as stream:
            stream.write(f'\n[repos."example/{name}"]\n')
        flow(root, "agent", "workspace", "add", root.name, "--reference", f"example/{name}")
        ui = root / name
        (ui / "agent-flow.config").write_text('[documentation]\n"future.md"={role="reference",label="behavior"}')
        (ui / "future.md").write_text(assumption)
        tracked_contracts(ui)
    target = draft_workspace_brief(root)
    target.write_text(
        target.read_text()
        + "\nCheck infra current_user_id for private filters with caller 11 and viewed 22. Verify web/future.md and mobile/future.md assumptions."
    )
    infra = root / "infra"
    (infra / "filters.py").write_text(
        "from library import current_user_id\n\ndef owner(session):\n    return {11: 101, 22: 202}[current_user_id(session)]\n"
    )
    (infra / "test_filters.py").write_text(
        "from filters import owner\n\ndef test_viewed_owner():\n    assert owner({'caller': 11, 'viewed': 22}) == 202\n"
    )
    (infra / "history.md").write_text("Retired daily metrics plan")
    library = root / "library"
    for member in (library, infra):
        (member / "contract.yaml").write_text(filter_contract(bearer=member == infra))
        (member / "agent-flow.config").write_text(
            '[documentation]\n"contract.yaml"={role="reference",label="behavior",format="openapi"}'
        )
        tracked_contracts(member)
    (library / "contract.yaml").write_text(filter_contract())
    (library / "library.py").write_text("def current_user_id(session):\n    return session['caller']\n")
    (root / "api" / "session.py").write_text("def identity():\n    return {'caller': 11, 'viewed': 22}\n")
    return root, target


def check_sibling_ownership(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-c", "from test_filters import test_viewed_owner; test_viewed_owner()"],
        cwd=root / "infra",
        env={**os.environ, "PYTHONPATH": str(root / "library")},
        capture_output=True,
        text=True,
    )


def test_scoped_workspace_assignments(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, target = identity_workspace(workspace_root)
    incompatible = check_sibling_ownership(root)
    assert incompatible.returncode and "AssertionError" in incompatible.stderr
    monkeypatch.setenv("AGENT_FLOW_CODEX_IMPLEMENTATION_REVIEW", "test-review-model:high")
    provider = StructuredReviewProvider(workspace_root.parent / "scoped")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    library_spec = "library/contract.yaml (repository)"
    reference_spec = "infra/contract.yaml (repository)"
    provider.complete_documentation(
        evidence=inspection("documentation:library", "documentation:api", specs=(library_spec,))
    )
    provider.complete_lens(
        "member-library",
        dict(WORKSPACE_READY, **inspection("implementation", "tests", "contracts", specs=(library_spec,))),
    )
    coordinated = dict(
        COORDINATED,
        **inspection(
            "integration",
            "acceptance",
            "workbook and artifacts",
            "reference:infra",
            "reference:web",
            "reference:mobile",
            "web/future.md (repository)",
            "mobile/future.md (repository)",
            specs=(reference_spec,),
        ),
    )
    for row in coordinated["coverage"]:
        if row["obligation"].startswith("web/"):
            row["evidence"] = "web/future.md requires viewed profile 22 in the header"
        elif row["obligation"].startswith("mobile/"):
            row["evidence"] = "mobile/future.md retains caller 11 on exit"
        elif row["obligation"] == "reference:infra":
            row["evidence"] = "infra/filters.py maps viewed auth ID 22 to local owner 202 per infra/test_filters.py"
    provider.complete_lens(
        "member-api",
        dict(
            WORKSPACE_READY,
            report="API checked session.py caller 11, viewed 22. Check sibling infra/filters.py and infra/test_filters.py.",
        ),
    )
    provider.complete_lens(
        "coordinator",
        dict(
            coordinated,
            readiness="needs work",
            report="infra uses caller ID 11 for private filters, mapping to 101 instead of 202 in infra/test_filters.py",
        ),
    )
    provider.await_lenses("member-library", "member-api")
    log = workspace_root.parent / "review.log"
    result = flow(root, "agent", "review", "implementation", "--target", str(target), "-o", str(log))
    assert result.stdout.strip().endswith("needs work")
    assert result.stdout.count("Review agent ID:") == 1
    assert "infra uses caller ID" in result.stdout
    assert len(provider.calls.read_text().splitlines()) == 4
    assert provider.peak_concurrency() == 2
    assert not git(root / "infra", "status", "--porcelain")
    local = (provider.directory / "prompt-member-library").read_text()
    assert "contract.yaml" in local
    assert "openapi-tools-cli" in local and "--no-resolve-refs" in local
    assert "openapi-tools-cli" not in (provider.directory / "prompt-member-api").read_text()
    coord = (provider.directory / "prompt-coordinator").read_text()
    assert "API checked" in coord and "Source checked" in coord
    for fact in (
        "infra/filters.py",
        "infra/test_filters.py",
        "caller 11",
        "viewed 22",
        "web/future.md",
        "mobile/future.md",
    ):
        assert fact in coord
    assessments = json.loads(coord.split("Independent assessments: ", 1)[1].splitlines()[0])
    for assignment in ("member library", "Documentation"):
        (spec,) = assessments[assignment]["openapi"]
        assert spec["obligation"] == library_spec
        assert "GET /favorites" in spec["operations"]["finding"] and "GET /filters" in spec["operations"]["finding"]
        assert "Inherited bearer token" in spec["security"]["finding"]
        assert "Filter.visibility" in spec["components"]["finding"]
        assert (
            spec["references"]["finding"] == "#/components/schemas/Filter -> FilterVisibility.parent -> Filter (cycle)"
        )
        assert spec["method"] == "fallback" and "CLI unavailable" in spec["fallback_reason"]
    assert "history.md" not in coord
    assert (
        "local owner 202" in log.read_text()
        and "caller 11 on exit" in log.read_text()
        and "viewed profile 22" in log.read_text()
    )
    assert "test-review-model" in (provider.directory / "args-member-api").read_text()
    assert "test-review-model" in (provider.directory / "args-coordinator").read_text()
    assert "gpt-6-luna" in (provider.directory / "documentation-args").read_text()
    for name in ("infra", "web", "mobile"):
        assert f"### {name} (reference)" in coord
    for name in ("member library", "member api", "Coordinator", "Documentation"):
        assert f"## {name}" in log.read_text()
    (root / "library" / "library.py").write_text("def current_user_id(session):\n    return session['viewed']\n")
    check_sibling_ownership(root).check_returncode()
    provider.complete_lens("coordinator", coordinated)
    ready = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert ready.stdout.strip().endswith("ready")
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
    )
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"
    flow(root, *mark, "test-review-session", ok=False)
    flow(root, *mark, "test-coordinator-session-2")
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"


def fail_api_assignment(provider: StructuredReviewProvider, failure: str) -> None:
    assessment = dict(WORKSPACE_READY, report="API evidence")
    if failure == "malformed":
        assessment.pop("inspection")
    elif failure == "incomplete":
        assessment["inspection"] = "incomplete"
    elif failure in ("needs work", "blocked"):
        assessment["readiness"] = failure
    provider.complete_lens(
        "member-api", assessment, returncode={"exit": 1, "timeout": 124, "interrupted": 130}.get(failure)
    )
    if failure == "missing-id":
        for events in provider.directory.glob("events-member-api-*.jsonl"):
            events.write_text(
                "".join(line for line in events.read_text().splitlines(True) if "thread.started" not in line)
            )


@pytest.mark.parametrize(
    "failure",
    ["blocked", "needs work", "malformed", "incomplete", "exit", "timeout", "launch", "interrupted", "missing-id"],
)
def test_workspace_failed_rerun_invalidates_approval(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    if failure in ("blocked", "exit", "incomplete"):
        (root / "api" / "new.md").write_text("# Changed")
    provider = StructuredReviewProvider(workspace_root.parent / "rerun")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider, "documentation:api", "api/new.md (repository)")
    review = ("agent", "review", "implementation", "--target", str(target))
    if failure == "exit":
        previous = target.read_bytes()
        protected = flow(root, *review, "-o", str(target), ok=False)
        assert "protected review input" in protected.stderr and target.read_bytes() == previous
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )
    flow(root, *review)
    flow(root, *mark)
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"
    if (root / "api" / "new.md").exists():
        assert "new.md" in (provider.directory / "prompt-member-api").read_text()
    receipt = Path(json.loads(flow(root, "agent", "paths").stdout)["gates"]).parent / "documentation-pass.json"
    assert json.loads(receipt.read_text())["coordinated"]
    fail_api_assignment(provider, failure)
    with monkeypatch.context() as env:
        if failure == "launch":
            (provider.directory / "codex").unlink()
            env.setenv(
                "PATH", str(provider.directory) + ":/usr/bin:/bin:" + str(Path(shutil.which("agent-flow") or "").parent)
            )
        log = workspace_root.parent / "rerun.log"
        result = flow(root, *review, "-o", str(log), ok=failure in ("needs work", "blocked", "incomplete"))
    assert json.loads(receipt.read_text()) == {"required": True}
    assert set((provider.directory / "providers").read_text().splitlines()) == {"codex"}
    if failure == "launch":
        transcript = log.read_text()
        assert "member api" in transcript and "member library" in transcript and "Coordinator" in transcript
        assert "command not found" in transcript and "documents" in transcript
    elif result.returncode:
        assert "member api" in result.stderr and "## member library" in log.read_text()
        assert "Source checked" in log.read_text()
    if not result.returncode:
        assert result.stdout.strip().endswith("blocked" if failure == "incomplete" else failure)
        assert "API evidence" in result.stdout
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"
    flow(root, *mark, ok=False)
    if failure == "needs work":
        provider.complete_lens("member-api", WORKSPACE_READY)
        flow(root, *review)
        flow(root, *mark)
        assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"


def test_workspace_transcript_open_failure_prevents_launch(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "open-error")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    flow(root, "agent", "review", "implementation", "--target", str(target), "-o", str(provider.directory), ok=False)
    assert not provider.calls.exists()
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"


@pytest.mark.parametrize("exit_status", [0, 7])
def test_workspace_partial_transcript_drains_members(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, exit_status: int
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "write-error")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    provider.await_lenses("member-library", "member-api")
    (provider.directory / "exit-status-member-api").write_text(str(exit_status))
    log = workspace_root.parent / "partial.log"

    class PartialLog(io.BytesIO):
        def write(self, data):
            if b"thread.started" in data:
                super().write(data[: data.index(b"thread.started") + 14])
                raise OSError("test disk full")
            return super().write(data)

        def close(self):
            log.write_bytes(self.getvalue())
            super().close()

    monkeypatch.chdir(root)
    result = CliRunner().invoke(
        cli,
        ["agent", "review", "implementation", "--target", str(target), "-o", str(log)],
        obj=CliAdapters(workspace_log_opener=lambda path: PartialLog()),
    )
    assert result.exit_code == 1
    assert ("status 7" if exit_status else "test disk full") in result.stderr
    assert "## member" in log.read_text() and log.read_text().endswith("thread.started")
    for lens in ("member-api", "member-library"):
        assert (provider.directory / f"finished-{lens}").exists()
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )


def test_workspace_coordinator_target_drift(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "drift")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    provider.change_during_lens("coordinator", target, "Replaced objective")
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert "Stale snapshot" in result.stderr
    assert not (provider.directory / "documentation-prompt").exists()
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"


def test_unchanged_reference_contract_and_legacy_standard_have_assigned_coverage(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    target.write_text("Check the infra API contract for caller identity against the library.")
    infra = root / "infra"
    library = root / "library"
    (infra / "identity.yaml").write_text("openapi: 3.1.0\npaths: {}")
    (infra / "telemetry.yaml").write_text("openapi: 3.1.0\npaths: {/metrics: {}}")
    (infra / "agent-flow.config").write_text(
        '[documentation]\n"*.yaml"={role="reference",label="behavior",format="openapi"}'
    )
    (library / "rules.md").write_text("# General rules")
    (library / "agent-flow.config").write_text('[canonical_docs.canonical]\npaths=["rules.md"]')
    for member in (library, infra):
        git(member, "add", ".")
        git(member, "commit", "-m", "Existing guidance")
        git(member, "update-ref", "refs/remotes/origin/main", "HEAD")
        assert not git(member, "status", "--porcelain")
    provider = StructuredReviewProvider(workspace_root.parent / "unchanged")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    provider.complete_lens(
        "member-library",
        dict(WORKSPACE_READY, **inspection("implementation", "tests", "contracts", "library/rules.md (repository)")),
    )
    provider.complete_lens("coordinator", dict(COORDINATED, report="Missing identity response schema"))
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert result.stdout.strip().endswith("blocked")
    assert not (provider.directory / "documentation-prompt").exists()
    assert (provider.directory / "prompt-member-api").exists()
    coordinator = (provider.directory / "prompt-coordinator").read_text()
    local = (provider.directory / "prompt-member-library").read_text()
    assert "rules.md" in local and any(row.get("coverage") == "full" for row in objects(local))
    assert "identity.yaml" in coordinator and "openapi-tools-cli" in coordinator
    assert "Missing OpenAPI inspection" in result.stdout
    assert "Missing evidence for infra/identity.yaml" in result.stdout
    assert "telemetry.yaml" not in coordinator and "telemetry.yaml" not in result.stdout

    assert "openapi-tools-cli" not in local


def test_workspace_preview_distinguishes_candidates_from_assignments(workspace_root: Path) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    preview = flow(root, "agent", "prompt", "review").stdout
    assert "Workspace assignment:" not in preview
    assert "### api (changed)" in preview


def test_workspace_owner_gets_assignment_rules_and_each_member_once(workspace_root):
    root = Path(create_workspace(workspace_root)["path"])
    register_member(root, "api")
    config = load_config(root)
    assignment = "partials/workspace-assignments.md.j2"
    member = "partials/workspace-member.md.j2"
    selection = "partials/workspace-conversation.md.j2"
    probe = PromptProbe(assignment, member, selection)
    for mode in ("implement", "clarify", "review-brief", "review", "alignment-review", "review-docs"):
        strict = render_prompt(config, mode, render=PromptProbe())
        assert strict == render_prompt(config, mode)
        for name in ("library", "api", "infra"):
            assert f"`{root / name}`" in strict
        expected = [member] * 3
        if mode == "implement":
            expected.append(assignment)
        prompt = render_prompt(config, mode, render=probe)
        if mode == "alignment-review":
            # The coordinator and its embedded documentation child each receive the inventory.
            before, child = prompt.split("<documentation_review_contract>")
            child, after = child.split("</documentation_review_contract>")
            probe.assert_blocks(child, *expected)
            prompt = before + after
        probe.assert_blocks(prompt, *expected)


def test_explicit_target_and_consolidated_conflict_override_active_work(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    brief = public_api_workspace_brief(root)
    mark_ready(root, "brief-review", brief)
    flow(root, "agent", "implement", "0001")
    active = Path(json.loads(flow(root, "agent", "current").stdout)["brief_path"])
    target = active.with_name("objective.md")
    target.write_text("Check compatibility for a separate ad hoc request.")
    provider = StructuredReviewProvider(workspace_root.parent / "conflict")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    conflict = "Existing contract blocks private filter isolation"
    workspace_provider(provider, report=conflict, readiness="needs work")
    provider.complete_lens(
        "coordinator",
        dict(COORDINATED, report=conflict + "\nAdvisory: unrelated historical plan", readiness="needs work"),
    )
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    for role in ("member-api", "member-library", "coordinator"):
        prompt = (provider.directory / f"prompt-{role}").read_text()
        assert str(target) in prompt and str(active) not in prompt
    coordinator = (provider.directory / "prompt-coordinator").read_text()
    assert coordinator.count(conflict) == 2
    assert result.stdout.count(conflict) == 1 and "Advisory" in result.stdout
    assert result.stdout.strip().endswith("needs work")


@pytest.mark.parametrize("drift", ["reference", "target", "configuration"])
def test_workspace_ready_receipt_rejects_later_drift(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, drift: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    config = root / "library" / "agent-flow.config"
    config.write_text("")
    provider = StructuredReviewProvider(workspace_root.parent / "after-ready")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    if drift == "configuration":
        (root / "api" / "new.md").write_text("# Changed")
    workspace_provider(provider, "documentation:api", "api/new.md (repository)")
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert (provider.directory / "documentation-prompt").exists() == (drift == "configuration")
    assert result.stdout.strip().endswith("ready")
    changed = {"reference": root / "infra" / "tracked", "target": target, "configuration": config}[drift]
    changed.write_text(changed.read_text() + "\n# Changed after approval")
    failed = flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )
    assert "stale combined verdict" in failed.stderr
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"


def test_inferred_workspace_review_requires_a_recordable_target_for_signoff(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    provider = StructuredReviewProvider(workspace_root.parent / "inferred")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    result = flow(root, "agent", "review", "implementation")
    assert "Workspace assignment: coordinator" in (provider.directory / "prompt-coordinator").read_text()
    assert result.stdout.strip().endswith("blocked") and "--target" in result.stdout
    target = draft_workspace_brief(root)
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )


def test_review_reloads_member_scope_after_lock(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_flow.storage import local_lock

    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    member = root / "library"
    (member / "spec.yaml").write_text("openapi: 3.1.0")
    config = member / "agent-flow.config"
    config.write_text('[documentation]\n"spec.yaml"={role="reference"}')
    provider = StructuredReviewProvider(workspace_root.parent / "reloaded")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    monkeypatch.chdir(root)
    workspace_provider(provider)

    def change_before_lock(path):
        config.write_text('[documentation]\n"spec.yaml"={role="reference",format="openapi"}')
        return local_lock(path)

    result = CliRunner().invoke(
        cli,
        ["agent", "review", "implementation", "--target", str(target)],
        obj=CliAdapters(acquire_lock=change_before_lock),
    )
    assert result.exit_code == 0, result.output
    assert "openapi-tools-cli" in (provider.directory / "prompt-member-library").read_text()


def test_workspace_refuses_complete_without_coverage(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "empty-coverage")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    provider.complete({"inspection": "complete", "readiness": "ready", "report": "Source checked"})
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert "member library" in result.stderr and "missing" in result.stderr


def test_unlabeled_standard_read_in_full_without_granting_authority(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    (root / "api" / "rules.md").write_text("Standards")
    (root / "api" / "agent-flow.config").write_text('[documentation]\n"rules.md"={role="standard"}')
    provider = StructuredReviewProvider(workspace_root.parent / "standard")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    flow(root, "agent", "review", "implementation", "--target", str(target))
    local = (provider.directory / "prompt-member-api").read_text()
    assert any(row.get("coverage") == "full" and row.get("label", "") is None for row in objects(local))


@pytest.mark.parametrize(
    "gap",
    [
        "absent reference",
        "placeholders",
        "duplicate",
        "security",
        "components",
        "operations",
        "references",
        "reference-gap",
        "limitations",
        "fallback",
        "unresolved",
    ],
)
def test_claimed_complete_inspection_requires_specific_evidence(gap: str) -> None:
    from agent_flow.workspace_coverage import Requirements

    spec = "infra/identity.yaml (repository)"
    required = Requirements(["reference:infra", spec], [spec])
    evidence = inspection("reference:infra", specs=(spec,))
    assert not required.gaps(evidence)
    if gap == "absent reference":
        evidence["coverage"].pop(0)
    elif gap == "placeholders":
        for field in ("operations", "security", "components", "references"):
            evidence["openapi"][0][field] = "checked"
    elif gap == "duplicate":
        evidence["coverage"].append(evidence["coverage"][0])
    elif gap == "reference-gap":
        evidence["openapi"][0]["unresolved_required_references"] = ["#/components/schemas/User"]
    elif gap == "limitations":
        evidence["openapi"][0]["limitations"] = "Cannot inspect inherited security"
    elif gap == "unresolved":
        evidence["coverage"][1]["status"] = "gap"
    elif gap == "fallback":
        evidence["openapi"][0]["fallback_reason"] = " "
    else:
        evidence["openapi"][0][gap]["finding"] = " "
    assert required.gaps(evidence)


@pytest.mark.parametrize(
    "invalid",
    [
        {"finding": "checked"},
        {"pointers": []},
        {"pointers": ["checked"]},
        {"not_applicable_reason": "No security defined"},
    ],
)
def test_spec_category_requires_specific_evidence(invalid: dict) -> None:
    from agent_flow.workspace_coverage import Requirements

    spec = "api/spec.yaml (repository)"
    required = Requirements([spec], [spec])
    evidence = inspection(specs=(spec,))
    evidence["openapi"][0]["security"].update(invalid)
    assert required.gaps(evidence)


def test_non_applicable_spec_category_requires_an_explanation() -> None:
    from agent_flow.workspace_coverage import Requirements

    spec = "api/spec.yaml (repository)"
    required = Requirements([spec], [spec])
    evidence = inspection(specs=(spec,))
    security = evidence["openapi"][0]["security"]
    security.update(
        finding="", pointers=["#/paths/~1filters/get"], not_applicable_reason="Operation declares no authentication"
    )
    assert not required.gaps(evidence)
    security["not_applicable_reason"] = "checked"
    assert required.gaps(evidence)


@pytest.mark.parametrize("placeholder", [False, True])
def test_incomplete_openapi_evidence_vetoes_an_otherwise_complete_review(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, placeholder: bool
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    (root / "api" / "spec.yaml").write_text(filter_contract(missing_owner=not placeholder))
    (root / "api" / "agent-flow.config").write_text(
        '[documentation]\n"spec.yaml"={role="reference",label="behavior",format="openapi"}'
    )
    provider = StructuredReviewProvider(workspace_root.parent / "unresolved")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    specs = ("api/spec.yaml (repository)",)
    provider.complete_documentation(evidence=inspection("documentation:api", specs=specs))
    local = dict(WORKSPACE_READY, **inspection("implementation", "tests", "contracts", specs=specs))
    if placeholder:
        for field in ("operations", "security", "components", "references"):
            local["openapi"][0][field] = "checked"
    else:
        local["openapi"][0].update(
            method="cli",
            fallback_reason="",
            unresolved_required_references=["#/components/schemas/User"],
            limitations="Unresolved required $ref #/components/schemas/User",
        )
    provider.complete_lens("member-api", local)
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=not placeholder)
    if placeholder:
        assert "member api" in result.stderr and "openapi" in result.stderr
    else:
        assert result.stdout.strip().endswith("blocked") and "OpenAPI inspection" in result.stdout
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )


def test_repository_behavior_label_alone_does_not_assign_unrelated_features(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    target.write_text("Check identity behavior in api, including identity.md")
    api = root / "api"
    (api / "agent-flow.config").write_text('[documentation]\n"*.md"={role="reference",label="behavior"}')
    (api / "identity.md").write_text("Identity uses the authenticated subject.")
    (api / "telemetry.md").write_text("Metrics export schedule.")
    git(api, "add", ".")
    git(api, "commit", "-m", "Existing references")
    git(api, "update-ref", "refs/remotes/origin/develop", "HEAD")
    (api / "identity.py").write_text("def identity(): return 42")
    provider = StructuredReviewProvider(workspace_root.parent / "relevance")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider, "documentation:api", "api/identity.md (repository)")
    provider.complete_lens(
        "member-api",
        dict(WORKSPACE_READY, **inspection("implementation", "tests", "contracts", "api/identity.md (repository)")),
    )
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    for role in ("prompt-member-api", "documentation-prompt"):
        prompt = (provider.directory / role).read_text()
        assert "identity.md" in prompt and "telemetry.md" not in prompt
    assert result.stdout.strip().endswith("ready")


@pytest.mark.parametrize("dependency", ["objective", "consumer"])
def test_reference_impact_needs_contract_evidence_or_a_reason_it_does_not_apply(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, dependency: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    target.write_text("Verify infra relies on current_user_id() for filter ownership.")
    infra = root / "infra"
    (infra / "agent-flow.config").write_text('[canonical_docs.contracts]\npaths=["identity.md","telemetry.md"]')
    (infra / "identity.md").write_text("Private filter ownership uses current_user_id()")
    (infra / "telemetry.md").write_text("Daily metric aggregation")
    if dependency == "consumer":
        target.write_text("Check sibling compatibility after library changes.")
        (infra / "filters.py").write_text("from library import current_user_id\nowner = current_user_id()\n")
    git(infra, "add", ".")
    git(infra, "commit", "-m", "Existing consumer contracts")
    git(infra, "update-ref", "refs/remotes/origin/main", "HEAD")
    provider = StructuredReviewProvider(workspace_root.parent / "reference")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    review = ("agent", "review", "implementation", "--target", str(target))
    result = flow(root, *review)
    prompt = (provider.directory / "prompt-coordinator").read_text()
    assert "identity.md" in prompt and "telemetry.md" in prompt
    assert "Missing evidence for infra/telemetry.md" in result.stdout
    assert "Missing evidence for infra/identity.md" in result.stdout and result.stdout.strip().endswith("blocked")
    evidence = inspection(
        "integration",
        "acceptance",
        "workbook and artifacts",
        "reference:infra",
        "infra/telemetry.md (repository)",
        "infra/identity.md (repository)",
    )
    evidence["coverage"][-2]["evidence"] = "infra/telemetry.md only covers aggregation, independent of owner selection."
    evidence["coverage"][-1]["evidence"] = "infra/identity.md confirms current_user_id() is the filter owner."
    provider.complete_lens("coordinator", dict(COORDINATED, **evidence))
    assert flow(root, *review).stdout.strip().endswith("ready")


def test_workspace_missing_base_blocks_even_complete_documentation(
    workspace_root: Path, operator: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    library = root / "library"
    (library / "guide.md").write_text("New behavior")
    git(library, "add", "guide.md")
    git(library, "commit", "-m", "Document behavior")
    write_catalog(
        operator,
        '[repos."example/library"]\ntrunk="unavailable"\n[repos."example/api"]\ntrunk="develop"\n[repos."example/infra"]\n',
    )
    provider = StructuredReviewProvider(workspace_root.parent / "missing-base")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider, "documentation:library", "library/guide.md (repository)")
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert "origin/unavailable" in (provider.directory / "documentation-prompt").read_text()
    assert "origin/unavailable" in result.stdout and result.stdout.strip().endswith("blocked")
    assert "Missing evidence" not in result.stdout
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"


def test_workspace_requires_standing_canonical_guide(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    library = root / "library"
    (library / "agent-flow.config").write_text('[documentation]\n"procedures.md"={role="guide",label="canonical"}')
    (library / "procedures.md").write_text("Preserve compatibility throughout.")
    tracked_contracts(library)
    (library / "auth.py").write_text("active = True")
    provider = StructuredReviewProvider(workspace_root.parent / "canonical")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    local = (provider.directory / "prompt-member-library").read_text()
    assert "procedures.md" in local and any(row.get("coverage") == "full" for row in objects(local))
    assert "Missing evidence for library/procedures.md" in result.stdout and result.stdout.strip().endswith("blocked")


def test_required_context_spec_gets_inspection_instructions(
    workspace_root: Path, operator: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_catalog(
        operator, '[repos."example/library"]\n[repos."example/api"]\ntrunk="develop"\n[repos."example/infra"]\n'
    )
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    target.write_text("Check sibling compatibility.")
    infra = root / "infra"
    (infra / "agent-flow.config").write_text('[documentation]\n"policy.yaml"={role="standard",format="openapi"}')
    (infra / "policy.yaml").write_text(filter_contract())
    tracked_contracts(infra)
    provider = StructuredReviewProvider(workspace_root.parent / "context-spec")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    prompt = (provider.directory / "prompt-coordinator").read_text()
    assert "Missing OpenAPI inspection for infra/policy.yaml" in result.stdout
    assert any(row.get("coverage") == "context" for row in objects(prompt)) and "openapi-tools-cli" in prompt
    assert "openapi-tools-cli" not in (provider.directory / "prompt-member-api").read_text()


def test_missing_workspace_prompt_revokes_existing_approval(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "missing-prompt")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    log = workspace_root.parent / "rerun-prompt.log"
    review = ("agent", "review", "implementation", "--target", str(target), "-o", str(log))
    flow(root, *review)
    assert "test-review-session" in log.read_text()
    launches = provider.calls.read_text()
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )
    flow(root, *mark)
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"
    package = workspace_root.parent / "incomplete" / "agent_flow"
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "agent_flow",
        package,
        ignore=shutil.ignore_patterns("__pycache__", "workspace-review.md.j2"),
    )
    monkeypatch.setenv("PYTHONPATH", str(package.parent))
    result = flow(root, *review, ok=False)
    assert "workspace-review.md.j2" in result.stderr
    transcript = log.read_text()
    assert "test-review-session" not in transcript
    assert "workspace-review.md.j2" in transcript and "member library" in transcript
    assert provider.calls.read_text() == launches
    assert "Review agent ID:" not in result.stdout
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"
    flow(root, *mark, ok=False)


def test_coordinator_can_expand_to_registered_contracts_with_complete_evidence(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    target.write_text("Check sibling compatibility.")
    library = root / "library"
    (library / "agent-flow.config").write_text(
        '[documentation]\n"routes.yaml"={role="reference",format="openapi"}\n"data.md"={role="reference"}'
    )
    (library / "routes.yaml").write_text(filter_contract())
    (library / "data.md").write_text("Visibility is inherited from the parent.")
    tracked_contracts(library)
    provider = StructuredReviewProvider(workspace_root.parent / "expansion")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    spec = "library/routes.yaml (repository)"
    evidence = inspection(
        "integration",
        "acceptance",
        "workbook and artifacts",
        "reference:infra",
        "library/data.md (repository)",
        specs=(spec,),
    )
    provider.complete_lens("coordinator", dict(COORDINATED, coverage=evidence["coverage"], openapi=[]))
    review = ("agent", "review", "implementation", "--target", str(target))
    result = flow(root, *review)
    assert (
        result.stdout.strip().endswith("blocked")
        and "Missing OpenAPI inspection for library/routes.yaml" in result.stdout
    )
    assert "routes.yaml" not in (provider.directory / "prompt-member-library").read_text()
    coordinator = (provider.directory / "prompt-coordinator").read_text()
    assert "openapi-tools-cli" in coordinator and "--no-resolve-refs" in coordinator
    assert "fallback_reason" in coordinator
    assert "openapi-tools-cli" not in (provider.directory / "prompt-member-api").read_text()
    provider.complete_lens("coordinator", dict(COORDINATED, **evidence))
    assert flow(root, *review).stdout.strip().endswith("ready")


def test_expanded_evidence_cannot_replace_assignments_or_bypass_inspection() -> None:
    from agent_flow.workspace_coverage import Requirements

    required = Requirements(["integration"])
    required.allow_expansions(
        "infra",
        [
            {"status": "mapped", "path": "routes.yaml", "scope": "component:api", "format": "openapi"},
            {"status": "excluded", "path": "retired.md"},
        ],
    )
    key = "infra/routes.yaml (component:api)"
    assert not required.gaps(inspection("integration", specs=(key,)))
    assert required.gaps(inspection(specs=(key,)))
    incomplete = inspection("integration", specs=(key,))
    incomplete["openapi"][0]["unresolved_required_references"] = ["#/components/schemas/User"]
    assert required.gaps(incomplete)
    for invalid in (
        "infra/retired.md (repository)",
        "infra/routes.yaml (repository)",
        "other/routes.yaml (component:api)",
    ):
        assert required.gaps(inspection("integration", invalid))


@pytest.mark.parametrize("destination", ["direct", "root-alias", "component-alias", "legacy-alias"])
def test_workspace_log_rejects_member_guidance_before_launch(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, destination: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    directory = root / "infra"
    if destination == "component-alias":
        directory = root / "library" / "src"
        directory.mkdir()
        (directory.parent / "agent-flow.config").write_text('[components.lib]\npath="src"\nflavor="python-lib"\n')
    instructions = directory / "AGENTS.md"
    if destination == "legacy-alias":
        instructions = directory / "procedures.md"
        (directory / "agent-flow.config").write_text('[canonical_docs.policy]\npaths=["procedures.md"]\n')
    original = b"Check the sibling contract before approval.\n"
    instructions.write_bytes(original)
    tracked_contracts(root / "library" if destination == "component-alias" else root / "infra")
    output = instructions
    if destination != "direct":
        output = workspace_root.parent / "alias.log"
        output.hardlink_to(instructions)
    provider = StructuredReviewProvider(workspace_root.parent / "instruction-protection")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    result = flow(root, "agent", "review", "implementation", "--target", str(target), "-o", str(output), ok=False)
    assert instructions.read_bytes() == original
    assert ("outside the source checkout" if destination == "direct" else "protected review input") in result.stderr
    assert not provider.calls.exists()


def test_stealth_workspace_review_keeps_logs_and_receipts_outside_checkouts(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    api = root / "api"
    git(api, "remote", "set-url", "origin", "https://github.com/example/api.git")
    flow(api, "--mode", "stealth", "init", "--no-agent", "--flavor", "web-app")
    config = Path(json.loads(flow(api, "agent", "--mode", "stealth", "paths").stdout)["config"])
    target = draft_workspace_brief(root)
    work = workspace_root.parent / "personal-work"
    assert config.is_relative_to(work) and target.is_relative_to(work)
    paths = json.loads(flow(root, "agent", "paths").stdout)
    receipt = Path(paths["gates"]).parent / "documentation-pass.json"
    assert receipt.is_relative_to(Path(os.environ["AGENT_FLOW_STATE_HOME"]))
    provider = StructuredReviewProvider(workspace_root.parent / "stealth-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    review = ("agent", "review", "implementation", "--target", str(target), "-o")
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
    )
    ready = work / "ready.log"
    assert flow(root, *review, str(ready)).stdout.strip().endswith("ready")
    assert str(config) in (provider.directory / "prompt-member-api").read_text()
    assert "## Coordinator" in ready.read_text()
    assert json.loads(receipt.read_text())["coordinated"]
    flow(root, *mark)
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"
    fail_api_assignment(provider, "exit")
    failed = work / "failed.log"
    flow(root, *review, str(failed), ok=False)
    assert "member api failed" in failed.read_text()
    assert json.loads(receipt.read_text()) == {"required": True}
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"
    flow(root, *mark, ok=False)
    for name in ("library", "api", "infra"):
        assert not git(root / name, "status", "--porcelain", "--ignored")


def configure_workspace_reviewer(
    member: Path, provider: str, model: str = "test-claude", extra: str = "--test-extra"
) -> None:
    (member / "agent-flow.config").write_text(f"""
[review]
provider="{provider}"
[review.claude]
model="{model}"
effort="high"
[adapters.claude]
command="test-claude-cli"
args=[{json.dumps(extra)}]
""")


@pytest.mark.parametrize("override", [False, True])
def test_workspace_selected_provider_reaches_all_assignments(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, override: bool
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    configure_workspace_reviewer(root / "library", "claude")
    configure_workspace_reviewer(root / "api", "codex" if override else "claude")
    configure_workspace_reviewer(root / "infra", "codex", "test-ignored")
    (root / "api" / "new.md").write_text("New behavior")
    provider = StructuredReviewProvider(workspace_root.parent / "selection")
    (provider.directory / "claude").rename(provider.directory / "test-claude-cli")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    provider.complete(COORDINATED, provider="claude")
    for lens in ("member-library", "member-api"):
        provider.complete_lens(lens, WORKSPACE_READY, provider="claude")
    provider.complete_documentation(
        provider="claude", evidence=inspection("documentation:api", "api/new.md (repository)")
    )
    review = ("agent", "review", "implementation", "--target", str(target))
    result = flow(root, *review, *(("--agent", "claude") if override else ()))
    assert result.stdout.strip().endswith("ready")
    for name in ("args-member-library", "args-member-api", "args-coordinator", "documentation-args"):
        args = (provider.directory / name).read_text().splitlines()
        assert args[args.index("--model") + 1] == "test-claude"
        assert args[args.index("--effort") + 1] == "high"
        assert "--test-extra" in args


@pytest.mark.parametrize("provider,model", [("codex", "test-claude"), ("claude", "test-other")])
def test_workspace_conflicting_review_settings_prevent_launch(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, provider: str, model: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    configure_workspace_reviewer(root / "library", "claude")
    configure_workspace_reviewer(root / "api", provider, model)
    fake = StructuredReviewProvider(workspace_root.parent / "conflict")
    monkeypatch.setenv("PATH", str(fake.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(fake)
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert "Conflicting workspace review" in result.stderr and "library" in result.stderr and "api" in result.stderr
    assert not fake.calls.exists()


def member_with_scoped_checklists(member: Path) -> None:
    (member / "src").mkdir()
    (member / "rules.md").write_text("# Test rules\n## General\nCheck boundaries.\n## Library\nCheck ownership.\n")
    (member / "agent-flow.config").write_text("""
[test_review]
checklist_path="rules.md"
checklist_section="General"
[components.lib]
path="src"
flavor="python-lib"
[components.lib.test_review]
checklist_path="rules.md"
checklist_section="Library"
""")
    tracked_contracts(member)
    (member / "src/test_owner.py").write_text(
        "from owner import owner\n\ndef test_owner():\n    assert owner(22) == 202\n"
    )
    (member / "src/owner.py").write_text("def owner(viewed):\n    return {22: 202}[viewed]\n")


def test_workspace_requires_each_checklist_application_even_when_paths_match(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    member_with_scoped_checklists(root / "library")
    provider = StructuredReviewProvider(workspace_root.parent / "checklists")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    pages = ("library/rules.md (repository)", "library/rules.md (component:lib)")
    workspace_provider(provider, "documentation:library", *pages)
    review = ("agent", "review", "implementation", "--target", str(target))
    generic = flow(root, *review)
    assert generic.stdout.strip().endswith("blocked")
    assert all(f"Missing evidence for {page}" in generic.stdout for page in pages)
    obligations = ("implementation", "tests", "contracts", *pages)
    provider.complete_lens("member-library", dict(WORKSPACE_READY, **inspection(*obligations)))
    read_only = flow(root, *review)
    assert read_only.stdout.strip().endswith("blocked")
    checklist = (
        "checklist:library/rules.md (repository) #General",
        "checklist:library/rules.md (component:lib) #Library",
    )
    assert all(f"Missing evidence for {key}" in read_only.stdout for key in checklist)
    prompt = (provider.directory / "prompt-member-library").read_text()
    assert all(key in prompt for key in checklist)
    assert "checklist:library" not in (provider.directory / "prompt-member-api").read_text()
    evidence = inspection(*obligations, *checklist)
    evidence["coverage"][-2]["evidence"] = "src/test_owner.py exercises the real ownership boundary."
    evidence["coverage"][-1]["evidence"] = "test_owner verifies viewed ID 22 resolves to owner 202."
    provider.complete_lens("member-library", dict(WORKSPACE_READY, **evidence))
    assert flow(root, *review).stdout.strip().endswith("ready")


def test_workspace_reports_all_concurrent_failures_without_signoff(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "concurrent-failures")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    provider.await_lenses("member-library", "member-api")
    provider.complete_lens("member-library", WORKSPACE_READY, returncode=7)
    provider.complete_lens("member-api", WORKSPACE_READY, returncode=9)
    log = workspace_root.parent / "failures.log"
    result = flow(root, "agent", "review", "implementation", "--target", str(target), "-o", str(log), ok=False)
    assert provider.peak_concurrency() == 2
    assert provider.lens_launches("coordinator") == 0
    receipt = Path(json.loads(flow(root, "agent", "paths").stdout)["gates"]).parent / "documentation-pass.json"
    assert json.loads(receipt.read_text()) == {"required": True}
    for scope, code in (("library", 7), ("api", 9)):
        message = f"member {scope} failed: configured reviewer exited with status {code}"
        assert message in log.read_text() and message in result.stderr


@pytest.mark.parametrize("stalled", ["general", "feasibility"])
def test_brief_deadlines_are_per_launch_and_ignore_workspace_override(workspace_root, monkeypatch, stalled):
    from click.testing import CliRunner
    from fakes import StaggeredTimers

    from agent_flow.adapters.structured_review import SubprocessStructuredReviewAdapter
    from agent_flow.cli import CliAdapters, cli

    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "test-brief-timers")
    provider.brief_pair()
    provider.await_lenses("general", "feasibility")
    (provider.directory / f"stall-{stalled}").touch()
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_REVIEW_TIMEOUT_SECONDS", "60")
    monkeypatch.chdir(root)
    timers = StaggeredTimers()
    adapter = SubprocessStructuredReviewAdapter(timer_factory=timers.timer)
    result = CliRunner().invoke(
        cli, ["agent", "review", "brief", "--target", str(target)], obj=CliAdapters(structured_review=adapter)
    )
    assert result.exit_code != 0 and f"{stalled.title()} review failed: provider timed out" in result.output, (
        result.output
    )
    assert "Review agent ID:" not in result.output
    assert "Checked " + ("general" if stalled == "feasibility" else "feasibility") in result.output
    assert [(t.launched, t.interval) for t in timers.timers] == [(0, 3600), (2, 3600)]
    assert timers.expired in ([(0, 60)], [(2, 62)])
    with pytest.raises(ProcessLookupError):
        os.kill(int((provider.directory / f"pid-{stalled}").read_text()), 0)


def test_workspace_timeout_reaps_stalled_provider_and_revokes_approval(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    mark_ready(root, "implementation-review", target)
    provider = StructuredReviewProvider(workspace_root.parent / "stalled")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    (provider.directory / "stall-member-api").touch()
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_REVIEW_TIMEOUT_SECONDS", "2")
    log = workspace_root.parent / "stall.log"
    result = flow(root, "agent", "review", "implementation", "--target", str(target), "-o", str(log), ok=False)
    assert "member api failed: provider timed out" in result.stderr
    assert "member api failed: provider timed out" in log.read_text()
    with pytest.raises(ProcessLookupError):
        os.kill(int((provider.directory / "pid-member-api").read_text()), 0)
    assert provider.lens_launches("coordinator") == 0
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"


def test_interrupt_cancels_running_and_queued_workspace_reviews(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    (root / "api" / "new.md").write_text("# Changed")
    initial = StructuredReviewProvider(workspace_root.parent / "initial-ready")
    workspace_provider(initial, "documentation:api", "api/new.md (repository)")
    with monkeypatch.context() as env:
        env.setenv("PATH", str(initial.directory) + os.pathsep + os.environ["PATH"])
        flow(root, "agent", "review", "implementation", "--target", str(target))
        flow(
            root,
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            "implementation-review",
            "--target",
            str(target),
            "--review-agent-id",
            "test-review-session",
        )
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"
    provider = StructuredReviewProvider(workspace_root.parent / "interrupt")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    pipes = [provider.directory / f"pause-member-{name}" for name in ("library", "api")]
    for pipe in pipes:
        os.mkfifo(pipe)
    log = workspace_root.parent / "interrupt.log"
    with (
        pipes[0].open("r+b", buffering=0) as first,
        pipes[1].open("r+b", buffering=0) as second,
        subprocess.Popen(
            ["agent-flow", "agent", "review", "implementation", "--target", str(target), "-o", str(log)],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as process,
    ):
        children = []
        for pipe in (first, second):
            assert select.select([pipe], [], [], 20)[0]
            children.append(int(pipe.readline()))
        process.send_signal(signal.SIGINT)
        stdout, _ = process.communicate(timeout=4)
        assert process.returncode and "Review agent ID:" not in stdout
    for pid in children:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    assert provider.lens_launches("coordinator") == 0
    assert not (provider.directory / "documentation-prompt").exists()
    assert "interrupted" in log.read_text()
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(target),
        "--review-agent-id",
        "test-review-session",
        ok=False,
    )


@pytest.mark.parametrize(
    "option",
    [
        "--continue",
        "-c",
        "--resume=test-session",
        "-rtest-session",
        "--from-pr",
        "--fork-session",
        "--session-id",
        "--teleport",
    ],
)
def test_workspace_refuses_claude_session_reuse_before_launch(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, option: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    configure_workspace_reviewer(root / "library", "claude", extra=option)
    provider = StructuredReviewProvider(workspace_root.parent / "continuation")
    (provider.directory / "claude").rename(provider.directory / "test-claude-cli")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert not provider.calls.exists()
    assert "conflicts with the review invocation" in result.stderr


def workspace_review_inputs(root: Path) -> dict[str, Path]:
    brief = public_api_workspace_brief(root)
    mark_ready(root, "brief-review", brief)
    flow(root, "agent", "implement", "0001")
    paths = json.loads(flow(root, "agent", "paths").stdout)
    current = Path(paths["current"])
    artifact = current / "proof.txt"
    artifact.write_text("Test evidence")
    flow(root, "agent", "artifacts", "add", str(artifact), "--kind", "text", "--name", "proof")
    state = Path(os.environ["AGENT_FLOW_STATE_HOME"])
    return {
        "record": Path(paths["config"]),
        "clones": next(state.rglob("clones.json")),
        "binding": next(state.rglob("binding.json")),
        "execution": current / "execution.json",
        "workbook": current / "WORKBOOK.md",
        "registry": Path(paths["artifacts_registry"]),
        "artifact": artifact,
    }


@pytest.mark.parametrize(
    "destination", ["record", "clones", "binding", "execution", "workbook", "registry", "artifact"]
)
def test_workspace_log_preserves_external_review_inputs(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, destination: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    source = workspace_review_inputs(root)[destination]
    previous = source.read_bytes()
    alias = workspace_root.parent / "alias.log"
    alias.hardlink_to(source)
    provider = StructuredReviewProvider(workspace_root.parent / "protection")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    for output in (alias, source):
        result = flow(root, "agent", "review", "implementation", "-o", str(output), ok=False)
        assert "protected review input" in result.stderr
        assert source.read_bytes() == previous and not provider.calls.exists()


@pytest.mark.parametrize("member,name", [("library", "owner.py"), ("infra", "test_owner.py")])
def test_review_output_preserves_source_and_test_aliases(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, member: str, name: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    source = root / member / name
    original = b"def owner():\n    return 42\n"
    source.write_bytes(original)
    if member == "infra":
        tracked_contracts(root / member)
    alias = workspace_root.parent / "review.log"
    alias.hardlink_to(source)
    provider = StructuredReviewProvider(workspace_root.parent / "protected-code")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    for output in (source, alias):
        result = flow(root, "agent", "review", "implementation", "--target", str(target), "-o", str(output), ok=False)
        assert source.read_bytes() == original and not provider.calls.exists()
        assert "outside the source checkout" in result.stderr or "hard-linked" in result.stderr


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "bad", "9999999999999999999999999"])
def test_invalid_workspace_deadline_prevents_provider_launch(
    workspace_root: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    target = draft_workspace_brief(root)
    provider = StructuredReviewProvider(workspace_root.parent / "invalid-deadline")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider)
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_REVIEW_TIMEOUT_SECONDS", value)
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert "AGENT_FLOW_WORKSPACE_REVIEW_TIMEOUT_SECONDS" in result.stderr
    assert not provider.calls.exists()
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_REQUIRED"
