"""Public Compact decoding API."""

from typing import Any

from ._internal.compact import compact_text_to_rows


def decode(text: str) -> list[dict[str, Any]]:
    """Reconstruct supported intermediate records from Compact text."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    return compact_text_to_rows(text)
