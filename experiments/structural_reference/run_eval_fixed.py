"""Frozen V4 HiTab structural reference agreement (paper Section V-I).

Portable adaptation of run_eval_fixed.py used for the reported experiment.
Run with the original V4 parser and experimental HiTab JSON; no LLM calls.
"""
import argparse
import sys
import json
import re
import hashlib
import unicodedata
import importlib.util
import zipfile
from pathlib import Path
from datetime import datetime
from collections import defaultdict, Counter
from bs4 import BeautifulSoup

args = argparse.ArgumentParser(description=__doc__)
args.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[2])
args.add_argument("--hitab-zip", type=Path, required=True)
args.add_argument("--parser", type=Path)
args.add_argument("--dataset", type=Path)
args.add_argument("--frozen-output", type=Path)
args.add_argument("--out", type=Path, default=Path(__file__).parent / datetime.now().strftime("results_%Y%m%d_%H%M%S"))
a = args.parse_args()
PROJECT = a.project.resolve()
PARSER = (a.parser or PROJECT / "html_table.py").resolve()
DATASET = (a.dataset or PROJECT / "dataset/hitab.json").resolve()
OUT = a.out.resolve()
FROZEN = "84d5e83d82e4d5b0261f234b653a9c106b796f89d77feb9ebad012bc0c8a128f"
DATASET_SHA = "204b0d0c2d33a1a62ecf7aa1dd46edd229b42a329f1ba86eb96d368d7c312f6e"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def norm(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(value if value is not None else ""))).strip().casefold()

def save_json(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def save_jsonl(name, data):
    with (OUT / name).open("w", encoding="utf-8") as f:
        for record in data:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

if sha(PARSER.read_bytes()) != FROZEN:
    raise SystemExit("V4 parser hash mismatch: use the frozen paper parser via --parser")
if sha(DATASET.read_bytes()) != DATASET_SHA:
    raise SystemExit("Dataset hash mismatch: use the original paper HiTab JSON via --dataset")

sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PARSER.parent))
spec = importlib.util.spec_from_file_location("hrots", PARSER)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
dataset = json.loads(DATASET.read_text())
if isinstance(dataset, dict):
    dataset = dataset["tables"]
assert len(dataset) == 100
assert len({str(t["id"]) for t in dataset}) == 100

frozen_path = a.frozen_output or PROJECT / "experiment_v4/preprocessed/hitab/proposed_fullpath/serializations.jsonl"
frozen = {}
if frozen_path.exists():
    frozen = {str(x["id"]): x for x in map(json.loads, frozen_path.read_text().splitlines())}
    assert set(frozen) == {str(t["id"]) for t in dataset}
elif a.frozen_output:
    raise SystemExit(f"Missing specified frozen output: {frozen_path}")
else:
    print("WARNING: stored FullPath output not available; output-identity audit against stored experiment cannot be performed.")

class Traced(str):
    def __new__(cls, value, coord):
        obj = super().__new__(cls, value)
        obj.coord = coord
        return obj

def grid(soup):
    table = soup.find("table")
    if table is None or table.find("table"):
        raise ValueError("Missing or nested table")
    rows = [r for r in table.find_all("tr") if r.find_parent("table") is table]
    return m._cell_origin_grid(rows)

def coords(g):
    lookup = {}
    for r, row in enumerate(g):
        for c, tag in enumerate(row):
            if tag is not None:
                lookup.setdefault(id(tag), (r, c))
    return lookup

def serialize_body(html):
    soup = BeautifulSoup(html, "html.parser")
    m._remove_comments(soup)
    table = soup.find("table")
    return str(table) if table is not None else html

