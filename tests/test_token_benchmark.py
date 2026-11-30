"""Tests for the Markdown vs Full-Path benchmark (tiktoken not required)."""

import unittest

from experiments.compare_markdown_tokens import (
    DEFAULT_CASES,
    benchmark_case,
    html_to_markdown,
    load_cases,
    summarize,
)
from html_table import html_table_to_multiline_text


class CharacterEncoder:
    """Deterministic test encoder; NOT used for published token counts."""

    def encode(self, text):
        return list(text)


class TokenBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases(DEFAULT_CASES)
        cls.by_id = {case["id"]: case for case in cls.cases}

    def test_fixture_ids_are_unique(self):
        self.assertEqual(len(self.cases), 10)
        self.assertEqual(len(self.by_id), len(self.cases))

    def test_all_fixtures_preserve_annotated_values(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                markdown = html_to_markdown(case["html"])
                fullpath = html_table_to_multiline_text(case["html"])
                for value in case["expected_values"]:
                    self.assertIn(value, markdown)
                    self.assertIn(value, fullpath)

    def test_blank_corner_has_two_axis_full_path(self):
        text = html_table_to_multiline_text(
            self.by_id["blank_corner_row_headers"]["html"]
        )
        self.assertIn("매출.Q1: 100", text)
        self.assertIn("영업이익.Q2: 40", text)

    def test_multilevel_header_full_path(self):
        text = html_table_to_multiline_text(
            self.by_id["multi_level_headers"]["html"]
        )
        self.assertIn("매출.2026년.Q1: 100", text)

    def test_rowspan_expands_in_markdown(self):
        markdown = html_to_markdown(self.by_id["rowspan_department"]["html"])
        self.assertIn("| 개발 | 민수 | 500 |", markdown)
        self.assertIn("| 개발 | 지수 | 520 |", markdown)

    def test_colspan_expands_in_markdown(self):
        markdown = html_to_markdown(self.by_id["multi_level_headers"]["html"])
        self.assertIn("|  | 2026년 | 2026년 |", markdown)

    def test_markdown_not_confused_by_nested_rows(self):
        markdown = html_to_markdown(self.by_id["nested_table"]["html"])
        self.assertEqual(len(markdown.splitlines()), 3)

    def test_benchmark_counts_and_sign_are_consistent(self):
        case = self.by_id["blank_corner_row_headers"]
        row = benchmark_case(case, CharacterEncoder(), "characters_test_only")
        self.assertEqual(row["markdown_tokens"], len(row["markdown_output"]))
        self.assertEqual(row["fullpath_tokens"], len(row["fullpath_output"]))
        self.assertEqual(
            row["saved_tokens"],
            row["markdown_tokens"] - row["fullpath_tokens"],
        )
        self.assertEqual(row["fullpath_value_hits"], len(case["expected_values"]))
        summary = summarize([row])[0]
        self.assertEqual(summary["cases"], 1)
        self.assertEqual(summary["markdown_tokens"], row["markdown_tokens"])

    def test_unnannotated_fixture_keeps_value_metric_separate(self):
        case = {"id": "ad_hoc", "category": "external_html",
                "html": "<table><tr><th>A</th></tr></table>", "expected_values": []}
        row = benchmark_case(case, CharacterEncoder(), "characters_test_only")
        self.assertEqual(row["expected_value_count"], 0)
        self.assertEqual(summarize([row])[0]["annotated_cases"], 0)


if __name__ == "__main__":
    unittest.main()
