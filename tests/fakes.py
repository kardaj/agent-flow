"""Stateful fakes for outside-world adapters used by workflow tests."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from agent_flow.adapters.agent_cli import AgentCliCommandNotFoundError, AgentCliInvocation, AgentCliResult
from agent_flow.adapters.capture import CaptureCommandNotFoundError, CaptureOutput, CaptureResult
from agent_flow.design_review import VARIANTS_VARIABLE
from agent_flow.gate_records import write_gate_record
from agent_flow.trunk import CatalogGit


class MovingTrunk(CatalogGit):
    """Use disposable Git data until the clone or replacement becomes visible."""

    def __init__(self, target, after_write, competing):
        self.target = target
        self.original = target.read_bytes()
        self.after_write = after_write
        self.competing = competing
        self.observed = None

    def revision(self, root, repo):
        if self.observed is None and (root / ".git").exists():
            current = self.target.read_bytes()
            if not self.after_write or current != self.original:
                self.observed = current
                if self.competing:
                    self.target.write_bytes(b'project.name="newer"\n')
        return "advanced" if self.observed is not None else super().revision(root, repo)


class FailingActivityFile:
    """Keep the started entry on disk, then fail an append or close."""

    def __init__(self, fail_at):
        self.fail_at = fail_at

    @contextmanager
    def open(self, path):
        if self.fail_at == "open":
            raise OSError("test log open failed")
        with path.open("a") as stream:
            self.stream = stream
            self.writes = 0
            yield self
        if self.fail_at == "close":
            raise OSError("test log close failed")

    def write(self, text):
        self.writes += 1
        if (self.fail_at == "start" and self.writes == 1) or (self.fail_at == "append" and self.writes == 2):
            raise OSError("test log write failed")
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()


class ReviewGitHub:
    """Transport for review-publication tests, with observable writes and an editable discussion."""

    owner = "test-org"
    repository = "test-project"

    def __init__(self, login="test-user"):
        self.login = login
        self.thread_reads = 0
        self.resolution_error = None
        self.resolve_before_error = False
        self.head = "1" * 40
        self.head_after_reply = None
        self.writes = []
        self.thread = {
            "id": "T",
            "isResolved": False,
            "viewerCanResolve": True,
            "comments": {"nodes": [{"databaseId": 11, "body": "Original discussion"}]},
        }

    def rest(self, method, path, payload=None):
        self.writes.append((method, path, payload))
        if method == "POST" and path.endswith("/comments/11/replies"):
            if self.head_after_reply:
                self.head = self.head_after_reply
            self.thread["comments"]["nodes"].append(
                {"author": {"login": self.login}, "body": payload["body"], "databaseId": 12}
            )
        return {}

    def graphql(self, query, variables):
        if query.startswith("query ReviewPublisher"):
            return {"viewer": {"login": self.login}}
        if query.startswith("query "):
            self.thread_reads += 1
            return {"node": self.thread}
        self.writes.append(("graphql", query, variables))
        if self.resolution_error:
            self.thread["isResolved"] = self.resolve_before_error
            raise self.resolution_error
        self.thread["isResolved"] = True
        return {"resolveReviewThread": {"thread": {"isResolved": True}}}


class ConcurrentGateReplacement:
    """A cooperating writer arrives after the byte comparison, before atomic rename."""

    def __init__(self, record: dict[str, Any]) -> None:
        self.record = record
        self.blocked = False
        self.destination: Path | None = None

    def replace(self, source: Path, destination: Path) -> None:
        self.destination = destination
        try:
            write_gate_record(destination, self.record, wait=False)
        except BlockingIOError:
            self.blocked = True
        os.replace(source, destination)

    def finish_waiting_writer(self) -> None:
        assert self.destination is not None
        if self.blocked:
            write_gate_record(self.destination, self.record)


class FakeGateFiles:
    """Owned record bytes with named discovery, read, replacement and interruption faults."""

    def __init__(self, records: dict[Path, bytes]) -> None:
        self.records = dict(records)
        self.unreadable: set[Path] = set()
        self.unlistable: set[Path] = set()
        self.unwritable: set[Path] = set()
        self.interrupt_at: Path | None = None
        self.replaced: list[Path] = []

    def children(self, path: Path, boundary: Path) -> list[Path]:
        if path in self.unlistable:
            raise OSError("test-directory-unavailable")
        return sorted(
            {
                path / candidate.relative_to(path).parts[0]
                for candidate in self.records.keys() | self.unlistable
                if candidate.is_relative_to(path) and candidate != path
            }
        )

    def read(self, path: Path, boundary: Path) -> bytes:
        if path in self.unreadable:
            raise OSError("test-record-unreadable")
        return self.records[path]

    def replace(self, path: Path, boundary: Path, before: bytes, after: bytes) -> None:
        if path == self.interrupt_at:
            raise KeyboardInterrupt
        if path in self.unwritable:
            raise OSError("test-atomic-replacement-failed")
        assert self.records[path] == before
        self.records[path] = after
        self.replaced.append(path)


class FakeAgentCli:
    """Agent CLI adapter that records launches instead of starting a provider process.

    Inject it through the root Click context object: `CliRunner().invoke(cli, args, obj=CliAdapters(agent_cli=fake))`.
    """

    def __init__(self, *, installed: bool = True) -> None:
        self.installed = installed
        self.invocations: list[AgentCliInvocation] = []

    def launch(self, invocation: AgentCliInvocation) -> AgentCliResult:
        if not self.installed:
            raise AgentCliCommandNotFoundError(invocation.command)
        self.invocations.append(invocation)
        return AgentCliResult(0)


class FakeCapture:
    """Capture adapter that writes one image per declared variant instead of starting the repository's command.

    It models a missing executable, a nonzero exit with output, variants the command leaves empty, and a transcript
    write failure. Inject it
    through the root Click context object: `CliRunner().invoke(cli, args, obj=CliAdapters(capture=fake))`.
    """

    def __init__(
        self,
        *,
        installed: bool = True,
        returncode: int = 0,
        empty: set[str] | None = None,
        lines: list[str] | None = None,
        log_error: str | None = None,
    ) -> None:
        self.installed = installed
        self.log_error = log_error
        self.returncode = returncode
        self.empty = empty or set()
        self.lines = lines or []
        self.calls: list[dict[str, Any]] = []

    def capture(
        self,
        command: Sequence[str],
        cwd: Path,
        environment: Mapping[str, str],
        *,
        verbose: bool = False,
        output_path: Path | None = None,
    ) -> CaptureResult:
        if not self.installed:
            raise CaptureCommandNotFoundError(command[0])
        self.calls.append({"command": list(command), "cwd": cwd, "environment": dict(environment)})
        output = CaptureOutput(output_path, verbose)
        for line in self.lines:
            output.write(f"{line}\n".encode())
        if not self.returncode:
            for variant in json.loads(environment[VARIANTS_VARIABLE]):
                if variant["id"] not in self.empty:
                    (Path(variant["directory"]) / "screen.png").write_bytes(b"png")
        result = output.result(self.returncode)
        return replace(result, log_error=self.log_error) if self.log_error else result


class StructuredReviewProvider:
    """Replay native provider events and record actual CLI arguments outside the project.

    Launch `n` replays `events-n.jsonl` when present and the final completion otherwise. A design review prompt names
    its lens; launch `k` of a lens replays `events-<lens>-<k>.jsonl` (see `complete_lens`) when present, records its
    prompt and arguments in `prompt-<lens>` and `args-<lens>`, and exits with `exit-status-<lens>` when present.
    `await_lenses` makes lenses wait for each other to start, and `change_during_lens` edits a file while a lens runs.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        directory.mkdir()
        self.events = directory / "events.jsonl"
        self.exit_status = directory / "exit-status"
        self.args = directory / "args"
        self.prompt = directory / "prompt"
        self.cwd = directory / "cwd"
        self.calls = directory / "calls"
        for provider in ("codex", "claude"):
            executable = directory / provider
            executable.write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' launch >> {shlex.quote(str(self.calls))}\n"
                f"launch=$(wc -l < {shlex.quote(str(self.calls))} | tr -d ' ')\n"
                f"pwd > {shlex.quote(str(self.cwd))}\n"
                f"printf '%s\\n' \"$@\" > {shlex.quote(str(directory))}/args.$$\n"
                f"cp {shlex.quote(str(directory))}/args.$$ {shlex.quote(str(self.args))}\n"
                'while [ "$#" -gt 1 ]; do shift; done\n'
                f"tmp={shlex.quote(str(directory))}/prompt.$$\n"
                'if [ "$1" = "-" ]; then cat > "$tmp"; else printf "%s" "$1" > "$tmp"; fi\n'
                f'cp "$tmp" {shlex.quote(str(self.prompt))}\n'
                "lens=$(sed -n 's/^Lens: `\\([a-z]*\\)`$/\\1/p' \"$tmp\" | head -n 1)\n"
                f"dir={shlex.quote(str(directory))}\n"
                'if grep -q "^## Author handoff$" "$tmp"; then lens=author; pwd > "$dir/cwd-author"; fi\n'
                'if grep -q "^Perform an independent read-only documentation review" "$tmp"; then cp "$tmp" "$dir/documentation-prompt"; cp "$dir/args.$$" "$dir/documentation-args"; fi\n'
                'events="$dir/events-$launch.jsonl"\n'
                f'[ -f "$events" ] || events={shlex.quote(str(self.events))}\n'
                'if [ -f "$dir/documentation.jsonl" ] && grep -q "^Perform an independent read-only documentation review" "$tmp"; then events="$dir/documentation.jsonl"; fi\n'
                f"status_file={shlex.quote(str(self.exit_status))}\n"
                'if [ -n "$lens" ]; then\n'
                '  mv "$tmp" "$dir/prompt-$lens"\n'
                '  cp "$dir/args.$$" "$dir/args-$lens"\n'
                '  printf "%s\\n" launch >> "$dir/calls-$lens"\n'
                '  count=$(wc -l < "$dir/calls-$lens" | tr -d " ")\n'
                '  if [ "$lens" = author ] && [ -f "$dir/author-$count" ]; then\n'
                '    dest=$(sed -n "s/^Report path: //p" "$dir/prompt-author" | head -n 1)\n'
                '    cp "$dir/author-$count" "$dest" || exit $?\n'
                "  fi\n"
                '  [ -f "$dir/events-$lens-$count.jsonl" ] && events="$dir/events-$lens-$count.jsonl"\n'
                '  [ -f "$dir/exit-status-$lens" ] && status_file="$dir/exit-status-$lens"\n'
                '  : > "$dir/started-$lens"\n'
                '  if [ -f "$dir/barrier" ]; then\n'
                '    for other in $(cat "$dir/barrier"); do\n'
                "      waited=0\n"
                '      while [ ! -f "$dir/started-$other" ] && [ "$waited" -lt 200 ]; do sleep 0.05; waited=$((waited + 1)); done\n'
                '      [ -f "$dir/started-$other" ] || exit 97\n'
                "    done\n"
                "  fi\n"
                '  [ -f "$dir/change-$lens" ] && cp "$dir/change-$lens" "$(cat "$dir/change-path-$lens")"\n'
                "else\n"
                '  rm -f "$tmp"\n'
                "fi\n"
                'if [ -f "$dir/change" ]; then cp "$dir/change" "$(cat "$dir/change-path")" || exit $?; fi\n'
                'rm -f "$dir/args.$$"\n'
                "pass=implementation\n"
                'if [ "$events" = "$dir/documentation.jsonl" ]; then pass=documentation; fi\n'
                'if [ -p "$dir/hold-$pass" ]; then read -r outcome < "$dir/hold-$pass";\n'
                '  if [ "$outcome" = timeout ]; then echo "provider timed out" >&2; exit 124; fi\n'
                "fi\n"
                'cat "$events"\n'
                'if [ -p "$dir/replied" ]; then echo "$pass" > "$dir/replied"; fi\n'
                "printf '%s\\n' 'provider diagnostic' >&2\n"
                'exit "$(cat "$status_file")"\n'
            )
            executable.chmod(0o755)

    def complete(self, *reports: Any, provider: str = "codex", returncode: int = 0) -> None:
        """Serve `reports` to successive launches, repeating the last one."""

        (self.directory / "documentation.jsonl").unlink(missing_ok=True)
        for stale in self.directory.glob("events-*.jsonl"):
            stale.unlink()
        for launch, report in enumerate(reports, start=1):
            session = "test-review-session" if launch == 1 else f"test-review-session-{launch}"
            lines = "".join(json.dumps(event) + "\n" for event in self._events(report, provider, session))
            (self.directory / f"events-{launch}.jsonl").write_text(lines)
            self.events.write_text(lines)
        self.exit_status.write_text(str(returncode))

    def complete_documentation(self, inspection: str | None = "complete", readiness: str = "ready") -> None:
        report = {"readiness": readiness, "report": f"Documentation inspection {inspection or 'incomplete'}"}
        if inspection:
            report["inspection"] = inspection
        events = self._events(report, "codex", "test-doc-session")
        (self.directory / "documentation.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events))

    def complete_lens(self, lens: str, *reports: Any, provider: str = "codex", returncode: int | None = None) -> None:
        """Serve `reports` to the next launches of one design review lens, repeating the last one; a `returncode`
        makes that lens exit with it. Launch `n` reports session `test-<lens>-session-<n>`."""

        for stale in self.directory.glob(f"events-{lens}-*.jsonl"):
            stale.unlink()
        first = self.lens_launches(lens) + 1
        for launch, report in enumerate(reports, start=first):
            session = f"test-{lens}-session-{launch}"
            lines = "".join(json.dumps(event) + "\n" for event in self._events(report, provider, session))
            (self.directory / f"events-{lens}-{launch}.jsonl").write_text(lines)
        last = first + len(reports) - 1
        for repeat in range(last + 1, last + 4):
            (self.directory / f"events-{lens}-{repeat}.jsonl").write_text(
                (self.directory / f"events-{lens}-{last}.jsonl").read_text()
            )
        exit_status = self.directory / f"exit-status-{lens}"
        if returncode is None:
            exit_status.unlink(missing_ok=True)
        else:
            exit_status.write_text(str(returncode))

    def await_lenses(self, *lenses: str) -> None:
        """Make every lens launch wait until each of `lenses` has started, proving they run concurrently; a launch
        whose peer never starts within ten seconds exits 97."""

        (self.directory / "barrier").write_text(" ".join(lenses) + "\n")

    def change_during_review(self, path: Path, contents: str) -> None:
        (self.directory / "change-path").write_text(str(path))
        (self.directory / "change").write_text(contents)

    def change_during_lens(self, lens: str, path: Path, contents: str) -> None:
        """Make each launch of `lens` write `contents` to `path` before replaying its report."""

        (self.directory / f"change-path-{lens}").write_text(str(path))
        (self.directory / f"change-{lens}").write_text(contents)

    def lens_launches(self, lens: str) -> int:
        calls = self.directory / f"calls-{lens}"
        return len(calls.read_text().splitlines()) if calls.exists() else 0

    @staticmethod
    def _events(report: Any, provider: str, session: str) -> list[dict[str, Any]]:
        if provider == "codex":
            return [
                {"type": "thread.started", "thread_id": session},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "PRIVATE EXPLORATION"}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(report)}},
                {"type": "turn.completed"},
            ]
        return [
            {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "session_id": session,
                "structured_output": report,
            }
        ]


