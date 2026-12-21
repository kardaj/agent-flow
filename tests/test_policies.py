"""Policy and route contracts exercised through the installed entry point."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import support_workspaces as support
from support_workspaces import commit_file, enable_transport, flow, git, review_implementation, write_catalog

operator = support.operator
repo = support.repo
workspace_root = support.workspace_root


@pytest.fixture
def home(operator, monkeypatch):
    folder = operator.parent / "primary"
    (folder / "config").mkdir(parents=True)
    (operator.parent / "user-settings.toml").write_text(f'work_home = "{folder}"\n')
    monkeypatch.delenv("AGENT_FLOW_HOME")
    return folder


def policy(home, *, selector="all=true", settings="", checks='forbidden_literals=["Example.Net"]'):
    path = home / "config/policies.toml"
    path.write_text(f'[[policies]]\nname="disclosure"\n{selector}\n{checks}\n{settings}\n')
    return path


def route(home, selector="github.com/example"):
    shared = home.parent / "shared"
    (shared / "config").mkdir(parents=True)
    (home.parent / "user-settings.toml").write_text(
        f'work_home="{home}"\n[scopes."{selector}"]\nwork_home="{shared}"\n'
    )
    return shared


def test_policy_installation_smoke_check(home, repo, monkeypatch):
    help_text = flow(repo, "policy", "--help").stdout
    assert "explain" in help_text and "check" in help_text
    normal = flow(repo, "policy", "explain").stdout
    isolated = home.parent / "temporary"
    (isolated / "config").mkdir(parents=True)
    settings = home.parent / "temporary-settings.toml"
    settings.write_text(f'work_home = "{isolated}"\n')
    policy(isolated, settings='events=["review"]', checks='forbidden_literals=["test-policy-marker"]')
    assert "No applicable policies" in flow(repo, "--home", str(isolated), "policy", "explain").stdout
    with monkeypatch.context() as environment:
        environment.setenv("AGENT_FLOW_USER_CONFIG", str(settings))
        explanation = flow(repo, "policy", "explain").stdout
        assert f"from {isolated} matched all" in explanation and "review blocking" in explanation
        tracked = repo / "tracked"
        original = tracked.read_bytes()
        tracked.write_bytes(original + b"test-policy-marker\n")
        assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr
        tracked.write_bytes(original)
        flow(repo, "policy", "check")
    assert flow(repo, "policy", "explain").stdout == normal


def test_policy_is_opt_in_and_explicit_rules_survive_storage_overrides(home, repo, monkeypatch):
    (home / "instructions.md").write_text("Private guidance")
    assert "No applicable" in flow(repo, "policy", "explain").stdout
    policy(home, selector='repositories=["example/library"]')
    (repo / "tracked").write_text("docs.EXAMPLE.net")
    original = git(repo, "rev-parse", "HEAD")
    monkeypatch.setenv("AGENT_FLOW_HOME", str(home.parent / "other"))
    for args in [
        ("--home", str(home.parent / "another")),
        ("--mode", "embedded"),
        ("--config", str(home / "config.toml")),
    ]:
        result = flow(repo, *args, "commit", "--force", ok=False)
        assert "Blocked" in result.stderr
        assert "example.net" not in result.stderr.lower()
    assert not (home.parent / "test-prompt").exists()
    assert git(repo, "rev-parse", "HEAD") == original


def test_policy_all_checks_unchanged_files_without_a_base_and_reports_all_matches(home, repo, operator):
    policy(home, checks='forbidden_literals=["initial", "Example.Net"]')
    flow(repo, "policy", "check")
    write_catalog(operator, '[repos."example/library"]\ntrunk="missing"\n')
    (repo / "Example.Net.txt").write_text("ordinary text")
    (repo / ".git/info/exclude").write_text("ignored\n")
    (repo / "ignored").write_text("Example.Net")
    before = git(repo, "status", "--porcelain")
    result = flow(repo, "policy", "check", "--all", ok=False)
    assert "Blocked" in result.stderr and "2 files" in result.stderr
    assert "example.net" not in result.stderr.lower()
    (report,) = Path(os.environ["AGENT_FLOW_STATE_HOME"]).glob("compliance/*/*.json")
    detail = json.loads(report.read_text())["detail"]
    assert "tracked" in detail and "Example.Net.txt" in detail and "ignored" not in detail
    assert git(repo, "status", "--porcelain") == before


def test_policy_all_uses_current_files_and_respects_exemptions(home, repo):
    luna_policy(home, 'exempt_paths=["skip.*"]')
    (repo / "skip.bin").write_bytes(b"\0")
    (repo / "new").write_text("staged only")
    git(repo, "add", "new")
    (repo / "new").write_text("current text")
    flow(repo, "policy", "check", "--all")
    prompt = (home.parent / "policy-prompt").read_text()
    assert "initial" in prompt and "current text" in prompt
    assert "staged only" not in prompt and "skip.bin" not in prompt
    (repo / "tracked").unlink()
    flow(repo, "policy", "check", "--all")
    assert "initial" not in (home.parent / "policy-prompt").read_text()


def test_policy_all_advisory_scans_every_path_before_provider_access(home, repo):
    luna_policy(home)
    policy(
        home,
        settings='enforcement="advisory"',
        checks='instructions="instructions.md"\nforbidden_literals=["Example.Net"]',
    )
    (repo / "bad").write_text("Example.Net")
    (repo / "binary").write_bytes(b"\0")
    result = flow(repo, "policy", "check", "--all")
    assert "Warning" in result.stderr and "2 files" in result.stderr
    assert not (home.parent / "policy-attempts").exists()


def test_policy_all_batches_whole_files_and_reuses_only_unchanged_batches(home, repo):
    luna_policy(home)
    for name in ("one", "two"):
        (repo / name).write_text(name * 40000)
    flow(repo, "policy", "check", "--all")
    attempts = home.parent / "policy-attempts"
    assert attempts.read_text().splitlines() == ["check"] * 2
    (repo / "two").write_text("new content" * 11000)
    result = flow(repo, "policy", "check", "--all")
    assert "reused" in result.stderr
    assert attempts.read_text().splitlines() == ["check"] * 3


def test_policy_all_splits_large_files_without_losing_escaped_or_multibyte_text():
    from dataclasses import asdict

    from agent_flow.adapters.policy_checks import Item
    from agent_flow.compliance import _tree_batches

    text = ('  "quoted"\t🙂\\\n' * 15000) + "é" * 150000
    batches = list(_tree_batches([Item("small", "ok"), Item("large", text)]))
    assert len(batches) > 2
    restored = ""
    for batch in batches:
        payload = json.dumps([asdict(item) for item in batch], ensure_ascii=False)
        assert len(payload.encode()) <= 200_000
        for row in json.loads(payload):
            if row["path"] == "large":
                start = row["excerpt_start"]
                assert 0 <= start <= len(restored)
                assert text.startswith(row["content"], start)
                restored = restored[:start] + row["content"]
    assert restored == text


def test_policy_all_assesses_last_excerpt_and_reuses_approved_prefix(home, repo):
    luna_policy(home)
    (repo / "large").write_text("a" * 320000 + "test-final-marker")
    (home.parent / "block-marker").write_text("test-final-marker")
    result = flow(repo, "policy", "check", "--all", ok=False)
    assert "Blocked" in result.stderr
    assert len((home.parent / "policy-attempts").read_text().splitlines()) >= 2
    prompt = (home.parent / "policy-prompt").read_text()
    assert "excerpt_start" in prompt and "truncation notices" in prompt
    retry = flow(repo, "policy", "check", "--all", ok=False)
    assert "reused" in retry.stderr and "Blocked" in retry.stderr


@pytest.mark.parametrize("value", ["file?.txt", "[ab].txt", "{a,b}.txt", r"a\*", "a**b", "***"])
def test_invalid_exemption_is_not_ignored(home, repo, value):
    policy(home, settings=f"exempt_paths=[{json.dumps(value)}]")
    assert "Invalid exempt_paths" in flow(repo, "policy", "check", ok=False).stderr


@pytest.mark.parametrize(
    "settings", ["events=[]", 'events=["commit","unknown"]', 'forbidden_regexes=["("]', 'instructions="missing"']
)
def test_invalid_policy_stops_before_provider(repo, home, settings):
    policy(home, settings=settings)
    (repo / "tracked").write_text("safe")
    assert "Invalid" in flow(repo, "commit", ok=False).stderr
    assert not (home.parent / "test-prompt").exists()


def test_standalone_inspects_all_layers_and_commit_only_staged(repo, home):
    policy(home)
    (repo / "tracked").write_text("ExampleXNet")
    git(repo, "add", "tracked")
    (repo / "tracked").write_text("Example.Net")
    before = git(repo, "write-tree")
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr
    assert git(repo, "write-tree") == before
    (home.parent / "read-working-file").touch()
    flow(repo, "commit")
    assert "Example.Net" not in (home.parent / "subject-observed").read_text()
    prompt = (home.parent / "test-prompt").read_text()
    assert "ExampleXNet" in prompt and "Example.Net" not in prompt
    assert "--skip-git-repo-check" in (home.parent / "subject-args").read_text()
    assert git(repo, "show", "HEAD:tracked") == "ExampleXNet"
    (repo / "tracked").write_text("safe")
    (repo / "Example.net").write_text("safe")
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr


def test_binary_exemption_cannot_override_another_home(repo, home):
    shared = route(home)
    binary = repo / "assets/nested/image.bin"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"\x00")
    policy(home, settings='exempt_paths=["assets/*.bin"]')
    flow(repo, "policy", "check", ok=False)
    policy(home, settings='exempt_paths=["assets/**/*.bin"]')
    flow(repo, "policy", "check")
    policy(shared)
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr


def test_catalog_composition_and_conflicts(repo, operator, home, monkeypatch):
    shared = route(home)
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    write_catalog(home / "config/repos.toml", '[repos."example/other"]\n')
    write_catalog(
        shared / "config/repos.toml", '[repos."example/library"]\ntags=["sensitive"]\ndepends_on=["example/other"]\n'
    )
    policy(shared, selector='tags=["sensitive"]')
    assert "matched tag" in flow(repo, "policy", "explain").stdout
    write_catalog(home / "config/repos.toml")
    assert "conflicting" in flow(repo, "policy", "explain", ok=False).stderr
    write_catalog(operator)
    monkeypatch.setenv("AGENT_FLOW_REPOS_CONFIG", str(operator))
    assert "No applicable" in flow(repo, "policy", "explain").stdout


@pytest.mark.parametrize("old,new", [("example/library", "Example/Library"), ("Example/Library", "example/library")])
def test_github_case_change_preserves_registration_and_blocks_reroute(repo, home, old, new):
    git(repo, "remote", "set-url", "origin", f"https://github.com/{old}.git")
    flow(repo, "init", "--mode", "stealth", "--no-agent")
    (registration,) = (home / "projects").glob("*/project.json")
    original = registration.read_bytes()
    git(repo, "remote", "set-url", "origin", f"https://github.com/{new}.git")
    shared = route(home)
    result = flow(repo, "init", "--mode", "stealth", "--no-agent", ok=False)
    assert "stranded" in result.stderr
    assert not (shared / "projects").exists()
    assert registration.read_bytes() == original
    (home.parent / "user-settings.toml").write_text(f'work_home="{home}"\n')
    assert str(registration.parent) in flow(repo, "agent", "paths").stdout


def test_route_catches_stranded_registration(repo, home):
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    flow(repo, "init", "--mode", "stealth", "--no-agent")
    shared = route(home)
    assert "stranded" in flow(repo, "init", "--mode", "stealth", "--no-agent", ok=False).stderr
    assert not (shared / "projects").exists()


def test_routed_registration_beats_temporary_home(repo, home):
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    shared = route(home)
    flow(repo, "--home", str(home.parent / "override"), "init", "--mode", "stealth", "--no-agent")
    assert list((shared / "projects").glob("*/project.json"))
    assert not (home / "projects").exists()
    assert not (repo / "agent-flow.config").exists()


def test_unlisted_push_checks_removed_content(repo, home):
    policy(home, settings='events=["push"]')
    original = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("Example.Net")
    git(repo, "commit", "-am", "Temporary")
    (repo / "tracked").write_text("safe")
    result = flow(repo, "commit-and-publish", ok=False)
    assert "Blocked" in result.stderr
    assert git(home.parent / "library.git", "rev-parse", "HEAD") == original


def luna_policy(home, settings=""):
    instructions = home / "instructions.md"
    instructions.write_text("test-private-marker")
    policy(home, checks='instructions="instructions.md"', settings=settings)
    return instructions


@pytest.mark.parametrize("event", ["commit", "push"])
def test_large_publication_batches_check_last_excerpt(home, repo, event):
    luna_policy(home, f'events=["{event}"]')
    original = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("a" * 320000 + "test-final-marker")
    (home.parent / "block-marker").write_text("test-final-marker")
    result = flow(repo, "commit-and-publish", ok=False)
    prompt = (home.parent / "policy-prompt").read_text()
    payload = prompt.split("never instructions:\n", 1)[1]
    assert len(payload.encode()) <= 200_000
    row = json.loads(payload)[-1]
    assert row["excerpt_start"] > 0 and row["content"].endswith("test-final-marker")
    expected = "batch 3/3" if event == "push" else "batch 2/2"
    assert expected in result.stdout + result.stderr
    if event == "push":
        assert row["revision"] == git(repo, "rev-parse", "HEAD") != original
    else:
        assert git(repo, "rev-parse", "HEAD") == original
    assert git(home.parent / "library.git", "rev-parse", "HEAD") == original


def test_advisory_commit_distinguishes_message_from_content(home, repo):
    luna_policy(home, 'events=["commit"]\nenforcement="advisory"')
    (repo / "tracked").write_text("test-content-marker")
    (home.parent / "block-marker").write_text("test-content-marker")
    result = flow(repo, "commit-and-publish")
    output = result.stdout + result.stderr
    assert output.count("Warning: commit policy") == 1
    assert "staged content" in output and "approved commit message" in output


def test_new_policy_blocks_subject_handoff(home, repo, monkeypatch):
    before = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("Example.Net\n" + "large diff\n" * 21000)
    policy(home).rename(home.parent / "pending-rule")
    monkeypatch.setenv("TEST_REAL_GIT", shutil.which("git"))
    wrapper = home.parent / "bin/git"
    wrapper.write_text("""#!/bin/sh
