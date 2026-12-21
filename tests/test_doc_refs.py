"""Exercise branch-wide reference validation through the installed CLI."""

import json
import subprocess
from pathlib import Path

from fakes import WorkflowWorkspace


def test_docs_discovers_untracked_incoming_page_and_ignores_excluded_one(tmp_path, isolated_git_config):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / ".gitignore").write_text("ignored.md\n")
    (tmp_path / "guide.md").write_text("# Before\n")
    git("add", ".")
    git("-c", "user.name=test-user", "-c", "user.email=test-user@example.org", "commit", "-qm", "Baseline")
    (tmp_path / "guide.md").write_text("# After\n")
    for path in ("incoming.md", "ignored.md"):
        (tmp_path / path).write_text("[Previous heading](guide.md#before)\n")
    result = subprocess.run(
        ["agent-flow", "agent", "validate", "docs", "--base", "HEAD"], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode == 1, result.stderr
    (finding,) = json.loads(result.stdout)["findings"]
    assert (finding["source"], finding["target"], finding["reason"], finding["blocking"]) == (
        "incoming.md",
        "guide.md#before",
        "missing heading",
        True,
    )


def test_python_comment_points_to_current_behavior_document(tmp_path: Path) -> None:
    w = WorkflowWorkspace(tmp_path)
    source = "example_service/authorization.py"
    old_page = "docs/authorizations.md"
    new_page = "docs/behaviors/catalog.md"
    comment = "# defer to `docs/authorizations.md` for most authoritative access information\n"
    code = 'example = "# docs/string-example.md"\n# See https://example.org/docs/remote.md\n'
    (w.source / source).parent.mkdir()
    (w.source / source).write_text(comment + code)
    (w.source / new_page).parent.mkdir(parents=True)
    (w.source / new_page).write_text("# Catalog access\n")
    w.docs_baseline("HEAD", "b" * 40, {source: comment, old_page: "# Access\n"}, [source, new_page])
    command = ("agent", "validate", "docs", "--base", "HEAD")
    report = json.loads(w.run(*command, ok=False).stdout)
    assert report["findings"] == [
        {
            "source": source,
            "line": 1,
            "target": old_page,
            "reason": "missing path",
            "kind": "comment",
            "introduced": True,
            "blocking": True,
        }
    ]
    (w.source / source).write_text(code + "# See docs/behaviors/catalog.md#absent.\n")
    (finding,) = json.loads(w.run(*command, ok=False).stdout)["findings"]
    assert (finding["line"], finding["reason"], finding["blocking"]) == (3, "missing heading", True)
    (w.source / source).write_text("# See `docs/behaviors/catalog.md` for the catalog access rules.\n" + code)
    assert w.json(*command)["findings"] == []


def test_python_decoding_errors_are_reported_for_checkout_and_baseline(tmp_path, isolated_git_config):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    broken = tmp_path / "broken.py"
    broken.write_bytes(b"# coding: test-unknown\n# docs/stale.md\n")
    readable = tmp_path / "readable.py"
    readable.write_bytes(b'# coding: latin-1\r\n"""docs/string.md"""\r\n# caf\xe9: docs/old.md\r\n')
    git("add", ".")
    git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "baseline")
    (tmp_path / "new.py").write_bytes(b"# coding: utf-8\n# docs/broken.md\n# \xff\n")
    result = subprocess.run(
        ["agent-flow", "agent", "validate", "docs", "--base", "HEAD"], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode == 1
    findings = json.loads(result.stdout)["findings"]
    assert [(f["source"], f["kind"], f["introduced"], f["blocking"]) for f in findings] == [
        ("broken.py", "scan_error", False, True),
        ("new.py", "scan_error", True, True),
        ("readable.py", "comment", False, True),
    ]


def test_existing_comment_reference_and_incomplete_scan(tmp_path):
    w = WorkflowWorkspace(tmp_path)
    source = "module.py"
    comment = "# docs/old.md: see details\n"
    (w.source / source).write_text(comment + "if True:\n    pass\n  pass\n# docs/later.md\n")
    w.docs_baseline("HEAD", "b" * 40, {source: comment}, [source])
    report = json.loads(w.run("agent", "validate", "docs", "--base", "HEAD", ok=False).stdout)
    assert [(f["kind"], f["introduced"], f["blocking"]) for f in report["findings"]] == [
        ("comment", False, True),
        ("scan_error", True, True),
    ]


def test_docs_compare_incoming_outgoing_and_preexisting_breaks(tmp_path: Path) -> None:
    w = WorkflowWorkspace(tmp_path)
    old = {
        "ARCHITECTURE.md": "[runbook](docs/run.md#recovery)\n\n[old](already-broken.md)\n",
        "README.rst": "Read ``docs/auth.md`` and ``docs/example.md``.\n",
        "docs/run.md": "# Recovery\n",
        "docs/auth.md": "# Permissions\n",
        "agent-flow.config": '[canonical_docs.auth]\npaths = ["docs/auth.md",\n "docs/absent.md"]\n',
    }
    new = {**old, "docs/run.md": "# Operations\n"}
    del new["docs/auth.md"]
    new["README.rst"] += "Read ``docs/hypothetical.md`` and ``docs/run.md#hypothetical``.\n"
    new["docs/new.md"] = (
        "# Getting *started*\n\n[works](#getting-started)\n[bad](missing.md)\n"
        "\n```md\n[example](example.md)\n```\n\n[external](https://example.com/)\n"
    )
    for path, content in new.items():
        target = w.source / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    commit = "b" * 40
    w.docs_baseline("origin/develop", commit, old, list(new))
    command = ("agent", "validate", "docs", "--base", "origin/develop")
    result = json.loads(w.run(*command, ok=False).stdout)
    assert result["commit"] == commit
    assert result["ok"] is False
    assert {
        (f["source"], f["line"], f["reason"], f["kind"], f["introduced"], f["blocking"]) for f in result["findings"]
    } == {
        ("ARCHITECTURE.md", 1, "missing heading", "explicit", True, True),
        ("ARCHITECTURE.md", 3, "missing path", "explicit", False, True),
        ("README.rst", 1, "missing path", "removed_literal", True, True),
        ("README.rst", 1, "missing path", "literal", False, False),
        ("README.rst", 2, "missing path", "literal", True, False),
        ("README.rst", 2, "missing heading", "literal", True, False),
        ("agent-flow.config", 2, "missing path", "canonical", True, True),
        ("agent-flow.config", 3, "missing path", "canonical", False, True),
        ("docs/new.md", 4, "missing path", "explicit", True, True),
    }
    catalog = tmp_path / "catalog.toml"
    catalog.write_text('schema_version = 1\n[orgs.example]\ntrunk = "develop"\n[repos."example/project"]\n')
    w.env["AGENT_FLOW_REPOS_CONFIG"] = str(catalog)
    w.switch_branch("main", config={"remote.origin.url": "git@github.com:example/project.git"})
    assert json.loads(w.run(*command[:-2], ok=False).stdout) == result
    (w.source / "docs/run.md").write_text(old["docs/run.md"])
    (w.source / "docs/auth.md").write_text(old["docs/auth.md"])
    (w.source / "docs/missing.md").touch()
    w.set_files(*new, "docs/auth.md", "docs/missing.md")
    remaining = json.loads(w.run(*command, ok=False).stdout)
    assert {f["target"] for f in remaining["findings"] if f["blocking"]} == {"already-broken.md", "docs/absent.md"}
    assert all(not f["introduced"] for f in remaining["findings"] if f["blocking"])
    (w.source / "ARCHITECTURE.md").write_text("[runbook](docs/run.md#recovery)\n")
    (w.source / "agent-flow.config").write_text('[canonical_docs.auth]\npaths = ["docs/auth.md"]\n')
    result = w.json(*command)
    assert result["ok"] and [f["target"] for f in result["findings"]] == [
        "docs/example.md",
        "docs/hypothetical.md",
        "docs/run.md#hypothetical",
    ]
    assert "unavailable locally" in w.run(*command[:-1], "unknown", ok=False).stderr


def test_docs_broken_literal_does_not_mask_explicit_link(tmp_path: Path) -> None:
    w = WorkflowWorkspace(tmp_path)
    old = "See `docs/missing.md`.\n"
    (w.source / "README.md").write_text("See [the runbook](docs/missing.md).\n")
    commit = "b" * 40
    w.docs_baseline("HEAD", commit, {"README.md": old}, ["README.md"])
    result = json.loads(w.run("agent", "validate", "docs", "--base", "HEAD", ok=False).stdout)
    (finding,) = result["findings"]
    assert finding["kind"] == "explicit"
    assert finding["introduced"]
    assert finding["blocking"]
