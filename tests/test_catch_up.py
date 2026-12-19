"""Reconciliation through the installed CLI, with real local Git and stand-in providers."""

import json
import os
import shutil
from pathlib import Path

import pytest
from fakes import StructuredReviewProvider
from test_workspaces import (
    create_workspace,
    fail_api_assignment,
    flow,
    git,
    implementation_gate,
    inspection,
    local_transport,
    mark_ready,
    public_api_workspace_brief,
    remote_branches,
    workspace_provider,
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
    set_prs(root, repository, dict(pr("stack"), draft=True))
    result = flow(feature, *entry, "commit-and-publish")
    assert f"{repository}/stack" in result.stdout and "Review required" in result.stdout
    assert git(feature, "show", "-s", "--format=%P") == f"{original} {new}"
    assert "feature" not in remote_branches(root / "library.git")
    assert not (root / "resolver-calls").exists()
    tip = git(feature, "rev-parse", "HEAD")
    draft = dict(pr("stack"), draft=True)
    draft["head"]["sha"] = tip
    set_prs(root, repository, draft)
    saved = (root / f"{repository}.prs").read_bytes()
    flow(feature, *entry, "commit-and-publish")
    assert remote_branches(root / "library.git")["feature"] == tip
    retry = flow(feature, *entry, "commit-and-publish")
    assert "nothing to publish" in retry.stdout
    if entry:
        assert "existing PR #1" in retry.stdout
    assert (root / f"{repository}.prs").read_bytes() == saved
    assert not (root / "attempts").exists()


@pytest.mark.parametrize("already_published", [False, True])
def test_standalone_agent_publish_never_creates_a_pr(feature, already_published):
    head = commit_file(feature, "change", "standalone")
    if already_published:
        git(feature, "push", "origin", "feature")
    flow(feature, "agent", "commit-and-publish")
    assert remote_branches(feature.parent / "library.git")["feature"] == head
    assert not (feature.parent / "attempts").exists()


def review_implementation(feature, *, ad_hoc=False, provider=None):
    current = Path(json.loads(flow(feature, "agent", "paths").stdout)["current"])
    current.mkdir(parents=True, exist_ok=True)
    contract = current / ("objective.md" if ad_hoc else "CHANGE.md")
    if (feature / ".git").is_dir():
        (feature / ".git/info/exclude").write_text("changes/current/\n")
    contract.write_text("Publish reviewed work")
    if provider:
        with pytest.MonkeyPatch.context() as environment:
            environment.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
            flow(feature, "agent", "review", "implementation", "--target", str(contract))
    flow(
        feature,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(contract),
        "--review-agent-id",
        "test-review-session" if provider else "test-reviewer",
    )
    return contract


@pytest.mark.parametrize("already_published", [False, True])
def test_standalone_stale_review_blocks_pending_push_but_allows_noop(feature, already_published):
    review_implementation(feature, ad_hoc=True)
    head = commit_file(feature, "change", "after review")
    if already_published:
        git(feature, "push", "origin", "feature")
    result = flow(feature, "agent", "commit-and-publish", ok=already_published)
    branches = remote_branches(feature.parent / "library.git")
    if already_published:
        assert "nothing to publish" in result.stdout
        assert branches["feature"] == head
    else:
        assert "review required" in result.stderr
        assert "feature" not in branches
    assert not (feature.parent / "attempts").exists()


def test_only_explicit_reviewed_ad_hoc_target_enables_creation(feature, monkeypatch):
    commit_file(feature, "change", "reviewed")
    contract = review_implementation(feature, ad_hoc=True)
    flow(feature, "agent", "commit-and-publish")
    assert not (feature.parent / "attempts").exists()
    with monkeypatch.context() as denied:
        denied.setenv("TEST_DENY_PR", "example/library")
        failure = flow(feature, "agent", "commit-and-publish", "--target", str(contract))
    assert "Retry the same command with all original options" in failure.stderr and "--target" in failure.stderr
    result = flow(feature, "agent", "commit-and-publish", "--target", str(contract))
    assert "created PR #42" in result.stdout
    activity = contract.with_name(contract.name + ".activity.md").read_text()
    assert failure.stderr.strip() in activity
    assert "created PR #42 https://github.com/example/library/pull/42" in activity


@pytest.mark.parametrize("trunk", ["integrated", "advanced", "unavailable"])
def test_pr_closed_during_push_requires_integrated_trunk(feature, trunk):
    root = feature.parent
    seed = root / "seed-library"
    git(seed, "push", "origin", "HEAD:stack")
    if trunk == "advanced":
        commit_file(seed, "upstream", "new trunk work")
        git(seed, "push")
    set_prs(root, "example/library", pr("stack"))
    closed = dict(pr("stack"), state="closed")
    (root / "closed.prs").write_text(json.dumps(closed) + "\n")
    hook = root / "library.git/hooks/post-receive"
    hook.write_text(
        '#!/bin/sh\ncp "$TEST_OPERATOR_DIRECTORY/closed.prs" "$TEST_OPERATOR_DIRECTORY/example/library.prs"\n'
    )
    if trunk == "unavailable":
        with hook.open("a") as script:
            script.write('touch "$TEST_OPERATOR_DIRECTORY/deny-read-library"\n')
    hook.chmod(0o755)
    head = commit_file(feature, "local", "feature work")
    review_implementation(feature)
    result = flow(feature, "agent", "commit-and-publish")
    assert remote_branches(root / "library.git")["feature"] == head
    assert git(feature, "rev-parse", "HEAD") == head
    if trunk == "unavailable":
        assert "Warning:" in result.stderr and "catalog trunk could not be verified" in result.stderr
        assert "Retry" in result.stderr and not (root / "attempts").exists()
    elif trunk == "advanced":
        assert "catch-up" in result.stderr and "review" in result.stderr
        assert not (root / "attempts").exists()
    else:
        assert "created PR #42" in result.stdout
        created = json.loads((root / "example/library.prs").read_text().splitlines()[-1])
        assert created["base"]["ref"] == "main" and created["head"]["sha"] == head


def test_agent_creates_one_pr_for_reviewed_commits_against_catalog_trunk(feature):
    root = feature.parent
    set_prs(root, "example/library", dict(pr("main"), state="closed"))
    (root / "example/library.json").write_text('{"default_branch":"other"}')
    commit_file(feature, "first", "one")
    head = commit_file(feature, "second", "two")
    review_implementation(feature)
    result = flow(feature, "agent", "commit-and-publish")
    assert remote_branches(root / "library.git")["feature"] == head
    row = json.loads((root / "example/library.prs").read_text().splitlines()[-1])
    assert row["head"] == {"ref": "feature", "sha": head, "repo": {"full_name": "example/library"}}
    assert row["base"]["ref"] == "main" and not row["draft"]
    assert row["title"] == "Update second" and row["body"] == "- Update second\n- Update first"
    assert "created PR #42 https://github.com/example/library/pull/42" in result.stdout
    retry = flow(feature, "agent", "commit-and-publish")
    assert "existing PR #42 https://github.com/example/library/pull/42" in retry.stdout
    assert (root / "attempts").read_text().splitlines() == ["example/library"]
    assert (root / "transport-events").read_text().count("git-receive-pack") == 1


@pytest.mark.parametrize("error", ["connection reset", "HTTP 422: pull request already exists"])
def test_uncertain_create_reconciles_without_duplicate(feature, monkeypatch, error):
    monkeypatch.setenv("TEST_PR_FAILURE", error)
    commit_file(feature, "change", "one")
    review_implementation(feature)
    for _ in range(2):
        result = flow(feature, "agent", "commit-and-publish")
        assert "existing PR #42" in result.stdout
    assert (feature.parent / "attempts").read_text().splitlines() == ["example/library"]


def test_uncertain_create_warns_if_recovered_pr_head_advanced(feature, monkeypatch):
    monkeypatch.setenv("TEST_PR_FAILURE", "connection reset")
    monkeypatch.setenv("TEST_PR_HEAD", "b" * 40)
    published = commit_file(feature, "change", "reviewed")
    review_implementation(feature)
    result = flow(feature, "agent", "commit-and-publish")
    assert remote_branches(feature.parent / "library.git")["feature"] == published
    assert "PR #42" not in result.stdout
    assert "Warning:" in result.stderr and "head" in result.stderr and "Retry" in result.stderr
    retry = flow(feature, "agent", "commit-and-publish")
    assert "PR #42" not in retry.stdout and "head" in retry.stderr
    assert (feature.parent / "attempts").read_text().splitlines() == ["example/library"]


@pytest.fixture
def publication_reviewer(workspace_root):
    provider = StructuredReviewProvider(workspace_root.parent / "test-publication-review")
    workspace_provider(provider, "documentation:api")
    return provider


def test_pr_only_for_changed_content_in_reviewed_workspace(workspace_root, monkeypatch, publication_reviewer):
    root = Path(create_workspace(workspace_root)["path"])
    world = workspace_root.parent
    enable_transport(world, ("library", "api"), monkeypatch)
    git(root / "library", "commit", "--allow-empty", "-m", "No tree change")
    commit_file(root / "api", "tracked", "new work")
    review_implementation(root, provider=publication_reviewer)
    result = flow(root, "agent", "commit-and-publish")
    assert "example/library feature/feature-work: no changes against main, skipping PR" in result.stdout
    assert "example/api feature/feature-work: created PR #42" in result.stdout
    assert (world / "attempts").read_text().splitlines() == ["example/api"]
    assert "feature/feature-work" not in remote_branches(world / "infra.git")


def test_pr_denial_preserves_workspace_pushes_and_allows_retry(workspace_root, monkeypatch, publication_reviewer):
    root = Path(create_workspace(workspace_root)["path"])
    world = workspace_root.parent
    enable_transport(world, ("library", "api"), monkeypatch)
    for member in ("library", "api"):
        commit_file(root / member, "tracked", "new work")
    publication_reviewer.complete_documentation(evidence=inspection("documentation:library", "documentation:api"))
    contract = review_implementation(root, provider=publication_reviewer)
    with monkeypatch.context() as denied:
        denied.setenv("TEST_DENY_PR", "example/library")
        result = flow(world, "agent", "--workspace", "feature-work", "commit-and-publish")
    assert "example/library feature/feature-work" in result.stderr
    assert "Retry the same command with all original options" in result.stderr and "--workspace" in result.stderr
    assert "example/api feature/feature-work: created PR #42" in result.stdout
    activity = contract.with_name("WORKBOOK.md").read_text()
    assert result.stderr.strip() in activity
    assert "created PR #42 https://github.com/example/api/pull/42" in activity
    for member in ("library", "api"):
        assert remote_branches(world / f"{member}.git")["feature/feature-work"] == git(
            root / member, "rev-parse", "HEAD"
        )
    contract.write_text("Updated publication objective")
    blocked = flow(root, "agent", "commit-and-publish", ok=False)
    assert "review required" in blocked.stderr
    assert (world / "attempts").read_text().splitlines() == ["example/library", "example/api"]
    assert (world / "transport-events").read_text().count("git-receive-pack") == 2
    review_implementation(root, provider=publication_reviewer)
    retry = flow(root, "agent", "commit-and-publish")
    assert "example/library feature/feature-work: created PR #42" in retry.stdout
    assert "example/api feature/feature-work: existing PR #42" in retry.stdout
    assert (world / "attempts").read_text().splitlines() == ["example/library", "example/api", "example/library"]
    assert (world / "transport-events").read_text().count("git-receive-pack") == 2


def test_no_pr_for_empty_member_catch_up_rejected_push_or_operator(feature):
    root = feature.parent
    flow(feature, "agent", "commit-and-publish")
    commit_file(feature, "change", "one")
    flow(feature, "agent", "catch-up")
    hook = root / "library.git/hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    flow(feature, "agent", "commit-and-publish", ok=False)
    hook.unlink()
    flow(feature, "commit-and-publish")
    assert not (root / "attempts").exists()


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
    assert not (root / "attempts").exists()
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
        assert not (root / "attempts").exists()
        flow(feature, *mark, "--target", str(current / "CHANGE.md"))
        assert "created PR #42" in flow(feature, *publish).stdout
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


def activate_stealth(feature):
    from fakes import review_brief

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
        review_brief(feature, brief),
    )
    flow(feature, "agent", "implement", str(brief))
    paths = json.loads(flow(feature, "agent", "paths").stdout)
    contract = Path(paths["current"]) / "CHANGE.md"
    return ("--gate", "implementation-review", "--target", str(contract))


