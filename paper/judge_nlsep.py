#!/usr/bin/env python3
"""LLM-only semantic evaluation of the 69-condition NL-Sep QA archive.

Run from repository root. No historical/hybrid labels, EM or numeric scores
are used. The existing blinded judge rubric and API implementation are reused.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
from ai_judge import Judge, DEFAULT_MODEL, settings, atomic_text, write_judged

METHOD = "tableprovider_nl_sep_pandas_adapter"
COUNTS = {"wtq": 830, "hitab": 919, "realhitbench": 34,
          "hctqa": 102, "aitqa": 478}
SCOPES = {"cross_model": (6, 3566), "embedding": (9, 5349),
          **{f"{ds}_c{c}": (9, n * 9)
             for ds, n in [("hctqa", 102), ("aitqa", 478)]
             for c in (128, 256, 512)}}
FIELDS = ("dataset", "id", "qid", "question", "gold", "prediction")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def identity(row):
    return tuple(row[k] for k in FIELDS)

def read_archive(path):
    groups = {}
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.endswith("/predictions.csv")]
        require(len(names) == len(set(names)) == 69, "Expected 69 prediction files")
        for name in sorted(names):
            parts = name.split("/")
            require(parts[:3] == ["paper", "rs", "nlsep_addon"]
                    and parts[-2] == METHOD, "Unexpected prediction path: " + name)
            scope, retriever, generator, dataset = parts[3], *parts[-5:-2]
            key = (scope, retriever, generator, dataset)
            require(scope in SCOPES and dataset in COUNTS and key not in groups,
                    "Invalid or duplicate condition: " + name)
            raw = archive.read(name).decode("utf-8-sig")
            rows = list(csv.DictReader(io.StringIO(raw, newline="")))
            require(len(rows) == COUNTS[dataset], "Wrong response count: " + name)
            require(len({(x["id"], x["qid"]) for x in rows}) == len(rows),
                    "Duplicate question within condition: " + name)
            require(all(x["method"] == METHOD and x["dataset"] == dataset
                        and x["retriever"] == retriever
                        and x["generator"].replace(":", "_") == generator
                        and all(x.get(k) is not None for k in FIELDS) for x in rows),
                    "Mismatched row metadata: " + name)
            groups[key] = [{**{k: x[k] for k in FIELDS}, "scope": scope,
                            "retriever": retriever, "generator": generator,
                            "source": name} for x in rows]
    for scope, (n, count) in SCOPES.items():
        matched = [v for k, v in groups.items() if k[0] == scope]
        require(len(matched) == n and sum(map(len, matched)) == count,
                "Wrong scope coverage: " + scope)
    all_rows = [r for rows in groups.values() for r in rows]
    require(len(all_rows) == 24575 and len({identity(r) for r in all_rows}) == 5775
            and len({(r["question"], r["gold"], r["prediction"]) for r in all_rows}) == 5775,
            "Unexpected archive identity coverage")
    return groups, all_rows

def write_csv(path, rows):
    require(bool(rows), "Empty result")
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    atomic_text(path, stream.getvalue())

def metrics(rows):
    n = len(rows)
    counts = Counter(r["judge_verdict"] for r in rows)
    return {"n": n, "semantic_correct": counts["correct"],
            "semantic_incorrect": counts["incorrect"],
            "semantic_uncertain": counts["uncertain"],
            "semantic_micro_pct": round(100 * counts["correct"] / n, 4)}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--judge-model", default=DEFAULT_MODEL)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--confirm-api", action="store_true")
    p.add_argument("--check-only", action="store_true")
    a = p.parse_args()
    groups, rows = read_archive(a.archive)
    print("Verified 69 conditions, 24,575 responses, 5,775 unique judge inputs.", flush=True)
    if a.check_only:
        return
    if not a.confirm_api or not os.environ.get("OPENAI_API_KEY"):
        p.error("API evaluation requires OPENAI_API_KEY and --confirm-api (paid calls).")
    require(a.judge_model not in {r["generator"] for r in rows}, "Judge must differ from generators")
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = {"archive_sha256": hashlib.sha256(a.archive.read_bytes()).hexdigest(),
                "judge": settings(a.judge_model), "conditions": 69,
                "responses": 24575, "unique_inputs": 5775,
                "policy": "LLM only; no EM/numeric gates or hybrid labels",
                "cache": "dedicated run cache; resume identical protocol only"}
    config = a.out / "run_config.json"
    if config.exists():
        require(json.loads(config.read_text()) == manifest, "Run configuration changed")
    else:
        atomic_text(config, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    judge = Judge(a.judge_model, a.out / "llm_only_cache.sqlite3", a.workers)
    judged, stats = judge.score(rows)
    require(len(judged) == 24575 and stats["judge_unique_pairs"] == 5775,
            "Incomplete LLM coverage")
    by_key = defaultdict(list)
    unique = {}
    freq = Counter(identity(r) for r in rows)
    for r in judged:
        k = (r["scope"], r["retriever"], r["generator"], r["dataset"])
        by_key[k].append(r)
        unique[identity(r)] = r
    require(set(by_key) == set(groups) and len(unique) == 5775, "Incomplete aggregation")
    require(all(len(v) == len(groups[k]) for k, v in by_key.items()), "Condition count mismatch")
    labels = [{"dataset": r["dataset"], "table_id": r["id"], "question_id": r["qid"],
               "question": r["question"], "reference": r["gold"],
               "prediction": r["prediction"], "semantic_label": int(r["judge_correct"]),
               "judge_verdict": r["judge_verdict"], "judge_reason": r["judge_reason"],
               "judge_actual_model": r["judge_actual_model"], "judge_key": r["judge_key"],
               "response_count": freq[k]} for k, r in unique.items()]
    conditions = [{"scope": k[0], "retriever": k[1], "generator": k[2],
                   "dataset": k[3], **metrics(v), "source": v[0]["source"]}
                  for k, v in sorted(by_key.items())]
    scopes = [{"scope": s, **metrics([r for r in judged if r["scope"] == s])}
              for s in sorted(SCOPES)]
    scopes.append({"scope": "overall", **metrics(judged)})
    write_csv(a.out / "NL-Sep_semantic_labels_llm.csv", labels)
    write_csv(a.out / "NL-Sep_semantic_conditions_llm.csv", conditions)
    write_csv(a.out / "NL-Sep_semantic_scopes_llm.csv", scopes)
    write_judged(a.out / "qa_llm_judged.jsonl", judged)
    atomic_text(a.out / "judge_manifest.json",
                json.dumps({**manifest, "stats": stats, "complete": True},
                           ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(scopes[-1], ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
