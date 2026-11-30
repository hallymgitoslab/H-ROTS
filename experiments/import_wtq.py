"""Convert WikiTableQuestions released .tsv + original .html files to evaluator JSON.

Example:
  python experiments/import_wtq.py \
      --wtq-root ~/WikiTableQuestions \
      --split data/pristine-unseen-tables.tsv \
      --limit 100 --seed 42 --out wtq_100.json

The WTQ data set provides QA labels, NOT semantic triple gold. This converter
therefore deliberately does not invent gold_triples; annotate those separately.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import random


def convert(
    root: Path,
    split: Path,
    limit: int = 100,
    seed: int = 42,
    max_questions: int = 2,
) -> list[dict]:
    if limit < 1 or max_questions < 1:
        raise ValueError("limit and max_questions must be positive")
    tsv = root / split
    if not tsv.is_file():
        raise FileNotFoundError(tsv)

    grouped = {}
    with tsv.open("r", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        required = {"id", "utterance", "context", "targetValue"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Not a WikiTableQuestions split file")
        for row in reader:
            rel = row["context"].strip()
            if not rel.startswith("csv/") or not rel.endswith(".csv"):
                raise ValueError("Unexpected WTQ table location: " + rel)
            # WTQ stores the original extracted HTML alongside each CSV.
            grouped.setdefault(rel, []).append(row)

    keys = sorted(grouped)
    random.Random(seed).shuffle(keys)
    cases = []
    for rel in keys:
        path = root / Path(rel).with_suffix(".html")
        if not path.is_file():
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        if "<table" not in html.lower():
            continue
        qas = []
        for row in grouped[rel]:
            answer = row["targetValue"].strip()
            question = row["utterance"].strip()
            if not answer or not question:
                continue
            # Official WTQ uses '|' for multi-valued answers and has its own
            # numeric/date normalization. Keep this small exact-answer pilot
            # strictly to single answers; it is NOT official WTQ accuracy.
            if "|" in answer:
                continue
            qas.append({"question": question, "answer": answer, "qid": row["id"]})
            if len(qas) >= max_questions:
                break
        if not qas:
            continue
        cases.append({
            "id": rel,
            "category": "wtq_html",
            "title": rel,
            "html": html,
            "qas": qas,
            # Intentionally absent: gold_triples
        })
        if len(cases) >= limit:
            break
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wtq-root", type=Path, required=True)
    parser.add_argument("--split", type=Path, default=Path("data/pristine-unseen-tables.tsv"))
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-questions", type=int, default=2)
    parser.add_argument("--out", type=Path, default=Path("wtq_100.json"))
    args = parser.parse_args()
    cases = convert(args.wtq_root, args.split, args.limit, args.seed, args.max_questions)
    if not cases:
        parser.error("No HTML + QA records found. Verify the WTQ checkout.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(cases)} tables and {sum(len(c['qas']) for c in cases)} QA items: {args.out}")
    print("Triple F1: unavailable until independent gold_triples are annotated.")


if __name__ == "__main__":
    main()