def test_stealth_commit_requires_fresh_review_of_new_head(feature):
    gate = activate_stealth(feature)
    (feature / "tracked").write_text("pending")
    mark = ("agent", "gate", "mark-clean", *gate, "--review-agent-id", "test-reviewer")
    flow(feature, *mark)
    assert "QUALITY_GATE_FRESH" in flow(feature, "agent", "gate", "status", *gate).stdout
    before = git(feature, "rev-parse", "HEAD")
    result = flow(feature, "agent", "commit-and-publish", ok=False)
    assert "review required" in result.stderr and git(feature, "rev-parse", "HEAD") != before
    assert "feature" not in remote_branches(feature.parent / "library.git")
    assert not (feature.parent / "attempts").exists()
    flow(feature, *mark)
    assert "created PR #42" in flow(feature, "agent", "commit-and-publish").stdout


def test_stale_review_skips_already_published_empty_commit(feature):
    gate = activate_stealth(feature)
    flow(feature, "agent", "gate", "mark-clean", *gate, "--review-agent-id", "test-reviewer")
    git(feature, "commit", "--allow-empty", "-m", "Same tree")
    git(feature, "push", "origin", "feature")
    assert "QUALITY_GATE_REQUIRED" in flow(feature, "agent", "gate", "status", *gate).stdout
    result = flow(feature, "agent", "commit-and-publish")
    assert "skipping PR" in result.stdout and "Warning:" not in result.stderr
    assert not (feature.parent / "attempts").exists()


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_fast_forward_invalidates_stealth_gate(feature, entry):
    root = feature.parent
    gate = activate_stealth(feature)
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
    assert "review required" in flow(feature, "agent", "commit-and-publish", ok=False).stderr
    assert not (root / "attempts").exists()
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
    mark_ready(root, "implementation-review", contract)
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


