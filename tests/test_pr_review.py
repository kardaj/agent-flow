"""Exercise the installed PR-review command with disposable local tools."""

import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import gettempdir
from types import SimpleNamespace

import pytest
from fakes import ReviewGitHub
from prompt_checks import objects

from agent_flow.adapters import kardaj_review, personal_review, pr_preview
from agent_flow.diff_review import snapshot
from agent_flow.pr_review import PASSES
from agent_flow.pr_review_finalization import save_decisions
from agent_flow.workspace_records import workspace_location


@pytest.mark.parametrize("ids", [[], [0, 0], [1]])
def test_invalid_finalizer_partition_stops_publication(tmp_path, ids):
    with pytest.raises(ValueError):
        save_decisions(
            tmp_path,
            ["code"],
            [{"pass": "code", "index": 0}],
            {"groups": [{"ids": [i], "keep": True, "body": ""} for i in ids]},
        )
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("error", "accepted"),
    [
        (RuntimeError("permission denied"), False),
        (subprocess.TimeoutExpired("gh", 90), False),
        (subprocess.TimeoutExpired("gh", 90), True),
    ],
)
def test_failed_resolution_posts_once_and_can_be_retried(error, accepted, capsys):
    client = ReviewGitHub()
    client.thread["viewerCanResolve"] = False
    client.resolution_error = error
    client.resolve_before_error = accepted

    def verify_ownership(thread, config):
        if not publisher.is_owned_thread(thread, config.repository, config.pull_request_number, config.review_key):
            raise ValueError("foreign review thread")

    publisher = SimpleNamespace(
        GitHubAPIError=RuntimeError,
        RESOLVE_THREAD_MUTATION="mutation ResolveReviewThread",
        fetch_thread=lambda api, thread_id: api.graphql("query Thread", {"id": thread_id})["node"],
        verify_thread_ownership=verify_ownership,
        current_range_comment_concerns=lambda comments, config: comments,
        require_current_range=lambda *args: None,
    )
    personal_review.configure(
        SimpleNamespace(comment_nodes=lambda thread: thread["comments"]["nodes"]), publisher, client.login
    )
    config = SimpleNamespace(
        repository="test-org/test-project",
        pull_request_number=11,
        head_sha="1" * 40,
        base_sha="2" * 40,
        review_key="code",
        signing_private_key="",
    )
    client.thread.update(path="source.py", diffSide="RIGHT", originalLine=2)
    root = client.thread["comments"]["nodes"][0]
    root["body"] = publisher.signed_finding_body(
        "Original discussion",
        repository=config.repository,
        pull_request=config.pull_request_number,
        review_key=config.review_key,
        base_sha=config.base_sha,
        head_sha=config.head_sha,
        path="source.py",
        side="RIGHT",
        line=2,
    )
    root["author"] = {"login": "test-other"}
    pr_preview.allow_manual_resolution(publisher)
    with pytest.raises(ValueError, match="foreign review thread"):
        publisher.resolve_thread(client, config, "T", reason="Fixed.", post_reply=True)
    assert client.writes == []
    root["author"]["login"] = client.login
    if accepted:
        assert publisher.resolve_thread(client, config, "T", reason="Fixed.", post_reply=True)
        assert client.thread["isResolved"]
        assert [write[0] for write in client.writes] == ["POST", "graphql"]
        return
    for _ in range(2):
        assert not publisher.resolve_thread(client, config, "T", reason="Fixed.", post_reply=True)
    ((method, path, payload),) = [write for write in client.writes if write[0] == "POST"]
    assert method == "POST" and path.endswith("/comments/11/replies")
    assert publisher.unsigned_comment_body(payload["body"]) == "Addressed in `1111111`.\n\nFixed."
    assert not client.thread["isResolved"]
    assert "discussion_r11" in capsys.readouterr().out
    client.resolution_error = None
    assert publisher.resolve_thread(client, config, "T", reason="Fixed.", post_reply=True)
    assert client.thread["isResolved"]
    assert [write[0] for write in client.writes] == ["POST", "graphql", "graphql", "graphql"]


@pytest.mark.parametrize("login", ["test-user", "test-app[bot]"])
def test_local_publisher_skips_shared_pr_description_update(monkeypatch, login):
    publisher = SimpleNamespace(
        THREAD_QUERY="author { login }",
        current_range_comment_concerns=lambda comments, config: comments,
        render_finding_body=str,
        publish_code_review_note=lambda api, config, report: api.rest("PATCH", "/pulls/11", {"body": "changed"}),
        GitHubAPIError=RuntimeError,
        RESOLVE_THREAD_MUTATION="mutation ResolveReviewThread",
        fetch_thread=lambda api, thread_id: api.graphql("query Thread", {"id": thread_id})["node"],
        require_current_range=lambda api, cfg: None,
    )
    client = ReviewGitHub(login)
    config = SimpleNamespace(
        repository="test-org/test-project",
        pull_request_number=11,
        head_sha="1" * 40,
        base_sha="2" * 40,
        review_key="code",
        signing_private_key="",
    )

    def verify_ownership(thread, cfg):
        assert publisher.is_owned_thread(thread, cfg.repository, cfg.pull_request_number, cfg.review_key)

    publisher.verify_thread_ownership = verify_ownership
    calls = []

    def publish():
        calls.append("publish")
        publisher.publish_code_review_note(client, None, {})
        client.thread.update(path="source.py", diffSide="RIGHT", originalLine=2)
        root = client.thread["comments"]["nodes"][0]
        root["author"] = {"login": login}
        root["body"] = publisher.signed_finding_body(
            "Original",
            repository=config.repository,
            pull_request=11,
            review_key="code",
            base_sha=config.base_sha,
            head_sha=config.head_sha,
            path="source.py",
            side="RIGHT",
            line=2,
        )
        assert publisher.resolve_thread(client, config, "T", reason="Fixed.", post_reply=True)

    publisher.main = publish
    review = SimpleNamespace(
        PR_REVIEW_KEYS=(),
        PROMPT_FILES={},
        CANONICAL_DOC_REVIEW_KEYS=frozenset(),
        THREADS_QUERY="author { login }",
        comment_nodes=lambda thread: thread["comments"]["nodes"],
    )
    monkeypatch.setenv("PERSONAL_REVIEW_LOGIN", login)
    monkeypatch.delenv("APPROVED_PLAN", raising=False)
    args = ("publish", "test-org/test-project", review, publisher, client, personal_review, pr_preview)
    kardaj_review.run_github_mode(*args)
    monkeypatch.setenv("PERSONAL_REVIEW_LOGIN", "test-other-user")
    with pytest.raises(ValueError, match="publisher who prepared"):
        kardaj_review.run_github_mode(*args)
    assert calls == ["publish"]
    assert [(method, path) for method, path, _ in client.writes] == [
        ("POST", "/repos/test-org/test-project/pulls/11/comments/11/replies"),
        ("graphql", publisher.RESOLVE_THREAD_MUTATION),
    ]
    assert publisher.unsigned_comment_body(client.writes[0][2]["body"]) == "Addressed in `1111111`.\n\nFixed."