def reference_structure(raw):
    mat = raw["texts"]
    nr, nc = len(mat), len(mat[0])
    assert all(len(row) == nc for row in mat)
    h, w = raw["top_header_rows_num"], raw["left_header_columns_num"]
    assert 0 <= h <= nr and 0 <= w <= nc
    origin = {(r, c): (r, c) for r in range(nr) for c in range(nc)}
    spans, occupied = {}, set()
    for s in raw["merged_regions"]:
        r0, r1 = s["first_row"], s["last_row"]
        c0, c1 = s["first_column"], s["last_column"]
        assert 0 <= r0 <= r1 < nr
        assert 0 <= c0 <= c1 < nc
        cells = {(r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)}
        assert not cells.intersection(occupied)
        occupied.update(cells)
        spans[(r0, c0)] = (r0, r1, c0, c1)
        for cell in cells:
            origin[cell] = (r0, c0)

    def index_tree(root, axis):
        paths = defaultdict(set)
        def visit(node, parent):
            r, c = node["row_index"], node["column_index"]
            if (r, c) == (-1, -1):
                path = parent
            else:
                pos = origin[(r, c)]
                rr, cc = pos
                path = parent if parent and parent[-1] == pos else parent + (pos,)
                r0, r1, c0, c1 = spans.get(pos, (rr, rr, cc, cc))
                indexes = range(c0, c1 + 1) if axis == "column" else range(r0, r1 + 1)
                for i in indexes:
                    paths[i].add(path)
            for child in node.get("children", []):
                visit(child, path)
        visit(root, ())
        return paths

    top = index_tree(raw["top_root"], "column")
    left = index_tree(raw["left_root"], "row")

    def resolve(paths, index, absent):
        candidates = paths.get(index, set())
        if not candidates:
            return [], absent
        maximal = [p for p in candidates if not any(len(q) > len(p) and q[:len(p)] == p for q in candidates)]
        if len(maximal) != 1:
            return [], False
        result = [{"coord": list(pos), "label": mat[pos[0]][pos[1]]} for pos in maximal[0]]
        return result, all(norm(x["label"]) for x in result)

    references = []
    for r in range(h, nr):
        for c in range(w, nc):
            if origin[(r, c)] != (r, c) or not norm(mat[r][c]):
                continue
            rh, rok = resolve(left, r, w == 0)
            ch, cok = resolve(top, c, h == 0)
            merged = spans.get((r, c), (r, r, c, c)) != (r, r, c, c)
            status = "merged_data_review" if merged else "ok" if rok and cok else "unresolved_reference"
            references.append({
                "cell": [r, c], "value": mat[r][c], "row_headers": rh, "column_headers": ch,
                "row_context": [x["label"] for x in rh], "column_path": [x["label"] for x in ch], "status": status
            })
    return references, origin

def verify_identity(html, raw, origin):
    g = grid(m._parse_table_document(html))
    mat, lookup = raw["texts"], coords(g)
    if len(g) != len(mat):
        raise ValueError("Row count mismatch")
    for r, row in enumerate(g):
        if len(row) != len(mat[r]):
            raise ValueError("Column count mismatch")
        for c, tag in enumerate(row):
            rr, cc = origin[(r, c)]
            expected = norm(mat[rr][cc])
            actual = norm(m.process_cell(tag)) if tag is not None else ""
            if actual != expected:
                raise ValueError(f"Cell mismatch: {r},{c}")
            if tag is not None:
                if lookup[id(tag)] != (rr, cc):
                    raise ValueError(f"Span mismatch: {r},{c}")
            elif expected or (rr, cc) != (r, c):
                raise ValueError(f"Missing cell: {r},{c}")

def infer(html):
    original = m.process_html_table_be(html)
    parse, cell, normalize = m._parse_table_document, m.process_cell, m._normalize_value_for_storage
    lookup, keep = {}, []
    def traced_parse(text):
        soup = parse(text)
        if not keep:
            keep.append(soup)
            lookup.update(coords(grid(soup)))
        return soup
    def traced_cell(tag):
        value, pos = cell(tag), lookup.get(id(tag))
        if isinstance(value, str) and pos is not None:
            return Traced(value, pos)
        return value
    def traced_normalize(value):
        result = normalize(value)
        if isinstance(value, Traced) and isinstance(result, str):
            return Traced(result, value.coord)
        return result
    try:
        m._parse_table_document = traced_parse
        m.process_cell = traced_cell
        m._normalize_value_for_storage = traced_normalize
        traced = m.process_html_table_be(html)
    finally:
        m._parse_table_document = parse
        m.process_cell = cell
        m._normalize_value_for_storage = normalize
    if json.dumps(original, ensure_ascii=False) != json.dumps(traced, ensure_ascii=False):
        raise ValueError("Tracing changed parser output")
    result = defaultdict(list)
    for i, record in enumerate(traced):
        if not isinstance(record, dict):
            continue
        fields = [{"key": str(k), "value": str(v), "cell": list(v.coord) if isinstance(v, Traced) else None}
                  for k, v in record.items() if isinstance(v, str)]
        for field in fields:
            if field["cell"] is not None:
                result[tuple(field["cell"])].append({**field, "record_index": i, "fields": fields})
    return result

