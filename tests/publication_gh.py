"""Local gh stand-in for the workspace publication fixtures."""

import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote


def branch_head(remote, branch):
    edit_policy_after_validation(Path(remote).parent)
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", f"refs/heads/{unquote(branch)}"], cwd=remote, text=True
    ).strip()


def create_request(repo, remote, args, number):
    fields = dict(args[i + 1].split("=", 1) for i, arg in enumerate(args) if arg == "-f")
    if os.getenv("TEST_DENY_PR") == repo:
        sys.exit("HTTP 403: Resource not accessible by personal access token")
    branch = fields["head"]
    return {
        "number": number,
        "html_url": f"https://github.com/{repo}/pull/{number}",
        "state": "open",
        "merged_at": None,
        "head": {
            "ref": branch,
            "sha": os.getenv("TEST_PR_HEAD", branch_head(remote, branch)),
            "repo": {"full_name": repo},
        },
        "base": {"ref": fields["base"]},
        "updated_at": "2026-01-02T00:00:00Z",
        "title": fields["title"],
        "body": fields["body"],
        "draft": fields.get("draft", "false") == "true",
    }


def main():
    root = Path(os.environ["TEST_OPERATOR_DIRECTORY"])
    if sys.argv[1:3] == ["repo", "view"]:
        path = root / "visibility"
        current, *remaining = path.read_text().splitlines()
        if remaining:
            path.write_text("\n".join(remaining))
        print(json.dumps({"visibility": current}))
        return
    publication(root)


def edit_policy_after_validation(root):
    if (root / "edit-after-pr-check").exists() and "- Update first" in (root / "policy-prompt").read_text():
        (root / "primary/instructions.md").write_text("changed after PR validation")


def publication(root):
    repo = os.environ["GH_REPO"]
    remote = root / (repo.split("/")[1] + ".git")
    endpoint = sys.argv[-1]
    requests = root / f"{repo}.prs"
    metadata = root / f"{repo}.json"

    if "/pulls?" in endpoint:
        if (root / "lookup-failure").exists():
            sys.exit(1)
        if requests.exists():
            print(requests.read_text(), end="")
    elif "/git/ref/heads/" in endpoint:
        print(json.dumps({"object": {"sha": branch_head(remote, endpoint.split("/git/ref/heads/")[1])}}))
    elif endpoint == f"repos/{repo}/pulls" and "POST" in sys.argv:
        with (root / "attempts").open("a") as log:
            print(repo, file=log)
        row = create_request(repo, remote, sys.argv, 42)
        requests.parent.mkdir(exist_ok=True)
        with requests.open("a") as stream:
            print(json.dumps(row), file=stream)
        if failure := os.getenv("TEST_PR_FAILURE"):
            sys.exit(failure)
        print(json.dumps(row))
    elif endpoint == f"repos/{repo}":
        print(metadata.read_text() if metadata.exists() else '{"default_branch":"main"}')
    else:
        sys.exit(2)


if __name__ == "__main__":
    main()