@pytest.fixture
def saved_publication(tmp_path, monkeypatch, request):
    github = ReviewGitHub()
    github.thread["viewerCanResolve"] = getattr(request, "param", True)
    mutation = "mutation ResolveReviewThread"

    def require_current_range(api, cfg):
        if github.head != cfg.head_sha:
            raise ValueError("PR head changed")

    publisher = SimpleNamespace(
        GitHubAPIError=RuntimeError,
        render_finding_body=str,
        current_range_comment_concerns=lambda comments, config: comments,
        unsigned_comment_body=str,
        RESOLVE_THREAD_MUTATION=mutation,
        fetch_thread=lambda api, thread_id: api.graphql("query ReviewThread", {"id": thread_id})["node"],
        verify_thread_ownership=lambda thread, config: None,
        has_addressed_reply=lambda *args: False,
        require_current_range=require_current_range,
    )
    config = SimpleNamespace(
        head_sha="1" * 40,
        base_sha="2" * 40,
        signing_private_key="",
        review_key="code",
        repository="test-org/test-project",
        pull_request_number=11,
    )
    preview = pr_preview.PreviewAPI(github, config, [])
    review_path = "/repos/test-org/test-project/pulls/11/reviews"
    comment = {"path": "source.py", "side": "RIGHT", "line": 2, "body": "Original finding"}
    preview.rest("POST", review_path, {"comments": [comment]})
    preview.plan_resolution(
        publisher,
        [{"id": "T", "comments": [{"database_id": 11, "body": "Original discussion"}]}],
        "T",
        reason="Fixed.",
        post_reply=True,
    )
    assert github.writes == []
    plan_path = tmp_path / "approved-plan.json"
    plan_path.write_text(json.dumps(preview.changes))
    monkeypatch.setenv("APPROVED_PLAN", str(plan_path))
    monkeypatch.setenv("PERSONAL_REVIEW_LOGIN", github.login)
    monkeypatch.delenv("FINALIZED_FINDINGS", raising=False)

    def publish(operation):
        publisher.main = lambda: operation(publisher.github_api(config.repository), publisher)
        kardaj_review.run_github_mode(
            "publish",
            config.repository,
            SimpleNamespace(comment_nodes=lambda thread: thread["comments"]["nodes"]),
            publisher,
            github,
            personal_review,
            pr_preview,
        )

    return github, config, publish


@pytest.mark.parametrize("saved_publication", [True, False], indirect=True)
def test_saved_publication_sends_approved_comment_reply_and_resolution(saved_publication):
    github, config, publish = saved_publication
    comments = {"comments": [{"path": "source.py", "side": "RIGHT", "line": 2, "body": "Original finding"}]}
    path = "/repos/test-org/test-project/pulls/11"

    def send(api, publisher):
        finding = comments["comments"][0]
        finding["body"] = publisher.signed_finding_body(
            finding["body"],
            repository=config.repository,
            pull_request=11,
            review_key=config.review_key,
            base_sha=config.base_sha,
            head_sha=config.head_sha,
            path=finding["path"],
            side=finding["side"],
            line=finding["line"],
        )
        api.rest("POST", path + "/reviews", comments)
        publisher.resolve_thread(api, config, "T", reason="Fixed.", post_reply=True)

    publish(send)
    comment, addressed, *mutations = github.writes
    assert comment == ("POST", path + "/reviews", comments)
    assert personal_review.MARKER.search(comment[2]["comments"][0]["body"])[1] == "finding"
    assert addressed[:2] == ("POST", path + "/comments/11/replies")
    body = addressed[2]["body"]
    assert personal_review.MARKER.search(body)[1] == "addressed"
    assert personal_review.MARKER.sub("", body) == "Addressed in `1111111`.\n\nFixed."
    assert mutations == [("graphql", "mutation ResolveReviewThread", {"threadID": "T"})]
    assert github.thread["isResolved"]


def test_saved_publication_refuses_resolution_if_reply_is_followed_by_a_new_head(saved_publication):
    github, config, publish = saved_publication
    github.head_after_reply = "3" * 40
    with pytest.raises(ValueError, match="PR head changed"):
        publish(lambda api, publisher: publisher.resolve_thread(api, config, "T", reason="Fixed.", post_reply=True))
    assert [(method, path) for method, path, _ in github.writes] == [
        ("POST", "/repos/test-org/test-project/pulls/11/comments/11/replies")
    ]
    assert not github.thread["isResolved"]


def test_saved_publication_refuses_unapproved_comment(saved_publication):
    github, _, publish = saved_publication
    with pytest.raises(ValueError, match="Publication changed"):
        publish(
            lambda api, publisher: api.rest(
                "POST",
                "/repos/test-org/test-project/pulls/11/comments",
                {"path": "source.py", "side": "RIGHT", "line": 3, "body": "Original finding"},
            )
        )
    assert github.writes == []


def test_saved_publication_continues_with_approved_finding_after_resolution_denial(saved_publication):
    github, config, publish = saved_publication
    github.resolution_error = RuntimeError("Resource not accessible by integration")

    def send(api, publisher):
        assert not publisher.resolve_thread(api, config, "T", reason="Fixed.", post_reply=True)
        api.rest(
            "POST",
            "/repos/test-org/test-project/pulls/11/reviews",
            {"comments": [{"path": "source.py", "side": "RIGHT", "line": 2, "body": "Original finding"}]},
        )

    publish(send)
    assert not github.thread["isResolved"]
    assert github.writes[-1][1].endswith("/reviews")


def test_saved_publication_preserves_changed_discussion(saved_publication):
    github, config, publish = saved_publication
    github.thread["comments"]["nodes"].append({"databaseId": 12, "body": "Maintainer follow-up"})
    with pytest.raises(ValueError, match="thread changed"):
        publish(lambda api, publisher: publisher.resolve_thread(api, config, "T", reason="Fixed.", post_reply=True))
    assert github.writes == []
    assert not github.thread["isResolved"]


