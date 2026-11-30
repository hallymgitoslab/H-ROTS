#!/usr/bin/env python3
"""Compare six HTML table preprocessing approaches without changing html_table.py.
Outputs are representations, not QA or semantic-structure accuracy.
HtmlRAG clean_html is NOT the full HtmlRAG pruning pipeline.
"""
import argparse
import csv
import importlib.util
import io
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def jsonl(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)

def gather(paths):
    result = {}
    for path in paths:
        for row in jsonl(path):
            tid = row["table_id"]
            if tid not in result:
                result[tid] = {"table_id": tid, "complexity": row.get("complexity"),
                               "pattern": row.get("pattern"), "html": row["html"], "qa": []}
            if result[tid]["html"] != row["html"]:
                raise ValueError("Conflicting HTML for " + tid)
            result[tid]["qa"].append({"id": row["id"], "question": row["question"], "answer": row["answer"]})
    return result

def tree(table, depth=0):
    if depth > 30:
        raise ValueError("Nested table depth > 30")
    rows = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            elements = []
            for el in cell.elements:
                typ = type(el).__name__
                if typ == "TRef":
                    elements.append({"kind": "table_ref", "table": tree(el.table, depth + 1)})
                elif typ == "TLink":
                    elements.append({"kind": "link", "text": el.text, "href": el.href})
                else:
                    elements.append({"kind": "text", "text": el.text})
            cells.append({"header": bool(cell.header), "elements": elements})
        rows.append({"group": row.group, "cells": cells})
    return {"id": table.id, "rows": rows}

def flat_json(table):
    rows = list(csv.reader(io.StringIO(table.to_csv())))
    if not rows:
        return []
    header = bool(table.rows) and any(c.header for c in table.rows[0].cells)
    if header:
        names = [x.strip() or "COL_" + str(i) for i, x in enumerate(rows[0])]
        values = rows[1:]
    else:
        names = ["COL_" + str(i) for i in range(max(map(len, rows)))]
        values = rows
    records = []
    for line in values:
        record = {}
        for i, value in enumerate(line):
            name = names[i] if i < len(names) else "COL_" + str(i)
            if name in record:
                name = name + "__" + str(i)
            record[name] = value
        records.append(record)
    return records

def ok(value, **fields):
    return {"status": "ok", "text": value,
            "chars": len(value), "bytes_utf8": len(value.encode("utf-8")), **fields}

def skip(reason):
    return {"status": "skipped", "text": None, "reason": reason}

def error(exc):
    return {"status": "error", "text": None,
            "reason": type(exc).__name__ + ": " + str(exc)}