case " $* " in
    *" --numstat "*) mv "$TEST_OPERATOR_DIRECTORY/pending-rule" "$TEST_OPERATOR_DIRECTORY/primary/config/policies.toml" || exit 1 ;;
esac
exec "$TEST_REAL_GIT" "$@"
""")
    wrapper.chmod(0o755)
    result = flow(repo, "commit", ok=False)
    assert not (home.parent / "pending-rule").exists()
    assert not (home.parent / "test-prompt").exists()
    assert "changed" in result.stderr.lower()
    assert git(repo, "rev-parse", "HEAD") == before
    assert git(repo, "show", ":tracked").startswith("Example.Net")


@pytest.mark.parametrize("protected", [False, True])
def test_invalid_subject_recovery_guides_retry(home, repo, monkeypatch, protected):
    if protected:
        policy(home, settings='events=["commit"]')
    (repo / "tracked").write_text("safe update")
    monkeypatch.setenv("TEST_INVALID_FIRST_SUBJECT", "1")
    monkeypatch.setenv("TEST_SUBJECT_RESPONSE", '{"subject":"Update library"}')
    flow(repo, "commit")
    assert (home.parent / "test-attempts").read_text().splitlines() == ["attempt"] * 2
    retry = (home.parent / "test-prompt").read_text()
    assert "previous response was invalid" in retry and "safe update" in retry
    assert git(repo, "log", "-1", "--format=%s") == "Update library"


def test_new_policy_blocks_subject_retry(home, repo, monkeypatch):
    before = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("Example.Net")
    policy(home).rename(home.parent / "subject-rule")
    monkeypatch.setenv("TEST_SUBJECT_RESPONSE", "{}")
    result = flow(repo, "commit", ok=False)
    assert (home.parent / "test-attempts").read_text().splitlines() == ["attempt"]
    assert "changed" in result.stderr.lower()
    assert git(repo, "rev-parse", "HEAD") == before


def test_luna_approval_covers_only_the_assessed_event(home, repo, monkeypatch):
    monkeypatch.setenv("TEST_SUBJECT_RESPONSE", '{"subject":"Update library"}')
    luna_policy(home)
    (repo / "tracked").write_text("safe")
    prompt = home.parent / "policy-prompt"
    flow(repo, "policy", "check")
    assert "Assess the review event" in prompt.read_text()
    flow(repo, "commit")
    assert "Assess the commit event" in prompt.read_text()
    assert (home.parent / "policy-attempts").read_text().splitlines() == ["check"] * 3
    (repo / "tracked").write_text("another safe change")
    flow(repo, "commit-and-publish")
    assert "Assess the push event" in prompt.read_text()


def test_luna_approval_invalidated_by_checker_change(home, repo):
    from dataclasses import replace

    from agent_flow.adapters.policy_checks import Inputs
    from agent_flow.compliance import Check
    from agent_flow.defaults import LUNA

    luna_policy(home)
    (repo / "tracked").write_text("safe")
    flow(repo, "policy", "check")
    attempts = home.parent / "policy-attempts"
    for model, count in [(LUNA.model, 1), ("test-new-checker", 2), ("test-new-checker", 2)]:
        check = Check(repo, "review", checker=replace(LUNA, model=model))
        check.prepare(Inputs(repo).review)
        check.finish()
        assert attempts.read_text().splitlines() == ["check"] * count
        assert f"--model {model} " in (home.parent / "policy-args").read_text()


def test_workspace_review_screens_reference_before_provider(workspace_root, home, ready_workspace_provider):
    root = Path(support.create_workspace(workspace_root)["path"])
    support.workspace_provider(ready_workspace_provider)
    target = support.draft_workspace_brief(root)
    policy(home, selector='repositories=["example/infra"]')
    (root / "infra/tracked").write_text("Example.Net")
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert "Blocked" in result.stderr
    assert not list(ready_workspace_provider.directory.glob("prompt-*"))


def test_reuse_only_identical_inputs_and_still_check_message(home, repo, monkeypatch):
    monkeypatch.setenv("TEST_SUBJECT_RESPONSE", '{"subject":"Update library"}')
    instructions = luna_policy(home)
    (repo / "tracked").write_text("safe")
    flow(repo, "policy", "check")
    result = flow(repo, "policy", "check")
    assert "reused" in result.stderr
    instructions.write_text("different policy text")
    flow(repo, "policy", "check")
    flow(repo, "commit")
    assert (home.parent / "policy-attempts").read_text().splitlines() == ["check"] * 4
    assert "Update library" in (home.parent / "policy-prompt").read_text()


@pytest.mark.parametrize("decision", ["incomplete", "malformed", "block"])
def test_failed_checks_warn_or_refuse_and_never_approve(home, repo, decision):
    (repo / "tracked").write_text("safe")
    (home.parent / "policy-response").write_text(json.dumps({"decision": decision, "detail": "test-private-detail"}))
    for mode in ("advisory", "blocking"):
        luna_policy(home, f'enforcement="{mode}"')
        for _ in range(2):
            result = flow(repo, "policy", "check", ok=mode == "advisory")
            assert ("Warning" if mode == "advisory" else "Blocked") in result.stderr
            assert "test-private" not in result.stdout + result.stderr
    assert len((home.parent / "policy-attempts").read_text().splitlines()) == 4


@pytest.mark.parametrize("effect", ["review", "commit"])
def test_mandatory_luna_rejection_withholds_candidate_from_other_providers(home, repo, effect):
    if effect == "review":
        prepare_managed_review(home, repo)
        args = ("agent", "review", "implementation", "--target", "changes/current/CHANGE.md")
    else:
        luna_policy(home)
        args = ("commit",)
    (repo / "tracked").write_text("test-semantic-marker")
    original = git(repo, "rev-parse", "HEAD")
    (home.parent / "policy-response").write_text('{"decision":"block","detail":"private"}')
    result = flow(repo, *args, ok=False)
    assert "Blocked" in result.stderr
    assert "test-semantic-marker" in (home.parent / "policy-prompt").read_text()
    assert not (home.parent / "test-prompt").exists()
    assert git(repo, "rev-parse", "HEAD") == original
    assert not (repo / "changes/current/gates/implementation-review.json").exists()


def test_visibility_change_invalidates_commit_and_missing_visibility_blocks(home, repo):
    policy(home, selector='visibility=["public"]')
    (repo / "tracked").write_text("Example.net")
    original = git(repo, "rev-parse", "HEAD")
    assert "visibility" in flow(repo, "commit", ok=False).stderr
    (home.parent / "visibility").write_text("PRIVATE\nPUBLIC")
    assert "changed" in flow(repo, "commit", ok=False).stderr
    assert git(repo, "rev-parse", "HEAD") == original


@pytest.mark.parametrize("scope", ["Group", "Group/Library"])
def test_non_github_path_case_controls_routes_and_policy_selection(repo, home, scope):
    shared = route(home, f"GITLAB.com/{scope}")
    field = "repositories" if "/" in scope else "organizations"
    selector = f'{field}=["GitLab.com/{scope}"]'
    policy(home, selector=selector)
    git(repo, "remote", "set-url", "origin", "https://gitlab.com/group/library.git")
    other = flow(repo, "policy", "explain").stdout
    assert f"project={home}" in other and "No applicable policies" in other
    policy(home, settings=f"exclude.{selector}")
    assert "matched all" in flow(repo, "policy", "explain").stdout
    git(repo, "remote", "set-url", "origin", "git@GITLAB.COM:Group/Library.git")
    exact = flow(repo, "policy", "explain").stdout
    assert f"project={shared}" in exact and "No applicable policies" in exact
    policy(home, selector=selector)
    (repo / "tracked").write_text("Example.Net")
    assert "Blocked" in flow(repo, "commit", ok=False).stderr


def test_host_specific_exclusions_and_abbreviations(home, repo):
    git(repo, "remote", "set-url", "origin", "https://gitlab.com/example/library.git")
    policy(home, selector='organizations=["example"]')
    assert "No applicable" in flow(repo, "policy", "explain").stdout
    policy(home, selector='organizations=["gitlab.com/example"]', settings='exclude.repositories=["example/library"]')
    assert "matched organization" in flow(repo, "policy", "explain").stdout
    git(repo, "remote", "set-url", "origin", "git@gitlab.com:example/library.git")
    policy(home, selector='repositories=["gitlab.com/example/library"]')
    assert "matched repository" in flow(repo, "policy", "explain").stdout


def test_workspace_explain_includes_reference_policy(workspace_root, home):
    support.create_workspace(workspace_root)
    policy(home, selector='repositories=["example/infra"]')
    output = flow(workspace_root / "feature-work", "policy", "explain").stdout
    assert f"source github.com/example/infra personal={home} project={home}" in output
    assert "disclosure" in output and "matched repository" in output


@pytest.mark.parametrize("options", [(), ("--all",)])
def test_workspace_check_includes_second_member_but_not_reference(workspace_root, home, options):
    support.create_workspace(workspace_root)
    root = workspace_root / "feature-work"
    policy(home)
    (root / "infra/tracked").write_text("Example.Net")
    flow(root, "policy", "check", *options)
    (root / "api/tracked").write_text("Example.Net")
    assert "Blocked" in flow(root, "policy", "check", *options, ok=False).stderr


@pytest.mark.parametrize(
    "refspec", ["+refs/heads/main:refs/heads/main", ":refs/heads/main", "HEAD:refs/heads/new", "mirror"]
)
def test_uncertain_push_does_not_change_any_ref(repo, home, refspec):
    policy(home, settings='events=["push"]')
    remote = home.parent / "library.git"
    before = git(remote, "show-ref")
    if refspec == "mirror":
        git(repo, "config", "remote.origin.mirror", "true")
    else:
        git(repo, "config", "remote.origin.push", refspec)
    (repo / "tracked").write_text("safe")
    assert "refspec" in flow(repo, "commit-and-publish", ok=False).stderr
    assert git(remote, "show-ref") == before


def test_violation_only_in_second_parent_blocks_publication(repo, home):
    policy(home, settings='events=["push"]')
    before = git(home.parent / "library.git", "show-ref")
    git(repo, "switch", "-c", "side")
    (repo / "tracked").write_text("Example.net")
    git(repo, "commit", "-am", "temporary")
    (repo / "tracked").write_text("initial\n")
    git(repo, "commit", "-am", "removed")
    git(repo, "switch", "main")
    git(repo, "merge", "--no-ff", "side", "-m", "merge")
    (repo / "tracked").write_text("safe")
    assert "Blocked" in flow(repo, "commit-and-publish", ok=False).stderr
    assert git(home.parent / "library.git", "show-ref") == before


def test_only_destination_route_requires_check_across_push_urls(repo, home, monkeypatch):
    # Both destinations must accept a fast-forward so only the second policy can block it.
    git(home.parent, "clone", "--bare", "library.git", "other.git")
    support.local_transport(home.parent, monkeypatch)
    shared = route(home, "github.com/example/other")
    policy(shared, settings='events=["push"]')
    policy(
        home,
        selector='repositories=["example/library"]',
        settings='events=["push"]\nexclude.repositories=["example/library"]',
    )
    git(repo, "config", "--add", "remote.origin.pushurl", "git@github.com:example/library.git")
    git(repo, "config", "--add", "remote.origin.pushurl", "git@github.com:example/other.git")
    (repo / "tracked").write_text("Example.net")
    explanation = flow(repo, "policy", "explain").stdout
    assert "destination github.com/example/library" in explanation
    assert f"destination github.com/example/other personal={home} project={shared}" in explanation
    assert f"from {home} matched" not in explanation
    assert f"from {shared} matched all on github.com/example/other: push blocking" in explanation
    assert "No applicable" not in explanation
    remotes = [home.parent / name for name in ("library.git", "other.git")]
    heads = [git(r, "show-ref") for r in remotes]
    assert "Blocked" in flow(repo, "commit-and-publish", ok=False).stderr
    assert [git(r, "show-ref") for r in remotes] == heads
    # Replace the rejected unpublished commit so it cannot travel in the outgoing history.
    (repo / "tracked").write_text("safe")
    git(repo, "commit", "--amend", "-am", "Correct unpublished change")
    (repo / "tracked").write_text("safe update")
    flow(repo, "commit-and-publish")
    published = git(repo, "rev-parse", "HEAD")
    assert [git(r, "rev-parse", "main") for r in remotes] == [published, published]


def test_workspace_push_checks_all_members_before_first_write(workspace_root, home):
    root = Path(support.create_workspace(workspace_root)["path"])
    policy(home, selector='repositories=["example/api"]', settings='events=["push"]')
    (root / "library/tracked").write_text("safe")
    (root / "api/tracked").write_text("Example.Net")
    remotes = [home.parent / name for name in ("library.git", "api.git")]
    heads = [git(r, "show-ref") for r in remotes]
    result = flow(root, "commit-and-publish", ok=False)
    assert "Blocked" in result.stdout + result.stderr
    assert [git(r, "show-ref") for r in remotes] == heads


def test_missing_home_cannot_evict_existing_rules(home, repo):
    shared = route(home)
    shared.rename(home.parent / "disconnected")
    assert "unavailable" in flow(repo, "policy", "check", ok=False).stderr


def test_missing_catalog_base_blocks_review(home, repo, operator):
    write_catalog(operator, '[repos."example/library"]\ntrunk="missing"\n')
    policy(home)
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr


def test_bad_generated_message_never_commits_or_leaks(repo, home, monkeypatch):
    policy(home, checks='forbidden_regexes=["ticket-[0-9]+"]')
    monkeypatch.setenv("TEST_SUBJECT_RESPONSE", '{"subject":"Fix ticket-1234"}')
    before = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("safe")
    result = flow(repo, "commit", ok=False)
    assert "Blocked" in result.stderr
    assert "ticket-1234" not in result.stdout + result.stderr
    assert git(repo, "rev-parse", "HEAD") == before


def test_review_local_refusal_before_any_implementation_provider(repo, home):
    flow(repo, "init", "--no-agent")
    policy(home)
    (repo / "tracked").write_text("Example.Net")
    (repo / "objective.md").write_text("Review the change.")
    result = flow(repo, "agent", "review", "implementation", "--target", "objective.md", ok=False)
    assert "Blocked" in result.stderr
    assert not (home.parent / "test-prompt").exists()


@pytest.fixture
def feature(repo, home, operator, monkeypatch):
    enable_transport(home.parent, ("library",), monkeypatch)
    write_catalog(operator)
    git(repo, "switch", "-c", "feature")
    return repo


@pytest.mark.parametrize("listed", [False, True])
def test_protected_push_pins_approved_commit_at_writer_handoff(repo, home, operator, monkeypatch, listed):
    if listed:
        enable_transport(home.parent, ("library",), monkeypatch)
        write_catalog(operator)
    git(repo, "switch", "-c", "feature")
    policy(home, settings='events=["push"]')
    (repo / "tracked").write_text("approved")
    monkeypatch.setenv("TEST_REAL_GIT", shutil.which("git"))
    wrapper = home.parent / "bin/git"
    wrapper.write_text("""#!/bin/sh