class WorkflowWorkspace:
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
if " ".join(args) in data.get("fail", {}):
    print(data["fail"][" ".join(args)], file=sys.stderr)
    sys.exit(128)
if args == ["rev-parse", "--show-toplevel"]: print(root)
elif args == ["rev-parse", "--absolute-git-dir"]: print(data["git_dir"])
elif args == ["symbolic-ref", "--quiet", "HEAD"]:
    if not data["branch"]: sys.exit(1)
    print("refs/heads/" + data["branch"])
elif args == ["remote"]: print("\\n".join(data["remotes"]))
elif args[:2] == ["remote", "get-url"]: print(data["remotes"][args[2]])
elif args == ["rev-parse", "--verify", "HEAD"]: print(data["head"])
elif args[:4] == ["rev-parse", "--verify", "--quiet", "--end-of-options"]:
    ref = args[4].removesuffix("^{commit}")
    commit = data.get("refs", {}).get(ref, data["head"] if ref == "HEAD" else None)
    if not commit: sys.exit(1)
    print(commit)
elif args[:2] == ["ls-tree", "-rz"]:
    import hashlib
    for path, content in data.get("trees", {}).get(args[2], {}).items():
        oid = hashlib.sha256(content.encode()).hexdigest()
        sys.stdout.write("100644 blob " + oid + "\\t" + path + "\\0")
