"""Ensure evaluation reads exactly the saved output, with no legacy Grid."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import importlib.util
import subprocess
import sys
from unittest.mock import patch

from experiments import serialize_upstream as ser
from experiments import evaluate_upstream_outputs as ev


class FrozenOutputTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("langchain_text_splitters"),
                         "install langchain-text-splitters to test recursive mode")
    def test_recursive_matches_public_api_without_proposed_import(self):
        # Fresh process: reject even importing the proposed parser.
        code = r'''
import sys
from importlib.abc import MetaPathFinder
class DenyProposed(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "html_table" or fullname.endswith(".html_table"):
            raise AssertionError("Forbidden proposed parser import")
sys.meta_path.insert(0, DenyProposed())
from experiments import evaluate_upstream_outputs as ev
from langchain_text_splitters import RecursiveCharacterTextSplitter
from types import SimpleNamespace
args = SimpleNamespace(retrieval="bm25", chunk_tokens=32, chunk_overlap=8)
engine = ev.RecursiveEngine(args)
official = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
    encoding_name="cl100k_base", chunk_size=32, chunk_overlap=8,
    strip_whitespace=False, disallowed_special=())
for text in ("name,value\n" + "abc,123\n" * 100,
             "<table>" + "<tr><td>abc</td></tr>" * 100 + "</table>",
             '[{"name":"abc","value":123}]' * 100,
             "name: abc\nvalue: 123\n\n" * 100):
    docs = {"text": text, "title": "T"}
    chunks = engine.chunk("t", docs)
    assert len(chunks) > 1
    assert [x["text"] for x in chunks] == [
        "Title: T\n" + x for x in official.split_text(text)]
    assert all(x["table_id"] == "t" for x in chunks)
assert "html_table" not in sys.modules
'''
        subprocess.run([sys.executable, "-c", code], check=True,
                       cwd=Path(__file__).resolve().parents[1])

    def test_frozen_bm25_no_grid_or_renderer(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data.json"
            raw = "<table><tr><td>A</td><td>123</td></tr></table>"
            data.write_text(json.dumps([{"id": "t", "title": "Example", "html": raw,
                                         "qas": [{"qid": "q", "question": "What is A?", "answer": "123"}]}]))
            serial = root / "serial"
            self.assertEqual(ser.run(data, ["html_original"], serial), 0)
            method = serial / "html_original"
            _, docs, _, _, _ = ev.load_frozen(data, method)
            self.assertEqual(docs["t"]["text"], raw)
            out = root / "retrieval"
            args = ["evaluate_upstream_outputs.py", "--dataset", str(data),
                    "--serializations", str(method), "--out-dir", str(out),
                    "--retrieval", "bm25", "--qa-mode", "skip"]
            with patch.object(ev.ev, "Grid", side_effect=AssertionError("Forbidden Grid")), \
                 patch.object(ev.ev, "render", side_effect=AssertionError("Forbidden renderer")), \
                 patch.object(ev.ev, "make_retrieval_doc", side_effect=AssertionError("Forbidden adapter")), \
                 patch("sys.argv", args):
                ev.main()
            summary = json.loads((out / "summary.json").read_text())[0]
            self.assertEqual(summary["retrieval_n"], 1)
            self.assertEqual(summary["recall_at_k"], 1)
            self.assertTrue(json.loads((out / "manifest.json").read_text())["complete"])
            with (method / "serializations.jsonl").open("a") as f:
                f.write("\n")
            with self.assertRaises(ValueError):
                ev.load_frozen(data, method)


if __name__ == "__main__":
    unittest.main()