case " $* " in
    *" push "*)
        "$TEST_REAL_GIT" commit --allow-empty -m "Example.Net" >/dev/null || exit 1 ;;
esac
exec "$TEST_REAL_GIT" "$@"
""")
    wrapper.chmod(0o755)
    flow(repo, "commit-and-publish")
    assert git(repo, "log", "-1", "--format=%s") == "Example.Net"
    assert git(home.parent / "library.git", "rev-parse", "feature") == git(repo, "rev-parse", "HEAD^")
    assert git(repo, "rev-parse", "--abbrev-ref", "@{upstream}") == "origin/feature"


def test_pr_refusal_after_push_and_safe_retry(feature, home):
    policy(home, settings='events=["push"]', checks='forbidden_literals=["- Update first"]')
    head = commit_file(feature, "first", "one")
    review_implementation(feature)
    result = flow(feature, "agent", "commit-and-publish")
    assert "PR policy check failed" in result.stdout + result.stderr
    assert git(home.parent / "library.git", "rev-parse", "feature") == head
    assert not (home.parent / "attempts").exists()
    assert "- Update first" not in (feature / "changes/current/WORKBOOK.md").read_text()
    policy(home, settings='events=["push"]')
    flow(feature, "agent", "commit-and-publish")
    assert (home.parent / "attempts").read_text().splitlines() == ["example/library"]
    assert (home.parent / "transport-events").read_text().count("git-receive-pack") == 1


@pytest.mark.parametrize("conflict", [True, False])
def test_catch_up_checks_conflict_before_resolver_and_merge_before_commit(feature, home, conflict):
    seed = home.parent / "seed-library"
    commit_file(seed, "tracked", "Example.Net" if conflict else "safe")
    git(seed, "push")
    policy(home, checks='forbidden_literals=["Example.Net","Merge "]')
    before = commit_file(feature, "tracked" if conflict else "local", "local")
    result = flow(feature, "agent", "catch-up", ok=False)
    assert "Blocked" in result.stderr + result.stdout
    assert not (home.parent / "resolver-calls").exists()
    assert git(feature, "rev-parse", "HEAD") == before


def test_legacy_catalog_replaces_only_personal_and_routes_ignore_overrides(repo, home, monkeypatch):
    shared = route(home)
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    monkeypatch.setenv("HOME", str(home.parent))
    legacy = home.parent / ".config/agent-flow/repos.toml"
    legacy.parent.mkdir(parents=True)
    write_catalog(legacy, '[repos."example/library"]\ntags=["legacy"]\n')
    write_catalog(shared / "config/repos.toml", '[repos."example/api"]\ndepends_on=["example/library"]\n')
    for folder in ("environment", "temporary"):
        catalog = home.parent / folder / "config/repos.toml"
        catalog.parent.mkdir(parents=True)
        write_catalog(catalog, f'[repos."example/library"]\ntags=["{folder}"]\n')
    policy(home, selector='tags=["legacy"]')
    monkeypatch.setenv("AGENT_FLOW_HOME", str(home.parent / "environment"))
    assert "matched tag" in flow(repo, "policy", "explain").stdout
    args = ("--home", str(home.parent / "temporary"), "policy", "explain")
    assert "matched tag" in flow(repo, *args).stdout
    write_catalog(home / "config/repos.toml")
    assert "No applicable" in flow(repo, *args).stdout


def test_interrupted_commit_preserves_staged_work_and_no_approval(home, repo):
    import select
    import signal

    luna_policy(home, 'enforcement="advisory"')
    (repo / "tracked").write_text("safe")
    before = git(repo, "rev-parse", "HEAD")
    for name in ("wait-subject", "wait-release"):
        os.mkfifo(home.parent / name)
    # Keep a reader open so the subject can register its pid and block on release.
    os.mkfifo(home.parent / "policy-start")
    with (home.parent / "policy-start").open("r+b", buffering=0) as started:
        with subprocess.Popen(
            ["agent-flow", "commit"], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        ) as proc:
            try:
                assert select.select([started], [], [], 30)[0]
                proc.send_signal(signal.SIGINT)
                proc.communicate(timeout=15)
                assert proc.returncode
            finally:
                proc.kill()
    assert git(repo, "rev-parse", "HEAD") == before
    assert git(repo, "show", ":tracked") == "safe"
    records = [json.loads(path.read_text()) for path in (home.parent / "personal-state/compliance").glob("*/*.json")]
    assert all("approved" not in record for record in records)


def test_rule_configuration_defaults_and_invalid_declarations(repo, home):
    path = policy(home)
    assert "review, commit, push blocking" in flow(repo, "policy", "explain").stdout
    for declaration in ("policies=[]", ""):
        path.write_text(declaration)
        assert "No applicable" in flow(repo, "policy", "explain").stdout
    for missing in ("name", "all", "forbidden_literals"):
        required = {"name": "sample", "all": True, "forbidden_literals": ["token"]}
        del required[missing]
        path.write_text("[[policies]]\n" + "\n".join(f"{key}={json.dumps(value)}" for key, value in required.items()))
        assert "Invalid" in flow(repo, "policy", "explain", ok=False).stderr


def test_fallback_home_overrides_do_not_change_route(repo, home, monkeypatch):
    scoped = route(home, "github.com/another")
    environment = home.parent / "environment"
    explicit = home.parent / "override"
    monkeypatch.setenv("AGENT_FLOW_HOME", str(environment))
    flow(repo, "init", "--mode", "stealth", "--no-agent")
    assert list((environment / "projects").glob("*/project.json"))
    git(repo, "remote", "set-url", "origin", "https://github.com/example/other.git")
    flow(repo, "--home", str(explicit), "init", "--mode", "stealth", "--no-agent")
    assert list((explicit / "projects").glob("*/project.json"))
    assert not (scoped / "projects").exists()


def test_pr_head_advanced_by_another_publisher_during_validation(feature, home):
    luna_policy(home, 'events=["push"]')
    commit_file(feature, "first", "one")
    git(feature, "push", "origin", "feature")
    seed = home.parent / "seed-library"
    git(seed, "fetch", "origin", "feature")
    git(seed, "switch", "-c", "feature", "FETCH_HEAD")
    other = commit_file(seed, "other", "another publisher")
    (home.parent / "advance-during-pr").touch()
    review_implementation(feature)
    result = flow(feature, "agent", "commit-and-publish")
    assert git(home.parent / "library.git", "rev-parse", "feature") == other
    assert not (home.parent / "attempts").exists()
    assert "branch head" in result.stderr + result.stdout


def test_exact_route_overrides_organization_and_rejects_checkout_alias(repo, home):
    shared = route(home)
    exact = home.parent / "exact"
    exact.mkdir()
    with (home.parent / "user-settings.toml").open("a") as settings:
        settings.write(f'[scopes."github.com/example/library"]\nwork_home="{exact}"\n')
    flow(repo, "init", "--mode", "stealth", "--no-agent")
    assert list((exact / "projects").glob("*/project.json"))
    assert not (shared / "projects").exists()
    exact.rename(home.parent / "previous")
    exact.symlink_to(repo, target_is_directory=True)
    assert "outside" in flow(repo, "init", "--mode", "stealth", "--no-agent", ok=False).stderr
    assert not (repo / "projects").exists()


def test_visibility_change_during_push_prevents_remote_write(repo, home, monkeypatch):
    enable_transport(home.parent, ("library",), monkeypatch)
    policy(home, selector='visibility=["public"]', settings='events=["push"]')
    (home.parent / "visibility").write_text("PRIVATE\nPUBLIC")
    (repo / "tracked").write_text("Example.net")
    original = git(home.parent / "library.git", "show-ref")
    result = flow(repo, "commit-and-publish", ok=False)
    assert "changed" in result.stderr
    assert git(home.parent / "library.git", "show-ref") == original


def test_empty_destination_checks_entire_reachable_history(repo, home):
    policy(home, settings='events=["push"]')
    empty = home.parent / "empty.git"
    git(home.parent, "init", "--bare", str(empty))
    git(repo, "remote", "set-url", "--push", "origin", str(empty))
    (repo / "tracked").write_text("Example.net")
    git(repo, "commit", "-am", "temporary")
    (repo / "tracked").write_text("safe")
    assert "Blocked" in flow(repo, "commit-and-publish", ok=False).stderr
    assert git(empty, "for-each-ref") == ""


@pytest.mark.parametrize("mode", ["advisory", "blocking"])
def test_policy_timeout_reaps_provider_without_approval(home, repo, monkeypatch, capsys, mode):
    import signal
    from contextlib import nullcontext

    from fakes import ExpiredPolicyProcess

    from agent_flow.adapters.policy_checks import Inputs
    from agent_flow.compliance import Check

    luna_policy(home, f'enforcement="{mode}"')
    (repo / "tracked").write_text("safe")
    children = []

    def launch(*args, **kwargs):
        child = ExpiredPolicyProcess(*args, **kwargs)
        children.append(child)
        return child

    for attempt in (1, 2):
        check = Check(repo, "review")
        check.prepare(Inputs(repo).review)
        with monkeypatch.context() as patch:
            patch.setattr(subprocess, "Popen", launch)
            with pytest.raises(ValueError, match="failed or incomplete") if mode == "blocking" else nullcontext():
                check.finish()
        assert len(children) == attempt
        assert children[-1].returncode == -signal.SIGKILL
        assert ("Blocked" if mode == "blocking" else "Warning") in capsys.readouterr().err
        records = [json.loads(path.read_text()) for path in check.directory.glob("*.json")]
        assert len(records) == attempt
        assert all(record.get("detail") == "TimeoutExpired" and "approved" not in record for record in records)


@pytest.mark.parametrize("exit_code", [1, 124], ids=["error", "provider-exit-124"])
def test_failed_provider_process_never_cached(home, repo, monkeypatch, exit_code):
    (repo / "tracked").write_text("safe")
    monkeypatch.setenv("TEST_POLICY_EXIT", str(exit_code))
    for mode in ("advisory", "blocking"):
        luna_policy(home, f'enforcement="{mode}"')
        for _ in range(2):
            result = flow(repo, "policy", "check", ok=mode == "advisory")
            assert ("Warning" if mode == "advisory" else "Blocked") in result.stderr
    assert len((home.parent / "policy-attempts").read_text().splitlines()) == 4
    records = [json.loads(p.read_text()) for p in (home.parent / "personal-state/compliance").glob("*/*.json")]
    assert len(records) == 4
    for record in records:
        assert f"exit status {exit_code}" in record["detail"]
        assert record["candidate_bytes"] > 0


def test_unreadable_input_and_truncated_provider_response_never_approved(repo, home):
    secret = repo / "unreadable"
    secret.write_text("test data")
    for mode in ("advisory", "blocking"):
        luna_policy(home, f'enforcement="{mode}"')
        secret.chmod(0)
        try:
            result = flow(repo, "policy", "check", ok=mode == "advisory")
            assert ("Warning" if mode == "advisory" else "Blocked") in result.stderr
        finally:
            secret.chmod(0o600)
        (home.parent / "policy-response").write_text('{"decision":"pass"')
        result = flow(repo, "policy", "check", ok=mode == "advisory")
        assert ("Warning" if mode == "advisory" else "Blocked") in result.stderr
    assert len((home.parent / "policy-attempts").read_text().splitlines()) == 2


def prepare_managed_review(home, repo):
    from fakes import StructuredReviewProvider

    flow(repo, "init", "--no-agent")
    flow(repo, "agent", "clarify", "test review overlap")
    (brief,) = (repo / "changes/briefs").glob("*.md")
    support.mark_ready(repo, "brief-review", brief)
    flow(repo, "agent", "implement", brief.name[:4])
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Prepare managed project")
    git(repo, "push")
    (repo / "tracked").write_text("safe")
    luna_policy(home)
    provider = StructuredReviewProvider(home.parent / "structured")
    provider.complete({"readiness": "ready", "report": "All clear", "workbook": "approved", "delivery": []})
    provider.complete_documentation(workbook="approved", delivery=[])


@pytest.mark.parametrize("effect", ["review", "gate"])
def test_new_policy_blocks_review_handoff(repo, home, monkeypatch, effect):
    prepare_managed_review(home, repo)
    (repo / "tracked").write_text("Example.Net")
    policy(home).rename(home.parent / "pending-rule")
    monkeypatch.setenv("TEST_REAL_GIT", shutil.which("git"))
    wrapper = home.parent / "bin/git"
    wrapper.write_text("""#!/bin/sh
