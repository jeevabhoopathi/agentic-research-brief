"""Parse the model's action JSON. This module checks shape, not the goal."""

from __future__ import annotations

import json

ACTIONS = ("plan", "tool", "final")
REPORT_KEYS = (
    "title",
    "summary",
    "findings",
    "calculations",
    "uncertainties",
    "failures_and_recovery",
    "sources",
)


class SchemaError(ValueError):
    pass


def extract_json_object(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise SchemaError("no JSON object found")
    depth = 0
    in_string = False
    escaped = False
    for index, char in enumerate(text[start:], start):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    value = json.loads(text[start : index + 1])
                except json.JSONDecodeError as exc:
                    raise SchemaError(f"invalid JSON: {exc.msg}") from exc
                if not isinstance(value, dict):
                    raise SchemaError("top-level JSON value must be an object")
                return value
    raise SchemaError("unterminated JSON object")


def parse_action(text: str) -> dict:
    obj = extract_json_object(text)
    action = obj.get("action")
    tool_names = ("web_search", "wiki_search", "fetch_page", "calculator")
    if action in tool_names:
        obj = {**obj, "tool": action, "action": "tool"}
        action = "tool"
    if action not in ACTIONS:
        raise SchemaError(f"unknown action {action!r}")
    if action == "plan":
        steps = obj.get("steps")
        if not isinstance(steps, list) or not steps:
            raise SchemaError("plan.steps must be a non-empty list")
        cleaned = []
        for step in steps:
            if not isinstance(step, dict):
                raise SchemaError("each plan step must be an object")
            description = str(step.get("description", "")).strip()
            if not description:
                raise SchemaError("each plan step needs a description")
            cleaned.append(
                {
                    "id": str(step.get("id", len(cleaned) + 1)),
                    "description": description,
                    "tool": str(step.get("tool", "none")),
                }
            )
        return {"action": "plan", "summary": str(obj.get("summary", "")).strip(), "steps": cleaned}
    if action == "tool":
        name = obj.get("tool")
        if not isinstance(name, str) or not name.strip():
            raise SchemaError("tool name is required")
        arguments = obj.get("arguments", {})
        if not isinstance(arguments, dict):
            raise SchemaError("arguments must be an object")
        return {
            "action": "tool",
            "tool": name.strip(),
            "arguments": arguments,
            "why": str(obj.get("why", "")).strip(),
        }
    report = obj.get("report")
    if not isinstance(report, dict):
        raise SchemaError("final.report must be an object")
    return {"action": "final", "report": report}


def normalize_report(report: dict) -> dict:
    """Fill missing report keys with empty values. Does not invent claims."""
    normalized = {
        "title": "Research brief",
        "summary": "",
        "findings": [],
        "calculations": [],
        "uncertainties": [],
        "failures_and_recovery": [],
        "sources": [],
    }
    for key in REPORT_KEYS:
        if key in report and report[key] is not None:
            normalized[key] = report[key]
    return normalized
