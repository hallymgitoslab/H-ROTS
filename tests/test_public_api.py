import json
import subprocess
import sys
import unittest

import h_rots


HTML = """<table><thead><tr><th colspan="2">2026</th></tr>
<tr><th>A</th><th>B</th></tr></thead>
<tbody><tr><td>10</td><td>20</td></tr></tbody></table>"""


class PublicAPITest(unittest.TestCase):
    def test_roundtrip(self):
        records = h_rots.parse(HTML)
        self.assertEqual(records, [{"2026.A": "10", "2026.B": "20"}])
        self.assertEqual(h_rots.decode(h_rots.serialize(records, mode="compact")), records)
        self.assertIn("2026.A: 10", h_rots.serialize(records))
        self.assertEqual(h_rots.convert(HTML), h_rots.html_table_to_multiline_text(HTML))

    def test_no_table_and_bad_mode(self):
        self.assertEqual(h_rots.parse("<p>None</p>"), [])
        with self.assertRaises(ValueError):
            h_rots.serialize([], mode="invalid")
        with self.assertRaises(TypeError):
            h_rots.parse(None)

    def test_cli(self):
        def run(mode, data):
            return subprocess.run(
                [sys.executable, "-m", "h_rots", "--mode", mode],
                input=data, text=True, encoding="utf-8", capture_output=True, check=True
            ).stdout
        self.assertEqual(json.loads(run("json", HTML)), h_rots.parse(HTML))
        self.assertEqual(json.loads(run("decode", run("compact", HTML))), h_rots.parse(HTML))


if __name__ == "__main__":
    unittest.main()
