import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agentic_brief.tools import (
    ToolRegistry,
    calculator,
    evaluate_expression,
    fetch_page,
    html_to_text,
    unwrap_duckduckgo_url,
)


class CalculatorTests(unittest.TestCase):
    def test_arithmetic(self):
        self.assertAlmostEqual(evaluate_expression("(6 * 18 + 6 * 7.5 + 40) / 6"), 193 / 6)

    def test_blocks_calls_and_attributes(self):
        with self.assertRaises(ValueError):
            evaluate_expression("__import__('os').system('echo hi')")
        with self.assertRaises(ValueError):
            evaluate_expression("(1).bit_length()")

    def test_tool_returns_result(self):
        result = calculator({"expression": "sqrt(81) + 1"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"], 10)


class SafetyTests(unittest.TestCase):
    def test_unwraps_redirect(self):
        href = "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa&rut=1"
        self.assertEqual(unwrap_duckduckgo_url(href), "https://example.com/a")

    def test_html_to_text_skips_script(self):
        text = html_to_text("<html><script>secret()</script><p>Visible fact</p></html>")
        self.assertIn("Visible fact", text)
        self.assertNotIn("secret", text)

    def test_fetch_blocks_loopback_without_using_it_as_content(self):
        result = fetch_page({"url": "http://127.0.0.1/"})
        self.assertFalse(result["ok"])
        self.assertIn("not public", result["error"])

    def test_injector_fails_once_then_allows_the_handler(self):
        registry = ToolRegistry(inject="web_search_timeout")
        first = registry.call("web_search", {"query": "python language"})
        self.assertFalse(first["ok"])
        self.assertTrue(first["induced"])
        second = registry.call("calculator", {"expression": "2+2"})
        self.assertTrue(second["ok"])
        self.assertEqual(second["result"], 4)


if __name__ == "__main__":
    unittest.main()
