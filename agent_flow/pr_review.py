"""Run the shared Kardaj PR reviewers on an isolated snapshot."""

import json
import os
import re
import shutil
import subprocess
import tarfile
import unicodedata
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from time import monotonic
from typing import Any
from uuid import uuid4

from agent_flow.adapters.kardaj_review import read_selected_findings
from agent_flow.adapters.personal_review import VIEWER_QUERY, publisher_login
from agent_flow.config import load_config, validate_source_containment
from agent_flow.models import ProjectConfig
from agent_flow.pr_review_finalization import prepare, save_decisions
from agent_flow.storage import local_lock, state_home
from agent_flow.templates import render_template

ACTION_REPO = "kardaj-hq/github-actions"
ACTION_REVISION = "2891fe52530c724c614d71150c33f6505455ef02"
PASSES = {
    "codex-review": ("Code review", "review-prompt.md", "testing"),
    "codex-architecture-review": ("Architecture review", "architecture-review-prompt.md", "architecture"),
    "codex-canonical-docs-review": ("Canonical docs review", "canonical-docs-review-prompt.md", None),
    "codex-test-design-review": ("Test design review", "test-design-review-prompt.md", None),
}


def review_temp_root() -> Path:
    root = Path("/private/tmp")
    return root if root.is_dir() else Path(gettempdir())


def default_preview(label: str) -> Path:
    return review_temp_root() / f"agent-flow-review-{label}-{uuid4().hex}"


PACKET_VERSION = 5


def finalized_findings(meta: dict) -> str:
    return "1" if meta["version"] >= 3 and meta.get("finalized_findings", True) else "0"


def saved_keys(meta: dict) -> list[str]:
    original = [key for key in PASSES if key != "codex-test-design-review"]
    if meta["version"] < 4:
        return original
    keys = meta.get("passes")
    if keys not in (original, list(PASSES)):
        raise ValueError("Invalid pass list in saved review")
    return list(keys)


def target(url: str) -> tuple[str, str]:
    match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/([1-9][0-9]*)/?", url, re.ASCII)
    if not match or any(part in {".", ".."} for part in match[1].split("/")):
        raise ValueError("Expected https://github.com/OWNER/REPO/pull/NUMBER")
    return match[1], match[2]


def run(command: list[str], cwd: Path, env: dict[str, str], *, capture: bool = False) -> str:
    result = subprocess.run(command, cwd=cwd, env=env, stdout=subprocess.PIPE if capture else None, check=False)
    if result.returncode:
        raise RuntimeError(f"{command[0]} {command[1]} failed (exit {result.returncode})")
    return result.stdout.decode() if capture else ""


def install_action(directory: Path, env: dict[str, str]) -> Path:
    archive = directory / "action.tar.gz"
    with archive.open("wb") as stream:
        result = subprocess.run(
            ["gh", "api", f"repos/{ACTION_REPO}/tarball/{ACTION_REVISION}"],
            env={**env, "GH_REPO": ACTION_REPO},
            stdout=stream,
            check=False,
        )
    if result.returncode:
        raise RuntimeError(f"Could not read the pinned review action from {ACTION_REPO}")
    with tarfile.open(archive) as source:
        root = source.getmembers()[0].name
        files = [
            item
            for item in source
            if item.isfile()
            and item.name.startswith(root + "/")
            and (
                item.name[len(root) + 1 :] in {"pyproject.toml", "uv.lock"}
                or item.name.startswith((root + "/.github/actions/", root + "/.github/prompts/"))
            )
        ]
        source.extractall(directory, members=files, filter="data")
    return directory / root


def review_documents(config: ProjectConfig, checkout: Path) -> list[str]:
    if not config.paths.config.is_file() or config.flavor not in {"python-lib", "python-backend"} or config.components:
        raise ValueError("PR review requires a configured python-lib or python-backend repository")
    docs = list(dict.fromkeys(path for paths in config.canonical_docs.values() for path in paths))
    if config.test_review and config.test_review.checklist_path not in docs:
        docs.append(config.test_review.checklist_path)
    for path in docs:
        validate_source_containment(checkout, path, "canonical_docs")
    return docs


def bridge_command(action: Path, env: dict[str, str]) -> list[str]:
    bridge = Path(__file__).with_name("adapters") / "kardaj_review.py"
    # Use the action's locked cryptography dependency in its own temporary environment.
    env.pop("VIRTUAL_ENV", None)
    env.pop("UV_PROJECT_ENVIRONMENT", None)
    return [
        "uv",
        "run",
        "--active",
        "--project",
        str(action),
        "--frozen",
        "--no-dev",
        "python",
        "-I",
        str(bridge),
    ]