def parts(value):
    return [norm(x) for x in str(value).split(".") if norm(x)]

def contains(key, labels):
    actual, offset = parts(key), 0
    for label in labels:
        wanted = parts(label)
        if not wanted:
            return False
        for i in range(offset, len(actual) - len(wanted) + 1):
            if actual[i:i + len(wanted)] == wanted:
                offset = i + len(wanted)
                break
        else:
            return False
    return True

METRICS = ["value_match", "column_path_contained", "row_path_contained", "row_context_covered",
           "strict_combined_key_match", "explicit_path_agreement", "contextual_agreement"]

def score(ref, observations):
    if not observations:
        return {"status": "untraced"}
    if len({(p["record_index"], p["key"], p["value"]) for p in observations}) != 1:
        return {"status": "multiple_emissions"}
    pred = observations[0]
    key = pred["key"]
    value_ok = norm(pred["value"]) == norm(ref["value"])
    col_ok = contains(key, ref["column_path"])
    row_ok = contains(key, ref["row_context"])
    siblings = {(tuple(f["cell"]), norm(f["value"])) for f in pred["fields"] if f["cell"] is not None and f["key"] != key}
    context_ok = all(contains(key, [h["label"]]) or (tuple(h["coord"]), norm(h["label"])) in siblings for h in ref["row_headers"])
    expected = [p for label in ref["row_context"] + ref["column_path"] for p in parts(label)]
    return {"status": "mapped", "value_match": value_ok, "column_path_contained": col_ok,
            "row_path_contained": row_ok, "row_context_covered": context_ok,
            "strict_combined_key_match": value_ok and parts(key) == expected,
            "explicit_path_agreement": value_ok and col_ok and row_ok,
            "contextual_agreement": value_ok and col_ok and context_ok, "prediction": pred}

required = {"top_root", "left_root", "texts", "merged_regions", "top_header_rows_num", "left_header_columns_num"}
assert zipfile.is_zipfile(a.hitab_zip), f"Invalid archive: {a.hitab_zip}"
zf = zipfile.ZipFile(a.hitab_zip)
reference_index = defaultdict(list)
for name in zf.namelist():
    if name.endswith(".json"):
        reference_index[Path(name).stem].append(name)
print("Indexed HiTab IDs:", len(reference_index))

def load_reference(rawid):
    valid = []
    for name in reference_index.get(rawid, []):
        data = zf.read(name)
        obj = json.loads(data)
        if isinstance(obj, dict) and required <= obj.keys():
            valid.append((data, obj))
    if not valid:
        raise ValueError(f"No valid reference: {rawid}")
    if len({sha(data) for data, _ in valid}) != 1:
        raise ValueError(f"Ambiguous reference: {rawid}")
    return valid[0]

missing = []
for table in dataset:
    rawid = str(table["id"]).removeprefix("hitab:")
    try:
        load_reference(rawid)
    except Exception as e:
        missing.append((rawid, str(e)))
print(f"Reference lookup: {len(dataset)-len(missing)}/{len(dataset)}")
for item in missing[:20]:
    print("Missing:", item)
if missing:
    raise SystemExit("Reference preflight failed")

