"""Local entry point for the pinned action, executed in its locked environment."""

import json
import os
import re
import subprocess
import sys
from copy import copy
from importlib import import_module
from pathlib import Path
from typing import Any


def github_client(repository: str) -> Any:
    """Keep the upstream pagination and GraphQL checks, with authentication owned by gh."""
    common = import_module("common")
    client = common.GitHubAPI("gh", repository)

    def request(method: str, url: str, payload: dict | None) -> Any:
        command = [
            "gh",
            "api",
            "--hostname",
            "github.com",
            "--method",
            method,
            url.removeprefix("https://api.github.com/"),
        ]
        if payload is not None:
            command.extend(["--input", "-"])
        env = {**os.environ, "GH_REPO": repository}
        env.pop("CODEX_REVIEW_SIGNING_PRIVATE_KEY", None)
        result = subprocess.run(
            command,
            env=env,
            input=json.dumps(payload) if payload is not None else "",
            capture_output=True,
            text=True,
            timeout=90,
        )
        if result.returncode:
            status = re.search(r"HTTP (\d{3})", result.stderr)
            raise common.GitHubAPIError(result.stderr.strip(), int(status[1]) if status else None)
        return json.loads(result.stdout)

    client._request = request
    return client


def execute_candidate(root: Path, *, correction: bool) -> None:
    runner = import_module("codex_cli")
    inputs = root / ("correction" if correction else "input")
    diagnostics = root / "correction" / "diagnostics" if correction else root / "diagnostics"
    output = root / "correction/result.json" if correction else root / "bundle/review.json"
    os.environ.update(
        {
            "CODEX_BIN": "codex",
            "SANDBOX": "read-only",
            "PROJECT_DOC_MAX_BYTES": "0",
            "TIMEOUT_SECONDS": "300" if correction else "1800",
            "OUTPUT_LAST_MESSAGE": str(output),
            "PROMPT_FILE": str(inputs / "prompt.md"),
            "OUTPUT_SCHEMA": str(inputs / "review-output.schema.json"),
            "DIAGNOSTICS_DIRECTORY": str(diagnostics),
            "WORKING_DIRECTORY": os.environ["REPOSITORY_ROOT"],
            "ALLOWED_ENVIRONMENT": "",
        }
    )
    execution = runner.execute(runner.load_configuration())
    if execution.status != "success":
        raise RuntimeError(f"Codex {os.environ['REVIEW_KEY']} failed: {execution.error}")


def read_selected_findings(bundle: Path, findings: list[dict], *, finalized: bool) -> list[dict]:
    if not finalized:
        return findings
    selected = json.loads((bundle / "selected-findings.json").read_text())
    return [
        {**finding, "body": selected[str(i)]} if selected[str(i)] else finding
        for i, finding in enumerate(findings)
        if str(i) in selected
    ]


def use_selected_findings(publisher: Any) -> None:
    publish_findings = publisher.publish_findings

    def publish_selected(api: Any, config: Any, report: dict, scope: dict, threads: list) -> Any:
        findings = read_selected_findings(config.bundle_root, report["findings"], finalized=True)
        if not findings:
            # Keep the action's scope/diff validation and evidence. Its two history
            # scans are used only to suppress duplicate inline candidates.
            api = copy(api)
            api.paginate = lambda path: []
        return publish_findings(api, config, {**report, "findings": findings}, scope, threads)

    publisher.publish_findings = publish_selected


def register_test_design_pass(review: Any, publisher: Any) -> None:
    key = "codex-test-design-review"
    review.PROMPT_FILES[key] = "test-design-review-prompt.md"
    review.CANONICAL_DOC_REVIEW_KEYS |= {key}
    review.PR_REVIEW_KEYS = publisher.PR_REVIEW_KEYS = (*review.PR_REVIEW_KEYS, key)