elif args[:2] == ["cat-file", "blob"]:
    import hashlib
    content = next((v for tree in data.get("trees", {}).values() for v in tree.values() if hashlib.sha256(v.encode()).hexdigest() == args[2]), None)
    if content is None: sys.exit(1)
    sys.stdout.write(content)
elif args[:5] == ["--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=normal"]:
    excluded = args[7].removeprefix(":(top,exclude,literal)") if args[5:7] == ["--", "."] else None
    only = args[6].removeprefix(":(top,literal)") if args[5:6] == ["--"] and len(args) == 7 else None
    sys.stdout.write("".join(entry + "\\0" for entry in data.get("status", []) if entry[3:] != excluded and (only is None or entry[3:] == only)))
elif args[:2] == ["config", "--get"]:
    value = data.get("config", {}).get(args[2])
    if value is None: sys.exit(1)
    print(value)
elif args == ["ls-files", "--cached", "--others", "--exclude-standard", "-z"]:
    sys.stdout.write("".join(path + "\\0" for path in data.get("files", ["source.txt"])))
elif args[:4] == ["diff","--name-only","--no-renames","-z"] or args == ["ls-files","--others","--exclude-standard","-z"]:
    untracked = args[0] == "ls-files"
    sys.stdout.write("".join(entry[3:] + "\\0" for entry in data.get("status",[]) if entry.startswith("?? ") == untracked))
