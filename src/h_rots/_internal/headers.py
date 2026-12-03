"""Header paths, schema candidates and header-related predicates."""

from bs4 import Tag

from .utils import (
    _clean_text,
    _clean_header_text,
    _norm_compare,
    _td_numeric_text,
    _td_period_text,
)
from .dom import (
    _get_direct_table_children,
    _get_direct_rows,
)
from .grid import (
    process_cell_spans,
    _cell_origin_grid,
    _expanded_cell_texts,
)


def _make_unique_headers(headers: list[str]) -> list[str]:
    bases = [_clean_header_text(h) or "COL" for h in headers]
    reserved = set(bases)
    used = set()
    result = []
    for base in bases:
        key = base
        if key in used:
            n = 1
            while f"{base}.{n}" in reserved or f"{base}.{n}" in used:
                n += 1
            key = f"{base}.{n}"
        used.add(key)
        result.append(key)
    return result


def _split_header_path(header: str) -> list[str]:
    return [part for part in str(header or "").split(".") if part]


def _header_leaf(header: str) -> str:
    parts = _split_header_path(header)
    return parts[-1] if parts else ""


def _common_prefix_parts(headers: list[str]) -> list[str]:
    if not headers:
        return []
    split_headers = [_split_header_path(header) for header in headers if header]
    if not split_headers:
        return []
    min_len = min(len(parts) for parts in split_headers)
    common = []
    for idx in range(min_len):
        candidate = split_headers[0][idx]
        if all(parts[idx] == candidate for parts in split_headers):
            common.append(candidate)
        else:
            break
    if common and all(len(parts) == len(common) for parts in split_headers):
        return []
    return common


def _join_header_path(parent: str | None, child: str | None) -> str:
    parent = _clean_header_text(parent or "")
    child = _clean_header_text(child or "")
    if not parent:
        return child
    if not child:
        return parent
    if child == parent or child.startswith(parent + "."):
        return child
    return f"{parent}.{child}"


def _compose_headers_with_prefix(lower_headers: list[str], current_headers: list[str] | None = None,
                                 explicit_prefix_parts: list[str] | None = None) -> list[str]:
    prefix_parts = explicit_prefix_parts if explicit_prefix_parts is not None else _common_prefix_parts(current_headers or [])
    composed = []
    for header in lower_headers:
        header = _clean_header_text(header)
        if not header:
            composed.append("")
            continue
        header_parts = _split_header_path(header)
        if prefix_parts and header_parts[:len(prefix_parts)] == prefix_parts:
            composed.append(".".join(header_parts))
        elif prefix_parts:
            composed.append(".".join(prefix_parts + header_parts))
        else:
            composed.append(header)
    return _make_unique_headers(composed)


def _build_header_paths_from_rows(header_rows: list[Tag]) -> list[str]:
    if not header_rows:
        return []
    # Span occupancy, not the number of physically present cells, determines
    # visual width. This also handles rows consisting of inherited rowspans.
    grid = _cell_origin_grid(header_rows)
    if not grid:
        return []
    width = max(map(len, grid), default=0)
    owner = header_rows[0].find_parent("table")
    group_ranges = []
    offset = 0
    if owner is not None:
        for group in owner.find_all("colgroup", recursive=False):
            cols = group.find_all("col", recursive=False)
            def span(tag):
                try:
                    return max(1, int(tag.get("span", 1)))
                except (TypeError, ValueError):
                    return 1
            size = sum(span(col) for col in cols) if cols else span(group)
            group_ranges.append((offset, offset + size))
            offset += size
    semantic_grid = [row[:] for row in grid]
    for r, row in enumerate(grid):
        for start, end in group_ranges:
            group_cells = {id(c): c for c in row[start:end] if c is not None and
                           c.name == "th" and str(c.get("scope", "")).lower() == "colgroup"}
            if len(group_cells) == 1:
                label = next(iter(group_cells.values()))
                for j in range(start, min(end, width)):
                    c = row[j]
                    if c is None or not _clean_header_text(c.get_text(" ", strip=True)):
                        semantic_grid[r][j] = label
    grid = semantic_grid
    headers = []
    for c in range(width):
        parts = []
        seen_cells = set()
        for row in grid:
            cell = row[c] if c < len(row) else None
            if cell is None or id(cell) in seen_cells:
                continue
            seen_cells.add(id(cell))
            val = _clean_header_text(cell.get_text(" ", strip=True))
            if val and val not in parts:
                parts.append(val)
        headers.append(".".join(parts) if parts else f"COL_{c}")
    return _make_unique_headers(headers)


