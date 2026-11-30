"""Regression tests for tables whose body uses <th> instead of <td>."""

import unittest

from html_table import process_html_table_be


class AllThInferredHeaderTests(unittest.TestCase):
    def test_first_all_th_row_is_header_remaining_rows_are_data(self):
        html = """
        <table>
          <tr><th>이름</th><th>국어</th><th>영어</th></tr>
          <tr><th>홍길동</th><th>90</th><th>85</th></tr>
          <tr><th>김철수</th><th>80</th><th>75</th></tr>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [
                {"이름": "홍길동", "국어": "90", "영어": "85"},
                {"이름": "김철수", "국어": "80", "영어": "75"},
            ],
        )

    def test_repeated_header_row_is_skipped_in_all_th_table(self):
        html = """
        <table>
          <tr><th>이름</th><th>국어</th><th>영어</th></tr>
          <tr><th>홍길동</th><th>90</th><th>85</th></tr>
          <tr><th>이름</th><th>국어</th><th>영어</th></tr>
          <tr><th>김철수</th><th>80</th><th>75</th></tr>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [
                {"이름": "홍길동", "국어": "90", "영어": "85"},
                {"이름": "김철수", "국어": "80", "영어": "75"},
            ],
        )

    def test_first_all_th_row_applies_to_later_tbody(self):
        html = """
        <table>
          <tbody>
            <tr><th>이름</th><th>국어</th></tr>
            <tr><th>홍길동</th><th>90</th></tr>
          </tbody>
          <tbody>
            <tr><th>김철수</th><th>80</th></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"이름": "홍길동", "국어": "90"}, {"이름": "김철수", "국어": "80"}],
        )

    def test_mixed_row_header_and_data_cells_are_unchanged(self):
        html = """
        <table>
          <tr><th>이름</th><th>국어</th><th>영어</th></tr>
          <tr><th>홍길동</th><td>90</td><td>85</td></tr>
          <tr><th>김철수</th><td>80</td><td>75</td></tr>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [
                {"이름": "홍길동", "국어": "90", "영어": "85"},
                {"이름": "김철수", "국어": "80", "영어": "75"},
            ],
        )

    def test_explicit_thead_still_allows_mid_table_header_refresh(self):
        html = """
        <table>
          <thead><tr><th>A</th><th>B</th></tr></thead>
          <tbody>
            <tr><td>1</td><td>2</td></tr>
            <tr><th>C</th><th>D</th></tr>
            <tr><td>3</td><td>4</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"A": "1", "B": "2"}, {"C": "3", "D": "4"}],
        )


if __name__ == "__main__":
    unittest.main()
