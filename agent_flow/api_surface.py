"""Strict bullet grammar validation for API Critical Contact Surfaces."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from agent_flow.models import ValidationMessage

_ENDPOINT_RE = re.compile(r"^(GET|POST|PUT|PATCH|DELETE)\s+/\S*$")
_UNSUPPORTED_ENDPOINT_RE = re.compile(r"^[A-Z]+\s+/\S*$")
_STATUS_RE = re.compile(r"^(?P<status>\d{3}):\s*(?P<type>.+)$")
_FIELD_RE = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_.-]*)(?P<optional>\?)?:\s*(?P<value>.*)$")
_TYPE_NAME_RE = re.compile(r"^[A-Z][A-Za-z0-9_]*(?:\[\]|\?)?$")
_BUILTIN_TYPE_RE = re.compile(r"^(?:string|integer|number|boolean|date|datetime|object|any|empty)(?:\[\]|\?)?$")
_ENUM_LITERAL_RE = re.compile(r'^"[^"]+"$')
_INLINE_ENUM_RE = re.compile(r'^"[^"]+"(?:\s*\|\s*"[^"]+")+$')
_MODIFIER_RE = re.compile(r"^(readonly|server-set|client-set|derived|default\s+.+|immutable\s+after\s+.+)$")

_ENDPOINT_SECTIONS = {"purpose", "access", "path", "query", "request", "responses", "notes"}
_REQUEST_SECTIONS = {"body", "headers", "notes"}


@dataclass(frozen=True)
class _ApiError:
    detail: str
    line: int


@dataclass
class _Node:
    text: str
    line: int
    children: list["_Node"] = field(default_factory=list)


@dataclass
class _TypeRegistry:
    names: set[str] = field(default_factory=set)
    errors: list[_ApiError] = field(default_factory=list)

    def define(self, name: str, line: int) -> None:
        if name in self.names:
            self.errors.append(_ApiError(f"duplicate type definition {name}", line))
            return
        self.names.add(name)

    def require(self, name: str, line: int) -> None:
        if name not in self.names:
            self.errors.append(_ApiError(f"unknown type reference {name}", line))


def validate_api_surface(path: Path, content: str, start_line: int) -> list[ValidationMessage]:
    """Validate an API surface payload using the strict bullet grammar."""

    parse_result = _parse_bullets(content, start_line)
    if isinstance(parse_result, _ApiError):
        return [_message(path, parse_result)]

    errors = _validate_tree(parse_result)
    return [_message(path, error) for error in errors]


def _parse_bullets(content: str, start_line: int) -> list[_Node] | _ApiError:
    roots: list[_Node] = []
    stack: list[_Node] = []
    previous_level = 0
    saw_content = False

    for offset, raw_line in enumerate(content.splitlines()):
        line_number = start_line + offset
        if not raw_line.strip():
            continue
        saw_content = True
        parsed_line = _parse_bullet_line(raw_line, line_number)
        if isinstance(parsed_line, _ApiError):
            return parsed_line
        level, node = parsed_line
        if level > previous_level + 1:
            return _ApiError("indentation may increase by only one level at a time", line_number)

        if level == 0:
            roots.append(node)
        else:
            if len(stack) < level:
                return _ApiError("indentation may increase by only one level at a time", line_number)
            stack[level - 1].children.append(node)

        if len(stack) <= level:
            stack.append(node)
        else:
            stack[level] = node
            del stack[level + 1 :]
        previous_level = level

    if not saw_content:
        return _ApiError("api payload must contain at least one bullet", start_line)
    return roots


def _parse_bullet_line(raw_line: str, line_number: int) -> tuple[int, _Node] | _ApiError:
    if "\t" in raw_line[: len(raw_line) - len(raw_line.lstrip(" \t"))]:
        return _ApiError("indentation must use spaces, not tabs", line_number)

    indent = len(raw_line) - len(raw_line.lstrip(" "))
    if indent % 2 != 0:
        return _ApiError("indentation must use exactly two spaces per level", line_number)
    text = raw_line[indent:]
    if not text.startswith("- "):
        return _ApiError("every nonblank api line must be a bullet", line_number)
    return indent // 2, _Node(text=text[2:].strip(), line=line_number)


def _validate_tree(roots: list[_Node]) -> list[_ApiError]:
    registry = _TypeRegistry()
    errors: list[_ApiError] = []
    root_notes_seen = False

    for node in roots:
        if node.text == "notes:":
            if root_notes_seen:
                errors.append(_ApiError("duplicate root notes block", node.line))
            root_notes_seen = True
            continue
        if _ENDPOINT_RE.match(node.text):
            errors.extend(_validate_endpoint(node, registry))
            continue
        if _UNSUPPORTED_ENDPOINT_RE.match(node.text):
            method = node.text.split(maxsplit=1)[0]
            errors.append(_ApiError(f"unsupported endpoint method {method}", node.line))
            continue
        errors.append(_ApiError(f'unknown top-level bullet "{node.text}"', node.line))

    return errors + registry.errors


def _validate_endpoint(endpoint: _Node, registry: _TypeRegistry) -> list[_ApiError]:
    errors: list[_ApiError] = []
    for child in endpoint.children:
        name, value = _split_section(child.text)
        if name not in _ENDPOINT_SECTIONS:
            errors.append(_ApiError(f'unknown endpoint section "{name}"; use notes for prose', child.line))
            continue
        if name in {"purpose", "access"}:
            errors.extend(_validate_single_line_endpoint_section(name, value, child))
            continue
        if name == "notes":
            continue
        if value:
            errors.append(_ApiError(f"{name} must use child bullets, not an inline value", child.line))
            continue
        if name in {"path", "query"}:
            errors.extend(_validate_fields(child.children, registry, context=name))
        elif name == "request":
            errors.extend(_validate_request(child, registry))
        elif name == "responses":
            errors.extend(_validate_responses(child, registry))
    return errors


def _validate_single_line_endpoint_section(name: str, value: str, node: _Node) -> list[_ApiError]:
    errors: list[_ApiError] = []
    if not value:
        errors.append(_ApiError(f"{name} must be a single-line value", node.line))
    if node.children:
        errors.append(_ApiError(f"{name} must not have child bullets", node.children[0].line))
    return errors


def _validate_request(request: _Node, registry: _TypeRegistry) -> list[_ApiError]:
    errors: list[_ApiError] = []
    for child in request.children:
        name, value = _split_section(child.text)
        if name not in _REQUEST_SECTIONS:
            errors.append(_ApiError(f'unknown request section "{name}"; use notes for prose', child.line))
            continue
        if name == "notes":
            continue
        if value:
            errors.append(_ApiError(f"request {name} must use child bullets, not an inline value", child.line))
            continue
        errors.extend(_validate_fields(child.children, registry, context=f"request {name}"))
    return errors


def _validate_responses(responses: _Node, registry: _TypeRegistry) -> list[_ApiError]:
    errors: list[_ApiError] = []
    for child in responses.children:
        match = _STATUS_RE.match(child.text)
        if not match:
            errors.append(_ApiError(f'invalid response status "{child.text}"', child.line))
            continue
        status = int(match.group("status"))
        if status < 100 or status > 599:
            errors.append(_ApiError(f"invalid response status {status}", child.line))
            continue
        response_type, modifier_errors = _parse_type_expression(match.group("type"), child.line)
        errors.extend(modifier_errors)
        if response_type == "empty" and _non_note_children(child):
            errors.append(_ApiError("empty responses may include notes only", _non_note_children(child)[0].line))
            continue
        errors.extend(_validate_typed_children(response_type, child.children, registry, child.line, context="response"))
    return errors


def _validate_fields(nodes: list[_Node], registry: _TypeRegistry, *, context: str) -> list[_ApiError]:
    errors: list[_ApiError] = []
    for node in nodes:
        if node.text == "notes:":
            continue
        match = _FIELD_RE.match(node.text)
        if not match:
            errors.append(_ApiError(f"invalid field line in {context}; use notes for prose", node.line))
            continue
        value = match.group("value").strip()
        if not value:
            if not node.children:
                errors.append(
                    _ApiError(f'field "{match.group("name")}" must declare a type or child fields', node.line)
                )
                continue
            errors.extend(_validate_fields(node.children, registry, context=f'field "{match.group("name")}"'))
            continue
        field_type, modifier_errors = _parse_type_expression(value, node.line)
        errors.extend(modifier_errors)
        errors.extend(_validate_typed_children(field_type, node.children, registry, node.line, context="field"))
    return errors


def _validate_typed_children(
    type_name: str,
    children: list[_Node],
    registry: _TypeRegistry,
    line: int,
    *,
    context: str,
) -> list[_ApiError]:
    errors: list[_ApiError] = []
    semantic_children = _non_note_children(_Node(type_name, line, children))

    if type_name == "[]":
        if not semantic_children:
            errors.append(_ApiError("anonymous array fields must declare child item fields", line))
        else:
            errors.extend(_validate_fields(semantic_children, registry, context="anonymous array item"))
        return errors

    reusable_name = _base_type_name(type_name) if _is_named_type(type_name) else None
    if semantic_children:
        if reusable_name is None:
            errors.append(_ApiError(f"{context} children require an anonymous object or reusable named type", line))
            return errors
        if all(_ENUM_LITERAL_RE.match(child.text) for child in semantic_children):
            registry.define(reusable_name, line)
            return errors
        if any(_ENUM_LITERAL_RE.match(child.text) for child in semantic_children):
            errors.append(
                _ApiError(f"invalid enum definition {reusable_name}; enum members must all be quoted literals", line)
            )
            return errors
        if not any(_FIELD_RE.match(child.text) for child in semantic_children):
            errors.append(
                _ApiError(f"invalid enum definition {reusable_name}; enum members must be quoted literals", line)
            )
            return errors
        registry.define(reusable_name, line)
        errors.extend(_validate_fields(semantic_children, registry, context=f"type {reusable_name}"))
        return errors

    if reusable_name is not None:
        registry.require(reusable_name, line)
    return errors


def _parse_type_expression(value: str, line: int) -> tuple[str, list[_ApiError]]:
    type_name, modifiers = _split_type_and_modifiers(value.strip())
    errors: list[_ApiError] = []
    if not type_name:
        errors.append(_ApiError("type expression is missing", line))
        return "", errors
    if not _is_valid_type(type_name):
        errors.append(_ApiError(f'invalid type expression "{type_name}"', line))
    for modifier in modifiers:
        if not _MODIFIER_RE.match(modifier):
            errors.append(_ApiError(f'invalid field modifier "{modifier}"', line))
    return type_name, errors


def _split_type_and_modifiers(value: str) -> tuple[str, list[str]]:
    if value.startswith('"'):
        match = _INLINE_ENUM_RE.match(value)
        if match:
            rest = value[match.end() :].strip()
            return match.group(0), _split_modifiers(rest)
    parts = value.split(maxsplit=1)
    if not parts:
        return "", []
    return parts[0], _split_modifiers(parts[1] if len(parts) > 1 else "")


def _split_modifiers(value: str) -> list[str]:
    if not value:
        return []
    modifiers: list[str] = []
    remaining = value
    while remaining:
        if remaining.startswith("default "):
            modifiers.append(remaining)
            break
        if remaining.startswith("immutable after "):
            modifiers.append(remaining)
            break
        head, _, tail = remaining.partition(" ")
        modifiers.append(head)
        remaining = tail.strip()
    return modifiers


def _is_valid_type(value: str) -> bool:
    return value == "[]" or bool(
        _BUILTIN_TYPE_RE.match(value) or _TYPE_NAME_RE.match(value) or _INLINE_ENUM_RE.match(value)
    )


def _is_named_type(value: str) -> bool:
    return bool(_TYPE_NAME_RE.match(value)) and not _BUILTIN_TYPE_RE.match(value)


def _base_type_name(value: str) -> str:
    return value.removesuffix("[]").removesuffix("?")


def _split_section(text: str) -> tuple[str, str]:
    if ":" not in text:
        return text.strip(), ""
    name, value = text.split(":", 1)
    return name.strip(), value.strip()


def _non_note_children(node: _Node) -> list[_Node]:
    return [child for child in node.children if child.text != "notes:"]


def _message(path: Path, error: _ApiError) -> ValidationMessage:
    return ValidationMessage(
        "structured_surface_format_invalid",
        f"api structured payload invalid: {error.detail}",
        f"{path}:{error.line}",
    )
