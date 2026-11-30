"""Run WikiTableQuestions and HiTab in a single command, with separate reports.

Example (no API charges):
  python experiments/run_dual_datasets.py --download --out-dir dual_results

Actual LLM QA (API charges, roughly 2 calls per question per dataset):
  OPENAI_API_KEY=... python experiments/run_dual_datasets.py --download \
      --qa-mode openai --retrieval oracle --wtq-limit 100 --hitab-limit 100
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.evaluate_tables import main as evaluate_main  # noqa: E402
from experiments.import_hitab import convert as import_hitab  # noqa: E402
from experiments.import_wtq import convert as import_wtq  # noqa: E402

REPOS = {
    "wtq": "https://github.com/ppasupat/WikiTableQuestions.git",
    "hitab": "https://github.com/microsoft/HiTab.git",
}


def _clone_if_missing(path: Path, url: str, download: bool) -> None:
    if path.is_dir():
        return
    if not download:
        raise FileNotFoundError(
            f"{path} not found. Clone the dataset or pass --download."
        )
    if path.exists():
        raise FileExistsError(f"{path} exists but is not a directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "--depth", "1", url, str(path)], check=True)


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run(
    wtq_root: Path,
    hitab_root: Path,
    out_dir: Path,
    wtq_limit: int = 100,
    hitab_limit: int = 100,
    seed: int = 42,
    wtq_split: str = "data/pristine-unseen-tables.tsv",
    hitab_split: str = "data/test_samples_qualitycheck.jsonl",
    max_questions: int = 1,
    qa_mode: str = "skip",
    model: str = "gpt-4o-mini",
    retrieval: str = "lexical",
    top_k: int = 1,
    encoding: str = "o200k_base",
    hitab_silver_triples: bool = False,
    download: bool = False,
) -> dict:
    if wtq_limit < 1 or hitab_limit < 1 or max_questions < 1:
        raise ValueError("Both limits and max_questions must be positive")
    if qa_mode == "openai" and not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Set OPENAI_API_KEY for --qa-mode openai")

    _clone_if_missing(wtq_root, REPOS["wtq"], download)
    _clone_if_missing(hitab_root, REPOS["hitab"], download)

    wtq = import_wtq(
        wtq_root, Path(wtq_split),
        limit=wtq_limit, seed=seed, max_questions=max_questions,
    )
    hitab = import_hitab(
        hitab_root, split=hitab_split,
        limit=hitab_limit, seed=seed, max_questions=max_questions,
        silver_triples=hitab_silver_triples,
    )
    if not wtq:
        raise ValueError("WikiTableQuestions: no eligible HTML/QA table found")
    if not hitab:
        raise ValueError("HiTab: no eligible table found; check tables.zip")

    out_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, dataset in [("wtq", wtq), ("hitab", hitab)]:
        data_path = out_dir / "datasets" / f"{name}.json"
        report_dir = out_dir / name
        _save_json(data_path, dataset)
        print(
            f"\n[{name.upper()}] {len(dataset)} tables, "
            f"{sum(len(d['qas']) for d in dataset)} QA, "
            f"{sum('gold_triples' in d for d in dataset)} reference-annotated tables",
            flush=True,
        )
        evaluate_main([
            "--dataset", str(data_path),
            "--out-dir", str(report_dir),
            "--qa-mode", qa_mode,
            "--model", model,
            "--retrieval", retrieval,
            "--top-k", str(top_k),
            "--encoding", encoding,
        ])
        summary = json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))
        results[name] = {
            "dataset": str(data_path),
            "results_dir": str(report_dir),
            "source": (
                "WikiTableQuestions original released HTML" if name == "wtq"
                else "HiTab merged-cell JSON reconstructed as HTML"
            ),
            "qa_items": sum(len(d["qas"]) for d in dataset),
            "reference_origin": (
                "HiTab hierarchy-derived SILVER, not human triple gold"
                if name == "hitab" and hitab_silver_triples
                else "no imported triple references"
            ),
            "summary": summary,
        }

    manifest = {
        "warning": (
            "WTQ and HiTab are DIFFERENT test sets. Never pool their scores "
            "without stratification. HiTab HTML is RECONSTRUCTED from JSON. "
            "QA EM is a filtered, non-official exact-match metric. "
            "Unannotated triple F1 is null. Optional HiTab references are silver."
        ),
        "seed": seed,
        "qa_mode": qa_mode,
        "retrieval": retrieval,
        "model": model if qa_mode == "openai" else None,
        "encoding": encoding,
        "datasets": results,
    }
    _save_json(out_dir / "combined_summary.json", manifest)
    print("\nCombined manifest:", out_dir / "combined_summary.json")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wtq-root", type=Path, default=Path("WikiTableQuestions"))
    parser.add_argument("--hitab-root", type=Path, default=Path("HiTab"))
    parser.add_argument("--download", action="store_true", help="Clone missing public GitHub datasets")
    parser.add_argument("--wtq-split", default="data/pristine-unseen-tables.tsv")
    parser.add_argument("--hitab-split", default="data/test_samples_qualitycheck.jsonl")
    parser.add_argument("--wtq-limit", type=int, default=100)
    parser.add_argument("--hitab-limit", type=int, default=100)
    parser.add_argument("--max-questions", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--hitab-silver-triples", action="store_true")
    parser.add_argument("--qa-mode", choices=("skip", "openai"), default="skip")
    parser.add_argument("--model", default="gpt-4o-mini")
    parser.add_argument("--retrieval", choices=("lexical", "oracle"), default="lexical")
    parser.add_argument("--top-k", type=int, default=1)
    parser.add_argument("--encoding", default="o200k_base")
    parser.add_argument("--out-dir", type=Path, default=Path("dual_results"))
    args = parser.parse_args()
    try:
        run(
            wtq_root=args.wtq_root, hitab_root=args.hitab_root,
            out_dir=args.out_dir, wtq_limit=args.wtq_limit,
            hitab_limit=args.hitab_limit, seed=args.seed,
            wtq_split=args.wtq_split, hitab_split=args.hitab_split,
            max_questions=args.max_questions, qa_mode=args.qa_mode,
            model=args.model, retrieval=args.retrieval,
            top_k=args.top_k, encoding=args.encoding,
            hitab_silver_triples=args.hitab_silver_triples,
            download=args.download,
        )
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
