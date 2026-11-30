"""Regression tests: process every tbody within a single owning table."""

import unittest

from html_table import process_html_table_be


class MultipleTbodyRegressionTests(unittest.TestCase):
    def test_explicit_thead_reads_all_tbody_groups(self):
        # C04: the second tbody used to be silently skipped.
        html = """
        <table>
          <thead><tr><th>부서</th><th>인원</th></tr></thead>
          <tbody><tr><td>연구</td><td>18</td></tr></tbody>
          <tbody><tr><td>운영</td><td>12</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"부서": "연구", "인원": "18"}, {"부서": "운영", "인원": "12"}],
        )

    def test_inferred_header_in_first_tbody_applies_to_later_tbody(self):
        html = """
        <table>
          <tbody>
            <tr><th>부서</th><th>인원</th></tr>
            <tr><td>연구</td><td>18</td></tr>
          </tbody>
          <tbody><tr><td>운영</td><td>12</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"부서": "연구", "인원": "18"}, {"부서": "운영", "인원": "12"}],
        )

    def test_td_only_key_value_rows_from_every_tbody(self):
        html = """
        <table>
          <tbody><tr><td>학과</td><td>전산학</td></tr></tbody>
          <tbody><tr><td>학생</td><td>민수</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"학과": "전산학"}, {"학생": "민수"}],
        )

    def test_direct_tr_between_tbody_groups_is_not_dropped(self):
        html = """
        <table>
          <thead><tr><th>부서</th><th>인원</th></tr></thead>
          <tbody><tr><td>연구</td><td>18</td></tr></tbody>
          <tr><td>기술</td><td>7</td></tr>
          <tbody><tr><td>운영</td><td>12</td></tr></tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [
                {"부서": "연구", "인원": "18"},
                {"부서": "기술", "인원": "7"},
                {"부서": "운영", "인원": "12"},
            ],
        )

    def test_repeated_header_in_later_tbody_is_not_output_as_data(self):
        html = """
        <table>
          <thead><tr><th>부서</th><th>인원</th></tr></thead>
          <tbody><tr><td>연구</td><td>18</td></tr></tbody>
          <tbody>
            <tr><th>부서</th><th>인원</th></tr>
            <tr><td>운영</td><td>12</td></tr>
          </tbody>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [{"부서": "연구", "인원": "18"}, {"부서": "운영", "인원": "12"}],
        )

    def test_nested_tbody_rows_stay_nested_and_tfoot_is_not_data(self):
        html = """
        <table>
          <thead><tr><th>항목</th><th>값</th></tr></thead>
          <tbody>
            <tr><td>사용자</td><td>
              <table><tbody><tr><td>이름</td><td>민지</td></tr></tbody></table>
            </td></tr>
          </tbody>
          <tbody><tr><td>상태</td><td>완료</td></tr></tbody>
          <tfoot><tr><td colspan="2">참고</td></tr></tfoot>
        </table>
        """
        self.assertEqual(
            process_html_table_be(html),
            [
                {"항목": "사용자", "값": [{"이름": "민지"}]},
                {"항목": "상태", "값": "완료"},
                {"Table.Footnote": "참고"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
