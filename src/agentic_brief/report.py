"""Render the model-authored report. Wording comes from the report object."""

from __future__ import annotations

import json
from pathlib import Path


def _as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def render_markdown(report: dict) -> str:
    lines = [f"# {report.get('title') or 'Research brief'}", "", str(report.get("summary") or ""), ""]
    findings = _as_list(report.get("findings"))
    if findings:
        lines.extend(["## Findings", ""])
        for item in findings:
            if isinstance(item, dict):
                claim = item.get("claim", "")
                evidence = item.get("evidence", "")
                source = item.get("source", "")
                lines.append(f"- {claim}")
                if evidence:
                    lines.append(f"  - Evidence: {evidence}")
                if source:
                    lines.append(f"  - Source: {source}")
            else:
                lines.append(f"- {item}")
        lines.append("")
    calculations = _as_list(report.get("calculations"))
    if calculations:
        lines.extend(["## Calculations", ""])
        for item in calculations:
            if isinstance(item, dict):
                lines.append(
                    f"- `{item.get('expression', '')}` = {item.get('result', '')}. {item.get('why', '')}"
                )
            else:
                lines.append(f"- {item}")
        lines.append("")
    uncertainties = _as_list(report.get("uncertainties"))
    if uncertainties:
        lines.extend(["## Uncertainties", ""])
        for item in uncertainties:
            lines.append(f"- {item}")
        lines.append("")
    failures = _as_list(report.get("failures_and_recovery"))
    if failures:
        lines.extend(["## Failures and recovery", ""])
        for item in failures:
            lines.append(f"- {item}")
        lines.append("")
    sources = _as_list(report.get("sources"))
    if sources:
        lines.extend(["## Sources", ""])
        for item in sources:
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_report(directory: Path, report: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (directory / "report.md").write_text(render_markdown(report), encoding="utf-8")
