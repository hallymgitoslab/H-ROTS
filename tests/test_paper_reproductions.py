"""Paper component fixtures: Fig. 4, Fig. 6, Eq. 2, Eq. 6."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import paper_reproductions as paper
from experiments import serialize_upstream as runner

HTML = '<table><thead><tr><th>Year</th><th>Institution</th><th>Industry</th></tr></thead><tbody><tr><td>2011</td><td>43.6</td><td>29.1</td></tr><tr><td>2012</td><td>44</td><td>30</td></tr></tbody></table>'


class PaperReproductionTests(unittest.TestCase):
    def test_eq2_coordinates_and_formats(self):
        self.assertEqual(paper.address(0, 26), "AA1")
        self.assertEqual(paper.vanilla([["Year", ""]]), "|A1,Year|B1,|")
        self.assertEqual(paper.vanilla([["42"]], [["0"]]), "|A1,42,0|")

    def test_eq6_nonempty_values_and_exact_range_cover(self):
        matrix = [["x", "x", "other"], ["x", "x", ""], ["x", "other", "x"]]
        self.assertEqual(paper.inverse_index(matrix),
                         {"x": ["A1:B2", "A3", "C3"], "other": ["C1", "B3"]})
        self.assertNotIn("", paper.inverse_index(matrix))

    def test_eq6_disjoint_roundtrip(self):
        from openpyxl.utils.cell import range_boundaries
        from itertools import product
        for values in product(("x", "y", ""), repeat=6):
            matrix = [list(values[:3]), list(values[3:])]
            reconstructed = [[""] * 3 for _ in range(2)]
            for value, ranges in paper.inverse_index(matrix).items():
                for cell_range in ranges:
                    a, b, c, d = range_boundaries(cell_range)
                    for r in range(b-1, d):
                        for col in range(a-1, c):
                            self.assertEqual(reconstructed[r][col], "")
                            reconstructed[r][col] = value
            self.assertEqual(reconstructed, matrix)

    def test_fig4_hierarchy(self):
        self.assertEqual(
            paper.fig4_tree("Balance", ["Period", "Institution:1", "Institution:2", "Industry"], 
                            ["Category", "Fund", "Bank", "Manufacturing"]),
            {"root": "Balance", "children": [
                {"value": "Institution", "children": ["Fund", "Bank"]},
                {"value": "Industry", "children": ["Manufacturing"]}]})

    def test_fig6_records_and_transposition(self):
        matrix = [["Year", "Institution", "Industry"], ["2011", "43.6", "29.1"],
                  ["2012", "44.0", "30.0"]]
        ann = {"type": "IV", "root": "Balance", "header_rows": 1, "index_cols": 1,
               "column_paths": [["Institution", "Fund"], ["Industry", "Manufacturing"]],
               "row_paths": [["2011"], ["2012"]]}
        records = paper.song_records(matrix, ann, False)
        self.assertIn("Child: Institution, and Grandchild: Fund: 43.6", records[0])
        self.assertIn("Child: Industry, and Grandchild: Manufacturing: 29.1", records[0])
        transposed = paper.song_records(matrix, ann, True)
        self.assertIn("Child: 2011: 43.6", transposed[0])
        self.assertIn("Child: 2012: 44.0", transposed[0])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "annotations.json"
            path.write_text(json.dumps({hashlib.sha256(HTML.encode()).hexdigest(): [ann]}))
            with patch.dict(os.environ, {"SONG_ANNOTATIONS": str(path)}):
                self.assertEqual(runner.serialize("song_header_nodes_reproduction", HTML)[0], records)
                self.assertEqual(runner.serialize("song_transposed_nodes_reproduction", HTML)[0], transposed)

    def test_html_adapter_keeps_header_and_body(self):
        matrix = paper.frame_matrix(paper.html_frames(HTML)[0])
        self.assertEqual(matrix[0], ["Year", "Institution", "Industry"])
        self.assertIn("A2,2011", runner.serialize("spreadsheetllm_vanilla_reproduction", HTML)[0][0])
        self.assertEqual(json.loads(runner.serialize("spreadsheetllm_inverse_reproduction", HTML)[0][0])["Year"], ["A1"])

    def test_annotation_missing_is_failure(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "annotations.json"
            path.write_text("{}")
            with patch.dict(os.environ, {"SONG_ANNOTATIONS": str(path)}):
                with self.assertRaises(KeyError):
                    runner.serialize("song_header_nodes_reproduction", HTML)


if __name__ == "__main__":
    unittest.main()