elif args == ["ls-files", "--stage", "-z"]:
    sys.stdout.write("".join("160000 " + commit + " 0\\t" + path + "\\0" for path, commit in data.get("gitlinks", {}).items()))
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

    def docs_baseline(self, ref: str, commit: str, tree: dict[str, str], files: Sequence[str]) -> None:
        self.checkouts[str(self.source)].update(refs={ref: commit}, trees={commit: tree}, files=list(files))
        self.save()

    def set_files(self, *paths: str) -> None:
        self.checkouts[str(self.source)]["files"] = list(paths)
        self.save()

    def save(self):
        self.git_state.write_text(json.dumps(self.checkouts))

    def switch_branch(self, branch: str, *, checkout: Path | None = None, config: dict[str, str] | None = None):
        """Check out `branch` (empty for a detached HEAD); `config` replaces the checkout's Git config when given."""
        state = self.checkouts[str(checkout or self.source)]
        state["branch"] = branch
        if config is not None:
            state["config"] = config
        self.save()

    def set_head(self, head: str, *, checkout: Path | None = None):
        """Move the checkout's `HEAD` to commit `head`."""
        self.checkouts[str(checkout or self.source)]["head"] = head
        self.save()

    def set_remotes(self, remotes: dict[str, str], *, checkout: Path | None = None):
        """Replace the checkout's configured remotes."""
        self.checkouts[str(checkout or self.source)]["remotes"] = remotes
        self.save()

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
        return json.loads(self.run(*args, **kwargs).stdout)

    def implement_and_read_current(self, slug: str, **kwargs):
        """Activate the brief with `implement`, then return `agent current`."""
        self.run("implement", slug, **kwargs)
        return self.json("agent", "current", **kwargs)

    def init(self):
        self.run("init", "--mode", "stealth", "--no-agent")
        return self.json("agent", "paths")

    def reviewed_brief(self, slug="example"):
        """Create a brief with `new` and mark its brief review clean."""
        path = Path(self.run("new", slug).stdout.strip())
        self.mark("brief-review", path)
        return path

    def install_clarification_owner(self):
        """A child process which follows the pointed-at brief review and gate instructions."""
        tools = self.base / "bin"
        (tools / "claude").write_text(
            f"#!{sys.executable}\n"
            + r"""
import pathlib, re, shlex, subprocess, sys
prompt = sys.argv[-1]
brief = pathlib.Path(re.search(r"^Change Brief: (.+)$", prompt, re.M)[1])
assert "Mode: brief-targeted clarification" in prompt
review = shlex.split(re.search(r"`([^`]+ review brief --target) <brief> -o <log>`", prompt)[1])
mark = shlex.split(re.search(r"`([^`]+ gate mark-clean --gate brief-review --target) <brief>", prompt)[1])
brief.write_text(brief.read_text() + "\nClarified acceptance criterion.\n")
log = pathlib.Path(__file__).parent / "brief-review.log"
subprocess.run([*review, str(brief), "--agent", "codex", "-o", str(log)], check=True)
assert "readiness: ready" in log.read_text()
subprocess.run([*mark, str(brief), "--review-agent-id", "test-independent-review", "--readiness", "ready"], check=True)
"""
        )
        (tools / "codex").write_text(
            f"#!{sys.executable}\n"
            + """
import sys
prompt = sys.stdin.read() if sys.argv[-1] == "-" else sys.argv[-1]
assert "Gate: brief-review" in prompt
print("session-id: test-independent-review")
print("readiness: ready")
"""
        )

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


