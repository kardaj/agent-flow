"""Machine-local settings shared by storage and provider subprocesses."""

from __future__ import annotations

import os
from pathlib import Path

import tomlkit
from tomlkit.toml_document import TOMLDocument


def user_settings() -> Path:
    return Path(
        os.environ.get("AGENT_FLOW_USER_CONFIG", str(Path.home() / ".config/agent-flow/settings.toml"))
    ).expanduser()


def load_user_settings() -> TOMLDocument:
    path = user_settings()
    try:
        settings = tomlkit.parse(path.read_text()) if path.exists() else tomlkit.document()
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read user settings {path}: {exc}") from exc
    if "work_home" in settings:
        value = settings["work_home"]
        if not isinstance(value, str) or not Path(value).expanduser().is_absolute():
            raise ValueError(f"invalid work_home in {path}")
    adapters = settings.get("adapters", {})
    if not isinstance(adapters, dict):
        raise ValueError(f"invalid adapters table in {path}")
    for provider in ("codex", "claude"):
        adapter = adapters.get(provider, {})
        if not isinstance(adapter, dict):
            raise ValueError(f"invalid adapters.{provider} table in {path}")
        environment = adapter.get("env", {})
        if not isinstance(environment, dict):
            raise ValueError(f"invalid adapters.{provider}.env table in {path}")
        for name, value in environment.items():
            if not name or "=" in name or "\0" in name or not isinstance(value, str) or "\0" in value:
                raise ValueError(f"invalid environment entry in adapters.{provider}.env in {path}")
    return settings


def provider_environment(provider: str) -> dict[str, str]:
    """Apply provider defaults without overriding or mutating the inherited environment."""

    settings = load_user_settings()
    defaults = settings.get("adapters", {}).get(provider, {}).get("env", {})
    return {**defaults, **os.environ}
