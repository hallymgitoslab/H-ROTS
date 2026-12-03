"""FullPath semantic serialization."""

import json

from .utils import (
    _clean_text,
    _clean_multiline_lines,
    _clean_multiline_text,
)


def _write_scalar_value(key: str, value, out_lines: list[str], depth: int) -> None:
    indent = "    " * depth
    child_indent = "    " * (depth + 1)
    value_text = _clean_multiline_text(value if value is not None else "")
    if "\n" not in value_text:
        out_lines.append(f"{indent}{key}: {value_text}")
        return
    out_lines.append(f"{indent}{key}:")
    for line in value_text.splitlines():
        line = line.rstrip()
        if line.strip():
            out_lines.append(f"{child_indent}{line}")


def _render_nested_value_full_path(value, out_lines: list[str], depth: int, context_key: str) -> None:
    indent = "    " * depth
    child_indent = "    " * (depth + 1)
    if value is None:
        return
    if isinstance(value, str):
        for line in _clean_multiline_lines(value):
            out_lines.append(f"{indent}{line}")
        return
    if isinstance(value, list):
        for item in value:
            _render_nested_value_full_path(item, out_lines, depth, context_key)
        return
    if isinstance(value, dict):
        for key, child in value.items():
            full_key = f"{context_key}.{key}" if context_key else str(key)
            if isinstance(child, (dict, list)):
                out_lines.append(f"{indent}{full_key}:")
                _render_nested_value_full_path(child, out_lines, depth + 1, full_key)
                continue
            child_text = _clean_multiline_text(child if child is not None else "")
            if "\n" not in child_text:
                out_lines.append(f"{indent}{full_key}: {child_text}")
            else:
                out_lines.append(f"{indent}{full_key}:")
                for line in child_text.splitlines():
                    if line.strip():
                        out_lines.append(f"{child_indent}{line.strip()}")
        return
    text = _clean_text(str(value))
    if text:
        out_lines.append(f"{indent}{text}")


def json_to_multiline_text(json_str: str) -> str:
    def print_object(obj, out_lines, depth=0):
        for key, value in obj.items():
            indent = "    " * depth
            if isinstance(value, (dict, list)):
                out_lines.append(f"{indent}{key}:")
                _render_nested_value_full_path(value, out_lines, depth + 1, str(key))
            else:
                _write_scalar_value(str(key), value, out_lines, depth)
    def print_array(arr, out_lines, depth=0):
        for idx, item in enumerate(arr):
            if depth == 0 and idx > 0:
                out_lines.append("")
            if isinstance(item, dict):
                print_object(item, out_lines, depth)
            elif isinstance(item, list):
                _render_nested_value_full_path(item, out_lines, depth, "")
            else:
                indent = "    " * depth
                text = _clean_multiline_text(item if item is not None else "")
                if text:
                    for line in text.splitlines():
                        out_lines.append(f"{indent}{line}")
    def process_document(data, out_lines):
        if isinstance(data, dict):
            print_object(data, out_lines, depth=0)
        elif isinstance(data, list):
            print_array(data, out_lines, depth=0)
        else:
            out_lines.append(str(data))
    lines = []
    i = 0
    length = len(json_str)
    decoder = json.JSONDecoder()
    doc_count = 0
    while i < length:
        while i < length and json_str[i].isspace():
            i += 1
        if i >= length:
            break
        try:
            data, idx = decoder.raw_decode(json_str, i)
            i = idx
            sub_lines = []
            process_document(data, sub_lines)
            if sub_lines:
                if doc_count > 0:
                    lines.append("")
                lines.extend(sub_lines)
                doc_count += 1
        except json.JSONDecodeError:
            i += 1
    return "\n".join(lines).rstrip()
