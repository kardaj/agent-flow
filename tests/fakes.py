"""Stateful fakes for outside-world adapters used by workflow tests."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from agent_flow.adapters.agent_cli import AgentCliCommandNotFoundError, AgentCliInvocation, AgentCliResult
from agent_flow.adapters.capture import CaptureCommandNotFoundError, CaptureOutput, CaptureResult
from agent_flow.design_review import VARIANTS_VARIABLE
from agent_flow.gate_records import write_gate_record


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

    Launch `n` replays `events-n.jsonl` when present and the final completion otherwise.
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
                f"printf '%s\\n' \"$@\" > {shlex.quote(str(self.args))}\n"
                'while [ "$#" -gt 1 ]; do shift; done\n'
                f'if [ "$1" = "-" ]; then cat > {shlex.quote(str(self.prompt))}; '
                f'else printf "%s" "$1" > {shlex.quote(str(self.prompt))}; fi\n'
                f'events={shlex.quote(str(directory))}/events-"$launch".jsonl\n'
                f'if [ -f "$events" ]; then cat "$events"; else cat {shlex.quote(str(self.events))}; fi\n'
                "printf '%s\\n' 'provider diagnostic' >&2\n"
                f'exit "$(cat {shlex.quote(str(self.exit_status))})"\n'
            )
            executable.chmod(0o755)

    def complete(self, *reports: Any, provider: str = "codex", returncode: int = 0) -> None:
        """Serve `reports` to successive launches, repeating the last one."""

        for stale in self.directory.glob("events-*.jsonl"):
            stale.unlink()
        for launch, report in enumerate(reports, start=1):
            session = "test-review-session" if launch == 1 else f"test-review-session-{launch}"
            lines = "".join(json.dumps(event) + "\n" for event in self._events(report, provider, session))
            (self.directory / f"events-{launch}.jsonl").write_text(lines)
            self.events.write_text(lines)
        self.exit_status.write_text(str(returncode))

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
if args == ["rev-parse", "--show-toplevel"]: print(root)
elif args == ["rev-parse", "--absolute-git-dir"]: print(data["git_dir"])
elif args == ["symbolic-ref", "--quiet", "--short", "HEAD"]:
    if not data["branch"]: sys.exit(1)
    print(data["branch"])
elif args == ["remote"]: print("\\n".join(data["remotes"]))
elif args[:2] == ["remote", "get-url"]: print(data["remotes"][args[2]])
elif args == ["rev-parse", "--verify", "HEAD"]: print(data["head"])
elif args == ["ls-files", "--cached", "--others", "--exclude-standard", "-z"]:
    sys.stdout.write("".join(path + "\\0" for path in data.get("files", ["source.txt"])))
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