GH_SCRIPT = r"""import json, os, pathlib, re, sys
from urllib.parse import parse_qs, unquote, urlsplit
state = json.loads(pathlib.Path(os.environ["FAKE_GITHUB_STATE"]).read_text())
args = sys.argv[1:]
with open(os.environ["FAKE_GITHUB_STATE"] + ".calls", "a") as calls:
    calls.write(json.dumps(args) + "\n")
with open(os.environ["FAKE_GITHUB_STATE"] + ".routes", "a") as routes:
    routes.write(json.dumps(os.environ.get("GH_REPO")) + "\n")
if args[:1] != ["api"]:
    print("unexpected gh command: " + repr(args), file=sys.stderr)
    sys.exit(90)
selector = args[args.index("--jq") + 1] if "--jq" in args else None
parts = urlsplit("graphql" if "graphql" in args else args[-1])
query = {key: values[0] for key, values in parse_qs(parts.query).items()}
path = parts.path
if state.get("fail") and state.get("fail_endpoint") in (None, path):
    print(state["fail"], file=sys.stderr)
    sys.exit(1)
repos = state["repos"]
def not_found():
    print("gh: Not Found (HTTP 404)", file=sys.stderr)
    sys.exit(1)
def repo(name):
    return repos[name] if name in repos else not_found()
def check_runs(runs):
    # GitHub's default filter, latest, keeps only the most recent run of each check name.
    if query.get("filter", "latest") == "all":
        return runs
    latest = {}
    for run in runs:
        if run["name"] not in latest or run["id"] > latest[run["name"]]["id"]:
            latest[run["name"]] = run
    return [run for run in runs if latest[run["name"]] is run]
def aggregate():
    fields = dict(args[i + 1].split("=", 1) for i, arg in enumerate(args) if arg == "-f")
    name, head = fields["owner"] + "/" + fields["name"], fields["commit"]
    if os.environ.get("GH_REPO") != name or "nodes" in fields["query"]:
        print("wrong GraphQL route or privileged node query", file=sys.stderr)
        sys.exit(90)
    source = repo(name)
    if head in source.get("aggregate_responses", {}):
        return source["aggregate_responses"][head]
    runs, statuses = {}, {}
    for run in check_runs(source["check_runs"].get(head, [])):
        state = (run["conclusion"] or run["status"]).upper()
        runs[state] = runs.get(state, 0) + 1
    for status in source["statuses"].get(head, []):
        state = status["state"].upper()
        statuses[state] = statuses.get(state, 0) + 1
    overall = "PENDING" if any(s in runs for s in ("IN_PROGRESS", "PENDING", "QUEUED", "WAITING")) or any(s in statuses for s in ("PENDING", "EXPECTED")) else "SUCCESS"
    if any(s in runs for s in ("FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STALE", "STARTUP_FAILURE")) or any(s in statuses for s in ("FAILURE", "ERROR")):
        overall = "FAILURE"
    contexts = {
        "totalCount": sum(runs.values()) + sum(statuses.values()),
        "checkRunCount": sum(runs.values()), "statusContextCount": sum(statuses.values()),
        "checkRunCountsByState": [{"state": s, "count": c} for s, c in runs.items()],
        "statusContextCountsByState": [{"state": s, "count": c} for s, c in statuses.items()],
    }
    return {"data": {"repository": {"object": {"oid": head, "statusCheckRollup": {"state": overall, "contexts": contexts}}}}}
routes = [
    (r"graphql", lambda m: aggregate()),
    (r"repos/([^/]+/[^/]+)", lambda m: {"full_name": m[1], "default_branch": repo(m[1])["default_branch"], **({"parent": {"full_name": repo(m[1])["parent"]}} if repo(m[1]).get("parent") else {})}),
    (r"repos/([^/]+/[^/]+)/git/ref/heads/(.+)", lambda m: {"object": {"sha": repo(m[1])["refs"][unquote(m[2])]}} if unquote(m[2]) in repo(m[1])["refs"] else not_found()),
    (r"repos/([^/]+/[^/]+)/pulls", lambda m: [pr for pr in repo(m[1])["pulls"] if pr["head_label"] == query["head"]]),
    (r"repos/([^/]+/[^/]+)/commits/([0-9a-f]+)/check-runs", lambda m: {"check_runs": check_runs(repo(m[1])["check_runs"].get(m[2], []))}),
    (r"repos/([^/]+/[^/]+)/commits/([0-9a-f]+)/status", lambda m: {"statuses": repo(m[1])["statuses"].get(m[2], [])}),
    (r"repos/([^/]+/[^/]+)/issues/(\d+)/comments", lambda m: repo(m[1])["comments"].get(m[2], {}).get("comment", [])),
    (r"repos/([^/]+/[^/]+)/pulls/(\d+)/reviews", lambda m: repo(m[1])["comments"].get(m[2], {}).get("review", [])),
    (r"repos/([^/]+/[^/]+)/pulls/(\d+)/comments", lambda m: repo(m[1])["comments"].get(m[2], {}).get("review_comment", [])),
]
for pattern, respond in routes:
    match = re.fullmatch(pattern, path)
    if match:
        value = respond(match)
        break
else:
    print("unexpected gh endpoint: " + repr(args), file=sys.stderr)
    sys.exit(90)
hook = state.get("during")
if hook and hook["fragment"] in path and hook.get("skip"):
    hook["skip"] -= 1
    pathlib.Path(os.environ["FAKE_GITHUB_STATE"]).write_text(json.dumps(state))
elif hook and hook["fragment"] in path:
    if "push" in hook:
        repository, branch, head = hook["push"]
        repos[repository]["refs"][branch] = head
    if "check_run" in hook:
        repository, head, run = hook["check_run"]
        repos[repository]["check_runs"].setdefault(head, []).append(run)
    if "write" in hook:
        destination, text = hook["write"]
        pathlib.Path(destination).write_text(text)
    state["during"] = None
    pathlib.Path(os.environ["FAKE_GITHUB_STATE"]).write_text(json.dumps(state))
if selector is None:
    print(json.dumps(value))
else:
    items = value if selector == ".[]" else value[re.fullmatch(r"\.(\w+)\[\]", selector)[1]]
    if "--paginate" not in args:
        items = items[:100]
    for item in items:
        print(json.dumps(item))
"""

