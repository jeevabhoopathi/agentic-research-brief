"""Command line entry points."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from agentic_brief.agent import Agent, AgentError
from agentic_brief.evaluate import aggregate, load_cases, score_case
from agentic_brief.llm import LLM, LLMConfig, LLMError, load_dotenv
from agentic_brief.monitor import collect_runs, write_monitoring
from agentic_brief.report import write_report
from agentic_brief.trace import Tracer, render_transcript
from agentic_brief.tools import ToolRegistry

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agentic-brief",
        description="Plan a goal, call tools, recover from a failed tool, and write a brief.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run one natural-language goal.")
    run.add_argument("goal", nargs="?", help="Goal text. Quote it.")
    run.add_argument("--goal-file", type=Path, help="Read the goal from a text file.")
    run.add_argument("--max-steps", type=int, default=8)
    run.add_argument(
        "--inject-failure",
        default="none",
        choices=["none", "web_search_timeout", "fetch_bad_response"],
        help="Fail one tool call on purpose so the transcript shows recovery.",
    )
    run.add_argument("--out", type=Path, default=ROOT / "runs")

    evaluate = sub.add_parser("eval", help="Run the labeled cases and write the monitoring report.")
    evaluate.add_argument("--cases", type=Path, default=ROOT / "evals" / "cases.json")
    evaluate.add_argument("--out", type=Path, default=ROOT / "runs")
    evaluate.add_argument("--max-steps", type=int, default=8)
    evaluate.add_argument(
        "--copy-samples",
        action="store_true",
        help="Copy each case transcript into samples/ for the submission upload.",
    )

    sub.add_parser("monitor", help="Rebuild the monitoring report from saved runs.")
    args = parser.parse_args(argv)

    load_dotenv(ROOT / ".env")
    load_dotenv(Path.cwd() / ".env")

    try:
        if args.command == "run":
            return cmd_run(args)
        if args.command == "eval":
            return cmd_eval(args)
        return cmd_monitor()
    except (LLMError, AgentError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def cmd_run(args) -> int:
    goal = _goal_text(args.goal, args.goal_file)
    run_dir = _new_run_dir(args.out, "run")
    result = _execute(goal, run_dir, args.inject_failure, args.max_steps)
    _safe_print(f"\nSaved: {run_dir}")
    _safe_print(f"Report: {run_dir / 'report.md'}")
    _safe_print(f"Transcript: {run_dir / 'transcript.md'}")
    _safe_print(json.dumps(result["metrics"], indent=2))
    return 0


def cmd_eval(args) -> int:
    cases = load_cases(args.cases)
    scores = []
    labeled = []
    for case in cases:
        run_dir = _new_run_dir(args.out, case["id"])
        _safe_print(f"\n########## {case['id']} ##########")
        result = _execute(case["goal"], run_dir, case.get("inject_failure") or "none", args.max_steps)
        score = score_case(case, result["metrics"], result["report"])
        scores.append(score)
        (run_dir / "score.json").write_text(json.dumps(score, indent=2) + "\n", encoding="utf-8")
        labeled.append(
            {
                "label_source": "evals/cases.json",
                "label_written_before_run": True,
                "case": case,
                "metrics": result["metrics"],
                "score": score,
                "transcript": str(run_dir / "transcript.md"),
                "trace": str(run_dir / "trace.jsonl"),
            }
        )
        if args.copy_samples:
            _copy_sample(run_dir, ROOT / "samples" / case["id"])
    summary = aggregate(scores)
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    (artifacts / "labeled_traces.json").write_text(
        json.dumps({"aggregate": summary, "cases": labeled}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (artifacts / "eval_scores.json").write_text(
        json.dumps({"aggregate": summary, "scores": scores}, indent=2) + "\n",
        encoding="utf-8",
    )
    write_monitoring(artifacts, collect_runs(args.out), scores, summary)
    _safe_print("\n=== EVAL ===")
    _safe_print(json.dumps(summary, indent=2))
    _safe_print(f"Monitoring report: {artifacts / 'monitoring_report.md'}")
    return 0 if summary["passed"] == summary["cases"] else 2


def cmd_monitor() -> int:
    runs = collect_runs(ROOT / "runs")
    scores_path = ROOT / "artifacts" / "eval_scores.json"
    scores = None
    summary = None
    if scores_path.is_file():
        saved = json.loads(scores_path.read_text(encoding="utf-8"))
        scores = saved.get("scores")
        summary = saved.get("aggregate")
    write_monitoring(ROOT / "artifacts", runs, scores, summary)
    _safe_print(f"Wrote {ROOT / 'artifacts' / 'monitoring_report.md'}")
    return 0


def _execute(goal: str, run_dir: Path, inject: str, max_steps: int) -> dict:
    config = LLMConfig.from_env()
    agent = Agent(
        LLM(config),
        ToolRegistry(inject=inject),
        Tracer(run_dir),
        max_steps=max_steps,
        on_event=_print_event,
    )
    result = agent.run(goal)
    write_report(run_dir, result["report"])
    (run_dir / "metrics.json").write_text(
        json.dumps(result["metrics"], indent=2) + "\n",
        encoding="utf-8",
    )
    render_transcript(agent.tracer, goal)
    return result


def _goal_text(goal: str | None, goal_file: Path | None) -> str:
    if goal_file is not None:
        text = goal_file.read_text(encoding="utf-8").strip()
    else:
        text = (goal or "").strip()
    if not text:
        raise ValueError("Pass a goal or --goal-file.")
    return text


def _new_run_dir(root: Path, slug: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe = "".join(char if char.isalnum() or char in "-_" else "-" for char in slug)[:40]
    path = root / f"{stamp}-{safe}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _copy_sample(run_dir: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("transcript.md", "trace.jsonl", "report.md", "report.json", "metrics.json", "score.json"):
        source = run_dir / name
        if source.is_file():
            shutil.copy2(source, dest / name)


def _print_event(kind: str, payload: dict) -> None:
    if kind == "plan":
        _safe_print("\n=== PLAN ===")
        if payload.get("summary"):
            _safe_print(payload["summary"])
        for index, step in enumerate(payload.get("steps", []), 1):
            _safe_print(f"{index}. [{step.get('tool', 'none')}] {step.get('description')}")
    elif kind == "replan":
        _safe_print("\n=== REPLAN ===")
        _safe_print(payload.get("summary", ""))
    elif kind == "tool_call":
        _safe_print(f"\n=== TOOL {payload.get('tool')} ===")
        if payload.get("why"):
            _safe_print(f"why: {payload['why']}")
        _safe_print("arguments: " + json.dumps(payload.get("arguments", {}), ensure_ascii=False))
    elif kind == "tool_result":
        _safe_print(f"--- observation ok={payload.get('ok')} induced={payload.get('induced', False)} ---")
        _safe_print(json.dumps(payload, ensure_ascii=False)[:1500])
    elif kind == "final":
        _safe_print("\n=== FINAL ===")
        _safe_print(str(payload.get("title", "")))
        _safe_print(str(payload.get("summary", "")))


def _safe_print(text: str) -> None:
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))