def test_personal_thread_ownership():
    publisher = SimpleNamespace(current_range_comment_concerns=lambda comments, config: comments)
    review = SimpleNamespace(comment_nodes=lambda thread: thread["comments"]["nodes"])
    personal_review.configure(review, publisher, "test-user")
    fields = {
        "repository": "test-org/test-project",
        "pull_request": 68,
        "review_key": "codex-review",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
    }
    args = (fields["repository"], fields["pull_request"], fields["review_key"])
    body = publisher.signed_finding_body("Finding", **fields, path="a.py", side="RIGHT", line=3)
    root = {"author": {"login": "TEST-USER"}, "body": body, "databaseId": 11}
    thread = {"id": "T", "path": "a.py", "diffSide": "RIGHT", "originalLine": 3, "comments": {"nodes": [root]}}
    assert review.is_owned_thread(thread, *args)
    assert publisher.unsigned_comment_body(body) == "Finding"
    assert not review.is_owned_thread(thread, *args[:2], "codex-architecture-review")
    root["author"] = {"login": "test-other"}
    assert not publisher.is_owned_thread(thread, *args)
    root["author"] = {"login": "test-user"}
    for unowned in ("Handwritten", "<!-- codex-review:legacy -->", "<!-- kardaj-review-signature:ci -->"):
        root["body"] = unowned
        assert not review.is_owned_thread(thread, *args)
    root["body"] = body
    reply = {
        "author": {"login": "test-other"},
        "body": publisher.signed_addressed_body("Resolved", **fields, thread_id="T", root_comment_id=11),
    }
    thread["comments"]["nodes"].append(reply)
    assert not review.has_addressed_reply(thread, *args)
    reply["author"] = {"login": "test-user"}
    assert publisher.has_addressed_reply(thread, *args)
    others = [{"user": {"login": "test-other"}, "body": body}]
    own = {"user": root["author"], "body": body}
    assert publisher.current_range_comment_concerns([own, *others], None) == [own]

    review.THREADS_QUERY = publisher.THREAD_QUERY = "author { login }"
    personal_review.configure(review, publisher, "test-app[bot]")
    for query, owns in (
        (review.THREADS_QUERY, review.is_owned_thread),
        (publisher.THREAD_QUERY, publisher.is_owned_thread),
    ):
        for author_type in ("Bot", "User"):
            root["author"] = {"login": "test-app"}
            if "__typename" in query.partition("author {")[2].partition("}")[0]:
                root["author"]["__typename"] = author_type
            assert owns(thread, *args) == (author_type == "Bot")


def executable(path: Path, source: str) -> None:
    path.write_text(f"#!{sys.executable}\n" + source)
    path.chmod(0o755)


def test_publisher_routes_json_write_and_preserves_github_error_status(tmp_path):
    # Stand in for the pinned action's client. The bridge installs its real gh transport here.
    (tmp_path / "common.py").write_text("""
class GitHubAPI:
    def __init__(self, token, repository):
        pass
class GitHubAPIError(Exception):
    pass
""")
    executable(
        tmp_path / "gh",
        """
import json, os, sys
with open("calls.jsonl", "a") as out:
    print(json.dumps([os.environ["GH_REPO"], sys.argv[1:], json.load(sys.stdin)]), file=out)
if os.path.exists("forbidden"):
    sys.exit("Resource not accessible by integration (HTTP 403)")
print('{"id": 11}')
""",
    )
    script = """
from pathlib import Path
from common import GitHubAPIError
from agent_flow.adapters.kardaj_review import github_client
client = github_client("owner/project")
def post():
    return client._request("POST", "https://api.github.com/repos/owner/project/pulls/11/reviews", {"body": "Finding"})
assert post() == {"id": 11}
Path("forbidden").touch()
try:
    post()
except GitHubAPIError as error:
    assert error.args == ("Resource not accessible by integration (HTTP 403)", 403)
else:
    raise AssertionError("Expected the GitHub error to propagate")
"""
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "GH_REPO": "other/project"}
    subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=env, check=True)
    calls = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert (
        calls
        == [
            [
                "owner/project",
                [
                    "api",
                    "--hostname",
                    "github.com",
                    "--method",
                    "POST",
                    "repos/owner/project/pulls/11/reviews",
                    "--input",
                    "-",
                ],
                {"body": "Finding"},
            ]
        ]
        * 2
    )


@pytest.mark.parametrize("case", ["crlf", "filter", "sha256", "alternate-index"])
def test_snapshot_preserves_source_git_context(tmp_path, monkeypatch, case, isolated_git_config):
    repo = tmp_path / "source"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo)

    git("init", "-q", "-b", "main", "--object-format=" + ("sha256" if case == "sha256" else "sha1"))
    if case == "crlf":
        git("config", "core.autocrlf", "true")
    if case == "filter":
        git("config", "filter.upper.clean", "tr a-z A-Z")
        git("config", "filter.upper.smudge", "tr A-Z a-z")
        (repo / ".gitattributes").write_text("data filter=upper\n")
    (repo / "data").write_bytes(b"hello\r\n" if case == "crlf" else b"hello\n")
    (repo / ".gitignore").write_text("alt-only\n")
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test-user@example.org", "commit", "-qm", "base")
    if case == "alternate-index":
        index = tmp_path / "alternate.index"
        shutil.copyfile(repo / ".git/index", index)
        monkeypatch.setenv("GIT_INDEX_FILE", str(index))
        (repo / "alt-only").write_text("staged only in alternate index")
        git("add", "-f", "alt-only")
    before = git("ls-files", "--stage")
    checkout = tmp_path / "snapshot"
    base, head = snapshot(repo, checkout, None, "main")
    assert git("ls-files", "--stage") == before
    assert (checkout / "data").read_bytes() == (repo / "data").read_bytes()
    if case == "alternate-index":
        assert (checkout / "alt-only").read_text() == "staged only in alternate index"
    else:
        assert head == base


