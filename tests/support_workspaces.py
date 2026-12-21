"""Shared workspaces setup for disposable test projects."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fakes import (
    StructuredReviewProvider,
    complete_workbook_entry,
    install_operator_codex,
)
from prompt_checks import objects


def enable_transport(root: Path, names: tuple[str, ...], monkeypatch) -> None:
    for name in names:
        git(root, "config", "--global", "--unset-all", f"url.{root / (name + '.git')}.insteadOf")
    local_transport(root, monkeypatch)


def commit_file(root, name, contents):
    (root / name).write_text(contents)
    git(root, "add", name)
    git(root, "commit", "-m", f"Update {name}")
    return git(root, "rev-parse", "HEAD")


def review_implementation(feature, *, ad_hoc=False, provider=None):
    current = Path(json.loads(flow(feature, "agent", "paths").stdout)["current"])
    current.mkdir(parents=True, exist_ok=True)
    contract = current / ("objective.md" if ad_hoc else "CHANGE.md")
    if (feature / ".git").is_dir():
        (feature / ".git/info/exclude").write_text("changes/current/\n")
    contract.write_text("Publish reviewed work")
    if provider:
        with pytest.MonkeyPatch.context() as environment:
            environment.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
            flow(feature, "agent", "review", "implementation", "--target", str(contract))
    flow(
        feature,
        "agent",
        "gate",
        "mark-clean",
        "--gate",
        "implementation-review",
        "--target",
        str(contract),
        "--review-agent-id",
        "test-review-session" if provider else "test-reviewer",
    )
    return contract


def register_member(root: Path, name: str) -> Path:
    member = root / name
    git(member, "remote", "set-url", "origin", f"https://github.com/example/{name}.git")
    flow(member, "--mode", "stealth", "init", "--no-agent")
    return Path(json.loads(flow(member, "agent", "--mode", "stealth", "paths").stdout)["config"])


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def flow(root: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["agent-flow", *args], cwd=root, capture_output=True, text=True)
    assert (result.returncode == 0) == ok, (result.args, result.stdout, result.stderr)
    return result


@pytest.fixture
def operator(tmp_path: Path, tmp_path_factory, monkeypatch: pytest.MonkeyPatch, isolated_git_config) -> Path:
    catalog = tmp_path / "repos.toml"
    monkeypatch.setenv("AGENT_FLOW_REPOS_CONFIG", str(catalog))
    monkeypatch.setenv("TEST_OPERATOR_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("TEST_GIT_SEEDS", str(tmp_path_factory.getbasetemp() / "git-seeds"))
    for kind in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{kind}_NAME", "Test Operator")
        monkeypatch.setenv(f"GIT_{kind}_EMAIL", "test-operator@example.invalid")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    install_operator_codex(bin_dir)
    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\n" + Path(__file__).with_name("publication_gh.py").read_text())
    gh.chmod(0o755)
    return catalog


def local_transport(directory: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ssh = directory / "test-ssh"
    ssh.write_text("""#!/bin/sh
case "$*" in *git-upload-pack*) service=git-upload-pack ;; *git-receive-pack*) service=git-receive-pack ;; *) exit 1 ;; esac
case "$*" in
    *example/library.git*) repo=library ;; *example/api.git*) repo=api ;; *example/other.git*) repo=other ;;
    *) exit 1 ;;
esac
echo "$service $repo" >> "$TEST_OPERATOR_DIRECTORY/transport-events"
if [ "$service" = git-upload-pack ] && [ -f "$TEST_OPERATOR_DIRECTORY/deny-read-$repo" ]; then
    echo "test repository access denied" >&2
    exit 1
