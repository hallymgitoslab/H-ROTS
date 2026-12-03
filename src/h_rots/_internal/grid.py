"""Span expansion and source-cell identity preservation."""

from bs4 import Tag

from .utils import _clean_header_text
from .dom import process_cell


def process_cell_spans(cell: Tag) -> tuple[int, int]:
    if cell is None:
        return 1, 1
    try:
        rowspan = int(cell.get("rowspan", 1))
        colspan = int(cell.get("colspan", 1))
    except Exception:
        return 1, 1
    if rowspan == 0:
        row = cell.find_parent("tr")
        if row is not None:
            rowspan = 1 + len(row.find_next_siblings("tr"))
    return max(rowspan, 1), max(colspan, 1)


def _cell_origin_grid(rows: list[Tag], max_cols: int | None = None) -> list[list[Tag | None]]:
    """Expand spans while retaining source-cell identity and HTML semantics.

    Bound spans to the number of actual rows; never overwrite an occupied slot.
    Scope and tag information remain available even in inherited rowspan cells.
    """
    occupied: dict[tuple[int, int], Tag] = {}
    width = 0
    for r, tr in enumerate(rows):
        c = 0
        for cell in tr.find_all(["td", "th"], recursive=False):
            rowspan, colspan = process_cell_spans(cell)
            rowspan = min(rowspan, len(rows) - r)
            for rr in range(r + 1, r + rowspan):
                if rows[rr].parent is not tr.parent:
                    rowspan = rr - r
                    break
            if max_cols is not None:
                colspan = min(colspan, max_cols)
            while any((r, cc) in occupied for cc in range(c, c + colspan)):
                c += 1
                if max_cols is not None and c >= max_cols:
                    break
            if max_cols is not None and c >= max_cols:
                break
            end = c + colspan if max_cols is None else min(c + colspan, max_cols)
            for rr in range(r, r + rowspan):
                for cc in range(c, end):
                    occupied.setdefault((rr, cc), cell)
            width = max(width, end)
            c = end
    if max_cols is not None:
        width = max_cols
    return [[occupied.get((r, c)) for c in range(width)] for r in range(len(rows))]


def _build_matrix_with_rowspan_colspan(all_rows: list[Tag], max_cols: int):
    grid = _cell_origin_grid(all_rows, max_cols)
    return _values_from_grid(grid)


def _values_from_grid(grid):
    cache = {}
    matrix = []
    for row in grid:
        values = []
        for cell in row:
            if cell is None:
                values.append(None)
                continue
            key = id(cell)
            if key not in cache:
                cache[key] = process_cell(cell)
            values.append(cache[key])
        matrix.append(values)
    return matrix


def _expanded_cell_texts(cells: list[Tag]) -> list[str]:
    texts = []
    for cell in cells:
        _, colspan = process_cell_spans(cell)
        text = _clean_header_text(cell.get_text(" ", strip=True))
        texts.extend([text] * colspan)
    return texts