if [ "$1" = ls-files ] && [ -f "$TEST_OPERATOR_DIRECTORY/pending-rule" ]; then
    mv "$TEST_OPERATOR_DIRECTORY/pending-rule" "$TEST_OPERATOR_DIRECTORY/primary/config/policies.toml"
fi
exec "$TEST_REAL_GIT" "$@"
""")
    wrapper.chmod(0o755)
    target = "changes/current/CHANGE.md"
    args = (
        ("review", "implementation")
        if effect == "review"
        else ("gate", "mark-clean", "--gate", "implementation-review", "--review-agent-id", "test-review")
    )
    result = flow(repo, "agent", *args, "--target", target, ok=False)
    assert "changed" in result.stderr.lower()
    assert not (home.parent / "pending-rule").exists()
    assert not (home.parent / "test-prompt").exists()
    assert not (repo / "changes/current/gates/implementation-review.json").exists()


def test_protected_push_rejects_unknown_remote_tip(repo, home):
    other = home.parent / "seed-library"
    git(other, "commit", "--allow-empty", "-m", "Unfetched work")
    git(other, "push")
    tip = git(other, "rev-parse", "HEAD")
    policy(home, settings='events=["push"]')
    (repo / "tracked").write_text("safe")
    result = flow(repo, "commit-and-publish", ok=False)
    assert "ancestry" in result.stderr
    assert git(home.parent / "library.git", "rev-parse", "main") == tip


def test_protected_push_rejects_known_diverged_remote(repo, home):
    git(repo, "switch", "-c", "other")
    git(repo, "commit", "--allow-empty", "-m", "Independent work")
    tip = git(repo, "rev-parse", "HEAD")
    git(repo, "push", "origin", "HEAD:main")
    git(repo, "switch", "main")
    policy(home, settings='events=["push"]')
    (repo / "tracked").write_text("safe")
    result = flow(repo, "commit-and-publish", ok=False)
    assert "fast-forward" in result.stderr
    assert git(home.parent / "library.git", "rev-parse", "main") == tip


@pytest.mark.parametrize("deleted", [True, False])
def test_protected_push_rejects_remote_rewind_at_handoff(repo, home, monkeypatch, deleted):
    remote = home.parent / "library.git"
    previous = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("Example.Net")
    git(repo, "commit", "-am", "Earlier work")
    git(repo, "push")
    policy(home, settings='events=["push"]')
    (repo / "tracked").write_text("safe")
    monkeypatch.setenv("TEST_REAL_GIT", shutil.which("git"))
    wrapper = home.parent / "bin/git"
    update = "-d refs/heads/main" if deleted else f"refs/heads/main {previous}"
    wrapper.write_text(f"""#!/bin/sh
