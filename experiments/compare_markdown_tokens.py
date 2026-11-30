"""Reproducible token-size benchmark: normalized Markdown vs Full-Path text.

Both representations are generated from identical HTML input. The Markdown
baseline expands rowspan/colspan into a rectangular grid; it does not attempt
the specialized semantic inference performed by table_Preprocessor.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from html_table import html_table_to_multiline_text, process_cell_spans  # noqa: E402

DEFAULT_CASES = Path(__file__).with_name("fixtures") / "token_benchmark_cases.json"
CSV_COLUMNS = (
    "encoding", "id", "category", "markdown_tokens", "fullpath_tokens",
    "saved_tokens", "token_saving_pct", "markdown_bytes", "fullpath_bytes",
    "expected_value_count", "markdown_value_hits", "fullpath_value_hits",
)


def _cell_text(cell) -> str:
    """Flatten a Markdown cell without interpreting nested HTML as headers."""
    text = " ".join(cell.stripped_strings)
    return re.sub(r"\s+", " ", text).strip().replace("|", r"\|")


def html_to_markdown(html: str) -> str:
    """Use a deterministic, span-expanded Markdown table as the baseline.

    All rows belong to the outermost table. The first visual row becomes the
    Markdown header (standard Markdown has no native row/colspan notation).
    Nested-table content is text-flattened rather than recursively serialized.
    """
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if table is None:
        return ""

    caption = table.find("caption", recursive=False)
    rows = [row for row in table.find_all("tr") if row.find_parent("table") is table]
    if not rows:
        return ""

    grid = {}
    for row_idx, row in enumerate(rows):
        column = 0
        for cell in row.find_all(["th", "td"], recursive=False):
            while (row_idx, column) in grid:
                column += 1
            rowspan, colspan = process_cell_spans(cell)
            value = _cell_text(cell)
            # The source row group is intentionally not altered.
            for r in range(row_idx, min(row_idx + rowspan, len(rows))):
                for c in range(column, column + colspan):
                    grid[(r, c)] = value
            column += colspan

    width = max((c for _, c in grid), default=-1) + 1
    if width == 0:
        return ""
    rendered_rows = [
        [grid.get((r, c), "") for c in range(width)]
        for r in range(len(rows))
    ]

    def md_row(values):
        return "| " + " | ".join(values) + " |"

    lines = [
        md_row(rendered_rows[0]),
        md_row(["---"] * width),
        *(md_row(values) for values in rendered_rows[1:]),
    ]
    if caption:
        lines.insert(0, "")
        lines.insert(0, "**" + " ".join(caption.stripped_strings) + "**")
    return "\n".join(lines)


def load_cases(dataset: Path, html_dir: Path | None = None) -> list[dict]:
    """Read annotated JSON fixtures and optionally unannotated real HTML files."""
    cases = json.loads(dataset.read_text(encoding="utf-8"))
    if not isinstance(cases, list):
        raise ValueError("Fixture root must be a JSON list")
    ids = set()
    for case in cases:
        if not isinstance(case, dict) or not all(k in case for k in ("id", "html")):
            raise ValueError("Each fixture must contain id and html")
        if case["id"] in ids:
            raise ValueError("Duplicate fixture id: " + str(case["id"]))
        ids.add(case["id"])
        case.setdefault("category", "uncategorized")
        case.setdefault("expected_values", [])

    if html_dir is not None:
        if not html_dir.is_dir():
            raise ValueError("HTML directory does not exist: " + str(html_dir))
        for path in sorted(html_dir.rglob("*.html")):
            relative = path.relative_to(html_dir).as_posix()
            case_id = "file:" + relative
            if case_id in ids:
                raise ValueError("Duplicate HTML case id: " + case_id)
            ids.add(case_id)
            cases.append({
                "id": case_id,
                "category": "external_html",
                "html": path.read_text(encoding="utf-8"),
                "expected_values": [],  # unannotated, not zero accuracy
            })
    return cases


def _value_hits(text: str, values: list[str]) -> int:
    """Literal value-presence proxy, NOT semantic-relation correctness."""
    return sum(bool(v) and str(v) in text for v in values)


def benchmark_case(case: dict, encoder, encoding_name: str) -> dict:
    markdown = html_to_markdown(case["html"])
    fullpath = html_table_to_multiline_text(case["html"])
    md_tokens = len(encoder.encode(markdown))
    fp_tokens = len(encoder.encode(fullpath))
    values = case.get("expected_values", [])
    return {
        "encoding": encoding_name,
        "id": case["id"],
        "category": case.get("category", "uncategorized"),
        "markdown_tokens": md_tokens,
        "fullpath_tokens": fp_tokens,
        "saved_tokens": md_tokens - fp_tokens,
        "token_saving_pct": round(100 * (md_tokens - fp_tokens) / md_tokens, 2)
        if md_tokens else None,
        "markdown_bytes": len(markdown.encode("utf-8")),
        "fullpath_bytes": len(fullpath.encode("utf-8")),
        "expected_value_count": len(values),
        "markdown_value_hits": _value_hits(markdown, values),
        "fullpath_value_hits": _value_hits(fullpath, values),
        "markdown_output": markdown,
        "fullpath_output": fullpath,
    }


def summarize(rows: list[dict]) -> list[dict]:
    """Compute macro case win count and micro totals per tokenizer."""
    result = []
    for encoding in sorted({r["encoding"] for r in rows}):
        subset = [r for r in rows if r["encoding"] == encoding]
        md_total = sum(r["markdown_tokens"] for r in subset)
        fp_total = sum(r["fullpath_tokens"] for r in subset)
        annotated = [r for r in subset if r["expected_value_count"]]
        result.append({
            "encoding": encoding,
            "cases": len(subset),
            "markdown_tokens": md_total,
            "fullpath_tokens": fp_total,
            "saved_tokens": md_total - fp_total,
            "token_saving_pct": round(
                100 * (md_total - fp_total) / md_total, 2
            ) if md_total else None,
            "fullpath_wins": sum(r["fullpath_tokens"] < r["markdown_tokens"] for r in subset),
            "markdown_wins": sum(r["markdown_tokens"] < r["fullpath_tokens"] for r in subset),
            "ties": sum(r["markdown_tokens"] == r["fullpath_tokens"] for r in subset),
            "annotated_cases": len(annotated),
            "gold_values": sum(r["expected_value_count"] for r in annotated),
            "markdown_value_hits": sum(r["markdown_value_hits"] for r in annotated),
            "fullpath_value_hits": sum(r["fullpath_value_hits"] for r in annotated),
        })
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--html-dir", type=Path, help="Additional UTF-8 *.html files")
    parser.add_argument(
        "--encodings", nargs="+", default=["cl100k_base", "o200k_base"],
        help="tiktoken encoding names to evaluate",
    )
    parser.add_argument("--out-dir", type=Path, help="Write results.json and results.csv")
    parser.add_argument("--show-outputs", action="store_true")
    args = parser.parse_args(argv)

    try:
        import tiktoken
    except ImportError as exc:
        raise SystemExit(
            "Install benchmark dependencies: pip install beautifulsoup4 tiktoken"
        ) from exc

    cases = load_cases(args.cases, args.html_dir)
    results = []
    for encoding in args.encodings:
        encoder = tiktoken.get_encoding(encoding)
        results.extend(benchmark_case(case, encoder, encoding) for case in cases)
    summaries = summarize(results)

    print(f"Cases: {len(cases)}")
    for s in summaries:
        print(
            f"[{s['encoding']}] Markdown={s['markdown_tokens']} "
            f"Full-Path={s['fullpath_tokens']} "
            f"Saved={s['saved_tokens']} ({s['token_saving_pct']}%), "
            f"wins(F/M/tie)={s['fullpath_wins']}/{s['markdown_wins']}/{s['ties']}"
        )
    for row in results:
        print(
            f"{row['encoding']:12} {row['id']:29} "
            f"MD={row['markdown_tokens']:5} FP={row['fullpath_tokens']:5} "
            f"save={row['token_saving_pct']}%"
        )
        if args.show_outputs:
            print("MARKDOWN:\n" + row["markdown_output"])
            print("FULL-PATH:\n" + row["fullpath_output"])

    if args.out_dir is not None:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "experiment": "markdown_vs_fullpath",
            "tokenizer_library": "tiktoken",
            "encodings": args.encodings,
            "methodology": (
                "Both from same HTML. Markdown expands spans and text-flattens "
                "nested tables. Value hits mean literal substring presence "
                "only, not semantic accuracy."
            ),
            "summaries": summaries,
            "cases": results,
        }
        (args.out_dir / "results.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        with (args.out_dir / "results.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for row in results:
                writer.writerow({key: row[key] for key in CSV_COLUMNS})
        print("Saved to " + str(args.out_dir.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
