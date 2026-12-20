"""Local gh stand-in for the workspace publication fixtures."""

import json
import os
import subprocess
import sys
from pathlib import Path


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

    def head(branch):
        edit_policy_after_validation(root)
        return subprocess.check_output(["git", "rev-parse", f"refs/heads/{branch}"], cwd=remote, text=True).strip()

    if "/pulls?" in endpoint:
        if (root / "lookup-failure").exists():
            sys.exit(1)
        if requests.exists():
            print(requests.read_text(), end="")
    elif "/git/ref/heads/" in endpoint:
        print(json.dumps({"object": {"sha": head(endpoint.split("/git/ref/heads/")[1])}}))
    elif endpoint == f"repos/{repo}/pulls" and "POST" in sys.argv:
        fields = dict(sys.argv[i + 1].split("=", 1) for i, arg in enumerate(sys.argv) if arg == "-f")
        with (root / "attempts").open("a") as log:
            print(repo, file=log)
        if os.getenv("TEST_DENY_PR") == repo:
            sys.exit("HTTP 403: Resource not accessible by personal access token")
        branch = fields["head"]
        row = {
            "number": 42,
            "html_url": f"https://github.com/{repo}/pull/42",
            "state": "open",
            "merged_at": None,
            "head": {"ref": branch, "sha": os.getenv("TEST_PR_HEAD", head(branch)), "repo": {"full_name": repo}},
            "base": {"ref": fields["base"]},
            "updated_at": "2026-01-02T00:00:00Z",
            "title": fields["title"],
            "body": fields["body"],
            "draft": fields.get("draft", "false") == "true",
        }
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
