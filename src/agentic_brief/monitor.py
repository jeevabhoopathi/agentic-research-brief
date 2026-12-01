"""Build a small monitoring report from saved run directories."""

from __future__ import annotations

import json
from pathlib import Path


def load_run(directory: Path) -> dict | None:
    metrics_path = directory / "metrics.json"
    if not metrics_path.is_file():
        return None
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics["run_dir"] = str(directory)
    return metrics


def collect_runs(root: Path) -> list[dict]:
    if not root.is_dir():
        return []
    runs = []
    for child in sorted(path for path in root.iterdir() if path.is_dir()):
        loaded = load_run(child)
        if loaded is not None:
            runs.append(loaded)
    return runs


def summarize(runs: list[dict]) -> dict:
    if not runs:
        return {
            "runs": 0,
            "tool_calls": 0,
            "tool_errors": 0,
            "error_rate": 0.0,
            "induced_failures": 0,
            "recovered": 0,
            "mean_latency_s": 0.0,
        }
    calls = sum(int(item.get("tool_calls") or 0) for item in runs)
    errors = sum(int(item.get("tool_errors") or 0) for item in runs)
    return {
        "runs": len(runs),
        "tool_calls": calls,
        "tool_errors": errors,
        "error_rate": round(errors / calls, 3) if calls else 0.0,
        "induced_failures": sum(int(item.get("induced_failures") or 0) for item in runs),
        "recovered": sum(1 for item in runs if item.get("recovered")),
        "mean_latency_s": round(sum(float(item.get("latency_s") or 0) for item in runs) / len(runs), 3),
    }


def render_markdown(runs: list[dict], scores: list[dict] | None = None, aggregate: dict | None = None) -> str:
    summary = summarize(runs)
    lines = [
        "# Monitoring report",
        "",
        "Figures below come from trace files on disk. They are not typed in by hand.",
        "",
        "## Run health",
        "",
        f"- Runs: {summary['runs']}",
        f"- Tool calls: {summary['tool_calls']}",
        f"- Tool errors: {summary['tool_errors']}",
        f"- Tool error rate: {summary['error_rate']}",
        f"- Induced failures: {summary['induced_failures']}",
        f"- Runs that recovered after a failure: {summary['recovered']}",
        f"- Mean latency (seconds): {summary['mean_latency_s']}",
        "",
        "## Runs",
        "",
        "| Run | Model | Tool calls | Errors | Induced | Recovered | Latency (s) |",
        "| --- | --- | ---: | ---: | ---: | --- | ---: |",
    ]
    if not runs:
        lines.append("| — | — | 0 | 0 | 0 | — | 0 |")
    for item in runs:
        lines.append(
            "| {run} | {model} | {calls} | {errors} | {induced} | {recovered} | {latency} |".format(
                run=Path(item["run_dir"]).name,
                model=item.get("model", ""),
                calls=item.get("tool_calls", 0),
                errors=item.get("tool_errors", 0),
                induced=item.get("induced_failures", 0),
                recovered=item.get("recovered", False),
                latency=item.get("latency_s", 0),
            )
        )
    lines.extend(["", "## Tool selection against hand labels", ""])
    if aggregate:
        lines.append(
            f"Macro precision {aggregate['macro_precision']}, "
            f"macro recall {aggregate['macro_recall']}, "
            f"passed {aggregate['passed']} of {aggregate['cases']}."
        )
        lines.append("")
        if scores:
            lines.extend(
                [
                    "| Case | Precision | Recall | Answer check | Missing values | Recovery required | Recovery ok | Passed |",
                    "| --- | ---: | ---: | --- | --- | --- | --- | --- |",
                ]
            )
            for item in scores:
                answer_ok = item.get("answer_ok", "Not recorded")
                missing = ", ".join(
                    str(value) for value in item.get("missing_values", [])
                ) or "None"

                lines.append(
                    f"| {item['id']} | {item['precision']} | {item['recall']} | "
                    f"{answer_ok} | {missing} | "
                    f"{item['recovery_required']} | {item['recovery_ok']} | {item['passed']} |"
                )
            lines.append("")
    else:
        lines.append("No labeled eval has been written yet. Run `python -m agentic_brief eval`.")
        lines.append("")
    lines.extend(
        [
            "## How to read precision and recall",
            "",
            "A tool call counts as relevant when its name is in that case's `expected_tools` list. "
            "Precision is relevant calls divided by all calls in the run. "
            "Recall is the fraction of expected tool names that appear at least once. "
            "Extra tools lower precision. A missed required tool lowers recall. "
            "Recovery is not folded into those two numbers: `recovery_ok` is true when a case that "
            "demands recovery has a successful tool call after an earlier failure.",
            "",
            "These scores measure tool selection against a label written before the run. "
            "They do not measure whether every sentence in the brief is factually correct.",
            "",
        ]
    )
    return "\n".join(lines)


def render_html(markdown_text: str) -> str:
    escaped = (
        markdown_text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>Monitoring report</title>"
        "<style>body{font-family:Segoe UI,sans-serif;margin:2rem;line-height:1.45;"
        "color:#0f172a;background:#f8fafc}pre{white-space:pre-wrap;background:#fff;"
        "border:1px solid #e2e8f0;padding:1rem;border-radius:8px}</style></head>"
        f"<body><pre>{escaped}</pre></body></html>\n"
    )


def write_monitoring(directory: Path, runs: list[dict], scores: list[dict] | None, aggregate: dict | None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    text = render_markdown(runs, scores, aggregate)
    (directory / "monitoring_report.md").write_text(text, encoding="utf-8")
    (directory / "monitoring_report.html").write_text(render_html(text), encoding="utf-8")
    payload = {"summary": summarize(runs), "runs": runs, "scores": scores or [], "aggregate": aggregate}
    (directory / "monitoring_report.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
