"""HiTab reconstruction and dual public-dataset experiment regression tests."""

import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from experiments.import_hitab import (
    convert as import_hitab,
    derive_silver_triples,
    table_to_html,
)
from experiments.run_dual_datasets import run


def fake_table():
    return {
        "title": "연간 실적",
        "texts": [
            ["", "2026년", ""],
            ["", "Q1", "Q2"],
            ["매출", "100", "120"],
            ["이익", "30", "40"],
        ],
        "merged_regions": [
            {"first_row": 0, "last_row": 0, "first_column": 1, "last_column": 2}
        ],
        "top_header_rows_num": 2,
        "left_header_columns_num": 1,
        "top_root": {
            "row_index": -1, "column_index": -1,
            "children": [{
                "row_index": 0, "column_index": 1,
                "children": [
                    {"row_index": 1, "column_index": 1, "children": []},
                    {"row_index": 1, "column_index": 2, "children": []},
                ],
            }],
        },
        "left_root": {
            "row_index": -1, "column_index": -1,
            "children": [
                {"row_index": 2, "column_index": 0, "children": []},
                {"row_index": 3, "column_index": 0, "children": []},
            ],
        },
    }


def write_hitab(root):
    (root / "data").mkdir(parents=True, exist_ok=True)
    sample = {
        "id": "h-q1",
        "table_id": "1028",
        "question": "연간 실적에서 매출 Q2는 얼마인가?",
        "answer": [120],
    }
    (root / "data" / "test_samples_qualitycheck.jsonl").write_text(
        json.dumps(sample, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with ZipFile(root / "data" / "tables.zip", "w") as zipped:
        zipped.writestr("tables/hmt/1028.json", json.dumps(fake_table(), ensure_ascii=False))


def write_wtq(root):
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "csv" / "203-csv").mkdir(parents=True)
    (root / "data" / "pristine-unseen-tables.tsv").write_text(
        "id\tutterance\tcontext\ttargetValue\n"
        "q1\tHow old is Kim?\tcsv/203-csv/1.csv\t30\n", encoding="utf-8"
    )
    (root / "csv" / "203-csv" / "1.html").write_text(
        "<table><tr><th>Name</th><th>Age</th></tr>"
        "<tr><td>Kim</td><td>30</td></tr></table>", encoding="utf-8"
    )


class HiTabImportTests(unittest.TestCase):
    def test_rebuilds_merges_as_real_html_spans(self):
        html = table_to_html(fake_table())
        self.assertIn('colspan="2"', html)
        self.assertIn("<thead>", html)
        self.assertIn("<tbody>", html)
        self.assertIn("<th>매출</th><td>100</td><td>120</td>", html)
        self.assertNotIn("<td>2026년</td>", html)

    def test_inferred_reference_uses_external_header_tree(self):
        gold = derive_silver_triples(fake_table())
        self.assertIsNotNone(gold)
        self.assertEqual(len(gold), 4)
        self.assertIn(
            {"path": ["매출", "2026년", "Q1"], "value": "100"}, gold
        )
        self.assertIn(
            {"path": ["이익", "2026년", "Q2"], "value": "40"}, gold
        )

    def test_refuses_silver_when_hierarchy_missing(self):
        t = fake_table()
        del t["left_root"]
        self.assertIsNone(derive_silver_triples(t))

    def test_html_escapes_special_characters(self):
        t = fake_table()
        t["texts"][2][1] = "X < Y & Z"
        self.assertIn("X &lt; Y &amp; Z", table_to_html(t))

    def test_hitab_converter_reads_original_zip_without_extracting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_hitab(root)
            rows = import_hitab(root, limit=1, silver_triples=True)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["qas"][0]["answer"], "120")
            self.assertEqual(rows[0]["reference_origin"].split()[0], "HiTab")
            self.assertEqual(len(rows[0]["gold_triples"]), 4)
            self.assertIn('colspan="2"', rows[0]["html"])

    def test_converter_can_leave_triples_unannotated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_hitab(root)
            rows = import_hitab(root, limit=1)
            self.assertNotIn("gold_triples", rows[0])

    def test_rejects_overlapping_merged_regions(self):
        t = fake_table()
        t["merged_regions"].append({
            "first_row": 0, "last_row": 1, "first_column": 1, "last_column": 1
        })
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            table_to_html(t)

    def test_runs_both_datasets_with_single_command_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            wtq = path / "WikiTableQuestions"
            hitab = path / "HiTab"
            write_wtq(wtq)
            write_hitab(hitab)
            report = run(
                wtq, hitab, path / "output",
                wtq_limit=1, hitab_limit=1,
                hitab_silver_triples=True,
                qa_mode="skip",
            )
            self.assertEqual(report["datasets"]["wtq"]["summary"]["tables"], 1)
            self.assertEqual(report["datasets"]["hitab"]["summary"]["tables"], 1)
            self.assertIsNone(report["datasets"]["wtq"]["summary"]["triples"]["fullpath"])
            self.assertEqual(
                report["datasets"]["hitab"]["summary"]["triples"]["fullpath"]["gold"], 4
            )
            self.assertTrue((path / "output" / "combined_summary.json").is_file())
            self.assertTrue((path / "output" / "wtq" / "tokens.csv").is_file())
            self.assertTrue((path / "output" / "hitab" / "triples.csv").is_file())


if __name__ == "__main__":
    unittest.main()
