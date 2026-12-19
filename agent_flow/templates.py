"""Template loading helpers."""

from __future__ import annotations

import shlex
from collections.abc import Callable
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from jinja2 import Environment, FunctionLoader, TemplateNotFound

PACKAGE_TEMPLATE_ROOT = "agent_flow.assets.templates"
Renderer = Callable[[str, dict[str, Any]], str]


def template_environment() -> Environment:
    """Return a Jinja environment backed by package templates."""
    environment = Environment(
        loader=FunctionLoader(_load_package_template),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.filters["shell_quote"] = _shell_quote
    environment.filters["shell_double_quote"] = _shell_double_quote
    return environment


def render_template(template_name: str, context: dict[str, Any]) -> str:
    """Render one package template."""

    return template_environment().get_template(template_name).render(**context)


def render_optional_template(
    template_name: str, context: dict[str, Any], *, render: Renderer = render_template
) -> str | None:
    """Render one template, returning None only when the top-level template is absent."""

    try:
        return render(template_name, context)
    except TemplateNotFound as exc:
        if exc.name != template_name:
            raise
        return None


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
