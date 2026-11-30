"""Independent, source-cited implementations of paper components.

Dong et al. EMNLP 2024, Sec. 3.1, 3.3, Eq. 2/6.
Song IEEE Access 2025, Sec. III-C, Fig. 4/6.

HTML is not a workbook or the annotated CSV of either paper. The only HTML
adapter is pandas.read_html; its inferred labels are represented explicitly.
No use of the proposed parser, legacy Grid, or question/answer labels.
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import re

METHODS = ("spreadsheetllm_vanilla_reproduction",
           "spreadsheetllm_inverse_reproduction",
           "song_header_nodes_reproduction",
           "song_transposed_nodes_reproduction")
DONG = "https://aclanthology.org/2024.emnlp-main.1154.pdf"
SONG = "https://doi.org/10.1109/ACCESS.2025.3569872"


def text_value(x):
    import pandas as pd
    return "" if pd.isna(x) else str(x)


def html_frames(html):
    import pandas as pd
    return pd.read_html(StringIO(html), flavor="lxml", keep_default_na=False)


def frame_matrix(frame):
    """Declared HTML adapter: reconstruct native column levels plus body.
    Generated RangeIndex labels are not source cells. Pandas may infer types,
    repeat merged values, or create Unnamed labels; do not repair those.
    Coordinates are local to this derived matrix, not original Excel cells.
    """
    import pandas as pd
    header = []
    if isinstance(frame.columns, pd.MultiIndex):
        header = [[text_value(x) for x in frame.columns.get_level_values(i)]
                  for i in range(frame.columns.nlevels)]
    elif not isinstance(frame.columns, pd.RangeIndex):
        header = [[text_value(x) for x in frame.columns]]
    return header + [[text_value(x) for x in row] for row in frame.itertuples(index=False, name=None)]


def address(r, c):
    """Zero-based matrix coordinate -> Excel address."""
    if r < 0 or c < 0:
        raise ValueError("Negative coordinate")
    label = ""
    n = c + 1
    while n:
        n, k = divmod(n - 1, 26)
        label = chr(65 + k) + label
    return label + str(r + 1)


def vanilla(matrix, formats=None):
    """Eq. 2: row-major address,value[,format] tuples separated by pipes.
    Workbook number formats may be supplied, but are absent on HTML input.
    JSON quoting only for delimiter-bearing values, to avoid ambiguous cells.
    """
    def atom(s):
        s = str(s)
        return json.dumps(s, ensure_ascii=False) if any(c in s for c in ',|\n\r"') else s
    if formats is not None and (len(formats) != len(matrix) or
            any(len(a) != len(b) for a, b in zip(matrix, formats))):
        raise ValueError("Format matrix does not match values")
    lines = []
    for r, row in enumerate(matrix):
        cells = []
        for c, v in enumerate(row):
            fields = [address(r, c), atom(v)]
            if formats is not None:
                fields.append(atom(formats[r][c]))
            cells.append(",".join(fields))
        lines.append("|" + "|".join(cells) + "|")
    return "\n".join(lines)


def ranges(coords):
    """Disjoint exact rectangles; deterministic row-major greedy cover.
    Sec. 3.3 specifies ranges, not the rectangle selection/tie algorithm.
    Never claim a bounding rectangle that contains a different value.
    """
    todo = set(coords)
    result = []
    for r, c in sorted(todo):
        if (r, c) not in todo:
            continue
        right = c
        while (r, right + 1) in todo:
            right += 1
        bottom = r
        while all((bottom + 1, k) in todo for k in range(c, right + 1)):
            bottom += 1
        for rr in range(r, bottom + 1):
            for cc in range(c, right + 1):
                todo.remove((rr, cc))
        first, last = address(r, c), address(bottom, right)
        result.append(first if first == last else first + ":" + last)
    return result


def inverse_index(matrix):
    """Eq. 6: identical nonempty values -> exact addresses or ranges."""
    index = defaultdict(list)
    for r, row in enumerate(matrix):
        for c, val in enumerate(row):
            if val != "":
                index[str(val)].append((r, c))
    return {v: ranges(coords) for v, coords in index.items()}


def inverse_text(matrix):
    # A JSON object with range-list values faithfully encodes Eq. 6.
    return json.dumps(inverse_index(matrix), ensure_ascii=False, separators=(",", ":"))


def workbook_parts(path, method):
    """Paper-native optional input. Preserve actual workbook addresses,
    cell values and number formats with public openpyxl. Formula text is
    retained (data_only=False), not silently evaluated.
    """
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=False)
    try:
        for ws in wb.worksheets:
            matrix = [["" if c.value is None else str(c.value) for c in row]
                      for row in ws.iter_rows()]
            fmt = [[c.number_format for c in row] for row in ws.iter_rows()]
            yield ws.title, (vanilla(matrix, fmt) if method == "vanilla" else inverse_text(matrix))
    finally:
        wb.close()


def fig4_tree(root, columns, first_row):
    """Song Fig. 4: group by column label before colon; first-row value
    supplies the grandchild. First column is the record descriptor.
    """
    if len(columns) != len(first_row) or len(columns) < 2:
        raise ValueError("Fig. 4 requires descriptor + value columns")
    groups = {}
    for label, leaf in zip(columns[1:], first_row[1:]):
        base = str(label).split(":", 1)[0].strip()
        groups.setdefault(base, []).append(str(leaf).strip())
    return {"root": root, "children": [
        {"value": parent, "children": leaves} for parent, leaves in groups.items()]}


def song_records(matrix, annotation, transpose):
    """Fig. 4/6 record representation on a source-only annotated frame.

    The paper does not provide automatic domain/axis annotation rules.
    Explicit root, table type, index/header boundaries and node paths are
    the independent reader's inputs, NOT inferred from QA or our parser.
    Transpose exchanges data axes and their annotated paths together.
    Type I/II do not add hierarchical nodes. Type III/IV require paths.
    """
    typ = annotation["type"]
    root = annotation["root"]
    h = annotation["header_rows"]
    k = annotation["index_cols"]
    if typ not in ("I", "II", "III", "IV") or not isinstance(root, str):
        raise ValueError("Invalid Song table type/root")
    if type(h) is not int or type(k) is not int or not matrix:
        raise ValueError("Invalid header/index dimensions")
    width = len(matrix[0])
    if not 0 <= h < len(matrix) or not 0 <= k < width or any(len(r) != width for r in matrix):
        raise ValueError("Invalid rectangular frame or empty body")
    col = annotation["column_paths"]
    row = annotation["row_paths"]
    # Optional literal Fig. 4 inputs for a pre-annotated axis. Labels are
    # the prepared CSV column names; the first row supplies the leaf names.
    # Keep the original axis order rather than traversing the grouped tree.
    def fig4_axis(spec):
        columns, first = spec["columns"], spec["first_row"]
        fig4_tree(root, columns, first)  # validate and construct the paper tree
        return [[str(c).split(":", 1)[0].strip(), str(v).strip()]
                for c, v in zip(columns[1:], first[1:])]
    if "fig4_column_axis" in annotation:
        col = fig4_axis(annotation["fig4_column_axis"])
    if "fig4_row_axis" in annotation:
        row = fig4_axis(annotation["fig4_row_axis"])
    data = [r[k:] for r in matrix[h:]]
    if len(col) != width-k or len(row) != len(data):
        raise ValueError("Annotation dimensions do not match body")
    if any(not isinstance(p, list) or not p or any(not isinstance(x, str) for x in p)
           for p in col + row):
        raise ValueError("Every annotation path must be a nonempty list of strings")
    if transpose:
        data = [list(r) for r in zip(*data)]
        row, col = col, row
    def label(path):
        if typ in ("I", "II"):
            return " / ".join(path)
        pieces = ["Root: " + root]
        for i, v in enumerate(path):
            name = ("Child" if i == 0 else "Grandchild" if i == 1 else "Level " + str(i+1))
            pieces.append(name + ": " + v)
        return ", and ".join(pieces)
    # Fig. 6 puts hierarchical nodes in the header, not the record index.
    return [" ".join(["Index: " + " / ".join(rp)] +
                     [label(cp) + ": " + value for cp, value in zip(col, values)])
            for rp, values in zip(row, data)]


def annotation_path():
    return Path(os.environ["SONG_ANNOTATIONS"]).resolve()


def describe(method):
    import importlib.metadata as metadata
    result = {
        "scope": "independent paper-component reproduction on declared HTML adapter",
        "input_adapter": "pandas.read_html(StringIO(html), flavor='lxml', keep_default_na=False); native column levels + body, all frames",
        "pandas_version": metadata.version("pandas"),
        "implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    if method.startswith("spreadsheetllm_"):
        result.update(source=DONG, section="3.1 Eq. 2" if "vanilla" in method else "3.3 Eq. 6",
                      options={"format_metadata": "not supplied by HTML",
                               "addresses": "derived local matrix",
                               "range_cover": "row-major disjoint greedy rectangles"})
    elif method.startswith("song_"):
        p = annotation_path()
        result.update(source=SONG, section="III-C Fig. 4/6",
                      options={"transpose": "transposed" in method,
                               "annotations_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                               "annotations": "source-only human table type, boundaries, semantic node paths"})
    else:
        raise ValueError(method)
    return result


def serialize(method, html):
    matrices = [frame_matrix(df) for df in html_frames(html)]
    if method == "spreadsheetllm_vanilla_reproduction":
        return [vanilla(m) for m in matrices], {"frames": len(matrices)}
    if method == "spreadsheetllm_inverse_reproduction":
        return [inverse_text(m) for m in matrices], {"frames": len(matrices)}
    if method in ("song_header_nodes_reproduction", "song_transposed_nodes_reproduction"):
        ann = json.loads(annotation_path().read_text(encoding="utf-8"))
        key = hashlib.sha256(html.encode("utf-8")).hexdigest()
        frames = ann[key]
        if len(frames) != len(matrices):
            raise ValueError("Annotation frame count mismatch")
        parts = []
        for m, a in zip(matrices, frames):
            parts.extend(song_records(m, a, method == "song_transposed_nodes_reproduction"))
        return parts, {"frames": len(matrices), "records": len(parts)}
    raise ValueError(method)
