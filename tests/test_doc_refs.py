"""Exercise branch-wide reference validation through the installed CLI."""

import json
from pathlib import Path

from fakes import WorkflowWorkspace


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
    w.checkouts[str(w.source)].update(refs={"origin/develop": commit}, trees={commit: old}, files=list(new))
    w.save()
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
    w.checkouts[str(w.source)]["config"] = {"remote.origin.url": "git@github.com:example/project.git"}
    w.save()
    assert json.loads(w.run(*command[:-2], ok=False).stdout) == result
    (w.source / "docs/run.md").write_text(old["docs/run.md"])
    (w.source / "docs/auth.md").write_text(old["docs/auth.md"])
    (w.source / "docs/missing.md").touch()
    w.checkouts[str(w.source)]["files"].extend(["docs/auth.md", "docs/missing.md"])
    w.save()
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
    w.checkouts[str(w.source)].update(refs={"HEAD": commit}, trees={commit: {"README.md": old}}, files=["README.md"])
    w.save()
    result = json.loads(w.run("agent", "validate", "docs", "--base", "HEAD", ok=False).stdout)
    (finding,) = result["findings"]
    assert finding["kind"] == "explicit"
    assert finding["introduced"]
    assert finding["blocking"]
