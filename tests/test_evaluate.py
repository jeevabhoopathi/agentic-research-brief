import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agentic_brief.evaluate import aggregate, score_case


class EvaluateTests(unittest.TestCase):
    def test_extra_tool_lowers_precision_and_miss_lowers_recall(self):
        score = score_case(
            {"id": "both", "expected_tools": ["wiki_search", "calculator"], "expect_recovery": False},
            {"tools_used": ["wiki_search", "web_search"], "recovered": False},
        )
        self.assertEqual(score["precision"], 0.5)
        self.assertEqual(score["recall"], 0.5)
        self.assertFalse(score["passed"])

    def test_aggregate_macro_average(self):
        summary = aggregate(
            [
                {"precision": 1.0, "recall": 1.0, "passed": True},
                {"precision": 0.0, "recall": 0.5, "passed": False},
            ]
        )
        self.assertEqual(summary["macro_precision"], 0.5)
        self.assertEqual(summary["macro_recall"], 0.75)
        self.assertEqual(summary["passed"], 1)
    
    def test_wrong_final_answer_fails(self):
        case = {
            "id": "lunch-and-taxi",
            "expected_tools": ["calculator"],
            "expect_recovery": False,
            "answer_checks": {
                "required_values": ["193", "32.17"]
            },
        }

        metrics = {
            "tools_used": ["calculator"],
            "recovered": False,
        }

        report = {
            "title": "Team expenses",
            "summary": "Total is $159.67 and each person pays $26.61.",
        }

        score = score_case(case, metrics, report)

        self.assertFalse(score["answer_ok"])
        self.assertFalse(score["passed"])
        self.assertEqual(score["missing_values"], ["193", "32.17"])

    def test_correct_final_answer_passes(self):
        case = {
            "id": "lunch-and-taxi",
            "expected_tools": ["calculator"],
            "expect_recovery": False,
            "answer_checks": {
                "required_values": ["193", "32.17"]
            },
        }

        metrics = {
            "tools_used": ["calculator"],
            "recovered": False,
        }

        report = {
            "title": "Team expenses",
            "summary": "The total is $193 and each person pays $32.17.",
        }

        score = score_case(case, metrics, report)

        self.assertTrue(score["answer_ok"])
        self.assertTrue(score["passed"])


if __name__ == "__main__":
    unittest.main()
