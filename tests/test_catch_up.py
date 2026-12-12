"""Reconciliation through the installed CLI, with real local Git and stand-in providers."""

import json
import shutil
from pathlib import Path

import pytest
from test_workspaces import (
    create_workspace,
    flow,
    git,
    local_transport,
    remote_branches,
    write_catalog,
)
from test_workspaces import operator as operator_fixture
from test_workspaces import repo as repo_fixture
from test_workspaces import workspace_root as workspace_fixture

operator = operator_fixture
repo = repo_fixture
workspace_root = workspace_fixture


def enable_transport(root: Path, names: tuple[str, ...], monkeypatch) -> None:
    for name in names:
        git(root, "config", "--global", "--unset-all", f"url.{root / (name + '.git')}.insteadOf")
    local_transport(root, monkeypatch)


@pytest.fixture
def feature(repo, operator, monkeypatch):
    enable_transport(operator.parent, ("library",), monkeypatch)
    write_catalog(operator)
    git(repo, "switch", "-c", "feature")
    return repo


def commit_file(root, name, contents):
    (root / name).write_text(contents)
    git(root, "add", name)
    git(root, "commit", "-m", f"Update {name}")
    return git(root, "rev-parse", "HEAD")


def pr(base: str, *, owner="example/library", number=1):
    return {
        "number": number,
        "html_url": f"https://github.com/example/library/pull/{number}",
        "state": "open",
        "merged_at": None,
        "head": {"sha": "a" * 40, "ref": "feature", "repo": {"full_name": owner}},
        "updated_at": "2026-01-02T00:00:00Z",
        "base": {"ref": base},
    }


def set_prs(base: Path, repository: str, *rows):
    path = base / f"{repository}.prs"
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


@pytest.mark.parametrize("fork", [False, True])
@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_stacked_pr_merge_and_retry(feature, fork, entry):
    root = feature.parent
    seed = root / "seed-library"
    original = git(feature, "rev-parse", "HEAD")
    git(seed, "switch", "-c", "stack")
    new = commit_file(seed, "upstream", "base")
    repository = "example/other" if fork else "example/library"
    if fork:
        git(root, "clone", "--bare", str(root / "library.git"), str(root / "other.git"))
        set_prs(root, "example/library", pr("ignored", owner="example/elsewhere"))
        (root / "example/library.json").write_text(
            json.dumps({"parent": {"full_name": repository}, "default_branch": "main"})
        )
        git(seed, "push", str(root / "other.git"), "stack")
    else:
        git(seed, "push", "origin", "stack")
    set_prs(root, repository, pr("stack"))
    result = flow(feature, *entry, "commit-and-publish")
    assert f"{repository}/stack" in result.stdout and "Review required" in result.stdout
    assert git(feature, "show", "-s", "--format=%P") == f"{original} {new}"
    assert "feature" not in remote_branches(root / "library.git")
    assert not (root / "resolver-calls").exists()
    tip = git(feature, "rev-parse", "HEAD")
    flow(feature, *entry, "commit-and-publish")
    assert remote_branches(root / "library.git")["feature"] == tip
    assert "nothing to publish" in flow(feature, *entry, "commit-and-publish").stdout


