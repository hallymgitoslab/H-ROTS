"""Public API identity checks; no gold-derived or custom parser fixtures."""
import hashlib
import importlib.util
import os
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from experiments import serialize_upstream as runner
from experiments import upstream_adapters as adapters

HTML = "<table><thead><tr><th>name</th><th>value</th></tr></thead><tbody><tr><td>x</td><td>1</td></tr></tbody></table>"
SPANS = '<table><thead><tr><th rowspan="2">Name</th><th colspan="2">Year</th></tr><tr><th>2023</th><th>2024</th></tr></thead><tbody><tr><td>x</td><td>1</td><td>2</td></tr></tbody></table>'


class OfficialAdaptersTest(unittest.TestCase):
    def test_numpy_public_api(self):
        import numpy as np
        import pandas as pd
        df = pd.read_html(StringIO(HTML), flavor="lxml")[0]
        expected = [np.array2string(df.columns.to_numpy(), threshold=sys.maxsize),
                    np.array2string(df.to_numpy(), threshold=sys.maxsize)]
        self.assertEqual(runner.serialize("numpy_array", HTML)[0], expected)

    def test_columns_public_api(self):
        import pandas as pd
        df = pd.read_html(StringIO(HTML), flavor="lxml")[0]
        self.assertEqual(runner.serialize("pandas_json_columns", HTML)[0],
                         [df.to_json(orient="columns", force_ascii=False)])

    def test_langchain_public_api(self):
        import pandas as pd
        from langchain_community.document_loaders import CSVLoader
        df = pd.read_html(StringIO(HTML), flavor="lxml")[0]
        with tempfile.TemporaryDirectory() as tmp:
            csv = Path(tmp) / "input.csv"
            df.to_csv(csv, index=False, encoding="utf-8")
            expected = [d.page_content for d in CSVLoader(str(csv), encoding="utf-8").load()]
        self.assertEqual(runner.serialize("langchain_csvloader", HTML)[0], expected)

    def test_ltem_reference_api(self):
        import ltem
        expected = [ltem.write(item.table) for item in ltem.from_html(SPANS)]
        self.assertTrue(expected)
        self.assertEqual(runner.serialize("ltem_official", SPANS)[0], expected)

    def test_tableprovider_original_nl_sep_and_isolation(self):
        import pandas as pd
        self.assertTrue(adapters.tp_path().is_file())
        original = pd.DataFrame.to_xml
        parts, _ = runner.serialize("tableprovider_nl_sep_pandas_adapter", HTML)
        self.assertEqual(parts, ["\n\n\nname|value\nx|1\n\nThe answer is "])
        self.assertIs(pd.DataFrame.to_xml, original)

    def test_frozen_source_hash_and_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "html_table.py"
            path.write_text("def html_table_to_multiline_text(html):\n    return html\n", encoding="utf-8")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch.dict(os.environ, {"PROPOSED_SOURCE": str(path), "PROPOSED_SHA256": digest}):
                self.assertEqual(runner.serialize("proposed_fullpath", HTML)[0], [HTML])
            with patch.dict(os.environ, {"PROPOSED_SOURCE": str(path), "PROPOSED_SHA256": "0"*64}):
                with self.assertRaises(ValueError):
                    runner.serialize("proposed_fullpath", HTML)

    @unittest.skipUnless(importlib.util.find_spec("htmlrag"), "HtmlRAG separate model environment")
    def test_htmlrag_clean_api(self):
        from htmlrag import clean_html
        self.assertEqual(runner.serialize("htmlrag_clean", HTML)[0], [clean_html(HTML)])

    def test_no_custom_legacy_aliases(self):
        for name in ("row_kv", "column_major", "hierarchical_md", "cell_coordinates",
                     "song_header_nodes", "song_transposed_nodes", "inverted_index", "htmlrag_blocks"):
            self.assertNotIn(name, runner.METHODS)


if __name__ == "__main__":
    unittest.main()