CODEX_SCRIPT = r"""import json, os, pathlib, sys
with open(os.environ["FAKE_CODEX_CALLS"], "a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\n")
if os.environ.get("FAKE_CODEX_FAIL"):
    print("codex daemon unavailable", file=sys.stderr)
    sys.exit(3)
"""


def github_aggregate_response(
    head: str,
    *,
    runs: dict[str, int] | None = None,
    statuses: dict[str, int] | None = None,
    state: str = "SUCCESS",
    null_rollup: bool = False,
) -> dict[str, Any]:
    runs, statuses = runs or {}, statuses or {}
    contexts = {
        "totalCount": sum(runs.values()) + sum(statuses.values()),
        "checkRunCount": sum(runs.values()),
        "statusContextCount": sum(statuses.values()),
        "checkRunCountsByState": [{"state": s, "count": c} for s, c in runs.items()],
        "statusContextCountsByState": [{"state": s, "count": c} for s, c in statuses.items()],
    }
    commit = {"oid": head, "statusCheckRollup": None if null_rollup else {"state": state, "contexts": contexts}}
    return {"data": {"repository": {"object": commit}}}


def invalid_github_aggregate_response(head: str, condition: str) -> dict[str, Any]:
    """Corrupt one part of an otherwise valid hosted response."""
    response = github_aggregate_response(head, runs={"SUCCESS": 1})
    data = response["data"]
    repository = data["repository"]
    commit = repository["object"]
    rollup = commit["statusCheckRollup"]
    contexts = rollup["contexts"]
    run = contexts["checkRunCountsByState"][0]
    other_head = ("b" if head[0] != "b" else "c") + head[1:]
    mutations = {
        "missing_commit": (repository, "object", None),
        "missing_repository": (data, "repository", None),
        "errors": (response, "errors", [{"message": "test-partial access denied"}]),
        "wrong_commit": (commit, "oid", other_head),
        "total": (contexts, "totalCount", 2),
        "negative": (run, "count", -1),
        "boolean": (contexts, "totalCount", True),
        "unknown_state": (run, "state", "TEST_UNKNOWN"),
        "duplicate": (contexts, "checkRunCountsByState", [run, {"state": "SUCCESS", "count": 0}]),
        "null_counts": (contexts, "checkRunCountsByState", None),
        "rollup_state": (rollup, "state", "TEST_UNKNOWN"),
    }
    target, key, value = mutations[condition]
    target[key] = value
    return response


