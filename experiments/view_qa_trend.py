import json
import sqlite3
import unicodedata
import re
import argparse

from pathlib import Path
from datetime import datetime
from collections import defaultdict

parser = argparse.ArgumentParser()
parser.add_argument("--model", default="gemma4_26b")
parser.add_argument("--retriever", default="bm25")
parser.add_argument("--dataset", default="wtq")
parser.add_argument("--step", type=int, default=50)
args = parser.parse_args()

ROOT = Path(__file__).resolve().parent

BASE = (
    ROOT / "local_gemma_full_sqlite" / "qa"
    / args.retriever / args.model / args.dataset
)

METHODS = [
    "table2rules_official",
    "proposed_compact",
    "proposed_fullpath",
]

NAMES = {
    "table2rules_official": "Table2Rules",
    "proposed_compact": "Compact",
    "proposed_fullpath": "Fullpath",
}

def norm(x):
    return " ".join(
        unicodedata.normalize("NFKC", str(x))
        .casefold().split()
    )

def walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)

# Gold answers
data = json.loads(
    (ROOT / "dataset" / f"{args.dataset}.json")
    .read_text(encoding="utf-8")
)

gold_sets = defaultdict(set)

for item in walk(data):
    q = item.get("question")
    a = item.get("answer", item.get("answers"))

    if isinstance(a, list) and len(a) == 1:
        a = a[0]

    if isinstance(q, str) and isinstance(
        a, (str, int, float)
    ):
        gold_sets[norm(q)].add(norm(a))

gold = {
    q: next(iter(a))
    for q, a in gold_sets.items()
    if len(a) == 1
}

questions = sorted(gold, key=len, reverse=True)

def extract_question(req):
    messages = req.get("messages", req.get("input", []))

    if isinstance(messages, str):
        text = messages
    else:
        parts = []

        for m in messages:
            if not isinstance(m, dict):
                continue
            if m.get("role") != "user":
                continue

            c = m.get("content", "")

            if isinstance(c, str):
                parts.append(c)
            elif isinstance(c, list):
                parts.extend(
                    x.get("text", "")
                    for x in c
                    if isinstance(x, dict)
                )

        text = "\n".join(parts)

    candidates = re.split(
        r"(?im)^\s*question\s*:\s*", text
    )

    tail = candidates[-1]

    tail = re.sub(
        r"(?im)^\s*(?:answer|response)\s*:.*$",
        "",
        tail
    )

    q = norm(tail)

    if q in gold:
        return q

    for line in tail.splitlines():
        if norm(line) in gold:
            return norm(line)

    for known in questions:
        if q.endswith(known):
            return known

    return None

def read_results(method):
    path = BASE / method / "requests.sqlite"

    if not path.exists():
        return [], 0, 0

    results = []
    unmatched = 0

    with sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=3
    ) as db:
        db.execute("PRAGMA query_only=ON")

        rows = db.execute(
            "SELECT request, response "
            "FROM calls ORDER BY rowid"
        ).fetchall()

    for request, response in rows:
        try:
            req = json.loads(request)
            res = json.loads(response)

            q = extract_question(req)

            if q is None:
                unmatched += 1
                continue

            answer = res["message"]["content"]
            correct = int(norm(answer) == gold[q])

            results.append((q, correct))

        except (KeyError, TypeError, ValueError):
            unmatched += 1

    return results, unmatched, len(rows)

def accuracy(values):
    if not values:
        return 0.0
    return 100 * sum(values) / len(values)

def bar(pct, width=25):
    n = round(pct / 100 * width)
    return "█" * n + "░" * (width - n)

all_results = {}

print("=" * 100)
print("LOCAL TABLE RAG - LIVE QA TREND")
print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
print(
    args.model, args.retriever, args.dataset,
    "| Gold:", len(gold)
)
print("=" * 100)

for method in METHODS:
    rows, unmatched, total = read_results(method)
    all_results[method] = rows

    values = [v for _, v in rows]

    print("\n" + "-" * 100)
    print(NAMES[method])

    if not values:
        print("WAITING / NO MATCHED RESULTS")
        continue

    print(
        f"DONE={total} MATCH={len(values)} "
        f"RIGHT={sum(values)} "
        f"EM={accuracy(values):.2f}% "
        f"UNMATCHED={unmatched}"
    )

    print(
        f"{'RANGE':>12} "
        f"{'RIGHT':>10} "
        f"{'BLOCK EM':>10} "
        f"{'CUM EM':>10} "
        f"{'DELTA':>10} "
        f"{'GRAPH':>25}"
    )

    previous = None

    for start in range(0, len(values), args.step):
        end = min(start + args.step, len(values))
        block = values[start:end]

        block_em = accuracy(block)
        cumulative = accuracy(values[:end])

        delta = (
            "---" if previous is None
            else f"{cumulative-previous:+.2f}pp"
        )

        print(
            f"{start+1:5d}-{end:<6d} "
            f"{sum(block):4d}/{len(block):<5d} "
            f"{block_em:9.2f}% "
            f"{cumulative:9.2f}% "
            f"{delta:>10} "
            f"{bar(block_em)}"
        )

        previous = cumulative

    print(
        f"Recent 50 EM  : "
        f"{accuracy(values[-50:]):.2f}%"
    )
    print(
        f"Recent 100 EM : "
        f"{accuracy(values[-100:]):.2f}%"
    )

# 동일 질문 기준 비교
print("\n" + "=" * 100)
print("PAIRED COMPARISON - SAME QUESTIONS")
print("=" * 100)

def unique_results(rows):
    groups = defaultdict(list)

    for q, v in rows:
        groups[q].append(v)

    return {
        q: vs[0] for q, vs in groups.items()
        if len(vs) == 1
    }

baseline = unique_results(
    all_results["table2rules_official"]
)

for method in [
    "proposed_compact",
    "proposed_fullpath"
]:
    ours = unique_results(all_results[method])
    common = baseline.keys() & ours.keys()

    if not common:
        continue

    win = sum(
        ours[q] == 1 and baseline[q] == 0
        for q in common
    )

    lose = sum(
        ours[q] == 0 and baseline[q] == 1
        for q in common
    )

    both_right = sum(
        ours[q] == 1 and baseline[q] == 1
        for q in common
    )

    both_wrong = len(common) - win - lose - both_right

    our_em = accuracy([ours[q] for q in common])
    base_em = accuracy([baseline[q] for q in common])

    print(f"\n{NAMES[method]} vs Table2Rules")
    print(f"Common questions : {len(common)}")
    print(f"Proposed EM      : {our_em:.2f}%")
    print(f"Table2Rules EM   : {base_em:.2f}%")
    print(f"Difference       : {our_em-base_em:+.2f}pp")
    print(f"Proposed only    : {win}")
    print(f"Table2Rules only : {lose}")
    print(f"Both correct     : {both_right}")
    print(f"Both wrong       : {both_wrong}")

print("\nEM = provisional normalized exact match")
print("Ranges follow cache insertion order.")
print("No LLM calls. Read-only SQLite access.")