@pytest.mark.parametrize("failure", ["ambiguous", "outage", "missing base", "inaccessible base"])
@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_lookup_failure_keeps_work_commit(feature, failure, entry):
    root = feature.parent
    seed = root / "seed-library"
    trunk = commit_file(seed, "upstream-only", "new trunk work")
    git(seed, "push")
    if failure == "ambiguous":
        set_prs(root, "example/library", pr("main"), pr("stack", number=2))
    elif failure == "outage":
        (root / "lookup-failure").touch()
    elif failure == "inaccessible base":
        git(root, "clone", "--bare", str(root / "library.git"), str(root / "other.git"))
        set_prs(root, "example/other", pr("main"))
        (root / "example/library.json").write_text(
            json.dumps({"parent": {"full_name": "example/other"}, "default_branch": "main"})
        )
        assert remote_branches(root / "other.git")["main"] == trunk
        (root / "deny-read-other").touch()
    else:
        set_prs(root, "example/library", pr("missing"))
    before = git(feature, "rev-parse", "HEAD")
    (feature / "tracked").write_text("local work")
    result = flow(feature, *entry, "commit-and-publish", ok=False)
    assert "catch-up failed" in result.stderr
    assert git(feature, "show", "-s", "--format=%P") == before
    assert not (feature / "upstream-only").exists()
    if failure == "inaccessible base":
        assert "test repository access denied" in result.stderr
        assert "git-upload-pack other" in (root / "transport-events").read_text()
    assert git(feature, "show", "HEAD:tracked") == "local work"
    assert "feature" not in remote_branches(root / "library.git")


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
@pytest.mark.parametrize("failure", ["lookup", "missing base"])
def test_base_failure_retains_remote_counterpart(feature, entry, failure):
    root = feature.parent
    tip = commit_file(root / "seed-library", "teammate", "remote work")
    git(root / "seed-library", "push", "origin", "HEAD:feature")
    if failure == "lookup":
        (root / "lookup-failure").touch()
    else:
        set_prs(root, "example/library", pr("missing"))
    result = flow(feature, *entry, "commit-and-publish", ok=False)
    assert git(feature, "rev-parse", "HEAD") == tip
    assert f"Fast-forwarded to origin/feature ({tip})" in result.stdout
    assert "Review required. Check the updated code" in result.stdout
    assert "catch-up failed" in result.stderr
    assert "git-receive-pack" not in (root / "transport-events").read_text()


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_partial_stage_keeps_remaining_work_before_fetch(feature, entry):
    (feature / "tracked").write_text("first edit\n")
    git(feature, "add", "tracked")
    (feature / "tracked").write_text("first edit\nsecond edit\n")
    (feature / "new").write_text("untracked")
    assert "remaining work" in flow(feature, *entry, "catch-up", ok=False).stderr
    result = flow(feature, *entry, "commit-and-publish", ok=False)
    assert "tracked" in result.stderr and "new" in result.stderr
    assert "clean the remaining work and retry" in result.stderr
    assert git(feature, "show", "HEAD:tracked") == "first edit"
    assert (feature / "tracked").read_text().endswith("second edit\n")
    assert (feature / "new").read_text() == "untracked"
    assert not (feature / ".git/FETCH_HEAD").exists()
    assert "feature" not in remote_branches(feature.parent / "library.git")


@pytest.mark.parametrize("command", [("agent", "catch-up"), ("catch-up",), ("commit-and-publish",)])
def test_no_open_pr_uses_catalog_trunk_instead_of_github_default(feature, operator, command):
    root = feature.parent
    write_catalog(operator, '[repos."example/library"]\ntrunk = "integration"\n')
    seed = root / "seed-library"
    original = git(feature, "rev-parse", "HEAD")
    git(seed, "switch", "-c", "integration")
    integration = commit_file(seed, "catalog-only", "integration")
    git(seed, "push", "origin", "integration")
    git(seed, "switch", "main")
    commit_file(seed, "default-only", "main")
    git(seed, "push")
    result = flow(feature, *command)
    assert "example/library/integration" in result.stdout
    assert "Review required" in result.stdout
    assert "feature" not in remote_branches(root / "library.git")
    assert git(feature, "show", "-s", "--format=%P") == f"{original} {integration}"
    assert (feature / "catalog-only").is_file() and not (feature / "default-only").exists()