OUT.mkdir(parents=True, exist_ok=False)
trees, references, predictions, details, audits, per_table = [], [], [], [], [], {}
for idx, table in enumerate(dataset, 1):
    tid = str(table["id"])
    rawid, html = tid.removeprefix("hitab:"), table["html"]
    counts = Counter()
    per_table[tid] = counts
    audit = {"table_id": tid, "status": "ok", "html_sha256": sha(html.encode())}
    try:
        raw_bytes, raw = load_reference(rawid)
        audit["reference_sha256"] = sha(raw_bytes)
        refs, origin = reference_structure(raw)
        trees.append({"table_id": tid, **raw})
        references.extend({"table_id": tid, **r} for r in refs)
        counts["reference_cells"] = len(refs)
        counts["eligible"] = sum(r["status"] == "ok" for r in refs)
    except Exception as e:
        audit.update(status="reference_error", error=str(e))
        audits.append(audit)
        print(f"[{idx}/100] {tid}: REFERENCE ERROR: {e}", flush=True)
        continue
    by_cell = {}
    try:
        body = serialize_body(html)
        verify_identity(body, raw, origin)
        if frozen:
            fr = frozen[tid]
            current = m.html_table_to_multiline_text(html)
            assert fr["html_sha256"] == audit["html_sha256"]
            assert fr["text_sha256"] == sha(current.encode())
            assert fr["text"] == current
        audit["frozen_serialization_verified"] = bool(frozen)
        by_cell = infer(body)
        for observations in by_cell.values():
            predictions.extend({"table_id": tid, **p} for p in observations)
    except Exception as e:
        audit.update(status="mapping_or_inference_error", error=str(e))
    for ref in refs:
        if ref["status"] != "ok":
            counts["reference_excluded"] += 1
            result = {"status": "reference_excluded"}
        elif audit["status"] != "ok":
            result = {"status": "table_unverified"}
        else:
            result = score(ref, by_cell.get(tuple(ref["cell"]), []))
        if ref["status"] == "ok":
            counts[result["status"]] += 1
            for metric in METRICS:
                counts[metric] += int(result.get(metric, False))
        details.append({"table_id": tid, "reference": ref, **result})
    audits.append(audit)
    print(f"[{idx}/100] {tid} | {audit['status']} | Mapped: {counts['mapped']}/{counts['eligible']}", flush=True)
    if "error" in audit:
        print("  ERROR:", audit["error"], flush=True)
zf.close()

total = Counter()
for counts in per_table.values():
    total.update(counts)
eligible, mapped = total["eligible"], total["mapped"]
verified = [x["table_id"] for x in audits if x["status"] == "ok"]
verified_cells = sum(per_table[t]["eligible"] for t in verified)
macro_tables = [t for t in verified if per_table[t]["eligible"]]

def ratio(a, b):
    return a / b if b else None

report = {
    "parser_sha256": sha(PARSER.read_bytes()), "dataset_sha256": sha(DATASET.read_bytes()),
    "requested_tables": len(dataset), "verified_tables": len(verified),
    "reference_error_tables": sum(x["status"] == "reference_error" for x in audits),
    "frozen_output_available": bool(frozen), "counts": dict(total),
    "verified_eligible_cells": verified_cells, "mapping_coverage": ratio(mapped, eligible),
    "known_reference_lower_bound": {k: ratio(total[k], eligible) for k in METRICS},
    "verified_tables_micro": {k: ratio(total[k], verified_cells) for k in METRICS},
    "mapped_only_micro": {k: ratio(total[k], mapped) for k in METRICS},
    "verified_table_macro": {k: ratio(sum(per_table[t][k] / per_table[t]["eligible"] for t in macro_tables), len(macro_tables)) for k in METRICS},
    "per_table": {k: dict(v) for k, v in per_table.items()}
}
save_json("trees.json", trees)
save_json("audit.json", audits)
save_json("metrics.json", report)
save_jsonl("reference.jsonl", references)
save_jsonl("predictions.jsonl", predictions)
save_jsonl("cell_details.jsonl", details)
print("\n========== STRUCTURAL EVALUATION ==========")
print(json.dumps({k: v for k, v in report.items() if k != "per_table"}, ensure_ascii=False, indent=2))
print("\nOUTPUT:", OUT)