def _split_misplaced_header_data(header_rows, body_rows):
    """Recover a trailing data row only with evidence from the body schema."""
    if len(header_rows) < 2 or not body_rows:
        return header_rows, []
    tail = header_rows[-1]
    cells = tail.find_all(["th", "td"], recursive=False)
    if len(cells) < 2 or any(c.name != "th" or c.get("scope") or c.get("id")
                             or process_cell_spans(c)[0] != 1 for c in cells):
        return header_rows, []
    if any(i + process_cell_spans(c)[0] >= len(header_rows)
           for i, r in enumerate(header_rows[:-1])
           for c in r.find_all(["th", "td"], recursive=False)):
        return header_rows, []
    def kind(v):
        if not v or v.casefold() in {"-", "–", "—", "..", "...", "none", "n/a", "x"}:
            return "missing"
        if _td_numeric_text(v) and not _td_period_text(v):
            return "number"
        if _td_period_text(v):
            return "period"
        return "text"
    vals = _expanded_cell_texts(cells)
    kinds = list(map(kind, vals))
    if not any(k == "number" for k in kinds) or len(set(vals)) < 2:
        return header_rows, []
    headers = _build_header_paths_from_rows(header_rows[:-1])
    if len(headers) != len(vals):
        return header_rows, []
    for row in _cell_origin_grid(body_rows[:8]):
        if len(row) != len(vals):
            continue
        other = [kind(_clean_text(c.get_text(" ", strip=True))) if c is not None else "missing" for c in row]
        pairs = [(a, b) for a, b in zip(kinds, other) if "missing" not in (a, b)]
        if ((any(a == b == "number" for a, b in pairs) or
                (kinds.count("number") >= 2 and other.count("missing") >= 2
                 and kinds[:2] == other[:2] == ["text", "text"])) and
                sum(a == b for a, b in pairs) >= max(2, (3 * len(pairs) + 3) // 4)):
            return header_rows[:-1], [tail]
    return header_rows, []


def get_header_structure(thead: Tag | None, table: Tag) -> list[str]:
    header_rows = []
    top_level_theads = _get_direct_table_children(table, "thead")
    if top_level_theads:
        for th in top_level_theads:
            header_rows.extend(th.find_all("tr", recursive=False))
    elif thead:
        header_rows.extend(thead.find_all("tr", recursive=False))
    else:
        rows = _get_direct_rows(table, table)
        first_row = rows[0] if rows else table.find("tr")
        if not first_row:
            return []
        return _make_unique_headers(_expanded_cell_texts(first_row.find_all(["th", "td"], recursive=False)))
    header_rows, _ = _split_misplaced_header_data(header_rows, _get_direct_rows(table, table))
    return _build_header_paths_from_rows(header_rows)


def _has_blank_corner_header(row: Tag | None) -> bool:
    if row is None:
        return False
    cells = row.find_all(["th", "td"], recursive=False)
    if len(cells) < 2 or cells[0].name != "th":
        return False
    _, colspan = process_cell_spans(cells[0])
    return (colspan == 1 and not _clean_header_text(cells[0].get_text(" ", strip=True))
            and all(cell.name == "th" and _clean_header_text(cell.get_text(" ", strip=True)) for cell in cells[1:]))


def _section_key_for_headers(headers: list[str]) -> str:
    prefix = _common_prefix_parts(headers)
    return ".".join(prefix + ["Section"]) if prefix else "Section"


def _is_header_like_data_row(row_data: dict, headers: list[str]) -> bool:
    if not row_data or not headers:
        return False
    total = 0
    matched = 0
    for header in headers:
        if header not in row_data:
            continue
        total += 1
        if _norm_compare(row_data.get(header)) == _norm_compare(_header_leaf(header)):
            matched += 1
    return total >= 2 and matched == total and total == len(headers)