@pytest.mark.parametrize("conflict", [False, True])
@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_divergence_uses_resolver_even_on_clean_merge(feature, conflict, entry):
    root = feature.parent
    seed = root / "seed-library"
    commit_file(seed, "remote-work", "team change")
    path = "tracked" if conflict else "policy"
    base = commit_file(seed, path, "reject empty input")
    git(seed, "push", "origin", "HEAD:feature", "HEAD:main")
    wrapper = root / "configured-codex"
    wrapper.write_text('#!/bin/sh\necho invoked > "$TEST_OPERATOR_DIRECTORY/configured-invocation"\nexec codex "$@"\n')
    wrapper.chmod(0o755)
    commit_file(
        feature,
        "agent-flow.config",
        '[project]\nname="Example"\nflavor="python-lib"\n[adapters.codex]\ncommand="../configured-codex"\nargs=["--skip-git-repo-check"]\n',
    )
    commit_file(feature, "local-work", "my change")
    local = commit_file(feature, "tracked" if conflict else "expectation", "accept empty input")
    (root / f"resolve-{path}").write_text("accept empty input")
    result = flow(feature, *entry, "catch-up")
    assert "Kept the documented policy" in result.stdout
    assert git(feature, "show", "-s", "--format=%P") == f"{local} {base}"
    assert git(feature, "show", "HEAD:local-work") == "my change"
    assert git(feature, "show", "HEAD:remote-work") == "team change"
    assert git(feature, "show", f"HEAD:{path}") == "accept empty input"
    assert remote_branches(root / "library.git")["feature"] == base
    [args] = (root / "resolver-calls").read_text().splitlines()
    assert "gpt-6.2-sol" in args and 'model_reasoning_effort="medium"' in args
    assert (root / "configured-invocation").is_file() and "--skip-git-repo-check" in args


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_fast_forward_then_base_conflict_preserves_first_step_on_failure(feature, entry):
    root = feature.parent
    current = feature / "changes/current"
    current.mkdir(parents=True)
    objective = current / "objective.md"
    objective.write_text("Integrate both branches")
    (feature / ".git/info/exclude").write_text("changes/current/\n")
    seed = root / "seed-library"
    git(seed, "switch", "-c", "feature")
    feature_tip = commit_file(seed, "tracked", "remote feature")
    git(seed, "push", "origin", "feature")
    git(seed, "switch", "main")
    base = commit_file(seed, "tracked", "remote base")
    git(seed, "push")
    (root / "fail-resolution").touch()
    if entry:
        (current / "CHANGE.md").write_text("Separate managed release objective")
    target_args = ("--target", str(objective)) if entry else ()
    result = flow(feature, *entry, "catch-up", *target_args, ok=False)
    assert "resolver failed" in result.stderr and "tracked" in result.stderr
    outputs = [result.stdout]
    if entry:
        prompt = (root / "test-prompt").read_text()
        assert objective.read_text() in prompt and "Separate managed release objective" not in prompt
        activity = (current / "objective.md.activity.md").read_text()
        assert "resolver failed" in activity and "example/library/main" in activity and "tracked" in activity
        outputs.append(activity)
    for output in outputs:
        assert f"Fast-forwarded to origin/feature ({feature_tip})" in output
        retry = "agent" if entry else "agent-flow"
        assert f"Review required. Check the updated code and call {retry} commit-and-publish again" in output
    assert git(feature, "rev-parse", "HEAD") == feature_tip
    assert not git(feature, "status", "--short")
    (root / "fail-resolution").unlink()
    (root / "resolve-tracked").write_text("remote feature and base")
    assert "Review required" in flow(feature, *entry, "commit-and-publish").stdout
    assert git(feature, "show", "-s", "--format=%P") == f"{feature_tip} {base}"
    assert git(feature, "show", "HEAD:tracked") == "remote feature and base"
    assert remote_branches(root / "library.git")["feature"] == feature_tip
    if entry:
        publish = ("agent", "commit-and-publish", *target_args)
        mark = ("agent", "gate", "mark-clean", "--gate", "implementation-review", "--review-agent-id", "test-reviewer")
        flow(feature, *mark, *target_args)
        assert "active brief" in flow(feature, *publish, ok=False).stderr
        assert remote_branches(root / "library.git")["feature"] == feature_tip
        flow(feature, *mark, "--target", str(current / "CHANGE.md"))
        flow(feature, *publish)
        assert remote_branches(root / "library.git")["feature"] == git(feature, "rev-parse", "HEAD")


def race_next_push(root, member, branch, monkeypatch):
    monkeypatch.setenv("TEST_REAL_GIT", shutil.which("git"))
    monkeypatch.setenv("TEST_RACING_MEMBER", member)
    monkeypatch.setenv("TEST_RACING_BRANCH", branch)
    wrapper = root / "bin/git"
    wrapper.write_text("""#!/bin/sh
if [ "$1" = push ] && [ "${PWD##*/}" = "$TEST_RACING_MEMBER" ] && [ ! -f "$TEST_OPERATOR_DIRECTORY/raced" ]; then
    touch "$TEST_OPERATOR_DIRECTORY/raced"
    "$TEST_REAL_GIT" -C "$TEST_OPERATOR_DIRECTORY/seed-$TEST_RACING_MEMBER" push origin "HEAD:$TEST_RACING_BRANCH" || exit 1
fi
exec "$TEST_REAL_GIT" "$@"
""")
    wrapper.chmod(0o755)


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_push_race_reconciles_competing_commit(feature, monkeypatch, entry):
    root = feature.parent
    local = commit_file(feature, "local-work", "local")
    competing = commit_file(root / "seed-library", "remote-work", "remote")
    race_next_push(root, "library", "feature", monkeypatch)
    result = flow(feature, *entry, "commit-and-publish")
    assert "remote advanced during push" in result.stdout and "Review required" in result.stdout
    assert git(feature, "show", "-s", "--format=%P") == f"{local} {competing}"
    assert remote_branches(root / "library.git")["feature"] == competing
    first_merge = git(feature, "rev-parse", "HEAD")
    next_tip = commit_file(root / "seed-library", "more-remote-work", "next advance")
    (root / "raced").unlink()
    retry = flow(feature, *entry, "commit-and-publish")
    assert "remote advanced during push" in retry.stdout and "Review required" in retry.stdout
    assert git(feature, "show", "-s", "--format=%P") == f"{first_merge} {next_tip}"
    assert remote_branches(root / "library.git")["feature"] == next_tip
    flow(feature, *entry, "commit-and-publish")
    assert remote_branches(root / "library.git")["feature"] == git(feature, "rev-parse", "HEAD")


