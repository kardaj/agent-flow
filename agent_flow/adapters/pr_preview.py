"""Use the shared publisher's placement and ownership decisions to preview its writes."""

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


def discussion_digest(thread: dict) -> str:
    # Permission can differ between a read-only preview and the publishing account.
    state = {k: v for k, v in thread.items() if k != "viewerCanResolve"}
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def require_reviewed_discussion(snapshot: dict, thread: dict) -> None:
    reviewed = snapshot["comments"]
    current = thread["comments"]["nodes"]
    if len(reviewed) != len(current) or any(
        before["database_id"] != after["databaseId"] or before.get("body_truncated") or before["body"] != after["body"]
        for before, after in zip(reviewed, current, strict=True)
    ):
        raise ValueError("The discussion changed or was incomplete. Generate a fresh preview.")


class PreviewAPI:
    def __init__(self, client: Any, configuration: Any, prior: list[dict]) -> None:
        self.client = client
        self.owner, self.repository = client.owner, client.repository
        self.config = configuration
        self.prior = prior
        self.changes: list[dict] = []

    def plan_resolution(
        self, publisher: Any, active: list[dict], thread_id: str, *, reason: str, post_reply: bool
    ) -> bool:
        thread = publisher.fetch_thread(self, thread_id)
        publisher.verify_thread_ownership(thread, self.config)
        if thread["isResolved"]:
            return False
        if post_reply:
            require_reviewed_discussion(next(item for item in active if item["id"] == thread_id), thread)
        change = resolution_action(publisher, self.config, thread, thread_id, reason, post_reply)
        self.changes.append(change)
        return change["kind"] == "resolve"

    def paginate(self, path: str) -> list[dict]:
        return self.client.paginate(path)

    def graphql(self, query: str, variables: dict) -> dict:
        if not query.lstrip().startswith("query "):
            raise ValueError("Unexpected GitHub mutation during preview")
        return self.client.graphql(query, variables)

    def rest(self, method: str, path: str, payload: dict | None = None) -> Any:
        if method == "GET":
            result = self.client.rest(method, path)
            if path.endswith(f"/pulls/{self.config.pull_request_number}") and result.get("state") != "open":
                raise ValueError("The pull request must be open")
            return result
        if method == "POST" and path.endswith("/reviews") and payload:
            for comment in payload["comments"]:
                self.changes.append({"kind": "comment", **comment})
                self.prior.append(
                    {
                        **comment,
                        "original_line": comment["line"],
                        "owner_review_key": self.config.review_key,
                        "comments": [{"body": comment["body"]}],
                    }
                )
        else:
            raise ValueError(f"Unexpected publisher operation during preview: {method} {path}")
        return {}


def resolution_action(publisher: Any, config: Any, thread: dict, thread_id: str, reason: str, post_reply: bool) -> dict:
    root = thread["comments"]["nodes"][0]["databaseId"]
    if type(root) is not int or root <= 0:
        raise ValueError(f"Invalid root comment ID for thread {thread_id}")
    reply = None
    if post_reply and not publisher.has_addressed_reply(
        thread, config.repository, config.pull_request_number, config.review_key
    ):
        reply = f"Addressed in `{config.head_sha[:7]}`.\n\n{reason}"
    return {
        "kind": "resolve",
        "thread": thread_id,
        "root": root,
        "reply": reply,
        "digest": discussion_digest(thread),
    }


def _try_thread_resolution(
    publisher: Any, api: Any, config: Any, thread_id: str, link: str, transport_errors: tuple[type[Exception], ...]
) -> bool:
    # Installation tokens can resolve even when GitHub reports viewerCanResolve=false.
    try:
        publisher.require_current_range(api, config)
        api.graphql(publisher.RESOLVE_THREAD_MUTATION, {"threadID": thread_id})
    except transport_errors as error:
        print(f"Could not confirm resolution: {link} ({error})", flush=True)
    read_errors = transport_errors + (ValueError, TypeError)
    try:
        if publisher.fetch_thread(api, thread_id).get("isResolved") is True:
            return True
    except read_errors as error:
        print(f"Could not verify thread resolution: {link} ({error})", flush=True)
        return False
    print(f"Manual resolution needed: {link}", flush=True)
    return False


