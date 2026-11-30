"""Post hoc record-aware label coverage from run_eval_fixed.py outputs."""
import json
import re
import sys
import unicodedata
from pathlib import Path
from collections import Counter, defaultdict

p = Path(sys.argv[1])

def norm(x):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(x))).strip().casefold()

def parts(x):
    return [norm(v) for v in str(x).split(".") if norm(v)]

def contains(key, label):
    a, b = parts(key), parts(label)
    return bool(b) and any(a[i:i+len(b)] == b for i in range(len(a)-len(b)+1))

def unit_applies(field_key, target_key):
    a, b = parts(field_key), parts(target_key)
    if not a or a[-1] != "unit":
        return False
    prefix = a[:-1]
    return not prefix or b[:len(prefix)] == prefix

rows = [json.loads(line) for line in (p / "cell_details.jsonl").read_text().splitlines() if line.strip()]
mapped = [x for x in rows if x["status"] == "mapped"]
counts, sources, missing = Counter(), Counter(), Counter()
per_table = defaultdict(Counter)
details = []
leaf_sources = Counter()

for x in mapped:
    ref, pred, tid = x["reference"], x["prediction"], x["table_id"]
    key, fields = pred["key"], pred["fields"]
    counts["cells"] += 1
    per_table[tid]["cells"] += 1
    row_headers = ref["row_headers"]
    if row_headers:
        counts["nonempty_row_reference"] += 1
    if ref["column_path"]:
        counts["nonempty_column_reference"] += 1
    ref_coords = {tuple(h["coord"]) for h in row_headers}
    evidence = []
    for h in row_headers:
        label, coord = norm(h["label"]), tuple(h["coord"])
        source, matched_field = None, None
        if contains(key, label):
            source = "target_path"
        if source is None:
            for f in fields:
                if f["key"] == key:
                    continue
                if f["cell"] is not None and tuple(f["cell"]) == coord and norm(f["value"]) == label:
                    source, matched_field = "coordinate_field", f["key"]
                    break
        if source is None:
            for f in fields:
                k = parts(f["key"])
                if f["cell"] is None and k and k[-1] == "section" and norm(f["value"]) == label:
                    source, matched_field = "section_metadata", f["key"]
                    break
        if source is None:
            for f in fields:
                if f["cell"] is None and unit_applies(f["key"], key) and norm(f["value"]) == label:
                    source, matched_field = "unit_metadata", f["key"]
                    break
        if source is None:
            for f in fields:
                if f["key"] != key and f["cell"] is not None and tuple(f["cell"]) in ref_coords and contains(f["key"], label):
                    source, matched_field = "row_identifier_key", f["key"]
                    break
        if source is None:
            source = "unresolved"
            missing[(tid, label)] += 1
        sources[source] += 1
        evidence.append({"header": h, "source": source, "matched_field": matched_field})
    strict = bool(x["row_context_covered"])
    metadata = strict or all(e["source"] in {"target_path", "coordinate_field", "section_metadata", "unit_metadata"} for e in evidence)
    record = metadata or all(e["source"] != "unresolved" for e in evidence)
    value_ok, column_ok = bool(x["value_match"]), bool(x["column_path_contained"])
    flags = {
        "coordinate_aware": strict,
        "metadata_aware": metadata,
        "record_aware": record,
        "metadata_contextual_agreement": metadata and value_ok and column_ok,
        "record_contextual_agreement": record and value_ok and column_ok
    }
    for name, ok in flags.items():
        counts[name] += int(ok)
        per_table[tid][name] += int(ok)
        if row_headers:
            counts[name + "_nonempty"] += int(ok)
    if evidence:
        leaf_sources[evidence[-1]["source"]] += 1
    details.append({"table_id": tid, "cell": ref["cell"], "target_key": key, "value": pred["value"],
                    "row_headers": row_headers, "evidence": evidence, "scores": flags})

n, nr = counts["cells"], counts["nonempty_row_reference"]
metrics = {}
metric_names = ["coordinate_aware", "metadata_aware", "record_aware",
                "metadata_contextual_agreement", "record_contextual_agreement"]
print("\n=== CONTEXT EVALUATION V2 ===")
print("Mapped cells:", n)
print("Nonempty row reference:", nr)
print("Nonempty column reference:", counts["nonempty_column_reference"])

