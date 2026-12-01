"""Plan, act, observe, and stop.

The model chooses the plan, the tool arguments, and the final wording.
This module only checks JSON shape, dispatches tools, and keeps the trace.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from agentic_brief.prompts import SYSTEM_PROMPT
from agentic_brief.schema import SchemaError, normalize_report, parse_action
from agentic_brief.trace import Tracer

EventCallback = Callable[[str, dict], None]

FORMAT_REPAIR = (
    "That reply was not a usable action. Reply with one JSON object only. "
    "The action field must be plan, tool, or final."
)


class AgentError(RuntimeError):
    pass


class Agent:
    def __init__(
        self,
        llm: Any,
        tools: Any,
        tracer: Tracer,
        *,
        max_steps: int = 8,
        on_event: EventCallback | None = None,
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.tracer = tracer
        self.max_steps = max_steps
        self.on_event = on_event

    def run(self, goal: str) -> dict:
        started = time.perf_counter()
        messages: list[dict[str, str]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Goal:\n{goal.strip()}"},
        ]
        self.tracer.event("goal", {"goal": goal.strip()})
        plan = self._complete_action(messages, expected="plan")
        self._record("plan", plan)
        messages.append({"role": "assistant", "content": json.dumps(plan)})
        messages.append(
            {
                "role": "user",
                "content": (
                    "The plan is recorded and has not been executed. "
                    "Take the next action: call one tool, or return final only if "
                    "the goal needs no external evidence."
                ),
            }
        )

        tool_calls = 0
        errors = 0
        induced = 0
        saw_failure = False
        recovered = False
        tools_used: list[str] = []
        finished: dict | None = None
        schema_repairs = 0
        iterations = 0
        max_iterations = self.max_steps + 6

        while tool_calls < self.max_steps and iterations < max_iterations:
            iterations += 1
            action = self._complete_action(messages, expected=None)
            if action["action"] == "plan":
                self._record("replan", action)
                messages.append({"role": "assistant", "content": json.dumps(action)})
                messages.append(
                    {
                        "role": "user",
                        "content": "Replan recorded. Call a tool or return the final report.",
                    }
                )
                continue
            if action["action"] == "tool":
                self._record("tool_call", action)
                result = self.tools.call(action["tool"], action["arguments"])
                tool_calls += 1
                tools_used.append(action["tool"])
                if result.get("ok"):
                    if saw_failure:
                        recovered = True
                else:
                    errors += 1
                    saw_failure = True
                    if result.get("induced"):
                        induced += 1
                self._record("tool_result", result)
                messages.append({"role": "assistant", "content": json.dumps(action)})
                messages.append(
                    {
                        "role": "user",
                        "content": "Observation:\n" + json.dumps(result, ensure_ascii=False)[:6000],
                    }
                )
                continue
            report = action["report"]
            missing = [key for key in ("title", "summary", "findings", "sources") if key not in report]
            if missing and schema_repairs < 2:
                schema_repairs += 1
                messages.append({"role": "assistant", "content": json.dumps(action)})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "The final report is missing "
                            + ", ".join(missing)
                            + ". Return the full final action again, including empty lists where you have nothing to add."
                        ),
                    }
                )
                continue
            finished = normalize_report(report)
            break

        if finished is None:
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "The step budget is exhausted. Return a final report now. "
                        "Put unfinished work in uncertainties and tool errors in failures_and_recovery."
                    ),
                }
            )
            try:
                action = self._complete_action(messages, expected="final")
                finished = normalize_report(action["report"])
            except AgentError:
                finished = normalize_report(
                    {
                        "title": "Incomplete run",
                        "summary": "The model did not return a valid final report before the step budget ended.",
                        "uncertainties": ["Final synthesis was not produced."],
                        "failures_and_recovery": ["See the trace for tool errors."],
                    }
                )

        self._record("final", finished)
        metrics = {
            "goal": goal.strip(),
            "model": getattr(self.llm, "model_name", "unspecified"),
            "tools_used": tools_used,
            "tool_calls": tool_calls,
            "tool_errors": errors,
            "induced_failures": induced,
            "recovered": recovered,
            "finished": True,
            "latency_s": round(time.perf_counter() - started, 3),
        }
        self.tracer.event("metrics", metrics)
        return {"report": finished, "metrics": metrics}

    def _record(self, kind: str, payload: dict) -> None:
        self.tracer.event(kind, payload)
        if self.on_event is not None:
            self.on_event(kind, payload)

    def _complete_action(self, messages: list[dict[str, str]], expected: str | None) -> dict:
        last_error = "model did not return a valid action"
        for _ in range(3):
            raw = self.llm.complete(messages)
            self.tracer.event("llm_reply", {"text": raw[:4000]})
            try:
                action = parse_action(raw)
            except SchemaError as exc:
                last_error = str(exc)
                messages.append({"role": "assistant", "content": raw[:2000]})
                messages.append({"role": "user", "content": f"{FORMAT_REPAIR} Problem: {last_error}"})
                continue
            if expected is not None and action["action"] != expected:
                messages.append({"role": "assistant", "content": json.dumps(action)})
                messages.append(
                    {
                        "role": "user",
                        "content": f"The next action must be {expected}. Reply with that JSON object only.",
                    }
                )
                continue
            return action
        raise AgentError(last_error)
