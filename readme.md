# H-ROTS

**Semantic table preprocessing for retrieval-augmented generation (RAG)**

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
![Branch](https://img.shields.io/badge/branch-paper-informational)
![Preprocessing](https://img.shields.io/badge/preprocessing-deterministic-success)

H-ROTS is a deterministic, query-independent preprocessing framework for complex HTML tables in retrieval-augmented generation (RAG). It infers structural roles and resolves semantic context **before serialization and indexing**, rather than relying on the downstream language model to reconstruct table structure from retrieved fragments.

This branch contains research-oriented implementation files. The [`main` branch](https://github.com/hallymgitoslab/H-ROTS/tree/main) contains the lightweight production-oriented Python library and CLI.

## Why H-ROTS?

A table value often has little meaning in isolation. Its interpretation depends on hierarchical column headers, row identifiers, merged cells, section labels, and units. Flat serialization and subsequent chunking can separate those attributes from their values.

H-ROTS constructs ordered intermediate semantic records from the HTML structure, then provides two textual representations of the same records:

- **FullPath:** explicitly serializes hierarchical semantic paths.
- **Compact:** factors adjacent shared path prefixes while preserving record boundaries, order, and supported values; includes a decoder for reconstructing the intermediate records.

Neither structural inference nor serialization requires model training, embeddings, or LLM calls. Retrieval and answer generation are separate downstream stages.

## Architecture

H-ROTS converts HTML tables into ordered intermediate semantic records before serialization. FullPath and Compact are two representations of these same records.

```mermaid
flowchart TD
    A["Complex HTML table"] --> B["Structural inference"]
    B --> C["Semantic context integration"]
    C --> D["Intermediate semantic records"]
    D --> E["FullPath"]
    D --> F["Compact"]
    F --> G["Compact decoder"]
    G -.-> D
    E --> H["Downstream RAG"]
    F --> H
```

H-ROTS runs on the CPU without LLM calls or model training. Retrieval and answer generation are outside the library's scope. Compact decoding reconstructs supported intermediate records, not the original HTML or visual layout.

## Quick start

The core parser can run on a CPU. The research checkout is not a PyPI package.

```bash
git clone --branch paper --single-branch https://github.com/hallymgitoslab/H-ROTS.git
cd H-ROTS
python -m pip install beautifulsoup4
```

Save the following as a Python script in the repository root:

```python
import json

from html_table import (
    process_html_table_be,
    json_to_multiline_text,
    rows_to_compact_text,
    compact_text_to_rows,
)

html = """
<table>
  <thead>
    <tr>
      <th rowspan="2">Department</th>
      <th colspan="2">2026</th>
    </tr>
    <tr>
      <th>Applications</th>
      <th>Admissions</th>
    </tr>
  </thead>
  <tbody>
    <tr><th>Computer Science</th><td>120</td><td>40</td></tr>
    <tr><th>Mathematics</th><td>90</td><td>30</td></tr>
  </tbody>
</table>
"""

records = process_html_table_be(html)
fullpath = json_to_multiline_text(json.dumps(records, ensure_ascii=False))
compact = rows_to_compact_text(records)

print("FullPath:")
print(fullpath)
print("\nCompact:")
print(compact)

assert compact_text_to_rows(compact) == records
```

### Representation intuition

For an illustrative record with the paths `2026.Applications` and `2026.Admissions`, FullPath writes the prefix at each leaf, whereas Compact can share it:

```text
FullPath                         Compact
--------------------------       -------------------
2026.Applications: 120           2026:
2026.Admissions: 40                  Applications: 120
                                     Admissions: 40
```

This is a schematic fragment, not a byte-for-byte rendering of the complete example above. The actual serializer handles escaping, record boundaries and nested-container markers where required.

### Research API

| Function | Description |
| --- | --- |
| `process_html_table_be(html)` | Parse the first HTML table into intermediate records. |
| `json_to_multiline_text(json_str)` | Render FullPath from JSON-serialized records. |
| `rows_to_compact_text(rows)` | Serialize supported intermediate records to Compact. |
| `compact_text_to_rows(text)` | Decode Compact into intermediate records. |
| `html_table_to_multiline_text(html, mode="fullpath")` | Convenience API for table-to-text conversion. |
| `html_table_to_compact_text(html)` | Convenience API for Compact conversion. |

Compact reconstruction applies to supported intermediate records, **not the original HTML document or visual layout**.

## Research and citation

A research manuscript accompanying H-ROTS is in preparation for publication. The manuscript, formal citation, and detailed research findings will be announced after acceptance, when disclosure is appropriate. No acceptance or publication status is claimed at this time.

## Local tests

```bash
python -m pip install beautifulsoup4 fastapi pydantic lxml
python -m unittest discover -s tests -v
```

Some tests require additional dependencies. The installable library is maintained on the main branch.

## Project contributors

| GitHub | Role |
| --- | --- |
| [@hallymgitoslab](https://github.com/hallymgitoslab) | Lead Developer |
| [@hero707](https://github.com/hero707) | Project Support |
| [@Iamjunseok](https://github.com/Iamjunseok) | Development Support |
| [@waitinghm-creator](https://github.com/waitinghm-creator) | Development Support |

These are project contribution roles, not a declaration of manuscript authorship or author contributions.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)

The authors also acknowledge Hallym University for its support.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](LICENSE) (SPDX: Apache-2.0).

Third-party datasets, source tables, materials and dependencies retain their original licenses and applicable use and redistribution conditions. Apache-2.0 does not grant additional rights to those materials. Review the [dataset rights and attribution documentation](dataset/README.md) and applicable upstream terms before redistribution; public repository visibility does not itself establish redistribution permission.
