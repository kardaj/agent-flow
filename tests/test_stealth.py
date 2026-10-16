"""Exercise remote discovery and external workflow state through disposable CLIs."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import tomlkit


class Workspace:
    """Stateful Git/provider process fake; all workflow code runs in real subprocesses."""

    def __init__(self, root: Path):
        self.base = root
        self.source = root / "checkout"
        self.source.mkdir()
        (self.source / "source.txt").write_text("original\n")
        self.home = root / "work"
        self.state = root / "state"
        self.git_state = root / "git.json"
        self.checkouts = {}
        self.add_checkout(self.source)
        binaries = root / "bin"
        binaries.mkdir()
        git = binaries / "git"
        git.write_text(
            f"#!{sys.executable}\n"
            + """import json, os, pathlib, sys
state = json.loads(pathlib.Path(os.environ["FAKE_GIT_STATE"]).read_text())
cwd = pathlib.Path.cwd()
root = next((p for p in [cwd, *cwd.parents] if str(p) in state), None)
if root is None:
    print("fatal: not a git repository", file=sys.stderr)
    sys.exit(128)
data = state[str(root)]
args = sys.argv[1:]
if args == ["rev-parse", "--show-toplevel"]: print(root)
elif args == ["rev-parse", "--absolute-git-dir"]: print(data["git_dir"])
elif args == ["symbolic-ref", "--quiet", "--short", "HEAD"]:
    if not data["branch"]: sys.exit(1)
    print(data["branch"])
elif args == ["remote"]: print("\\n".join(data["remotes"]))
elif args[:2] == ["remote", "get-url"]: print(data["remotes"][args[2]])
elif args == ["rev-parse", "--verify", "HEAD"]: print(data["head"])
elif args == ["ls-files", "--cached", "--others", "--exclude-standard", "-z"]:
    sys.stdout.write("source.txt\\0")
elif args == ["ls-files", "--stage", "-z"]: pass
else:
    print("Unexpected Git operation: " + repr(args), file=sys.stderr)
    sys.exit(90)
"""
        )
        git.chmod(0o755)
        for provider in ("codex", "claude"):
            executable = binaries / provider
            executable.write_text(
                f"#!{sys.executable}\n"
                + """import json, os, pathlib, sys
pathlib.Path(os.environ["FAKE_PROVIDER_LOG"]).write_text(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd()}))
pathlib.Path(os.environ["FAKE_PROVIDER_LOG"] + ".home").write_text(os.environ.get("CODEX_HOME" if pathlib.Path(sys.argv[0]).name == "codex" else "CLAUDE_CONFIG_DIR", ""))
if events := os.environ.get("FAKE_PROVIDER_EVENTS"):
    sys.stdout.write(pathlib.Path(events).read_text())
