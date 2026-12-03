"""Intermediate record construction and footnote handling."""

import re
from bs4 import Tag

from .utils import (
    _clean_text,
    _clean_multiline_text,
    _clean_header_text,
)
from .dom import (
    _get_direct_table_children,
    clean_html_except_li_br,
)
from .grid import (
    _cell_origin_grid,
    _values_from_grid,
)
from .headers import (
    _make_unique_headers,
    _common_prefix_parts,
    _join_header_path,
    _section_key_for_headers,
    _is_header_like_data_row,
)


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
