import unittest

from html_table import (
    compact_text_to_rows,
    process_html_table_be,
    rows_to_compact_text,
)


def html(rows):
    return '<table><tbody>' + ''.join('<tr>' + row + '</tr>' for row in rows) + '</tbody></table>'


def cells(*values):
    return ''.join(f'<td>{v}</td>' for v in values)


class TDGroupedMatrixTest(unittest.TestCase):
    def parse(self, rows):
        records = process_html_table_be(html(rows))
        self.assertEqual(compact_text_to_rows(rows_to_compact_text(records)), records)
        return records

    def test_repeated_headers_and_scope(self):
        def block(a, b, x, y):
            return [f'<td colspan="3">{a}</td><td></td><td colspan="3">{b}</td>',
                    cells('', 'A', 'B', '', '', 'A', 'B'),
                    cells('Count', x, 2, '', 'Count', y, 4)]
        records = self.parse([cells('Time 1', '', '', '', '', '', '')]
                             + block('Group 1', 'Group 2', 1, 3)
                             + block('Group 3', 'Group 4', 5, 7)
                             + [cells('Time 2', '', '', '', '', '', '')]
                             + block('Group 1', 'Group 2', 9, 11))
        self.assertEqual(len(records), 6)
        self.assertEqual(records[2]['Time 1.Group 3.Count.A'], '5')
        self.assertEqual(records[4]['Time 2.Group 1.Count.A'], '9')

    def test_unmerged_group_corner(self):
        records = self.parse([
            '<td>Day 1</td><td colspan="2">Mouse</td>'
            '<td>Day 2</td><td colspan="2">Mouse</td>',
            cells('', 'A', 'B', '', 'A', 'B'),
            cells('Total', 12, 4, 'Total', 15, 3),
            cells('Transformed', 0, 1, 'Transformed', 0, 0),
        ])
        self.assertEqual(len(records), 4)
        self.assertEqual(records[1]['Day 2.Total.Mouse.A'], '15')
        self.assertEqual(records[3]['Day 2.Transformed.Mouse.B'], '0')

    def test_sparse_categorical_matrix_with_sections(self):
        records = self.parse([
            cells('alias', 'position', 'Marker A', 'Marker B', ''),
            cells('Section 1', '', '', '', ''),
            cells('x', 1.25, 'A', 'B', ''),
            cells('y', 2.5, 'A', 'B', ''),
            cells('Section 2', '', '', '', ''),
            cells('z', 3.75, 'B', 'A', ''),
        ])
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0], {'alias': 'x', 'position': '1.25',
                                     'Marker A': 'A', 'Marker B': 'B', 'Section': 'Section 1'})
        self.assertEqual(records[2]['Section'], 'Section 2')

    def test_stable_kv_is_not_reclassified(self):
        records = self.parse([cells('Name', 'Alice', 'City', 'Seoul'),
                              cells('Name', 'Bob', 'City', 'Busan')])
        self.assertEqual(records, [{'Name': 'Alice', 'City': 'Seoul'},
                                   {'Name': 'Bob', 'City': 'Busan'}])

    def test_unexpected_data_outside_group_is_not_dropped(self):
        records = self.parse([
            '<td>Day 1</td><td colspan="2">Mouse</td>'
            '<td>Day 2</td><td colspan="2">Mouse</td><td></td>',
            cells('', 'A', 'B', '', 'A', 'B', ''),
            cells('Total', 12, 4, 'Total', 15, 3, 'extra value'),
        ])
        self.assertTrue(any('extra value' in r.values() for r in records))


if __name__ == '__main__':
    unittest.main()
