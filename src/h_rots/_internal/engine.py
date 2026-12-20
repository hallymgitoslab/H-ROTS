"""Priority-ordered structural parsing engine."""

from .dom import (
    _remove_comments,
    _get_direct_table_children,
    _get_direct_rows,
    _parse_table_document,
    _split_explicit_header_sections,
)
from .headers import (
    get_header_structure,
    _has_blank_corner_header,
    _build_header_paths_from_rows,
    _split_misplaced_header_data,
)
from .records import (
    _extract_tfoot_note,
    _append_tfoot_note,
)
from .context import (
    _extract_data_with_dynamic_headers,
    _extract_data_with_headers,
)
from .schema import (
    _infer_header_row_table_from_first_row,
    _infer_mixed_matrix,
    _infer_section_title_row,
    _extract_data_scenario_2,
    _extract_data_scenario_3,
    _extract_sectioned_kv_table,
)
from .td_inference import (
    _extract_td_matrix,
    _extract_td_report_preamble,
    _extract_td_spanned_fallback,
    _extract_td_offset_pairs,
    _extract_td_typed_fallback,
)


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
        if len(top_level_theads) > 1:
            sections = _split_explicit_header_sections(table)
            if sections:
                data, all_headers = [], []
                for header_rows, body_rows in sections:
                    schema_rows, _ = _split_misplaced_header_data(header_rows, body_rows)
                    headers = _build_header_paths_from_rows(schema_rows)
                    all_headers.extend(headers)
                    data.extend(_extract_data_with_headers(
                        table, headers, table, header_rows=header_rows, rows=body_rows))
                return _append_tfoot_note(data, all_headers, footer_note)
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
