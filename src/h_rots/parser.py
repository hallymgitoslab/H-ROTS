"""Public structural parsing API."""

from typing import Any

from ._internal.engine import process_html_table_be


def parse(html: str) -> list[dict[str, Any]]:
    """Extract ordered semantic records from the first HTML table.

    Returns an empty list if the input contains no table. Structural inference
    is deterministic and query-independent. Nested tables may yield nested
    records. Original HTML layout is not preserved.
    """
    if not isinstance(html, str):
        raise TypeError("html must be a string")
    return process_html_table_be(html)
