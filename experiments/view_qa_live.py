import json
import sqlite3
import unicodedata
import re
from pathlib import Path
from collections import defaultdict
from datetime import datetime

ROOT = Path("/home/yuko/tables/table_Preprocessor")
OUT = ROOT / "local_gemma_full_sqlite"

def norm(value):
    return " ".join(
        unicodedata.normalize("NFKC", str(value))
        .casefold().strip().split()
    )

def walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)

gold = {}

for ds in ["wtq", "hitab", "realhitbench"]:
    data = json.loads(
        (ROOT / "dataset" / f"{ds}.json").read_text()
    )

    index = defaultdict(set)

    for row in walk(data):
        q = row.get("question")

        if not isinstance(q, str):
            continue

        for key in [
            "answer", "answers", "gold_answer",
            "gold", "ground_truth", "expected_answer"
        ]:
            if key not in row:
                continue

            a = row[key]

            if isinstance(a, (str, int, float)):
                index[norm(q)].add(norm(a))

            elif (
                isinstance(a, list)
                and len(a) == 1
                and isinstance(a[0], (str, int, float))
            ):
                index[norm(q)].add(norm(a[0]))

            break

    gold[ds] = index

def get_question(req, index):
    inp = req.get("messages", req.get("input", []))

    if isinstance(inp, str):
        text = inp
    else:
        messages = [
            m for m in inp
            if isinstance(m, dict)
            and m.get("role") == "user"
        ]

        if not messages:
            return None

        text = messages[-1].get("content", "")

        if isinstance(text, list):
            text = "\n".join(
                x.get("text", "")
                for x in text
                if isinstance(x, dict)
            )

    if not isinstance(text, str):
        return None

    # Match explicit question section first.
    parts = re.split(
        r"(?im)^\s*(?:question|query)\s*:\s*",
        text
    )

    if len(parts) > 1:
        q = re.split(
            r"(?im)^\s*answer\s*:",
            parts[-1]
        )[0]

        if norm(q) in index:
            return norm(q)

    # Fallback: exact question at the end.
    text = norm(
        re.sub(r"(?i)\s*answer\s*:\s*$", "", text)
    )

    matches = [
        q for q in index
        if text == q or text.endswith(" " + q)
    ]

    return matches[0] if len(matches) == 1 else None

print("=" * 112)
print("LOCAL TABLE RAG - LIVE QA ACCURACY")
print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
print("=" * 112)

print("Gold questions:",
      {k: len(v) for k, v in gold.items()})

print()

print(
    f"{'MODEL':10} {'RETRIEVER':8} {'DATASET':12} "
    f"{'METHOD':40} {'DONE':>6} {'MATCH':>6} "
    f"{'RIGHT':>6} {'EM':>8}"
)

totals = defaultdict(lambda: [0, 0, 0])

for path in sorted(OUT.glob(
    "qa/*/*/*/*/requests.sqlite"
)):
    retr, model, ds, method, _ = (
        path.relative_to(OUT / "qa").parts
    )

    try:
        db = sqlite3.connect(
            path.as_uri() + "?mode=ro",
            uri=True,
            timeout=2
        )

        rows = db.execute(
            "SELECT request, response FROM calls"
        ).fetchall()

        db.close()

    except sqlite3.Error:
        continue

    matched = correct = 0

    for req, resp in rows:
        req = json.loads(req)
        resp = json.loads(resp)

        q = get_question(req, gold[ds])

        if q is None:
            continue

        expected = gold[ds][q]

        # Skip ambiguous gold answers.
        if len(expected) != 1:
            continue

        pred = resp["message"]["content"]

        matched += 1
        correct += int(norm(pred) in expected)

    em = (
        f"{correct / matched * 100:.2f}%"
        if matched else "N/A"
    )

    print(
        f"{model:10} {retr:8} {ds:12} "
        f"{method:40} {len(rows):6} "
        f"{matched:6} {correct:6} {em:>8}"
    )

    totals[model][0] += len(rows)
    totals[model][1] += matched
    totals[model][2] += correct

print("\n[GENERATOR SUMMARY]")

for model, (n, matched, correct) in totals.items():
    em = (
        f"{correct / matched * 100:.2f}%"
        if matched else "N/A"
    )

    print(
        f"{model:15} "
        f"generated={n:6} "
        f"matched={matched:6} "
        f"correct={correct:6} "
        f"EM={em}"
    )

print("\nEM = provisional normalized exact match")
print("Unmatched and ambiguous questions are excluded.")
