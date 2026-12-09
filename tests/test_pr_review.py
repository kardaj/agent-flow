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

from agent_flow.adapters import kardaj_review, personal_review
from agent_flow.pr_review import PASSES
from agent_flow.pr_review_finalization import save_decisions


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


def test_local_publisher_skips_shared_pr_description_update(monkeypatch):
    publisher = SimpleNamespace(
        current_range_comment_concerns=lambda comments, config: comments,
        render_finding_body=str,
        publish_code_review_note=lambda *args: pytest.fail("Unexpected PR description update"),
    )
    client = SimpleNamespace(rest=lambda method, path: {"login": "test-user", "type": "User"})
    publisher.main = lambda: publisher.publish_code_review_note(client, None, {})
    review = SimpleNamespace(PR_REVIEW_KEYS=(), PROMPT_FILES={}, CANONICAL_DOC_REVIEW_KEYS=frozenset())
    modules = {"review": review, "publish": publisher, "personal_review": personal_review}
    monkeypatch.setattr(kardaj_review, "import_module", modules.__getitem__)
    monkeypatch.setattr(kardaj_review, "github_client", lambda repo: client)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setenv("GITHUB_REPOSITORY", "test-org/test-project")
    monkeypatch.setenv("PERSONAL_REVIEW_LOGIN", "test-user")
    monkeypatch.delenv("APPROVED_PLAN", raising=False)
    kardaj_review.main("publish")
    monkeypatch.setenv("PERSONAL_REVIEW_LOGIN", "test-other-user")
    with pytest.raises(ValueError, match="user who prepared"):
        kardaj_review.main("publish")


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


def executable(path: Path, source: str) -> None:
    path.write_text(f"#!{sys.executable}\n" + source)
    path.chmod(0o755)