class FakeGitHub:
    """GitHub as seen through a fake `gh` executable: repositories, refs, pull requests, checks and comments.

    The executable reads the shared state file, so tests drive it in real subprocesses. It models missing
    branches, late pull requests, late and pending checks, merges, closures, forks and failing requests.
    """

    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = directory
        self.state_path = directory / "github.json"
        self.state: dict[str, Any] = {"fail": None, "repos": {}}
        gh = directory / "gh"
        gh.write_text(f"#!{sys.executable}\n{GH_SCRIPT}")
        gh.chmod(0o755)
        self.save()

    @property
    def env(self) -> dict[str, str]:
        return {"FAKE_GITHUB_STATE": str(self.state_path)}

    def save(self) -> None:
        self.state_path.write_text(json.dumps(self.state))

    def reload(self) -> None:
        """The fake `gh` also changes the world, so mutations start from the shared file."""
        self.state = json.loads(self.state_path.read_text())

    def repository(self, name: str, *, parent: str | None = None, default_branch: str = "main") -> None:
        self.reload()
        self.state["repos"][name] = {
            "parent": parent,
            "default_branch": default_branch,
            "refs": {},
            "pulls": [],
            "check_runs": {},
            "statuses": {},
            "comments": {},
        }
        self.save()

    def set_default_branch(self, repository: str, branch: str | None) -> None:
        """Rename the default branch; None makes GitHub answer with a null default branch."""
        self.reload()
        self.state["repos"][repository]["default_branch"] = branch
        self.save()

    def push(self, repository: str, branch: str, head: str) -> None:
        self.reload()
        self.state["repos"][repository]["refs"][branch] = head
        for pull in self._all_pulls():
            if pull["head_label"] == f"{repository.split('/')[0]}:{branch}" and pull["state"] == "open":
                pull["head"]["sha"] = head
        self.save()

    def open_pull_request(
        self, repository: str, number: int, head_label: str, *, head: str, updated_at: str = "2026-01-01T00:00:00Z"
    ) -> str:
        self.reload()
        url = f"https://github.com/{repository}/pull/{number}"
        self.state["repos"][repository]["pulls"].append(
            {
                "number": number,
                "html_url": url,
                "state": "open",
                "merged_at": None,
                "head_label": head_label,
                "head": {"sha": head},
                "updated_at": updated_at,
            }
        )
        self.save()
        return url

    def close_pull_request(self, number: int, *, merged: bool) -> None:
        self.reload()
        for pull in self._all_pulls():
            if pull["number"] == number:
                pull["state"] = "closed"
                pull["merged_at"] = "2026-01-01T12:00:00Z" if merged else None
        self.save()

    def set_pull_request_merge_marker(self, number: int, marker: Any) -> None:
        """Return a supplied merge marker without changing the saved pull request state."""
        self.reload()
        for pull in self._all_pulls():
            if pull["number"] == number:
                pull["merged_at"] = marker
        self.save()

    def check_run(self, repository: str, head: str, run_id: int, name: str, *, conclusion: str | None = None) -> None:
        self.reload()
        runs = self.state["repos"][repository]["check_runs"].setdefault(head, [])
        runs[:] = [run for run in runs if run["id"] != run_id]
        runs.append(
            {
                "id": run_id,
                "name": name,
                "status": "completed" if conclusion else "in_progress",
                "conclusion": conclusion,
                "details_url": f"https://ci.example/{run_id}",
            }
        )
        self.save()

    def status(self, repository: str, head: str, context: str, state: str) -> None:
        self.reload()
        statuses = self.state["repos"][repository]["statuses"].setdefault(head, [])
        statuses[:] = [status for status in statuses if status["context"] != context]
        statuses.append({"context": context, "state": state, "target_url": f"https://status.example/{context}"})
        self.save()

    def comment(
        self,
        repository: str,
        number: int,
        kind: str,
        author: str,
        created_at: str,
        body: str,
        *,
        path: str | None = None,
        line: int | None = None,
    ) -> str:
        self.reload()
        comments = self.state["repos"][repository]["comments"].setdefault(str(number), {}).setdefault(kind, [])
        url = f"https://github.com/{repository}/pull/{number}#{kind}-{len(comments) + 1}"
        raw: dict[str, Any] = {"user": {"login": author}, "html_url": url, "body": body}
        raw["submitted_at" if kind == "review" else "created_at"] = created_at
        if kind == "review_comment":
            raw.update({"path": path, "line": line, "original_line": line})
        comments.append(raw)
        self.save()
        return url

    def push_during(self, fragment: str, repository: str, branch: str, head: str, *, skip: int = 0) -> None:
        """Push `head` while GitHub answers a request whose path contains `fragment`, after `skip` such requests."""
        self.reload()
        self.state["during"] = {"fragment": fragment, "skip": skip, "push": [repository, branch, head]}
        self.save()

    def check_run_during(self, fragment: str, repository: str, head: str, run_id: int, name: str) -> None:
        """Register a pending check run while GitHub answers the next request whose path contains `fragment`."""
        self.reload()
        run = {
            "id": run_id,
            "name": name,
            "status": "in_progress",
            "conclusion": None,
            "details_url": f"https://ci.example/{run_id}",
        }
        self.state["during"] = {"fragment": fragment, "check_run": [repository, head, run]}
        self.save()

    def fail(self, message: str, *, endpoint: str | None = None) -> None:
        """Fail every request, or only requests for `endpoint`, such as `repos/owner/name`."""
        self.reload()
        self.state["fail"], self.state["fail_endpoint"] = message, endpoint
        self.save()

    def write_during(self, fragment: str, destination: Path, text: str) -> None:
        """Create a local edit while GitHub answers a matching request."""
        self.reload()
        self.state["during"] = {"fragment": fragment, "write": [str(destination), text]}
        self.save()

    def aggregate_response(self, repository: str, head: str, response: dict[str, Any]) -> None:
        """A hosted response condition, including malformed or partially inaccessible GraphQL data."""
        self.reload()
        self.state["repos"][repository].setdefault("aggregate_responses", {})[head] = response
        self.save()

    def aggregate(
        self,
        repository: str,
        head: str,
        *,
        runs: dict[str, int] | None = None,
        statuses: dict[str, int] | None = None,
        state: str = "SUCCESS",
        null_rollup: bool = False,
    ) -> None:
        """Aggregate scope may include historical attempts not present in latest-only details."""
        self.aggregate_response(
            repository,
            head,
            github_aggregate_response(head, runs=runs, statuses=statuses, state=state, null_rollup=null_rollup),
        )

    def deny_check_details(self, repository: str, head: str) -> None:
        """The PAT can read aggregates but cannot list individual check runs."""
        self.fail(
            "gh: Resource not accessible by personal access token (HTTP 403)",
            endpoint=f"repos/{repository}/commits/{head}/check-runs",
        )

    def invalid_aggregate(self, repository: str, head: str, condition: str) -> None:
        self.aggregate_response(repository, head, invalid_github_aggregate_response(head, condition))

    def invalid_check_details(
        self, repository: str, head: str, *, field: str = "status", value: Any = "test-unknown"
    ) -> None:
        self.reload()
        row = {"id": 1, "name": "tests", "status": "completed", "conclusion": "success", field: value}
        self.state["repos"][repository]["check_runs"][head] = [row]
        self.save()

    def routed_repositories(self) -> list[str | None]:
        path = Path(str(self.state_path) + ".routes")
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def calls(self) -> list[list[str]]:
        path = Path(str(self.state_path) + ".calls")
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def _all_pulls(self) -> list[dict[str, Any]]:
        return [pull for repository in self.state["repos"].values() for pull in repository["pulls"]]


