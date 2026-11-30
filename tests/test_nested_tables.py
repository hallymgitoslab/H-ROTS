"""Regression tests for the GuideRAG HTML table parser and full-path renderer."""

import json
import unittest

from html_table import (
    html_table_to_multiline_text,
    json_to_multiline_text,
    process_html_table_be,
)
from main import TablePreprocessRequest, preprocess_table, rows_to_multiline_text


class TablePreprocessorRegressionTests(unittest.TestCase):
    def test_three_level_nested_table_preserves_full_key_path(self):
        html = """
        <table><tr><th>학생정보</th><td>
          <table><tr><th>성적</th><td>
            <table><tr><td>과목</td><td>AI</td></tr></table>
          </td></tr></table>
        </td></tr></table>
        """
        rows = process_html_table_be(html)
        output = rows_to_multiline_text(rows)

        self.assertEqual(
            rows, [{"학생정보": [{"성적": [{"과목": "AI"}]}]}]
        )
        self.assertIn("학생정보.성적.과목: AI", output)
        self.assertEqual(output.count("학생정보.성적.과목: AI"), 1)

    def test_two_sibling_child_tables_are_not_duplicated(self):
        html = """
        <table><tr><th>정보</th><td>
          <table><tr><td>이름</td><td>홍길동</td></tr></table>
          <table><tr><td>학과</td><td>컴퓨터공학</td></tr></table>
        </td></tr></table>
        """
        rows = process_html_table_be(html)
        output = rows_to_multiline_text(rows)

        self.assertIn("정보.이름: 홍길동", output)
        self.assertIn("정보.학과: 컴퓨터공학", output)
        self.assertEqual(output.count("정보.이름: 홍길동"), 1)
        self.assertEqual(output.count("정보.학과: 컴퓨터공학"), 1)

    def test_td_only_table_preserves_nested_values_and_other_pairs(self):
        html = """
        <table><tr>
          <td>학생</td>
          <td><table><tr><th>이름</th><td>홍길동</td></tr></table></td>
          <td>학과</td><td>컴퓨터공학</td>
        </tr></table>
        """
        rows = process_html_table_be(html)
        self.assertEqual(
            rows, [{"학생": [{"이름": "홍길동"}], "학과": "컴퓨터공학"}]
        )
        output = rows_to_multiline_text(rows)
        self.assertIn("학생.이름: 홍길동", output)
        self.assertIn("학과: 컴퓨터공학", output)

    def test_full_path_renderer(self):
        rows = [{"학생정보": [{"이름": "홍길동", "성적": [{"수학": "95"}]}]}]
        output = json_to_multiline_text(json.dumps(rows, ensure_ascii=False))

        self.assertIn("학생정보.이름: 홍길동", output)
        self.assertIn("학생정보.성적.수학: 95", output)

    def test_flat_key_values_stay_on_one_line(self):
        rows = process_html_table_be(
            "<table><tr><td>학과</td><td>컴퓨터공학</td></tr></table>"
        )
        self.assertEqual(rows_to_multiline_text(rows), "학과: 컴퓨터공학")

    def test_header_paths_are_composed(self):
        html = """
        <table>
          <thead>
            <tr><th colspan="2">성적</th></tr>
            <tr><th>수학</th><th>영어</th></tr>
          </thead>
          <tbody><tr><td>95</td><td>90</td></tr></tbody>
        </table>
        """
        output = rows_to_multiline_text(process_html_table_be(html))
        self.assertIn("성적.수학: 95", output)
        self.assertIn("성적.영어: 90", output)

    def test_api_keeps_response_shape_and_full_path_output(self):
        html = """
        <table><tr><th>학생정보</th><td>
          <table><tr><td>이름</td><td>홍길동</td></tr></table>
        </td></tr></table>
        """
        result = preprocess_table(TablePreprocessRequest(html=html))

        self.assertTrue(result["ok"])
        self.assertEqual(result["row_count"], 1)
        self.assertIn("학생정보.이름: 홍길동", result["data"])

    def test_standalone_text_renderer(self):
        html = "<table><tr><td>학과</td><td>컴퓨터공학</td></tr></table>"
        self.assertIn("학과: 컴퓨터공학", html_table_to_multiline_text(html))


if __name__ == "__main__":
    unittest.main()