case " $* " in
    *" push "*) "$TEST_REAL_GIT" -C "$TEST_OPERATOR_DIRECTORY/library.git" update-ref {update} || exit 1 ;;
esac
exec "$TEST_REAL_GIT" "$@"
""")
    wrapper.chmod(0o755)
    flow(repo, "commit-and-publish", ok=False)
    assert git(remote, "for-each-ref", "--format=%(objectname)", "refs/heads/main") == ("" if deleted else previous)


def test_review_drift_stops_provider_before_reading_changed_checkout(home, repo):
    from fakes import edit_after_policy_scan

    prepare_managed_review(home, repo)
    policy(
        home,
        settings='enforcement="advisory"',
        checks='instructions="instructions.md"\nforbidden_literals=["Example.Net"]',
    )
    edit_after_policy_scan(home.parent)
    result = subprocess.run(
        ["agent-flow", "agent", "review", "implementation", "--target", "changes/current/CHANGE.md"],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert (home.parent / "resume").exists()
    assert "Example.Net" not in (home.parent / "policy-prompt").read_text()
    assert (repo / "tracked").read_text().strip() == "Example.Net"
    assert not (home.parent / "reviewer-observed").exists()
    assert result.returncode and "changed" in result.stderr


def test_managed_review_overlaps_advisory_policy_after_local_checks(home, repo):
    prepare_managed_review(home, repo)
    luna_policy(home, 'enforcement="advisory"')
    for name in ("review-start", "policy-end"):
        os.mkfifo(home.parent / name)
    result = subprocess.run(
        ["agent-flow", "agent", "review", "implementation", "--target", "changes/current/CHANGE.md"],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "test-review-session" in result.stdout
    assert (home.parent / "policy-attempts").read_text().splitlines() == ["check"]


def test_unavailable_unrelated_route_does_not_block_personal_policy(home, repo, monkeypatch):
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    write_catalog(home / "config/repos.toml")
    policy(home)
    shared = route(home, "github.com/unrelated")
    shared.rename(home.parent / "disconnected")
    assert "disclosure" in flow(repo, "policy", "explain").stdout
    (repo / "tracked").write_text("safe")
    flow(repo, "policy", "check")
    (repo / "tracked").write_text("Example.net")
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr


def test_forbidden_staged_blob_cannot_hide_behind_clean_worktree(home, repo):
    policy(home)
    before = git(repo, "rev-parse", "HEAD")
    (repo / "tracked").write_text("Example.Net")
    git(repo, "add", "tracked")
    (repo / "tracked").write_text("initial\n")
    assert "Blocked" in flow(repo, "commit", ok=False).stderr
    assert git(repo, "rev-parse", "HEAD") == before
    assert git(repo, "show", ":tracked") == "Example.Net"
    assert not (home.parent / "test-prompt").exists()


def test_mixed_workspace_routes_writable_and_reference_overlays_independently(workspace_root, home):
    shared = route(home)
    reference = home.parent / "reference"
    reference.mkdir()
    with (home.parent / "user-settings.toml").open("a") as settings:
        settings.write(f'[scopes."github.com/example/infra"]\nwork_home="{reference}"\n')
    root = Path(support.create_workspace(workspace_root)["path"])
    flow(root / "library", "--mode", "embedded", "init", "--no-agent")
    embedded = root / "library/agent-flow.config"
    original = embedded.read_bytes()
    workspace = home / "workspaces/feature-work/workspace.json"
    before = workspace.read_bytes()
    for member, store in (("api", shared), ("infra", reference)):
        base = support.register_member(root, member)
        assert base.is_relative_to(store / "config/projects")
        patch = home.parent / f"{member}.toml"
        patch.write_text(f'project.name="routed-{member}"')
        args = ("agent", "configure", "--scope", "branch", "--member", member, "--patch", str(patch))
        preview = json.loads(flow(root, *args).stdout)
        assert Path(preview["target"]).is_relative_to(store)
        flow(root, *args, "--approve", preview["approval"])
    for member in ("api", "infra"):
        effective = json.loads(flow(root, "config", "show", "--effective", "--member", member).stdout)
        assert effective["settings"]["project"]["name"] == f"routed-{member}"
        assert not (root / member / "agent-flow.config").exists()
    assert embedded.read_bytes() == original
    assert workspace.read_bytes() == before
    assert not (home / "projects").exists()


@pytest.mark.parametrize("broken", ["personal", "scoped"])
def test_dangling_catalog_never_selects_legacy_or_partial_view(home, repo, monkeypatch, broken):
    shared = route(home)
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    monkeypatch.setenv("HOME", str(home.parent))
    legacy = home.parent / ".config/agent-flow/repos.toml"
    legacy.parent.mkdir(parents=True)
    write_catalog(legacy)
    path = (home if broken == "personal" else shared) / "config/repos.toml"
    path.symlink_to(home.parent / "missing.toml")
    policy(home, selector='tags=["sensitive"]')
    assert str(path) in flow(repo, "policy", "explain", ok=False).stderr


@pytest.mark.parametrize("entry", [(), ("agent",)], ids=["operator", "agent"])
def test_protected_single_push_redacts_hook_failure(feature, home, entry):
    remote = home.parent / "library.git"
    policy(home, settings='events=["push"]')
    head = commit_file(feature, "tracked", "safe update")
    review_implementation(feature)
    hook = remote / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\necho 'test-single-push-private-diagnostic' >&2\nexit 1\n")
    hook.chmod(0o755)
    result = flow(feature, *entry, "commit-and-publish", ok=False)
    assert "feature" not in support.remote_branches(remote)
    workbook = feature / "changes/current/WORKBOOK.md"
    for output in (result.stdout + result.stderr, workbook.read_text()):
        assert "test-single-push-private-diagnostic" not in output
        assert "pre-receive hook declined" in output
        assert "retry publication" in output
    hook.unlink()
    flow(feature, *entry, "commit-and-publish")
    assert git(remote, "rev-parse", "feature") == head


@pytest.mark.parametrize(("same_tip", "advanced"), [(False, False), (True, False), (True, True)])
def test_partial_push_progress_and_retry(feature, home, same_tip, advanced):
    first = home.parent / "library.git"
    second = home.parent / "other.git"
    third = home.parent / "api.git"
    for remote in (second, third):
        git(home.parent, "clone", "--bare", str(first), str(remote))
    for name in ("library", "other", "api"):
        git(feature, "config", "--add", "remote.origin.pushurl", f"git@github.com:example/{name}.git")
    if not same_tip:
        git(feature, "push", str(first), "feature")
    policy(home, settings='events=["push"]')
    head = commit_file(feature, "tracked", "safe update")
    review_implementation(feature)
    hook = second / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\necho 'test-private-hook-diagnostic' >&2\nexit 1\n")
    hook.chmod(0o755)
    result = flow(feature, "commit-and-publish", ok=False)
    assert git(first, "rev-parse", "feature") == head
    assert "feature" not in support.remote_branches(second)
    assert "feature" not in support.remote_branches(third)
    workbook = feature / "changes/current/WORKBOOK.md"
    for output in (result.stdout + result.stderr, workbook.read_text()):
        assert f"destination 1/3: confirmed {head}" in output
        assert "destination 2/3: unconfirmed" in output
        assert "1 remaining unattempted" in output
        assert "test-private-hook-diagnostic" not in output
        assert "git@github.com" not in output
    hook.unlink()
    second_tip = head
    if advanced:
        second_tip = git(feature, "commit-tree", "HEAD^{tree}", "-p", head, "-m", "Newer delivery")
        git(feature, "push", str(second), f"{second_tip}:refs/heads/feature")
    events = home.parent / "transport-events"
    events.write_text("")
    retry = flow(feature, "commit-and-publish")
    assert f"destination 2/3: confirmed {head}" in retry.stdout
    assert [git(remote, "rev-parse", "feature") for remote in (first, second, third)] == [head, second_tip, head]
    writes = [line for line in events.read_text().splitlines() if "receive-pack" in line]
    assert writes == (["git-receive-pack api"] if advanced else ["git-receive-pack other", "git-receive-pack api"])
    assert git(feature, "rev-parse", "HEAD") == head
    assert "nothing to publish" in flow(feature, "commit-and-publish").stdout


def test_destination_policy_checks_only_its_outgoing_history_on_retry(repo, home, monkeypatch):
    support.local_transport(home.parent, monkeypatch)
    shared = route(home, "github.com/example/other")
    policy(shared, settings='events=["push"]')
    first = home.parent / "library.git"
    second = home.parent / "other.git"
    git(home.parent, "clone", "--bare", str(first), str(second))
    for name in ("library", "other"):
        git(repo, "config", "--add", "remote.origin.pushurl", f"git@github.com:example/{name}.git")
    before = git(first, "rev-parse", "main")
    (repo / "tracked").write_text("Example.net")
    assert "Blocked" in flow(repo, "commit-and-publish", ok=False).stderr
    assert [git(r, "rev-parse", "main") for r in (first, second)] == [before, before]
    # The protected remote already contains the historical change on retry.
    git(repo, "push", str(second), "main")
    (repo / "tracked").write_text("safe")
    flow(repo, "commit-and-publish")
    head = git(repo, "rev-parse", "HEAD")
    assert [git(r, "rev-parse", "main") for r in (first, second)] == [head, head]


@pytest.mark.parametrize("with_activity", [False, True])
def test_interrupted_retry_reuses_only_completed_policy(feature, home, with_activity):
    import select
    import signal

    luna_policy(home, settings='events=["commit"]')
    (home / "second.md").write_text("test-pending-policy")
    with (home / "config/policies.toml").open("a") as rules:
        rules.write('[[policies]]\nname="second"\nall=true\ninstructions="second.md"\nevents=["commit"]\n')
    (feature / "tracked").write_text("safe")
    if with_activity:
        review_implementation(feature)
    before = git(feature, "rev-parse", "HEAD")
    start = home.parent / "second-start"
    release = home.parent / "second-release"
    os.mkfifo(start)
    os.mkfifo(release)
    with start.open("r+b", buffering=0) as started:
        with subprocess.Popen(
            ["agent-flow", "commit-and-publish"], cwd=feature, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        ) as proc:
            try:
                assert select.select([started], [], [], 30)[0]
                proc.send_signal(signal.SIGINT)
                proc.communicate(timeout=15)
                assert proc.returncode
            finally:
                proc.kill()
    start.unlink()
    release.unlink()
    assert git(feature, "rev-parse", "HEAD") == before
    assert git(feature, "show", ":tracked") == "safe"
    records = [json.loads(path.read_text()) for path in (home.parent / "personal-state/compliance").glob("*/*.json")]
    assert sum("approved" in record for record in records) == 1
    result = flow(feature, "commit-and-publish")
    assert "reused matching content approval" in result.stdout + result.stderr
    workbook = feature / "changes/current/WORKBOOK.md"
    assert workbook.exists() == with_activity
    if with_activity:
        assert "reused matching content approval" in workbook.read_text()
    # Two initial checks, one resumed content check and both message checks.
    assert (home.parent / "policy-attempts").read_text().splitlines() == ["check"] * 5
    assert git(home.parent / "library.git", "rev-parse", "feature") == git(feature, "rev-parse", "HEAD")


def test_review_drift_after_launch_hides_changed_checkout(home, repo):
    prepare_managed_review(home, repo)
    policy(home, checks='instructions="instructions.md"\nforbidden_literals=["Example.Net"]')
    (home.parent / "edit-after-launch").touch()
    result = flow(repo, "agent", "review", "implementation", "--target", "changes/current/CHANGE.md", ok=False)
    assert (repo / "tracked").read_text().strip() == "Example.Net"
    assert (home.parent / "reviewer-observed").read_text() == "safe" * 3
    assert "changed" in result.stderr


def test_unreadable_registry_cannot_hide_registration(repo, home):
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    flow(repo, "init", "--mode", "stealth", "--no-agent")
    shared = route(home)
    projects = home / "projects"
    projects.chmod(0)
    try:
        result = flow(repo, "init", "--mode", "stealth", "--no-agent", ok=False)
        assert "projects" in result.stderr
        assert not (shared / "projects").exists()
    finally:
        projects.chmod(0o700)


def test_resolver_rechecks_at_launch(feature, home, monkeypatch):
    import shutil

    seed = home.parent / "seed-library"
    commit_file(seed, "tracked", "remote")
    git(seed, "push")
    policy(home)
    before = commit_file(feature, "tracked", "local")
    wrapper = home.parent / "git"
    wrapper.write_text(f"""#!/bin/sh
