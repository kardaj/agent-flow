"""Short-lived catalog snapshots for verification and proposal generation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.adapters.git_write import SubprocessGitWriter
from agent_flow.catalog import Repository, require_catalog
from agent_flow.storage import write_bytes_atomic


def project_repository(remotes: set[str]) -> Repository:
    matches = [repo for key, repo in require_catalog().repositories.items() if "github.com/" + key in remotes]
    if len(matches) != 1:
        raise ValueError(f"Expected one catalog trunk for {sorted(remotes)}. Check registered aliases.")
    return matches[0]


class TrunkGit(Protocol):
    def revision(self, root: Path, repo: Repository) -> str: ...
    def clone(self, root: Path, repo: Repository) -> None: ...
    def checkout(self, root: Path) -> tuple[str | None, str | None, bool]: ...


class CatalogGit:
    def revision(self, root: Path, repo: Repository) -> str:
        return SubprocessGitAdapter(root).remote_revision(repo.url, repo.trunk)

    def clone(self, root: Path, repo: Repository) -> None:
        SubprocessGitWriter().clone(root.parent, repo.url, repo.trunk, root)

    def checkout(self, root: Path) -> tuple[str | None, str | None, bool]:
        git = SubprocessGitAdapter(root)
        return git.head(), git.current_branch(), git.has_changes()


@dataclass(frozen=True)
class Snapshot:
    repository: Repository
    root: Path
    revision: str
    git: TrunkGit

    def publish(self, target: Path, content: bytes, previous: bytes | None) -> None:
        """Bracket replacement with remote observations under the caller's registry lock."""
        self.verify()
        if (target.read_bytes() if target.exists() else None) != previous:
            raise ValueError("Configuration changed. Refresh preview.")
        write_bytes_atomic(target, content)
        try:
            self.verify()
        except BaseException:
            if target.read_bytes() == content:
                if previous is None:
                    target.unlink()
                else:
                    write_bytes_atomic(target, previous)
            raise

    def verify(self) -> None:
        repo = self.repository
        if (
            self.git.checkout(self.root) != (self.revision, repo.trunk, False)
            or self.git.revision(self.root, repo) != self.revision
        ):
            raise ValueError(f"{repo.key}: trunk or snapshot changed. Refresh preview.")


@contextmanager
def isolated(repo: Repository, report: dict, git: TrunkGit | None = None) -> Iterator[Snapshot]:
    git = git or CatalogGit()
    with TemporaryDirectory(prefix="agent-flow-trunk-") as directory:
        parent = Path(directory).resolve()
        report["phase"] = "resolve"
        revision = git.revision(parent, repo)
        report.update(revision=revision, phase="clone")
        root = parent / repo.name
        try:
            git.clone(root, repo)
            if git.checkout(root) != (revision, repo.trunk, False):
                raise ValueError("unexpected revision")
        except (RuntimeError, OSError, ValueError) as exc:
            raise ValueError(
                f"Cannot clone pinned trunk {repo.key} {repo.trunk} at {revision}. Check Git access and retry."
            ) from exc
        yield Snapshot(repo, root, revision, git)
