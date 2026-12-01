"""Score traces against hand-labeled cases.

Labels live in evals/cases.json and are written before the run.
Precision treats a tool call as relevant when its name is in the case's
required set. Recall is the share of required tools used at least once.
Recovery is separate: after an induced failure, a later tool call must succeed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path


def load_cases(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError(f"{path} must be a non-empty list of cases")
    for case in data:
        if not case.get("id") or not case.get("goal"):
            raise ValueError("each case needs an id and a goal")
        if not isinstance(case.get("expected_tools"), list):
            raise ValueError(f"case {case['id']} needs expected_tools")
    return data



def score_case(case: dict, metrics: dict, report: dict | None = None) -> dict:
    expected = set(case["expected_tools"])
    used = list(metrics.get("tools_used") or [])
    used_set = set(used)

    relevant_calls = sum(1 for name in used if name in expected)
    precision = (relevant_calls / len(used)) if used else (1.0 if not expected else 0.0)
    recall = (len(expected & used_set) / len(expected)) if expected else 1.0

    recovery_required = bool(case.get("expect_recovery"))
    recovery_ok = (not recovery_required) or bool(metrics.get("recovered"))

    # Check required values in the final answer.
    answer_checks = case.get("answer_checks", {})
    required_values = answer_checks.get("required_values", [])

    report = report or {}
    answer_text = f"{report.get('title', '')} {report.get('summary', '')}"

    missing_values = [
        value for value in required_values
        if str(value) not in answer_text
    ]

    answer_ok = not missing_values

    return {
        "id": case["id"],
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "recovery_required": recovery_required,
        "recovery_ok": recovery_ok,
        "answer_ok": answer_ok,
        "required_values": required_values,
        "missing_values": missing_values,
        "expected_tools": sorted(expected),
        "tools_used": used,
        "passed": (
            precision > 0
            and recall == 1.0
            and recovery_ok
            and answer_ok
        ),
    }

def aggregate(scores: list[dict]) -> dict:
    if not scores:
        return {"cases": 0, "macro_precision": 0.0, "macro_recall": 0.0, "passed": 0}
    return {
        "cases": len(scores),
        "macro_precision": round(sum(item["precision"] for item in scores) / len(scores), 3),
        "macro_recall": round(sum(item["recall"] for item in scores) / len(scores), 3),
        "passed": sum(1 for item in scores if item["passed"]),
    }