def ratio(a, b):
    return a / b if b else None

print("\n=== MICRO RESULTS ===")
for name in metric_names:
    value = ratio(counts[name], n)
    metrics[name] = value
    if value is not None:
        print(f"{name:35s} {value:.4%} ({counts[name]}/{n})")
print("\n=== NONEMPTY ROW REFERENCES ONLY ===")
for name in metric_names:
    value = ratio(counts[name + "_nonempty"], nr)
    metrics[name + "_nonempty"] = value
    if value is not None:
        print(f"{name:35s} {value:.4%}")
print("\n=== TABLE MACRO RESULTS ===")
for name in metric_names:
    value = ratio(sum(v[name] / v["cells"] for v in per_table.values()), len(per_table))
    metrics[name + "_macro"] = value
    if value is not None:
        print(f"{name:35s} {value:.4%}")
print("\n=== HEADER EVIDENCE SOURCES ===")
for k, v in sources.most_common():
    print(k, ":", v)
print("\n=== TOP UNRESOLVED HEADERS ===")
for (tid, label), count in missing.most_common(25):
    print(tid, "|", label, "|", count)
print("\n=== REMAINING FAILURE SAMPLES ===")
seen = set()
for d in details:
    if d["scores"]["record_aware"]:
        continue
    tid = d["table_id"]
    if tid in seen:
        continue
    seen.add(tid)
    print("\nTABLE:", tid)
    print("CELL:", d["cell"])
    print("KEY:", d["target_key"])
    for e in d["evidence"]:
        print(" ", e["header"]["label"], "=>", e["source"], "|", e["matched_field"])
    if len(seen) >= 10:
        break

report = {"counts": dict(counts), "metrics": metrics, "header_evidence_sources": dict(sources),
          "per_table": {k: dict(v) for k, v in per_table.items()}}
(p / "context_metrics_v2.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
with (p / "context_details_v2.jsonl").open("w", encoding="utf-8") as f:
    for d in details:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")

# Additional descriptive breakdown for the paper, without altering V2 scores.
total_labels = sum(sources.values())
leaf_total = sum(leaf_sources.values())
base = json.loads((p / "metrics.json").read_text())
trees = {x["table_id"]: x for x in json.loads((p / "trees.json").read_text())}
outside_leaf = 0
unresolved_types = Counter()
for d in details:
    raw = trees[d["table_id"]]
    w, h = raw["left_header_columns_num"], raw["top_header_rows_num"]
    mat = raw["texts"]
    if d["evidence"] and d["evidence"][-1]["header"]["coord"][1] >= w:
        outside_leaf += 1
    for e in d["evidence"]:
        if e["source"] != "unresolved":
            continue
        r, c = e["header"]["coord"]
        if c >= w:
            unresolved_types["outside_left_header_region"] += 1
        elif any(norm(v if v is not None else "") for v in mat[r][w:]):
            unresolved_types["ancestor_row_with_data"] += 1
        else:
            unresolved_types["ancestor_row_without_data"] += 1
supp = {
    "individual_row_label_occurrences": total_labels,
    "individual_row_label_matched": total_labels - sources["unresolved"],
    "individual_row_label_coverage": ratio(total_labels - sources["unresolved"], total_labels),
    "final_row_path_label_occurrences": leaf_total,
    "final_row_path_label_sources": dict(leaf_sources),
    "final_row_path_label_coverage": ratio(leaf_total - leaf_sources["unresolved"], leaf_total),
    "final_row_label_outside_left_header_columns": outside_leaf,
    "complete_record_aware_tables": sum(v["record_aware"] == v["cells"] for v in per_table.values()),
    "record_aware_failures": n - counts["record_aware"],
    "all_eligible_cell_record_aware_lower_bound": ratio(counts["record_aware"], base["counts"]["eligible"]),
    "unresolved_header_occurrence_types": dict(unresolved_types)
}
(p / "supplementary_metrics.json").write_text(json.dumps(supp, ensure_ascii=False, indent=2))
print("\n=== SUPPLEMENTARY METRICS ===")
print(json.dumps(supp, ensure_ascii=False, indent=2))
print("\nOUTPUT:", p / "context_metrics_v2.json")