def _selected_review_documents(config: ProjectConfig, entries: list[dict[str, Any]]) -> list[str]:
    """Supply readable context to the documentation pass without changing canonical groups."""
    documents = []
    for entry in entries:
        if entry["status"] != "mapped" and not (entry["status"] == "unmapped" and entry.get("jobs")):
            continue
        path = entry["path"]
        source = validate_source_containment(config.paths.root, path, "documentation")
        if source.is_file():
            documents.append(path)
    return list(dict.fromkeys(documents))


def review_jobs(
    config: ProjectConfig, docs: list[str], action: Path, work: Path, runtime: dict[str, str], mode: str
) -> dict[str, dict[str, str]]:
    jobs = {}
    for key, (title, filename, standard) in PASSES.items():
        path = action / ".github" / "prompts" / filename
        documents = docs
        if key == "codex-test-design-review":
            documents = list(config.canonical_docs.get("testing", ()))
            if config.test_review:
                documents.append(config.test_review.checklist_path)
            documents = list(dict.fromkeys(documents))
            if not documents:
                continue
            path.write_text(render_template("partials/pr-test-design.md.j2", {"config": config}))
        context = render_template(
            "partials/pr-review-context.md.j2",
            {
                "config": config,
                "local_diff": mode == "local-review",
                "standard": standard,
                "guidance": render_template(f"standards/{config.flavor}-{standard}.md.j2", {}) if standard else "",
            },
        )
        prompt = path.read_text()
        if config.documentation and key != "codex-canonical-docs-review":
            from agent_flow.documentation import authorities, inspection_guidance

            inputs = [row for row in authorities(config) if row["path"] in documents]
            context += (
                "\n"
                + render_template("partials/authority.md.j2", {})
                + "\n"
                + json.dumps(inputs)
                + inspection_guidance(inputs)
            )
        if key == "codex-canonical-docs-review":
            from agent_flow.documentation import affected, inspection_guidance

            evidence = affected(config, runtime.get("BASE_SHA"))
            if config.documentation:
                documents = _selected_review_documents(config, evidence.get("entries", []))
                context += (
                    "\nThe supplied document list includes context. Use the map's roles and labels to distinguish "
                    "standing rules from plans and examples. Check selected examples against the head revision.\n"
                )
            if evidence:
                context += (
                    "\n"
                    + render_template("partials/documentation.md.j2", {})
                    + "\nOnly report issues material to this diff.\n"
                    + json.dumps(evidence)
                    + inspection_guidance(evidence["entries"])
                )
        if not documents:
            prompt = prompt.replace("{{CANONICAL_DOCS}}", "(No canonical documents configured.)")
        path.write_text(prompt + "\n" + context)
        jobs[key] = {
            **runtime,
            "REVIEW_KEY": key,
            "REVIEW_TITLE": title,
            "OUTPUT_ROOT": str(work / key),
            "CANONICAL_DOCS": "\n".join(documents) if key != "codex-review" else "",
            "CODEX_MODEL": "gpt-6.2-sol"
            if key in {"codex-architecture-review", "codex-test-design-review"}
            else "gpt-6.1-terra",
        }
    return jobs


def pull_request_range(repository: str, number: str, work: Path, env: dict[str, str]) -> tuple[str, str, str]:
    pr = json.loads(run(["gh", "api", f"repos/{repository}/pulls/{number}"], work, env, capture=True))
    if pr["state"] != "open":
        raise ValueError("The pull request must be open")
    canonical = pr["base"]["repo"]["full_name"]
    if canonical.casefold() != repository.casefold():
        raise ValueError("The PR repository differs from the requested URL")
    repository = canonical
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    if not all(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, head)):
        raise ValueError("Invalid pull request revisions")
    return repository, base, head


