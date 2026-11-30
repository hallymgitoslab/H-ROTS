"""Integration tests: the same HTML supports triple, token and QA axes."""

import json
from pathlib import Path
import tempfile
import unittest

from experiments.evaluate_tables import (
    DEFAULT_DATASET,
    evaluate,
    extract_fullpath_triples,
    extract_markdown_triples,
    load_dataset,
    retrieve,
    triple_metrics,
)
from experiments.import_wtq import convert


class CombinedExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_dataset(DEFAULT_DATASET)

    def test_seeded_dataset_has_independent_gold_and_qa(self):
        self.assertEqual(len(self.cases), 4)
        self.assertEqual(sum("gold_triples" in case for case in self.cases), 3)
        self.assertTrue(all(case["qas"] for case in self.cases))

    def test_original_parser_fully_recovers_annotated_gold(self):
        report = evaluate(self.cases, "o200k_base")
        fullpath = report["summary"]["triples"]["fullpath"]
        self.assertEqual(fullpath["annotated_tables"], 3)
        self.assertEqual(fullpath["f1"], 1.0)
        self.assertIsNone(report["summary"]["qa"]["markdown"])

    def test_all_three_axes_with_mocked_qa_transport(self):
        one = [self.cases[1].copy()]
        one[0]["qas"] = [
            {"question": "분기별 실적에서 매출 Q2는?", "answer": "120"}
        ]
        seen = []

        def mock_answer(question, context, method):
            seen.append((method, question, context))
            return "120" if "120" in context else "UNKNOWN"

        report = evaluate(
            one, "o200k_base", qa_mode="openai",
            top_k=1, answer_fn=mock_answer,
        )
        self.assertEqual(len(report["token_rows"]), 1)
        self.assertEqual(len(report["triple_rows"]), 2)
        self.assertEqual(len(report["qa_rows"]), 2)
        self.assertEqual(report["summary"]["qa"]["fullpath"]["exact_match"], 1.0)
        self.assertEqual(report["summary"]["qa"]["markdown"]["exact_match"], 1.0)
        self.assertEqual({entry[0] for entry in seen}, {"markdown", "fullpath"})

    def test_qa_requires_api_key_when_real_calls_enabled(self):
        with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
            evaluate(self.cases[:1], "o200k_base", qa_mode="openai", api_key=None)

    def test_missing_gold_not_counted_as_zero(self):
        case = dict(self.cases[3])
        report = evaluate([case], "o200k_base")
        self.assertIsNone(report["summary"]["triples"]["fullpath"])
        self.assertEqual(report["triple_rows"], [])

    def test_triple_counts_penalize_duplicate_facts(self):
        triple = (("매출", "Q1"), "100")
        scores = triple_metrics([triple, triple], [triple])
        self.assertEqual(scores["tp"], 1)
        self.assertEqual(scores["predicted"], 2)
        self.assertAlmostEqual(scores["f1"], 2 / 3)

    def test_markdown_row_header_reconstruction(self):
        markdown = "|  | Q1 | Q2 |\n|---|---|---|\n| 매출 | 100 | 120 |"
        triples = extract_markdown_triples(markdown)
        self.assertIn((("매출", "Q1"), "100"), triples)
        self.assertIn((("매출", "Q2"), "120"), triples)

    def test_fullpath_parser_ignores_empty_container_paths(self):
        found = extract_fullpath_triples("상위:\n  상위.값: 100\n")
        self.assertEqual(found, [(("상위", "값"), "100")])

    def test_lexical_retrieval_does_not_use_target_id(self):
        docs = [
            {"id": "a", "title": "매출 실적", "markdown": "Q1 100", "fullpath": "Q1: 100"},
            {"id": "b", "title": "직원 정보", "markdown": "나이 25", "fullpath": "나이: 25"},
        ]
        self.assertEqual(retrieve("직원 정보 나이", docs, "markdown", 1)[0]["id"], "b")

    def test_import_wtq_preserves_html_and_qa_not_fabricated_gold(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "csv" / "203-csv").mkdir(parents=True)
            (root / "csv" / "203-csv" / "1.html").write_text(
                "<table><tr><th>A</th></tr><tr><td>5</td></tr></table>",
                encoding="utf-8",
            )
            (root / "data" / "sample.tsv").write_text(
                "id\tutterance\tcontext\ttargetValue\n"
                "q1\tWhat is A?\tcsv/203-csv/1.csv\t5\n",
                encoding="utf-8",
            )
            data = convert(root, Path("data/sample.tsv"), limit=1)
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["qas"][0]["answer"], "5")
            self.assertNotIn("gold_triples", data[0])


if __name__ == "__main__":
    unittest.main()
