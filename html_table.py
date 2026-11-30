"""Deterministic HTML-table preprocessing.

Original Full-Path API retained. New optional scoped/multilevel row-header
handling and prefix-compressed Key-Value serialization; no LLM required.
"""
import re
import json
from bs4 import BeautifulSoup, Tag, Comment
from copy import copy


# (1) 공통 유틸 함수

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


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _clean_multiline_lines(text: str) -> list[str]:
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in raw.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            lines.append(line)
    return lines


def _clean_multiline_text(text: str) -> str:
    return "\n".join(_clean_multiline_lines(text))


def _clean_header_text(text: str) -> str:
    return _clean_text(text).strip(".")


def _remove_comments(soup: BeautifulSoup) -> None:
    for comment in soup.find_all(string=lambda x: isinstance(x, Comment)):
        comment.extract()


def _get_direct_table_children(table: Tag, name: str) -> list[Tag]:
    return [tag for tag in table.find_all(name) if tag.find_parent("table") is table]


def _get_direct_rows(container: Tag, owner_table: Tag) -> list[Tag]:
    rows = []
    for tr in container.find_all("tr"):
        if tr.find_parent("table") is not owner_table:
            continue
        section_parent = tr.find_parent(["thead", "tfoot"])
        if section_parent is not None and section_parent.find_parent("table") is owner_table:
            continue
        rows.append(tr)
    return rows


def _extract_caption_text(table: Tag) -> str:
    caption = table.find("caption", recursive=False)
    if not caption:
        return ""
    return _clean_text(caption.get_text(" ", strip=True))


def clean_html_except_li_br(cell: Tag) -> str:
    soup = BeautifulSoup(cell.decode_contents(), "html.parser")
    _remove_comments(soup)
    for tag in soup.find_all(True):
        if tag.name == "br":
            tag.replace_with("\n")
        else:
            tag.unwrap()
    return _clean_multiline_text(str(soup))


def _find_top_level_nested_tables(cell: Tag) -> list[Tag]:
    result = []
    for table in cell.find_all("table"):
        parent = table.parent
        has_table_ancestor_between = False
        while parent is not None and parent is not cell:
            if isinstance(parent, Tag) and parent.name == "table":
                has_table_ancestor_between = True
                break
            parent = parent.parent
        if not has_table_ancestor_between:
            result.append(table)
    return result


def process_cell(cell: Tag):
    nested_tables = _find_top_level_nested_tables(cell)
    if not nested_tables:
        return clean_html_except_li_br(cell)
    # Keep the source DOM available for later structural classification.
    cell = copy(cell)
    nested_tables = _find_top_level_nested_tables(cell)
    nested_data_list = []
    for nested_table in nested_tables:
        nested_data_list.append(process_html_table_be(str(nested_table)))
    for nested_table in nested_tables:
        nested_table.decompose()
    cleaned_text = clean_html_except_li_br(cell).strip()
    if not cleaned_text and len(nested_data_list) == 1:
        return nested_data_list[0]
    result = []
    if cleaned_text:
        result.append(cleaned_text)
    result.extend(nested_data_list)
    return result


# (2) Header path 처리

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


# (3) RowSpan / ColSpan matrix 처리

def _handle_duplicate_keys(row_data: dict, header: str, value) -> dict:
    header = _clean_header_text(header) or "COL"
    if header in row_data:
        if row_data[header] != value:
            suffix = 1
            new_header = f"{header}.{suffix}"
            while new_header in row_data:
                suffix += 1
                new_header = f"{header}.{suffix}"
            row_data[new_header] = value
    else:
        row_data[header] = value
    return row_data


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


# (4) row value 저장

