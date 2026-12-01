import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agentic_brief.schema import SchemaError, normalize_report, parse_action


class SchemaTests(unittest.TestCase):
    def test_parses_fenced_plan(self):
        raw = """```json
        {"action":"plan","summary":"look it up","steps":[{"id":"1","description":"search","tool":"web_search"}]}
        ```"""
        action = parse_action(raw)
        self.assertEqual(action["action"], "plan")
        self.assertEqual(action["steps"][0]["tool"], "web_search")

    def test_rejects_unknown_action(self):
        with self.assertRaises(SchemaError):
            parse_action('{"action":"chat","message":"hi"}')

    def test_tool_defaults_arguments(self):
        action = parse_action('{"action":"tool","tool":"calculator","why":"add"}')
        self.assertEqual(action["arguments"], {})

    def test_normalize_does_not_invent_findings(self):
        report = normalize_report({"summary": "Only a summary."})
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["summary"], "Only a summary.")


if __name__ == "__main__":
    unittest.main()