@pytest.mark.parametrize("change", ["loader.py", "pyproject.toml", "guide.md", "MANIFEST.in"])
def test_documentation_diff_prompt_selects_examples_and_incoming_references(tmp_path, isolated_git_config, change):
    from agent_flow.config import load_config
    from agent_flow.pr_review import review_jobs

    root = tmp_path / "source"
    root.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    git("init", "-q")
    (root / "agent-flow.config").write_text(
        '[documentation]\n"example.py"={role="usage-example"}\n"rollout.md"={role="plan"}\n'
        '"policy.md"={role="standard",label="architecture"}\n"vendor.md"={exclude=true}\n'
    )
    (root / "rollout.md").write_text("# Loader compatibility")
    (root / "policy.md").write_text("# Architecture")
    (root / "vendor.md").write_text("# External")
    (root / "example.py").write_text("from loader import load")
    (root / "index.md").write_text("[guide](guide.md#old)")
    (root / "guide.md").write_text("# Old")
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test@example.org", "commit", "-qm", "test base")
    base = git("rev-parse", "HEAD")
    (root / change).write_text("# New")
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test@example.org", "commit", "-qm", "test head")
    prompts = tmp_path / ".github/prompts"
    prompts.mkdir(parents=True)
    for _, filename, _ in PASSES.values():
        (prompts / filename).write_text("Review the diff")
    jobs = review_jobs(load_config(root), ["policy.md"], tmp_path, tmp_path, {"BASE_SHA": base}, "review")
    inputs = jobs["codex-canonical-docs-review"]["CANONICAL_DOCS"].splitlines()
    assert jobs["codex-architecture-review"]["CANONICAL_DOCS"] == "policy.md"
    prompt = (prompts / "canonical-docs-review-prompt.md").read_text()
    if change in {"pyproject.toml", "MANIFEST.in"}:
        assert sorted(inputs) == ["policy.md", "rollout.md"]
        assert "example.py" not in prompt
    elif change == "loader.py":
        assert sorted(inputs) == ["example.py", "policy.md", "rollout.md"]
        assert {"usage-example", "plan"} <= {
            row["role"] for row in objects(prompt) if row.get("label", "") is None and "role" in row
        }
        assert "example.py" in prompt and "loader.py: repository guidance" in prompt
    else:
        assert "guide.md#old" in prompt and "missing heading" in prompt


def register_testing_guide(repo: Path, *, mapped: bool) -> None:
    with (repo / "agent-flow.config").open("a") as stream:
        if mapped:
            stream.write('[documentation]\n"guide.md"={role="standard", label="testing"}\n')
        else:
            stream.write('[canonical_docs.testing]\npaths = ["guide.md"]\n')
    (repo / "guide.md").write_text("Feature testing rules")


