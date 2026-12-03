"""Reversible Compact serialization and decoding."""

import re
import json


def _compact_atom(value) -> str:
    # Normal strings remain readable; special scalars are escaped explicitly.
    if not isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")) if value is None else "@scalar " + json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if (not value or value != value.strip() or '\n' in value or '\r' in value
            or '\t' in value or value.startswith(('"', '@')) or value == 'null'):
        return json.dumps(value, ensure_ascii=False)
    return value


def _compact_key(key: str) -> str:
    if (not key or key != key.strip() or ':' in key or '\n' in key or '\r' in key
            or '\t' in key or key.startswith(('"', '#', '-', '@'))):
        return json.dumps(key, ensure_ascii=False)
    return key


def _compact_parts(key: str) -> tuple[str, ...]:
    parts = tuple(key.split('.'))
    return parts if all(parts) and _compact_key(key) == key else (key,)


def _compact_render_value(label: str, value, lines: list[str], depth: int) -> None:
    indent = '    ' * depth
    if isinstance(value, dict):
        lines.append(indent + label + ' @dict')
        _compact_render_mapping(value, lines, depth + 1)
    elif isinstance(value, list):
        lines.append(indent + label + ' @list')
        for item in value:
            _compact_render_value('-', item, lines, depth + 1)
    else:
        lines.append(indent + label + ' ' + _compact_atom(value))


def _compact_render_entries(entries, lines: list[str], depth: int) -> None:
    """Factor contiguous shared prefixes without reordering or merging records."""
    i = 0
    while i < len(entries):
        path, value = entries[i]
        j = i + 1
        if len(path) > 1:
            while j < len(entries):
                other = entries[j][0]
                if len(other) < 2 or other[0] != path[0]:
                    break
                j += 1
        if j - i >= 2:
            paths = [p for p, _ in entries[i:j]]
            # Each entry retains at least one suffix segment, even if one path
            # is a prefix of another. Never conflate a scalar with a group.
            max_prefix = min(len(p) - 1 for p in paths)
            n = 1
            while n < max_prefix and all(p[n] == path[n] for p in paths):
                n += 1
            lines.append('    ' * depth + _compact_key('.'.join(path[:n])) + ':')
            _compact_render_entries([(p[n:], v) for p, v in entries[i:j]], lines, depth + 1)
        else:
            _compact_render_value(_compact_key('.'.join(path)) + ':', value, lines, depth)
        i = j


def _compact_render_mapping(row: dict, lines: list[str], depth: int) -> None:
    if not all(isinstance(key, str) for key in row):
        raise ValueError('Compact keys must be strings')
    _compact_render_entries([(_compact_parts(k), v) for k, v in row.items()], lines, depth)


def rows_to_compact_text(rows: list[dict]) -> str:
    """Prefix-compressed Key-Value records, preserving row boundaries and order.

    Shared dotted prefixes appear once, as a heading; leaf values still have
    explicit keys. Blank lines delimit records. Nested values remain explicit
    nested Key-Value structures (type markers disambiguate actual containers
    from synthetic path groups). No schema or positional value arrays.
    Lossless relative to parsed records, not necessarily the original HTML.
    """
    blocks = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Expected a list of dictionaries')
        lines = []
        _compact_render_mapping(row, lines, 0)
        blocks.append('\n'.join(lines) if lines else '@empty-row')
    return '\n\n'.join(blocks)


def _decode_legacy_compact(lines: list[str]) -> list[dict]:
    """Read old schema/array output for migration; never emit it."""
    schema = None
    rows = []
    for line in lines:
        if line.startswith('schema: '):
            schema = json.loads(line[len('schema: '):])
            if not isinstance(schema, list) or not all(isinstance(k, str) for k in schema) or len(set(schema)) != len(schema):
                raise ValueError('Invalid legacy schema')
        else:
            values = json.loads(line)
            if schema is None or not isinstance(values, list) or len(values) != len(schema):
                raise ValueError('Invalid legacy record')
            rows.append(dict(zip(schema, values)))
    return rows


def compact_text_to_rows(text: str) -> list[dict]:
    """Decode prefix-compressed Key-Value text back to the original records."""
    raw = text.replace('\r\n', '\n').split('\n')
    if raw and re.match(r'^#{1,6} ', raw[0]):
        raw = raw[1:]
    nonblank = [line for line in raw if line.strip()]
    if (len(nonblank) > 1 and nonblank[0].startswith('schema: [')
            and nonblank[1].startswith('[')):
        try:
            return _decode_legacy_compact(nonblank)
        except ValueError:
            # A current-format field can begin with '['. Only a fully
            # valid legacy document selects the old decoder.
            pass
    rows = []
    for block in re.split(r'\n[ \t]*\n', '\n'.join(raw).strip('\n')):
        if not block.strip():
            continue
        if block == '@empty-row':
            rows.append({})
            continue
        entries = []
        for line in block.split('\n'):
            n = len(line) - len(line.lstrip(' '))
            if n % 4:
                raise ValueError('Invalid compact indentation')
            entries.append((n // 4, line[n:]))
        pos = 0

        def parse_value(rest, depth):
            if rest == ' @dict':
                return parse_mapping(depth + 1)
            if rest == ' @list':
                result = []
                nonlocal pos
                while pos < len(entries) and entries[pos][0] == depth + 1:
                    item = entries[pos][1]
                    if not item.startswith('- '):
                        raise ValueError('Invalid compact list item')
                    pos += 1
                    result.append(parse_value(item[1:], depth + 1))
                return result
            if not rest.startswith(' '):
                raise ValueError('Invalid compact scalar')
            value = rest[1:]
            if value.startswith('@scalar '):
                return json.loads(value[8:])
            if value.startswith('"') or value == 'null':
                return json.loads(value)
            return value

        def parse_mapping(depth, prefix=''):
            nonlocal pos
            result = {}
            while pos < len(entries) and entries[pos][0] == depth:
                line = entries[pos][1]
                pos += 1
                if line.startswith('"'):
                    key, end = json.JSONDecoder().raw_decode(line)
                    if line[end:end+1] != ':':
                        raise ValueError('Missing compact key separator')
                    rest = line[end+1:]
                else:
                    key, sep, rest = line.partition(':')
                    if not sep:
                        raise ValueError('Missing compact key separator')
                path = prefix + key
                if not rest:
                    group = parse_mapping(depth + 1, path + '.')
                    if not group or result.keys() & group.keys():
                        raise ValueError('Invalid compact group')
                    result.update(group)
                else:
                    if path in result:
                        raise ValueError('Duplicate compact key')
                    result[path] = parse_value(rest, depth)
            return result

        rows.append(parse_mapping(0))
        if pos != len(entries):
            raise ValueError('Unexpected compact indentation')
    return rows