fi
exec "$service" "$TEST_OPERATOR_DIRECTORY/$repo.git"
""")
    ssh.chmod(0o755)
    monkeypatch.setenv("GIT_SSH_COMMAND", str(ssh))
    monkeypatch.setenv("GIT_SSH_VARIANT", "ssh")


def create_origin(base: Path, name: str, trunk: str = "main") -> Path:
    """Cache only the initial bare repository per worker. No live checkout shares its files."""
    seeds = Path(os.environ["TEST_GIT_SEEDS"])
    template = seeds / f"{trunk}.git"
    if not template.exists():
        initial = seeds / trunk
        initial.mkdir(parents=True)
        git(initial, "init", "--initial-branch", trunk)
        (initial / "tracked").write_text("initial\n")
        git(initial, "add", "tracked")
        git(initial, "commit", "-m", "Seed repository")
        git(initial, "init", "--bare", "--initial-branch", trunk, str(template))
        git(initial, "push", str(template), trunk)
    remote = shutil.copytree(template, base / f"{name}.git")
    git(base, "clone", "--no-hardlinks", str(remote), str(base / f"seed-{name}"))
    git(base, "config", "--global", f"url.{remote}.insteadOf", f"ssh://git@github.com/example/{name}.git")
    return remote


@pytest.fixture
def repo(operator: Path) -> Path:
    origin = create_origin(operator.parent, "library")
    root = origin.parent / "library"
    git(origin.parent, "clone", "ssh://git@github.com/example/library.git", str(root))
    return root


def write_catalog(path: Path, repos: str = '[repos."example/library"]\n') -> None:
    path.write_text('schema_version = 1\n[orgs.example]\ntrunk = "main"\nprotected = ["release/*"]\n' + repos)


@pytest.fixture
def workspace_root(operator: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = operator.parent / "clones"
    monkeypatch.setenv("AGENT_FLOW_WORKSPACE_ROOT", str(root))
    for member, trunk in (("library", "main"), ("api", "develop"), ("infra", "main")):
        create_origin(operator.parent, member, trunk)
    write_catalog(
        operator,
        '[repos."example/library"]\n[repos."example/api"]\ntrunk = "develop"\n'
        'depends_on = ["example/library"]\n[repos."example/infra"]\ndeploys = ["example/api"]\n',
    )
    return root


def create_workspace(root: Path, name: str = "feature-work", *, agent: bool = False) -> dict:
    args = ("agent",) if agent else ()
    result = flow(
        root.parent,
        *args,
        "workspace",
        "create",
        name,
        "--repo",
        "example/library",
        "--repo",
        "example/api",
        "--reference",
        "example/infra",
    )
    return json.loads(result.stdout)


def nested_dependency(parent: Path):
    git(parent, "config", "--global", "protocol.file.allow", "always")
    leaf = create_origin(parent, "leaf")
    tools = create_origin(parent, "tools")
    pinned = git(leaf, "rev-parse", "HEAD")
    for member, dependency in (("tools", leaf), ("library", tools), ("infra", tools)):
        seed = parent / f"seed-{member}"
        git(seed, "submodule", "add", str(dependency), "dep")
        git(seed, "commit", "-m", "Add dependency")
        git(seed, "push")
    seed = parent / "seed-leaf"
    (seed / "tracked").write_text("newer")
    git(seed, "commit", "-am", "Advance dependency")
    git(seed, "push")
    return pinned


def remote_branches(remote: Path) -> dict[str, str]:
    """Every branch the origin accepted, mapped to its commit."""
    refs = git(remote, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")
    return dict(line.split(" ", 1) for line in refs.splitlines())


def draft_workspace_brief(root: Path) -> Path:
    flow(root / "library", "agent", "clarify", "Test workspace contract")
    paths = json.loads(flow(root, "agent", "paths").stdout)
    [brief] = Path(paths["briefs"]).glob("*.md")
    return brief


def public_api_workspace_brief(root: Path) -> Path:
    brief = draft_workspace_brief(root)
    frontmatter, body = brief.read_text().split("contact_surfaces:", 1)
    brief.write_text(frontmatter + "contact_surfaces:\n  - public_api\n---\n" + body.split("\n---\n", 1)[1])
    return brief


def add_member_contracts(brief: Path, order: str = "1. library: release first\n2. api: then deploy") -> None:
    brief.write_text(
        brief.read_text().replace(
            "## Landing Order",
            "### library\n\nLibrary change.\n\n### api\n\nAPI change.\n\n## Landing Order\n\n" + order,
        )
    )


def spec_evidence(finding: str, *pointers: str) -> dict:
    return {"pointers": list(pointers), "finding": finding, "not_applicable_reason": ""}


def inspection(*obligations: str, specs: tuple[str, ...] = ()) -> dict:
    return {
        "coverage": [
            {
                "obligation": key,
                "status": "verified",
                "citations": [{"path": "library/tracked", "line": 1}],
                "evidence": f"{key} checked against tracked and target",
            }
            for key in (*obligations, *specs)
        ],
        "openapi": [
            {
                "obligation": key,
                "method": "fallback",
                "operations": spec_evidence(
                    "GET /filters and GET /favorites, query domain", "#/paths/~1filters/get", "#/paths/~1favorites/get"
                ),
                "security": spec_evidence("Inherited bearer token via session on both operations", "#/security"),
                "components": spec_evidence("Filter.visibility, response 200", "#/components/schemas/Filter"),
                "limitations": "",
                "references": spec_evidence(
                    "#/components/schemas/Filter -> FilterVisibility.parent -> Filter (cycle)",
                    "#/components/schemas/FilterVisibility/properties/parent",
                ),
                "unresolved_required_references": [],
                "fallback_reason": "CLI unavailable, traced local schema references manually",
            }
            for key in specs
        ],
    }


WORKSPACE_READY = {
    "inspection": "complete",
    "readiness": "ready",
    "report": "Source checked",
    **inspection("implementation", "tests", "contracts"),
}

COORDINATED = dict(
    WORKSPACE_READY, **inspection("integration", "acceptance", "workbook and artifacts", "reference:infra")
)


def workspace_provider(
    provider: StructuredReviewProvider,
    *docs: str,
    report: str = "Source checked",
    readiness: str = "ready",
    completion: dict | None = None,
) -> None:
    provider.complete(dict(COORDINATED, report=report, readiness=readiness, **(completion or {})))
    for member in ("library", "api"):
        provider.complete_lens(f"member-{member}", dict(WORKSPACE_READY, report=report, readiness=readiness))
        if completion:
            provider.complete_lens(f"member-{member}-Architecture", WORKSPACE_READY)
            pages = [p for p in docs if p == f"documentation:{member}" or p.startswith(member + "/")]
            result = dict(WORKSPACE_READY)
            if pages:
                result.update(inspection("implementation", "tests", "contracts", *pages), findings=[])
            provider.complete_lens(f"member-{member}-Verification", result)
    provider.complete_documentation(evidence=inspection(*docs))


def mark_ready(root: Path, gate: str, target: Path, *, managed: bool = False) -> Path:
    from fakes import review_brief

    reviewer = review_brief(root, target) if gate == "brief-review" else "test-review"
    if gate == "implementation-review":
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as environment:
            provider = StructuredReviewProvider(Path(directory) / "provider")
            environment.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
            workspace_provider(provider, completion={"workbook": "incomplete", "delivery": []} if managed else None)
            flow(root, "agent", "review", "implementation", "--target", str(target))
            reviewer = "test-review-session"
    result = flow(
        root, "agent", "gate", "mark-clean", "--gate", gate, "--target", str(target), "--review-agent-id", reviewer
    )
    return Path(json.loads(result.stdout)["record"])


def implementation_gate(root: Path, target: Path) -> dict:
    return json.loads(
        flow(root, "agent", "gate", "status", "--gate", "implementation-review", "--target", str(target)).stdout
    )


def documentation_evidence(provider: StructuredReviewProvider) -> dict:
    prompt = (provider.directory / "documentation-prompt").read_text()
    return next(row["map"] for row in objects(prompt) if "target" in row and "map" in row)


@pytest.fixture
def ready_workspace_provider(workspace_root: Path, monkeypatch: pytest.MonkeyPatch) -> StructuredReviewProvider:
    provider = StructuredReviewProvider(workspace_root.parent / "test-workspace-provider")
    monkeypatch.setenv("PATH", str(provider.directory) + os.pathsep + os.environ["PATH"])
    return provider


@pytest.fixture
def guide_provider(ready_workspace_provider: StructuredReviewProvider) -> StructuredReviewProvider:
    provider = ready_workspace_provider
    members = ("library", "api", "infra")
    provider.complete(dict(WORKSPACE_READY, **inspection("integration", "acceptance", "workbook and artifacts")))
    docs = []
    for member in members:
        page = f"{member}/guide.md (repository)"
        docs.extend([f"documentation:{member}", page])
        provider.complete_lens(
            f"member-{member}", dict(WORKSPACE_READY, **inspection("implementation", "tests", "contracts", page))
        )
    provider.complete_documentation(evidence=inspection(*docs))
    return provider


def workspace_with_guides(workspace_root: Path, *, stealth_api: bool) -> Path:
    members = ("library", "api", "infra")
    args = [arg for name in members for arg in ("--repo", f"example/{name}")]
    root = Path(json.loads(flow(workspace_root.parent, "workspace", "create", "guides", *args).stdout)["path"])
    for name in members:
        member = root / name
        if name == "api" and stealth_api:
            config = register_member(root, name)
        else:
            flow(member, "--mode", "embedded", "init", "--no-agent", "--flavor", "python-lib")
            config = member / "agent-flow.config"
        with config.open("a") as stream:
            stream.write('\n[documentation]\n"guide.md"={role="guide"}\n')
        (member / "guide.md").write_text("# Contract\n")
    return root


def record_verified_workspace_implementation(root: Path, book: Path) -> None:
    flow(root, "agent", "workbook", "append", "--kind", "implementation", "--title", "Scenarios")
    assert not json.loads(flow(root, "agent", "workbook", "validate").stdout)["ok"]
    complete_workbook_entry(
        book,
        "Updated both members.",
        "Both member contracts are covered.",
        "Verified both members.",
        "None.",
        "Both deliveries are required.",
        "None.",
    )
    assert json.loads(flow(root, "agent", "workbook", "validate").stdout)["ok"]


def fail_api_assignment(provider: StructuredReviewProvider, failure: str) -> None:
    assessment = dict(WORKSPACE_READY, report="API evidence")
    if failure == "malformed":
        assessment.pop("inspection")
    elif failure == "incomplete":
        assessment["inspection"] = "incomplete"
    elif failure in ("needs work", "blocked"):
        assessment["readiness"] = failure
    provider.complete_lens(
        "member-api", assessment, returncode={"exit": 1, "timeout": 124, "interrupted": 130}.get(failure)
    )
    if failure == "missing-id":
        provider.omit_session("member-api")