@pytest.mark.parametrize(
    "failure",
    [
        "needs work",
        "receipt reset",
        "rejected output",
        "launch",
        "exit",
        "interrupted",
        "timeout",
        "blocked",
        "incomplete",
        "malformed",
        "missing-id",
    ],
)
def test_failed_workspace_rerun_blocks_finish_and_publication(
    failure: str, workspace_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(create_workspace(workspace_root)["path"])
    enable_transport(workspace_root.parent, ("library", "api"), monkeypatch)
    brief = public_api_workspace_brief(root)
    mark_ready(root, "brief-review", brief)
    flow(root, "agent", "implement", "0001")
    target = Path(json.loads(flow(root, "agent", "current").stdout)["brief_path"])
    git(root / "api", "commit", "--allow-empty", "-m", "Pending change")
    mark_ready(root, "implementation-review", target, managed=True)
    provider = StructuredReviewProvider(workspace_root.parent / "failed-review")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    workspace_provider(provider, completion={"workbook": "incomplete", "delivery": []})
    assert implementation_gate(root, target)["state"] == "QUALITY_GATE_FRESH"
    if failure == "rejected output":
        source = root / "api" / "tracked"
        original = source.read_bytes()
        result = flow(root, "agent", "review", "implementation", "--target", str(target), "-o", str(source), ok=False)
        assert "outside the source checkout" in result.stderr
        assert source.read_bytes() == original and not provider.calls.exists()
    elif failure == "receipt reset":
        receipt = Path(json.loads(flow(root, "agent", "paths").stdout)["gates"]).parent / "documentation-pass.json"
        previous = receipt.read_bytes()
        receipt.unlink()
        receipt.mkdir()
        result = flow(root, "agent", "review", "implementation", ok=False)
        assert "documentation-pass.json" in result.stderr
        assert not provider.calls.exists()
        receipt.rmdir()
        receipt.write_bytes(previous)
    else:
        fail_api_assignment(provider, failure)
        completed = failure in {"needs work", "blocked", "incomplete"}
        with monkeypatch.context() as environment:
            if failure == "launch":
                (provider.directory / "codex").unlink()
                environment.setenv(
                    "PATH",
                    str(provider.directory) + ":/usr/bin:/bin:" + str(Path(shutil.which("agent-flow") or "").parent),
                )
            result = flow(root, "agent", "review", "implementation", ok=completed)
        if completed:
            assert result.stdout.strip().endswith("needs work" if failure == "needs work" else "blocked")
        else:
            assert "member api failed" in result.stderr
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
    assert "fresh implementation review" in flow(root, "finish", ok=False).stderr
    failed = flow(root, "agent", "commit-and-publish", ok=False)
    assert "review required" in failed.stderr + failed.stdout
