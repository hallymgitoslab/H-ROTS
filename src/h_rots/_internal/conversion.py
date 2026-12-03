"""HTML-to-text convenience conversions."""

import json
from bs4 import BeautifulSoup

from .dom import (
    _remove_comments,
    _extract_caption_text,
)
from .engine import process_html_table_be
from .fullpath import json_to_multiline_text
from .compact import rows_to_compact_text


def html_table_to_markdown_text(html: str, heading_level: int = 2) -> str:
    soup = BeautifulSoup(html, "html.parser")
    _remove_comments(soup)
    table = soup.find("table")
    if not table:
        return ""
    caption = _extract_caption_text(table)
    data = process_html_table_be(str(table))
    body = json_to_multiline_text(json.dumps(data, ensure_ascii=False))
    if not caption:
        return body
    level = max(1, min(int(heading_level), 6))
    heading = "#" * level
    if body:
        return f"{heading} {caption}\n\n{body}"
    return f"{heading} {caption}"


def html_tables_to_markdown_text(html: str, heading_level: int = 2) -> str:
    soup = BeautifulSoup(html, "html.parser")
    _remove_comments(soup)
    tables = [table for table in soup.find_all("table") if table.find_parent("table") is None]
    sections = []
    for table in tables:
        text = html_table_to_markdown_text(str(table), heading_level=heading_level)
        if text:
            sections.append(text)
    return "\n\n".join(sections).rstrip()


def html_table_to_compact_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    _remove_comments(soup)
    table = soup.find("table")
    if not table:
        return ""
    caption = _extract_caption_text(table)
    rows = process_html_table_be(str(table))
    body = rows_to_compact_text(rows)
    return "\n\n".join(x for x in (f"## {caption}" if caption else "", body) if x)


def html_table_to_multiline_text(html: str, *, mode: str = "fullpath") -> str:
    """Backward-compatible entry point; compact format is opt-in."""
    if mode == "fullpath":
        return html_table_to_markdown_text(html, heading_level=2)
    if mode == "compact":
        return html_table_to_compact_text(html)
    raise ValueError("mode must be 'fullpath' or 'compact'")
