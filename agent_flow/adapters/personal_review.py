"""Personal comment ownership hooks for the pinned review action."""

import hashlib
import json
import re
from typing import Any

VIEWER_QUERY = "query ReviewPublisher { viewer { login } }"


def publisher_login(data: dict) -> str:
    login = (data.get("viewer") or {}).get("login")
    if not isinstance(login, str) or not login.strip():
        raise ValueError("GitHub did not identify the authenticated review publisher")
    return login


MARKER = re.compile(
    r"\n\n<!-- personal-pr-review:v1 (finding|addressed) ([\w-]+) ([0-9a-f]{40}) ([0-9a-f]{40}) ([0-9a-f]{64}) -->\Z"
)


def context_digest(repository: str, pull_request: int, *anchor: object) -> str:
    data = json.dumps([repository.casefold(), pull_request, *anchor]).encode()
    return hashlib.sha256(data).hexdigest()


def marked_body(body: str, *, kind: str, **fields: Any) -> str:
    anchor = ("path", "side", "line") if kind == "finding" else ("thread_id", "root_comment_id")
    digest = context_digest(fields["repository"], fields["pull_request"], *(fields[k] for k in anchor))
    return f"{body}\n\n<!-- personal-pr-review:v1 {kind} {fields['review_key']} {fields['base_sha']} {fields['head_sha']} {digest} -->"


def finding_payload(
    body: str, *, repository: str, pull_request: int, review_key: str, path: object, side: object, original_line: object
) -> dict | None:
    match = MARKER.search(body)
    if not match or match[1] != "finding" or match[2] != review_key:
        return None
    if not isinstance(path, str) or side not in ("LEFT", "RIGHT") or type(original_line) is not int:
        return None
    if match[5] != context_digest(repository, pull_request, path, side, original_line):
        return None
    return {"review_key": review_key, "base_sha": match[3], "head_sha": match[4]}


def configure(review: Any, publisher: Any, login: str) -> None:
    if login.endswith("[bot]"):
        # GraphQL Bot.login may omit the REST [bot] suffix. Retain the actor type
        # so a user with the app slug as their login cannot match the publisher.
        review.THREADS_QUERY = review.THREADS_QUERY.replace("author { login }", "author { login __typename }")
        publisher.THREAD_QUERY = publisher.THREAD_QUERY.replace("author { login }", "author { login __typename }")

    def authored(comment: dict, field: str) -> bool:
        author = comment.get(field) or {}
        name = str(author.get("login") or "").casefold()
        if author.get("__typename") == "Bot" and not name.endswith("[bot]"):
            name += "[bot]"
        return name == login.casefold()

    def owned(thread: dict, repository: str, pull_request: int, review_key: str) -> bool:
        comments = review.comment_nodes(thread)
        return bool(
            comments
            and authored(comments[0], "author")
            and finding_payload(
                comments[0].get("body") or "",
                repository=repository,
                pull_request=pull_request,
                review_key=review_key,
                path=thread.get("path"),
                side=thread.get("diffSide"),
                original_line=thread.get("originalLine"),
            )
        )

    def addressed(thread: dict, repository: str, pull_request: int, review_key: str) -> bool:
        comments = review.comment_nodes(thread)
        if not comments:
            return False
        digest = context_digest(repository, pull_request, thread["id"], comments[0].get("databaseId"))
        for reply in comments[1:]:
            match = MARKER.search(reply.get("body") or "")
            if (
                authored(reply, "author")
                and match
                and (match[1], match[2], match[5]) == ("addressed", review_key, digest)
            ):
                return True
        return False

    current_concerns = publisher.current_range_comment_concerns
    publisher.current_range_comment_concerns = lambda comments, config: current_concerns(
        [c for c in comments if authored(c, "user") and not c.get("in_reply_to_id")], config
    )
    publisher.review_authored_by_legacy_bot = lambda value: False
    publisher.verify_finding_body = finding_payload
    publisher.unsigned_comment_body = lambda body: MARKER.sub("", body)
    publisher.signed_finding_body = lambda body, **fields: marked_body(body, kind="finding", **fields)
    publisher.signed_addressed_body = lambda body, **fields: marked_body(body, kind="addressed", **fields)
    review.is_owned_thread = publisher.is_owned_thread = owned
    review.has_addressed_reply = publisher.has_addressed_reply = addressed
