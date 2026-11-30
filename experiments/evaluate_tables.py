"""Evaluate table semantic triples, token efficiency, and retrieval-augmented QA.

Usage:
  python experiments/evaluate_tables.py --out-dir results
  OPENAI_API_KEY=... python experiments/evaluate_tables.py \
      --dataset experiments/fixtures/combined_eval_cases.json \
      --qa-mode openai --model gpt-4o-mini --out-dir results

No ground truth is inferred from the method under evaluation.
An absent annotation is reported as unavailable, never as zero accuracy.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from html_table import html_table_to_multiline_text  # noqa: E402
from experiments.compare_markdown_tokens import html_to_markdown  # noqa: E402

DEFAULT_DATASET = Path(__file__).with_name("fixtures") / "combined_eval_cases.json"
FORMATS = ("markdown", "fullpath")
WORD_RE = re.compile(r"[A-Za-z0-9]+|[가-힣]+", re.UNICODE)
LINE_RE = re.compile(r"^\s*([^:\n]+):\s*(.*?)\s*$")
MARKDOWN_CELL_SPLIT = re.compile(r"(?<!\\)\|")


def _text_tokens(text: str) -> list[str]:
    """Tokenizer-free lexical features for fixed-format document retrieval."""
    terms = []
    for match in WORD_RE.findall(text.casefold()):
        terms.append(match)
        if re.search(r"[가-힣]", match) and len(match) > 1:
            terms.extend(match[i:i + 2] for i in range(len(match) - 1))
    return terms


def _normalize_answer(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().casefold())


def _as_gold_triple(item: dict) -> tuple[tuple[str, ...], str]:
    if not isinstance(item, dict) or not isinstance(item.get("path"), list):
        raise ValueError("Gold triple must have a path list")
    path = tuple(str(part).strip() for part in item["path"])
    value = str(item.get("value", "")).strip()
    if not path or not all(path) or not value:
        raise ValueError("Gold triples require nonempty path and value")
    return path, value


def load_dataset(path: Path) -> list[dict]:
    """Read intentionally annotated JSON tables (not preprocessor outputs)."""
    dataset = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(dataset, list) or not dataset:
        raise ValueError("Dataset must be a nonempty list of table records")
    ids = set()
    for table in dataset:
        if not isinstance(table, dict):
            raise ValueError("Each table must be an object")
        tid = table.get("id")
        if not isinstance(tid, str) or not tid.strip() or tid in ids:
            raise ValueError("Each table must have a unique nonempty id")
        ids.add(tid)
        if not isinstance(table.get("html"), str) or "<table" not in table["html"].lower():
            raise ValueError(f"Table {tid}: html must contain a <table>")
        if "gold_triples" in table:
            if not isinstance(table["gold_triples"], list):
                raise ValueError(f"Table {tid}: gold_triples must be a list")
            for item in table["gold_triples"]:
                _as_gold_triple(item)
        if not isinstance(table.get("qas", []), list):
            raise ValueError(f"Table {tid}: qas must be a list")
        for qa in table.get("qas", []):
            if not isinstance(qa, dict) or not isinstance(qa.get("question"), str):
                raise ValueError(f"Table {tid}: QA requires question")
            if not qa["question"].strip() or not isinstance(qa.get("answer"), str):
                raise ValueError(f"Table {tid}: QA requires nonempty question and answer string")
            if not qa["answer"].strip():
                raise ValueError(f"Table {tid}: QA answer cannot be empty")
        table.setdefault("category", "unknown")
        table.setdefault("title", tid)
    return dataset


def extract_fullpath_triples(text: str) -> list[tuple[tuple[str, ...], str]]:
    """Parse scalar 'key.path: value' lines; ignore empty container headings.

    This evaluator targets scalar cells. Embedded newlines and dots *within*
    header labels need a more expressive annotation/evaluation format.
    """
    found = []
    for line in text.splitlines():
        match = LINE_RE.match(line)
        if not match:
            continue
        key, value = match.groups()
        if not value:
            continue
        path = tuple(part.strip() for part in key.strip().split("."))
        if all(path):
            found.append((path, value))
    return found


def _md_cells(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return None
    return [
        cell.strip().replace(r"\|", "|")
        for cell in MARKDOWN_CELL_SPLIT.split(stripped[1:-1])
    ]


def extract_markdown_triples(markdown: str) -> list[tuple[tuple[str, ...], str]]:
    """Naive Markdown baseline: first row is column headers.

    For a blank top-left header, first-column body values become row labels.
    Other cells map only to their column header. Deliberately does not infer
    multirow headers or structural sections lost during Markdown flattening.
    """
    parsed = [_md_cells(line) for line in markdown.splitlines()]
    rows = [row for row in parsed if row is not None]
    if len(rows) < 3:
        return []
    headers = rows[0]
    body = rows[2:]  # skip Markdown separator
    blank_corner = bool(len(headers) > 1 and not headers[0])
    output = []
    for row in body:
        row_label = row[0] if blank_corner and row else ""
        for index, value in enumerate(row):
            if not value or index >= len(headers):
                continue
            if blank_corner and index == 0:
                continue
            header = headers[index].strip()
            if not header:
                continue
            path = ((row_label, header) if blank_corner and row_label else (header,))
            output.append((path, value))
    return output


def triple_metrics(
    predicted: list[tuple[tuple[str, ...], str]],
    gold: list[tuple[tuple[str, ...], str]],
) -> dict:
    """Exact multiset P/R/F1; extra duplicate facts are false positives."""
    pred_counts = Counter(predicted)
    gold_counts = Counter(gold)
    tp = sum((pred_counts & gold_counts).values())
    n_pred = sum(pred_counts.values())
    n_gold = sum(gold_counts.values())
    precision = tp / n_pred if n_pred else (1.0 if not n_gold else 0.0)
    recall = tp / n_gold if n_gold else (1.0 if not n_pred else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "predicted": n_pred,
        "gold": n_gold,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def _score_retrieval(question: str, document: str) -> int:
    q = set(_text_tokens(question))
    d = set(_text_tokens(document))
    return len(q & d)


def retrieve(
    question: str,
    docs: list[dict],
    method: str,
    top_k: int,
) -> list[dict]:
    """Same lexical retriever and top_k across both formats.

    Each table is a document. The scorer never receives target table ids.
    """
    ordered = sorted(
        docs,
        key=lambda item: (
            -_score_retrieval(question, item["title"] + "\n" + item[method]),
            item["id"],
        ),
    )
    return ordered[:top_k]


def openai_answer(
    question: str,
    context: str,
    model: str,
    api_key: str,
    timeout: float = 60.0,
) -> str:
    """Request one answer using the same fixed prompt for each format."""
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Answer solely from the retrieved table context. "
                    "Return only the shortest exact answer value, with no explanation. "
                    "If the answer is not in context, return UNKNOWN."
                ),
            },
            {
                "role": "user",
                "content": "Retrieved tables:\n" + context + "\n\nQuestion: " + question,
            },
        ],
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"OpenAI HTTP {exc.code}: {body}") from exc
    return str(result["choices"][0]["message"]["content"]).strip()


def _qa_metrics(rows: list[dict]) -> dict:
    total = len(rows)
    correct = sum(row["correct"] for row in rows)
    retrieval_hits = sum(row["retrieval_hit"] for row in rows)
    return {
        "n": total,
        "correct": correct,
        "exact_match": correct / total if total else None,
        "retrieval_recall_at_k": retrieval_hits / total if total else None,
    }


def evaluate(
    dataset: list[dict],
    encoding: str,
    qa_mode: str = "skip",
    model: str = "gpt-4o-mini",
    api_key: str | None = None,
    top_k: int = 1,
    answer_fn=None,
    retrieval_mode: str = "lexical",
) -> dict:
    """Measure all three axes from the same input and serialized documents."""
    import tiktoken

    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    if qa_mode not in ("skip", "openai"):
        raise ValueError("qa_mode must be skip or openai")
    if retrieval_mode not in ("lexical", "oracle"):
        raise ValueError("retrieval_mode must be lexical or oracle")
    if qa_mode == "openai" and answer_fn is None and not api_key:
        raise ValueError("OPENAI_API_KEY is required for --qa-mode openai")

    encoder = tiktoken.get_encoding(encoding)
    documents = []
    triple_rows = []
    token_rows = []
    for table in dataset:
        texts = {
            "markdown": html_to_markdown(table["html"]),
            "fullpath": html_table_to_multiline_text(table["html"]),
        }
        documents.append({"id": table["id"], "title": table["title"], **texts})
        counts = {method: len(encoder.encode(text)) for method, text in texts.items()}
        token_rows.append({
            "id": table["id"],
            "category": table["category"],
            "markdown_tokens": counts["markdown"],
            "fullpath_tokens": counts["fullpath"],
            "saved_tokens": counts["markdown"] - counts["fullpath"],
            "saved_pct": (
                100 * (counts["markdown"] - counts["fullpath"]) / counts["markdown"]
                if counts["markdown"] else None
            ),
        })
        if "gold_triples" in table:
            gold = [_as_gold_triple(t) for t in table["gold_triples"]]
            predicted = {
                "markdown": extract_markdown_triples(texts["markdown"]),
                "fullpath": extract_fullpath_triples(texts["fullpath"]),
            }
            for method in FORMATS:
                triple_rows.append({
                    "id": table["id"], "category": table["category"],
                    "format": method, **triple_metrics(predicted[method], gold),
                })

    qa_rows = []
    if qa_mode == "openai":
        for method in FORMATS:
            for table in dataset:
                for qa in table.get("qas", []):
                    chosen = retrieve(qa["question"], documents, method, top_k)
                    if retrieval_mode == "oracle":
                        # Controlled table-QA setting: only table selection is
                        # given; answers are NEVER exposed to the generator.
                        relevant = next(doc for doc in documents if doc["id"] == table["id"])
                        chosen = [relevant] + [
                            doc for doc in chosen if doc["id"] != table["id"]
                        ][:top_k - 1]
                    context = "\n\n".join(
                        f"[{doc['title']}]\n{doc[method]}" for doc in chosen
                    )
                    if answer_fn is not None:
                        response = answer_fn(qa["question"], context, method)
                    else:
                        response = openai_answer(qa["question"], context, model, api_key)
                    qa_rows.append({
                        "id": table["id"],
                        "format": method,
                        "question": qa["question"],
                        "expected": qa["answer"],
                        "predicted": response,
                        "correct": int(_normalize_answer(response) == _normalize_answer(qa["answer"])),
                        "retrieval_hit": int(table["id"] in {d["id"] for d in chosen}),
                        "retrieved_ids": [d["id"] for d in chosen],
                    })

    def aggregate_triples(method: str) -> dict | None:
        subset = [r for r in triple_rows if r["format"] == method]
        if not subset:
            return None
        tp = sum(r["tp"] for r in subset)
        np = sum(r["predicted"] for r in subset)
        ng = sum(r["gold"] for r in subset)
        p = tp / np if np else (1.0 if not ng else 0.0)
        recall = tp / ng if ng else (1.0 if not np else 0.0)
        return {
            "annotated_tables": len(subset), "tp": tp, "predicted": np, "gold": ng,
            "precision": p, "recall": recall,
            "f1": 2 * p * recall / (p + recall) if p + recall else 0.0,
        }

    sum_md = sum(row["markdown_tokens"] for row in token_rows)
    sum_fp = sum(row["fullpath_tokens"] for row in token_rows)
    summary = {
        "tables": len(dataset),
        "encoding": encoding,
        "qa_mode": qa_mode,
        "model": model if qa_mode == "openai" else None,
        "top_k": top_k,
        "retrieval_mode": retrieval_mode,
        "tokens": {
            "markdown_total": sum_md,
            "fullpath_total": sum_fp,
            "saved_tokens": sum_md - sum_fp,
            "saved_pct": 100 * (sum_md - sum_fp) / sum_md if sum_md else None,
            "fullpath_wins": sum(r["fullpath_tokens"] < r["markdown_tokens"] for r in token_rows),
            "markdown_wins": sum(r["markdown_tokens"] < r["fullpath_tokens"] for r in token_rows),
        },
        "triples": {method: aggregate_triples(method) for method in FORMATS},
        "qa": {
            method: _qa_metrics([r for r in qa_rows if r["format"] == method])
            if qa_mode == "openai" else None
            for method in FORMATS
        },
    }
    return {
        "summary": summary,
        "token_rows": token_rows,
        "triple_rows": triple_rows,
        "qa_rows": qa_rows,
        "documents": documents,
    }


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--out-dir", type=Path, default=Path("combined_results"))
    parser.add_argument("--encoding", default="o200k_base")
    parser.add_argument("--qa-mode", choices=("skip", "openai"), default="skip")
    parser.add_argument("--model", default="gpt-4o-mini")
    parser.add_argument("--top-k", type=int, default=1)
    parser.add_argument(
        "--retrieval", choices=("lexical", "oracle"), default="lexical",
        help="lexical: search across all tables; oracle: supply only relevant table identity",
    )
    args = parser.parse_args(argv)

    if args.qa_mode == "openai" and not os.getenv("OPENAI_API_KEY"):
        parser.error("--qa-mode openai requires the OPENAI_API_KEY environment variable")
    dataset = load_dataset(args.dataset)
    report = evaluate(
        dataset,
        encoding=args.encoding,
        qa_mode=args.qa_mode,
        model=args.model,
        api_key=os.getenv("OPENAI_API_KEY"),
        top_k=args.top_k,
        retrieval_mode=args.retrieval,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "summary.json").write_text(
        json.dumps(report["summary"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "details.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    _write_csv(
        args.out_dir / "tokens.csv", report["token_rows"],
        ["id", "category", "markdown_tokens", "fullpath_tokens", "saved_tokens", "saved_pct"],
    )
    _write_csv(
        args.out_dir / "triples.csv", report["triple_rows"],
        ["id", "category", "format", "tp", "predicted", "gold", "precision", "recall", "f1"],
    )
    _write_csv(
        args.out_dir / "qa.csv", report["qa_rows"],
        ["id", "format", "question", "expected", "predicted", "correct", "retrieval_hit", "retrieved_ids"],
    )
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print("Wrote " + str(args.out_dir.resolve()))
    if args.qa_mode == "skip":
        print("QA skipped (set --qa-mode openai and OPENAI_API_KEY for real QA).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