def _normalize_value_for_storage(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return _clean_multiline_text(value)
    if isinstance(value, list):
        return [_normalize_value_for_storage(item) for item in value]
    if isinstance(value, dict):
        return {_clean_header_text(k): _normalize_value_for_storage(v) for k, v in value.items()}
    return _clean_text(str(value))


def _add_value_to_row(row_data: dict, key: str, value):
    key = _clean_header_text(key) or "COL"
    return _handle_duplicate_keys(row_data, key, _normalize_value_for_storage(value))


def _value_is_empty(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return _clean_multiline_text(value) == ""
    if isinstance(value, list):
        return all(_value_is_empty(item) for item in value)
    if isinstance(value, dict):
        return all(_value_is_empty(item) for item in value.values())
    return _clean_text(str(value)) == ""


# (5) 중간 header / section row 감지

def _expanded_cell_texts(cells: list[Tag]) -> list[str]:
    texts = []
    for cell in cells:
        _, colspan = process_cell_spans(cell)
        text = _clean_header_text(cell.get_text(" ", strip=True))
        texts.extend([text] * colspan)
    return texts


def _norm_compare(text) -> str:
    return re.sub(r"\s+", "", str(text or "").strip().lower())


def _shared_unit_label(cell: Tag) -> str | None:
    # Conservative vocabulary: do not treat arbitrary merged text as a unit.
    if cell.find(["table", "img", "svg", "input", "object", "video", "audio", "iframe"]):
        return None
    text = _clean_text(cell.get_text(" ", strip=True))
    if text.casefold() in {"percent", "percentage", "%", "number", "count",
                          "per cent", "백분율", "비율", "개수"}:
        return text
    return None


def _detect_unit_row(tr: Tag, headers: list[str]) -> str | None:
    cells = tr.find_all(["th", "td"], recursive=False)
    if len(headers) < 3 or len(cells) != 2:
        return None
    corner, unit = cells
    if (corner.name != "th" or _clean_text(corner.get_text(" ", strip=True))
            or corner.find(True) or process_cell_spans(corner) != (1, 1)
            or process_cell_spans(unit) != (1, len(headers) - 1)):
        return None
    return _shared_unit_label(unit)


def _detect_schema_refresh_row(tr: Tag, current_headers: list[str], *, allow_all_th_schema_refresh: bool = True) -> list[str] | None:
    cells = tr.find_all(["th", "td"], recursive=False)
    # A single physical cell spanning multiple columns is a section/note,
    # not a replacement schema, even if it expands to several slots.
    if len(cells) < 2:
        return None
    # Explicit row scopes mark data-row identifiers, not new column schemas.
    if any(str(cell.get("scope", "")).lower() in ("row", "rowgroup") for cell in cells):
        return None
    lower_headers = _expanded_cell_texts(cells)
    if not lower_headers:
        return None
    all_th = all(cell.name == "th" for cell in cells)
    current_leafs = [_header_leaf(header) for header in current_headers]
    same_len = len(lower_headers) == len(current_headers)
    match_count = 0
    if same_len:
        for left, right in zip(lower_headers, current_leafs):
            if _norm_compare(left) == _norm_compare(right):
                match_count += 1
    looks_like_repeated_schema = same_len and match_count == len(current_headers)
    if looks_like_repeated_schema:
        return current_headers[:]
    if not looks_like_repeated_schema and not (all_th and allow_all_th_schema_refresh):
        return None
    if len(lower_headers) <= 1:
        return None
    # Numeric body records encoded entirely as TH are not new schemas.
    if all_th and not any(str(c.get("scope", "")).lower() in ("col", "colgroup") for c in cells):
        values = [_clean_text(c.get_text(" ", strip=True)) for c in cells]
        if any(_td_numeric_text(v) and not _td_period_text(v) for v in values[1:]):
            return None
    return _compose_headers_with_prefix(lower_headers=lower_headers, current_headers=current_headers)


def _detect_section_row(tr: Tag, current_headers: list[str]) -> str | None:
    cells = tr.find_all(["th", "td"], recursive=False)
    if len(cells) != 1:
        return None
    cell = cells[0]
    _, colspan = process_cell_spans(cell)
    if colspan < 2 or (current_headers and colspan < len(current_headers)):
        return None
    if cell.find("table"):
        return None
    text = _clean_text(cell.get_text(" ", strip=True))
    return text if text else None


def _detect_split_section_row(tr: Tag, headers: list[str]) -> str | None:
    cells = tr.find_all(["th", "td"], recursive=False)
    if len(headers) < 3 or len(cells) != 2:
        return None
    label, blank = cells
    if label.name != "th" or blank.name != "td":
        return None
    if str(label.get("scope", "")).lower() not in ("", "rowgroup"):
        return None
    if process_cell_spans(label) != (1, 1):
        return None
    if process_cell_spans(blank) != (1, len(headers) - 1):
        return None
    if tr.find(["table", "img", "svg", "input", "object", "video", "audio", "iframe"]):
        return None
    if _clean_text(blank.get_text(" ", strip=True)):
        return None
    return _clean_text(label.get_text(" ", strip=True)) or None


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


# (6) tfoot 처리

def _extract_tfoot_note(table: Tag) -> str:
    tfoots = _get_direct_table_children(table, "tfoot")
    if not tfoots:
        return ""
    notes = []
    for tfoot in tfoots:
        for row in tfoot.find_all("tr", recursive=False):
            parts = []
            for cell in row.find_all(["th", "td"], recursive=False):
                text = _clean_multiline_text(clean_html_except_li_br(cell))
                if text:
                    parts.append(text)
            if parts:
                notes.append(" | ".join(parts))
    return "\n".join(notes).strip()


def _tfoot_key_for_headers(headers: list[str]) -> str:
    prefix = _common_prefix_parts(headers)
    return ".".join(prefix + ["Footnote"]) if prefix else "Table.Footnote"


def _append_tfoot_note(data: list[dict], headers: list[str], footnote: str) -> list[dict]:
    if not footnote:
        return data
    result = list(data) if data else []
    result.append({_tfoot_key_for_headers(headers): footnote})
    return result


# (7) header 기반 extraction

def _anonymous_column(header: str) -> bool:
    return bool(re.fullmatch(r"COL(?:_\d+)?", header))


def _leading_row_headers(origins: list[Tag | None], values: list, headers: list[str]) -> tuple[list[int], list[str]]:
    """Recognize safe, explicitly identified leading row labels.

    Anonymous columns with body TH, or explicit scope=row/rowgroup, qualify.
    A named column without explicit row scope remains an ordinary field. Never
    infer a row-header solely because its value is text or a number.
    """
    indices, labels, seen = [], [], set()
    # An all-TH row may contain data encoded as TH; avoid promoting it unless
    # a row scope explicitly identifies which TH cells are row headers.
    distinct = {id(c): c for c in origins if c is not None}.values()
    mixed = any(c.name == "td" for c in distinct)
    for i, (cell, value, header) in enumerate(zip(origins, values, headers)):
        if cell is None or cell.name != "th":
            break
        scope = str(cell.get("scope", "")).lower()
        if scope not in ("row", "rowgroup") and not (mixed and _anonymous_column(header)):
            break
        if not isinstance(value, str) or not value.strip() or "\n" in value or cell.find("table"):
            break
        # A single horizontally merged label is included once, but all its
        # visual slots are retained as header slots.
        indices.append(i)
        if id(cell) not in seen:
            labels.append(_clean_header_text(value))
            seen.add(id(cell))
    if len(indices) == len(headers) or not labels or not all(labels):
        return [], []
    return indices, labels


def _rows_to_dicts_with_headers(rows: list[Tag], headers: list[str], section_context: str | None = None,
                               blank_corner_row_headers: bool = False, unit_context: str | None = None,
                               origin_rows=None, rowgroup_contexts=None) -> list[dict]:
    if not rows or len(headers) <= 0:
        return []
    origins = _cell_origin_grid(rows) if origin_rows is None else origin_rows
    width = max((i + 1 for row in origins for i, c in enumerate(row) if c is not None), default=0)
    max_cols = max(len(headers), width)
    headers = _make_unique_headers(headers + [f"COL_{i}" for i in range(len(headers), max_cols)])
    origins = [(row + [None] * max_cols)[:max_cols] for row in origins]
    matrix = _values_from_grid(origins)
    owner = rows[0].find_parent("table")
    id_index = {}
    if owner is not None:
        for h in _get_direct_table_children(owner, "th"):
            if h.get("id"):
                id_index.setdefault(h["id"], []).append(h)
    data = []
    for row_idx, row_cells in enumerate(matrix):
        if all(_value_is_empty(cell) for cell in row_cells):
            continue
        row_data = {}
        if section_context:
            row_data[_section_key_for_headers(headers)] = section_context
        indices, labels = _leading_row_headers(origins[row_idx], row_cells, headers)
        # Preserve named row identifier fields, even when a scope says they
        # also qualify the data path. Anonymous labels live in the path itself.
        row_prefix = ".".join(labels)
        current_origins = origins[row_idx]
        scoped = rowgroup_contexts[row_idx] if rowgroup_contexts else []
        for cidx, cell_val in enumerate(row_cells):
            col_name = headers[cidx] if cidx < len(headers) else f"COL_{cidx}"
            if cidx in indices:
                if not _anonymous_column(col_name):
                    _add_value_to_row(row_data, col_name, cell_val)
                continue
            cell = current_origins[cidx]
            extra = list(labels)
            # Explicit rowgroup applies only within its owner group; row
            # scopes can occur in the middle of a record, not only at left.
            if cell is not None and cell.name == "td":
                for j, h in scoped:
                    if j < cidx:
                        label = _clean_header_text(h.get_text(" ", strip=True))
                        if label and label not in extra:
                            extra.insert(0, label)
                for j, h in enumerate(current_origins[:cidx]):
                    if (j not in indices and h is not None and h.name == "th"
                            and str(h.get("scope", "")).lower() == "row"):
                        label = _clean_header_text(h.get_text(" ", strip=True))
                        if label and label not in extra:
                            extra.append(label)
            if extra:
                col_name = ".".join(extra + [col_name])
            # F08: explicit IDREF association overrides positional inference.
            if cell is not None and cell.has_attr("headers"):
                refs = cell["headers"]
                if isinstance(refs, str):
                    refs = refs.split()
                linked = [_clean_header_text(id_index[r][0].get_text(" ", strip=True))
                          for r in dict.fromkeys(refs) if len(id_index.get(r, [])) == 1]
                if any(linked):
                    col_name = ".".join(p for p in linked if p)
            _add_value_to_row(row_data, col_name, cell_val if cell_val is not None else "")
        if _is_header_like_data_row(row_data, headers):
            continue
        if unit_context is not None:
            _add_value_to_row(row_data, _join_header_path(row_prefix, "unit"), unit_context)
        data.append(row_data)
    return data


def _extract_data_with_dynamic_headers(rows: list[Tag], initial_headers: list[str], *,
                                       allow_all_th_schema_refresh: bool = True,
                                       blank_corner_row_headers: bool = False,
                                       initial_section: str | None = None,
                                       initial_unit: str | None = None) -> list[dict]:
    data = []
    current_headers = initial_headers[:]
    current_section = initial_section
    current_unit = initial_unit
    current_blank_corner_row_headers = blank_corner_row_headers
    buffer_rows = []
    buffer_indices = []
    full_origins = _cell_origin_grid(rows)
    # Group headers are attached to a specific row group and start at their
    # own row, including when a schema refresh splits the output buffer.
    active_groups = {}
    rowgroup_contexts = []
    for tr, origin in zip(rows, full_origins):
        group = tr.parent
        scoped = active_groups.setdefault(id(group), {})
        for j, cell in enumerate(origin):
            if (cell is not None and cell.parent is tr and cell.name == "th"
                    and str(cell.get("scope", "")).lower() == "rowgroup"):
                scoped[j] = cell
        rowgroup_contexts.append(list(scoped.items()))
    split_sections = [_detect_split_section_row(r, initial_headers) for r in rows]
    # Consecutive headings can encode multiple levels: do not guess their depth.
    if any(a and b for a, b in zip(split_sections, split_sections[1:])):
        split_sections = [None] * len(rows)
    # A section/unit boundary must not cut an inherited rowspan or end the table.
    inherited_rows = set()
    for i, tr in enumerate(rows):
        for cell in tr.find_all(["th", "td"], recursive=False):
            rs, _ = process_cell_spans(cell)
            for j in range(i + 1, min(i + rs, len(rows))):
                split_sections[j] = None
                inherited_rows.add(j)
    if split_sections:
        split_sections[-1] = None
    def flush_buffer():
        nonlocal data, buffer_rows, buffer_indices, current_headers, current_section
        if buffer_rows:
            data.extend(_rows_to_dicts_with_headers(rows=buffer_rows, headers=current_headers,
                        section_context=current_section, blank_corner_row_headers=current_blank_corner_row_headers,
                         unit_context=current_unit,
                         origin_rows=[full_origins[i] for i in buffer_indices],
                         rowgroup_contexts=[rowgroup_contexts[i] for i in buffer_indices]))
            buffer_rows = []
            buffer_indices = []
    for row_idx, tr in enumerate(rows):
        unit_text = _detect_unit_row(tr, current_headers)
        if unit_text and row_idx not in inherited_rows and row_idx + 1 < len(rows):
            flush_buffer()
            current_unit = unit_text
            continue
        new_headers = _detect_schema_refresh_row(tr, current_headers, allow_all_th_schema_refresh=allow_all_th_schema_refresh)
        if new_headers:
            inherited = [j for j, c in enumerate(full_origins[row_idx])
                         if c is not None and c.parent is not tr]
            if inherited:
                positions = [j for j, c in enumerate(full_origins[row_idx])
                             if c is not None and c.parent is tr]
                cells = tr.find_all(["th", "td"], recursive=False)
                if (len(positions) == len(new_headers) and
                        all(c.name == "th" and str(c.get("scope", "")).lower() == "col" for c in cells)):
                    updated = current_headers + [f"COL_{j}" for j in range(len(current_headers), len(full_origins[row_idx]))]
                    for j, h in zip(positions, new_headers):
                        updated[j] = h
                    new_headers = _make_unique_headers(updated)
                else:
                    buffer_rows.append(tr)
                    buffer_indices.append(row_idx)
                    continue
            flush_buffer()
            current_headers = new_headers
            current_unit = None
            current_blank_corner_row_headers = (_has_blank_corner_header(tr) and _header_leaf(new_headers[0]) in ("COL", "COL_0"))
            continue
        section_text = _detect_section_row(tr, current_headers)
        if not section_text and split_sections[row_idx]:
            section_text = _detect_split_section_row(tr, current_headers)
        if section_text:
            flush_buffer()
            current_section = section_text
            continue
        buffer_rows.append(tr)
        buffer_indices.append(row_idx)
    flush_buffer()
    return data


def _extract_thead_only_rows(header_rows: list[Tag]) -> list[dict]:
    """First physical row is the header when no body values are present.

    This is an explicit fallback, not a claim that all-TH tables have a
    recoverable header boundary. Preserve rows positionally when a single
    row or a header rowspan makes the first-row mapping ambiguous.
    """
    grid = _cell_origin_grid(header_rows)
    width = max(map(len, grid), default=0)
    if not width:
        return []
    first_cells = header_rows[0].find_all(["th", "td"], recursive=False)
    positional = (len(header_rows) == 1 or
                  not first_cells or
                  any(process_cell_spans(cell)[0] > 1 for cell in first_cells))
    if positional:
        headers = [f"COL_{i}" for i in range(width)]
        start = 0
    else:
        headers = _build_header_paths_from_rows(header_rows[:1])
        headers = _make_unique_headers(headers + [f"COL_{i}" for i in range(len(headers), width)])
        start = 1
    matrix = _build_matrix_with_rowspan_colspan(header_rows, width)
    result = []
    for values in matrix[start:]:
        if all(_value_is_empty(value) for value in values):
            continue
        record = {}
        for key, value in zip(headers, values):
            _add_value_to_row(record, key, value)
        result.append(record)
    return result


def _extract_data_with_headers(tbody: Tag, headers: list[str], table: Tag) -> list[dict]:
    if not tbody:
        tbody = table
    rows = _get_direct_rows(tbody, table)
    theads = _get_direct_table_children(table, "thead")
    first_header_row = theads[0].find("tr", recursive=False) if theads else None
    # A full-width trailing THEAD row may be the first section label rather
    # than another column-header level. If the body has the same structural
    # section marker, keep the shared column schema and replace the section
    # label on transition instead of retaining a stale header suffix.
    header_rows = [r for group in theads for r in group.find_all("tr", recursive=False)]
    if header_rows and not any(
        _clean_text(cell.get_text(" ", strip=True)) or cell.find(True)
        for row in rows for cell in row.find_all(["td", "th"], recursive=False)
    ):
        return _extract_thead_only_rows(header_rows)
    header_rows, recovered = _split_misplaced_header_data(header_rows, rows)
    initial_section = None
    initial_unit = None
    # A trailing shared unit spanning every data column is metadata, not
    # a new leaf in each column path (the blank corner may be inherited).
    if len(header_rows) > 1 and len(headers) >= 3:
        grid = _cell_origin_grid(header_rows)
        last = grid[-1]
        if len(last) == len(headers) and last[0] is not None and last[1] is not None:
            corner, candidate = last[0], last[1]
            if (not _clean_text(corner.get_text(" ", strip=True))
                    and not corner.find(True)
                    and all(cell is candidate for cell in last[1:])
                    and candidate.parent is header_rows[-1]
                    and process_cell_spans(candidate) == (1, len(headers) - 1)):
                unit = _shared_unit_label(candidate)
                base_headers = _build_header_paths_from_rows(header_rows[:-1])
                if unit and len(base_headers) == len(headers):
                    initial_unit = unit
                    headers = base_headers
    if len(header_rows) > 1 and len(headers) > 1:
        tail_cells = header_rows[-1].find_all(["th", "td"], recursive=False)
        if len(tail_cells) == 1 and tail_cells[0].name == "th":
            tail = tail_cells[0]
            rs, cs = process_cell_spans(tail)
            if rs == 1 and cs == len(headers) and any(_detect_section_row(r, headers) for r in rows):
                candidate = _detect_section_row(header_rows[-1], headers)
                base_headers = _build_header_paths_from_rows(header_rows[:-1])
                if candidate and len(base_headers) == len(headers):
                    initial_section = candidate
                    headers = base_headers
    return _extract_data_with_dynamic_headers(recovered + rows, headers,
                blank_corner_row_headers=_has_blank_corner_header(first_header_row),
                initial_section=initial_section, initial_unit=initial_unit)


# (8) thead 없는 테이블 처리

def _infer_header_row_table_from_first_row(tbody: Tag, table: Tag):
    if not tbody:
        return None
    rows = _get_direct_rows(tbody, table)
    if not rows:
        return None
    first_row = rows[0]
    cells = first_row.find_all(["th", "td"], recursive=False)
    if not cells or not all(cell.name == "th" for cell in cells) or len(cells) <= 1:
        return None
    # A leading all-TH row can be only the top level of a header. Follow
    # explicit rowspan evidence into contiguous lower all-TH header rows.
    # Do not consume arbitrary all-TH body rows (e.g. data encoded as TH).
    depth = 1
    for i in range(1, len(rows)):
        next_cells = rows[i].find_all(["th", "td"], recursive=False)
        if not next_cells or any(c.name != "th" or str(c.get("scope", "")).lower() in ("row", "rowgroup")
                                 for c in next_cells):
            break
        inherited = any(r + process_cell_spans(c)[0] > i
                        for r, header_row in enumerate(rows[:depth])
                        for c in header_row.find_all(["th", "td"], recursive=False))
        horizontal = (any(process_cell_spans(c)[1] > 1 for c in
                          rows[depth - 1].find_all(["th", "td"], recursive=False))
                      and all(str(c.get("scope", "")).lower() == "col" for c in next_cells))
        if not inherited and not horizontal:
            break
        depth += 1
    headers = _build_header_paths_from_rows(rows[:depth]) if depth > 1 else _make_unique_headers(_expanded_cell_texts(cells))
    return headers, rows[depth:]


def _infer_mixed_matrix(rows):
    """Recognize title + column schema, or a mixed TH/TD column schema."""
    if len(rows) < 2:
        return None
    cells = rows[0].find_all(["th", "td"], recursive=False)
    start = 0
    title = None
    if len(cells) == 1 and cells[0].name == "th" and process_cell_spans(cells[0])[1] > 1:
        title = _clean_header_text(cells[0].get_text(" ", strip=True))
        start = 1
    if start + 1 >= len(rows):
        return None
    cells = rows[start].find_all(["th", "td"], recursive=False)
    if len(cells) < 2 or not any(c.name == "th" for c in cells):
        return None
    if not start and all(c.name == "th" for c in cells):
        return None
    # Explicit alternating TH/TD pairs in every record are KV, not a matrix.
    if not start and len(cells) % 2 == 0 and all(
            cs and len(cs) % 2 == 0 and all(c.name == ("th" if j % 2 == 0 else "td")
            for j, c in enumerate(cs))
            for cs in (r.find_all(["th", "td"], recursive=False) for r in rows)):
        return None
    width = sum(process_cell_spans(c)[1] for c in cells)
    if width < 3 or any(process_cell_spans(c)[0] != 1 or c.find("table") for c in cells):
        return None
    following = rows[start + 1].find_all(["th", "td"], recursive=False)
    if sum(process_cell_spans(c)[1] for c in following) < width:
        return None
    if not any(c.name == "td" for c in following):
        return None
    # A mixed first row requires at least two heading TH cells and a
    # numeric body row, so ordinary alternating KV remains on its own path.
    if not start and (sum(c.name == "th" for c in cells) < 2 or
            not any(_td_numeric_text(c.get_text(" ", strip=True)) for c in following[1:])):
        # A lower header row under an explicitly merged heading is evidence too.
        if not (any(process_cell_spans(c)[1] > 1 for c in cells) and
                not any(_td_numeric_text(c.get_text(" ", strip=True)) for c in following)):
            return None
    depth = 1
    if (any(process_cell_spans(c)[1] > 1 for c in cells) and start + 2 < len(rows)
            and not any(_td_numeric_text(c.get_text(" ", strip=True)) for c in following)
            and any(_td_numeric_text(c.get_text(" ", strip=True)) for c in rows[start + 2].find_all(["th", "td"], recursive=False))):
        depth = 2
    headers = _build_header_paths_from_rows(rows[start:start + depth])
    return headers, rows[start + depth:], title


def _infer_section_title_row(tbody: Tag, table: Tag):
    if not tbody:
        return None
    rows = _get_direct_rows(tbody, table)
    if not rows:
        return None
    cells = rows[0].find_all(["th", "td"], recursive=False)
    if len(cells) != 1:
        return None
    cell = cells[0]
    if cell.name != "th":
        return None
    _, colspan = process_cell_spans(cell)
    if colspan < 2:
        return None
    title = _clean_header_text(cell.get_text(" ", strip=True))
    return title if title else None


def _extract_data_scenario_2(tbody: Tag, table: Tag) -> list[dict]:
    if not tbody:
        return []
    rows = _get_direct_rows(tbody, table)
    physical = [row.find_all(["th", "td"], recursive=False) for row in rows]
    if physical and all(cells and len(cells) % 2 == 0 and all(
            cell.name == ("th" if i % 2 == 0 else "td")
            and process_cell_spans(cell) == (1, 1)
            for i, cell in enumerate(cells)) for cells in physical):
        result = []
        for cells in physical:
            keys = _make_unique_headers([str(process_cell(c)) for c in cells[::2]])
            record = {}
            for k, c in zip(keys, cells[1::2]):
                _add_value_to_row(record, k, process_cell(c))
            result.append(record)
        return result
    matrix = _build_matrix_with_rowspan_colspan(rows, 2)
    data = []
    for row_cells in matrix:
        key_val = row_cells[0] if row_cells[0] is not None else ""
        val_val = row_cells[1] if len(row_cells) > 1 and row_cells[1] is not None else ""
        key_str = _clean_header_text(str(key_val).strip())
        if not key_str and _value_is_empty(val_val):
            continue
        row_data = {}
        _add_value_to_row(row_data, key_str, val_val)
        data.append(row_data)
    return data


def _td_numeric_text(value: str) -> bool:
    """Recognize displayed numeric values, not arbitrary text or identifiers."""
    value = value.strip().replace("\u2212", "-")
    return bool(re.fullmatch(
        r"(?:[<>≤≥~]\s*)?[+-]?\s*[$€£¥]?\s*(?:\d[\d,]*(?:\.\d+)?|\.\d+)\s*%?",
        value,
    ))


def _td_period_text(value: str) -> bool:
    return bool(re.fullmatch(
        r"(?i)(?:(?:FY|CY)\s*)?(?:18|19|20|21)\d{2}(?:\s*[-–/]\s*\d{2,4})?"
        r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?"
        r"(?:\s*[-–−/]\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?)?"
        r"(?:\s+\d{2,4})?|Q[1-4](?:\s+\d{4})?",
        value.strip(),
    ))


def _td_unit_text(value: str) -> bool:
    value = value.strip().casefold().strip("()")
    return bool(re.fullmatch(
        r"(?:(?:thousand|million|billion|trillion|in)\s+)*"
        r"(?:dollars?|usd|euros?|pounds?|percent(?:age)?|per cent|%|"
        r"(?:metric\s+)?ton(?:ne)?s?|kilograms?|kg|kiloliters?|liters?|"
        r"units?|number|count|people|persons|\$)(?:\s+in\s+(?:thousands|millions|billions))?",
        value,
    ))


def _extract_td_parallel_blocks(rows, origins, texts, physical):
    """Decode repeated side-by-side row-header groups, or decline atomically.

    Evidence: two adjacent header rows with identical leaf patterns in at
    least two groups, a distinct group label in each blank-corner column,
    and aligned textual row labels followed by numeric data. A group label
    may span its columns or occupy only the corner. Never fill arbitrary
    blank cells. All nonempty rows must be accounted for before accepting.
    """
    if any(process_cell_spans(c)[0] > 1 or c.find('table')
           for cells in physical for c in cells):
        return None
    width = len(texts[0])

    def label_at(values):
        nonempty = {v for v in values if v}
        return values[0] if len(nonempty) == 1 and values[0] else None

    def groups_at(i):
        if i + 2 >= len(rows):
            return None
        upper, lower = texts[i:i + 2]
        groups = []
        for c in range(width - 1):
            if not upper[c] or lower[c] or not lower[c + 1]:
                continue
            end = c + 1
            while end < width and lower[end]:
                end += 1
            if end - c < 3 or not all(upper[c + 1:end]):
                return None
            if _td_numeric_text(upper[c]) and not _td_period_text(upper[c]):
                return None
            if any(_td_numeric_text(v) and not _td_period_text(v)
                   for v in lower[c + 1:end]):
                return None
            groups.append((c, end))
        if len(groups) < 2 or len({upper[c] for c, _ in groups}) != len(groups):
            return None
        pattern = lower[groups[0][0] + 1:groups[0][1]]
        if any(lower[c + 1:end] != pattern for c, end in groups):
            return None
        covered = {j for c, end in groups for j in range(c, end)}
        if any((upper[j] or lower[j]) for j in range(width) if j not in covered):
            return None
        return groups

    def is_data(values, groups):
        labels = [values[c] for c, _ in groups]
        if not labels[0] or len(set(labels)) != 1 or _td_numeric_text(labels[0]):
            return False
        covered = {j for c, end in groups for j in range(c, end)}
        if any(values[j] for j in range(width) if j not in covered):
            return False
        tail = [values[j] for c, end in groups for j in range(c + 1, end) if values[j]]
        return bool(tail) and sum(_td_numeric_text(v) for v in tail) >= (len(tail) + 1) // 2

    records, titles, pending = [], [], []
    groups = None
    block_has_data = False
    i = 0
    while i < len(rows):
        values = texts[i]
        if not any(values):
            i += 1
            continue
        candidate = groups_at(i)
        if candidate and is_data(texts[i + 2], candidate):
            if groups is not None and not block_has_data:
                return None
            if pending:
                titles = (titles[:-1] if titles else []) + pending
                pending = []
            groups = candidate
            upper, lower = texts[i:i + 2]
            header_origins = origins[i]
            block_has_data = False
            i += 2
            continue
        label = label_at(values)
        if label and not _td_numeric_text(label):
            pending.append(label)
            i += 1
            continue
        if groups is None or pending or not is_data(values, groups):
            return None
        if any(process_cell_spans(c) != (1, 1) for c in physical[i]):
            return None
        for c, end in groups:
            record = {}
            keys = []
            for j in range(c + 1, end):
                parts = [*titles[-1:], upper[c], values[c]]
                if header_origins[j] is not header_origins[c]:
                    parts.append(upper[j])
                parts.append(lower[j])
                keys.append('.'.join(_clean_header_text(p) for p in parts))
            for j, key in zip(range(c + 1, end), _make_unique_headers(keys)):
                cell = origins[i][j]
                _add_value_to_row(record, key, process_cell(cell) if cell is not None else "")
            for title in titles[:-1]:
                _add_value_to_row(record, 'Table title', title)
            records.append(record)
        block_has_data = True
        i += 1
    if pending or not block_has_data:
        return None
    return records, list(dict.fromkeys(k for r in records for k in r))


def _extract_td_sparse_matrix(rows, texts, physical):
    """Recognize flat categorical matrices with explicit section separators.

    Require unique textual column labels, aligned multi-row observations,
    a stable numeric column, and repeated categorical values in two other
    columns. Decline rather than guess if any row has unexpected structure.
    """
    if any(process_cell_spans(c) != (1, 1) or c.find('table')
           for cells in physical for c in cells):
        return None
    headers = texts[0]
    active = [j for j, h in enumerate(headers) if h]
    if len(active) < 4 or active != list(range(len(active))):
        return None
    if len({headers[j].casefold() for j in active}) != len(active):
        return None
    if any(_td_numeric_text(headers[j]) for j in active):
        return None
    records, observations = [], []
    section = None
    pending = False
    for i, values in enumerate(texts[1:], 1):
        if not any(values):
            continue
        if values[0] and not any(values[1:]) and not _td_numeric_text(values[0]):
            if pending:
                return None
            section, pending = values[0], True
            continue
        if section is None or any(values[j] for j in range(len(active), len(values))):
            return None
        if not all(values[j] for j in active):
            return None
        observations.append(values)
        record = {}
        for j in active:
            _add_value_to_row(record, headers[j], process_cell(physical[i][j]) if j < len(physical[i]) else "")
        _add_value_to_row(record, 'Section', section)
        records.append(record)
        pending = False
    if pending or len(observations) < 2:
        return None
    numeric = [j for j in active[1:] if all(_td_numeric_text(v[j]) for v in observations)]
    categorical = [j for j in active[1:] if all(not _td_numeric_text(v[j]) for v in observations)
                   and len({v[j] for v in observations}) < len(observations)
                   and headers[j] not in {v[j] for v in observations}]
    if not numeric or len(categorical) < 2 or len({v[0] for v in observations}) < 2:
        return None
    return records, [headers[j] for j in active]


def _extract_td_matrix(rows: list[Tag]) -> tuple[list[dict], list[str]] | None:
    """Conservative implicit-schema path for TD-only tables.

    Detect leading labels/periods/units followed by a numeric record, or
    explicitly styled column headings. Do not reinterpret every wide table
    as alternating keys and values. Keep the legacy KV path for ambiguous
    tables with plausible alternating textual keys, and for narrow tables.
    """
    if len(rows) < 2:
        return None
    origins = _cell_origin_grid(rows)
    width = max(map(len, origins), default=0)
    if width < 3:
        return None
    texts = [[_clean_text(c.get_text(" ", strip=True)) if c is not None else ""
              for c in row] for row in origins]
    physical = [r.find_all("td", recursive=False) for r in rows]
    parallel = _extract_td_parallel_blocks(rows, origins, texts, physical)
    if parallel is not None:
        return parallel

    def numeric_record(values):
        tail = [v for v in values[1:] if v]
        return (len(tail) >= 2
                and sum(_td_numeric_text(v) and not _td_period_text(v) for v in tail)
                >= max(2, (len(tail) + 1) // 2))

    def unit_row(values):
        tail = [v for v in values[1:] if v]
        return len(tail) >= 2 and all(_td_unit_text(v) for v in tail)

    def single_label(values):
        nonempty = [v for v in values if v]
        return nonempty[0] if nonempty and len(set(nonempty)) == 1 else None

    def styled_header(cells):
        return (len(cells) >= 2 and all(
            str(c.get("scope", "")).lower() in ("col", "colgroup")
            or c.find(["b", "strong"]) is not None for c in cells if c.get_text(strip=True)
        ) and any(c.get_text(strip=True) for c in cells))

    # Stable alternating textual keys across multiple rows are strong KV
    # evidence. A header candidate must not override this explicit pattern.
    def plausible_kv(values):
        keys = values[::2]
        return all(k and not _td_numeric_text(k) and not _td_period_text(k) for k in keys)

    stable_kv = (width % 2 == 0 and len(texts) >= 2
                 and plausible_kv(texts[0]) and plausible_kv(texts[1])
                 and [v.casefold() for v in texts[0][::2]]
                 == [v.casefold() for v in texts[1][::2]])
    if stable_kv:
        return None

    # Leading title rows can be merged, or padded with empty TDs.
    # Only treat them as metadata after detecting a real schema.
    start = 0
    while start < min(3, len(rows) - 1) and single_label(texts[start]):
        if any(process_cell_spans(c)[0] > 1 or c.find("table") for c in physical[start]):
            break
        start += 1

    end = None
    # Extend past the initial search window only across blank/section rows.
    # An unrestricted scan can mistake textual data for additional headers.
    for i in range(start + 1, len(rows)):
        if i >= start + 6:
            previous = texts[i - 1]
            label = single_label(previous)
            if any(previous) and not (label and previous[0] == label
                    and not _td_numeric_text(label) and not _td_period_text(label)):
                break
        prefix = texts[start:i]
        if numeric_record(texts[i]) and not any(numeric_record(v) for v in prefix):
            # At least one actual column-heading row, not just a title.
            if any(len(set(v for v in line if v)) >= 2 and not unit_row(line)
                   for line in prefix):
                end = i
            break
    if end is None and start + 1 < len(rows) and styled_header(physical[start]):
        end = start + 1

    if end is not None:
        # Never split an inherited header rowspan across the inferred boundary.
        if any(r + process_cell_spans(c)[0] > end
               for r in range(end) for c in physical[r]):
            end = None
        elif any(c.find("table") for r in range(start, end) for c in physical[r]):
            end = None

    if end is None:
        sparse = _extract_td_sparse_matrix(rows, texts, physical)
        if sparse is not None:
            return sparse
        # A headerless matrix with numeric values in key slots is not a KV
        # table. Preserve positions without inventing a semantic schema.
        if not any(numeric_record(v) and not plausible_kv(v) for v in texts):
            return None
        start = end = 0

    metadata = {}
    for i in range(start):
        label = single_label(texts[i])
        _add_value_to_row(metadata, "Table unit" if _td_unit_text(label) else "Table title", label)

    # Keep the base schema separate from a trailing per-column unit row.
    # Subsequent explicit unit rows can then change units without retaining
    # stale monetary/volume labels.
    schema_end = end
    initial_section = None
    if schema_end > start + 1:
        candidate = single_label(texts[schema_end - 1])
        if (candidate and texts[schema_end - 1][0] == candidate
                and not _td_numeric_text(candidate) and not _td_period_text(candidate)
                and not _td_unit_text(candidate)):
            initial_section = candidate
            schema_end -= 1
    active_units = None
    if schema_end > start + 1 and unit_row(texts[schema_end - 1]):
        active_units = texts[schema_end - 1]
        schema_end -= 1
    base = _build_header_paths_from_rows(rows[start:schema_end]) if schema_end > start else []
    base = (base + [f"COL_{i}" for i in range(len(base), width)])[:width]

    def schema(units):
        return _make_unique_headers([
            _join_header_path(h, units[i]) if units is not None and i > 0 and units[i] else h
            for i, h in enumerate(base)
        ])

    headers = schema(active_units)
    initial_headers = headers[:]
    matrix = _build_matrix_with_rowspan_colspan(rows, width)
    result = []
    section = initial_section
    for i in range(end, len(rows)):
        values = matrix[i]
        if all(_value_is_empty(v) for v in values):
            continue
        label = single_label(texts[i])
        inherited = any(c is not None and c.parent is not rows[i] for c in origins[i])
        spanning = any(process_cell_spans(c)[0] > 1 for c in physical[i])
        if end > start and not inherited and not spanning and i + 1 < len(rows):
            if (styled_header(physical[start]) and styled_header(physical[i])
                    and len(physical[i]) == len(physical[start])
                    and numeric_record(texts[i + 1]) and not numeric_record(texts[i])):
                base = _build_header_paths_from_rows([rows[i]])
                base = (base + [f"COL_{j}" for j in range(len(base), width)])[:width]
                headers = schema(None)
                continue
            if unit_row(texts[i]):
                headers = schema(texts[i])
                if texts[i][0] and not _td_unit_text(texts[i][0]):
                    section = texts[i][0]
                continue
            if (label and texts[i][0] == label and not _td_numeric_text(label)
                    and not _td_period_text(label)
                    and not any(c.find("table") for c in physical[i])
                    and numeric_record(texts[i + 1])):
                section = label
                continue
        record = {}
        for h, v in zip(headers, values):
            _add_value_to_row(record, h, v)
        for h, v in metadata.items():
            _add_value_to_row(record, h, v)
        if section:
            _add_value_to_row(record, "Section", section)
        result.append(record)
    return result, initial_headers


def _extract_td_report_preamble(rows):
    """Recognize a dense column schema after a title and sparse report metadata."""
    if len(rows) < 5:
        return None
    grid = _cell_origin_grid(rows)
    width = len(grid[0])
    if width < 4:
        return None
    text = [[_clean_text(c.get_text(" ", strip=True)) if c is not None else "" for c in r] for r in grid]
    first = {v for v in text[0] if v}
    if len(first) != 1:
        return None
    for i in range(2, min(10, len(rows) - 2)):
        cells = rows[i].find_all("td", recursive=False)
        if len(cells) != width or any(process_cell_spans(c) != (1, 1) or c.find("table") for c in cells):
            continue
        labels = text[i]
        if len(set(labels)) != width or any(not v or _td_numeric_text(v) for v in labels):
            continue
        if not any(0 < sum(bool(v) for v in r) <= width // 2 for r in text[1:i]):
            continue
        a, b = text[i+1:i+3]
        if not all(a) or not all(b) or sum(_td_numeric_text(x) and _td_numeric_text(y) for x, y in zip(a, b)) < 2:
            continue
        headers = _build_header_paths_from_rows([rows[i]])
        preamble = _rows_to_dicts_with_headers(rows[:i], [f"COL_{j}" for j in range(width)])
        return preamble + _rows_to_dicts_with_headers(rows[i+1:], headers), headers
    return None


def _extract_td_spanned_fallback(rows):
    """Use explicit span evidence for a two-level, TD-only column schema."""
    if len(rows) < 4:
        return None
    physical = [r.find_all("td", recursive=False) for r in rows[:2]]
    if not all(physical) or not any(process_cell_spans(c)[0] == 2 for c in physical[0]):
        return None
    if not any(process_cell_spans(c)[1] > 1 for c in physical[0] + physical[1]):
        return None
    if any(c.find("table") or i + process_cell_spans(c)[0] > 2 for i, cells in enumerate(physical) for c in cells):
        return None
    grid = _cell_origin_grid(rows)
    width = len(grid[0])
    if width < 3:
        return None
    def values(r):
        return [_clean_text(c.get_text(" ", strip=True)) if c is not None else "" for c in r]
    a, b = map(values, grid[2:4])
    if sum(bool(v) for v in a) < 3 or sum(bool(v) for v in b) < 3:
        return None
    if not any(_td_numeric_text(x) and _td_numeric_text(y) for x, y in zip(a, b)):
        return None
    if len({v for r in grid[:2] for v in values(r) if v}) < 3:
        return None
    headers = _build_header_paths_from_rows(rows[:2])
    return _rows_to_dicts_with_headers(rows[2:], headers), headers


def _extract_td_offset_pairs(rows):
    """Preserve a two-column numeric block offset by blank spreadsheet cells."""
    if len(rows) < 4:
        return None
    if any(process_cell_spans(c) != (1, 1) or c.find("table") for r in rows for c in r.find_all("td", recursive=False)):
        return None
    grid = _cell_origin_grid(rows)
    texts = [[_clean_text(c.get_text(" ", strip=True)) if c is not None else "" for c in r] for r in grid]
    for i in range(len(rows) - 3):
        active = [j for j, v in enumerate(texts[i]) if v]
        if len(active) != 2 or active[0] == 0 or active[1] != active[0] + 1:
            continue
        j, k = active
        if _td_numeric_text(texts[i][j]) or not _td_numeric_text(texts[i][k]):
            continue
        end = i + 1
        while end < len(rows):
            v = texts[end]
            if [l for l, x in enumerate(v) if x] != active or _td_numeric_text(v[j]) or not _td_numeric_text(v[k]):
                break
            end += 1
        if end - i < 4:
            continue
        # No other dense numeric records outside this block; retain notes.
        if any(sum(bool(v) for v in r) > 1 for r in texts[:i] + texts[end:]):
            continue
        headers = _make_unique_headers([texts[i][j], texts[i][k]])
        out = []
        for n, row in enumerate(grid):
            if n == i:
                continue
            if i < n < end:
                out.append({h: process_cell(row[c]) for h, c in zip(headers, active)})
            else:
                note = next((process_cell(c) for c in row if c is not None and _clean_text(c.get_text(" ", strip=True))), None)
                if note is not None:
                    out.append({"Table note": note})
        return out, headers
    return None


def _extract_td_typed_fallback(rows):
    """Recover a single implicit column schema using repeated typed columns."""
    if len(rows) < 3:
        return None
    grid = _cell_origin_grid(rows)
    texts = [[_clean_text(c.get_text(" ", strip=True)) if c is not None else "" for c in row] for row in grid]
    def typed(v):
        return (_td_numeric_text(v) or bool(re.fullmatch(r"\d{1,4}[-/]\w{1,9}[-/]\d{1,4}", v)))
    for i in range(min(10, len(rows) - 2)):
        row = texts[i]
        cols = [j for j, v in enumerate(row) if v]
        cells = rows[i].find_all("td", recursive=False)
        if len(cols) < 3 or len(set(row[j] for j in cols)) != len(cols):
            continue
        if any(process_cell_spans(c) != (1, 1) or c.find("table") for c in cells):
            continue
        if any(typed(row[j]) for j in cols):
            continue
        a, b = texts[i + 1:i + 3]
        if not any(typed(a[j]) and typed(b[j]) for j in cols):
            continue
        if any(not row[j] and (a[j] or b[j]) for j in range(len(row))):
            continue
        # Avoid alternating stable-key records and sparse metadata pairs.
        if all(a[j] == b[j] == row[j] for j in cols[::2]):
            continue
        if sum(bool(a[j] and b[j]) for j in cols) < max(3, len(cols) - 1):
            continue
        headers = _build_header_paths_from_rows([rows[i]])
        result = []
        if i:
            # Retain preamble values positionally rather than invent metadata keys.
            result.extend(_rows_to_dicts_with_headers(rows[:i], [f"COL_{j}" for j in range(len(row))]))
        result.extend(_rows_to_dicts_with_headers(rows[i+1:], headers))
        return result, headers
    return None


def _extract_data_scenario_3(tbody: Tag, table: Tag) -> list[dict]:
    if not tbody:
        return []
    rows = _get_direct_rows(tbody, table)
    max_cols = 0
    for tr in rows:
        col_sum = 0
        for td in tr.find_all("td", recursive=False):
            _, colspan = process_cell_spans(td)
            col_sum += colspan
        max_cols = max(max_cols, col_sum)
    max_cols = max(2, max_cols)
    matrix = _build_matrix_with_rowspan_colspan(rows, max_cols)
    data = []
    for row_cells in matrix:
        clean_cells = [(cell if cell else "") for cell in row_cells]
        row_dict = {}
        for idx in range(0, len(clean_cells), 2):
            key_str = _clean_header_text(str(clean_cells[idx]).strip())
            val = clean_cells[idx + 1] if idx + 1 < len(clean_cells) else ""
            if not key_str and _value_is_empty(val):
                continue
            _add_value_to_row(row_dict, key_str, val)
        if row_dict:
            data.append(row_dict)
    return data


def _extract_sectioned_kv_table(tbody: Tag, section_title: str, table: Tag) -> list[dict]:
    rows = _get_direct_rows(tbody, table)
    data_rows = rows[1:]
    if not data_rows:
        return []
    tmp_html = "<table><tbody>" + "".join(str(row) for row in data_rows) + "</tbody></table>"
    tmp_soup = BeautifulSoup(tmp_html, "html.parser")
    tmp_table = tmp_soup.find("table")
    tmp_tbody = tmp_soup.find("tbody")
    raw_data = _extract_data_scenario_3(tmp_tbody, tmp_table)
    sectioned = []
    for row in raw_data:
        new_row = {}
        for key, value in row.items():
            clean_key = _clean_header_text(key)
            if clean_key:
                new_row[f"{section_title}.{clean_key}"] = value
            else:
                new_row[section_title] = value
        if new_row:
            sectioned.append(new_row)
    return sectioned


# (9) 최종 진입점

def _parse_table_document(html: str):
    soup = BeautifulSoup(html, "html.parser")
    # Optional end tags are legal HTML, but html.parser nests those cells.
    for tag in soup.find_all(["td", "th", "tr"]):
        parent = tag.find_parent(["td", "th", "tr", "table"])
        if parent is not None and (parent.name in ("td", "th") or
                (tag.name == "tr" and parent.name == "tr")):
            return BeautifulSoup(html, "lxml")
    return soup


def process_html_table_be(html: str) -> list:
    soup = _parse_table_document(html)
    _remove_comments(soup)
    table = soup.find("table")
    if not table:
        return []
    footer_note = _extract_tfoot_note(table)
    tbody = table
    top_level_theads = _get_direct_table_children(table, "thead")
    thead = top_level_theads[0] if top_level_theads else None
    if top_level_theads:
        headers = get_header_structure(thead, table)
        data = _extract_data_with_headers(tbody, headers, table)
        return _append_tfoot_note(data, headers, footer_note)
    rows = _get_direct_rows(tbody, table)
    has_th = any(row.find("th", recursive=False) for row in rows)
    if has_th:
        mixed = _infer_mixed_matrix(rows)
        if mixed is not None:
            headers, data_rows, title = mixed
            data = _extract_data_with_dynamic_headers(data_rows, headers, initial_section=title)
            return _append_tfoot_note(data, headers, footer_note)
        inferred = _infer_header_row_table_from_first_row(tbody, table)
        if inferred:
            headers, data_rows = inferred
            all_th_table = all(all(cell.name == "th" for cell in row.find_all(["th", "td"], recursive=False)) for row in rows)
            data = _extract_data_with_dynamic_headers(data_rows, headers, allow_all_th_schema_refresh=not all_th_table,
                        blank_corner_row_headers=_has_blank_corner_header(rows[0]))
            return _append_tfoot_note(data, headers, footer_note)
        section_title = _infer_section_title_row(tbody, table)
        if section_title:
            data = _extract_sectioned_kv_table(tbody, section_title, table)
            return _append_tfoot_note(data, [], footer_note)
        data = _extract_data_scenario_2(tbody, table)
        return _append_tfoot_note(data, [], footer_note)
    report = _extract_td_report_preamble(rows)
    if report is not None:
        data, headers = report
        return _append_tfoot_note(data, headers, footer_note)
    td_matrix = _extract_td_matrix(rows)
    if td_matrix is not None:
        data, headers = td_matrix
        return _append_tfoot_note(data, headers, footer_note)
    fallback = (_extract_td_spanned_fallback(rows) or _extract_td_typed_fallback(rows)
                or _extract_td_offset_pairs(rows))
    if fallback is not None:
        data, headers = fallback
        return _append_tfoot_note(data, headers, footer_note)
    data = _extract_data_scenario_3(tbody, table)
    return _append_tfoot_note(data, [], footer_note)


# (10) JSON/list/dict를 full-path multiline text로 변환

def _write_scalar_value(key: str, value, out_lines: list[str], depth: int) -> None:
    indent = "    " * depth
    child_indent = "    " * (depth + 1)
    value_text = _clean_multiline_text(value if value is not None else "")
    if "\n" not in value_text:
        out_lines.append(f"{indent}{key}: {value_text}")
        return
    out_lines.append(f"{indent}{key}:")
    for line in value_text.splitlines():
        line = line.rstrip()
        if line.strip():
            out_lines.append(f"{child_indent}{line}")


def _render_nested_value_full_path(value, out_lines: list[str], depth: int, context_key: str) -> None:
    indent = "    " * depth
    child_indent = "    " * (depth + 1)
    if value is None:
        return
    if isinstance(value, str):
        for line in _clean_multiline_lines(value):
            out_lines.append(f"{indent}{line}")
        return
    if isinstance(value, list):
        for item in value:
            _render_nested_value_full_path(item, out_lines, depth, context_key)
        return
    if isinstance(value, dict):
        for key, child in value.items():
            full_key = f"{context_key}.{key}" if context_key else str(key)
            if isinstance(child, (dict, list)):
                out_lines.append(f"{indent}{full_key}:")
                _render_nested_value_full_path(child, out_lines, depth + 1, full_key)
                continue
            child_text = _clean_multiline_text(child if child is not None else "")
            if "\n" not in child_text:
                out_lines.append(f"{indent}{full_key}: {child_text}")
            else:
                out_lines.append(f"{indent}{full_key}:")
                for line in child_text.splitlines():
                    if line.strip():
                        out_lines.append(f"{child_indent}{line.strip()}")
        return
    text = _clean_text(str(value))
    if text:
        out_lines.append(f"{indent}{text}")


def json_to_multiline_text(json_str: str) -> str:
    def print_object(obj, out_lines, depth=0):
        for key, value in obj.items():
            indent = "    " * depth
            if isinstance(value, (dict, list)):
                out_lines.append(f"{indent}{key}:")
                _render_nested_value_full_path(value, out_lines, depth + 1, str(key))
            else:
                _write_scalar_value(str(key), value, out_lines, depth)
    def print_array(arr, out_lines, depth=0):
        for idx, item in enumerate(arr):
            if depth == 0 and idx > 0:
                out_lines.append("")
            if isinstance(item, dict):
                print_object(item, out_lines, depth)
            elif isinstance(item, list):
                _render_nested_value_full_path(item, out_lines, depth, "")
            else:
                indent = "    " * depth
                text = _clean_multiline_text(item if item is not None else "")
                if text:
                    for line in text.splitlines():
                        out_lines.append(f"{indent}{line}")
    def process_document(data, out_lines):
        if isinstance(data, dict):
            print_object(data, out_lines, depth=0)
        elif isinstance(data, list):
            print_array(data, out_lines, depth=0)
        else:
            out_lines.append(str(data))
    lines = []
    i = 0
    length = len(json_str)
    decoder = json.JSONDecoder()
    doc_count = 0
    while i < length:
        while i < length and json_str[i].isspace():
            i += 1
        if i >= length:
            break
        try:
            data, idx = decoder.raw_decode(json_str, i)
            i = idx
            sub_lines = []
            process_document(data, sub_lines)
            if sub_lines:
                if doc_count > 0:
                    lines.append("")
                lines.extend(sub_lines)
                doc_count += 1
        except json.JSONDecodeError:
            i += 1
    return "\n".join(lines).rstrip()


# (11) HTML -> markdown heading text

def html_table_to_markdown_text(html: str, heading_level: int = 2) -> str:
    soup = BeautifulSoup(html, "html.parser")
    _remove_comments(soup)
    table = soup.find("table")
    if not table:
        return ""
    caption = _extract_caption_text(table)
    data = process_html_table_be(str(table))
    body = json_to_multiline_text(json.dumps(data, ensure_ascii=False))
    if not caption:
        return body
    level = max(1, min(int(heading_level), 6))
    heading = "#" * level
    if body:
        return f"{heading} {caption}\n\n{body}"
    return f"{heading} {caption}"


def html_tables_to_markdown_text(html: str, heading_level: int = 2) -> str:
    soup = BeautifulSoup(html, "html.parser")
    _remove_comments(soup)
    tables = [table for table in soup.find_all("table") if table.find_parent("table") is None]
    sections = []
    for table in tables:
        text = html_table_to_markdown_text(str(table), heading_level=heading_level)
        if text:
            sections.append(text)
    return "\n\n".join(sections).rstrip()


# (12) Prefix-compressed Key-Value format (no schema/value arrays)

def _compact_atom(value) -> str:
    # Normal strings remain readable; special scalars are escaped explicitly.
    if not isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")) if value is None else "@scalar " + json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if (not value or value != value.strip() or '\n' in value or '\r' in value
            or '\t' in value or value.startswith(('"', '@')) or value == 'null'):
        return json.dumps(value, ensure_ascii=False)
    return value


def _compact_key(key: str) -> str:
    if (not key or key != key.strip() or ':' in key or '\n' in key or '\r' in key
            or '\t' in key or key.startswith(('"', '#', '-', '@'))):
        return json.dumps(key, ensure_ascii=False)
    return key


def _compact_parts(key: str) -> tuple[str, ...]:
    parts = tuple(key.split('.'))
    return parts if all(parts) and _compact_key(key) == key else (key,)


def _compact_render_value(label: str, value, lines: list[str], depth: int) -> None:
    indent = '    ' * depth
    if isinstance(value, dict):
        lines.append(indent + label + ' @dict')
        _compact_render_mapping(value, lines, depth + 1)
    elif isinstance(value, list):
        lines.append(indent + label + ' @list')
        for item in value:
            _compact_render_value('-', item, lines, depth + 1)
    else:
        lines.append(indent + label + ' ' + _compact_atom(value))


def _compact_render_entries(entries, lines: list[str], depth: int) -> None:
    """Factor contiguous shared prefixes without reordering or merging records."""
    i = 0
    while i < len(entries):
        path, value = entries[i]
        j = i + 1
        if len(path) > 1:
            while j < len(entries):
                other = entries[j][0]
                if len(other) < 2 or other[0] != path[0]:
                    break
                j += 1
        if j - i >= 2:
            paths = [p for p, _ in entries[i:j]]
            # Each entry retains at least one suffix segment, even if one path
            # is a prefix of another. Never conflate a scalar with a group.
            max_prefix = min(len(p) - 1 for p in paths)
            n = 1
            while n < max_prefix and all(p[n] == path[n] for p in paths):
                n += 1
            lines.append('    ' * depth + _compact_key('.'.join(path[:n])) + ':')
            _compact_render_entries([(p[n:], v) for p, v in entries[i:j]], lines, depth + 1)
        else:
            _compact_render_value(_compact_key('.'.join(path)) + ':', value, lines, depth)
        i = j


def _compact_render_mapping(row: dict, lines: list[str], depth: int) -> None:
    if not all(isinstance(key, str) for key in row):
        raise ValueError('Compact keys must be strings')
    _compact_render_entries([(_compact_parts(k), v) for k, v in row.items()], lines, depth)


def rows_to_compact_text(rows: list[dict]) -> str:
    """Prefix-compressed Key-Value records, preserving row boundaries and order.

    Shared dotted prefixes appear once, as a heading; leaf values still have
    explicit keys. Blank lines delimit records. Nested values remain explicit
    nested Key-Value structures (type markers disambiguate actual containers
    from synthetic path groups). No schema or positional value arrays.
    Lossless relative to parsed records, not necessarily the original HTML.
    """
    blocks = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Expected a list of dictionaries')
        lines = []
        _compact_render_mapping(row, lines, 0)
        blocks.append('\n'.join(lines) if lines else '@empty-row')
    return '\n\n'.join(blocks)


def _decode_legacy_compact(lines: list[str]) -> list[dict]:
    """Read old schema/array output for migration; never emit it."""
    schema = None
    rows = []
    for line in lines:
        if line.startswith('schema: '):
            schema = json.loads(line[len('schema: '):])
            if not isinstance(schema, list) or not all(isinstance(k, str) for k in schema) or len(set(schema)) != len(schema):
                raise ValueError('Invalid legacy schema')
        else:
            values = json.loads(line)
            if schema is None or not isinstance(values, list) or len(values) != len(schema):
                raise ValueError('Invalid legacy record')
            rows.append(dict(zip(schema, values)))
    return rows


def compact_text_to_rows(text: str) -> list[dict]:
    """Decode prefix-compressed Key-Value text back to the original records."""
    raw = text.replace('\r\n', '\n').split('\n')
    if raw and re.match(r'^#{1,6} ', raw[0]):
        raw = raw[1:]
    nonblank = [line for line in raw if line.strip()]
    if (len(nonblank) > 1 and nonblank[0].startswith('schema: [')
            and nonblank[1].startswith('[')):
        try:
            return _decode_legacy_compact(nonblank)
        except ValueError:
            # A current-format field can begin with '['. Only a fully
            # valid legacy document selects the old decoder.
            pass
    rows = []
    for block in re.split(r'\n[ \t]*\n', '\n'.join(raw).strip('\n')):
        if not block.strip():
            continue
        if block == '@empty-row':
            rows.append({})
            continue
        entries = []
        for line in block.split('\n'):
            n = len(line) - len(line.lstrip(' '))
            if n % 4:
                raise ValueError('Invalid compact indentation')
            entries.append((n // 4, line[n:]))
        pos = 0

        def parse_value(rest, depth):
            if rest == ' @dict':
                return parse_mapping(depth + 1)
            if rest == ' @list':
                result = []
                nonlocal pos
                while pos < len(entries) and entries[pos][0] == depth + 1:
                    item = entries[pos][1]
                    if not item.startswith('- '):
                        raise ValueError('Invalid compact list item')
                    pos += 1
                    result.append(parse_value(item[1:], depth + 1))
                return result
            if not rest.startswith(' '):
                raise ValueError('Invalid compact scalar')
            value = rest[1:]
            if value.startswith('@scalar '):
                return json.loads(value[8:])
            if value.startswith('"') or value == 'null':
                return json.loads(value)
            return value

        def parse_mapping(depth, prefix=''):
            nonlocal pos
            result = {}
            while pos < len(entries) and entries[pos][0] == depth:
                line = entries[pos][1]
                pos += 1
                if line.startswith('"'):
                    key, end = json.JSONDecoder().raw_decode(line)
                    if line[end:end+1] != ':':
                        raise ValueError('Missing compact key separator')
                    rest = line[end+1:]
                else:
                    key, sep, rest = line.partition(':')
                    if not sep:
                        raise ValueError('Missing compact key separator')
                path = prefix + key
                if not rest:
                    group = parse_mapping(depth + 1, path + '.')
                    if not group or result.keys() & group.keys():
                        raise ValueError('Invalid compact group')
                    result.update(group)
                else:
                    if path in result:
                        raise ValueError('Duplicate compact key')
                    result[path] = parse_value(rest, depth)
            return result

        rows.append(parse_mapping(0))
        if pos != len(entries):
            raise ValueError('Unexpected compact indentation')
    return rows


def html_table_to_compact_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    _remove_comments(soup)
    table = soup.find("table")
    if not table:
        return ""
    caption = _extract_caption_text(table)
    rows = process_html_table_be(str(table))
    body = rows_to_compact_text(rows)
    return "\n\n".join(x for x in (f"## {caption}" if caption else "", body) if x)


def html_table_to_multiline_text(html: str, *, mode: str = "fullpath") -> str:
    """Backward-compatible entry point; compact format is opt-in."""
    if mode == "fullpath":
        return html_table_to_markdown_text(html, heading_level=2)
    if mode == "compact":
        return html_table_to_compact_text(html)
    raise ValueError("mode must be 'fullpath' or 'compact'")


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", nargs="?", default="a.html")
    parser.add_argument("--mode", choices=("fullpath", "compact"), default="fullpath")
    args = parser.parse_args()
    print(html_table_to_multiline_text(Path(args.html).read_text(encoding="utf-8"), mode=args.mode))
