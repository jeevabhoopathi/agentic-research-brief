import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agentic_brief.agent import Agent
from agentic_brief.evaluate import score_case
from agentic_brief.trace import Tracer


class ScriptedModel:
    """Test double. The product CLI never uses this class."""

    model_name = "scripted-test-double"

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)

    def complete(self, messages):
        if not self.replies:
            raise AssertionError("scripted model ran out of replies")
        return self.replies.pop(0)


class FlakyTools:
    def __init__(self) -> None:
        self.calls = []

    def call(self, name, arguments):
        self.calls.append((name, arguments))
        if len(self.calls) == 1:
            return {"ok": False, "tool": name, "induced": True, "error": "timeout"}
        return {
            "ok": True,
            "tool": name,
            "results": [{"title": "Python", "url": "https://example.com/python", "extract": "First released in 1991."}],
        }


class AgentLoopTests(unittest.TestCase):
    def test_plan_is_recorded_before_any_tool_and_failure_can_be_recovered(self):
        plan = json.dumps(
            {
                "action": "plan",
                "summary": "Search, and switch sources if search fails.",
                "steps": [
                    {"id": "1", "description": "Search for Python's first release.", "tool": "web_search"},
                    {"id": "2", "description": "If search fails, read Wikipedia.", "tool": "wiki_search"},
                ],
            }
        )
        search = json.dumps(
            {
                "action": "tool",
                "tool": "web_search",
                "arguments": {"query": "Python programming language first released"},
                "why": "Need the release year from a public page.",
            }
        )
        wiki = json.dumps(
            {
                "action": "tool",
                "tool": "wiki_search",
                "arguments": {"query": "Python programming language"},
                "why": "Search timed out, so try Wikipedia.",
            }
        )
        final = json.dumps(
            {
                "action": "final",
                "report": {
                    "title": "Python",
                    "summary": "Wikipedia's lead says the language was first released in 1991.",
                    "findings": [
                        {
                            "claim": "Python was first released in 1991.",
                            "evidence": "First released in 1991.",
                            "source": "https://example.com/python",
                        }
                    ],
                    "calculations": [],
                    "uncertainties": [],
                    "failures_and_recovery": ["web_search timed out; wiki_search succeeded."],
                    "sources": ["https://example.com/python"],
                },
            }
        )
        tools = FlakyTools()
        with tempfile.TemporaryDirectory() as tmp:
            tracer = Tracer(Path(tmp))
            agent = Agent(ScriptedModel([plan, search, wiki, final]), tools, tracer, max_steps=4)
            result = agent.run("When was Python first released?")
        kinds = [event["kind"] for event in tracer.events]
        self.assertLess(kinds.index("plan"), kinds.index("tool_call"))
        self.assertEqual([name for name, _args in tools.calls], ["web_search", "wiki_search"])
        self.assertTrue(result["metrics"]["recovered"])
        self.assertEqual(result["report"]["findings"][0]["claim"], "Python was first released in 1991.")
        score = score_case(
            {"id": "recovery", "expected_tools": ["web_search"], "expect_recovery": True},
            result["metrics"],
        )
        self.assertTrue(score["recovery_ok"])
        self.assertEqual(score["recall"], 1.0)

    def test_repairs_non_json_before_acting(self):
        plan = json.dumps(
            {
                "action": "plan",
                "summary": "Add the numbers.",
                "steps": [{"id": "1", "description": "Add", "tool": "calculator"}],
            }
        )
        final = json.dumps(
            {
                "action": "final",
                "report": {
                    "title": "Sum",
                    "summary": "No tool was required by this scripted finish.",
                    "findings": [],
                    "sources": [],
                },
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            tracer = Tracer(Path(tmp))
            agent = Agent(ScriptedModel(["not json at all", plan, final]), _NoTools(), tracer)
            result = agent.run("Say the plan only.")
        self.assertEqual(result["metrics"]["tool_calls"], 0)
        self.assertIn("llm_reply", [event["kind"] for event in tracer.events])


class _NoTools:
    def call(self, name, arguments):
        raise AssertionError("no tool should run")


if __name__ == "__main__":
    unittest.main()
