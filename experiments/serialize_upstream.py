#!/usr/bin/env python3
"""Independent upstream-only serialization stage. No proposed parser or Grid.

This is a preprocessing runner, not a reproduction of a complete paper's RAG.
Each input HTML string is passed unchanged to its public library API. For
multi-frame pandas output, native strings are retained individually; joining
them with two newlines is explicit document framing, not table preprocessing.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import json
import platform
import sys
from collections import Counter
from io import StringIO
from pathlib import Path

if __package__:
    from . import upstream_adapters as extra
    from . import paper_reproductions as paper
else:
    import upstream_adapters as extra
    import paper_reproductions as paper

PANDAS_METHODS = {
    "pandas_csv": ("to_csv", {"index": False}),
    "pandas_json_split": ("to_json", {"orient": "split", "index": False, "force_ascii": False}),
    "pandas_json_records": ("to_json", {"orient": "records", "force_ascii": False}),
    "pandas_xml": ("to_xml", {"index": False}),
    "pandas_latex": ("to_latex", {"index": False}),
    "pandas_markdown": ("to_markdown", {"index": False}),
    "pandas_markdown_grid": ("to_markdown", {"index": False, "tablefmt": "grid"}),
}
METHODS = ("html_original", *PANDAS_METHODS, "table2rules_official", *extra.EXTRA_METHODS, *paper.METHODS)
PENDING = {
    "Table Meets LLM / TAP4LLM full pipeline": "Author serializer is wired with a declared Pandas input adapter; full pipeline not reproduced.",
    "HtmlRAG full pipeline": "Separate query-dependent author CLI; not a serializer-only result.",
    "SpreadsheetLLM full CoS": "Eq. 2/6 independently implemented; full workbook detection and CoS are not reproduced.",
    "Song full RAG": "Fig. 4/6 independent reproduction requires source-only annotations; original DPR/UCC/DTC pipeline not reproduced.",
}
FRAME_SEPARATOR = "\n\n"


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_text(text):
    return sha_bytes(text.encode("utf-8"))


def upstream_metadata(method):
    if method in paper.METHODS:
        return paper.describe(method)
    if method in extra.EXTRA_METHODS:
        return extra.describe(method)
    if method == "html_original":
        return {"source": "identity", "api": "input HTML unchanged", "options": {}}
    if method in PANDAS_METHODS:
        fn, options = PANDAS_METHODS[method]
        return {
            "source": "https://github.com/pandas-dev/pandas",
            "documentation": "https://pandas.pydata.org/docs/reference/api/pandas.read_html.html",
            "version": metadata.version("pandas"),
            "read_api": "pandas.read_html(StringIO(html), flavor='lxml')",
            "api": "DataFrame." + fn,
            "options": dict(options),
            "frame_policy": "all frames in returned order",
            "framing_separator": FRAME_SEPARATOR,
        }
    if method == "table2rules_official":
        return {
            "source": "https://github.com/PebbleRoad/table2rules",
            "version": metadata.version("table2rules"),
            "api": "table2rules.process_tables_with_stats(html)",
            "options": {},
        }
    raise ValueError("Unverified or unsupported method: " + method)


def serialize(method, html):
    if not isinstance(html, str):
        raise TypeError("Source HTML must be a string")
    if method in paper.METHODS:
        return paper.serialize(method, html)
    if method in extra.EXTRA_METHODS:
        return extra.serialize_extra(method, html)
    if method == "html_original":
        return [html], {}
    if method in PANDAS_METHODS:
        import pandas as pd
        fn, options = PANDAS_METHODS[method]
        frames = pd.read_html(StringIO(html), flavor="lxml")
        if not frames:
            raise ValueError("Upstream parser returned no frames")
        # No header inference, type coercion, fill, span expansion, filtering,
        # index reset, or cell correction outside the upstream implementation.
        parts = [getattr(frame, fn)(**options) for frame in frames]
        return parts, {"frame_count": len(frames)}
    if method == "table2rules_official":
        from table2rules import process_tables_with_stats
        text, report = process_tables_with_stats(html)
        reports = [
            {"table_index": t.table_index, "render_mode": t.render_mode,
             "reasons": [str(reason) for reason in t.reasons]}
            for t in report.tables
        ]
        if not reports or any(r["render_mode"] == "skipped" for r in reports):
            raise ValueError("Upstream reported missing/skipped tables: " + json.dumps(reports))
        # Preserve upstream's own flat/passthrough modes, but report them.
        return [text], {"table_reports": reports}
    raise ValueError("Unverified or unsupported method: " + method)


def json_write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def jsonl_write(path, rows):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_dataset(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    tables = data["tables"] if isinstance(data, dict) else data
    if not isinstance(tables, list) or not tables:
        raise ValueError("Expected a nonempty list of tables")
    ids = [str(t["id"]) for t in tables]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate table IDs")
    for table in tables:
        if not isinstance(table["html"], str):
            raise TypeError("Invalid HTML at " + str(table["id"]))
    return tables, sha_bytes(raw)


def run(dataset, methods, out_dir):
    tables, dataset_sha = load_dataset(dataset)
    out_dir.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "upstream-only-serialization-v1",
        "stage": "serialization_only",
        "dataset_path": str(dataset.resolve()),
        "dataset_sha256": dataset_sha,
        "runner_sha256": sha_bytes(Path(__file__).read_bytes()),
        "adapter_sha256": sha_bytes(Path(extra.__file__).read_bytes()),
        "paper_reproductions_sha256": sha_bytes(Path(paper.__file__).read_bytes()),
        "python": sys.version,
        "platform": platform.platform(),
        "dependencies": sorted(
            [{"name": d.metadata["Name"], "version": d.version}
             for d in metadata.distributions()],
            key=lambda d: (str(d["name"]).lower(), d["version"]),
        ),
        "requested_tables": len(tables),
        "input_scope": "unchanged HTML field per source document; all upstream frames retained",
        "methods": {},
        "pending_paper_reproductions": PENDING,
        "complete": False,
    }
    json_write(out_dir / "manifest.json", manifest)
    for method in methods:
        folder = out_dir / method
        folder.mkdir()
        rows, failures = [], []
        modes = Counter()
        try:
            info = upstream_metadata(method)
        except Exception as exc:
            info = {"initialization_error": repr(exc)}
            failures = [{"id": str(t["id"]), "error": repr(exc),
                         "html_sha256": sha_text(t["html"])} for t in tables]
        else:
            for t in tables:
                tid, html = str(t["id"]), t["html"]
                try:
                    parts, stats = serialize(method, html)
                    if not parts or any(not isinstance(p, str) for p in parts):
                        raise ValueError("Invalid upstream output")
                    text = FRAME_SEPARATOR.join(parts)
                    if not text.strip():
                        raise ValueError("Empty upstream output")
                    for report in stats.get("table_reports", []):
                        modes[report["render_mode"]] += 1
                    rows.append({
                        "id": tid, "text": text, "parts": parts,
                        "html_sha256": sha_text(html), "text_sha256": sha_text(text),
                        "part_sha256": [sha_text(p) for p in parts],
                        "upstream_stats": stats,
                    })
                except Exception as exc:
                    failures.append({"id": tid, "html_sha256": sha_text(html),
                                     "error": repr(exc)})
        complete = not failures and len(rows) == len(tables)
        # Partial outputs never have the production filename.
        output = folder / ("serializations.jsonl" if complete else "partial_serializations.jsonl")
        jsonl_write(output, rows)
        jsonl_write(folder / "failures.jsonl", failures)
        manifest["methods"][method] = {
            **info, "requested": len(tables), "serialized": len(rows),
            "failed": len(failures), "complete": complete,
            "render_modes": dict(modes),
            "output": str(output.relative_to(out_dir)),
            "output_sha256": sha_bytes(output.read_bytes()),
        }
        json_write(out_dir / "manifest.json", manifest)
        print(f"{method}: {len(rows)}/{len(tables)}; failures={len(failures)}", flush=True)
    manifest["complete"] = all(m["complete"] for m in manifest["methods"].values())
    json_write(out_dir / "manifest.json", manifest)
    return 0 if manifest["complete"] else 2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--methods", nargs="+", choices=METHODS, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()
    if len(args.methods) != len(set(args.methods)):
        p.error("Duplicate methods")
    return run(args.dataset, args.methods, args.out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
