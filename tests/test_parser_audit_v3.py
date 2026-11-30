"""Independent structural audit witnesses F01–F21 (regression contract)."""
import unittest
from collections import Counter
from html_table import process_html_table_be, html_table_to_multiline_text, compact_text_to_rows, rows_to_compact_text

CASES = [
    ["F01","<table><tbody><tr><td colspan=\"3\">G</td><td colspan=\"3\">H</td></tr><tr><td></td><td>A</td><td>A</td><td></td><td>A</td><td>A</td></tr><tr><td>R</td><td>1</td><td>1</td><td>R</td><td>2</td><td>2</td></tr></tbody></table>","rows",[{"G.R.A":"1","G.R.A.1":"1"},{"H.R.A":"2","H.R.A.1":"2"}]],
    ["F02","<table><tbody><tr><td colspan=\"3\">G</td><td colspan=\"3\">H</td></tr><tr><td></td><td>A</td><td>B</td><td></td><td>A</td><td>B</td></tr><tr><td>R</td><td>5<br>6</td><td>2</td><td>R</td><td>3</td><td>4</td></tr></tbody></table>","rows",[{"G.R.A":"5\n6","G.R.B":"2"},{"H.R.A":"3","H.R.B":"4"}]],
    ["F03","<table><thead><tr><th>A</th></tr></thead><tbody><tr><td>7</td></tr></tbody></table>","rows",[{"A":"7"}]],
    ["F04","<table><thead><tr><th>A</th><th>B</th></tr></thead><tbody><tr><td>1</td><td>2</td><td>3</td></tr></tbody></table>","rows",[{"A":"1","B":"2","COL_2":"3"}]],
    ["F05","<table><tbody><tr><th>K</th><td>1</td><th>L</th><td>2</td></tr></tbody></table>","rows",[{"K":"1","L":"2"}]],
    ["F06","<table><thead><tr><th></th><th>V</th></tr></thead><tbody><tr><th rowspan=\"0\" scope=\"row\">G</th><td>1</td></tr><tr><td>2</td></tr></tbody></table>","rows",[{"G.V":"1"},{"G.V":"2"}]],
    ["F07","<table><thead><tr><th></th><th>V</th></tr></thead><tbody><tr><th scope=\"rowgroup\">G</th><td>1</td></tr><tr><td></td><td>2</td></tr></tbody></table>","subset",[{"G.V":"1"},{"G.V":"2"}]],
    ["F08","<table><thead><tr><th id=\"a\">A</th><th id=\"b\">B</th></tr></thead><tbody><tr><td headers=\"b\">1</td><td headers=\"a\">2</td></tr></tbody></table>","rows",[{"B":"1","A":"2"}]],
    ["F09","<table><thead><tr><th>ID</th><th>Name</th><th>V</th></tr></thead><tbody><tr><td>01</td><th scope=\"row\">R</th><td>7</td></tr></tbody></table>","rows",[{"ID":"01","Name":"R","R.V":"7"}]],
    ["F10","<table><thead><tr><th colspan=\"2\">G</th><th>H</th></tr><tr><th>A</th><th>B</th><th>C</th></tr></thead><tbody><tr><td>1</td><td>2</td><td>3</td></tr><tr><th>A</th><th>B</th><th>C</th></tr><tr><td>4</td><td>5</td><td>6</td></tr></tbody></table>","rows",[{"G.A":"1","G.B":"2","H.C":"3"},{"G.A":"4","G.B":"5","H.C":"6"}]],
    ["F11","<table><tbody><tr><th colspan=\"2\">G</th><th>H</th></tr><tr><th scope=\"col\">A</th><th scope=\"col\">B</th><th scope=\"col\">C</th></tr><tr><td>1</td><td>2</td><td>3</td></tr></tbody></table>","rows",[{"G.A":"1","G.B":"2","H.C":"3"}]],
    ["F12","<table><thead><tr><th>A</th><th>B</th><th>C</th></tr></thead><tbody><tr><td>A</td><td>B</td><td>42</td></tr><tr><td>3</td><td>4</td><td>5</td></tr></tbody></table>","rows",[{"A":"A","B":"B","C":"42"},{"A":"3","B":"4","C":"5"}]],
    ["F13","<table><tbody><tr><td><b>K</b></td><td><b>A</b></td><td><b>B</b></td></tr><tr><td>x</td><td>1</td><td>2</td></tr><tr><td><b>K</b></td><td><b>C</b></td><td><b>D</b></td></tr><tr><td>y</td><td>3</td><td>4</td></tr></tbody></table>","rows",[{"K":"x","A":"1","B":"2"},{"K":"y","C":"3","D":"4"}]],
    ["F14","<table><tbody><tr><td>K</td><td>X</td><td>Y</td></tr><tr><td>a</td><td>1</td><td>2</td></tr><tr><td><table><tr><th>I</th><td>P</td></tr></table></td></tr><tr><td>b</td><td>3</td><td>4</td></tr></tbody></table>","rows",[{"K":"a","X":"1","Y":"2"},{"K":[{"I":"P"}],"X":"","Y":""},{"K":"b","X":"3","Y":"4"}]],
    ["F15","<table><tbody><tr><th>A</th><td><table><tr><th>A</th><td>1</td></tr></table></td></tr></tbody></table>","fullpath","A:\n    A.A: 1"],
    ["F16","<table><tbody><tr><th>K</th><td>a&#x2028;b: 2</td></tr></tbody></table>","compact",[{"K":"a\u2028b: 2"}]],
    ["F17","<table><thead><tr><th>schema</th><th>[x]</th></tr></thead><tbody><tr><td>[\"A\"]</td><td>1</td></tr></tbody></table>","compact",[{"schema":"[\"A\"]","[x]":"1"}]],
    ["F18","<table><thead><tr><th>A</th><th>B</th></tr></thead><tbody><tr><td>1<td>2</tr></tbody></table>","rows",[{"A":"1","B":"2"}]],
    ["F19","<table><thead><tr><th>A</th><th>A</th><th>A.1</th></tr></thead><tbody><tr><td>1</td><td>2</td><td>2</td></tr></tbody></table>","distinct",["1","2","2"]],
    ["F20","<table><thead><tr><th></th><th>A</th><th>B</th></tr></thead><tbody><tr><th scope=\"row\" rowspan=\"3\">R</th><td>1</td><td>2</td></tr><tr><th scope=\"col\">C</th><th scope=\"col\">D</th></tr><tr><td>3</td><td>4</td></tr></tbody></table>","rows",[{"R.A":"1","R.B":"2"},{"R.C":"3","R.D":"4"}]],
    ["F21","<table><colgroup span=\"2\"></colgroup><thead><tr><th scope=\"colgroup\">G</th><td></td></tr><tr><th scope=\"col\">A</th><th scope=\"col\">B</th></tr></thead><tbody><tr><td>1</td><td>2</td></tr></tbody></table>","rows",[{"G.A":"1","G.B":"2"}]],
]


class ParserAuditV3(unittest.TestCase):
    def test_audit_witnesses(self):
        for case, html, mode, expected in CASES:
            with self.subTest(case=case):
                rows = process_html_table_be(html)
                if mode == "fullpath":
                    self.assertEqual(html_table_to_multiline_text(html), expected)
                elif mode == "compact":
                    self.assertEqual(compact_text_to_rows(html_table_to_multiline_text(html, mode="compact")), expected)
                elif mode == "distinct":
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0].get("A"), "1")
                    self.assertEqual(Counter(rows[0].values()), Counter(expected))
                elif mode == "subset":
                    self.assertEqual(len(rows), len(expected))
                    for actual, wanted in zip(rows, expected):
                        for key, value in wanted.items():
                            self.assertEqual(actual.get(key), value)
                else:
                    self.assertEqual(rows, expected)
                self.assertEqual(compact_text_to_rows(rows_to_compact_text(rows)), rows)


if __name__ == "__main__":
    unittest.main()
