# API reference

Import from `h_rots`. Python 3.10+.

- `parse(html: str) -> list[dict]`: infer the structure of the first table; no table returns an empty list. Records may contain nested tables.
- `serialize(records, *, mode="fullpath") -> str`: FullPath renders explicit hierarchical paths; Compact factors adjacent shared prefixes without merging records.
- `decode(text: str) -> list[dict]`: decode Compact record text. Use `serialize(parse(html), mode="compact")` for round trips. Not an HTML reconstruction.
- `convert(html: str, *, mode="fullpath") -> str`: research convenience function including supported captions, with the original rendering behavior. For direct decoding use the record-level Compact API rather than the caption-bearing convenience output.

Only `fullpath` and `compact` are accepted as serialization modes. The CLI additionally supports `json` and `decode`.

## Research compatibility

The original public functions `process_html_table_be`, `json_to_multiline_text`, `rows_to_compact_text`, `compact_text_to_rows`, `html_table_to_multiline_text`, `html_table_to_compact_text`, `html_table_to_markdown_text` and `html_tables_to_markdown_text` are exported. Change imports from `html_table` to `h_rots`.

The core lives in private `h_rots._core`; its internals are not a stable API. It is intentionally unchanged from the research snapshot to minimize regression risk.
