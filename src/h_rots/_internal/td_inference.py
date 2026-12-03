"""Structural inference for TD-only tables."""

import re
from bs4 import Tag

from .utils import (
    _clean_text,
    _clean_header_text,
    _td_numeric_text,
    _td_period_text,
    _td_unit_text,
)
from .dom import process_cell
from .grid import (
    process_cell_spans,
    _cell_origin_grid,
    _build_matrix_with_rowspan_colspan,
)
from .headers import (
    _make_unique_headers,
    _join_header_path,
    _build_header_paths_from_rows,
)
from .records import (
    _add_value_to_row,
    _value_is_empty,
    _rows_to_dicts_with_headers,
)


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
