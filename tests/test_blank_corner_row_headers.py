"""Regression tests for explicit row headers beneath an empty corner header."""

import unittest

from html_table import html_table_to_multiline_text, process_html_table_be


class BlankCornerRowHeaderTests(unittest.TestCase):
    def test_inferred_header_uses_row_label_as_key_prefix(self):
        html = """
        <table>
          <tr><th></th><th>Q1</th><th>Q2</th></tr>
          <tr><th>매출</th><td>100</td><td>120</td></tr>
          <tr><th>영업이익</th><td>30</td><td>40</td></tr>
        </table>
        """
        expected = [
            {"매출.Q1": "100", "매출.Q2": "120"},
            {"영업이익.Q1": "30", "영업이익.Q2": "40"},
        ]
        self.assertEqual(process_html_table_be(html), expected)
        self.assertEqual(
            html_table_to_multiline_text(html),
            "매출.Q1: 100\n매출.Q2: 120\n\n"
            "영업이익.Q1: 30\n영업이익.Q2: 40",
        )

    def test_explicit_thead_uses_same_row_label_paths(self):
        html = """
        <table>
          <thead><tr><th></th><th>Q1</th><th>Q2</th></tr></thead>
          <tbody>
            <tr><th scope="row">매출</th><td>100</td><td>120</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"매출.Q1": "100", "매출.Q2": "120"}],
        )

    def test_multi_level_column_headers_keep_their_path(self):
        html = """
        <table>
          <thead>
            <tr><th rowspan="2"></th><th colspan="2">2026년</th></tr>
            <tr><th>Q1</th><th>Q2</th></tr>
          </thead>
          <tbody><tr><th>매출</th><td>100</td><td>120</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"매출.2026년.Q1": "100", "매출.2026년.Q2": "120"}],
        )

    def test_rowspan_row_header_propagates_to_following_row(self):
        html = """
        <table>
          <tr><th></th><th>Q1</th><th>Q2</th></tr>
          <tr><th rowspan="2">매출</th><td>100</td><td>120</td></tr>
          <tr><td>150</td><td>160</td></tr>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [
                {"매출.Q1": "100", "매출.Q2": "120"},
                {"매출.Q1": "150", "매출.Q2": "160"},
            ],
        )

    def test_section_context_is_preserved(self):
        html = """
        <table>
          <thead><tr><th></th><th>Q1</th><th>Q2</th></tr></thead>
          <tbody>
            <tr><td colspan="3">상반기</td></tr>
            <tr><th>매출</th><td>100</td><td>120</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"Section": "상반기", "매출.Q1": "100", "매출.Q2": "120"}],
        )

    def test_repeated_blank_header_keeps_row_label_paths(self):
        html = """
        <table>
          <tr><th></th><th>Q1</th><th>Q2</th></tr>
          <tr><th>매출</th><td>100</td><td>120</td></tr>
          <tr><th></th><th>Q1</th><th>Q2</th></tr>
          <tr><th>영업이익</th><td>30</td><td>40</td></tr>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [
                {"매출.Q1": "100", "매출.Q2": "120"},
                {"영업이익.Q1": "30", "영업이익.Q2": "40"},
            ],
        )

    def test_named_corner_stays_as_regular_column(self):
        html = """
        <table>
          <thead><tr><th>구분</th><th>Q1</th></tr></thead>
          <tbody><tr><th>매출</th><td>100</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"구분": "매출", "Q1": "100"}],
        )

    def test_first_data_cell_td_does_not_trigger_row_header(self):
        html = """
        <table>
          <thead><tr><th></th><th>Q1</th></tr></thead>
          <tbody><tr><td>매출</td><td>100</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"COL_0": "매출", "Q1": "100"}],
        )

    def test_all_th_rows_without_blank_corner_stay_unchanged(self):
        html = """
        <table>
          <tr><th>이름</th><th>나이</th></tr>
          <tr><th>홍길동</th><th>25</th></tr>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"이름": "홍길동", "나이": "25"}],
        )


if __name__ == "__main__":
    unittest.main()