def review_pull_request(url: str, *, dry_run: bool = False, output: Path | None = None) -> None:
    repository, number = target(url)
    env = dict(os.environ)
    env.pop("CODEX_REVIEW_SIGNING_PRIVATE_KEY", None)
    if dry_run:
        output = output or default_preview(f"{repository.replace('/', '-')}-{number}")
        if output.exists():
            raise ValueError(f"Preview directory already exists: {output}")
    env["GH_REPO"] = repository
    lock = state_home() / "pr-review" / repository.lower() / f"{number}.lock"
    with local_lock(lock), TemporaryDirectory(prefix="agent-flow-pr-review-", dir=review_temp_root()) as name:
        work = Path(name).resolve()
        repository, base, head = pull_request_range(repository, number, work, env)
        env["GH_REPO"] = repository
        response = run(["gh", "api", "graphql", "-f", f"query={VIEWER_QUERY}"], work, env, capture=True)
        env["PERSONAL_REVIEW_LOGIN"] = publisher_login(json.loads(response)["data"])
        action = install_action(work, env)
        checkout = work / "source"
        checkout.mkdir()
        # All Git writes are confined to this disposable repository.
        git = ["git", "-c", "core.hooksPath=/dev/null"]
        for args in (
            ["init", "-q", "--template="],
            ["remote", "add", "origin", f"git@github.com:{repository}.git"],
            ["fetch", "--quiet", "--no-tags", "origin", base, head],
            ["checkout", "--quiet", "--detach", head],
        ):
            run([*git, *args], checkout, {**env, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        validate_source_containment(checkout, "agent-flow.config", "agent-flow.config")
        config = load_config(checkout)
        docs = review_documents(config, checkout)
        command = bridge_command(action, env)
        runtime = {
            **env,
            "GITHUB_REPOSITORY": repository,
            "PR_NUMBER": number,
            "BASE_SHA": base,
            "HEAD_SHA": head,
            "REPOSITORY_ROOT": str(checkout),
            "RUNNER_TEMP": str(work),
            "REASONING_EFFORT": "high",
        }
        if not dry_run:
            run([*command, "preflight"], action, runtime)
        mode = "review"
        jobs = review_jobs(config, docs, action, work, runtime, mode)
        keys = list(jobs)
        run_passes(work, action, command, runtime, jobs, mode)
        if dry_run:
            assert output is not None
            save_preview(work, output, command, action, runtime, keys)
            return
        for job in jobs.values():
            job.update(FINALIZED_FINDINGS="1", OUTPUT_ROOT=str(Path(job["OUTPUT_ROOT"]) / "bundle"))
        publish_passes(jobs, action, command)


def publish_passes(jobs: dict[str, dict[str, str]], action: Path, command: list[str]) -> None:
    """Keep publishers that can suppress each other's findings in preview order."""
    paths_by_pass = {}
    for key, job in jobs.items():
        bundle = Path(job["OUTPUT_ROOT"])
        findings = json.loads((bundle / "review.json").read_text())["findings"]
        selected = read_selected_findings(bundle, findings, finalized=job["FINALIZED_FINDINGS"] == "1")
        # The pinned action's concern digest scopes duplicates to the NFKC, case-folded path.
        paths_by_pass[key] = {unicodedata.normalize("NFKC", finding["path"]).casefold() for finding in selected}

    def publish(job: dict[str, str], predecessors: list[Future[None]]) -> None:
        for predecessor in predecessors:
            predecessor.result()
        title = job["REVIEW_TITLE"]
        start = monotonic()
        print(f"Publishing {title}...", flush=True)
        run([*command, "publish"], action, job)
        print(f"Published {title} in {monotonic() - start:.1f}s", flush=True)

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        pending: dict[str, Future[None]] = {}
        for key, job in jobs.items():
            predecessors = [task for previous, task in pending.items() if paths_by_pass[key] & paths_by_pass[previous]]
            pending[key] = pool.submit(publish, job, predecessors)
        for task in pending.values():
            task.result()


def run_passes(
    work: Path, action: Path, command: list[str], runtime: dict[str, str], jobs: dict[str, dict[str, str]], mode: str
) -> None:
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        results = [pool.submit(run, [*command, mode], action, job) for job in jobs.values()]
        for result in results:
            result.result()
    keys = list(jobs)
    candidates = prepare(work, keys)
    decisions: dict = {"groups": []}
    if candidates:
        root = work / "finalizer"
        run(
            [*command, "finalize"],
            action,
            {
                **runtime,
                "OUTPUT_ROOT": str(root),
                "REVIEW_KEY": "finalizer",
                "CODEX_MODEL": "gpt-6.2-sol",
                "REASONING_EFFORT": "medium",
            },
        )
        decisions = json.loads((root / "bundle/review.json").read_text())
    save_decisions(work, keys, candidates, decisions)


def save_preview(
    work: Path, output: Path, command: list[str], action: Path, runtime: dict[str, str], keys: list[str]
) -> None:
    repository, number = runtime["GITHUB_REPOSITORY"], runtime["PR_NUMBER"]
    base, head = runtime["BASE_SHA"], runtime["HEAD_SHA"]
    packet = work / "packet"
    packet.mkdir(mode=0o700)
    for key in keys:
        shutil.copytree(work / key / "bundle", packet / key)
    metadata = {
        "version": PACKET_VERSION,
        "passes": keys,
        "publisher": runtime["PERSONAL_REVIEW_LOGIN"],
        "action": ACTION_REVISION,
        "url": f"https://github.com/{repository}/pull/{number}",
        "base": base,
        "head": head,
    }
    (packet / "review.json").write_text(json.dumps(metadata, indent=2))
    render_preview(packet, command, action, runtime)
    write_preview(packet, output)


def write_preview(packet: Path, output: Path) -> None:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        shutil.copytree(packet, output, dirs_exist_ok=True)
    except BaseException:
        shutil.rmtree(output)
        raise
    print(f"Preview saved to {output.resolve() / 'preview.md'}")


def preview_markdown(meta: dict, plan: dict) -> str:
    lines = ["# Pull request review", "", meta["url"], "", f"Base `{meta['base']}` · Head `{meta['head']}`"]
    for key in saved_keys(meta):
        title = PASSES[key][0]
        lines.extend(["", f"## {title}"])
        if not plan[key]:
            lines.extend(["", "No GitHub changes."])
        for change in plan[key]:
            if change["kind"] == "comment":
                lines.extend(
                    [
                        "",
                        f"### Comment on `{change['path']}` · {change['side']} line {change['line']}",
                        "",
                        change["body"],
                    ]
                )
            elif change["kind"] == "manual":
                lines.extend(
                    [
                        "",
                        f"### Manual resolution needed for [thread]({meta['url']}#discussion_r{change['root']})",
                        "",
                        change["reply"] or "Leave the thread open without posting another reply.",
                    ]
                )
            elif change["kind"] == "resolve":
                lines.extend(
                    [
                        "",
                        f"### Attempt to resolve [thread]({meta['url']}#discussion_r{change['root']})",
                        "",
                        change["reply"] or "Resolve the thread with its existing explanatory reply.",
                    ]
                )
    return "\n".join(lines) + "\n"


def render_preview(packet: Path, command: list[str], action: Path, env: dict[str, str]) -> None:
    path = packet / "plan.json"
    meta = json.loads((packet / "review.json").read_text())
    run(
        [*command, "preview"],
        action,
        {
            **env,
            "PACKET": str(packet),
            "PLAN_PATH": str(path),
            "PASS_KEYS": json.dumps(saved_keys(meta)),
            "FINALIZED_FINDINGS": finalized_findings(meta),
        },
    )
    (packet / "preview.md").write_text(preview_markdown(meta, json.loads(path.read_text())))


def publish_saved(directory: Path, *, refresh_to: Path | None = None) -> None:
    if refresh_to is not None and refresh_to.resolve().is_relative_to(directory.resolve()):
        raise ValueError("Choose a new preview directory outside the saved review.")
    meta = json.loads((directory / "review.json").read_text())
    if meta["version"] not in (2, 3, 4, PACKET_VERSION) or meta["action"] != ACTION_REVISION:
        raise ValueError("Incompatible saved review. Generate a fresh preview.")
    repository, number = target(meta["url"])
    env = dict(os.environ)
    env.pop("CODEX_REVIEW_SIGNING_PRIVATE_KEY", None)
    env["PERSONAL_REVIEW_LOGIN"] = meta["publisher"]
    env.update(
        GH_REPO=repository, GITHUB_REPOSITORY=repository, PR_NUMBER=number, BASE_SHA=meta["base"], HEAD_SHA=meta["head"]
    )
    lock = state_home() / "pr-review" / repository.lower() / f"{number}.lock"
    with local_lock(lock), TemporaryDirectory(prefix="agent-flow-publish-", dir=review_temp_root()) as name:
        work = Path(name).resolve()
        action = install_action(work, env)
        command = bridge_command(action, env)
        packet = work / "packet"
        packet.mkdir()
        for identity in saved_keys(meta):
            shutil.copytree(directory / identity, packet / identity)
        if refresh_to is not None:
            meta = {
                **meta,
                "passes": saved_keys(meta),
                "finalized_findings": finalized_findings(meta) == "1",
                "version": PACKET_VERSION,
            }
        (packet / "review.json").write_text(json.dumps(meta))
        render_preview(packet, command, action, env)
        if refresh_to is not None:
            write_preview(packet, refresh_to)
            return
        for filename in ("plan.json", "preview.md"):
            if (packet / filename).read_bytes() != (directory / filename).read_bytes():
                raise ValueError(
                    "The preview or its GitHub context changed. Run agent-flow diff-review refresh DIRECTORY --output NEW_DIRECTORY to review the saved bundles again."
                )
        plan = json.loads((packet / "plan.json").read_text())
        run([*command, "preflight"], action, env)
        jobs = {}
        for identity in saved_keys(meta):
            title = PASSES[identity][0]
            approved = packet / f"{identity}.json"
            approved.write_text(json.dumps(plan[identity]))
            jobs[identity] = {
                **env,
                "FINALIZED_FINDINGS": finalized_findings(meta),
                "OUTPUT_ROOT": str(packet / identity),
                "REVIEW_KEY": identity,
                "REVIEW_TITLE": title,
                "APPROVED_PLAN": str(approved),
            }
        publish_passes(jobs, action, command)