@pytest.mark.parametrize("selection", ["working", "workspace", "external", "registered"])
def test_local_diff_preview_uses_isolated_snapshot(tmp_path, selection, isolated_git_config, monkeypatch):
    branch = selection != "working"
    options = []
    repo = tmp_path / "source"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo)

    git("init", "-q", "-b", "main")
    (repo / "agent-flow.config").write_text('[project]\nflavor = "python-lib"\n')
    (repo / ".gitignore").write_text("ignored\n" + ("experiments/\n" if not branch else ""))
    (repo / "deleted").touch()
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test-user@example.org", "commit", "-qm", "base")
    merge_base = git("rev-parse", "HEAD").decode().strip()
    git("switch", "-qc", "feature")
    if branch:
        options = ["--workspace", "unrelated"]
        home = tmp_path / "work-home"
        monkeypatch.setenv("AGENT_FLOW_HOME", str(home))
        monkeypatch.setenv("AGENT_FLOW_STATE_HOME", str(tmp_path / "state"))
        unrelated = workspace_location("unrelated", home)
        unrelated.store.mkdir(parents=True)
        unrelated.state.mkdir(parents=True)
        clones = unrelated.store / "clones"
        clones.mkdir()
        unrelated.binding.write_text(json.dumps({"path": str(clones)}))
        unrelated.record.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "id": "unrelated",
                    "branch": "feature/unrelated",
                    "members": [{"repository": "example/other", "role": "changed"}],
                }
            )
        )
        catalog = home / "config/repos.toml"
        catalog.parent.mkdir()
        catalog.write_text('schema_version = 1\n[repos."example/other"]\ntrunk = "main"\n')
        monkeypatch.setenv("AGENT_FLOW_REPOS_CONFIG", str(catalog))
        register_testing_guide(repo, mapped=selection == "workspace")
        if selection == "external":
            external = tmp_path / "external.config"
            (repo / "agent-flow.config").rename(external)
            options = ["--config", str(external)]
            unrelated_project = home / "projects/broken-registration"
            unrelated_project.mkdir(parents=True)
            (unrelated_project / "project.json").write_text("{}")
        elif selection == "registered":
            registration = home / "projects/test-repo"
            registration.mkdir(parents=True)
            registration.joinpath("project.json").write_text(
                json.dumps({"schema_version": 1, "id": "test-repo", "remotes": ["github.com/example/library"]})
            )
            (repo / "agent-flow.config").rename(registration / "agent-flow.config")
            git("remote", "add", "origin", "test-alias:library")
            git("config", "--global", "url.https://github.com/example/.insteadOf", "test-alias:")
            git("config", "--global", "url.https://github.com/other/.insteadOf", "https://github.com/example/")
            options = ["--mode", "stealth"]
        if selection in {"registered", "external"}:
            (repo / "agent-flow.config").symlink_to(tmp_path / "outside.config")
            (tmp_path / "outside.config").write_text('[project]\nflavor = "python-lib"\n')
    else:
        (repo / "integration").touch()
        git("add", "integration")
        git("-c", "user.name=test-user", "-c", "user.email=test-user@example.org", "commit", "-qm", "integration base")
        merge_base = git("rev-parse", "HEAD").decode().strip()
        git("update-ref", "refs/remotes/origin/integration", merge_base)
        git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/integration")
    (repo / "feature").write_text("committed")
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test-user@example.org", "commit", "-qm", "feature")
    requested_head = git("rev-parse", "feature").decode().strip()
    if branch:
        git("switch", "-q", "main")
        (repo / "base-only").touch()
        git("add", "base-only")
        git("-c", "user.name=test-user", "-c", "user.email=test-user@example.org", "commit", "-qm", "advance base")
    (repo / "feature").write_text("staged")
    git("add", "feature")
    (repo / "feature").write_text("working")
    (repo / "deleted").unlink()
    (repo / "fresh file").write_text("only in the working tree\n")
    (repo / "ignored").touch()
    before = git("status", "--porcelain=v1")
    blob = git("hash-object", "fresh file").decode().strip()

    def assert_blob_absent():
        probe = subprocess.run(["git", "cat-file", "-e", blob], cwd=repo, capture_output=True)
        assert probe.returncode != 0

    assert_blob_absent()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    prompts = tmp_path / "action/.github/prompts"
    prompts.mkdir(parents=True)
    for _, filename, _ in PASSES.values():
        (prompts / filename).write_text("test prompt")
    actions = prompts.parent / "actions/codex-review"
    actions.mkdir(parents=True)
    (actions / "publish.py").touch()
    (actions / "review.py").write_text("""
import json, os, subprocess
from types import SimpleNamespace
Configuration = SimpleNamespace
PR_REVIEW_KEYS = ()
PROMPT_FILES = {}
CANONICAL_DOC_REVIEW_KEYS = frozenset()
def prompt_file_for_review(key):
    return key
def prepare_review(config):
    assert config.pull_request_number == 0
    if config.review_key == "codex-test-design-review":
        assert config.canonical_docs == ("guide.md",)
        assert (config.repository_root / "guide.md").read_text() == "Feature testing rules"
    if os.environ["TARGET_KIND"] == "branch":
        assert config.head_sha == os.environ["REQUESTED_HEAD"]
    assert config.base_sha == os.environ["REQUESTED_BASE"]
    root = config.output_root / "bundle/inputs"
    root.mkdir(parents=True)
    snapshot_metadata(None, config, root / "metadata.json")
    assert json.loads((root / "metadata.json").read_text())["head_sha"] == config.head_sha
    snapshot_threads(None, config, root / "threads.json")
    assert json.loads((root / "threads.json").read_text()) == {"threads": [], "resolved_threads": []}
    diff = subprocess.check_output(["git", "diff", config.base_sha, config.head_sha], cwd=config.repository_root)
    assert (b"+committed" if os.environ["TARGET_KIND"] == "branch" else b"+working") in diff
    assert b"base-only" not in diff
    if config.review_key == "codex-test-design-review":
        assert json.loads((root / "metadata.json").read_text())["canonical_documents"] == ["guide.md"]
    (root / "review.diff").write_bytes(diff)
def parse_canonical_docs(value, key):
    return tuple(value.splitlines())
def finalize_review(config):
    pass
""")
    (actions / "codex_cli.py").write_text("""
import json, os
from pathlib import Path
from types import SimpleNamespace
def load_configuration():
    return os.environ["REVIEW_KEY"]
def execute(key):
    finding = {"priority": "P2", "title": "Feature issue", "body": "Check the new line.", "path": "feature", "side": "RIGHT", "line": 1}
    if key == "codex-review":
        diff = (Path(os.environ["OUTPUT_ROOT"]) / "bundle/inputs/review.diff").read_text()
        if "+only in the working tree" in diff:
            finding["path"] = "fresh file"
    dropped = {**finding, "title": "Discarded candidate", "body": "Discard this explanation."}
    related = {**finding, "title": "Related candidate"}
    independent = {**finding, "title": "Independent issue", "body": "Separate concern."}
    result = {"findings": [finding, dropped, related, independent] if key == "codex-review" else []}
    if key == "finalizer":
        result = {"groups": [{"ids": [3], "keep": True, "body": ""}, {"ids": [0, 2], "keep": True, "body": "Finalized explanation."}, {"ids": [1], "keep": False, "body": ""}]}
    Path(os.environ["OUTPUT_LAST_MESSAGE"]).write_text(json.dumps(result))
    return SimpleNamespace(status="success")
""")
    archive = tmp_path / "action.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(tmp_path / "action", arcname="pinned")
    executable(
        bin_dir / "gh",
        f"import sys\nassert 'tarball' in sys.argv[-1]\nsys.stdout.buffer.write(open({str(archive)!r},'rb').read())",
    )
    executable(
        bin_dir / "uv",
        """
import os, sys
from pathlib import Path
assert sys.argv[-1] in ("local-review", "finalize")
Path(os.environ["TEST_REVIEW_STARTED"]).touch()
root = Path(os.environ["REPOSITORY_ROOT"])
branch = os.environ["TARGET_KIND"] == "branch"
if branch:
    assert os.environ["HEAD_SHA"] == os.environ["REQUESTED_HEAD"]
prompts = [p.read_text() for p in Path(".github/prompts").glob("*")]
assert any("python-lib" in body for body in prompts)
assert all("diff-review refresh DIRECTORY" not in body for body in prompts)
assert (root / "feature").read_text() == ("committed" if branch else "working")
assert (root / "fresh file").exists() != branch
assert (root / "deleted").exists() == branch
assert not (root / "ignored").exists()
os.execv(sys.executable, [sys.executable, "-I", *sys.argv[-2:]])
""",
    )
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "TARGET_KIND": "branch" if branch else "working",
        "TEST_REVIEW_STARTED": str(tmp_path / "review-started"),
        "REQUESTED_HEAD": requested_head,
        "REQUESTED_BASE": merge_base,
        "PR_NUMBER": "99",
    }
    result = subprocess.run(
        [
            "agent-flow",
            *options,
            "diff-review",
            *(["feature", "--base", "main"] if branch else []),
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    if selection == "external":
        started = Path(env["TEST_REVIEW_STARTED"])
        started.unlink()
        refused = subprocess.run(
            ["agent-flow", "--mode", "embedded", "diff-review", "feature", "--base", "main"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
        assert refused.returncode and "agent-flow.config must resolve inside the source checkout" in refused.stderr
        assert not started.exists()
    preview = Path(result.stdout.strip().split("Preview saved to ")[-1])
    expected_root = Path("/private/tmp") if Path("/private/tmp").is_dir() else Path(gettempdir()).resolve()
    assert preview.parent.parent == expected_root
    assert preview.parent.name.startswith("agent-flow-review-diff-")
    saved = Path(shutil.move(str(preview.parent), tmp_path / "saved"))
    assert saved.stat().st_mode & 0o077 == 0
    preview_text = (saved / "preview.md").read_text()
    assert preview_text.count("No findings.") == (3 if branch else 2)
    assert "[P2] Feature issue" in preview_text and "Finalized explanation." in preview_text
    assert preview_text.index("[P2] Feature issue") < preview_text.index("[P2] Independent issue")
    assert "Discarded candidate" not in preview_text and "Check the new line." not in preview_text
    expected_path = "feature" if branch else "fresh file"
    assert f"`{expected_path}` · RIGHT line 1" in preview_text
    assert b"preview.md" not in git("ls-files", "--others", "--exclude-standard")
    assert_blob_absent()
    assert git("status", "--porcelain=v1") == before
    assert git("show", ":feature") == b"staged"


def test_unresolved_index_refuses_working_tree_review(tmp_path, isolated_git_config):
    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.org", *args], cwd=tmp_path
        )

    git("init", "-q", "-b", "main")
    path = tmp_path / "guide"
    for branch in ("base", "feature", "main"):
        if branch == "feature":
            git("switch", "-qc", branch)
        elif branch == "main":
            git("switch", "-q", branch)
        path.write_text(branch + "\n")
        git("add", "guide")
        git("commit", "-qm", branch)
    with pytest.raises(subprocess.CalledProcessError):
        git("merge", "feature")
    index = tmp_path / ".git/index"
    assert git("ls-files", "-u") and b"<<<<<<<" in path.read_bytes()
    before = index.read_bytes(), path.read_bytes()
    result = subprocess.run(
        ["agent-flow", "diff-review", "--base", "main"], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode and "Resolve index conflicts" in result.stderr
    assert (index.read_bytes(), path.read_bytes()) == before


def test_working_tree_review_refuses_omitted_tracked_path(tmp_path, isolated_git_config):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path)

    git("init", "-q", "-b", "main")
    tracked = tmp_path / "guide"
    tracked.write_text("Committed guidance\n")
    git("add", "guide")
    git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
    git("update-index", "--skip-worktree", "guide")
    tracked.unlink()
    index = tmp_path / ".git/index"
    before = index.read_bytes()
    result = subprocess.run(
        ["agent-flow", "diff-review", "--base", "main", "--output", "preview"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode and "requires a full checkout" in result.stderr
    assert index.read_bytes() == before and not tracked.exists()
    assert not (tmp_path / "preview").exists()


def test_snapshot_materializes_selected_submodule_revision(tmp_path, isolated_git_config):
    def git(root, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.org", *args], cwd=root
        )

    repo, module = tmp_path / "source", tmp_path / "module"
    for path in (repo, module):
        path.mkdir()
        git(path, "init", "-q")
    (module / "guide.md").write_text("selected")
    git(module, "add", ".")
    git(module, "commit", "-qm", "guide")
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", str(module), "docs")
    git(repo, "commit", "-qm", "record gitlink")
    git(repo, "config", "submodule.docs.ignore", "all")
    untracked = repo / "docs/notes"
    untracked.write_text("pending")
    guide = repo / "docs/guide.md"
    for state in ("untracked", "unstaged", "staged"):
        if state == "unstaged":
            untracked.unlink()
            guide.write_text("pending")
        elif state == "staged":
            git(repo / "docs", "add", "guide.md")
        with pytest.raises(ValueError, match="submodule docs.*uncommitted"):
            snapshot(repo, tmp_path / state, None, "HEAD")
    (repo / "docs/guide.md").write_text("later")
    git(repo / "docs", "commit", "-qam", "later guide")
    snapshot(repo, tmp_path / "review", "HEAD", "HEAD")
    assert (tmp_path / "review/docs/guide.md").read_text() == "selected"
    assert (repo / "docs/guide.md").read_text() == "later"
    git(repo, "submodule", "deinit", "-f", "--", "docs")
    with pytest.raises(ValueError, match="submodule.*docs"):
        snapshot(repo, tmp_path / "unavailable", "HEAD", "HEAD")


def test_resolution_only_pass_skips_history_reads_and_keeps_thread_decisions(tmp_path):
    history = SimpleNamespace(paginate=lambda path: pytest.fail(f"Unexpected history scan: {path}"))

    def publish(api, config, report, scope, threads):
        assert api.paginate("/reviews") == []
        assert api.paginate("/comments") == []
        return report

    publisher = SimpleNamespace(publish_findings=publish)
    kardaj_review.use_selected_findings(publisher)
    (tmp_path / "selected-findings.json").write_text("{}")
    resolution = {"thread_id": "T", "status": "RESOLVED"}
    report = {"findings": [{"body": "Discarded"}], "thread_resolutions": [resolution]}
    selected = publisher.publish_findings(history, SimpleNamespace(bundle_root=tmp_path), report, {}, [])
    assert selected == {"findings": [], "thread_resolutions": [resolution]}


def test_finalized_findings_preserve_anchors_and_thread_decisions(tmp_path):
    config = SimpleNamespace(bundle_root=tmp_path)
    publisher = SimpleNamespace(publish_findings=lambda api, config, report, scope, threads: report)
    kardaj_review.use_selected_findings(publisher)
    (tmp_path / "selected-findings.json").write_text(json.dumps({"1": "Merged evidence", "2": ""}))
    findings = [{"line": n, "body": "Original"} for n in (10, 11, 12)]
    report = {"findings": findings, "thread_resolutions": [{"thread_id": "T", "status": "OPEN"}]}
    selected = publisher.publish_findings(None, config, report, {}, [])
    assert selected["findings"] == [{"line": 11, "body": "Merged evidence"}, findings[2]]
    assert selected["thread_resolutions"] == report["thread_resolutions"]
    assert report["findings"] == findings


@pytest.mark.parametrize(
    ("flavor", "fail", "preview", "guidance"),
    [
        ("python-lib", False, False, "none"),
        ("python-backend", False, False, "canonical"),
        ("python-lib", False, False, "mapped-architecture"),
        ("python-lib", False, False, "mapped-behavior"),
        ("python-lib", True, False, "none"),
        ("python-backend", False, True, "both"),
        ("python-lib", False, True, "checklist"),
        ("python-lib", False, True, "distinct"),
    ],
)
def test_configured_pass_publication(tmp_path, flavor, fail, preview, guidance):
    keys = [key for key in PASSES if key != "codex-test-design-review" or guidance != "none"]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    trusted = tmp_path / "action/.github/prompts"
    trusted.mkdir(parents=True)
    if preview and guidance == "both":
        # Run the real preview bridge for the changed-head case, with a small
        # stand-in for the upstream action and the existing fake gh transport.
        modules = trusted.parent / "actions/codex-review"
        modules.mkdir(parents=True)
        (modules / "review.py").write_text(
            "PROMPT_FILES = {}\nPR_REVIEW_KEYS = ()\nCANONICAL_DOC_REVIEW_KEYS = frozenset()\nTHREADS_QUERY = ''\n"
        )
        (modules / "common.py").write_text("""
class GitHubAPI:
    def __init__(self, token, repository):
        self.owner, self.repository = repository.split("/")
    def graphql(self, query, variables):
        return self._request("POST", "graphql", {"query": query, "variables": variables})["data"]
    def rest(self, method, path):
        return self._request(method, path.lstrip("/"), None)
""")
        (modules / "publish.py").write_text("""
import json
from types import SimpleNamespace
Configuration = SimpleNamespace
THREAD_QUERY = ""
render_finding_body = str
current_range_comment_concerns = lambda comments, config: comments
def read_json_object(path, label):
    return json.loads(path.read_text())
def validate_bundle(config): pass
def validate_snapshot_owners(*args): pass
def validate_review(*args, **kwargs): pass
def validate_resolution_safety(*args): pass
def publish_findings(*args): raise AssertionError("Unexpected findings after a head change")
def require_current_range(api, config):
    pr = api.rest("GET", f"/repos/{config.repository}/pulls/{config.pull_request_number}")
    if pr["head"]["sha"] != config.head_sha:
        raise ValueError("The live PR head differs from the saved review")
""")
    for _, filename, _ in PASSES.values():
        (trusted / filename).write_text("Review the diff.\n")
    archive = tmp_path / "action.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(tmp_path / "action", arcname="pinned")
    executable(
        bin_dir / "gh",
        """
import json, os, sys
from pathlib import Path
if "tarball" in sys.argv[-1]:
    assert os.environ["GH_REPO"] == "kardaj-hq/github-actions"
    sys.stdout.buffer.write(Path(os.environ["ARCHIVE"]).read_bytes())
elif "graphql" in sys.argv:
    query = json.load(sys.stdin)["query"] if "--input" in sys.argv else sys.argv[-1]
    assert "viewer { login }" in query
    print(json.dumps({"data": {"viewer": {"login": os.environ["TEST_PUBLISHER"]}}}))
else:
    assert sys.argv[-1] == "repos/test-org/test-project/pulls/68"
    print(json.dumps({"state": "open", "base": {"sha": "a"*40, "repo": {"full_name":"test-org/test-project"}}, "head": {"sha": os.environ.get("TEST_LIVE_HEAD", "b"*40)}}))
""",
    )
    executable(
        bin_dir / "git",
        """
import os, sys
from pathlib import Path
assert not any("credential.helper" in arg for arg in sys.argv)
if "remote" in sys.argv and "add" in sys.argv:
    assert sys.argv[-3:] == ["add", "origin", "git@github.com:test-org/test-project.git"]
if "--show-toplevel" in sys.argv:
    print(Path.cwd())
if "--absolute-git-dir" in sys.argv:
    print(Path.cwd()/".git")
if "symbolic-ref" in sys.argv:
    sys.exit(1)
if "--verify" in sys.argv:
    print("a"*40)
if "diff" in sys.argv:
    sys.stdout.write("loader.py\\0")
if "ls-files" in sys.argv and "--cached" in sys.argv:
    sys.stdout.write("".join(p.name+"\\0" for p in Path.cwd().iterdir() if p.is_file()))
if "checkout" in sys.argv:
    Path("agent-flow.config").write_text('[project]\\nflavor = "' + os.environ["FLAVOR"] + '"\\n')
    with Path("agent-flow.config").open("a") as out:
        if os.environ["GUIDANCE"].startswith("mapped-"):
            Path("README.md").write_text("# Library")
            label = os.environ["GUIDANCE"].removeprefix("mapped-")
            out.write('[documentation]\\n"README.md"={role="reference", label="' + label + '"}\\n"guide.md"={role="standard", label="testing"}')
        else:
            out.write('[canonical_docs.library]\\npaths = ["README.md"]')
        if os.environ["GUIDANCE"] in ("canonical", "both", "distinct"):
            out.write('\\n[canonical_docs.testing]\\npaths = ["guide.md", "tests.md"]')
        if os.environ["GUIDANCE"] == "distinct":
            out.write('\\n[test_review]\\nchecklist_path = "checklist.md"\\nchecklist_section = "Testing principles"')
            Path("checklist.md").write_text("# Testing principles")
        if os.environ["GUIDANCE"] in ("checklist", "both"):
            out.write('\\n[test_review]\\nchecklist_path = "tests.md"\\nchecklist_section = "Testing principles"')
        Path("guide.md").write_text("# Test design")
        Path("tests.md").write_text("# Testing principles")
""",
    )
    executable(
        bin_dir / "uv",
        """
import json, os, sys
from pathlib import Path
mode = sys.argv[-1]
key = os.environ.get("REVIEW_KEY")
if mode == "preview" and "TEST_LIVE_HEAD" in os.environ:
    os.execv(sys.executable, [sys.executable, "-I", *sys.argv[-2:]])
if mode == "review":
    assert "CODEX_REVIEW_SIGNING_PRIVATE_KEY" not in os.environ
    guidance = os.environ["GUIDANCE"]
    if guidance.startswith("mapped-"):
        test_docs = "guide.md"
        if key == "codex-canonical-docs-review":
            prompt = Path(".github/prompts/canonical-docs-review-prompt.md").read_text()
            label = {"mapped-architecture": "architecture", "mapped-behavior": "behavior"}[guidance]
            inventory = next(json.loads(line) for line in prompt.splitlines() if line.startswith("{") and '"entries"' in line)
            assert any(row.get("role")=="reference" and row.get("label")==label for row in inventory["entries"])
            assert "README.md" in prompt
    else:
        test_docs = {"none": "", "canonical": "guide.md\\ntests.md", "both": "guide.md\\ntests.md", "checklist": "tests.md", "distinct": "guide.md\\ntests.md\\nchecklist.md"}[guidance]
    docs = "README.md" + ("\\n" + test_docs if test_docs else "")
    assert os.environ["CANONICAL_DOCS"] == {"codex-review":"", "codex-test-design-review":test_docs}.get(key, docs)
    if key == "codex-test-design-review":
        prompt = Path(".github/prompts/test-design-review-prompt.md").read_text()
        assert ("Testing principles" in prompt) == (os.environ["GUIDANCE"] in ("checklist", "both", "distinct"))
        assert "{{CANONICAL_DOCS}}" in prompt
    if os.environ["FAIL"] == key:
        sys.exit(1)
    bundle = Path(os.environ["OUTPUT_ROOT"]) / "bundle"
    (bundle / "inputs").mkdir(parents=True)
    (bundle / "inputs/review.diff").write_text("test diff")
    (bundle / "inputs/threads.json").write_text('{"threads":[],"resolved_threads":[]}')
    (bundle / "inputs/review-scope.json").write_text('{}')
    titles = {"codex-review": ["An accepted write can look rejected", "An independent error"], "codex-architecture-review": ["A later refusal hides an earlier write", "Speculative cleanup"], "codex-canonical-docs-review": []}
    titles["codex-test-design-review"] = ["A test bypasses the production writer"]
    findings = [{"title": title, "path": "src.py", "line": 10+i} for i, title in enumerate(titles[key])]
    if key == "codex-test-design-review":
        findings[0]["path"] = "tests.py" if os.environ["GUIDANCE"] == "canonical" else "SRC.py"
    (bundle / "review.json").write_text(json.dumps({"findings": findings, "thread_resolutions": []}))
elif mode == "finalize":
    root = Path(os.environ["OUTPUT_ROOT"])
    assert os.environ["CODEX_MODEL"] == "gpt-6.2-sol" and os.environ["REASONING_EFFORT"] == "medium"
    prompt = (root / "input/prompt.md").read_text()
    assert "test diff" in prompt and "A later refusal" in prompt
    groups = [{"ids": [0,2], "keep": True, "body": "Combined evidence"}, {"ids":[1], "keep":True, "body":""}, {"ids":[3], "keep":False, "body":""}]
    if os.environ["GUIDANCE"] != "none":
        assert "A test bypasses the production writer" in prompt
        groups.append({"ids":[4],"keep":True,"body":""})
    (root / "bundle/review.json").write_text(json.dumps({"groups": groups}))
elif mode == "preview":
    assert "CODEX_REVIEW_SIGNING_PRIVATE_KEY" not in os.environ
    keys = json.loads(os.environ["PASS_KEYS"])
    plan = {key: [] for key in keys}
    plan["codex-review"] = [json.loads(os.environ["TEST_RESOLUTION"])]
    Path(os.environ["PLAN_PATH"]).write_text(json.dumps(plan))
else:
    assert "CODEX_REVIEW_SIGNING_PRIVATE_KEY" not in os.environ
    assert os.environ["PERSONAL_REVIEW_LOGIN"] == os.environ["TEST_PUBLISHER"]
    if mode == "publish":
        import time
        directory = Path(os.environ["EVENTS"]).parent
        ready = {"codex-review", "codex-architecture-review", "codex-canonical-docs-review"}
        if os.environ["GUIDANCE"] == "canonical":
            ready.add("codex-test-design-review")
        if key == "codex-test-design-review" and key not in ready:
            assert (directory / "codex-review.done").exists(), "Overlapping paths published out of order"
        (directory / (key + ".started")).touch()
        deadline = time.monotonic() + 10
        while not all((directory / (name + ".started")).exists() for name in ready):
            assert time.monotonic() < deadline, "Independent publishers did not overlap"
            time.sleep(0.02)
        bundle = Path(os.environ["OUTPUT_ROOT"])
        assert bundle.name in {"bundle", key}
        if os.environ["TEST_SAVED"] == "1":
            expected = [json.loads(os.environ["TEST_RESOLUTION"])] if key == "codex-review" else []
            assert json.loads(Path(os.environ["APPROVED_PLAN"]).read_text()) == expected
        assert os.environ["FINALIZED_FINDINGS"] == "1"
        assert json.loads((bundle / "selected-findings.json").read_text()) == {"codex-review":{"0":"Combined evidence", "1":""}, "codex-test-design-review":{"0":""}}.get(key,{})
        (directory / (key + ".done")).touch()
with Path(os.environ["EVENTS"]).open("a") as out:
    out.write(json.dumps([mode, key]) + "\\n")
""",
    )
    events = tmp_path / "events"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "ARCHIVE": str(archive),
        "CODEX_REVIEW_SIGNING_PRIVATE_KEY": "test-key",
        "FLAVOR": flavor,
        "GUIDANCE": guidance,
        "TEST_PUBLISHER": "test-app[bot]" if flavor == "python-backend" else "test-user",
        "EVENTS": str(events),
        "TEST_SAVED": "1" if preview else "0",
        "TEST_RESOLUTION": json.dumps(
            {
                "kind": "resolve",
                "thread": "T",
                "root": 11,
                "digest": "d" * 64,
                "reply": "Addressed in the reviewed change.",
            }
        ),
        "FAIL": "codex-review" if fail else "",
    }

    def invoke(*args):
        return subprocess.run(
            ["agent-flow", "diff-review", *args], cwd=tmp_path, env=env, capture_output=True, text=True
        )

    url = "https://github.com/test-org/test-project/pull/68"
    if preview:
        del env["CODEX_REVIEW_SIGNING_PRIVATE_KEY"]
        result = invoke(url, "--dry-run", "--output", "preview")
        assert result.returncode == 0, result.stderr
        calls = [json.loads(line)[0] for line in events.read_text().splitlines()]
        assert calls == ["review"] * len(keys) + ["finalize", "preview"]
        report = tmp_path / "preview/preview.md"
        saved = report.read_text()
        assert f"Attempt to resolve [thread]({url}#discussion_r11)" in saved
        assert "Addressed in the reviewed change." in saved
        assert "Canonical docs review" in saved
        assert "Test design review" in saved
        report.write_text(saved + "edited")
        assert invoke("publish", "preview").returncode != 0
        report.write_text(saved)
        events.write_text("")
        to_publish = "preview"
        if guidance == "both":
            metadata = report.with_name("review.json")
            meta = json.loads(metadata.read_text())
            assert meta["version"] == 5
            metadata.write_text(json.dumps({**meta, "version": 4}))
            plan_path = report.with_name("plan.json")
            old_plan = json.loads(plan_path.read_text())
            old_reply = "✅ Resolved in `bbbbbbb`.\n\nFixed."
            old_plan["codex-review"][0]["reply"] = old_reply
            plan_path.write_text(json.dumps(old_plan))
            report.write_text(
                saved.replace("Attempt to resolve", "Resolve").replace("Addressed in the reviewed change.", old_reply)
            )
            old_bytes = report.read_bytes()
            assert invoke("publish", "preview").returncode != 0
            events.write_text("")
            renewed = invoke("refresh", "preview", "--output", "renewed")
            assert renewed.returncode == 0, renewed.stderr
            assert [json.loads(line)[0] for line in events.read_text().splitlines()] == ["preview"]
            assert report.read_bytes() == old_bytes
            assert (tmp_path / "renewed/preview.md").read_text() == saved
            assert json.loads((tmp_path / "renewed/review.json").read_text())["version"] == 5
            env["TEST_LIVE_HEAD"] = "c" * 40
            stale = invoke("refresh", "renewed", "--output", "obsolete")
            assert stale.returncode and "The live PR head differs from the saved review" in stale.stderr
            assert not (tmp_path / "obsolete").exists()
            del env["TEST_LIVE_HEAD"]
            to_publish = "renewed"
            events.write_text("")
        result = invoke("publish", to_publish)
        assert result.returncode == 0, result.stderr
        calls = [json.loads(line)[0] for line in events.read_text().splitlines()]
        assert calls == ["preview", "preflight"] + ["publish"] * len(keys)
        return
    result = invoke(url)
    assert (result.returncode != 0) == fail, result.stderr
    calls = [json.loads(line) for line in events.read_text().splitlines()]
    assert calls[0] == ["preflight", None]
    publications = [key for mode, key in calls if mode == "publish"]
    assert sorted(publications) == ([] if fail else sorted(keys))
    if not fail:
        assert {key for mode, key in calls if mode == "review"} == set(keys)
