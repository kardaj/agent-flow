"""Template loading helpers."""

from __future__ import annotations

import shlex
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from jinja2 import BaseLoader, ChoiceLoader, Environment, FileSystemLoader, FunctionLoader, TemplateNotFound

PACKAGE_TEMPLATE_ROOT = "agent_flow.assets.templates"
PACKAGE_TEMPLATE_SOURCE = "package:agent_flow.assets.templates"


def template_environment(override_dir: Path) -> Environment:
    """Return a Jinja environment backed by local overrides and package defaults."""

    loaders: list[BaseLoader] = []
    if override_dir.exists():
        loaders.append(FileSystemLoader(str(override_dir)))
    loaders.append(FunctionLoader(_load_package_template))
    environment = Environment(
        loader=ChoiceLoader(loaders),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.filters["shell_quote"] = _shell_quote
    environment.filters["shell_double_quote"] = _shell_double_quote
    return environment


def render_template(override_dir: Path, template_name: str, context: dict[str, Any]) -> str:
    """Render one template from a local override or package default."""

    return template_environment(override_dir).get_template(template_name).render(**context)


def render_optional_template(override_dir: Path, template_name: str, context: dict[str, Any]) -> str | None:
    """Render one template, returning None only when the top-level template is absent."""

    try:
        template = template_environment(override_dir).get_template(template_name)
    except TemplateNotFound:
        return None
    return template.render(**context)


def _shell_quote(value: Any) -> str:
    """Return one shell-safe token for a generated command example."""

    return shlex.quote(str(value))


def _shell_double_quote(value: Any) -> str:
    """Return a shell-safe double-quoted value while preserving readable defaults."""

    text = str(value)
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    return f'"{escaped}"'


def package_template_names() -> list[str]:
    """Return package-default template names."""

    base = resources.files(PACKAGE_TEMPLATE_ROOT)
    return sorted(
        str(relative) for relative, resource in _walk_resources(base) if resource.is_file() and relative.suffix == ".j2"
    )


def package_template_bytes(template_name: str) -> bytes | None:
    """Return package-default template bytes, if the template exists."""

    if not _safe_template_name(template_name):
        return None
    resource = resources.files(PACKAGE_TEMPLATE_ROOT).joinpath(*Path(template_name).parts)
    if not resource.is_file():
        return None
    return resource.read_bytes()


def local_template_names(override_dir: Path) -> list[str]:
    """Return project-local template names."""

    if not override_dir.exists():
        return []
    return sorted(str(path.relative_to(override_dir)) for path in override_dir.rglob("*") if path.is_file())


def _load_package_template(template_name: str) -> str | None:
    data = package_template_bytes(template_name)
    if data is None:
        return None
    return data.decode()


def _safe_template_name(template_name: str) -> bool:
    path = Path(template_name)
    return bool(template_name.strip()) and not path.is_absolute() and ".." not in path.parts


def _walk_resources(resource: Traversable, prefix: Path | None = None) -> list[tuple[Path, Traversable]]:
    resources_found: list[tuple[Path, Traversable]] = []
    base = prefix or Path()
    for child in resource.iterdir():
        relative = base / child.name
        resources_found.append((relative, child))
        if child.is_dir():
            resources_found.extend(_walk_resources(child, relative))
    return resources_found
