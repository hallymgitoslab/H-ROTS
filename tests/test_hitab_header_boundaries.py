"""Regression tests for physical header boundaries, independent of the LLM."""
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from bs4 import BeautifulSoup

from experiments.import_hitab import convert, load_header_overrides, table_to_html


def fixture():
    # The annotated third header row is actually a data record.
    return {
        "texts": [
            ["year", "rushing", ""],
            ["", "att", "yds"],
            ["2004", "284", "1,840"],
            ["2005", "278", "1,769"],
        ],
        "top_header_rows_num": 3,
        "left_header_columns_num": 1,
        "merged_regions": [
            {"first_row": 0, "last_row": 1, "first_column": 0, "last_column": 0},
            {"first_row": 0, "last_row": 0, "first_column": 1, "last_column": 2},
        ],
    }


def override(expected=3):
    return {"sample": {"expected_top_header_rows": expected,
                       "top_header_rows": 2,
                       "reason": "Reviewed physical header boundary"}}


class HiTabHeaderBoundaryTests(unittest.TestCase):
    def test_corrects_only_audited_boundary_and_retains_first_data_row(self):
        table = fixture()
        html = table_to_html(table, top_header_rows=2)
        parsed = BeautifulSoup(html, "html.parser")
        self.assertEqual(len(parsed.thead.find_all("tr")), 2)
        self.assertEqual(len(parsed.tbody.find_all("tr")), 2)
        first = parsed.tbody.tr
        self.assertEqual([c.get_text() for c in first.find_all(["th", "td"])],
                         ["2004", "284", "1,840"])
        self.assertEqual([c.name for c in first.find_all(["th", "td"])],
                         ["th", "td", "td"])
        self.assertEqual(parsed.thead.th["rowspan"], "2")
        self.assertEqual(table["top_header_rows_num"], 3)

    def test_default_preserves_source_annotations_including_numeric_headers(self):
        table = fixture()
        table["texts"][2] = ["", "2024", "2025"]
        html = table_to_html(table)
        parsed = BeautifulSoup(html, "html.parser")
        self.assertEqual(len(parsed.thead.find_all("tr")), 3)
        self.assertIn("2024", parsed.thead.get_text())

    def test_invalid_boundary_and_crossing_merge_raise(self):
        with self.assertRaises(ValueError):
            table_to_html(fixture(), top_header_rows=True)
        with self.assertRaisesRegex(ValueError, "Merge crosses"):
            table_to_html(fixture(), top_header_rows=1)

    def test_override_loader_rejects_invalid_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "overrides.json"
            path.write_text(json.dumps(override()), encoding="utf-8")
            self.assertEqual(load_header_overrides(path), override())
            path.write_text(json.dumps(override(2)), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_header_overrides(path)

    def test_convert_preserves_sample_and_marks_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            sample = {"id": "q1", "table_id": "sample",
                      "question": "A question", "answer": [1840]}
            (data / "test_samples_qualitycheck.jsonl").write_text(
                json.dumps(sample) + "\n", encoding="utf-8")
            with ZipFile(data / "tables.zip", "w") as archive:
                archive.writestr("tables/hmt/sample.json", json.dumps(fixture()))
            before = convert(root, limit=1)
            after = convert(root, limit=1, silver_triples=True,
                            header_overrides=override())
            self.assertEqual(before[0]["id"], after[0]["id"])
            self.assertEqual(before[0]["qas"], after[0]["qas"])
            self.assertEqual(after[0]["header_boundary_override"], override()["sample"])
            self.assertNotIn("gold_triples", after[0])
            self.assertEqual(len(BeautifulSoup(after[0]["html"], "html.parser")
                                 .thead.find_all("tr")), 2)
            with self.assertRaisesRegex(ValueError, "Stale header override"):
                convert(root, limit=1, header_overrides=override(4))


if __name__ == "__main__":
    unittest.main()