def main(mode: str) -> None:
    actions = Path.cwd() / ".github/actions"
    sys.path[:0] = [str(actions / "codex-review"), str(actions / "codex-cli")]
    if mode == "finalize":
        execute_candidate(Path(os.environ["OUTPUT_ROOT"]), correction=False)
        return
    review: Any = import_module("review")
    publisher: Any = import_module("publish")
    register_test_design_pass(review, publisher)
    if mode == "local-review":
        key = os.environ["REVIEW_KEY"]
        docs = os.environ["CANONICAL_DOCS"]
        config = review.Configuration(
            base_sha=os.environ["BASE_SHA"],
            head_sha=os.environ["HEAD_SHA"],
            pull_request_number=0,
            review_key=key,
            review_title=os.environ["REVIEW_TITLE"],
            canonical_docs=review.parse_canonical_docs(docs, key) if docs else (),
            prompt_file=review.prompt_file_for_review(key),
            repository_root=Path(os.environ["REPOSITORY_ROOT"]),
            output_root=Path(os.environ["OUTPUT_ROOT"]),
            model=os.environ["CODEX_MODEL"],
            reasoning_effort=os.environ["REASONING_EFFORT"],
        )
        review.github_api = lambda: None
        review.snapshot_metadata = local_metadata
        review.snapshot_threads = local_threads
        execute_review(review, config)
        return
    repository = os.environ["GITHUB_REPOSITORY"]
    sys.path.append(str(Path(__file__).resolve().parent))
    run_github_mode(
        mode,
        repository,
        review,
        publisher,
        github_client(repository),
        import_module("personal_review"),
        import_module("pr_preview"),
    )


def run_github_mode(
    mode: str, repository: str, review: Any, publisher: Any, client: Any, ownership: Any, preview: Any
) -> None:
    render = publisher.render_finding_body
    publisher.render_finding_body = lambda finding: render(finding) + "\n\n_Automated review_"
    login = ownership.publisher_login(client.graphql(ownership.VIEWER_QUERY, {}))
    if login.casefold() != os.environ["PERSONAL_REVIEW_LOGIN"].casefold():
        raise ValueError("Authenticate gh as the GitHub publisher who prepared this review")
    ownership.configure(review, publisher, login)
    if mode in {"preview", "publish"} and os.environ.get("FINALIZED_FINDINGS") == "1":
        use_selected_findings(publisher)
    if mode == "preview":
        plan = preview.plan(
            publisher,
            client,
            Path(os.environ["PACKET"]),
            json.loads(os.environ["PASS_KEYS"]),
            repository,
            int(os.environ["PR_NUMBER"]),
            os.environ["BASE_SHA"],
            os.environ["HEAD_SHA"],
        )
        Path(os.environ["PLAN_PATH"]).write_text(json.dumps(plan, sort_keys=True, indent=2))
        return
    if mode in {"publish", "preflight"}:
        print(f"Review publisher: {login}", flush=True)
        if mode == "publish":
            publisher.load_configuration = lambda: publisher.Configuration(
                repository=repository,
                pull_request_number=int(os.environ["PR_NUMBER"]),
                base_sha=os.environ["BASE_SHA"],
                head_sha=os.environ["HEAD_SHA"],
                review_key=os.environ["REVIEW_KEY"],
                review_title=os.environ["REVIEW_TITLE"],
                bundle_root=Path(os.environ["OUTPUT_ROOT"]),
                signing_private_key="",
            )
            publisher.validate_signing_private_key = lambda unused: None
            publisher.github_api = lambda repository: client
            # The shared CI publisher also maintains a PR-body note. Local reviews only manage threads.
            publisher.publish_code_review_note = lambda api, configuration, review: False
            if "APPROVED_PLAN" in os.environ:
                preview.guard(publisher, client, json.loads(Path(os.environ["APPROVED_PLAN"]).read_text()))
            else:
                preview.allow_manual_resolution(publisher)
            publisher.main()
        return
    if mode != "review":
        raise ValueError("Unknown PR review operation")
    run_review(review, client)


def run_review(review: Any, client: Any) -> None:
    if not os.environ["CANONICAL_DOCS"]:
        # A configured Python project can have an empty canonical inventory.
        parse_docs = review.parse_canonical_docs
        review.parse_canonical_docs = lambda value, key: parse_docs(value, key) if value.strip() else ()
    config = review.load_configuration()
    review.github_api = lambda: client
    execute_review(review, config)


def local_metadata(unused: Any, config: Any, output: Path) -> None:
    output.write_text(
        json.dumps(
            {
                "scope": "local diff",
                "base_sha": config.base_sha,
                "head_sha": config.head_sha,
                "canonical_documents": list(config.canonical_docs),
            }
        )
    )


def local_threads(unused: Any, config: Any, output: Path) -> list[str]:
    output.write_text(json.dumps({"threads": [], "resolved_threads": []}))
    return []


def execute_review(review: Any, config: Any) -> None:
    review.prepare_review(config)
    execute_candidate(config.output_root, correction=False)
    try:
        review.finalize_review(config)
    except (ValueError, TypeError):
        if not review.prepare_correction(config):
            raise
        execute_candidate(config.output_root, correction=True)
        review.finalize_review(config)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(str(exc))