def allow_manual_resolution(publisher: Any, approved: dict | None = None) -> None:
    def resolve(api: Any, config: Any, thread_id: str, *, reason: str, post_reply: bool) -> bool:
        transport_errors = (publisher.GitHubAPIError, OSError, subprocess.SubprocessError, json.JSONDecodeError)
        read_errors = transport_errors + (ValueError, TypeError)
        url = f"https://github.com/{config.repository}/pull/{config.pull_request_number}"
        try:
            thread = publisher.fetch_thread(api, thread_id)
        except read_errors as error:
            print(f"Could not read thread {thread_id} on {url}: {error}", flush=True)
            return False
        publisher.verify_thread_ownership(thread, config)
        if thread["isResolved"]:
            return False
        if approved is not None:
            expected = approved.get(thread_id, {})
            if expected.get("kind") != "resolve" or discussion_digest(thread) != expected.get("digest"):
                raise ValueError("The thread changed. Generate a fresh preview.")
        change = resolution_action(publisher, config, thread, thread_id, reason, post_reply)
        root = change["root"]
        link = f"{url}#discussion_r{root}"
        if change["reply"]:
            body = publisher.signed_addressed_body(
                change["reply"],
                repository=config.repository,
                pull_request=config.pull_request_number,
                review_key=config.review_key,
                base_sha=config.base_sha,
                head_sha=config.head_sha,
                thread_id=thread_id,
                root_comment_id=root,
                private_key_text=config.signing_private_key,
            )
            try:
                publisher.require_current_range(api, config)
                api.rest(
                    "POST",
                    f"/repos/{config.repository}/pulls/{config.pull_request_number}/comments/{root}/replies",
                    payload={"body": body},
                )
            except transport_errors as error:
                print(f"Could not confirm addressed reply; manual resolution needed: {link} ({error})", flush=True)
                return False
        return _try_thread_resolution(publisher, api, config, thread_id, link, transport_errors)

    publisher.resolve_thread = resolve


def plan_pass(publisher: Any, client: Any, config: Any, prior: list[dict]) -> list[dict]:
    publisher.validate_bundle(config)
    review = publisher.read_json_object(config.bundle_root / "review.json", "review")
    threads = publisher.read_json_object(config.bundle_root / "inputs/threads.json", "threads")
    scope = publisher.read_json_object(config.bundle_root / "inputs/review-scope.json", "scope")
    active = threads["threads"]
    publisher.validate_snapshot_owners(threads, config.review_key)
    publisher.validate_review(
        review,
        [t["id"] for t in active],
        architecture=config.review_key == "codex-architecture-review",
        pull_request_description=config.review_key == "codex-review",
    )
    publisher.validate_resolution_safety(review, active, config.review_key)
    api = PreviewAPI(client, config, prior)
    publisher.require_current_range(api, config)
    publisher.signed_finding_body = lambda body, **kwargs: body
    publisher.publish_findings(api, config, review, scope, [*active, *prior])

    def resolve(api: PreviewAPI, config: Any, thread_id: str, *, reason: str, post_reply: bool) -> bool:
        return api.plan_resolution(publisher, active, thread_id, reason=reason, post_reply=post_reply)

    publisher.resolve_thread = resolve
    result = publisher.apply_thread_resolutions(api, config, review, threads)
    publisher.ensure_thread_resolutions_succeeded(result)
    return api.changes


def plan(
    publisher: Any, client: Any, directory: Path, keys: list[str], repository: str, number: int, base: str, head: str
) -> dict:
    prior: list[dict] = []
    result = {}
    for key in keys:
        config = publisher.Configuration(
            repository=repository,
            pull_request_number=number,
            base_sha=base,
            head_sha=head,
            review_key=key,
            review_title=key,
            bundle_root=directory / key,
            signing_private_key="",
        )
        result[key] = plan_pass(publisher, client, config, prior)
    return result


def approved_write(
    publisher: Any, method: str, path: str, payload: dict | None, findings: list, resolutions: dict
) -> bool:
    allowed = False
    if payload and method == "POST" and path.endswith(("/reviews", "/comments")):
        comments = payload["comments"] if path.endswith("/reviews") else [payload]
        allowed = all(
            (c["path"], c["side"], c["line"], publisher.unsigned_comment_body(c["body"])) in findings for c in comments
        )
    elif payload and method == "POST" and path.endswith("/replies"):
        allowed = any(
            path.endswith(f"/comments/{c['root']}/replies")
            and publisher.unsigned_comment_body(payload["body"]) == c["reply"]
            for c in resolutions.values()
        )
    return allowed


def guard(publisher: Any, client: Any, changes: list[dict]) -> None:
    """Constrain actual GitHub writes to the approved visible content."""
    rest, graphql = client.rest, client.graphql
    resolutions = {change["thread"]: change for change in changes if change["kind"] in {"resolve", "manual"}}
    findings = [(c["path"], c["side"], c["line"], c["body"]) for c in changes if c["kind"] == "comment"]

    def checked_rest(method: str, path: str, payload: dict | None = None, **kwargs: Any) -> Any:
        if method == "GET":
            result = rest(method, path, **kwargs)
            if "/pulls/" in path and "state" in result and result["state"] != "open":
                raise ValueError("The pull request is no longer open")
            return result
        if not approved_write(publisher, method, path, payload, findings, resolutions):
            raise ValueError("Publication changed. Generate a fresh preview.")
        return rest(method, path, payload=payload, **kwargs)

    def checked_graphql(query: str, variables: dict) -> dict:
        if not query.lstrip().startswith("query ") and not (
            query == publisher.RESOLVE_THREAD_MUTATION
            and resolutions.get(variables.get("threadID"), {}).get("kind") == "resolve"
        ):
            raise ValueError("Unexpected thread resolution. Generate a fresh preview.")
        return graphql(query, variables)

    client.rest, client.graphql = checked_rest, checked_graphql
    allow_manual_resolution(publisher, resolutions)