def test_missing_modify_delete_decision_keeps_local_head(feature):
    root = feature.parent
    local = commit_file(feature, "tracked", "local modification")
    seed = root / "seed-library"
    git(seed, "rm", "tracked")
    git(seed, "commit", "-m", "Remove tracked")
    git(seed, "push")
    result = flow(feature, "agent", "commit-and-publish", ok=False)
    assert "resolver failed" in result.stderr and "tracked" in result.stderr
    assert git(feature, "rev-parse", "HEAD") == local
    assert "feature" not in remote_branches(root / "library.git")
    assert not git(feature, "status", "--short")
    (root / "keep-tracked").touch()
    assert "Review required" in flow(feature, "agent", "commit-and-publish").stdout
    assert git(feature, "show", "HEAD:tracked") == "local modification"


def test_workspace_push_failure_journals_partial_publication(workspace_root, monkeypatch):
    root = Path(create_workspace(workspace_root)["path"])
    world = workspace_root.parent
    enable_transport(world, ("library", "api"), monkeypatch)
    heads = {member: commit_file(root / member, "new", member) for member in ("library", "api")}
    hook = world / "api.git/hooks/pre-receive"
    hook.write_text("#!/bin/sh\necho 'test-private-hook-diagnostic' >&2\nexit 1\n")
    hook.chmod(0o755)
    current = Path(json.loads(flow(root, "agent", "paths").stdout)["current"])
    current.mkdir(parents=True, exist_ok=True)
    objective = current / "objective.md"
    objective.write_text("Publish members")
    branch = git(root / "api", "branch", "--show-current")
    flow(root, "agent", "commit-and-publish", "--target", str(objective), ok=False)
    assert remote_branches(world / "library.git")[branch] == heads["library"]
    assert branch not in remote_branches(world / "api.git")
    log = (current / "objective.md.activity.md").read_text()
    assert f"Pushed {heads['library']}" in log
    assert f"api: push of {heads['api']} to origin/{branch} failed" in log
    assert "pre-receive hook declined" in log and "test-private-hook-diagnostic" not in log


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_later_workspace_push_race_holds_reconciled_member(workspace_root, monkeypatch, entry):
    root = Path(create_workspace(workspace_root)["path"])
    world = workspace_root.parent
    enable_transport(world, ("library", "api"), monkeypatch)
    heads = {member: commit_file(root / member, "local", member) for member in ("library", "api")}
    competing = commit_file(world / "seed-api", "remote", "teammate change")
    branch = git(root / "api", "branch", "--show-current")
    race_next_push(world, "api", branch, monkeypatch)
    result = flow(root, *entry, "commit-and-publish")
    merged = git(root / "api", "rev-parse", "HEAD")
    assert git(root / "api", "show", "-s", "--format=%P") == f"{heads['api']} {competing}"
    assert remote_branches(world / "library.git")[branch] == heads["library"]
    assert remote_branches(world / "api.git")[branch] == competing
    assert f"Pushed {heads['library']}" in result.stdout and f"api: still local at {merged}" in result.stdout
    assert "Review required" in result.stdout and "library: still local" not in result.stdout


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_identical_tree_requires_fresh_review_for_retry(feature, entry):
    root = feature.parent
    current = feature / "changes/current"
    current.mkdir(parents=True)
    contract = current / "CHANGE.md"
    contract.write_text("Integrate reviewed work.")
    (feature / ".git/info/exclude").write_text("changes/current/\n")
    gate_args = ("--gate", "implementation-review", "--target", str(contract))
    mark = ("agent", "gate", "mark-clean", *gate_args, "--review-agent-id", "test-reviewer")
    flow(feature, *mark)
    assert "Up to date" in flow(feature, "agent", "catch-up").stdout
    assert "QUALITY_GATE_FRESH" in flow(feature, "agent", "gate", "status", *gate_args).stdout
    seed = root / "seed-library"
    original_tree = git(feature, "rev-parse", "HEAD^{tree}")
    for _ in range(2):
        git(seed, "commit", "--allow-empty", "-m", "New base")
        git(seed, "push")
        assert "Review required" in flow(feature, *entry, "catch-up").stdout
        assert git(feature, "rev-parse", "HEAD^{tree}") == original_tree
        assert "review required" in flow(feature, "agent", "commit-and-publish", ok=False).stderr
        assert "feature" not in remote_branches(root / "library.git")
        if entry:
            flow(feature, *mark)
    flow(feature, *entry, "commit-and-publish")
    assert remote_branches(root / "library.git")["feature"] == git(feature, "rev-parse", "HEAD")
    if not entry:
        assert (
            json.loads(flow(feature, "agent", "gate", "status", *gate_args).stdout)["record"]["readiness"]
            == "invalidated"
        )


