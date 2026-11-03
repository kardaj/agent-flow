"""Small JSON-schema vocabulary and validation shared by structured reviews."""

from __future__ import annotations

from typing import Any


def object_schema(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def array_schema(item: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": item}


def enum_schema(*values: str) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


TEXT = {"type": "string"}
TEXTS = array_schema(TEXT)


class ReportViolations(ValueError):
    """A delivered report that breaks its contract, with every violation located."""

    def __init__(self, label: str, violations: list[str]) -> None:
        super().__init__(f"{label} violates its contract:\n" + "\n".join(f"- {violation}" for violation in violations))
        self.violations = violations


def validate_report_schema(value: Any, schema: dict[str, Any], *, label: str) -> None:
    try:
        validate_schema(value, schema, "report", label=label)
    except ValueError as exc:
        raise ReportViolations(label, [str(exc)]) from exc


def validate_schema(value: Any, schema: dict[str, Any], location: str, *, label: str = "review report") -> None:
    kind = schema["type"]
    valid = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "null": value is None,
    }
    kinds = kind if isinstance(kind, list) else [kind]
    if not any(valid[item] for item in kinds) or ("enum" in schema and value not in schema["enum"]):
        raise ValueError(f"invalid {label} field: {location}")
    if kind == "object":
        if set(value) != set(schema["properties"]):
            raise ValueError(f"missing or unexpected {label} fields: {location}")
        for name, field in schema["properties"].items():
            validate_schema(value[name], field, f"{location}.{name}", label=label)
    elif kind == "array":
        for index, item in enumerate(value):
            validate_schema(item, schema["items"], f"{location}[{index}]", label=label)
