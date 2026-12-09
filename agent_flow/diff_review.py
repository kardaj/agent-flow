"""Prepare and review an immutable local Git diff in a disposable repository."""

import json
import os
import subprocess
import tomllib
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.config import config_from_data, validate_source_containment
from agent_flow.models import ProjectConfig
from agent_flow.pr_review import (
    PASSES,
    bridge_command,
    install_action,
    review_documents,
    review_jobs,
    review_temp_root,
    run_passes,
)
from agent_flow.storage import OPTIONS, match_project, registered_config, work_home


def isolated_environment() -> dict[str, str]:
    return {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def git(root: Path, *args: str, data: bytes | None = None, env: dict[str, str] | None = None) -> bytes:
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        cwd=root,
        env={**(isolated_environment() if env is None else env), "GIT_OPTIONAL_LOCKS": "0"},
        input=data,
        capture_output=True,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return result.stdout


def source_git(root: Path, *args: str) -> bytes:
    return git(root, *args, env=dict(os.environ))


def revision(root: Path, ref: str) -> str:
    return source_git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def snapshot(root: Path, checkout: Path, target: str | None, base: str | None) -> tuple[str, str]:
    if base is None:
        try:
            base = source_git(root, "symbolic-ref", "refs/remotes/origin/HEAD").decode().strip()
        except ValueError as exc:
            raise ValueError("Cannot determine the default branch. Supply --base REF.") from exc
    head = revision(root, target or "HEAD")
    ancestor = source_git(root, "merge-base", revision(root, base), head).decode().strip()
    checkout.mkdir()
    object_format = source_git(root, "rev-parse", "--show-object-format").decode().strip()
    git(checkout, "init", "-q", "--template=", f"--object-format={object_format}")
    objects = source_git(root, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    (checkout / ".git/objects/info/alternates").write_bytes(objects)
    env = {
        **os.environ,
        "GIT_INDEX_FILE": str(checkout / ".git/index"),
        "GIT_OBJECT_DIRECTORY": str(checkout / ".git/objects"),
    }
    if target is None:
        if source_git(root, "ls-files", "-u"):
            raise ValueError("Resolve index conflicts before reviewing the working tree.")
        if any(entry.startswith(b"S ") for entry in source_git(root, "ls-files", "-t", "-z").split(b"\0")):
            raise ValueError("Working-tree review requires a full checkout. Select a committed branch instead.")
        # Seed the disposable index from the real index (including staged additions and deletions).
        git(checkout, "update-index", "-z", "--index-info", data=source_git(root, "ls-files", "--stage", "-z"))
        # Apply the source checkout's attributes, clean filters and ignore rules.
        # Direct all index and object writes to the disposable repository.
        git(root, "-c", "core.splitIndex=false", "-c", "core.fsmonitor=false", "add", "-A", "--", ".", env=env)
        tree = git(checkout, "write-tree").decode().strip()
        if tree != source_git(root, "rev-parse", head + "^{tree}").decode().strip():
            head = (
                git(
                    checkout,
                    "-c",
                    "user.name=Local review",
                    "-c",
                    "user.email=review@localhost",
                    "commit-tree",
                    tree,
                    "-p",
                    head,
                    "-m",
                    "Working-tree review snapshot",
                )
                .decode()
                .strip()
            )
    git(checkout, "read-tree", "--reset", head)
    # Materialize the selected tree using the source's checkout filters and local
    # object stores (including LFS), with writes confined to the review checkout.
    git_dir = source_git(root, "rev-parse", "--absolute-git-dir").decode().strip()
    git(
        checkout,
        f"--git-dir={git_dir}",
        f"--work-tree={checkout}",
        "-c",
        "core.splitIndex=false",
        "-c",
        "core.fsmonitor=false",
        "checkout-index",
        "--all",
        "--force",
        "--index",
        env=env,
    )
    materialize_submodules(root, checkout, working_tree=target is None)
    git(checkout, "update-ref", "--no-deref", "HEAD", head)
    return ancestor, head


def materialize_submodules(root: Path, checkout: Path, *, working_tree: bool) -> None:
    for entry in git(checkout, "ls-files", "--stage", "-z").split(b"\0"):
        if not entry.startswith(b"160000 "):
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        path = os.fsdecode(raw_path)
        module = root / path
        sha = metadata.split()[1].decode()
        try:
            if not (module / ".git").exists() or module.resolve() != root.resolve() / path:
                raise ValueError("local checkout unavailable")
            if (
                Path(os.fsdecode(source_git(module, "rev-parse", "--show-toplevel")).rstrip("\n")).resolve()
                != module.resolve()
            ):
                raise ValueError("local submodule checkout could not be selected")
            if working_tree and source_git(
                module, "status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none"
            ):
                raise ValueError(
                    f"submodule {path} has uncommitted changes; commit them or select a committed review target"
                )
            destination = checkout / path
            destination.rmdir()  # checkout-index creates an empty gitlink directory.
            snapshot(module, destination, sha, sha)
        except (ValueError, OSError) as exc:
            raise ValueError(f"Cannot materialize submodule {path} at {sha}: {exc}") from exc


def snapshot_config(root: Path, checkout: Path) -> ProjectConfig:
    options = OPTIONS.get()
    embedded = validate_source_containment(checkout, "agent-flow.config", "agent-flow.config")
    path = options.config.expanduser() if options.config else None
    if path is None and (options.mode == "embedded" or (embedded.exists() and options.mode != "stealth")):
        path = embedded if embedded.exists() else None
    elif path is None:
        info = SubprocessGitAdapter(root).checkout_info()
        match = match_project(work_home(), info.remotes) if info else None
        if match:
            path = registered_config(match[0])
        elif options.mode == "stealth":
            raise ValueError("repository is not registered; run agent-flow init --mode stealth")
    if path is None:
        return config_from_data(checkout, {})
    config = config_from_data(checkout, tomllib.loads(path.read_text(encoding="utf-8")))
    return replace(config, paths=replace(config.paths, config=path.resolve()))


def review_local(target: str | None, base: str | None, output: Path) -> None:
    if output.exists():
        raise ValueError(f"Preview directory already exists: {output}")
    root = Path(os.fsdecode(source_git(Path.cwd(), "rev-parse", "--show-toplevel")).rstrip("\n"))
    with TemporaryDirectory(prefix="agent-flow-diff-review-", dir=review_temp_root()) as directory:
        work = Path(directory).resolve()
        checkout = work / "source"
        ancestor, head = snapshot(root, checkout, target, base)
        if git(checkout, "rev-parse", ancestor + "^{tree}") == git(checkout, "rev-parse", head + "^{tree}"):
            raise ValueError("No changes to review against the selected base.")
        config = snapshot_config(root, checkout)
        docs = review_documents(config, checkout)
        env = isolated_environment()
        env.pop("CODEX_REVIEW_SIGNING_PRIVATE_KEY", None)
        action = install_action(work, env)
        command = bridge_command(action, env)
        runtime = {
            **env,
            "GITHUB_REPOSITORY": root.name,
            "BASE_SHA": ancestor,
            "HEAD_SHA": head,
            "REPOSITORY_ROOT": str(checkout),
            "RUNNER_TEMP": str(work),
            "REASONING_EFFORT": "high",
        }
        mode = "local-review"
        jobs = review_jobs(config, docs, action, work, runtime, mode)
        run_passes(work, action, command, runtime, jobs, mode)
        lines = [
            "# Local diff review",
            "",
            f"Target: {target or 'working tree'} · Base `{ancestor}` · Snapshot `{head}`",
        ]
        for key in jobs:
            bundle = work / key / "bundle"
            selected = json.loads((bundle / "selected-findings.json").read_text())
            findings = json.loads((bundle / "review.json").read_text())["findings"]
            lines.extend(["", f"## {PASSES[key][0]}"])
            if not selected:
                lines.extend(["", "No findings."])
            for index, body in selected.items():
                item = findings[int(index)]
                lines.extend(
                    [
                        "",
                        f"### [{item['priority']}] {item['title']}",
                        "",
                        f"`{item['path']}` · {item['side']} line {item['line']}",
                        "",
                        body or item["body"],
                    ]
                )
        output.mkdir(mode=0o700, parents=True)
        (output / "preview.md").write_text("\n".join(lines) + "\n")
        print(f"Preview saved to {output.resolve() / 'preview.md'}")
