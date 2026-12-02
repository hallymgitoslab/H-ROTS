# H-ROTS

**Adaptive Structural Inference and Hierarchical Semantic Path Serialization of Complex Tables for Retrieval-Augmented Generation**

H-ROTS transforms complex HTML tables into semantic records and retrieval-ready text. It resolves hierarchical headers, merged cells, row labels and supported contextual transitions before indexing. No LLM calls, model training, GPU or embedding service are needed.

- **FullPath**: explicit hierarchical semantic paths.
- **Compact**: shared-prefix serialization with reconstruction of supported intermediate records.
- Python API and command-line interface; CPU-only preprocessing.

This `main` branch is the lightweight library. The [paper branch](https://github.com/hallymgitoslab/H-ROTS/tree/paper) contains the research implementation, evaluation datasets, experiments, results and limitations.

## Architecture

H-ROTS is deterministic, query-independent preprocessing. Its structural inference selects the first applicable interpretation, and both serializers receive the same ordered records. Span-aware origin tracking and contextual integration are applied where the selected branch requires them.

```mermaid
flowchart TD
    subgraph H["H-ROTS preprocessing (CPU, no model calls)"]
        A["Source HTML table"] --> B["Parse top-level table and row groups"]
        B --> C{"Explicit THEAD?"}
        C -->|Yes| D["Header paths and recovery of misplaced observations"]
        C -->|No| E{"Body contains TH?"}
        E -->|Yes| F["Mixed matrix → leading header row → sectioned KV → KV fallback"]
        E -->|No| G["Report preamble → TD matrix → spanned fallback → typed fallback → offset pairs → KV fallback"]
        D --> K["Branch-specific record extraction"]
        F --> K
        G --> K
        K --> L["Span-aware cell origins, header paths, row groups and dynamic section / unit / schema context where applicable"]
        L --> M["Ordered intermediate observation records; append supported footer note"]
        M --> N["FullPath: explicit hierarchical paths"]
        M --> O["Compact: contiguous shared-prefix factoring"]
        O --> P["Compact decoder"]
        P -.->|Reconstruct supported records| M
    end
    subgraph R["Downstream RAG (outside H-ROTS)"]
        Q["FullPath: chunking → indexing → top-5 retrieval → answer"]
        S["Compact: chunking → indexing → top-5 retrieval → answer"]
    end
    N --> Q
    O --> S
```

Arrows within each branch denote the priority of candidate interpretations, not transformations that must all run. When the selected extraction strategy supports dynamic transitions, buffered observations are emitted under their previous context before a section, unit or schema change. Compact decoding reconstructs supported intermediate records, not original HTML or visual layout. Each representation is independently chunked and indexed during the retrieval evaluation.

### Core implementation

| Component | Research implementation |
| --- | --- |
| Structural branch selection | `process_html_table_be()` |
| Span-aware source-cell tracking | `_cell_origin_grid()` |
| Hierarchical header paths | `_build_header_paths_from_rows()` |
| Dynamic context integration | `_extract_data_with_dynamic_headers()` |
| FullPath serialization | `json_to_multiline_text()` |
| Compact serialization | `rows_to_compact_text()` |
| Compact reconstruction | `compact_text_to_rows()` |

See the [research core](https://github.com/hallymgitoslab/H-ROTS/blob/paper/html_table.py) for the exact implementation and branch acceptance rules.

## Installation

Requires Python 3.10 or newer.

Install or upgrade from [PyPI](https://pypi.org/project/h-rots/) when the package is available:

```bash
python -m pip install --upgrade h-rots
```

To install this exact version after it has been published to PyPI:

```bash
python -m pip install h-rots==0.1.1
```

For the current development checkout, install directly from GitHub:

```bash
python -m pip install "h-rots @ git+https://github.com/hallymgitoslab/H-ROTS.git@main"
```

Check the installed version:

```bash
h-rots --version
```

See the [release history](https://github.com/hallymgitoslab/H-ROTS/releases) and [changelog](CHANGELOG.md).

## Quick start

```python
from h_rots import parse, serialize, decode, convert

html = """
<table>
  <thead>
    <tr><th rowspan="2">Department</th><th colspan="2">2026</th></tr>
    <tr><th>Applications</th><th>Admissions</th></tr>
  </thead>
  <tbody>
    <tr><th>Computer Science</th><td>120</td><td>40</td></tr>
    <tr><th>Mathematics</th><td>90</td><td>30</td></tr>
  </tbody>
</table>
"""

records = parse(html)
print(serialize(records, mode="fullpath"))
compact = serialize(records, mode="compact")
print(compact)
assert decode(compact) == records

# Direct HTML-to-text conversion (also retains supported captions).
text = convert(html, mode="compact")
```

## CLI

```bash
h-rots table.html --mode fullpath
h-rots table.html --mode compact -o table.compact.txt
h-rots table.compact.txt --mode decode -o records.json
h-rots table.html --mode json
python -m h_rots table.html --mode fullpath
```

Use `-` or omit the input path to read UTF-8 from stdin. The CLI's Compact mode serializes intermediate records without a caption so it can be decoded directly.

## API

| Function | Purpose |
| --- | --- |
| `parse(html)` | Parse the first table to ordered semantic records. |
| `serialize(records, mode="fullpath")` | Serialize records as FullPath or Compact. |
| `decode(text)` | Reconstruct supported intermediate records from Compact. |
| `convert(html, mode="fullpath")` | Convert the first table to text, including supported captions. |
| `html_tables_to_markdown_text(html)` | Render multiple top-level tables with the research FullPath convenience function. |

Original research entry points are also exported from `h_rots` for migration. See [API documentation](docs/api.md) and [examples](examples/basic.py).

## Design and scope

HTML → span-aware cell-origin grid → adaptive structural inference and context integration → intermediate records → FullPath / Compact → downstream chunking, indexing and retrieval.

The library does not implement retrieval, answer generation or general table reasoning. Heuristic inference can be ambiguous; Compact reconstructs supported intermediate records, not original HTML or visual layout. Token savings depend on the input. Process untrusted HTML with appropriate input size and resource limits in your application.

## Research highlights

The manuscript reports 5 datasets, 506 indexed tables, 2,363 unique direct-lookup evaluation questions across the full study, 722 experimental conditions and 329,562 logical QA response records. Responses are repeated across conditions and are not independent questions or necessarily new model calls.

| Main comparison (300 tables; 1,783 questions) | Semantic micro accuracy | Exact match |
| --- | ---: | ---: |
| H-ROTS Compact | 92.44% | 79.35% |
| H-ROTS FullPath | 92.16% | 80.71% |
| TableProvider NL-Sep (strongest observed semantic baseline) | 88.38% | — |

Compact's paired improvement over NL-Sep is 4.07 percentage points (individual 95% CI: 2.44–5.78 pp; differences calculated before rounding). Compact uses 5.84% fewer serialization tokens than FullPath and reconstructs all 300 tested intermediate record sets. These findings do not establish universal superiority, statistical equivalence or independent multi-rater validation.

See the [paper branch](https://github.com/hallymgitoslab/H-ROTS/tree/paper) for evidence, protocols and limitations.

## Research and citation

See the [research branch](https://github.com/hallymgitoslab/H-ROTS/tree/paper) for experimental protocols, quantitative results, citations and limitations. This library preserves the research core without algorithm changes. The original core comes from paper commit `39ab0685ccc71f6f08ff0f184ba703dec090eddb` (blob `ef5bbabbd1951d51cc86dc8d30077e597e06ef2b`). A formal bibliographic citation will be added when available.

## Development and release

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m pip install build twine
python -m build
python -m twine check dist/*
```

See [release guide](docs/releasing.md) for PyPI Trusted Publishing. Research-only experiment scripts are maintained on the paper branch and are not installed by the library.

## Project contributors

| GitHub | Role |
| --- | --- |
| [@hallymgitoslab](https://github.com/hallymgitoslab) | Lead Developer |
| [@hero707](https://github.com/hero707) | Project Support |
| [@Iamjunseok](https://github.com/Iamjunseok) | Development Support |
| [@waitinghm-creator](https://github.com/waitinghm-creator) | Development Support |

These are project contribution roles, not a declaration of manuscript authorship or author contributions.

## Acknowledgments
This research was supported by the ANCHOR program(Glocal University30) through the Gangwon ANCHOR Center, funded by the Ministry of Education(MOE) and the Gangwon State(G.S.),Republic of Korea.(2026-ANCHOR-10-009)

## License

Original H-ROTS software and documentation are licensed under [Apache-2.0](LICENSE). Third-party dependencies and datasets retain their respective licenses. Research data is not distributed in this package.