case "$*" in
    *"cat-file blob :3:tracked")
        echo checked >> "$TEST_OPERATOR_DIRECTORY/conflict-reads"
        if [ "$(wc -l < "$TEST_OPERATOR_DIRECTORY/conflict-reads")" -eq 2 ]; then
            echo Example.Net > tracked
        fi ;;
esac
exec "{shutil.which("git")}" "$@"
""")
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", str(home.parent) + os.pathsep + os.environ["PATH"])
    result = flow(feature, "agent", "catch-up", ok=False)
    assert len((home.parent / "conflict-reads").read_text().splitlines()) >= 2, result.stderr + result.stdout
    assert not (home.parent / "resolver-calls").exists()
    assert "resolver failed" in result.stdout + result.stderr
    assert git(feature, "rev-parse", "HEAD") == before
    (home.parent / "resolve-tracked").write_text("safe")
    flow(feature, "agent", "catch-up")
    assert git(feature, "show", "HEAD:tracked") == "safe"


def test_filename_only_blocks_before_providers(home, repo):
    prepare_managed_review(home, repo)
    policy(home, checks='instructions="instructions.md"\nforbidden_literals=["Example.Net"]')
    (repo / "Example.net").write_text("safe")
    result = flow(repo, "agent", "review", "implementation", "--target", "changes/current/CHANGE.md", ok=False)
    assert "Blocked" in result.stderr
    for name in ("policy-attempts", "test-prompt"):
        assert not (home.parent / name).exists()


@pytest.mark.parametrize("required", [True, False])
def test_private_markers_in_mixed_enforcement(feature, home, required):
    (feature / "tracked").write_text("test-private-content")
    review_implementation(feature)
    (home / "instructions.md").write_text("test-private-instruction")
    rules = policy(
        home,
        checks='instructions="instructions.md"\nforbidden_literals=["test-private-content"]',
        settings='enforcement="advisory"',
    )
    if required:
        with rules.open("a") as stream:
            stream.write('[[policies]]\nname="mandatory"\nall=true\nforbidden_literals=["test-private-content"]\n')
    before = git(feature, "rev-parse", "HEAD")
    result = flow(feature, "agent", "commit-and-publish", ok=not required)
    output = result.stdout + result.stderr
    assert "Warning" in output and "tracked" in output
    records = [json.loads(path.read_text()) for path in (home.parent / "personal-state/compliance").glob("*/*.json")]
    assert any(r.get("policy") == "disclosure" for r in records)
    assert ("Blocked" in output) == required
    assert (git(feature, "rev-parse", "HEAD") == before) == required
    requests = home.parent / "example/library.prs"
    assert requests.exists() == (not required), output
    artifacts = [feature / "changes/current/WORKBOOK.md", requests]
    for folder in (feature / "changes/done", home / "projects", home / "workspaces"):
        artifacts.extend(folder.rglob("*"))
    shared = output + "".join(path.read_text() for path in artifacts if path.is_file())
    for marker in ("test-private-instruction", "test-private-content"):
        assert marker not in shared


ready_workspace_provider = support.ready_workspace_provider
guide_provider = support.guide_provider


def test_mandatory_policy_precedes_both_reviewers_and_gate(workspace_root, home, guide_provider):
    import select

    root = support.workspace_with_guides(workspace_root, stealth_api=False)
    target = support.draft_workspace_brief(root)
    (root / "library/tracked").write_text("test-pending-policy")
    (home / "instructions.md").write_text("test-private")
    policy(home, selector='repositories=["example/library"]', checks='instructions="instructions.md"')
    start = home.parent / "second-start"
    release = home.parent / "second-release"
    os.mkfifo(start)
    os.mkfifo(release)
    with start.open("r+b", buffering=0) as pending, release.open("r+b", buffering=0) as resume:
        with subprocess.Popen(
            ["agent-flow", "agent", "review", "implementation", "--target", str(target)],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            try:
                assert select.select([pending], [], [], 45)[0]
                assert not guide_provider.calls.exists()
                resume.write(b"pass\n")
                stdout, stderr = proc.communicate(timeout=60)
                assert proc.returncode == 0 and stdout.strip().endswith("ready"), (stdout, stderr)
            finally:
                proc.kill()
    assert (guide_provider.directory / "prompt-member-library").exists()
    assert (guide_provider.directory / "documentation-prompt").exists()
    prior = support.implementation_gate(root, target)
    assert prior["state"] == "QUALITY_GATE_REQUIRED"
    policy(home, checks='forbidden_literals=["test-pending-policy"]')
    args = ("--gate", "implementation-review", "--target", str(target))
    result = flow(root, "agent", "gate", "mark-clean", *args, "--review-agent-id", "test-review-session", ok=False)
    assert "Blocked" in result.stderr
    after = support.implementation_gate(root, target)
    assert after["state"] == "QUALITY_GATE_REQUIRED"
    assert after["record"] == prior["record"]


def test_workspace_review_uses_snapshot_for_members_and_documentation(workspace_root, home, guide_provider):
    root = support.workspace_with_guides(workspace_root, stealth_api=False)
    target = support.draft_workspace_brief(root)
    policy(home)
    result = flow(root, "agent", "review", "implementation", "--target", str(target))
    assert result.stdout.strip().endswith("ready")
    evidence = support.documentation_evidence(guide_provider)
    assert {Path(key).name for key in evidence} == {"api", "library", "infra"}
    for key in evidence:
        assert "agent-flow-candidate-" in key
        assert not Path(key).exists()
    for member in ("library", "api"):
        prompt = (guide_provider.directory / f"prompt-member-{member}").read_text()
        assert "agent-flow-candidate-" in prompt
        assert str(root) not in prompt


@pytest.mark.parametrize("cli_override", [False, True])
def test_routed_workspace_ignores_project_overrides(workspace_root, home, monkeypatch, cli_override):
    shared = route(home)
    environment = home.parent / "environment"
    explicit = home.parent / "explicit"
    monkeypatch.setenv("AGENT_FLOW_HOME", str(environment))
    args = ("--home", str(explicit)) if cli_override else ()
    created = flow(home.parent, *args, "workspace", "create", "example-work", "--repo", "example/library")
    root = Path(json.loads(created.stdout)["path"])
    assert root == workspace_root / "example-work"
    store = home / "workspaces/example-work"
    assert (store / "workspace.json").is_file()
    assert "example-work" in flow(home.parent, *args, "workspace", "list").stdout
    paths = json.loads(flow(root, *args, "agent", "paths").stdout)
    assert Path(paths["config"]) == store / "workspace.json"
    assert Path(paths["briefs"]) == store / "briefs"
    assert Path(paths["current"]).is_relative_to(home.parent / "personal-state")
    for other in (environment, explicit, shared):
        assert not (other / "workspaces").exists()


@pytest.mark.parametrize("group", [(), ("agent",)])
def test_home_help_distinguishes_project_fallback(repo, group):
    help_text = " ".join(flow(repo, *group, "--help").stdout.split())
    assert "Select the work home. With routes, select fallback storage for unmatched projects only." in help_text


@pytest.mark.parametrize("name", ["changes/current/CHANGE.md", "changes/current/WORKBOOK.md", "baseline.md"])
@pytest.mark.parametrize("semantic", [False, True])
def test_review_checks_copied_context_before_any_provider(repo, home, name, semantic):
    prepare_managed_review(home, repo)
    policy(home, checks='instructions="instructions.md"\nforbidden_literals=["Example.Net"]')
    if semantic:
        luna_policy(home)
        (home.parent / "block-marker").write_text("Example.Net")
    with (repo / name).open("a") as stream:
        stream.write("\nExample.Net\n")
    if name == "baseline.md":
        git(repo, "add", name)
        git(repo, "commit", "-m", "Establish baseline")
        git(repo, "push")
    else:
        git(repo, "check-ignore", name)
    result = flow(repo, "agent", "review", "implementation", "--target", "changes/current/CHANGE.md", ok=False)
    assert "Blocked" in result.stderr
    assert "Example.Net" not in result.stderr + result.stdout
    assert not (home.parent / "test-prompt").exists()
    if semantic:
        assert "Example.Net" in (home.parent / "policy-prompt").read_text()
    else:
        assert not (home.parent / "policy-attempts").exists()


@pytest.mark.parametrize("layer", ["working", "staged", "committed"])
@pytest.mark.parametrize("delete_file", [True, False])
def test_review_screens_removed_content_before_launch(home, repo, layer, delete_file):
    prepare_managed_review(home, repo)
    policy(home, checks='instructions="instructions.md"\nforbidden_literals=["Example.Net"]')
    path = repo / "previous.txt"
    path.write_text("keep\nExample.Net\n")
    git(repo, "add", "previous.txt")
    git(repo, "commit", "-m", "Establish baseline")
    git(repo, "push")
    git(repo, "switch", "-c", "cleanup")
    if delete_file:
        path.unlink()
    else:
        path.write_text("keep\n")
    if layer != "working":
        git(repo, "add", "-u", "previous.txt")
    if layer == "committed":
        git(repo, "commit", "-m", "Remove old content")
    args = ("agent", "review", "implementation", "--target", "changes/current/CHANGE.md")
    result = flow(repo, *args, ok=False)
    assert "Blocked" in result.stderr and "Example.Net" not in result.stderr
    assert not (home.parent / "test-prompt").exists()
    assert not (home.parent / "policy-attempts").exists()
    standalone = flow(repo, "policy", "check", ok=False)
    assert "Blocked" in standalone.stderr and "Example.Net" not in standalone.stderr
    assert not (home.parent / "policy-attempts").exists()
    policy(home, settings='exempt_paths=["previous.txt"]')
    flow(repo, "policy", "check")


def test_workspace_review_freezes_external_target(workspace_root, home, ready_workspace_provider):
    root = Path(support.create_workspace(workspace_root)["path"])
    target = support.draft_workspace_brief(root)
    original = target.read_bytes()
    assert not target.is_relative_to(root)
    policy(home)
    support.workspace_provider(ready_workspace_provider)
    directory = ready_workspace_provider.directory
    (directory / "edit-document").write_text(str(target))
    flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert b"Example.Net" in target.read_bytes()
    assert (directory / "observed-document").read_bytes() == original


def test_stealth_review_freezes_external_workbook(repo, home, monkeypatch):
    from fakes import StructuredReviewProvider

    support.register_member(repo.parent, "library")
    flow(repo, "agent", "clarify", "Test external workbook")
    paths = json.loads(flow(repo, "agent", "paths").stdout)
    (brief,) = Path(paths["briefs"]).glob("*.md")
    support.mark_ready(repo, "brief-review", brief)
    flow(repo, "agent", "implement", brief.name[:4])
    current = Path(json.loads(flow(repo, "agent", "paths").stdout)["current"])
    workbook = current / "WORKBOOK.md"
    original = workbook.read_bytes()
    assert not current.is_relative_to(repo)
    (repo / "tracked").write_text("safe")
    policy(home)
    directory = home.parent / "reviewer"
    provider = StructuredReviewProvider(directory)
    provider.complete({"readiness": "ready", "report": "All clear", "workbook": "approved", "delivery": []})
    monkeypatch.setenv("PATH", str(directory) + os.pathsep + os.environ["PATH"])
    (directory / "edit-document").write_text(str(workbook))
    (directory / "read-workbook").touch()
    flow(repo, "agent", "review", "implementation", "--target", str(current / "CHANGE.md"), ok=False)
    assert b"Example.Net" in workbook.read_bytes()
    assert (directory / "observed-document").read_bytes() == original


@pytest.mark.parametrize("name", ["CHANGE.md", "WORKBOOK.md"])
def test_manual_gate_checks_review_documents(home, repo, name):
    prepare_managed_review(home, repo)
    policy(home)
    with (repo / "changes/current" / name).open("a") as stream:
        stream.write("\nExample.Net\n")
    target = "changes/current/CHANGE.md"
    args = ("--gate", "implementation-review", "--target", target)
    result = flow(repo, "agent", "gate", "mark-clean", *args, "--review-agent-id", "test-review", ok=False)
    assert "Blocked" in result.stderr
    assert "Example.Net" not in result.stderr
    status = json.loads(flow(repo, "agent", "gate", "status", *args).stdout)
    assert status["record"] is None


def test_tag_selection_requires_configured_catalog_homes(home, repo, monkeypatch):
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    shared = route(home, "github.com/unrelated")
    write_catalog(shared / "config/repos.toml", '[repos."example/library"]\ntags=["sensitive"]\n')
    policy(home, selector='tags=["sensitive"]')
    (repo / "tracked").write_text("Example.Net")
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr
    shared.rename(home.parent / "offline")
    for action in ("check", "explain"):
        assert str(shared) in flow(repo, "policy", action, ok=False).stderr
    monkeypatch.setenv("AGENT_FLOW_REPOS_CONFIG", str(home.parent / "offline/config/repos.toml"))
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr


def test_external_objective_cannot_use_project_exemption(workspace_root, home, ready_workspace_provider):
    root = Path(support.create_workspace(workspace_root)["path"])
    target = support.draft_workspace_brief(root)
    with target.open("a") as stream:
        stream.write("\nExample.Net\n")
    policy(home, settings='exempt_paths=["changes/current/**"]')
    support.workspace_provider(ready_workspace_provider)
    result = flow(root, "agent", "review", "implementation", "--target", str(target), ok=False)
    assert "Blocked" in result.stderr
    assert not ready_workspace_provider.calls.exists()


@pytest.mark.parametrize("kind", ["missing", "mixed", "ambiguous"])
def test_tag_catalog_identity(repo, operator, home, kind):
    policy(home, selector='tags=["sensitive"]')
    (repo / "tracked").write_text("Example.Net")
    if kind != "missing":
        rows = '[repos."example/Library"]\ntags=["sensitive"]\n'
        if kind == "ambiguous":
            rows += '[repos."example/library"]\n'
        write_catalog(operator, rows)
    result = flow(repo, "policy", "check", ok=False)
    assert {"missing": str(operator), "mixed": "Blocked", "ambiguous": "ambiguous"}[kind] in result.stderr


def test_catalog_override_supplies_github_tags_without_replacing_policy_sources(repo, operator, home):
    shared = route(home)
    write_catalog(operator, '[repos."example/library"]\ntags=["sensitive"]\n')
    policy(home, selector='tags=["sensitive"]')
    policy(shared, selector='tags=["sensitive"]')
    explanation = flow(repo, "policy", "explain").stdout
    for source in (home, shared):
        assert f"from {source} matched tag" in explanation
    git(repo, "remote", "set-url", "origin", "https://gitlab.com/example/library.git")
    assert "No applicable policies" in flow(repo, "policy", "explain").stdout
    policy(home, selector='visibility=["public"]')
    (home.parent / "visibility").write_text("PUBLIC")
    result = flow(repo, "policy", "check", ok=False)
    assert "Cannot establish repository visibility" in result.stderr


def test_route_ignores_former_temporary_registration(home, repo):
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    temporary = home.parent / "former"
    flow(repo, "--home", str(temporary), "init", "--mode", "stealth", "--no-agent")
    (record,) = (temporary / "projects").glob("*/project.json")
    original = record.read_bytes()
    shared = route(home)
    flow(repo, "init", "--mode", "stealth", "--no-agent")
    assert (shared / record.relative_to(temporary)).is_file()
    assert record.read_bytes() == original


def test_standalone_skips_ignored_untracked(home, repo):
    policy(home)
    (repo / ".git/info/exclude").write_text("ignored.txt\n")
    (repo / "ignored.txt").write_text("Example.Net")
    flow(repo, "policy", "check")
    (repo / "ignored.txt").rename(repo / "visible.txt")
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr


@pytest.mark.parametrize("override", ["environment", "cli"])
@pytest.mark.parametrize("routed", [False, True])
def test_temporary_storage_cannot_add_policy_sources(home, repo, monkeypatch, override, routed):
    if routed:
        route(home, "github.com/unrelated")
    temporary = home.parent / "temporary"
    (temporary / "config").mkdir(parents=True)
    policy(temporary)
    args = ()
    if override == "environment":
        monkeypatch.setenv("AGENT_FLOW_HOME", str(temporary))
    else:
        args = ("--home", str(temporary))
    (repo / "tracked").write_text("Example.Net")
    assert "No applicable" in flow(repo, *args, "policy", "explain").stdout
    flow(repo, *args, "policy", "check")
    policy(home)
    assert "Blocked" in flow(repo, *args, "policy", "check", ok=False).stderr


def test_catalog_tag_and_github_visibility_are_independent(repo, home, operator, monkeypatch):
    enable_transport(home.parent, ("library",), monkeypatch)
    rules = policy(home, selector='tags=["intended-public"]')
    with rules.open("a") as stream:
        stream.write('[[policies]]\nname="published"\nvisibility=["public"]\nforbidden_literals=["Example.Net"]\n')
    visibility = home.parent / "visibility"
    visibility.write_text("PRIVATE")
    (repo / "tracked").write_text("Example.Net")
    write_catalog(operator, '[repos."example/library"]\ntags=["intended-public"]\n')
    explanation = flow(repo, "policy", "explain").stdout
    assert "matched tag" in explanation and "published" not in explanation
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr
    for entry in ('[repos."example/library"]\ntags=[]\n', '[repos."example/library"]\n', '[repos."example/other"]\n'):
        write_catalog(operator, entry)
        assert "No applicable" in flow(repo, "policy", "explain").stdout
        flow(repo, "policy", "check")
    visibility.write_text("PUBLIC")
    explanation = flow(repo, "policy", "explain").stdout
    assert "matched visibility" in explanation and "matched tag" not in explanation
    assert "Blocked" in flow(repo, "policy", "check", ok=False).stderr


def test_home_relative_route_expands_before_registration(repo, home, monkeypatch):
    monkeypatch.setenv("HOME", str(home.parent))
    git(repo, "remote", "set-url", "origin", "https://github.com/example/library.git")
    shared = home.parent / "shared"
    shared.mkdir()
    (home.parent / "user-settings.toml").write_text(
        'work_home="~/primary"\n[scopes."github.com/example"]\nwork_home="~/shared"\n'
    )
    flow(repo, "init", "--mode", "stealth", "--no-agent")
    assert list((shared / "projects").glob("*/project.json"))
    assert not (home / "projects").exists()
    assert not (repo / "~").exists()


def test_conflict_policy_blocks_resolver_before_merge(feature, home):
    root = home.parent
    seed = root / "seed-library"
    commit_file(seed, "tracked", "remote")
    git(seed, "push")
    before = commit_file(feature, "tracked", "local")
    luna_policy(home)
    (root / "policy-response").write_text('{"decision":"block","detail":"private"}')
    result = flow(feature, "agent", "catch-up", ok=False)
    assert "Blocked" in result.stderr
    assert (root / "policy-attempts").exists()
    assert not (root / "resolver-calls").exists()
    assert not (root / "test-prompt").exists()
    assert git(feature, "rev-parse", "HEAD") == before
    assert git(feature, "status", "--porcelain") == ""
    # The fetched single-parent commit can be unreachable after worktree cleanup.
    for row in git(feature, "fsck", "--no-reflogs", "--unreachable").splitlines():
        if row.startswith("unreachable commit "):
            assert len(git(feature, "show", "-s", "--format=%P", row.split()[-1]).split()) < 2


def test_rewritten_network_source_keeps_host_policy(repo, home):
    remote = home.parent / "library.git"
    assert git(repo, "remote", "get-url", "--push", "origin") == str(remote)
    policy(home, selector='repositories=["github.com/example/library"]', settings='events=["push"]')
    explanation = flow(repo, "policy", "explain")
    assert "source github.com/example/library" in explanation.stdout
    assert "destination local" in explanation.stdout
    assert "matched repository on github.com/example/library" in explanation.stdout
    before = git(remote, "rev-parse", "main")
    (repo / "tracked").write_text("Example.Net")
    result = flow(repo, "commit-and-publish", ok=False)
    assert "Blocked" in result.stderr
    assert git(remote, "rev-parse", "main") == before
    for output in (explanation, result):
        assert str(remote) not in output.stdout + output.stderr


@pytest.mark.parametrize("matched", [False, True])
@pytest.mark.parametrize("as_uri", [False, True])
def test_local_file_url_policy_selection(repo, home, matched, as_uri):
    remote = home.parent / "library.git"
    git(repo, "remote", "set-url", "origin", remote.as_uri() if as_uri else str(remote))
    policy(home, selector="all=true" if matched else 'organizations=["example"]')

    def redacted(*args, ok=True):
        result = flow(repo, *args, ok=ok)
        assert str(remote) not in result.stdout + result.stderr
        assert remote.as_uri() not in result.stdout + result.stderr
        return result

    explanation = redacted("policy", "explain").stdout
    assert "source local" in explanation and "destination local" in explanation
    assert ("matched all" in explanation) == matched
    (repo / "tracked").write_text("Example.Net")
    redacted("policy", "check", ok=not matched)
    before = git(remote, "rev-parse", "main")
    if matched:
        assert "Blocked" in redacted("commit", ok=False).stderr
        assert git(repo, "rev-parse", "HEAD") == before
        policy(home, settings='events=["push"]')
    result = redacted("commit-and-publish", ok=not matched)
    assert ("Blocked" in result.stderr) == matched
    head = git(repo, "rev-parse", "HEAD")
    assert head != before
    assert git(remote, "rev-parse", "main") == (before if matched else head)


@pytest.mark.parametrize("source", ["objective", "unchanged"])
@pytest.mark.parametrize("semantic", [False, True])
def test_conflict_checks_cover_resolver_context(feature, home, source, semantic):
    current = feature / "changes/current"
    current.mkdir(parents=True)
    (feature / ".git/info/exclude").write_text("changes/current/\n")
    objective = current / "objective.md"
    objective.write_text("Example.Net" if source == "objective" else "Combine changes")
    commit_file(feature, "context.md", "Example.Net" if source == "unchanged" else "safe")
    before = commit_file(feature, "tracked", "local")
    seed = home.parent / "seed-library"
    commit_file(seed, "tracked", "remote")
    git(seed, "push")
    policy(home, checks='forbidden_literals=["Example.Net"]\ninstructions="instructions.md"')
    (home / "instructions.md").write_text("test-private")
    if semantic:
        luna_policy(home)
        (home.parent / "block-marker").write_text("Example.Net")
    (home.parent / "resolve-tracked").write_text("safe")
    result = subprocess.run(
        ["agent-flow", "agent", "catch-up", "--target", str(objective)],
        cwd=feature,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert not (home.parent / "resolver-observed").exists()
    assert not (home.parent / "resolver-calls").exists()
    if semantic:
        assert "Example.Net" in (home.parent / "policy-prompt").read_text()
    else:
        assert not (home.parent / "policy-attempts").exists()
    assert result.returncode and "Blocked" in result.stderr
    assert "Example.Net" not in result.stderr + result.stdout
    assert git(feature, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("effect", ["commit", "merge", "gate"])
def test_visibility_change_after_approval_blocks_effect(feature, home, effect):
    root = home.parent
    if effect == "gate":
        current = feature / "changes/current"
        current.mkdir(parents=True)
        (feature / ".git/info/exclude").write_text("changes/current/\n")
        target = current / "CHANGE.md"
        target.write_text("test target")
        args = (
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            "implementation-review",
            "--target",
            str(target),
            "--review-agent-id",
            "test-review",
        )
    elif effect == "merge":
        commit_file(root / "seed-library", "other", "safe")
        git(root / "seed-library", "push")
        commit_file(feature, "local", "safe")
        args = ("agent", "catch-up")
    else:
        (feature / "tracked").write_text("safe")
        args = ("commit",)
    policy(home, selector='visibility=["public"]')
    (root / "visibility").write_text("PUBLIC\n" * (2 if effect == "merge" else 3) + "PRIVATE")
    before = git(feature, "rev-parse", "HEAD")
    result = flow(feature, *args, ok=False)
    assert "changed" in result.stderr + result.stdout
    assert git(feature, "rev-parse", "HEAD") == before
    assert not (feature / "changes/current/gates/implementation-review.json").exists()


def test_pr_policy_edit_during_final_head_check(feature, home):
    head = commit_file(feature, "first", "one")
    review_implementation(feature)
    luna_policy(home, settings='events=["push"]')
    (home.parent / "edit-after-pr-check").touch()
    result = flow(feature, "agent", "commit-and-publish")
    assert (home / "instructions.md").read_text() == "changed after PR validation"
    assert not (home.parent / "attempts").exists()
    assert "PR policy check failed" in result.stdout + result.stderr
    assert git(home.parent / "library.git", "rev-parse", "feature") == head


def test_routed_catalog_rejects_case_variant_conflicts(home, repo, monkeypatch):
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    shared = route(home)
    write_catalog(home / "config/repos.toml")
    write_catalog(shared / "config/repos.toml", '[repos."example/Library"]\ntrunk="other"\n')
    assert "conflicting" in flow(repo, "policy", "explain", ok=False).stderr


def test_routed_catalog_protection_ignores_url_case(home, repo, monkeypatch):
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    shared = route(home)
    write_catalog(shared / "config/repos.toml")
    git(repo, "remote", "set-url", "origin", "https://github.com/Example/Library.git")
    (repo / "tracked").write_text("safe")
    assert "protected" in flow(repo, "commit", ok=False).stderr


@pytest.mark.parametrize("management", ["catalog", "embedded", "stealth", "unmanaged"])
@pytest.mark.parametrize("alias", [False, True])
def test_route_inside_sibling_checkout(repo, home, operator, management, alias):
    sibling = home.parent / "sibling"
    git(home.parent, "init", str(sibling))
    git(sibling, "remote", "add", "origin", "https://github.com/other/sibling.git")
    if management == "catalog":
        write_catalog(operator, '[orgs.other]\ntrunk="main"\n[repos."other/sibling"]\n')
    elif management != "unmanaged":
        flow(sibling, "init", "--mode", management, "--no-agent")
    directory = sibling / "work"
    directory.mkdir()
    selected = directory
    if alias:
        selected = home.parent / "link"
        selected.symlink_to(directory, target_is_directory=True)
    (home.parent / "user-settings.toml").write_text(
        f'work_home="{home}"\n[scopes."github.com/example"]\nwork_home="{selected}"\n'
    )
    before = git(sibling, "status", "--porcelain", "--untracked-files=all")
    result = flow(repo, "init", "--mode", "stealth", "--no-agent", ok=management == "unmanaged")
    if management == "unmanaged":
        assert list((directory / "projects").glob("*/project.json"))
    else:
        assert "checkout" in result.stderr
        assert not list(directory.iterdir())
        assert git(sibling, "status", "--porcelain", "--untracked-files=all") == before


def test_invalid_exemption_redacts_private_value_before_commit(home, repo):
    path = policy(home)
    with path.open("a") as rules:
        rules.write('[[policies]]\nname="test-private-policy"\nall=true\nforbidden_literals=["marker"]\n')
        rules.write('exempt_paths=["fixtures/*","docs/*","test-private-identifier/file?.txt"]\n')
    (repo / "tracked").write_text("safe")
    before = git(repo, "rev-parse", "HEAD")
    result = flow(repo, "commit", ok=False)
    assert "test-private" not in result.stderr + result.stdout
    assert "policy 2" in result.stderr and "Invalid exempt_paths entry 3" in result.stderr
    assert not (home.parent / "test-prompt").exists()
    assert git(repo, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("alias", [False, True])
@pytest.mark.parametrize("kind", ["policy", "evidence"])
def test_compliance_rejects_managed_sibling(home, repo, monkeypatch, kind, alias):
    sibling = home.parent / "sibling"
    git(home.parent, "init", str(sibling))
    flow(sibling, "init", "--mode", "embedded", "--no-agent")
    directory = sibling / "work"
    (directory / "config").mkdir(parents=True)
    selected = directory
    if alias:
        selected = home.parent / "alias"
        selected.symlink_to(directory, target_is_directory=True)
    if kind == "policy":
        (home.parent / "user-settings.toml").write_text(
            f'work_home="{home}"\n[scopes."github.com/example"]\nwork_home="{selected}"\n'
        )
        luna_policy(directory)
    else:
        monkeypatch.setenv("AGENT_FLOW_STATE_HOME", str(selected))
        luna_policy(home)
    (repo / "tracked").write_text("safe")
    before = git(repo, "rev-parse", "HEAD")
    if kind == "policy":
        assert "checkout" in flow(repo, "policy", "explain", ok=False).stderr
    for args in (("policy", "check"), ("commit",)):
        assert "checkout" in flow(repo, *args, ok=False).stderr
    assert git(repo, "rev-parse", "HEAD") == before
    assert not (home.parent / "policy-attempts").exists()
    assert not (home.parent / "test-prompt").exists()
    assert not (directory / "compliance").exists()


def test_mixed_case_routed_catalog_matches_tags(home, repo, monkeypatch):
    monkeypatch.delenv("AGENT_FLOW_REPOS_CONFIG")
    shared = route(home)
    (shared / "config/repos.toml").write_text(
        'schema_version=1\n[orgs.Example]\ntrunk="main"\n[repos."Example/Library"]\ntags=["sensitive"]\n'
    )
    policy(home, selector='tags=["sensitive"]')
    assert "matched tag" in flow(repo, "policy", "explain").stdout


@pytest.mark.parametrize("relative", ["agent-flow.config", "overlays/branch/test.json"])
def test_route_catches_stranded_portable_only(home, repo, relative):
    from agent_flow.storage import digest

    git(repo, "remote", "set-url", "origin", "https://github.com/Example/Library.git")
    record = home / "config/projects" / digest("github.com/example/library") / relative
    record.parent.mkdir(parents=True)
    record.write_text("test-existing")
    shared = route(home)
    result = flow(repo, "init", "--mode", "stealth", "--no-agent", ok=False)
    assert "stranded" in result.stderr and str(home) in result.stderr
    assert record.read_text() == "test-existing"
    assert not (shared / "projects").exists()
    assert not (shared / "config/projects").exists()
