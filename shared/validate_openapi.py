"""Validate JSON values against the subset of OpenAPI this repo uses.

The TypeScript client has the same rules in client/src/validate.ts. The shared
contract cases fail if the two drift.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SPEC_PATH = Path(__file__).resolve().parent / "openapi.json"
CASES_PATH = Path(__file__).resolve().parent / "contract" / "cases.json"

SCHEMA_KEYS = {
    "$ref",
    "allOf",
    "type",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "enum",
    "minLength",
    "minimum",
    "maximum",
    "description",
    "title",
    "default",
    "example",
    "format",
    "nullable",
}


def load_spec(path: str | Path | None = None) -> dict[str, Any]:
    spec_path = Path(path) if path else SPEC_PATH
    return json.loads(spec_path.read_text(encoding="utf-8"))


def load_cases(path: str | Path | None = None) -> dict[str, Any]:
    cases_path = Path(path) if path else CASES_PATH
    return json.loads(cases_path.read_text(encoding="utf-8"))


def pointer(spec: dict[str, Any], ref: Any) -> Any:
    if not isinstance(ref, str) or not ref.startswith("#/"):
        raise ValueError(f"unsupported ref {ref}")
    node = spec
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        node = node[part]
    return node


def follow(spec: dict[str, Any], node: Any) -> Any:
    seen = 0
    while isinstance(node, dict) and "$ref" in node:
        node = pointer(spec, node["$ref"])
        seen += 1
        if seen > 20:
            raise ValueError("ref is too deep")
    return node


def check_keywords(schema: dict[str, Any]) -> None:
    for key in schema:
        if key not in SCHEMA_KEYS:
            raise ValueError(f"unsupported schema keyword {key}")
    if "additionalProperties" in schema and schema["additionalProperties"] is not False:
        raise ValueError("additionalProperties must be false")
    if "type" in schema and schema["type"] not in (
        "object",
        "array",
        "string",
        "integer",
        "number",
        "boolean",
    ):
        raise ValueError(f"unsupported type {schema['type']}")


def enum_match(value: Any, choices: list[Any]) -> bool:
    for item in choices:
        if type(value) is type(item) and value == item:
            return True
    return False


def check_type(expected: str, value: Any, path: str) -> list[str]:
    if expected == "object":
        ok = isinstance(value, dict)
    elif expected == "array":
        ok = isinstance(value, list)
    elif expected == "string":
        ok = isinstance(value, str)
    elif expected == "boolean":
        ok = isinstance(value, bool)
    elif expected == "integer":
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif expected == "number":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    else:
        raise ValueError(f"unsupported type {expected}")
    if ok:
        return []
    return [f"{path} must be {article(expected)} {expected}"]


def article(word: str) -> str:
    return "an" if word[:1] in "aeiou" else "a"


def validate_instance(
    spec: dict[str, Any], schema: Any, value: Any, path: str = "$"
) -> list[str]:
    schema = follow(spec, schema)
    if not isinstance(schema, dict):
        raise ValueError("schema is not an object")
    check_keywords(schema)
    errors = []
    if "allOf" in schema:
        for sub in schema["allOf"]:
            errors.extend(validate_instance(spec, sub, value, path))
    expected = schema.get("type")
    if value is None and schema.get("nullable") is True:
        return errors
    if expected is not None:
        type_errors = check_type(expected, value, path)
        if type_errors:
            return errors + type_errors
    if "enum" in schema and not enum_match(value, schema["enum"]):
        errors.append(f"{path} is not an allowed value")
    if (
        expected == "string"
        and "minLength" in schema
        and len(value) < schema["minLength"]
    ):
        errors.append(f"{path} is too short")
    if expected in ("integer", "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path} is too small")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path} is too large")
    if expected == "object":
        properties = schema.get("properties", {})
        if schema.get("additionalProperties", None) is False:
            for key in value:
                if key not in properties:
                    errors.append(f"{path}.{key} is not allowed")
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}.{key} is required")
        for key, sub in properties.items():
            if key in value:
                errors.extend(validate_instance(spec, sub, value[key], f"{path}.{key}"))
    if expected == "array":
        for index, item in enumerate(value):
            errors.extend(
                validate_instance(spec, schema["items"], item, f"{path}[{index}]")
            )
    return errors


def operation(spec: dict[str, Any], path: str, method: str) -> dict[str, Any]:
    return spec["paths"][path][method.lower()]


def validate_request(
    spec: dict[str, Any], path: str, method: str, body: Any
) -> list[str]:
    try:
        op = operation(spec, path, method)
    except KeyError:
        return [f"{method} {path} is not in the OpenAPI document"]
    request = op.get("requestBody")
    if request is None:
        if body in (None, {}):
            return []
        return ["request body is not allowed"]
    request = follow(spec, request)
    schema = request["content"]["application/json"]["schema"]
    if body is None:
        body = {}
    return validate_instance(spec, schema, body, "$")


def validate_response(
    spec: dict[str, Any], path: str, method: str, status: int | str, body: Any
) -> list[str]:
    try:
        op = operation(spec, path, method)
    except KeyError:
        return [f"{method} {path} is not in the OpenAPI document"]
    responses = op["responses"]
    key = str(status)
    if key not in responses:
        return [f"response status {status} is not in the OpenAPI document"]
    response = follow(spec, responses[key])
    content = response["content"]
    if "application/json" not in content:
        if isinstance(body, (bytes, str)):
            return []
        return [f"{method} {path} {key} answers the bytes of a file, not JSON"]
    return validate_instance(spec, content["application/json"]["schema"], body, "$")
