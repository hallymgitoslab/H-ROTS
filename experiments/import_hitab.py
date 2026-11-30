"""Import HiTab QA samples and annotated tables into the combined HTML evaluator.

HiTab provides JSON table matrices, merged regions and header trees, NOT original
webpage HTML. We reconstruct HTML faithfully from these provided structures.

Run:
  python experiments/import_hitab.py --hitab-root ./HiTab --limit 100 \
      --out hitab_100.json

Optional --silver-triples uses HiTab's *annotated hierarchy trees* to derive
reference facts without calling this repository's parser. These references are
SILVER (automatic, not independently manually checked triple gold).
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from html import escape
import json
from pathlib import Path
import random
import re
from zipfile import ZipFile


DEFAULT_SPLIT = "data/test_samples_qualitycheck.jsonl"
SAFE_TABLE_ID = re.compile(r"^[A-Za-z0-9_.-]+$")


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as src:
        for n, line in enumerate(src, start=1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSONL {path}:{n}") from exc
    return rows


def _scalar_answer(answer) -> str | None:
    """Filter multi-valued answers. HiTab's official QA metric is different."""
    if not isinstance(answer, list) or len(answer) != 1:
        return None
    value = answer[0]
    if value is None or isinstance(value, (list, dict, bool)):
        return None
    if isinstance(value, float):
        return f"{value:g}" if value.is_integer() else str(value)
    result = str(value).strip()
    return result if result else None


class TableStore:
    """Read extracted JSONs OR HiTab's distributed data/tables.zip directly."""

    def __init__(self, root: Path):
        self.root = root
        self.zip_path = root / "data" / "tables.zip"
        self.archive = ZipFile(self.zip_path) if self.zip_path.is_file() else None
        self.names = (
            [name for name in self.archive.namelist() if name.endswith(".json")]
            if self.archive else []
        )

    def close(self) -> None:
        if self.archive:
            self.archive.close()

    def load(self, table_id: str) -> dict:
        if not SAFE_TABLE_ID.fullmatch(table_id):
            raise ValueError("Unsafe HiTab table id: " + table_id)
        name = table_id + ".json"
        if self.archive:
            candidates = [p for p in self.names if p.split("/")[-1] == name]
            # HiTab README describes tables/hmt; prefer it if both formats exist.
            candidates.sort(key=lambda p: ("/hmt/" not in "/" + p, p))
            for path in candidates:
                obj = json.loads(self.archive.read(path).decode("utf-8"))
                if isinstance(obj, dict) and "texts" in obj:
                    return obj
        else:
            root = self.root / "data" / "tables"
            if root.is_dir():
                candidates = sorted(root.rglob(name), key=lambda p: ("hmt" not in p.parts, str(p)))
                for path in candidates:
                    obj = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(obj, dict) and "texts" in obj:
                        return obj
        raise FileNotFoundError(
            f"HiTab table {table_id} not found in data/tables.zip or "
            "data/tables/**. Check the HiTab checkout."
        )


def _matrix(table: dict) -> tuple[list[list[str]], int, int]:
    source = table.get("texts")
    if not isinstance(source, list) or not source or not all(isinstance(row, list) for row in source):
        raise ValueError("HiTab table has no valid texts matrix")
    width = len(source[0])
    if not width or any(len(row) != width for row in source):
        raise ValueError("HiTab texts matrix must be rectangular")
    matrix = [
        [str(val).strip() if val is not None else "" for val in row]
        for row in source
    ]
    top = int(table.get("top_header_rows_num", 0))
    left = int(table.get("left_header_columns_num", 0))
    if not (0 <= top <= len(matrix)) or not (0 <= left <= width):
        raise ValueError("Invalid HiTab header counts")
    return matrix, top, left


def _merged_map(table: dict, height: int, width: int) -> tuple[dict, dict]:
    """Return core regions and covered positions; validate overlap and bounds."""
    regions = {}
    covered = {}
    for region in table.get("merged_regions", []):
        r0 = int(region["first_row"])
        r1 = int(region["last_row"])
        c0 = int(region["first_column"])
        c1 = int(region["last_column"])
        if not (0 <= r0 <= r1 < height and 0 <= c0 <= c1 < width):
            raise ValueError("HiTab merged region out of bounds")
        if r0 != r1 or c0 != c1:
            if (r0, c0) in regions or (r0, c0) in covered:
                raise ValueError("Overlapping HiTab merges")
            for rr in range(r0, r1 + 1):
                for cc in range(c0, c1 + 1):
                    if (rr, cc) in covered or ((rr, cc) in regions and (rr, cc) != (r0, c0)):
                        raise ValueError("Overlapping HiTab merges")
                    covered[(rr, cc)] = (r0, c0)
            regions[(r0, c0)] = (r1, c1)
    return regions, covered


