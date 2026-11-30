import json
import statistics as st
from pathlib import Path
from datetime import datetime

SRC = Path("experiment_20261126_041724")
OUT = Path("local_gemma_full_sqlite")

DATASETS = ["wtq", "hitab", "realhitbench"]
RETRIEVERS = ["bm25", "bge-m3"]

config = json.loads((OUT / "config.json").read_text())

jobs = [
    tuple(k.split("/", 1))
    for k in config["serialization_hashes"]
]

results = {}

for ds, method in jobs:
    paths = {
        "bm25": SRC / "bm25" / ds / method / "summary.json",
        "bge-m3": OUT / "retrieval" / "bge-m3" / ds / method / "_verified.json",
    }

    for retr, p in paths.items():
        if not p.exists():
            continue

        r = json.loads(p.read_text())

        if isinstance(r, list):
            r = r[0]

        results[retr, ds, method] = r

print("=" * 105)
print(" LOCAL TABLE RAG LIVE MONITOR")
print(" ", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
print("=" * 105)

done = sum(r == "bge-m3" for r, d, m in results)

print(f"\nBGE-M3 : {done}/{len(jobs)} "
      f"({done / len(jobs) * 100:.2f}%)")

complete = []

for ds in DATASETS:
    methods = [m for d, m in jobs if d == ds]
    n = sum(("bge-m3", ds, m) in results for m in methods)

    bar = int(n / len(methods) * 30)

    print(f"{ds:15} [{'#' * bar}{'.' * (30-bar)}] "
          f"{n}/{len(methods)}")

    if n == len(methods):
        complete.append(ds)

# Dataset별 현재 결과
for ds in DATASETS:
    methods = [
        m for d, m in jobs
        if d == ds
        and ("bm25", ds, m) in results
        and ("bge-m3", ds, m) in results
    ]

    if not methods:
        continue

    methods.sort(
        key=lambda m:
        -results["bge-m3", ds, m]["mrr_at_k"]
    )

    print(f"\n[{ds.upper()} - RETRIEVAL RANKING]")
    print(f"{'RK':>3} {'METHOD':48}"
          f"{'BM25 R':>8}{'BM25 M':>8}"
          f"{'BGE R':>8}{'BGE M':>8}{'DELTA':>8}")

    for rank, m in enumerate(methods, 1):
        b = results["bm25", ds, m]
        g = results["bge-m3", ds, m]

        br = b["recall_at_k"] * 100
        bm = b["mrr_at_k"] * 100
        gr = g["recall_at_k"] * 100
        gm = g["mrr_at_k"] * 100

        mark = "*" if m.startswith("proposed") else " "

        print(f"{rank:3}{mark}{m:48}"
              f"{br:8.2f}{bm:8.2f}"
              f"{gr:8.2f}{gm:8.2f}"
              f"{gm-bm:+8.2f}")

# 완료된 Dataset만 강건성 비교
if complete:
    methods = set.intersection(*[
        {m for d, m in jobs if d == ds
         and all((r, ds, m) in results for r in RETRIEVERS)}
        for ds in complete
    ])

    conditions = [
        (r, ds)
        for r in RETRIEVERS
        for ds in complete
    ]

    best = {
        (r, ds): max(
            results[r, ds, m]["mrr_at_k"] * 100
            for m in methods
        )
        for r, ds in conditions
    }

    rows = []

    for m in methods:
        vals = [
            results[r, ds, m]["mrr_at_k"] * 100
            for r, ds in conditions
        ]

        regrets = [
            best[r, ds]
            - results[r, ds, m]["mrr_at_k"] * 100
            for r, ds in conditions
        ]

        rows.append({
            "method": m,
            "mean": st.mean(vals),
            "min": min(vals),
            "std": st.pstdev(vals),
            "regret": max(regrets)
        })

    rows.sort(key=lambda x: (x["regret"], -x["mean"]))

    print("\n[ROBUSTNESS RANKING - MINIMAX MRR REGRET]")
    print("Datasets:", ", ".join(complete))
    print("Conditions:", len(conditions))
    print("Methods:", len(methods))

    print(f"{'RK':>3} {'METHOD':48}"
          f"{'MEAN':>9}{'MIN':>9}"
          f"{'STD':>9}{'REGRET':>9}")

    for i, x in enumerate(rows, 1):
        m = x["method"]
        mark = "*" if m.startswith("proposed") else " "

        print(f"{i:3}{mark}{m:48}"
              f"{x['mean']:9.3f}"
              f"{x['min']:9.3f}"
              f"{x['std']:9.3f}"
              f"{x['regret']:9.3f}")

# QA 진행률
qa = list(OUT.glob("qa/*/*/*/*/_verified.json"))
print(f"\n[QA PROGRESS] {len(qa)}/{len(jobs)*4}")

for model in ["gemma4_26b", "gemma4_31b"]:
    for retr in RETRIEVERS:
        files = list(
            (OUT / "qa" / retr / model).glob("*/*/_verified.json")
        )

        print(f"{model:15} {retr:8} {len(files)}/{len(jobs)}")

print("\n* = Proposed method")
print("R = Recall@5, M = MRR@5")
print("REGRET: lower is better")
