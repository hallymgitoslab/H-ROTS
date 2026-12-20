"""Stateful semantic context and dynamic header updates."""

from bs4 import Tag

from .utils import (
    _clean_text,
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
    _build_matrix_with_rowspan_colspan,
    _expanded_cell_texts,
)
from .headers import (
    _make_unique_headers,
    _header_leaf,
    _compose_headers_with_prefix,
    _build_header_paths_from_rows,
    _split_misplaced_header_data,
    _has_blank_corner_header,
)
from .records import (
    _add_value_to_row,
    _value_is_empty,
    _rows_to_dicts_with_headers,
)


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


def _infer_inherited_schema_refresh(rows, origins, row_idx, positions, inherited):
    """Infer an unscoped local schema only between aligned TD data rows."""
    if row_idx == 0 or row_idx + 1 >= len(rows) or len(positions) < 2:
        return False
    tr = rows[row_idx]
    cells = tr.find_all(["th", "td"], recursive=False)
    if not all(c.name == "th" and str(c.get("scope", "")).lower() in ("", "col")
               and process_cell_spans(c) == (1, 1)
               and not c.find("table")
               and _clean_text(c.get_text(" ", strip=True))
               and (not _td_numeric_text(_clean_text(c.get_text(" ", strip=True)))
                    or _td_period_text(_clean_text(c.get_text(" ", strip=True))))
               for c in cells):
        return False
    origin = origins[row_idx]
    if not all(origin[j].name == "th"
               and str(origin[j].get("scope", "")).lower() in ("", "row", "rowgroup")
               for j in inherited):
        return False
    # Require the same inherited cell identities and fresh TDs in the same
    # visual slots on both sides. Do not consume ambiguous TH body records.
    for i in (row_idx - 1, row_idx + 1):
        neighbor = rows[i]
        other = origins[i]
        if neighbor.parent is not tr.parent or len(other) != len(origin):
            return False
        if any(other[j] is not origin[j] for j in inherited):
            return False
        if any(other[j] is None or other[j].name != "td"
               or other[j].parent is not neighbor for j in positions):
            return False
    return True


def _infer_multirow_schema_refresh(rows, origins, start):
    """Recognize a grouped, all-TH heading bounded by actual data rows."""
    if start == 0 or not any(c.name == "td" for c in rows[start - 1].find_all(
            ["th", "td"], recursive=False)):
        return None
    first = rows[start]
    first_cells = first.find_all(["th", "td"], recursive=False)
    if len(first_cells) < 2 or not any(
            process_cell_spans(c)[1] > 1 for c in first_cells):
        return None
    # An inherited label or data cell must not be reinterpreted as a schema.
    if any(c is not None and c.parent is not first for c in origins[start]):
        return None
    stop = start
    while stop < len(rows) and rows[stop].parent is first.parent:
        cells = rows[stop].find_all(["th", "td"], recursive=False)
        if not cells or not all(
                c.name == "th"
                and str(c.get("scope", "")).lower() in ("", "col", "colgroup")
                and not c.find("table")
                and (not _td_numeric_text(_clean_text(c.get_text(" ", strip=True)))
                     or _td_period_text(_clean_text(c.get_text(" ", strip=True))))
                for c in cells):
            break
        stop += 1
    if stop - start < 2 or stop >= len(rows):
        return None
    following = rows[stop]
    if following.parent is not first.parent or not any(
            c.name == "td" for c in following.find_all(["th", "td"], recursive=False)):
        return None
    # Require complete aligned column coverage and no span crossing into
    # the following body record.
    grid = _cell_origin_grid(rows[start:stop])
    width = len(grid[0])
    if (width < 2 or any(any(c is None for c in row) for row in grid)
            or any(c is None for c in origins[stop][:width])
            or any(c is not None for c in origins[stop][width:])
            or any(c is not None and c.parent is not following for c in origins[stop])):
        return None
    # A true grouped heading has at least one parent spanning distinct
    # child cells. A repeated fully-spanned label is not evidence of depth.
    if not any(
            len({id(grid[-1][j]) for j, c in enumerate(grid[0]) if c is parent}) > 1
            for parent in first_cells if process_cell_spans(parent)[1] > 1):
        return None
    headers = _build_header_paths_from_rows(rows[start:stop])
    return (stop, headers) if len(headers) == width else None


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
    skip_until = 0
    for row_idx, tr in enumerate(rows):
        if row_idx < skip_until:
            continue
        if allow_all_th_schema_refresh:
            multirow = _infer_multirow_schema_refresh(rows, full_origins, row_idx)
            if multirow is not None:
                flush_buffer()
                skip_until, current_headers = multirow
                current_unit = None
                current_blank_corner_row_headers = (
                    _has_blank_corner_header(tr)
                    and _header_leaf(current_headers[0]) in ("COL", "COL_0"))
                continue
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
                explicit_columns = all(c.name == "th" and str(c.get("scope", "")).lower() == "col"
                                       for c in cells)
                inferred_columns = (allow_all_th_schema_refresh and
                                    _infer_inherited_schema_refresh(
                                        rows, full_origins, row_idx, positions, inherited))
                if (len(positions) == len(new_headers) and
                        (explicit_columns or inferred_columns)):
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
            if not inherited:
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


def _extract_data_with_headers(tbody: Tag, headers: list[str], table: Tag, *,
                               header_rows: list[Tag] | None = None,
                               rows: list[Tag] | None = None) -> list[dict]:
    if not tbody:
        tbody = table
    if rows is None:
        rows = _get_direct_rows(tbody, table)
    if header_rows is None:
        theads = _get_direct_table_children(table, "thead")
        header_rows = [r for group in theads for r in group.find_all("tr", recursive=False)]
    first_header_row = header_rows[0] if header_rows else None
    # A full-width trailing THEAD row may be the first section label rather
    # than another column-header level. If the body has the same structural
    # section marker, keep the shared column schema and replace the section
    # label on transition instead of retaining a stale header suffix.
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