"""
            )
            executable.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{binaries}{os.pathsep}{os.environ['PATH']}",
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "AGENT_FLOW_HOME": str(self.home),
            "AGENT_FLOW_STATE_HOME": str(self.state),
            "AGENT_FLOW_USER_CONFIG": str(root / "settings.toml"),
            "FAKE_GIT_STATE": str(self.git_state),
            "FAKE_PROVIDER_LOG": str(root / "provider.json"),
        }

    def add_checkout(self, path: Path, remote: str = "git@github.com:example/project.git"):
        path.mkdir(exist_ok=True)
        (path / "source.txt").write_text("original\n")
        self.checkouts[str(path)] = {
            "branch": "main",
            "git_dir": str(self.base / "gitdirs" / path.name),
            "head": "a" * 40,
            "remotes": {"origin": remote},
        }
        self.save()

    def save(self):
        self.git_state.write_text(json.dumps(self.checkouts))

    def run(self, *args: str, cwd: Path | None = None, ok: bool = True, input_text: str = "y\n"):
        result = subprocess.run(
            ["agent-flow", *args],
            cwd=cwd or self.source,
            env=self.env,
            text=True,
            input=input_text,
            capture_output=True,
        )
        if ok:
            assert result.returncode == 0, result.stderr + result.stdout
        else:
            assert result.returncode != 0, result.stdout
        return result

    def json(self, *args: str, **kwargs):
        if args[0] == "implement":
            self.run(*args, **kwargs)
            return {"current": self.json("agent", "current", **kwargs)}
        return json.loads(self.run(*args, **kwargs).stdout)

    def init(self):
        self.run("init", "--mode", "stealth", "--no-agent")
        return self.json("agent", "paths")

    def brief(self, slug="example"):
        path = Path(self.run("new", slug).stdout.strip())
        self.mark("brief-review", path)
        return path

    def mark(self, gate: str, path: Path, **kwargs):
        return self.json(
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            gate,
            "--target",
            str(path),
            "--review-agent-id",
            "fake-reviewed",
            **kwargs,
        )


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path)


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize(
    ("name", "slug"),
    [("a" * 63, "a" * 63), ("a" * 64, "a" * 64), ("  A " + "B" * 62 + "!  ", "a-" + "b" * 62)],
)
def test_brief_names_accept_up_to_64_normalized_characters(workspace, mode, name, slug):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = Path(w.run("new", name).stdout.strip())
    assert brief.name == f"0001-{slug}.md"
    assert f"slug: {slug}\n" in brief.read_text()
    assert w.json("agent", "validate", "brief", str(brief))["ok"] is True
    prompt = w.run("agent", "prompt", "clarify").stdout
    assert "at most 64 characters after normalization, counting hyphens" in prompt
    assert "excluding the sequence prefix and `.md`" in prompt


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("command", [("new",), ("clarify",), ("agent", "clarify")])
@pytest.mark.parametrize(("name", "length"), [("a " * 33, 65), ("a" * 300, 300)])
def test_oversized_brief_names_fail_without_writing_or_launching(workspace, mode, command, name, length):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    paths = w.json("agent", "paths")
    result = w.run(*command, name, ok=False)
    assert f"Brief name is {length} characters; maximum is 64. Choose a shorter slug." in result.stderr
    assert "Traceback" not in result.stderr
    assert not list(Path(paths["briefs"]).glob("*.md"))
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    assert Path(w.run("new", "short-name").stdout.strip()).name == "0001-short-name.md"


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("current", [False, True])
def test_brief_validation_rejects_oversized_names_in_stored_briefs_and_current_snapshots(workspace, mode, current):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = w.brief("seed")
    if current:
        w.run("implement", brief.stem)
        brief = Path(w.json("agent", "current")["brief_path"])
    text = brief.read_text().replace("seed", "a" * 65)
    if not current:
        brief.unlink()
        brief = brief.with_name("0001-" + "a" * 65 + ".md")
    brief.write_text(text)
    result = w.json("agent", "validate", "brief", str(brief))
    assert result["ok"] is False
    assert result["errors"] == [
        {
            "code": "slug_too_long",
            "message": "Brief name is 65 characters; maximum is 64. Choose a shorter slug.",
            "path": str(brief),
        }
    ]
    assert brief.read_text() == text


def test_discovery_and_registration_leave_no_source_trace(workspace):
    w = workspace
    assert w.json("agent", "discover")["configured"] is False
    assert not w.home.exists() and not w.state.exists()
    paths = w.init()
    assert Path(paths["config"]).is_relative_to(w.home)
    before = Path(paths["config"]).read_bytes()
    w.run("sync")
    w.run("agent", "doctor")
    w.run("init", "--mode", "stealth", "--no-agent")
    assert Path(paths["config"]).read_bytes() == before
    assert list(w.source.iterdir()) == [w.source / "source.txt"]
    prompt = w.run("agent", "prompt", "implement").stdout
    assert ".agent-flow/cli.sh" not in prompt
    assert "Stealth storage contract" in prompt
    assert str(w.home) in prompt
    assert w.json("agent", "discover")["configured"] is True


def test_clones_protocols_and_branches_share_briefs_but_not_executions(workspace):
    w = workspace
    w.init()
    brief = w.brief()
    content = brief.read_bytes()
    first = w.json("implement", brief.stem)["current"]
    other = w.base / "second"
    w.add_checkout(other, "https://user:secret@github.com/example/project.git")
    assert w.json("agent", "current", cwd=other) == {}
    second = w.json("implement", brief.stem, cwd=other)["current"]
    assert first["execution"]["id"] != second["execution"]["id"]
    assert brief.read_bytes() == content
    assert "secret" not in json.dumps(w.json("agent", "discover", cwd=other))
    w.checkouts[str(w.source)]["branch"] = "feature"
    w.save()
    assert w.json("agent", "current") == {}
    third = w.json("implement", brief.stem)["current"]
    assert third["execution"]["id"] != first["execution"]["id"]
    w.checkouts[str(w.source)]["branch"] = "main"
    w.save()
    assert w.json("agent", "current")["execution"]["id"] == first["execution"]["id"]
    w.run("implement", brief.stem)
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


def test_attempt_completion_is_separate_from_closing_the_brief(workspace):
    w = workspace
    w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    w.run("finish", ok=False)
    w.mark("implementation-review", Path(active["brief_path"]))
    assert w.json("finish")["status"] == "completed"
    assert w.json("agent", "current") == {}
    assert "status: todo" in brief.read_text()
    assert w.json("close", brief.stem)["status"] == "done"
    assert "status: done" in brief.read_text()
    assert Path(active["brief_path"]).exists()


def test_revision_adoption_and_head_changes_invalidate_gates(workspace):
    w = workspace
    w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    target = Path(active["brief_path"])
    w.mark("implementation-review", target)
    brief.write_text(brief.read_text() + "\nNew requirement.\n")
    assert w.json("agent", "current")["brief_changed"]
    w.run("finish", ok=False)
    w.run("implement", ok=False)
    w.run("agent", "execution", "update", "adopt", ok=False)
    w.mark("brief-review", brief)
    w.run("agent", "execution", "update", "adopt")
    assert not w.json("agent", "current")["brief_changed"]
    w.run("finish", ok=False)
    w.mark("implementation-review", target)
    w.checkouts[str(w.source)]["head"] = "b" * 40
    w.save()
    w.run("finish", ok=False)


def test_forks_aliases_and_remote_ambiguity(workspace):
    w = workspace
    w.init()
    fork = w.base / "fork"
    w.add_checkout(fork, "git@github.com:someone/fork.git")
    w.checkouts[str(fork)]["remotes"]["upstream"] = "git@github.com:example/project.git"
    w.save()
    assert not w.json("agent", "discover", cwd=fork)["configured"]
    w.run("remote-alias", "ssh://git@github-alias/example/project.git")
    w.checkouts[str(fork)]["remotes"] = {"origin": "git@github-alias:example/project.git"}
    w.save()
    assert w.json("agent", "discover", cwd=fork)["configured"]
    w.checkouts[str(fork)]["remotes"] = {"origin": "git@github.com:someone/fork.git"}
    w.save()
    w.run("init", "--mode", "stealth", "--no-agent", cwd=fork)
    w.checkouts[str(fork)]["remotes"] = {
        "one": "git@github.com:example/project.git",
        "two": "git@github.com:someone/fork.git",
    }
    w.save()
    assert "multiple configured remotes" in w.run("agent", "discover", cwd=fork, ok=False).stderr


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_provider_launch_uses_source_cwd_and_external_access(workspace, provider):
    w = workspace
    paths = w.init()
    child = w.source / "subdir"
    child.mkdir()
    w.run("implement", "--provider", provider, cwd=child)
    invocation = json.loads((w.base / "provider.json").read_text())
    assert invocation["cwd"] == str(w.source)
    assert "--add-dir" in invocation["args"]
    assert str(Path(paths["config"]).parent) in invocation["args"]
    assert str(w.home) in invocation["args"][-1]


def test_stealth_alignment_review_uses_personal_provider_home(workspace):
    w = workspace
    w.env.pop("CODEX_HOME", None)
    Path(w.env["AGENT_FLOW_USER_CONFIG"]).write_text('[adapters.codex.env]\nCODEX_HOME = "/personal/reviewer home"\n')
    paths = w.init()
    config_path = Path(paths["config"])
    config = tomlkit.parse(config_path.read_text())
    config["canonical_docs"] = {"policy": {"paths": ["docs/unavailable.md"]}}
    config_path.write_text(tomlkit.dumps(config))
    report = {
        "schema_version": 1,
        "status": "blocked",
        "summary": "The fixture document is unavailable.",
        "findings": [],
        "coverage": [
            {
                "document": "docs/unavailable.md",
                "status": "unavailable",
                "areas": [],
                "evidence": "Missing document.",
                "limitations": ["Missing document."],
            }
        ],
        "documentation_coherence": {
            "reviewer": None,
            "status": "incomplete",
            "documents": ["docs/unavailable.md"],
            "comparisons": [],
            "limitations": ["Missing document."],
        },
        "test_checklist": {"path": None, "section": None, "areas": [], "limitations": []},
        "limitations": ["Missing document."],
    }
    events = [
        {"type": "thread.started", "thread_id": "fake-review"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(report)}},
        {"type": "turn.completed"},
    ]
    event_path = w.base / "review-events.jsonl"
    event_path.write_text("".join(json.dumps(event) + "\n" for event in events))
    w.env["FAKE_PROVIDER_EVENTS"] = str(event_path)

    w.run("agent", "review", "alignment", "--agent", "codex", "-o", str(w.base / "review.log"))

    assert Path(w.env["FAKE_PROVIDER_LOG"] + ".home").read_text() == "/personal/reviewer home"
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_implement_activates_and_reuses_reviewed_brief_without_git_mutations(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    paths = w.json("agent", "paths")
    config_path = Path(paths["config"])
    config = tomlkit.parse(config_path.read_text())
    config["git"] = {"enabled": True, "create_branch_on_start": True, "branch_prefix": "never-create/"}
    config_path.write_text(tomlkit.dumps(config))
    brief = w.brief()
    assert "branch:\n" in brief.read_text()
    w.run("implement", brief.stem)
    active = w.json("agent", "current")
    assert active["id"] == brief.stem
    assert (Path(active["workbook_path"])).is_file()
    if mode == "embedded":
        assert active["branch"] == "main"
    else:
        assert active["execution"]["branch"] == "main"
    workbook = Path(active["workbook_path"])
    workbook.write_text(workbook.read_text() + "\nPreserve my work.\n")
    before = workbook.read_bytes()
    snapshot = Path(active["brief_path"])
    evidence = snapshot.parent / "proof.txt"
    evidence.write_text("Preserve this evidence.\n")
    w.run("agent", "artifacts", "add", str(evidence), "--kind", "note", "--name", "proof")
    registry = snapshot.parent / "artifacts.json"
    gate = Path(w.mark("implementation-review", snapshot)["record"])
    preserved = {path: path.read_bytes() for path in (snapshot, evidence, registry, gate)}
    w.run("implement", brief.stem)
    w.run("implement")
    assert w.json("agent", "current") == active
    assert workbook.read_bytes() == before
    assert {path: path.read_bytes() for path in preserved} == preserved
    assert w.json("agent", "gate", "status", "--gate", "implementation-review")["state"] == "QUALITY_GATE_FRESH"
    other = w.brief("other")
    result = w.run("implement", other.stem, input_text="n\n")
    assert "another change is active" in result.stdout
    assert w.json("agent", "current") == active


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("agent_session", [False, True])
@pytest.mark.parametrize("review", ["missing", "stale"])
def test_unreviewed_implementation_gives_a_working_clarify_command(workspace, mode, agent_session, review):
    w = workspace
    w.home = w.base / "work home"
    w.env["AGENT_FLOW_HOME"] = str(w.home)
    w.run("init", "--mode", mode, "--no-agent")
    brief = Path(w.run("new", "unreviewed").stdout.strip())
    if review == "stale":
        w.mark("brief-review", brief)
        brief.write_text(brief.read_text() + "\nChanged requirement.\n")
    before = brief.read_bytes()
    command = ("agent", "implement") if agent_session else ("implement",)
    result = w.run(*command, "0001", input_text="y\n", ok=False)
    assert "fresh ready brief quality gate" in result.stderr
    assert "first, then retry implementation" in result.stderr
    recovery = shlex.split(re.findall(r"`([^`]+)`", result.stderr)[0])
    assert recovery[0] == "agent-flow"
    assert recovery[-2:] == ["clarify", brief.stem]
    assert (recovery[1] == "agent") is agent_session
    assert "Implement anyway" not in result.stdout
    assert "Implementation is not complete" not in result.stdout
    assert w.json("agent", "current") == {}
    assert brief.read_bytes() == before
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    if mode == "stealth":
        assert not list(w.state.rglob("binding.json"))
        assert not list(w.home.rglob("execution.json"))
    recovered = w.run(*recovery[1:])
    if agent_session:
        assert f"Change Brief: {brief}" in recovered.stdout
        assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    else:
        assert Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    assert w.json("agent", "current") == {}


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_implement_sequence_activates_reviewed_brief_and_reuses_current(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = w.brief("implement-google-services-cli")
    w.run("implement", "0001")
    active = w.json("agent", "current")
    assert active["id"] == brief.stem
    invocation = json.loads(Path(w.env["FAKE_PROVIDER_LOG"]).read_text())
    assert "Mode: brief-targeted implementation" in invocation["args"][-1]
    assert active["brief_path"] in invocation["args"][-1]
    assert "Objective: 0001" not in invocation["args"][-1]
    w.run("implement", "0001")
    assert w.json("agent", "current") == active


@pytest.mark.parametrize("reference", ["0001", "./0001-missing.md", "changes/briefs/0001-missing.md"])
def test_wrong_work_home_reports_missing_sequence_without_ad_hoc_launch(workspace, reference):
    w = workspace
    w.init()
    brief = w.brief("implement-google-services-cli")
    before = brief.read_bytes()
    w.env["AGENT_FLOW_HOME"] = str(w.base / "unregistered-work")
    assert w.json("agent", "discover")["configured"] is False
    result = w.run("implement", reference, ok=False)
    assert f"could not resolve brief: {reference}" in result.stderr
    assert str(w.source / "changes/briefs") in result.stderr
    assert "--home" in result.stderr
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    assert brief.read_bytes() == before
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_ambiguous_sequence_fails_without_selecting_or_launching(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = w.brief("first")
    duplicate = brief.with_name("0001-other.md")
    duplicate.write_text(brief.read_text().replace("0001-first", "0001-other"))
    result = w.run("implement", "0001", ok=False)
    assert "ambiguous brief reference: 0001" in result.stderr
    assert "0001-first" in result.stderr and "0001-other" in result.stderr
    assert w.json("agent", "current") == {}
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()


@pytest.mark.parametrize("absolute", [False, True])
def test_missing_numbered_path_in_registered_stealth_project_fails_before_launch(workspace, absolute):
    w = workspace
    paths = w.init()
    reference = str(Path(paths["briefs"]) / "0001-missing.md") if absolute else "./0001-missing.md"
    result = w.run("implement", reference, ok=False)
    assert f"could not resolve brief: {reference}" in result.stderr
    assert paths["briefs"] in result.stderr
    assert "--home" in result.stderr
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    assert w.json("agent", "current") == {}


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("archived_directory", [False, True])
def test_sequence_resolves_archived_brief_and_rejects_queued_collision(workspace, mode, archived_directory):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    paths = w.json("agent", "paths")
    brief = w.brief("first")
    archived = Path(paths["done"]) / (brief.stem + ("/CHANGE.md" if archived_directory else ".md"))
    archived.parent.mkdir(parents=True, exist_ok=True)
    archived.write_bytes(brief.read_bytes())
    brief.unlink()
    assert w.json("agent", "validate", "brief", "0001")["ok"] is True
    brief.write_bytes(archived.read_bytes())
    result = w.run("implement", "0001", ok=False)
    assert "ambiguous brief reference: 0001" in result.stderr
    assert str(brief) in result.stderr and str(archived) in result.stderr
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_sequence_resolves_current_brief_without_queued_source(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = w.brief("first")
    w.run("implement", brief.stem)
    brief.unlink()
    assert w.json("agent", "validate", "brief", "0001")["ok"] is True
    current = w.json("agent", "current")
    if mode == "stealth":
        result = w.run("implement", "0001", ok=False)
        assert "brief changed" in result.stderr
    else:
        w.run("implement", "0001")
    assert w.json("agent", "current") == current


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("stored", ["queued", "archived"])
@pytest.mark.parametrize("operation", ["validate", "implement"])
def test_sequence_rejects_active_snapshot_collision_without_selecting_stored_brief(workspace, mode, stored, operation):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = w.brief("first")
    w.run("implement", brief.stem)
    paths = w.json("agent", "paths")
    original = brief.read_text()
    brief.unlink()
    directory = Path(paths["briefs"] if stored == "queued" else paths["done"])
    directory.mkdir(parents=True, exist_ok=True)
    other = directory / "0001-other.md"
    other.write_text(original.replace("0001-first", "0001-other"))
    current = w.json("agent", "current")
    before = {str(p): p.read_bytes() for p in Path(paths["current"]).rglob("*") if p.is_file()}
    arguments = ("agent", "validate", "brief", "0001") if operation == "validate" else ("implement", "0001")
    provider_before = Path(w.env["FAKE_PROVIDER_LOG"]).read_bytes()
    result = w.run(*arguments, ok=False)
    assert "ambiguous brief reference: 0001" in result.stderr
    assert str(other) in result.stderr and str(Path(paths["current"]) / "CHANGE.md") in result.stderr
    assert w.json("agent", "current") == current
    assert Path(w.env["FAKE_PROVIDER_LOG"]).read_bytes() == provider_before
    assert {str(p): p.read_bytes() for p in Path(paths["current"]).rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("external", [False, True])
@pytest.mark.parametrize("filename", ["Request with spaces.md", "0001-request.md"])
def test_ordinary_markdown_request_launches_ad_hoc_without_brief_review(workspace, mode, external, filename):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    request = (w.base if external else w.source) / filename
    content = "# Request\n\nImplement the frobnicator without a managed brief.\n"
    request.write_text(content)
    argument = str(request) if external else request.name
    w.run("implement", argument)
    invocation = json.loads(Path(w.env["FAKE_PROVIDER_LOG"]).read_text())
    prompt = invocation["args"][-1]
    assert "Mode: ad hoc implementation" in prompt
    assert "Mode: brief-targeted implementation" not in prompt
    assert str(request) in prompt and content in prompt
    assert w.json("agent", "current") == {}
    assert request.read_text() == content


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_markdown_request_preserves_existing_active_brief(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = w.brief()
    w.run("implement", brief.stem)
    paths = w.json("agent", "paths")
    current = w.json("agent", "current")
    before = {str(p): p.read_bytes() for p in Path(paths["current"]).rglob("*") if p.is_file()}
    request = w.source / "PLAN.md"
    request.write_text("# Separate ad hoc request\n")
    w.run("implement", request.name)
    prompt = json.loads(Path(w.env["FAKE_PROVIDER_LOG"]).read_text())["args"][-1]
    assert "Mode: ad hoc implementation" in prompt
    assert request.read_text() in prompt
    assert "review implementation --target <path> -o <log>" in prompt
    assert "gate status --gate implementation-review --target <path>" in prompt
    assert "holding the original request verbatim" in prompt
    assert "Include any findings or prior context the request refers to" in prompt
    review_prompt = w.run("agent", "prompt", "review").stdout
    assert (
        "An explicit `Target` in the review invocation is the contract, even when a current Change Brief exists"
        in review_prompt
    )
    assert w.json("agent", "current") == current
    assert {str(p): p.read_bytes() for p in Path(paths["current"]).rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("alias", [False, True])
def test_managed_markdown_path_cannot_bypass_brief_review(workspace, mode, alias):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = Path(w.run("new", "needs-review").stdout.strip())
    if alias:
        request = w.source / "PLAN.md"
        request.symlink_to(brief)
        argument = request.name
    else:
        argument = str(brief.relative_to(w.source)) if mode == "embedded" else str(brief)
    result = w.run("implement", argument, ok=False)
    assert f"clarify {brief.stem}` first" in result.stderr
    assert w.json("agent", "current") == {}
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    w.mark("brief-review", brief)
    w.run("implement", argument)
    prompt = json.loads(Path(w.env["FAKE_PROVIDER_LOG"]).read_text())["args"][-1]
    assert "Mode: brief-targeted implementation" in prompt
    assert w.json("agent", "current")["id"] == brief.stem


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_declining_implementation_does_not_activate_a_reviewed_brief(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    config_path = Path(w.json("agent", "paths")["config"])
    config = tomlkit.parse(config_path.read_text())
    config.setdefault("workflow", {})["start_launches_agent"] = False
    config_path.write_text(tomlkit.dumps(config))
    brief = w.brief()
    before = brief.read_bytes()
    w.run("implement", brief.stem, input_text="n\n")
    assert w.json("agent", "current") == {}
    assert brief.read_bytes() == before
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("condition", ["stale-review", "invalid-brief", "done-brief"])
def test_implementation_rejects_ineligible_briefs_before_activation(workspace, mode, condition):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    brief = w.brief()
    text = brief.read_text()
    if condition == "stale-review":
        text += "\nChanged requirement.\n"
    elif condition == "invalid-brief":
        text = text.replace("## Desired Behavior", "## Missing required heading")
    else:
        text = text.replace("status: todo", "status: done")
    brief.write_text(text)
    w.run("implement", brief.stem, ok=False)
    assert w.json("agent", "current") == {}
    assert brief.read_text() == text
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()


def test_start_command_is_removed(workspace):
    w = workspace
    w.run("init", "--mode", "embedded", "--no-agent")
    result = w.run("start", "0001", ok=False)
    assert "No such command 'start'" in result.stderr
    assert "  start " not in w.run("--help").stdout
    result = subprocess.run(
        ["agent-flow", "start", "0001"],
        cwd=w.source,
        env=w.env,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 2
    assert "No such command 'start'" in result.stderr


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("agent_session", [False, True])
def test_explicit_archive_preserves_unfinished_work_and_implements_reviewed_brief(workspace, mode, agent_session):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    paths = w.json("agent", "paths")
    previous = w.brief("previous")
    w.run("implement", previous.stem)
    active = w.json("agent", "current")
    snapshot = Path(active["brief_path"])
    evidence = snapshot.parent / "evidence.txt"
    evidence.write_text("Unfinished work to preserve.\n")
    w.run("agent", "artifacts", "add", str(evidence), "--kind", "note", "--name", "evidence")
    preserved = {p.relative_to(snapshot.parent): p.read_bytes() for p in snapshot.parent.rglob("*") if p.is_file()}
    canonical_before = previous.read_bytes()
    next_brief = w.brief("next")
    command = ("agent", "implement") if agent_session else ("implement",)

    result = w.run(*command, next_brief.stem, "--archive-current", input_text="")

    assert "[y/N]" not in result.stdout
    prompt = result.stdout if agent_session else json.loads(Path(w.env["FAKE_PROVIDER_LOG"]).read_text())["args"][-1]
    assert "clarify <brief>" in prompt
    assert "--archive-current` only when the user authorizes" in prompt
    assert "does not satisfy a quality gate or waive the implementation completion rule" in prompt
    assert w.json("agent", "current")["id"] == next_brief.stem
    assert previous.read_bytes() == canonical_before
    assert "status: todo" in previous.read_text()
    if mode == "stealth":
        archive = snapshot.parent
        assert json.loads((archive / "execution.json").read_text())["status"] == "abandoned"
        preserved.pop(Path("execution.json"))
        assert list(w.source.iterdir()) == [w.source / "source.txt"]
    else:
        archive = next((Path(paths["done"]).parent / "archived" / previous.stem).iterdir())
    assert {p: (archive / p).read_bytes() for p in preserved} == preserved
    assert w.json("agent", "gate", "status", "--gate", "brief-review")["state"] == "QUALITY_GATE_FRESH"
    # Archiving an unfinished attempt must not make its numbered brief ambiguous.
    assert w.run("agent", "validate", "brief", "0001").returncode == 0


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("answer", ["y\n", "n\n"])
def test_replacing_current_work_requires_archive_confirmation(workspace, mode, answer):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    previous = w.brief("previous")
    w.run("implement", previous.stem)
    active = w.json("agent", "current")
    snapshot = Path(active["brief_path"])
    before = snapshot.read_bytes()
    next_brief = w.brief("next")

    result = w.run("implement", next_brief.stem, input_text=answer)

    assert "Archive the current unfinished work and implement this brief? [y/N]" in result.stdout
    assert w.json("agent", "current")["id"] == (next_brief.stem if answer == "y\n" else previous.stem)
    if answer == "n\n":
        assert snapshot.read_bytes() == before


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_invalid_replacement_preserves_current_work_even_with_overrides(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    previous = w.brief("previous")
    w.run("implement", previous.stem)
    active = w.json("agent", "current")
    brief = Path(w.run("new", "invalid").stdout.strip())
    brief.write_text(brief.read_text().replace("## Desired Behavior", "## Missing required heading"))

    w.run("implement", brief.stem, "--archive-current", ok=False)

    assert w.json("agent", "current") == active


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
@pytest.mark.parametrize("explicit_archive", [False, True])
def test_unreviewed_replacement_requires_clarify_before_archiving_current_work(workspace, mode, explicit_archive):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    previous = w.brief("previous")
    w.run("implement", previous.stem)
    active = w.json("agent", "current")
    snapshot = Path(active["brief_path"])
    before = {p: p.read_bytes() for p in snapshot.parent.rglob("*") if p.is_file()}
    brief = Path(w.run("new", "unreviewed").stdout.strip())

    options = ("--archive-current",) if explicit_archive else ()
    result = w.run("implement", brief.stem, *options, ok=False)

    assert "Archive the current unfinished work" not in result.stdout
    assert f"clarify {brief.stem}` first" in result.stderr
    assert w.json("agent", "current") == active
    assert {p: p.read_bytes() for p in before} == before


def test_pause_abandon_detached_selection_and_rebind(workspace):
    w = workspace
    w.init()
    brief = w.brief()
    attempt = w.json("implement", brief.stem)["current"]["execution"]["id"]
    w.run("agent", "execution", "update", "pause")
    w.run("implement", ok=False)
    w.run("agent", "execution", "update", "resume")
    w.checkouts[str(w.source)]["branch"] = ""
    w.save()
    w.run("implement", brief.stem, ok=False)
    assert w.json("--execution", attempt, "agent", "current")["execution"]["id"] == attempt
    w.checkouts[str(w.source)]["branch"] = "renamed"
    w.save()
    w.run("agent", "--execution", attempt, "execution", "update", "rebind")
    assert w.json("agent", "current")["execution"]["branch"] == "renamed"
    w.run("agent", "execution", "update", "abandon")
    assert w.json("agent", "current") == {}
    assert "status: todo" in brief.read_text()


def test_stealth_rejects_in_checkout_storage(workspace):
    w = workspace
    w.env["AGENT_FLOW_HOME"] = str(w.source / "hidden")
    assert "outside the source checkout" in w.run("init", "--mode", "stealth", "--no-agent", ok=False).stderr
    assert not (w.source / "hidden").exists()


def test_local_config_precedence_and_explicit_stealth_selection(workspace):
    w = workspace
    external = w.init()["config"]
    (w.source / "agent-flow.config").write_text('[project]\nname = "embedded-name"\nflavor = "python-lib"\n')
    assert w.json("agent", "discover")["storage"]["mode"] == "embedded"
    selected = w.json("--mode", "stealth", "agent", "discover")
    assert selected["storage"]["config"] == external
    assert w.json("--config", external, "agent", "discover")["storage"]["mode"] == "stealth"
    assert w.json("--mode", "embedded", "agent", "discover")["storage"]["mode"] == "embedded"


def test_external_config_repair_help_and_review_targets(workspace):
    w = workspace
    paths = w.init()
    help_data = w.json("agent", "config", "help")
    assert paths["config"] in str(help_data["safe_update_flow"])
    brief = w.brief()
    w.run("agent", "review", "brief", "--target", str(brief))
    invocation = json.loads((w.base / "provider.json").read_text())
    assert invocation["cwd"] == str(w.source)
    w.run("agent", "review", "brief", "--target", str(brief), "-o", "review.log", ok=False)
    assert not (w.source / "review.log").exists()
    configuration = Path(paths["config"])
    configuration.write_text(configuration.read_text() + "\n[unknown]\nx = true\n")
    w.run("configure")
    prompt = json.loads((w.base / "provider.json").read_text())["args"][-1]
    assert str(configuration) in prompt
    assert "could not be loaded" in prompt


def test_gate_context_and_checkout_ownership_are_not_transferable(workspace):
    w = workspace
    paths = w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    target = Path(active["brief_path"])
    w.mark("implementation-review", target)
    config_path = Path(paths["config"])
    config_path.write_text(config_path.read_text() + "\n# edited policy\n")
    w.run("finish", ok=False)
    other = w.base / "worktree"
    w.add_checkout(other)
    w.checkouts[str(other)]["git_dir"] = str(w.base / "gitdirs/checkout/worktrees/second")
    w.save()
    assert (
        "another checkout"
        in w.run("--execution", active["execution"]["id"], "agent", "current", cwd=other, ok=False).stderr
    )
    assert w.json("agent", "current", cwd=other) == {}


def test_home_init_preserves_provider_settings_comments_and_unknown_keys(workspace):
    w = workspace
    settings = Path(w.env["AGENT_FLOW_USER_CONFIG"])
    original = '# Personal settings\ncustom = "keep"\n\n[adapters.codex.env]\nCODEX_HOME = "/my/codex" # Keep this\n'
    settings.write_text(original)
    w.run("home", "init", str(w.home))
    assert (w.home / "agent-flow.toml").is_file()
    assert all(line in settings.read_text().splitlines() for line in original.splitlines())
    before = settings.stat().st_mtime_ns
    w.run("home", "init", str(w.home))
    assert settings.stat().st_mtime_ns == before
    del w.env["AGENT_FLOW_HOME"]
    assert Path(w.init()["config"]).is_relative_to(w.home)


def test_environment_only_user_settings_allow_default_home_discovery(workspace):
    w = workspace
    del w.env["AGENT_FLOW_HOME"]
    Path(w.env["AGENT_FLOW_USER_CONFIG"]).write_text('[adapters.codex.env]\nCODEX_HOME = "/my/codex"\n')
    assert w.json("agent", "discover")["configured"] is False


def test_home_init_rejects_malformed_settings_before_writing(workspace):
    w = workspace
    settings = Path(w.env["AGENT_FLOW_USER_CONFIG"])
    settings.write_text("[broken")
    result = w.run("home", "init", str(w.home), ok=False)
    assert str(settings) in result.stderr
    assert settings.read_text() == "[broken"
    assert not w.home.exists()


@pytest.mark.parametrize("symlink", [False, True])
def test_home_init_rejects_in_checkout_destination_before_writing(workspace, symlink):
    w = workspace
    destination = w.source / "work"
    if symlink:
        destination = w.base / "work-link"
        destination.symlink_to(w.source / "work", target_is_directory=True)
    result = w.run("home", "init", str(destination), ok=False)
    assert "outside the source checkout" in result.stderr
    assert not (w.source / "work").exists()
    assert not Path(w.env["AGENT_FLOW_USER_CONFIG"]).exists()


def test_retired_templates_leave_gates_fresh_and_branch_changes_stale_them(workspace):
    w = workspace
    paths = w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    target = Path(active["brief_path"])
    w.mark("implementation-review", target)

    def gate(*prefix):
        return w.json(*prefix, "agent", "gate", "status", "--gate", "implementation-review")

    assert gate()["state"] == "QUALITY_GATE_FRESH"
    template = Path(paths["config"]).parent / "templates/prompts/implement.md.j2"
    template.parent.mkdir(parents=True)
    template.write_text("Additional implementation requirement.\n")
    assert gate()["state"] == "QUALITY_GATE_FRESH"
    assert "Additional implementation requirement." not in w.run("agent", "prompt", "implement").stdout
    assert template.read_text() == "Additional implementation requirement.\n"
    w.mark("implementation-review", target)
    w.checkouts[str(w.source)]["branch"] = "renamed"
    w.save()
    assert gate()["state"] == "QUALITY_GATE_REQUIRED"
    attempt = active["execution"]["id"]
    assert gate("--execution", attempt)["state"] == "QUALITY_GATE_REQUIRED"
    w.run("agent", "--execution", attempt, "execution", "update", "rebind")
    assert gate()["state"] == "QUALITY_GATE_REQUIRED"


def test_execution_records_are_portable_while_bindings_gates_and_locks_are_local(workspace):
    w = workspace
    w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    paths = w.json("agent", "paths")
    record = w.mark("implementation-review", Path(active["brief_path"]))
    assert Path(record["record"]).is_relative_to(w.state)
    assert Path(paths["gates"]).is_relative_to(w.state)
    assert list(w.state.rglob("binding.json"))
    assert list(w.state.rglob("*.lock"))
    assert list(w.state.rglob("owner.json"))
    assert Path(active["brief_path"]).is_relative_to(w.home)
    execution = Path(active["brief_path"]).parent / "execution.json"
    assert execution.is_file()
    assert str(w.source) not in execution.read_text()
    for pattern in ("binding.json", "owner.json", "*.lock", "*review.json"):
        assert not list(w.home.rglob(pattern))
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


def test_configure_rejects_missing_explicit_external_config_before_launch(workspace):
    w = workspace
    missing = w.base / "missing.config"
    result = w.run("--config", str(missing), "configure", ok=False)
    assert "missing" in result.stderr and str(missing) in result.stderr
    assert not (w.base / "provider.json").exists()
    assert not missing.exists()
    assert not w.home.exists() and not w.state.exists()
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


@pytest.mark.parametrize("existing", [False, True])
def test_init_rejects_explicit_config_before_writing_embedded_files(workspace, existing):
    w = workspace
    selected = w.base / "selected.config"
    if existing:
        selected.write_text('[project]\nname = "selected"\nflavor = "python-lib"\n')
    before = selected.read_bytes() if existing else None
    result = w.run("--config", str(selected), "init", "--no-agent", ok=False)
    assert "--config" in result.stderr
    assert (selected.read_bytes() if selected.exists() else None) == before
    assert not w.home.exists() and not w.state.exists()
    assert not (w.base / "provider.json").exists()
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


@pytest.mark.parametrize("action", ["implement", "finish"])
def test_explicit_execution_requires_rebind_before_work_on_another_branch(workspace, action):
    w = workspace
    w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    attempt = active["execution"]["id"]
    w.checkouts[str(w.source)]["branch"] = "other"
    w.save()
    # A review on the new branch is not a substitute for transferring the binding.
    w.json(
        "--execution",
        attempt,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        active["brief_path"],
        "--review-agent-id",
        "fresh-review-on-other-branch",
    )
    provider_before = (w.base / "provider.json").read_bytes()
    result = w.run("--execution", attempt, action, ok=False)
    assert "rebind" in result.stderr
    assert (w.base / "provider.json").read_bytes() == provider_before
    w.run("agent", "--execution", attempt, "execution", "update", "rebind")
    assert w.json("agent", "current")["execution"]["branch"] == "other"
    w.mark("implementation-review", Path(active["brief_path"]))
    w.run(action)


@pytest.mark.parametrize("subdirectory", ["briefs", "executions", "checkouts", "brief-gates"])
def test_storage_subdirectory_symlinks_cannot_redirect_writes_into_checkout(workspace, subdirectory):
    w = workspace
    paths = w.init()
    brief = w.brief() if subdirectory in {"executions", "checkouts"} else None
    if subdirectory == "brief-gates":
        brief = Path(w.run("new", "redirected").stdout.strip())
    discovery = w.json("agent", "discover")["storage"]
    parent = (
        Path(paths["config"]).parent if subdirectory in {"briefs", "executions"} else Path(discovery["local_state"])
    )
    parent.mkdir(parents=True, exist_ok=True)
    (parent / subdirectory).symlink_to(w.source, target_is_directory=True)
    if subdirectory == "brief-gates":
        result = w.run(
            "agent",
            "gate",
            "mark-clean",
            "--gate",
            "brief-review",
            "--target",
            str(brief),
            "--review-agent-id",
            "test-reviewer",
            ok=False,
        )
    else:
        result = w.run("implement", brief.stem, ok=False) if brief else w.run("new", "redirected", ok=False)
    assert "outside the source checkout" in result.stderr
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


def test_symlinked_gate_file_cannot_overwrite_source_file(workspace):
    w = workspace
    w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    gates = Path(w.json("agent", "paths")["gates"])
    source = w.source / "source.txt"
    (gates / "implementation-review.json").symlink_to(source)
    result = w.run(
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        active["brief_path"],
        "--review-agent-id",
        "test-reviewer",
        ok=False,
    )
    assert "outside the source checkout" in result.stderr
    assert source.read_text() == "original\n"


@pytest.mark.parametrize("provider", ["codex", "claude"])
@pytest.mark.parametrize("registered", [False, True])
def test_explicit_config_owner_launch_receives_access_to_its_directory(workspace, provider, registered):
    w = workspace
    if registered:
        w.init()
    selected = w.base / "separate-configs/project.config"
    selected.parent.mkdir()
    selected.write_text('[project]\nname = "selected"\nflavor = "python-lib"\n')
    w.run("--config", str(selected), "configure", "--provider", provider)
    invocation = json.loads((w.base / "provider.json").read_text())
    args = invocation["args"]
    granted = [Path(args[i + 1]) for i, value in enumerate(args[:-1]) if value == "--add-dir"]
    assert selected.parent in granted
    assert all(path.is_dir() for path in granted)
    assert invocation["cwd"] == str(w.source)
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


def test_repair_prompt_uses_explicit_config_path_for_user_owned_surfaces(workspace):
    w = workspace
    w.init()
    selected = w.base / "custom-policy.toml"
    selected.write_text(
        '[project]\nname = "custom"\nflavor = "python-lib"\n[surfaces]\nenabled = ["configuration", "public_api"]\n[unknown]\nvalue = true\n'
    )
    before = selected.read_bytes()
    w.run("--config", str(selected), "configure")
    prompt = json.loads((w.base / "provider.json").read_text())["args"][-1]
    repair = next(line for line in prompt.splitlines() if "treat repairing it as the first task" in line)
    preservation = next(line for line in prompt.splitlines() if "inspect the exact raw list" in line)
    assert f"`{selected}`" in repair
    assert f"`{selected}`" in preservation
    assert "`agent-flow.config`" not in repair + preservation
    assert "- `configuration`:" in prompt and "- `public_api`:" in prompt
    assert selected.read_bytes() == before


def test_agent_storage_options_and_emitted_commands_keep_allowlisted_prefix(workspace):
    w = workspace
    paths = w.init()
    brief = w.brief()
    active = w.json("implement", brief.stem)["current"]
    selection = [
        "--mode",
        "stealth",
        "--home",
        str(w.home),
        "--config",
        paths["config"],
        "--execution",
        active["execution"]["id"],
    ]
    assert w.json("agent", *selection, "current") == w.json(*selection, "agent", "current")
    discovered = w.json("agent", *selection, "discover")
    command = shlex.split(re.findall(r"`([^`]+)`", discovered["instruction"])[0])
    assert command[:2] == ["agent-flow", "agent"]
    assert w.run(*command[1:]).returncode == 0
    prompt = w.run("agent", *selection, "prompt", "configure").stdout
    assert "agent-flow --" not in prompt
    assert "agent-flow agent --mode stealth" in prompt
    guidance = w.json("agent", *selection, "config", "help")
    assert all("agent-flow --" not in step for step in guidance["safe_update_flow"])
    w.run("agent", *selection, "sync")
    assert len(w.json("agent", "execution", "list")) == 1
    assert "No such command" in w.run("execution", "list", ok=False).stderr
    assert list(w.source.iterdir()) == [w.source / "source.txt"]


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_agent_implement_activates_reviewed_brief_and_prints_workflow_without_launch(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    unreviewed = Path(w.run("new", "unreviewed").stdout.strip())
    result = w.run("agent", "implement", unreviewed.stem, ok=False)
    assert "fresh ready brief quality gate" in result.stderr
    assert w.json("agent", "current") == {}
    brief = w.brief()
    prompt = w.run("agent", "implement", brief.stem).stdout
    active = w.json("agent", "current")
    assert active["id"] == brief.stem
    assert prompt.startswith(w.run("agent", "prompt", "implement").stdout.rstrip())
    assert "Mode: brief-targeted implementation" in prompt
    assert f"Change Brief: {active['brief_path']}" in prompt
    managed = {path: path.read_bytes() for path in w.base.rglob("*") if path.is_file()}
    assert w.run("agent", "implement").stdout == prompt
    assert w.run("agent", "implement", brief.stem).stdout == prompt
    assert {path: path.read_bytes() for path in w.base.rglob("*") if path.is_file()} == managed
    assert w.json("agent", "current") == active
    w.mark("brief-review", unreviewed)
    assert "another change is active" in w.run("agent", "implement", unreviewed.stem, ok=False).stderr
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
    if mode == "stealth":
        assert list(w.source.iterdir()) == [w.source / "source.txt"]


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_agent_implement_keeps_ad_hoc_objective_out_of_managed_state(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    briefs = Path(w.json("agent", "paths")["briefs"])
    before = sorted(briefs.glob("*"))
    prompt = w.run("agent", "implement", "Fix the typo").stdout
    assert "Mode: ad hoc implementation\nObjective: Fix the typo\n" in prompt
    assert w.json("agent", "current") == {}
    assert sorted(briefs.glob("*")) == before
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_agent_clarify_resolves_or_creates_brief_and_prints_workflow_without_launch(workspace, mode):
    w = workspace
    w.run("init", "--mode", mode, "--no-agent")
    workflow = w.run("agent", "prompt", "clarify").stdout
    briefs = Path(w.json("agent", "paths")["briefs"])
    prompt = w.run("agent", "clarify", "add export").stdout
    (created,) = briefs.glob("*-add-export.md")
    assert prompt.startswith(workflow.rstrip())
    assert f"Mode: brief-targeted clarification\nChange Brief: {created}\n" in prompt
    assert w.run("agent", "clarify", created.stem[:4]).stdout == prompt
    before = sorted(briefs.iterdir())
    assert (
        "Mode: ad hoc clarification\nObjective: tweak docs\n"
        in w.run("agent", "clarify", "--ad-hoc", "tweak docs").stdout
    )
    assert "Mode: raw clarification chat" in w.run("agent", "clarify").stdout
    assert sorted(briefs.iterdir()) == before
    assert w.json("agent", "current") == {}
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()


@pytest.mark.parametrize("command", [["clarify", "add export"], ["implement", "Fix the typo"]])
def test_agent_workflow_entry_points_never_initialize_an_unconfigured_repository(workspace, command):
    w = workspace
    assert w.json("agent", "discover")["configured"] is False
    result = w.run("agent", *command, ok=False)
    assert "missing agent-flow.config" in result.stderr
    assert list(w.source.iterdir()) == [w.source / "source.txt"]
    assert not w.home.exists()
    assert not w.state.exists()
    assert not Path(w.env["FAKE_PROVIDER_LOG"]).exists()
