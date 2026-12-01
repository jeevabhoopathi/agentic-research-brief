"""Append-only run trace."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class Tracer:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "trace.jsonl"
        self.events: list[dict] = []

    def event(self, kind: str, payload: dict) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "kind": kind,
            "payload": payload,
        }
        self.events.append(record)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def render_transcript(tracer: Tracer, goal: str) -> str:
    lines = [
        "# Run transcript",
        "",
        f"Goal: {goal}",
        "",
        "This file is the visible planning trace, the tool calls, and the final brief.",
        "",
    ]
    for record in tracer.events:
        kind = record["kind"]
        payload = record["payload"]
        stamp = record["ts"]
        if kind == "plan":
            lines.append(f"## Plan ({stamp})")
            lines.append("")
            if payload.get("summary"):
                lines.append(payload["summary"])
                lines.append("")
            for index, step in enumerate(payload.get("steps", []), 1):
                lines.append(f"{index}. [{step.get('tool', 'none')}] {step.get('description')}")
            lines.append("")
        elif kind == "replan":
            lines.append(f"## Replan ({stamp})")
            lines.append("")
            lines.append(payload.get("summary", ""))
            lines.append("")
        elif kind == "tool_call":
            lines.append(f"## Tool call: {payload.get('tool')} ({stamp})")
            lines.append("")
            if payload.get("why"):
                lines.append(f"Why: {payload['why']}")
                lines.append("")
            lines.append("```json")
            lines.append(json.dumps(payload.get("arguments", {}), indent=2, ensure_ascii=False))
            lines.append("```")
            lines.append("")
        elif kind == "tool_result":
            lines.append(f"## Observation ok={payload.get('ok')} ({stamp})")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(payload, indent=2, ensure_ascii=False)[:5000])
            lines.append("```")
            lines.append("")
        elif kind == "final":
            lines.append(f"## Final report ({stamp})")
            lines.append("")
            lines.append(f"**{payload.get('title', '')}**")
            lines.append("")
            lines.append(str(payload.get("summary", "")))
            lines.append("")
    text = "\n".join(lines).rstrip() + "\n"
    (tracer.directory / "transcript.md").write_text(text, encoding="utf-8")
    return text
