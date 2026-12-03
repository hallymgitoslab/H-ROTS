# API reference

Import from `h_rots`. Python 3.10+.

- `parse(html: str) -> list[dict]`: infer the structure of the first table; no table returns an empty list. Records may contain nested tables.
- `serialize(records, *, mode="fullpath") -> str`: FullPath renders explicit hierarchical paths; Compact factors adjacent shared prefixes without merging records.
- `decode(text: str) -> list[dict]`: decode Compact record text. Use `serialize(parse(html), mode="compact")` for round trips. Not an HTML reconstruction.
- `convert(html: str, *, mode="fullpath") -> str`: research convenience function including supported captions, with the original rendering behavior. For direct decoding use the record-level Compact API rather than the caption-bearing convenience output.

Only `fullpath` and `compact` are accepted as serialization modes. The CLI additionally supports `json` and `decode`.

## Research compatibility

The original public functions `process_html_table_be`, `json_to_multiline_text`, `rows_to_compact_text`, `compact_text_to_rows`, `html_table_to_multiline_text`, `html_table_to_compact_text`, `html_table_to_markdown_text` and `html_tables_to_markdown_text` are exported. Change imports from `html_table` to `h_rots`.

Starting in 0.1.2, the implementation lives under private `h_rots._internal` modules. The original `h_rots._core` remains a compatibility facade. Algorithm behavior and serialization formats are intended to remain unchanged; internal module paths are not a stable API.

| Module | Responsibility |
| --- | --- |
| `utils.py` | Text normalization and lexical classification helpers. |
| `dom.py` | DOM traversal, cell extraction and nested-table handling. |
| `grid.py` | Span expansion and source-cell identity preservation. |
| `headers.py` | Header paths, schema candidates and header-related predicates. |
| `records.py` | Intermediate record construction and footnote handling. |
| `context.py` | Stateful semantic context and dynamic header updates. |
| `schema.py` | Structural inference for mixed and explicit header layouts. |
| `td_inference.py` | Structural inference for TD-only tables. |
| `engine.py` | Priority-ordered structural parsing engine. |
| `fullpath.py` | FullPath semantic serialization. |
| `compact.py` | Reversible Compact serialization and decoding. |
| `conversion.py` | HTML-to-text convenience conversions. |
