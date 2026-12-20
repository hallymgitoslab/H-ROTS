"""Regression tests for independent multi-level schemas within one table."""

import unittest

import h_rots


ADMISSIONS_HEADER = """
<tr><th rowspan="2">학과</th><th colspan="2">2025학년도 입학</th>
    <th colspan="2">2026학년도 입학</th></tr>
<tr><th>지원자</th><th>합격자</th><th>지원자</th><th>합격자</th></tr>
"""
ADMISSIONS_DATA = """
<tr><th>컴퓨터공학과</th><td>180</td><td>50</td><td>240</td><td>60</td></tr>
<tr><th>인공지능학과</th><td>210</td><td>40</td><td>310</td><td>50</td></tr>
"""
EMPLOYMENT_HEADER = """
<tr><th rowspan="2">학과</th><th colspan="2">2025년 취업 현황</th>
    <th colspan="2">2026년 취업 현황</th></tr>
<tr><th>졸업자</th><th>취업률</th><th>졸업자</th><th>취업률</th></tr>
"""
EMPLOYMENT_DATA = """
<tr><th>컴퓨터공학과</th><td>45</td><td>82%</td><td>48</td><td>87%</td></tr>
<tr><th>인공지능학과</th><td>35</td><td>89%</td><td>42</td><td>93%</td></tr>
"""
EXPECTED = [
    {"학과": "컴퓨터공학과", "2025학년도 입학.지원자": "180",
     "2025학년도 입학.합격자": "50", "2026학년도 입학.지원자": "240",
     "2026학년도 입학.합격자": "60"},
    {"학과": "인공지능학과", "2025학년도 입학.지원자": "210",
     "2025학년도 입학.합격자": "40", "2026학년도 입학.지원자": "310",
     "2026학년도 입학.합격자": "50"},
    {"학과": "컴퓨터공학과", "2025년 취업 현황.졸업자": "45",
     "2025년 취업 현황.취업률": "82%", "2026년 취업 현황.졸업자": "48",
     "2026년 취업 현황.취업률": "87%"},
    {"학과": "인공지능학과", "2025년 취업 현황.졸업자": "35",
     "2025년 취업 현황.취업률": "89%", "2026년 취업 현황.졸업자": "42",
     "2026년 취업 현황.취업률": "93%"},
]


class MultirowHeaderTransitionTests(unittest.TestCase):
    def assert_schema_transition(self, html):
        records = h_rots.parse(html)
        self.assertEqual(records, EXPECTED)
        self.assertEqual(h_rots.decode(h_rots.serialize(records, mode="compact")), EXPECTED)
        fullpath = h_rots.convert(html, mode="fullpath")
        self.assertIn("2025학년도 입학.지원자: 180", fullpath)
        self.assertIn("2025년 취업 현황.졸업자: 45", fullpath)
        self.assertNotIn("학과: 학과", fullpath)

    def test_multiple_theads_separated_by_data(self):
        self.assert_schema_transition(f"""
            <table><thead>{ADMISSIONS_HEADER}</thead><tbody>{ADMISSIONS_DATA}</tbody>
              <thead>{EMPLOYMENT_HEADER}</thead><tbody>{EMPLOYMENT_DATA}</tbody>
            </table>
        """)

    def test_multirow_headers_inside_tbody(self):
        self.assert_schema_transition(f"""
            <table><thead>{ADMISSIONS_HEADER}</thead>
              <tbody>{ADMISSIONS_DATA}{EMPLOYMENT_HEADER}{EMPLOYMENT_DATA}</tbody>
            </table>
        """)

    def test_consecutive_theads_without_data_still_form_one_schema(self):
        html = """
            <table>
              <thead><tr><th colspan="2">Admissions</th></tr></thead>
              <thead><tr><th>Applicants</th><th>Accepted</th></tr></thead>
              <tbody><tr><td>180</td><td>50</td></tr></tbody>
            </table>
        """
        self.assertEqual(h_rots.parse(html), [
            {"Admissions.Applicants": "180", "Admissions.Accepted": "50"},
        ])

    def test_multiple_explicit_transitions_and_single_footnote(self):
        html = """
            <table>
              <thead><tr><th>Item</th><th>Count</th></tr></thead>
              <tbody><tr><td>A</td><td>10</td></tr></tbody>
              <tbody><tr><td>B</td><td>20</td></tr></tbody>
              <thead><tr><th>Item</th><th>Rate</th></tr></thead>
              <tbody><tr><td>A</td><td>82%</td></tr></tbody>
              <thead><tr><th>Item</th><th>Total</th></tr></thead>
              <tbody><tr><td>A</td><td>120</td></tr></tbody>
              <tfoot><tr><td colspan="2">Provisional</td></tr></tfoot>
            </table>
        """
        self.assertEqual(h_rots.parse(html), [
            {"Item": "A", "Count": "10"}, {"Item": "B", "Count": "20"},
            {"Item": "A", "Rate": "82%"}, {"Item": "A", "Total": "120"},
            {"Table.Footnote": "Provisional"},
        ])


if __name__ == "__main__":
    unittest.main()
