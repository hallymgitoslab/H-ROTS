"""Regression fixtures for TD-only implicit matrix schemas."""
import unittest

from html_table import (
    process_html_table_be,
    html_table_to_compact_text,
    compact_text_to_rows,
)


class ImplicitTDMatrixTests(unittest.TestCase):
    def test_multilevel_period_and_unit_headers(self):
        html = """<table><tbody>
        <tr><td colspan="5">Agricultural exports</td></tr>
        <tr><td></td><td colspan="2">Oct-Aug</td><td colspan="2">Change</td></tr>
        <tr><td>Item</td><td>2022</td><td>2023</td><td>2022</td><td>2023</td></tr>
        <tr><td></td><td>Million dollars</td><td>Million dollars</td><td>Percent</td><td>Percent</td></tr>
        <tr><td>Agricultural export value</td><td>182,527</td><td>166,020</td><td>3</td><td>-9</td></tr>
        <tr><td>Major bulk</td><td>70,601</td><td>59,088</td><td>4</td><td>-16</td></tr>
        </tbody></table>"""
        rows = process_html_table_be(html)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["Item"], "Agricultural export value")
        self.assertEqual(rows[0]["Oct-Aug.2022.Million dollars"], "182,527")
        self.assertEqual(rows[0]["Oct-Aug.2023.Million dollars"], "166,020")
        self.assertEqual(rows[0]["Change.2023.Percent"], "-9")
        self.assertEqual(rows[0]["Table title"], "Agricultural exports")
        self.assertEqual(compact_text_to_rows(html_table_to_compact_text(html)), rows)

    def test_year_mapping_and_section_context(self):
        html = """<table>
        <tr><td colspan="5">Improper payments</td></tr>
        <tr><td colspan="5">($ in millions)</td></tr>
        <tr><td></td><td>FY 2012</td><td>FY 2013</td><td>FY 2014</td><td>FY 2015</td></tr>
        <tr><td>Underpayments</td><td></td><td></td><td></td><td></td></tr>
        <tr><td>Dollars</td><td>$740</td><td>$1,099</td><td>$472</td><td>$572</td></tr>
        <tr><td>Actual Rate</td><td>0.10%</td><td>0.13%</td><td>0.05%</td><td>0.07%</td></tr>
        <tr><td>Overpayments</td><td colspan="4"></td></tr>
        <tr><td>Dollars</td><td>$1,708</td><td>$1,852</td><td>$4,566</td><td>$3,100</td></tr>
        </table>"""
        rows = process_html_table_be(html)
        # A section immediately before the first numeric record must not
        # replace the year schema or consume the first data record.
        self.assertEqual(rows[0]["FY 2014"], "$472")
        self.assertEqual(rows[1]["FY 2014"], "0.05%")
        self.assertEqual(rows[-1]["FY 2014"], "$4,566")
        self.assertEqual(rows[-1]["Section"], "Overpayments")

    def test_year_headers_and_duplicate_column_labels(self):
        html = """<table>
        <tr><td colspan="3">Product</td><td>2013</td><td>2014</td><td>2015</td></tr>
        <tr><td>Total</td><td></td><td>Total</td><td>514,012</td><td>539,410</td><td>614,262</td></tr>
        </table>"""
        row = process_html_table_be(html)[0]
        self.assertEqual(row["2015"], "614,262")
        self.assertEqual(row["Product"], "Total")
        self.assertEqual(row["Product.2"], "Total")

    def test_headerless_numeric_matrix_preserves_positions(self):
        html = """<table><tr><td>A</td><td>10</td><td>20</td><td>30</td></tr>
        <tr><td>B</td><td>40</td><td>50</td><td>60</td></tr></table>"""
        rows = process_html_table_be(html)
        self.assertEqual(rows[0], {"COL_0": "A", "COL_1": "10", "COL_2": "20", "COL_3": "30"})
        self.assertEqual(rows[1]["COL_2"], "50")

    def test_legacy_two_column_kv(self):
        html = "<table><tr><td>Name</td><td>Alice</td></tr><tr><td>Age</td><td>25</td></tr></table>"
        self.assertEqual(process_html_table_be(html), [{"Name": "Alice"}, {"Age": "25"}])

    def test_legacy_repeated_key_value_columns(self):
        html = """<table><tr><td>Name</td><td>Alice</td><td>Age</td><td>25</td></tr>
        <tr><td>Name</td><td>Bob</td><td>Age</td><td>30</td></tr></table>"""
        self.assertEqual(process_html_table_be(html), [
            {"Name": "Alice", "Age": "25"}, {"Name": "Bob", "Age": "30"}
        ])


if __name__ == "__main__":
    unittest.main()
