"""DOM traversal, cell extraction and nested-table handling."""

from bs4 import BeautifulSoup
from bs4 import Tag
from bs4 import Comment
from copy import copy

from .utils import (
    _clean_text,
    _clean_multiline_text,
)


def _remove_comments(soup: BeautifulSoup) -> None:
    for comment in soup.find_all(string=lambda x: isinstance(x, Comment)):
        comment.extract()


def _get_direct_table_children(table: Tag, name: str) -> list[Tag]:
    return [tag for tag in table.find_all(name) if tag.find_parent("table") is table]


def _get_direct_rows(container: Tag, owner_table: Tag) -> list[Tag]:
    rows = []
    for tr in container.find_all("tr"):
        if tr.find_parent("table") is not owner_table:
            continue
        section_parent = tr.find_parent(["thead", "tfoot"])
        if section_parent is not None and section_parent.find_parent("table") is owner_table:
            continue
        rows.append(tr)
    return rows


def _split_explicit_header_sections(table: Tag) -> list[tuple[list[Tag], list[Tag]]]:
    """Find new THEAD blocks after body data, preserving DOM order.

    Consecutive THEADs without intervening data remain one multi-level
    header. Return no sections for a table without a real transition.
    """
    sections = []
    header_rows = []
    body_rows = []
    has_data = False
    for child in table.find_all(["thead", "tbody", "tr"], recursive=False):
        if child.name == "thead":
            if has_data:
                if not header_rows:
                    # Preserve the existing fallback for data before its
                    # first explicit header.
                    return []
                sections.append((header_rows, body_rows))
                header_rows, body_rows = [], []
                has_data = False
            header_rows.extend(child.find_all("tr", recursive=False))
            continue
        rows = [child] if child.name == "tr" else _get_direct_rows(child, table)
        body_rows.extend(rows)
        has_data = has_data or any(
            _clean_text(cell.get_text(" ", strip=True)) or cell.find(True)
            for row in rows
            for cell in row.find_all(["th", "td"], recursive=False)
        )
    if sections:
        sections.append((header_rows, body_rows))
    return sections


def _extract_caption_text(table: Tag) -> str:
    caption = table.find("caption", recursive=False)
    if not caption:
        return ""
    return _clean_text(caption.get_text(" ", strip=True))


def clean_html_except_li_br(cell: Tag) -> str:
    soup = BeautifulSoup(cell.decode_contents(), "html.parser")
    _remove_comments(soup)
    for tag in soup.find_all(True):
        if tag.name == "br":
            tag.replace_with("\n")
        else:
            tag.unwrap()
    return _clean_multiline_text(str(soup))


def _find_top_level_nested_tables(cell: Tag) -> list[Tag]:
    result = []
    for table in cell.find_all("table"):
        parent = table.parent
        has_table_ancestor_between = False
        while parent is not None and parent is not cell:
            if isinstance(parent, Tag) and parent.name == "table":
                has_table_ancestor_between = True
                break
            parent = parent.parent
        if not has_table_ancestor_between:
            result.append(table)
    return result


def process_cell(cell: Tag):
    nested_tables = _find_top_level_nested_tables(cell)
    if not nested_tables:
        return clean_html_except_li_br(cell)
    # Keep the source DOM available for later structural classification.
    cell = copy(cell)
    nested_tables = _find_top_level_nested_tables(cell)
    # Nested parsing is recursive; defer the engine import to avoid a module cycle.
    from .engine import process_html_table_be

    nested_data_list = []
    for nested_table in nested_tables:
        nested_data_list.append(process_html_table_be(str(nested_table)))
    for nested_table in nested_tables:
        nested_table.decompose()
    cleaned_text = clean_html_except_li_br(cell).strip()
    if not cleaned_text and len(nested_data_list) == 1:
        return nested_data_list[0]
    result = []
    if cleaned_text:
        result.append(cleaned_text)
    result.extend(nested_data_list)
    return result


def _parse_table_document(html: str):
    soup = BeautifulSoup(html, "html.parser")
    # Optional end tags are legal HTML, but html.parser nests those cells.
    for tag in soup.find_all(["td", "th", "tr"]):
        parent = tag.find_parent(["td", "th", "tr", "table"])
        if parent is not None and (parent.name in ("td", "th") or
                (tag.name == "tr" and parent.name == "tr")):
            return BeautifulSoup(html, "lxml")
    return soup
