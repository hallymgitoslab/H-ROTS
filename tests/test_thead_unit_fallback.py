"""Regression coverage for explicit thead-only fallback and shared unit rows."""
import unittest

from html_table import process_html_table_be, html_table_to_compact_text


class HeaderFallbackTests(unittest.TestCase):
    def test_thead_only_first_row_header(self):
        html = """<table><thead><tr><th>국가</th><th>인구</th></tr>
        <tr><th>한국</th><th>5100만</th></tr>
        <tr><th>일본</th><th>1억 2400만</th></tr></thead></table>"""
        self.assertEqual(process_html_table_be(html), [
            {"국가": "한국", "인구": "5100만"},
            {"국가": "일본", "인구": "1억 2400만"},
        ])

    def test_empty_tbody_and_extra_column(self):
        html = """<table><thead><tr><th>country</th><th>population</th></tr>
        <tr><th>Korea</th><th>51</th><th>extra</th></tr>
        </thead><tbody><tr><td></td></tr></tbody></table>"""
        rows = process_html_table_be(html)
        self.assertEqual(rows[0], {"country": "Korea", "population": "51", "COL_2": "extra"})

    def test_single_thead_row_keeps_values(self):
        html = "<table><thead><tr><th>2023</th><th>2024</th></tr></thead></table>"
        self.assertEqual(process_html_table_be(html), [{"COL_0": "2023", "COL_1": "2024"}])

    def test_real_tbody_preserves_numeric_header(self):
        html = """<table><thead><tr><th rowspan="2">country</th><th colspan="2">population</th></tr>
        <tr><th>2023</th><th>2024</th></tr></thead>
        <tbody><tr><td>Korea</td><td>51</td><td>52</td></tr></tbody></table>"""
        self.assertEqual(process_html_table_be(html), [
            {"country": "Korea", "population.2023": "51", "population.2024": "52"}
        ])

    def test_shared_unit_does_not_replace_hierarchical_headers(self):
        # Minimized structural regression for HiTab:145.
        html = """<table><thead>
        <tr><th rowspan="3"></th><th colspan="3">all private-sector smes</th><th colspan="3">smes in kbis</th></tr>
        <tr><th>all smes</th><th>immigrant owned</th><th>canadian-born owned</th>
        <th>all smes</th><th>immigrant owned</th><th>canadian-born owned</th></tr>
        <tr><th colspan="6">percent</th></tr></thead><tbody>
        <tr><th>owner started firm</th><td>75.0</td><td>77.8</td><td>74.2</td><td>89.3</td><td>91.5</td><td>88.3</td></tr>
        <tr><th></th><td colspan="6">number</td></tr>
        <tr><th>average firm age</th><td>19.0</td><td>15.5</td><td>20.0</td><td>14.2</td><td>12.0</td><td>15.1</td></tr>
        <tr><th></th><td colspan="6">percent</td></tr>
        <tr><th>average sales outside canada</th><td>4.2</td><td>6.2</td><td>3.6</td><td>10.9</td><td>15.0</td><td>9.2</td></tr>
        </tbody></table>"""
        rows = process_html_table_be(html)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["owner started firm.unit"], "percent")
        self.assertEqual(rows[1]["average firm age.unit"], "number")
        prefix = "average sales outside canada."
        self.assertEqual(rows[2], {
            prefix + "all private-sector smes.all smes": "4.2",
            prefix + "all private-sector smes.immigrant owned": "6.2",
            prefix + "all private-sector smes.canadian-born owned": "3.6",
            prefix + "smes in kbis.all smes": "10.9",
            prefix + "smes in kbis.immigrant owned": "15.0",
            prefix + "smes in kbis.canadian-born owned": "9.2",
            prefix + "unit": "percent",
        })
        compact = html_table_to_compact_text(html)
        for value in ("all private-sector smes", "smes in kbis", "10.9", "percent"):
            self.assertIn(value, compact)


if __name__ == "__main__":
    unittest.main()