@pytest.mark.parametrize("branch", [False, True])
def test_local_diff_preview_uses_isolated_snapshot(tmp_path, branch):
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
    git("switch", "-qc", "feature")
    (repo / "feature").write_text("committed")
    git("add", "feature")
    git("-c", "user.name=test-user", "-c", "user.email=test-user@example.org", "commit", "-qm", "feature")
    (repo / "feature").write_text("staged")
    git("add", "feature")
    (repo / "feature").write_text("working")
    (repo / "deleted").unlink()
    (repo / "fresh file").touch()
    (repo / "ignored").touch()
    before = git("status", "--porcelain=v1")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    prompts = tmp_path / "action/.github/prompts"
    prompts.mkdir(parents=True)
    for _, filename, _ in PASSES.values():
        (prompts / filename).write_text("test prompt")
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
assert sys.argv[-1] == "local-review"
root = Path(os.environ["REPOSITORY_ROOT"])
branch = os.environ["TARGET_KIND"] == "branch"
assert (root / "feature").read_text() == ("committed" if branch else "working")
assert (root / "fresh file").exists() != branch
assert (root / "deleted").exists() == branch
assert not (root / "ignored").exists()
out = Path(os.environ["OUTPUT_ROOT"]) / "bundle"
out.mkdir(parents=True)
(out / "review.json").write_text('{"findings": []}')
""",
    )
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "TARGET_KIND": "branch" if branch else "working"}
    result = subprocess.run(
        ["agent-flow", "diff-review", *(["feature"] if branch else []), "--base", "main"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    preview = Path(result.stdout.strip().split("Preview saved to ")[-1])
    expected_root = Path("/private/tmp") if Path("/private/tmp").is_dir() else Path(gettempdir()).resolve()
    assert preview.parent.parent == expected_root
    assert preview.parent.name.startswith("agent-flow-review-diff-")
    saved = Path(shutil.move(str(preview.parent), tmp_path / "saved"))
    assert saved.stat().st_mode & 0o077 == 0
    assert (saved / "preview.md").read_text().count("No findings.") == 3
    assert b"preview.md" not in git("ls-files", "--others", "--exclude-standard")
    assert git("status", "--porcelain=v1") == before
    assert git("show", ":feature") == b"staged"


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
        ("python-lib", True, False, "none"),
        ("python-backend", False, True, "both"),
        ("python-lib", False, True, "checklist"),
    ],
)
def test_configured_pass_publication(tmp_path, flavor, fail, preview, guidance):
    keys = [key for key in PASSES if key != "codex-test-design-review" or guidance != "none"]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    trusted = tmp_path / "action/.github/prompts"
    trusted.mkdir(parents=True)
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
elif sys.argv[-1] == "user":
    print(json.dumps({"login": "test-user", "type": "User"}))
else:
    assert sys.argv[-1] == "repos/test-org/test-project/pulls/68"
    print(json.dumps({"state": "open", "base": {"sha": "a"*40, "repo": {"full_name":"test-org/test-project"}}, "head": {"sha": "b"*40}}))
""",
    )
    executable(
        bin_dir / "git",
        """
import os, sys
from pathlib import Path
assert not any("credential.helper" in arg for arg in sys.argv)
if "remote" in sys.argv:
    assert sys.argv[-3:] == ["add", "origin", "git@github.com:test-org/test-project.git"]
if "checkout" in sys.argv:
    Path("agent-flow.config").write_text('[project]\\nflavor = "' + os.environ["FLAVOR"] + '"\\n[canonical_docs.library]\\npaths = ["README.md"]')
    with Path("agent-flow.config").open("a") as out:
        if os.environ["GUIDANCE"] in ("canonical", "both"):
            out.write('\\n[canonical_docs.testing]\\npaths = ["guide.md", "tests.md"]')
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
if mode == "review":
    assert "CODEX_REVIEW_SIGNING_PRIVATE_KEY" not in os.environ
    test_docs = {"none": "", "canonical": "guide.md\\ntests.md", "both": "guide.md\\ntests.md", "checklist": "tests.md"}[os.environ["GUIDANCE"]]
    docs = "README.md" + ("\\n" + test_docs if test_docs else "")
    assert os.environ["CANONICAL_DOCS"] == {"codex-review":"", "codex-test-design-review":test_docs}.get(key, docs)
    if key == "codex-test-design-review":
        prompt = Path(".github/prompts/test-design-review-prompt.md").read_text()
        assert ("Testing principles" in prompt) == (os.environ["GUIDANCE"] in ("checklist", "both"))
        assert ("Apply each applicable checklist item to every new or edited test scenario" in prompt) == (os.environ["GUIDANCE"] in ("checklist", "both"))
        assert "{{CANONICAL_DOCS}}" in prompt
    if os.environ["FAIL"] == key:
        sys.exit(1)
    bundle = Path(os.environ["OUTPUT_ROOT"]) / "bundle"
    (bundle / "inputs").mkdir(parents=True)
    (bundle / "inputs/review.diff").write_text("test diff")
    titles = {"codex-review": ["An accepted write can look rejected", "An independent error"], "codex-architecture-review": ["A later refusal hides an earlier write", "Speculative cleanup"], "codex-canonical-docs-review": []}
    titles["codex-test-design-review"] = ["A test bypasses the production writer"]
    findings = [{"title": title, "path": "src.py", "line": 10+i} for i, title in enumerate(titles[key])]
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
    Path(os.environ["PLAN_PATH"]).write_text(json.dumps({key: [] for key in keys}))
else:
    assert "CODEX_REVIEW_SIGNING_PRIVATE_KEY" not in os.environ
    assert os.environ["PERSONAL_REVIEW_LOGIN"] == "test-user"
    if mode == "publish":
        bundle = Path(os.environ["OUTPUT_ROOT"])
        assert bundle.name in {"bundle", key}
        assert os.environ["FINALIZED_FINDINGS"] == "1"
        assert json.loads((bundle / "selected-findings.json").read_text()) == {"codex-review":{"0":"Combined evidence", "1":""}, "codex-test-design-review":{"0":""}}.get(key,{})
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
        "EVENTS": str(events),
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
        assert "Canonical docs review" in saved
        assert "Test design review" in saved
        report.write_text(saved + "edited")
        assert invoke("publish", "preview").returncode != 0
        report.write_text(saved)
        events.write_text("")
        result = invoke("publish", "preview")
        assert result.returncode == 0, result.stderr
        calls = [json.loads(line)[0] for line in events.read_text().splitlines()]
        assert calls == ["preview", "preflight"] + ["publish"] * len(keys)
        return
    result = invoke(url)
    assert (result.returncode != 0) == fail, result.stderr
    calls = [json.loads(line) for line in events.read_text().splitlines()]
    assert calls[0] == ["preflight", None]
    publications = [key for mode, key in calls if mode == "publish"]
    assert publications == ([] if fail else keys)
    if not fail:
        assert {key for mode, key in calls if mode == "review"} == set(keys)
