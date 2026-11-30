"""Regression tests: equal values in different columns must not erase a data row."""

import unittest

from html_table import process_html_table_be


class EqualValuedRowTests(unittest.TestCase):
    def test_two_numeric_columns_equal_with_explicit_header(self):
        html = """
        <table>
          <thead><tr><th>전월</th><th>당월</th></tr></thead>
          <tbody>
            <tr><td>100</td><td>100</td></tr>
            <tr><td>80</td><td>120</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"전월": "100", "당월": "100"}, {"전월": "80", "당월": "120"}],
        )

    def test_all_three_values_equal_is_still_data(self):
        html = """
        <table><thead><tr><th>A</th><th>B</th><th>C</th></tr></thead>
          <tbody><tr><td>0</td><td>0</td><td>0</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"A": "0", "B": "0", "C": "0"}],
        )

    def test_equal_text_values_are_not_section_labels(self):
        html = """
        <table><thead><tr><th>1차</th><th>2차</th></tr></thead>
          <tbody><tr><td>완료</td><td>완료</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"1차": "완료", "2차": "완료"}],
        )

    def test_inferred_header_preserves_equal_values(self):
        html = """
        <table><tbody>
          <tr><th>전월</th><th>당월</th></tr>
          <tr><td>100</td><td>100</td></tr>
        </tbody></table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"전월": "100", "당월": "100"}],
        )

    def test_identical_source_rows_remain_separate_records(self):
        html = """
        <table><thead><tr><th>전월</th><th>당월</th></tr></thead>
          <tbody>
            <tr><td>100</td><td>100</td></tr>
            <tr><td>100</td><td>100</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"전월": "100", "당월": "100"}] * 2,
        )

    def test_full_width_td_section_remains_section(self):
        # Section context comes from explicit colspan, never equal-valued data.
        html = """
        <table><thead><tr><th>전월</th><th>당월</th></tr></thead>
          <tbody>
            <tr><td colspan="2">2026년</td></tr>
            <tr><td>100</td><td>100</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"Section": "2026년", "전월": "100", "당월": "100"}],
        )

    def test_repeated_header_still_skipped(self):
        html = """
        <table><thead><tr><th>전월</th><th>당월</th></tr></thead>
          <tbody>
            <tr><td>100</td><td>100</td></tr>
            <tr><th>전월</th><th>당월</th></tr>
            <tr><td>80</td><td>120</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"전월": "100", "당월": "100"}, {"전월": "80", "당월": "120"}],
        )


if __name__ == "__main__":
    unittest.main()
