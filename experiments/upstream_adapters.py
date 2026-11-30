"""Public API adapters. No custom table parsing or paper-inspired substitutes."""
from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import importlib.util
import json
import os
import subprocess
import sys
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

TP_COMMIT = "8cf2329208b8299875944ce2934ec69dd85a668a"
TP_BLOB = "fd840495a10cc0d0d9876d829b96c626c4f14373"
TP_PATH = "table_meets_llm/utils/structured_data_linearize.py"
TP_METHODS = ("markdown", "markdown_grid", "html", "json", "xml", "latex", "nl_sep")
EXTRA_METHODS = (
    "htmlrag_clean", "numpy_array", "pandas_json_columns",
    "langchain_csvloader", "ltem_official",
    "proposed_fullpath", "proposed_compact",
    *("tableprovider_" + m + "_pandas_adapter" for m in TP_METHODS),
)


def tp_path():
    root = Path(os.environ["TABLEPROVIDER_ROOT"]).resolve()
    commit = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    if commit != TP_COMMIT:
        raise ValueError("TableProvider checkout must match " + TP_COMMIT)
    path = root / TP_PATH
    b = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()
    if blob != TP_BLOB:
        raise ValueError("Modified TableProvider serializer")
    return path


def frozen_proposed_path():
    path = Path(os.environ["PROPOSED_SOURCE"]).resolve()
    expected = os.environ["PROPOSED_SHA256"].lower()
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if len(expected) != 64 or actual != expected:
        raise ValueError("Proposed source SHA256 mismatch")
    return path, actual


def describe(method):
    if method in ("proposed_fullpath", "proposed_compact"):
        path, digest = frozen_proposed_path()
        return {"source": str(path), "source_sha256": digest,
                "scope": "proposed method, explicit user-selected frozen version",
                "api": ("html_table_to_multiline_text" if method == "proposed_fullpath"
                        else "html_table_to_compact_text"), "options": {}}
    sources = {
        "htmlrag_clean": ("htmlrag", "https://github.com/plageon/HtmlRAG",
                         "htmlrag.clean_html(html)", "paper component only"),
        "numpy_array": ("numpy", "https://numpy.org/doc/stable/reference/generated/numpy.array2string.html",
                        "numpy.array2string(df.columns.to_numpy(), threshold=sys.maxsize); numpy.array2string(df.to_numpy(), threshold=sys.maxsize)", "generic library baseline; not Bae reproduction"),
        "pandas_json_columns": ("pandas", "https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.to_json.html",
                                "df.to_json(orient='columns', force_ascii=False)", "generic column-oriented library baseline"),
        "langchain_csvloader": ("langchain-community", "https://reference.langchain.com/python/langchain-community/document_loaders/csv_loader/CSVLoader",
                               "CSVLoader(path, encoding='utf-8').load()", "public CSV loader; not TabLLM reproduction"),
        "ltem_official": ("ltem-core", "https://hugman.github.io/ltem/libraries",
                          "ltem.from_html(html); ltem.write(item.table)", "paper author reference serializer"),
    }
    if method in sources:
        package, source, api, scope = sources[method]
        info = {"source": source, "package": package, "version": metadata.version(package),
                "api": api, "scope": scope, "options": {}}
        if method in ("numpy_array", "pandas_json_columns", "langchain_csvloader"):
            info["input_adapter"] = "pandas.read_html(StringIO(html), flavor='lxml'); all frames"
            info["pandas_version"] = metadata.version("pandas")
        if method == "langchain_csvloader":
            info["input_adapter"] += "; df.to_csv(index=False); temporary UTF-8 file"
        if method == "numpy_array":
            info["input_adapter"] += "; native column array followed by native data array, separate parts"
        return info
    if method.startswith("tableprovider_") and method.endswith("_pandas_adapter"):
        path = tp_path()
        return {
            "source": "https://github.com/microsoft/TableProvider",
            "commit": TP_COMMIT, "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "api": "StructuredDataLinearize.retrieve_linear_function",
            "options": {"use_structure_mark": False, "add_grammar": False, "change_order": False},
            "scope": "official serializer with declared HTML-to-flat-input adapter; not full paper reproduction",
            "input_adapter": "pandas.read_html; str(column label), df.astype(str).values.tolist(); title/context/caption empty",
            "pandas_version": metadata.version("pandas"),
        }
    raise ValueError("Unknown upstream method: " + method)


def tableprovider_worker(html, method):
    """Process isolation: upstream constructor assigns pandas.DataFrame.to_xml.
    Never allow that assignment to affect other baseline methods.
    """
    import pandas as pd
    spec = importlib.util.spec_from_file_location("author_tableprovider", tp_path())
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parts = []
    for frame in pd.read_html(StringIO(html), flavor="lxml"):
        obj = {"title": "", "context": "", "table": {
            "header": frame.columns.map(str).tolist(),
            "rows": frame.astype(str).values.tolist(), "caption": "",
        }}
        parts.append(module.StructuredDataLinearize().retrieve_linear_function(
            method, False, False, False, obj
        ))
    return parts


def serialize_extra(method, html):
    if method in ("proposed_fullpath", "proposed_compact"):
        path, _ = frozen_proposed_path()
        spec = importlib.util.spec_from_file_location("frozen_proposed", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fn = ("html_table_to_multiline_text" if method == "proposed_fullpath"
              else "html_table_to_compact_text")
        return [getattr(module, fn)(html)], {}
    if method == "htmlrag_clean":
        from htmlrag import clean_html
        return [clean_html(html)], {}
    if method == "ltem_official":
        import ltem
        items = list(ltem.from_html(html))
        if not items:
            raise ValueError("LTEM returned no tables")
        return [ltem.write(item.table) for item in items], {
            "table_count": len(items),
            "warnings": [[str(w) for w in item.warnings] for item in items],
        }
    if method.startswith("tableprovider_") and method.endswith("_pandas_adapter"):
        name = method.removeprefix("tableprovider_").removesuffix("_pandas_adapter")
        if name not in TP_METHODS:
            raise ValueError(method)
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), name],
            input=html, text=True, encoding="utf-8", capture_output=True, check=True,
        )
        parts = json.loads(result.stdout)
        return parts, {"frame_count": len(parts)}
    if method in ("numpy_array", "pandas_json_columns", "langchain_csvloader"):
        import pandas as pd
        frames = pd.read_html(StringIO(html), flavor="lxml")
        parts = []
        for frame in frames:
            if method == "numpy_array":
                import numpy as np
                parts.append(np.array2string(frame.columns.to_numpy(), threshold=sys.maxsize))
                parts.append(np.array2string(frame.to_numpy(), threshold=sys.maxsize))
            elif method == "pandas_json_columns":
                parts.append(frame.to_json(orient="columns", force_ascii=False))
            else:
                from langchain_community.document_loaders import CSVLoader
                with TemporaryDirectory() as tmp:
                    path = Path(tmp) / "table.csv"
                    frame.to_csv(path, index=False, encoding="utf-8")
                    parts.extend(doc.page_content for doc in CSVLoader(
                        str(path), encoding="utf-8"
                    ).load())
        return parts, {"frame_count": len(frames)}
    raise ValueError(method)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in TP_METHODS:
        raise SystemExit("Expected an official TableProvider method")
    print(json.dumps(tableprovider_worker(sys.stdin.read(), sys.argv[1]), ensure_ascii=False))
