"""Compatibility facade for the original H-ROTS core.

Implementation now lives in private _internal modules.
"""

import re
import json
from bs4 import BeautifulSoup, Tag, Comment
from copy import copy

from ._internal.utils import (
    _clean_text,
    _clean_multiline_lines,
    _clean_multiline_text,
    _clean_header_text,
    _norm_compare,
    _td_numeric_text,
    _td_period_text,
    _td_unit_text,
)
from ._internal.dom import (
    _remove_comments,
    _get_direct_table_children,
    _get_direct_rows,
    _extract_caption_text,
    clean_html_except_li_br,
    _find_top_level_nested_tables,
    process_cell,
    _parse_table_document,
)
from ._internal.grid import (
    process_cell_spans,
    _cell_origin_grid,
    _build_matrix_with_rowspan_colspan,
    _values_from_grid,
    _expanded_cell_texts,
)
from ._internal.headers import (
    _make_unique_headers,
    _split_header_path,
    _header_leaf,
    _common_prefix_parts,
    _join_header_path,
    _compose_headers_with_prefix,
    _build_header_paths_from_rows,
    _split_misplaced_header_data,
    get_header_structure,
    _has_blank_corner_header,
    _section_key_for_headers,
    _is_header_like_data_row,
)
from ._internal.records import (
    _handle_duplicate_keys,
    _normalize_value_for_storage,
    _add_value_to_row,
    _value_is_empty,
    _extract_tfoot_note,
    _tfoot_key_for_headers,
    _append_tfoot_note,
    _anonymous_column,
    _leading_row_headers,
    _rows_to_dicts_with_headers,
)
from ._internal.context import (
    _shared_unit_label,
    _detect_unit_row,
    _detect_schema_refresh_row,
    _detect_section_row,
    _detect_split_section_row,
    _extract_data_with_dynamic_headers,
    _extract_thead_only_rows,
    _extract_data_with_headers,
)
from ._internal.schema import (
    _infer_header_row_table_from_first_row,
    _infer_mixed_matrix,
    _infer_section_title_row,
    _extract_data_scenario_2,
    _extract_data_scenario_3,
    _extract_sectioned_kv_table,
)
from ._internal.td_inference import (
    _extract_td_parallel_blocks,
    _extract_td_sparse_matrix,
    _extract_td_matrix,
    _extract_td_report_preamble,
    _extract_td_spanned_fallback,
    _extract_td_offset_pairs,
    _extract_td_typed_fallback,
)
from ._internal.engine import (
    process_html_table_be,
)
from ._internal.fullpath import (
    _write_scalar_value,
    _render_nested_value_full_path,
    json_to_multiline_text,
)
from ._internal.compact import (
    _compact_atom,
    _compact_key,
    _compact_parts,
    _compact_render_value,
    _compact_render_entries,
    _compact_render_mapping,
    rows_to_compact_text,
    _decode_legacy_compact,
    compact_text_to_rows,
)
from ._internal.conversion import (
    html_table_to_markdown_text,
    html_tables_to_markdown_text,
    html_table_to_compact_text,
    html_table_to_multiline_text,
)


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", nargs="?", default="a.html")
    parser.add_argument("--mode", choices=("fullpath", "compact"), default="fullpath")
    args = parser.parse_args()
    print(html_table_to_multiline_text(Path(args.html).read_text(encoding="utf-8"), mode=args.mode))