def table_to_html(table: dict, *, top_header_rows: int | None = None) -> str:
    """Reconstruct HTML, optionally using an independently audited header boundary.

    HiTab's annotated top-header region may include a physical data row.
    Never guess a new boundary from numerical cell content: years and other
    numbers can also be legitimate column headers.
    """
    matrix, top, left = _matrix(table)
    if top_header_rows is not None:
        if type(top_header_rows) is not int or not 0 <= top_header_rows <= len(matrix):
            raise ValueError("Invalid audited top-header row count")
        top = top_header_rows
    height = len(matrix)
    width = len(matrix[0])
    regions, covered = _merged_map(table, height, width)

    def render_rows(first: int, last: int) -> list[str]:
        html_rows = []
        for r in range(first, last):
            cells = []
            for c in range(width):
                if (r, c) in covered and covered[(r, c)] != (r, c):
                    continue
                end_r, end_c = regions.get((r, c), (r, c))
                if r < top <= end_r:
                    raise ValueError("Merge crosses <thead>/<tbody> boundary")
                attrs = []
                if end_r > r:
                    attrs.append(f' rowspan="{end_r - r + 1}"')
                if end_c > c:
                    attrs.append(f' colspan="{end_c - c + 1}"')
                tag = "th" if r < top or c < left else "td"
                cells.append(
                    f"<{tag}{''.join(attrs)}>{escape(matrix[r][c], quote=False)}</{tag}>"
                )
            html_rows.append("<tr>" + "".join(cells) + "</tr>")
        return html_rows

    parts = ["<table>"]
    if top:
        parts += ["<thead>", *render_rows(0, top), "</thead>"]
    if top < height:
        parts += ["<tbody>", *render_rows(top, height), "</tbody>"]
    parts.append("</table>")
    return "".join(parts)


def _header_chains(root: dict, matrix: list[list[str]], regions: dict, axis: str, target: int) -> list[str] | None:
    """Resolve a unique deepest header leaf covering a data row or column.

    Path comes from HiTab's published hierarchy, not our HTML preprocessor.
    Returns None if the hierarchy cannot resolve the target without guessing.
    """
    candidates = []

    def traverse(node: dict, labels: list[str]) -> None:
        r = int(node["row_index"])
        c = int(node["column_index"])
        if r >= 0 and c >= 0:
            if r >= len(matrix) or c >= len(matrix[0]):
                return
            value = matrix[r][c].strip()
            if value:
                labels = labels + [value]
            r1, c1 = regions.get((r, c), (r, c))
            if axis == "top":
                covers = c <= target <= c1
            else:
                covers = r <= target <= r1
            if not covers:
                return
        kids = node.get("children") or []
        matching = 0
        for child in kids:
            before = len(candidates)
            traverse(child, labels)
            if len(candidates) > before:
                matching += 1
        if matching == 0 and labels:
            candidates.append(labels)

    traverse(root, [])
    if not candidates:
        return None
    deepest = max(map(len, candidates))
    matches = [path for path in candidates if len(path) == deepest]
    return matches[0] if len(matches) == 1 else None


def derive_silver_triples(table: dict) -> list[dict] | None:
    """Derive path/value pairs from HiTab hierarchy independently of our parser.

    Only returns labels when all nonempty data cells resolve unambiguously.
    The references are *silver*: the source annotations were about hierarchy,
    not independently judged full-path triples.
    """
    matrix, top, left = _matrix(table)
    regions, covered = _merged_map(table, len(matrix), len(matrix[0]))
    if not (top and left and isinstance(table.get("top_root"), dict)
            and isinstance(table.get("left_root"), dict)):
        return None
    facts = []
    for r in range(top, len(matrix)):
        for c in range(left, len(matrix[r])):
            if (r, c) in covered and covered[(r, c)] != (r, c):
                continue
            value = matrix[r][c].strip()
            if not value:
                continue
            row_headers = _header_chains(table["left_root"], matrix, regions, "left", r)
            col_headers = _header_chains(table["top_root"], matrix, regions, "top", c)
            if not row_headers or not col_headers:
                return None
            facts.append({"path": row_headers + col_headers, "value": value})
    return facts if facts else None


