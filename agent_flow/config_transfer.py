"""Explicit transfer between a checked-out config and its portable copy."""

import difflib
import hashlib
import tomllib
from pathlib import Path

from agent_flow.adapters.git import SubprocessGitAdapter
from agent_flow.config import config_from_data
from agent_flow.storage import (
    OPTIONS,
    digest,
    migrate_registered_config,
    normalize_remote,
    outside_checkout,
    project_registration,
    read_json,
    registered_config,
    state_home,
    write_bytes_atomic,
    write_json,
)


def _verify_import(directory: Path, remotes: dict[str, str], data: dict) -> None:
    from agent_flow.overlays import checked
    from agent_flow.trunk import isolated, project_repository

    registration = directory / "project.json"
    identities = (
        set(read_json(registration)["remotes"])
        if registration.exists()
        else {normalize_remote(remotes.get("origin") or next(iter(remotes.values())))}
    )
    repo = project_repository(identities)
    with isolated(repo, {}) as trunk:
        try:
            checked(trunk.root, data)
        except ValueError as exc:
            raise ValueError(
                f"Cannot import project configuration for {repo.key} on trunk {repo.trunk}: {exc}. Restore trunk inputs or use a scoped overlay."
            ) from exc
        trunk.verify()


def transfer_config(action: str, *, force: bool) -> Path:
    options = OPTIONS.get()
    if options.workspace or options.config or options.execution or options.mode == "stealth":
        raise ValueError(
            "config transfer targets an embedded checkout; run it inside the repository with --home if needed"
        )
    checkout = SubprocessGitAdapter(Path.cwd()).checkout_info()
    if checkout is None:
        raise ValueError("config transfer requires a Git checkout")
    embedded = checkout.root / "agent-flow.config"
    if embedded.is_symlink():
        raise ValueError(f"config transfer requires a regular checkout file: {embedded}")
    with project_registration(checkout) as directory:
        portable = registered_config(directory)
        source, target = (embedded, portable) if action == "import" else (portable, embedded)
        content = source.read_bytes()
        data = tomllib.loads(content.decode())
        config_from_data(checkout.root, data)
        if action == "import":
            _verify_import(directory, checkout.remotes, data)
        portable = migrate_registered_config(directory)
        if action == "import":
            target = portable
        existing = target.read_bytes() if target.exists() else None
        checkout_id = digest(str(checkout.root) + "\0" + str(checkout.git_dir))
        baseline = (
            state_home() / digest(str(directory.parent.parent)) / directory.name / "config-sync" / f"{checkout_id}.json"
        )
        outside_checkout(checkout.root, baseline)
        if existing != content:
            if existing is not None and not force:
                previous = read_json(baseline).get("sha256") if baseline.exists() else None
                if hashlib.sha256(existing).hexdigest() != previous:
                    diff = difflib.unified_diff(
                        existing.decode(errors="replace").splitlines(),
                        content.decode().splitlines(),
                        fromfile=str(target),
                        tofile=str(source),
                        lineterm="",
                    )
                    raise ValueError(
                        "\n".join(
                            ["Destination has independent edits. Reconcile the files or repeat with --force.", *diff]
                        )
                    )
            write_bytes_atomic(target, content)
        write_json(baseline, {"sha256": hashlib.sha256(content).hexdigest()})
    return target
