import unittest

from html_table import (
    compact_text_to_rows,
    process_html_table_be,
    rows_to_compact_text,
)


HTML = '''<table><tbody>
<tr><td rowspan="4">Stock</td><td colspan="3">Landings into</td></tr>
<tr><td colspan="3">Scotland</td></tr>
<tr><td></td><td></td><td>%</td></tr>
<tr><td>2022</td><td>2023</td><td>change</td></tr>
<tr><td></td><td></td><td></td><td></td></tr>
<tr><td>Faroes</td><td></td><td></td><td></td></tr>
<tr><td>Cod</td><td>1013</td><td>914</td><td>-9.8</td></tr>
<tr><td>Saithe</td><td>752</td><td>510</td><td>-32.2</td></tr>
</tbody></table>'''


class TDHeaderSeparatorLookaheadTest(unittest.TestCase):
    def test_preserve_full_header_path_after_separator(self):
        rows = process_html_table_be(HTML)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]['Stock'], 'Saithe')
        self.assertEqual(rows[1]['Landings into.Scotland.2022'], '752')
        self.assertEqual(rows[1]['Landings into.Scotland.2023'], '510')
        self.assertEqual(rows[1]['Section'], 'Faroes')
        self.assertEqual(compact_text_to_rows(rows_to_compact_text(rows)), rows)

    def test_do_not_extend_over_multicolumn_text_record(self):
        html = HTML.replace(
            '<td>Faroes</td><td></td><td></td><td></td>',
            '<td>Faroes</td><td>Red</td><td>Blue</td><td>Green</td>',
        )
        rows = process_html_table_be(html)
        self.assertTrue(any('Red' in row.values() for row in rows))
        self.assertFalse(any('Landings into.Scotland.2022' in row for row in rows))