def load_header_overrides(path: Path) -> dict:
    """Read a version-checked, manually audited mapping of HiTab table IDs."""
    overrides = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(overrides, dict):
        raise ValueError("Header overrides must be an object keyed by table ID")
    for table_id, entry in overrides.items():
        if not SAFE_TABLE_ID.fullmatch(table_id) or not isinstance(entry, dict):
            raise ValueError(f"Invalid header override: {table_id}")
        old = entry.get("expected_top_header_rows")
        new = entry.get("top_header_rows")
        reason = entry.get("reason")
        if (type(old) is not int or type(new) is not int
                or not 0 <= new < old
                or not isinstance(reason, str) or not reason.strip()):
            raise ValueError(f"Invalid header override: {table_id}")
    return overrides


def convert(
    root: Path,
    split: str = DEFAULT_SPLIT,
    limit: int = 100,
    seed: int = 42,
    max_questions: int = 1,
    silver_triples: bool = False,
    header_overrides: dict | None = None,
) -> list[dict]:
    if limit < 1 or max_questions < 1:
        raise ValueError("limit and max_questions must be positive")
    path = root / split
    if not path.is_file():
        raise FileNotFoundError(path)
    header_overrides = header_overrides or {}
    grouped = defaultdict(list)
    for sample in _read_jsonl(path):
        table_id = str(sample.get("table_id", ""))
        question = str(sample.get("question", "")).strip()
        answer = _scalar_answer(sample.get("answer"))
        if not table_id or not question or answer is None:
            continue
        grouped[table_id].append({
            "question": question,
            "answer": answer,
            "qid": str(sample.get("id", "")),
        })

    selected = sorted(grouped)
    random.Random(seed).shuffle(selected)
    cases = []
    source = TableStore(root)
    try:
        for table_id in selected:
            if len(cases) >= limit:
                break
            try:
                table = source.load(table_id)
                override = header_overrides.get(table_id)
                if override is None:
                    html = table_to_html(table)
                else:
                    _, annotated_top, _ = _matrix(table)
                    if annotated_top != override["expected_top_header_rows"]:
                        raise ValueError(
                            f"Stale header override for {table_id}: "
                            f"expected {override['expected_top_header_rows']}, got {annotated_top}"
                        )
                    html = table_to_html(table, top_header_rows=override["top_header_rows"])
            except (FileNotFoundError, ValueError, KeyError, TypeError):
                # An audited correction must never silently change the sample.
                if table_id in header_overrides:
                    raise
                # Skip ineligible tables; actual sample count is always reported.
                continue
            case = {
                "id": "hitab:" + table_id,
                "category": "hitab_reconstructed_html",
                "title": str(table.get("title", table_id)),
                "html": html,
                "qas": grouped[table_id][:max_questions],
                "source_table_id": table_id,
                "source_format": "HiTab JSON matrix -> reconstructed HTML",
            }
            if override is not None:
                case["header_boundary_override"] = dict(override)
                # The original hierarchy-derived silver may encode the old
                # boundary. Do not silently evaluate against incompatible gold.
                if silver_triples:
                    case["reference_origin"] = "Not derived: audited header boundary differs from source hierarchy"
            if silver_triples and override is None:
                silver = derive_silver_triples(table)
                if silver:
                    case["gold_triples"] = silver
                    case["reference_origin"] = "HiTab hierarchy-derived silver (not manual gold)"
            cases.append(case)
    finally:
        source.close()
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hitab-root", type=Path, required=True)
    parser.add_argument("--split", default=DEFAULT_SPLIT)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-questions", type=int, default=1)
    parser.add_argument("--silver-triples", action="store_true")
    parser.add_argument("--header-overrides", type=Path, help="JSON file of audited physical header row counts; default preserves source annotations")
    parser.add_argument("--out", type=Path, default=Path("hitab_100.json"))
    args = parser.parse_args()
    dataset = convert(
        args.hitab_root, args.split, args.limit, args.seed,
        args.max_questions, args.silver_triples,
        load_header_overrides(args.header_overrides) if args.header_overrides else None,
    )
    if not dataset:
        parser.error("No valid HiTab tables found in tables.zip / extracted tables")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"HiTab: {len(dataset)}/{args.limit} tables; "
          f"{sum(len(x['qas']) for x in dataset)} QA; "
          f"{sum('gold_triples' in x for x in dataset)} silver-annotated tables")
    print(f"Audited header boundary corrections: {sum('header_boundary_override' in x for x in dataset)}")
    print("HTML is reconstructed from HiTab JSON; NOT source-page HTML.")


if __name__ == "__main__":
    main()
