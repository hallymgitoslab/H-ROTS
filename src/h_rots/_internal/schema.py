"""Structural inference for mixed and explicit header layouts."""

from bs4 import BeautifulSoup
from bs4 import Tag

from .utils import (
    _clean_header_text,
    _td_numeric_text,
)
from .dom import (
    _get_direct_rows,
    process_cell,
)
from .grid import (
    process_cell_spans,
    _build_matrix_with_rowspan_colspan,
    _expanded_cell_texts,
)
from .headers import (
    _make_unique_headers,
    _build_header_paths_from_rows,
)
from .records import (
    _add_value_to_row,
    _value_is_empty,
)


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
