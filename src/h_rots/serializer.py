"""Public semantic serialization API."""

import json
from typing import Any, Literal

from ._internal.fullpath import json_to_multiline_text
from ._internal.compact import rows_to_compact_text
from ._internal.conversion import (
    html_table_to_multiline_text,
    html_table_to_compact_text,
    html_table_to_markdown_text,
    html_tables_to_markdown_text,
)

Mode = Literal["fullpath", "compact"]


def serialize(records: list[dict[str, Any]], *, mode: Mode = "fullpath") -> str:
    """Render intermediate records in FullPath or reversible Compact form."""
    if mode == "fullpath":
        return json_to_multiline_text(json.dumps(records, ensure_ascii=False))
    if mode == "compact":
        return rows_to_compact_text(records)
    raise ValueError("mode must be 'fullpath' or 'compact'")


def convert(html: str, *, mode: Mode = "fullpath") -> str:
    """Convert the first HTML table to text, retaining supported captions.

    This is the research convenience API, rather than parse + serialize:
    captions can appear in the resulting text but not in intermediate records.
    """
    if not isinstance(html, str):
        raise TypeError("html must be a string")
    return html_table_to_multiline_text(html, mode=mode)