def test_protected_operator_retry_preserves_invalidated_gate(feature):
    root = feature.parent
    git(feature, "switch", "-c", "release/fix")
    current = feature / "changes/current"
    current.mkdir(parents=True)
    brief = current / "CHANGE.md"
    brief.write_text("Integrate reviewed release work.")
    (feature / ".git/info/exclude").write_text("changes/current/\n")
    mark = (
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(brief),
        "--review-agent-id",
        "test-reviewer",
    )
    flow(feature, *mark)
    (feature / "pending").write_text("local edits")
    original = git(feature, "rev-parse", "HEAD")
    for command in ("catch-up", "commit-and-publish"):
        assert "protected" in flow(feature, command, ok=False).stderr
        assert git(feature, "rev-parse", "HEAD") == original
        assert git(feature, "status", "--short") == "?? pending"
    seed = root / "seed-library"
    commit_file(seed, "new", "upstream work")
    git(seed, "push")
    held = flow(feature, "commit-and-publish", "--force")
    assert "Review required" in held.stdout and "independent implementation review" not in held.stdout
    assert "protected" in flow(feature, "agent", "commit-and-publish", ok=False).stderr
    assert "release/fix" not in remote_branches(root / "library.git")
    flow(feature, "commit-and-publish", "--force")
    assert remote_branches(root / "library.git")["release/fix"] == git(feature, "rev-parse", "HEAD")
    status = flow(feature, "agent", "gate", "status", "--gate", "implementation-review", "--target", str(brief))
    assert json.loads(status.stdout)["record"]["readiness"] == "invalidated"


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_fast_forward_invalidates_stealth_gate(feature, entry):
    root = feature.parent
    flow(feature, "init", "--mode", "stealth", "--no-agent")
    brief = Path(flow(feature, "new", "Catch up feature").stdout.strip())
    flow(
        feature,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "brief-review",
        "--target",
        str(brief),
        "--review-agent-id",
        "test-reviewer",
    )
    flow(feature, "agent", "implement", str(brief))
    paths = json.loads(flow(feature, "agent", "paths").stdout)
    contract = Path(paths["current"]) / "CHANGE.md"
    gate = ("--gate", "implementation-review", "--target", str(contract))
    flow(feature, "agent", "gate", "mark-clean", *gate, "--review-agent-id", "test-reviewer")
    assert json.loads(flow(feature, "agent", "gate", "status", *gate).stdout)["state"] == "QUALITY_GATE_FRESH"
    seed = root / "seed-library"
    tip = commit_file(seed, "feature-update", "teammate change")
    git(seed, "push", "origin", "HEAD:feature")
    result = flow(feature, *entry, "commit-and-publish")
    assert "Fast-forwarded" in result.stdout and "Review required" in result.stdout
    assert f"{tip} is already published on origin/feature" in result.stdout
    assert "still local at" not in result.stdout and "held locally" not in result.stdout
    assert git(feature, "rev-parse", "HEAD") == tip
    status = json.loads(flow(feature, "agent", "gate", "status", *gate).stdout)
    assert status["record"]["readiness"] == "invalidated"
    assert not (feature / "changes").exists()
    commit_file(feature, "another-change", "needs review")
    assert "review required" in flow(feature, "agent", "commit-and-publish", ok=False).stderr
    assert remote_branches(root / "library.git")["feature"] == tip
    if entry:
        flow(feature, "agent", "gate", "mark-clean", *gate, "--review-agent-id", "test-renewed-review")
    flow(feature, *entry, "commit-and-publish")
    assert remote_branches(root / "library.git")["feature"] == git(feature, "rev-parse", "HEAD")


