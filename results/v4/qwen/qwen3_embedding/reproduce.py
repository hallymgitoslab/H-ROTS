#!/usr/bin/env python3
"""Reconstruct Qwen embedding semantic verdicts from the original experiment archive.
No model calls. Verify source SHA256 and unique key inventory before applying labels.
"""
import argparse
import collections
import csv
import hashlib
import json
import pathlib
import tarfile

HERE = pathlib.Path(__file__).resolve().parent
KEYS = ("dataset", "id", "qid", "question", "gold", "prediction")
MODEL = "qwen3_30b-a3b-instruct-2507-q4_K_M"
SOURCES = {"1": "historical_exact_six_field", "0": "historical_exact_six_field",
           "c": "deterministic_equivalence_or_clear_mismatch",
           "w": "deterministic_equivalence_or_clear_mismatch",
           "C": "chatgpt_question_aware_review", "W": "chatgpt_question_aware_review"}
def key(r):
    return tuple(r[k] for k in KEYS)
def key_digest(keys):
    return hashlib.sha256("".join(json.dumps(k, ensure_ascii=False, separators=(",", ":")) + "\n" for k in keys).encode("utf-8")).hexdigest()
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive")
    p.add_argument("--output", default="qa_rescored.csv")
    a = p.parse_args()
    meta = json.loads((HERE / "verdict_index.json").read_text())
    with open(a.archive, "rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == meta["source_archive_sha256"], "archive differs from scored source"
    rows = []
    with tarfile.open(a.archive, "r|gz") as t:
        for m in t:
            if m.size and m.name.endswith("/qa.jsonl") and "/qa/qwen3-embedding-0.6b/" + MODEL + "/" in m.name:
                rows.extend(json.loads(line) for line in t.extractfile(m))
    keys = sorted(set(map(key, rows)))
    assert len(rows) == meta["response_count"] == 8915
    assert len(keys) == meta["unique_key_count"] == len(meta["codes"])
    assert key_digest(keys) == meta["key_sha256"], "key inventory mismatch"
    lookup = dict(zip(keys, meta["codes"]))
    fields = list(KEYS) + ["method", "exact", "numeric", "retrieval_hit", "first_hit_rank", "rr_at_k", "context_tokens", "actual_model"]
    totals = collections.Counter()
    with open(a.output, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fields + ["generator", "semantic_correct", "judge_source"])
        w.writeheader()
        for row in rows:
            code = lookup[key(row)]
            correct = int(code in "1cC")
            totals[row["method"]] += correct
            w.writerow({**{k: row[k] for k in fields}, "generator": MODEL,
                        "semantic_correct": correct, "judge_source": SOURCES[code]})
    expected = {"proposed_compact": 1604, "proposed_fullpath": 1607, "pandas_csv": 1504,
                "ltem_official": 1471, "table2rules_official": 1480}
    assert dict(totals) == expected, (totals, expected)
    print(json.dumps(dict(totals), sort_keys=True))
if __name__ == "__main__":
    main()