def load_external(path):
    result = {}
    if path:
        for row in jsonl(path):
            tid = row.get("table_id") or row.get("id")
            if not tid:
                raise ValueError("HtmlRAG external JSONL needs table_id")
            tid = tid.split("-Q")[0]
            output = next((row[key] for key in ("htmlrag_output", "output", "text")
                           if isinstance(row.get(key), str)), None)
            if output is None:
                raise ValueError("Missing HTMLRAG text/output field")
            if tid in result and result[tid] != output:
                raise ValueError("Conflicting HtmlRAG output for " + tid)
            result[tid] = output
    return result

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--module", default="html_table.py")
    p.add_argument("--cases", action="append")
    p.add_argument("--show", default="C01,C02,C03,C04,C05")
    p.add_argument("--out-prefix", default="comparison_all_formats")
    p.add_argument("--htmlrag-results")
    p.add_argument("--skip-htmlrag-clean", action="store_true")
    args = p.parse_args()

    paths = [Path(p) for p in args.cases] if args.cases else [
        HERE / "table_complexity_probe.jsonl", HERE / "table_complexity_extra.jsonl"]
    cases = gather(paths)
    spec = importlib.util.spec_from_file_location("table_preprocessor_under_test", args.module)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot import " + args.module)
    ours = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ours)
    full_htmlrag = load_external(args.htmlrag_results)

    try:
        from table2rules import process_tables_with_stats
        rules_err = None
    except Exception as exc:
        process_tables_with_stats, rules_err = None, str(exc)
    try:
        from html_table_takeout import parse_html
        takeout_err = None
    except Exception as exc:
        parse_html, takeout_err = None, str(exc)
    if args.skip_htmlrag_clean:
        clean_html, htmlrag_err = None, "disabled by --skip-htmlrag-clean"
    else:
        try:
            from htmlrag import clean_html
            htmlrag_err = None
        except Exception as exc:
            clean_html, htmlrag_err = None, str(exc)

    results = []
    for case in cases.values():
        html, tid = case["html"], case["table_id"]
        fmt = {"raw_html": ok(html)}
        try:
            data = ours.process_html_table_be(html)
            payload = json.dumps(data, ensure_ascii=False)
            fmt["ours_json"] = ok(payload)
            fmt["ours_hierarchical"] = ok(ours.json_to_multiline_text(payload))
        except Exception as exc:
            fmt["ours_json"] = fmt["ours_hierarchical"] = error(exc)

        if process_tables_with_stats is None:
            fmt["table2rules"] = skip("Install table2rules: " + rules_err)
        else:
            try:
                output, report = process_tables_with_stats(html)
                fmt["table2rules"] = ok(output, render_modes=[t.render_mode for t in report.tables])
            except Exception as exc:
                fmt["table2rules"] = error(exc)

        if parse_html is None:
            for name in ("takeout_csv", "json_flat_records", "takeout_tree_json"):
                fmt[name] = skip("Install html-table-takeout: " + takeout_err)
        else:
            try:
                parsed = parse_html(html)
                if not parsed:
                    raise ValueError("No top-level table")
                fmt["takeout_csv"] = ok("\n\n".join(t.to_csv().rstrip("\n") for t in parsed))
                fmt["json_flat_records"] = ok(json.dumps(
                    [flat_json(t) for t in parsed], ensure_ascii=False, indent=2))
                fmt["takeout_tree_json"] = ok(json.dumps(
                    [tree(t) for t in parsed], ensure_ascii=False, indent=2))
            except Exception as exc:
                for name in ("takeout_csv", "json_flat_records", "takeout_tree_json"):
                    fmt[name] = error(exc)

        if clean_html is None:
            fmt["htmlrag_clean_only"] = skip("Optional htmlrag clean_html: " + htmlrag_err)
        else:
            try:
                fmt["htmlrag_clean_only"] = ok(str(clean_html(html)))
            except Exception as exc:
                fmt["htmlrag_clean_only"] = error(exc)
        fmt["htmlrag_full_external"] = (
            ok(full_htmlrag[tid]) if tid in full_htmlrag
            else skip("Requires real FULL HtmlRAG output via --htmlrag-results"))
        results.append({**case, "formats": fmt})

    out_jsonl = Path(args.out_prefix + ".jsonl")
    out_md = Path(args.out_prefix + ".md")
    with out_jsonl.open("w", encoding="utf-8") as f:
        for item in results:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    with out_md.open("w", encoding="utf-8") as f:
        f.write("# HTML table preprocessing comparison\n\n")
        f.write("These outputs are representations, NOT QA accuracy. "
                "HtmlRAG cleaning is NOT full HtmlRAG. "
                "Takeout's TRef tree preserves nested tables.\n\n")
        for item in results:
            f.write("## " + item["table_id"] + " / " + item["pattern"] + "\n\n")
            for qa in item["qa"]:
                f.write("- Q: " + qa["question"] + " / Gold: " + qa["answer"] + "\n")
            for name, val in item["formats"].items():
                f.write("\n### " + name + " (" + val["status"] + ")\n\n")
                if val["status"] == "ok":
                    f.write("~~~text\n" + val["text"].replace("~~~", "~ ~ ~") + "\n~~~\n\n")
                else:
                    f.write("Reason: " + val["reason"] + "\n")
    print("Tables:", len(results), "QA:", sum(len(r["qa"]) for r in results))
    print("Saved:", out_jsonl, out_md)
    print("Success means convertible, not structure-preserving or QA-correct.")
    keys = list(results[0]["formats"]) if results else []
    for name in keys:
        values = [r["formats"][name] for r in results]
        print(f'{name:23} ok={sum(v["status"]=="ok" for v in values)} '
              f'skip={sum(v["status"]=="skipped" for v in values)} '
              f'error={sum(v["status"]=="error" for v in values)}')
    selection = set(cases) if args.show == "all" else (
        set() if args.show == "none" else set(x.strip() for x in args.show.split(",")))
    for item in results:
        if item["table_id"] not in selection:
            continue
        print("\n" + "=" * 60 + "\n" + item["table_id"] + " " + item["pattern"])
        for name in ("ours_hierarchical", "ours_json", "json_flat_records",
                     "takeout_csv", "table2rules", "takeout_tree_json",
                     "htmlrag_clean_only", "htmlrag_full_external"):
            value = item["formats"][name]
            print("\n[" + name + "] " + value["status"])
            if value["status"] == "ok":
                output = value["text"]
                print(output[:650] + ("\n... full in .md" if len(output) > 650 else ""))
            else:
                print(value["reason"])

if __name__ == "__main__":
    main()