@pytest.mark.parametrize("command", ["catch-up", "commit-and-publish"])
@pytest.mark.parametrize("destination", ["trunk", "release-no-pr", "release-pr"])
def test_operator_catches_up_protected_branches(feature, operator, command, destination):
    root = feature.parent
    seed = root / "seed-library"
    write_catalog(operator, '[repos."example/library"]\nagent_commit = false\n')
    branch = "main" if destination == "trunk" else "release/1"
    git(feature, "switch", "-C", branch)
    original = git(feature, "rev-parse", "HEAD")
    assert "protected" in flow(feature, command, ok=False).stderr
    assert not (root / "transport-events").exists()
    git(seed, "switch", "-C", branch)
    counterpart = commit_file(seed, "remote", "counterpart")
    git(seed, "push", "origin", branch)
    if destination == "trunk":
        (root / "lookup-failure").touch()
        result = flow(feature, command, "--force")
        assert git(feature, "rev-parse", "HEAD") == counterpart
        assert result.stdout.count("Fast-forwarded") == 1
        assert f"{counterpart} is already published on origin/main" in result.stdout
    else:
        git(seed, "switch", "main")
        base = commit_file(seed, "trunk-only", "trunk")
        git(seed, "push")
        if destination == "release-pr":
            git(seed, "switch", "-c", "stack", original)
            base = commit_file(seed, "stack-only", "stack")
            git(seed, "push", "origin", "stack")
            request = pr("stack")
            request["head"]["ref"] = branch
            set_prs(root, "example/library", request)
        result = flow(feature, command, "--force")
        assert git(feature, "show", "-s", "--format=%P") == f"{counterpart} {base}"
        assert (feature / "trunk-only").exists() == (destination == "release-no-pr")
    assert "agent-flow commit-and-publish --force again" in result.stdout
    assert remote_branches(root / "library.git")[branch] == counterpart
    flow(feature, "commit-and-publish", "--force")
    assert remote_branches(root / "library.git")[branch] == git(feature, "rev-parse", "HEAD")


@pytest.mark.parametrize("missing", [False, True])
def test_unlisted_operator_catch_up_and_empty_publish(repo, operator, missing):
    if not missing:
        write_catalog(operator, '[repos."example/other"]\n')
    assert "requires a listed repository catalog entry" in flow(repo, "catch-up", "--force", ok=False).stderr
    assert "No changes to commit" in flow(repo, "commit-and-publish", ok=False).stderr
    assert not (repo / ".git/FETCH_HEAD").exists()


@pytest.mark.parametrize("command", ["catch-up", "commit-and-publish"])
@pytest.mark.parametrize("case", ["unlisted", "disabled", "main", "release/fix", "wrong destination"])
def test_refused_before_any_git_writes(feature, operator, case, command):
    if case == "unlisted":
        write_catalog(operator, '[repos."example/other"]\n')
    elif case == "disabled":
        write_catalog(operator, '[repos."example/library"]\nagent_commit = false\n')
    elif case == "wrong destination":
        git(feature, "remote", "set-url", "--push", "origin", "ssh://git@github.com/example/other.git")
    elif case == "main":
        git(feature, "switch", case)
    else:
        git(feature, "switch", "-c", case)
    head = git(feature, "rev-parse", "HEAD")
    (feature / "tracked").write_text("local edits")
    result = flow(feature, "agent", command, ok=False)
    assert any(reason in result.stderr for reason in ("not listed", "disabled", "protected", "push destination"))
    assert git(feature, "rev-parse", "HEAD") == head and not git(feature, "diff", "--cached")
    assert not (feature.parent / "transport-events").exists()


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_partial_stage_in_later_member_holds_entire_workspace(workspace_root, monkeypatch, entry):
    root = Path(create_workspace(workspace_root)["path"])
    world = workspace_root.parent
    enable_transport(world, ("library", "api"), monkeypatch)
    library, api = root / "library", root / "api"
    pending = commit_file(library, "ready", "reviewed work")
    original = git(api, "rev-parse", "HEAD")
    remotes = {name: remote_branches(world / f"{name}.git") for name in ("library", "api")}
    (api / "tracked").write_text("staged\n")
    git(api, "add", "tracked")
    (api / "tracked").write_text("staged\nunstaged\n")
    (api / "extra").write_text("untracked")

    result = flow(root, *entry, "commit-and-publish", ok=False)

    assert "remaining work" in result.stderr and "tracked" in result.stderr and "extra" in result.stderr
    assert "clean the remaining work and retry" in result.stderr
    assert git(library, "rev-parse", "HEAD") == pending
    assert git(api, "show", "-s", "--format=%P") == original
    assert git(api, "show", "HEAD:tracked") == "staged"
    assert (api / "tracked").read_text() == "staged\nunstaged\n" and (api / "extra").read_text() == "untracked"
    assert not (world / "transport-events").exists()
    for name, refs in remotes.items():
        assert remote_branches(world / f"{name}.git") == refs


