"""H-ROTS: deterministic HTML table preprocessing for RAG."""

from importlib.metadata import version

from .parser import parse, process_html_table_be
from .serializer import (
    serialize, convert, json_to_multiline_text, rows_to_compact_text,
    html_table_to_multiline_text, html_table_to_compact_text,
    html_table_to_markdown_text, html_tables_to_markdown_text,
)
from .decoder import decode, compact_text_to_rows

__version__ = version("h-rots")

__all__ = [
    "parse", "serialize", "convert", "decode", "__version__",
    "process_html_table_be", "json_to_multiline_text",
    "rows_to_compact_text", "compact_text_to_rows",
    "html_table_to_multiline_text", "html_table_to_compact_text",
    "html_table_to_markdown_text", "html_tables_to_markdown_text",
]
