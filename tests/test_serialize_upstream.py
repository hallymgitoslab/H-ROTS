"""Regression checks against the public API, not our own HTML parser."""
import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import serialize_upstream as runner

HTML = """<table><thead><tr><th>A</th><th colspan="2">B</th></tr>
<tr><th>Key</th><th>2023</th><th>2024</th></tr></thead>
<tbody><tr><td rowspan="2">x</td><td>1</td><td>2</td></tr>
<tr><td>3</td><td>4</td></tr></tbody></table>"""
SIMPLE = "<table><tr><th>name</th><th>value</th></tr><tr><td>x</td><td>1</td></tr></table>"


class UpstreamTests(unittest.TestCase):
    def test_raw_html_identity(self):
        raw = "  <html><style>td{color:red}</style>" + HTML + "</html>\n"
        self.assertEqual(runner.serialize("html_original", raw), ([raw], {}))

    def test_pandas_exact_public_api(self):
        import pandas as pd
        for method, (fn, options) in runner.PANDAS_METHODS.items():
            with self.subTest(method=method):
                frames = pd.read_html(StringIO(SIMPLE), flavor="lxml")
                expected = [getattr(frame, fn)(**options) for frame in frames]
                self.assertEqual(runner.serialize(method, SIMPLE)[0], expected)

    def test_pandas_spans_and_multiple_frames(self):
        import pandas as pd
        raw = HTML + SIMPLE
        expected = [df.to_csv(index=False)
                    for df in pd.read_html(StringIO(raw), flavor="lxml")]
        parts, stats = runner.serialize("pandas_csv", raw)
        self.assertEqual(parts, expected)
        self.assertEqual(stats["frame_count"], len(expected))
        self.assertGreaterEqual(len(parts), 2)

    def test_no_legacy_alias(self):
        with self.assertRaises(ValueError):
            runner.serialize("csv", SIMPLE)

    def test_official_table2rules(self):
        try:
            from table2rules import process_tables_with_stats
        except ImportError:
            self.skipTest("table2rules is not installed")
        expected, _ = process_tables_with_stats(SIMPLE)
        parts, stats = runner.serialize("table2rules_official", SIMPLE)
        self.assertEqual(parts, [expected])
        self.assertTrue(stats["table_reports"])

    def test_failure_has_no_complete_output(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "input.json"
            data.write_text(json.dumps([{"id": "t", "html": SIMPLE}]))
            with patch.object(runner, "serialize", side_effect=ValueError("upstream failure")):
                self.assertEqual(runner.run(data, ["html_original"], root / "run"), 2)
            output = root / "run" / "html_original"
            self.assertFalse((output / "serializations.jsonl").exists())
            self.assertTrue((output / "partial_serializations.jsonl").exists())
            self.assertFalse(json.loads((root / "run" / "manifest.json").read_text())["complete"])
            self.assertIn("upstream failure", (output / "failures.jsonl").read_text())

    def test_manifest_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "input.json"
            data.write_text(json.dumps([{"id": "t", "html": SIMPLE}]))
            out = root / "run"
            self.assertEqual(runner.run(data, ["html_original"], out), 0)
            manifest = json.loads((out / "manifest.json").read_text())
            row = json.loads((out / "html_original" / "serializations.jsonl").read_text())
            self.assertTrue(manifest["complete"])
            self.assertEqual(row["text"], SIMPLE)
            self.assertEqual(row["html_sha256"], row["text_sha256"])
            with self.assertRaises(FileExistsError):
                runner.run(data, ["html_original"], out)


if __name__ == "__main__":
    unittest.main()
