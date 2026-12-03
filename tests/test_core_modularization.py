"""Guard the module split and historical compatibility entry points."""
import importlib
import unittest
from importlib.metadata import version

import h_rots
from h_rots import _core


class CoreModularizationTest(unittest.TestCase):
    def test_legacy_functions_are_reexported(self):
        module = importlib.import_module("h_rots._internal.utils")
        for name in ["_clean_text","_clean_multiline_lines","_clean_multiline_text","_clean_header_text","_norm_compare","_td_numeric_text","_td_period_text","_td_unit_text"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.dom")
        for name in ["_remove_comments","_get_direct_table_children","_get_direct_rows","_extract_caption_text","clean_html_except_li_br","_find_top_level_nested_tables","process_cell","_parse_table_document"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.grid")
        for name in ["process_cell_spans","_cell_origin_grid","_build_matrix_with_rowspan_colspan","_values_from_grid","_expanded_cell_texts"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.headers")
        for name in ["_make_unique_headers","_split_header_path","_header_leaf","_common_prefix_parts","_join_header_path","_compose_headers_with_prefix","_build_header_paths_from_rows","_split_misplaced_header_data","get_header_structure","_has_blank_corner_header","_section_key_for_headers","_is_header_like_data_row"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.records")
        for name in ["_handle_duplicate_keys","_normalize_value_for_storage","_add_value_to_row","_value_is_empty","_extract_tfoot_note","_tfoot_key_for_headers","_append_tfoot_note","_anonymous_column","_leading_row_headers","_rows_to_dicts_with_headers"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.context")
        for name in ["_shared_unit_label","_detect_unit_row","_detect_schema_refresh_row","_detect_section_row","_detect_split_section_row","_extract_data_with_dynamic_headers","_extract_thead_only_rows","_extract_data_with_headers"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.schema")
        for name in ["_infer_header_row_table_from_first_row","_infer_mixed_matrix","_infer_section_title_row","_extract_data_scenario_2","_extract_data_scenario_3","_extract_sectioned_kv_table"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.td_inference")
        for name in ["_extract_td_parallel_blocks","_extract_td_sparse_matrix","_extract_td_matrix","_extract_td_report_preamble","_extract_td_spanned_fallback","_extract_td_offset_pairs","_extract_td_typed_fallback"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.engine")
        for name in ["process_html_table_be"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.fullpath")
        for name in ["_write_scalar_value","_render_nested_value_full_path","json_to_multiline_text"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.compact")
        for name in ["_compact_atom","_compact_key","_compact_parts","_compact_render_value","_compact_render_entries","_compact_render_mapping","rows_to_compact_text","_decode_legacy_compact","compact_text_to_rows"]:
            self.assertIs(getattr(_core, name), getattr(module, name))
        module = importlib.import_module("h_rots._internal.conversion")
        for name in ["html_table_to_markdown_text","html_tables_to_markdown_text","html_table_to_compact_text","html_table_to_multiline_text"]:
            self.assertIs(getattr(_core, name), getattr(module, name))

    def test_public_research_exports_are_unchanged(self):
        for name in (
            "process_html_table_be", "json_to_multiline_text",
            "rows_to_compact_text", "compact_text_to_rows",
            "html_table_to_multiline_text", "html_table_to_compact_text",
            "html_table_to_markdown_text", "html_tables_to_markdown_text",
        ):
            self.assertIs(getattr(h_rots, name), getattr(_core, name))
        self.assertEqual(h_rots.__version__, version("h-rots"))

    def test_nested_and_ordered_roundtrip(self):
        html = '<table><tr><th>K</th><td><table><tr><th>A</th><td>1</td></tr></table></td></tr></table>'
        records = h_rots.parse(html)
        self.assertEqual(records, _core.process_html_table_be(html))
        self.assertEqual(records, [{"K": [{"A": "1"}]}])
        self.assertEqual(h_rots.decode(h_rots.serialize(records, mode="compact")), records)
        rows = [{"G.A": "1", "G.B": "2", "H.A": "3", "G.C": "4"}, {"G.A": "1"}, {}]
        decoded = h_rots.decode(h_rots.serialize(rows, mode="compact"))
        self.assertEqual([list(row.items()) for row in decoded], [list(row.items()) for row in rows])