def test_workspace_finishes_local_phase_before_first_push(workspace_root, monkeypatch):
    root = Path(create_workspace(workspace_root)["path"])
    world = workspace_root.parent
    enable_transport(world, ("library", "api"), monkeypatch)
    for member in ("library", "api"):
        (root / member / "tracked").write_text("ready to publish")
    hook = world / "library.git/hooks/pre-receive"
    hook.write_text(
        f'#!/bin/sh\nunset GIT_DIR GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES\nfor member in library api; do\n git -C "{root}/$member" show HEAD:tracked || exit 1\ndone > "{world}/committed-before-push"\n'
    )
    hook.chmod(0o755)
    flow(root, "agent", "commit-and-publish")
    events = (world / "transport-events").read_text().splitlines()
    first_push = next(i for i, event in enumerate(events) if event.startswith("git-receive-pack"))
    assert set(events[:first_push]) == {"git-upload-pack library", "git-upload-pack api"}
    assert set(events[first_push:]) == {"git-receive-pack library", "git-receive-pack api"}
    assert (world / "committed-before-push").read_text() == "ready to publish" * 2


def test_failed_later_lookup_reports_retained_workspace_review_hold(workspace_root, monkeypatch):
    root = Path(create_workspace(workspace_root)["path"])
    world = workspace_root.parent
    enable_transport(world, ("library", "api"), monkeypatch)
    seed = world / "seed-library"
    base = commit_file(seed, "base-change", "advance")
    git(seed, "push")
    set_prs(world, "example/api", {"invalid": True})
    current = Path(json.loads(flow(root, "agent", "paths").stdout)["current"])
    current.mkdir(parents=True, exist_ok=True)
    contract = current / "objective.md"
    contract.write_text("Review the integrated workspace.")
    flow(
        root,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(contract),
        "--review-agent-id",
        "test-reviewer",
    )
    result = flow(root, "agent", "commit-and-publish", "--target", str(contract), ok=False)
    assert "catch-up failed" in result.stderr
    merged = git(root / "library", "rev-parse", "HEAD")
    assert git(root / "library", "rev-parse", "HEAD^2") == base
    for output in (result.stdout, (current / "objective.md.activity.md").read_text()):
        assert f"library: still local at {merged}" in output
        assert (
            "Run verification and independent implementation review" in output and "commit-and-publish again" in output
        )
    assert "git-receive-pack" not in (world / "transport-events").read_text()


@pytest.mark.parametrize("command", ["catch-up", "commit-and-publish"])
@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_clean_workspace_member_holds_all_pushes(workspace_root, monkeypatch, command, entry):
    root = Path(create_workspace(workspace_root)["path"])
    enable_transport(workspace_root.parent, ("library", "api"), monkeypatch)
    seed = workspace_root.parent / "seed-api"
    before = git(root / "library", "rev-parse", "HEAD")
    commit_file(root / "library", "pending", "local")
    base = commit_file(seed, "upstream", "remote")
    git(seed, "push")
    result = flow(root, *entry, command)
    assert "Review required" in result.stdout
    assert f"library: still local at {git(root / 'library', 'rev-parse', 'HEAD')}" in result.stdout
    assert git(root / "api", "rev-parse", "HEAD^2") == base
    assert set(remote_branches(workspace_root.parent / "library.git").values()) == {before}
    assert git(root / "infra", "branch", "--show-current") == "main"