class FakeCodex:
    """A `codex` executable that records `codex queue` calls and can fail like an unavailable daemon."""

    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = directory
        self.calls_path = directory / "codex-calls.jsonl"
        codex = directory / "codex"
        codex.write_text(f"#!{sys.executable}\n{CODEX_SCRIPT}")
        codex.chmod(0o755)

    @property
    def env(self) -> dict[str, str]:
        return {"FAKE_CODEX_CALLS": str(self.calls_path)}

    def make_unlaunchable(self) -> None:
        """The executable exists but cannot be started, like a file without execute permission."""
        (self.directory / "codex").chmod(0o644)

    def calls(self) -> list[list[str]]:
        return (
            [json.loads(line) for line in self.calls_path.read_text().splitlines()] if self.calls_path.exists() else []
        )


class FakeClock:
    """Simulated time: sleeping advances the clock, possibly oversleeping like a suspended machine, and runs the
    world events scheduled up to the new time."""

    def __init__(
        self, start: str = "2026-01-01T00:00:00+00:00", limit_hours: float = 7, oversleep_minutes: float = 0
    ) -> None:
        self.start = datetime.fromisoformat(start)
        self.oversleep = timedelta(minutes=oversleep_minutes)
        self.current = self.start
        self.limit = timedelta(hours=limit_hours)
        self.events: list[tuple[timedelta, Callable[[], None]]] = []

    def now(self) -> datetime:
        return self.current

    def sleep(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds) + self.oversleep
        if self.current - self.start > self.limit:
            raise AssertionError("the watch kept polling past the simulated limit")
        due = [event for event in self.events if event[0] <= self.current - self.start]
        self.events = [event for event in self.events if event not in due]
        for _, action in sorted(due, key=lambda event: event[0]):
            action()

    def at(self, minutes: float, action: Callable[[], None]) -> None:
        self.events.append((timedelta(minutes=minutes), action))

    def stamp(self, minutes: float = 0) -> str:
        return (self.start + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")

    def elapsed_minutes(self) -> float:
        return (self.current - self.start).total_seconds() / 60


class CatalogProvider:
    """Record clone identity and model concurrent proposals and external changes."""

    def __init__(self, configuration, parties=1):
        import threading

        self.configuration = configuration
        self.lock = threading.Lock()
        self.barrier = threading.Barrier(parties, timeout=10)
        self.active = 0
        self.peak = 0
        self.calls = []
        self.events = {}

    def review(self, invocation, schema, **kwargs):
        from agent_flow.adapters.structured_review import StructuredReviewResult

        root = invocation.cwd
        with self.lock:
            self.calls.append(root)
            self.active += 1
            self.peak = max(self.peak, self.active)
            first = len(self.calls) <= self.barrier.parties
        try:
            if first:
                self.barrier.wait()
            if event := self.events.get(root.name):
                event()
            return StructuredReviewResult(0, {"configuration": self.configuration, "decisions": []})
        finally:
            with self.lock:
                self.active -= 1
