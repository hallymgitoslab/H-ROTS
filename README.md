# H-ROTS

**Structure-aware HTML table preprocessing for RAG and AI agents**

[![PyPI](https://img.shields.io/pypi/v/h-rots)](https://pypi.org/project/h-rots/)
[![Python](https://img.shields.io/pypi/pyversions/h-rots)](https://pypi.org/project/h-rots/)
[![Downloads](https://img.shields.io/pypi/dm/h-rots)](https://pypistats.org/packages/h-rots)
[![Library CI](https://github.com/hallymgitoslab/H-ROTS/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/hallymgitoslab/H-ROTS/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

Turn complex HTML tables into semantic records and retrieval-ready text **before chunking and indexing**. H-ROTS infers hierarchical headers, merged-cell relationships, row labels and supported contextual transitions using deterministic rules, without LLM calls, model training or a GPU.

*Adaptive Structural Inference and Hierarchical Semantic Path Serialization of Complex Tables for Retrieval-Augmented Generation*

[Quick start](#quick-start) · [RAG integration](#use-with-rag-and-langchain) · [CLI](#command-line-interface) · [Research](#research-and-benchmarks) · [API reference](docs/api.md)

## Why H-ROTS?

A value in a table is rarely meaningful on its own. Its meaning may depend on several column headers, a row-spanning label or a section heading. Conventional CSV or Markdown representations can leave those relationships implicit in the layout. Fixed-length text chunks may then separate a value from the header that explains it.

H-ROTS resolves supported structural relationships before serialization so retrieval systems can index text with more explicit context. It complements existing document loaders, embedding models, vector stores and language models; it is not a replacement for a RAG framework.

### Before and after

Consider a table with a merged year header:

<table>
  <thead>
    <tr><th colspan="2">2026</th></tr>
    <tr><th>Applications</th><th>Admissions</th></tr>
  </thead>
  <tbody><tr><td>120</td><td>40</td></tr></tbody>
</table>

A positional representation might look like this (illustrative, not the output of a particular Markdown library):

```text
2026
Applications | Admissions
120          | 40
```

The year is not repeated beside each value. H-ROTS associates the year and metric in semantic keys:

```text
2026.Applications: 120
2026.Admissions: 40
```

With **Compact**, the common prefix is shared within the record rather than repeated. Both modes represent the same inferred observation. The record can also be consumed directly as structured data:

```python
[{"2026.Applications": "120", "2026.Admissions": "40"}]
```

This is a small synthetic illustration. Real tables may have deeper hierarchies, multiple rows, nested tables and changing context.

## Installation

Requires Python 3.10 or newer.

```bash
pip install h-rots
```

Upgrade an existing installation:

```bash
python -m pip install --upgrade h-rots
```

For development versions, install directly from GitHub:

```bash
python -m pip install "h-rots @ git+https://github.com/hallymgitoslab/H-ROTS.git@main"
```

## Quick start

```python
from h_rots import parse, serialize, decode, convert

html = """
<table>
  <thead>
    <tr><th colspan="2">2026</th></tr>
    <tr><th>Applications</th><th>Admissions</th></tr>
  </thead>
  <tbody><tr><td>120</td><td>40</td></tr></tbody>
</table>
"""

# Infer the structure of the first HTML table.
records = parse(html)

# Explicit semantic paths.
print(serialize(records, mode="fullpath"))

# Share adjacent path prefixes.
compact = serialize(records, mode="compact")
print(compact)

# Recover the supported intermediate records.
assert decode(compact) == records

# Convenience conversion, including supported captions.
text = convert(html, mode="fullpath")
```

See [examples/basic.py](examples/basic.py) for a minimal script.

## What tables can it handle?

| Structure | Interpretation |
| --- | --- |
| Standard relational table | Map column labels to observation values |
| Multi-level column headers | Build hierarchical semantic paths |
| Row-spanning labels | Propagate applicable merged row context |
| Repeated key–value tables | Associate TH/TD key–value pairs |
| Sectioned key–value tables | Integrate supported section context |
| TD-only implicit schemas | Infer roles from structural and value evidence |
| Nested tables | Recursively construct nested records |

These are representative supported structures, not a guarantee of correct inference for every possible HTML layout. The rules also handle supported repeated headers, unit annotations and schema transitions.

## FullPath vs. Compact

| Mode | Design | When to start with it |
| --- | --- | --- |
| FullPath | Explicit complete keys for each inferred attribute | When independently interpretable text is important |
| Compact | Share adjacent path prefixes within each record | When repeated hierarchical labels increase indexing length |
| Records | Ordered Python dictionaries, possibly with nested values | When integrating custom chunking, metadata or data processing |

FullPath and Compact operate on the same intermediate records. Compact is reversible at the supported record level; it does not reconstruct original HTML, styling or physical layout. Token savings depend on the input and tokenizer. Arbitrary chunk boundaries can still separate a Compact prefix from its values.

## Use with RAG and LangChain

### Framework-independent pipeline

```mermaid
flowchart LR
    A[HTML tables] --> B[H-ROTS structure inference]
    B --> C[Semantic records]
    C --> D[FullPath or Compact]
    D --> E[Chunking and indexing]
    E --> F[Retrieval]
    F --> G[LLM or agent]
```

H-ROTS runs on the ingestion side, not on each query. No changes to your embedding model or generator are required.

### LangChain example

Use the public H-ROTS API with LangChain's existing Document interface. This is an illustrative integration recipe, not an official LangChain integration package.

```bash
pip install h-rots langchain-core
```

```python
from pathlib import Path
from h_rots import parse, serialize
from langchain_core.documents import Document

html = Path("table.html").read_text(encoding="utf-8")
records = parse(html)

documents = [
    Document(
        page_content=serialize([record], mode="fullpath"),
        metadata={"source": "table.html", "record_index": index},
    )
    for index, record in enumerate(records)
]

# Pass documents to your existing embedding / vector store pipeline.
# For example: vector_store.add_documents(documents)
```

This recipe keeps inferred observation boundaries intact when creating documents. Very large records may still require additional splitting. Add source, caption or section metadata from your document pipeline when available. Record-wise indexing is an example integration strategy, not the fixed-length chunking protocol evaluated in the research experiments.

For an AI agent, the same text or Python records can be returned from an HTML table processing tool. H-ROTS does not require a particular agent framework.

### Multiple tables in a web page

The primary parse and convert APIs process the first table. To render multiple top-level tables using the existing research convenience function:

```python
from pathlib import Path
from h_rots import html_tables_to_markdown_text

page = Path("page.html").read_text(encoding="utf-8")
text = html_tables_to_markdown_text(page)
```

This function uses the research FullPath rendering behavior. The name is retained for compatibility.

## Command-line interface

```bash
h-rots table.html --mode fullpath
h-rots table.html --mode compact -o table.compact.txt
h-rots table.compact.txt --mode decode -o records.json
h-rots table.html --mode json
python -m h_rots table.html --mode fullpath
h-rots --version
```

Use a hyphen or omit the input path to read UTF-8 from stdin. CLI Compact mode serializes intermediate records without a caption for direct decoding.

## Public API

| Function | Purpose |
| --- | --- |
| `parse(html)` | Parse the first table into semantic records; return an empty list if no table exists |
| `serialize(records, mode="fullpath")` | Serialize records using FullPath or Compact |
| `decode(text)` | Reconstruct supported records from Compact text |
| `convert(html, mode="fullpath")` | Convert the first table into text, including supported captions |
| `html_tables_to_markdown_text(html)` | Render multiple top-level tables with the research FullPath convenience function |

For reversible serialization, use `decode(serialize(records, mode="compact"))`, rather than decoding caption-bearing convenience output.

See the [API reference](docs/api.md) for details and research compatibility functions.

## Research and benchmarks

Preliminary research results from the manuscript draft (not yet peer reviewed):

| Metric | Result |
| --- | ---: |
| Compact semantic micro accuracy | 92.44% |
| FullPath semantic micro accuracy | 92.16% |
| Compact gain over the strongest observed semantic baseline | +4.07 percentage points |
| Compact token reduction relative to FullPath | 5.84% |
| Supported record round trips | 300/300 |

These figures refer to the main direct-lookup QA study on 300 indexed tables and 1,783 questions, comparing 23 representations (21 baselines and two H-ROTS modes). The strongest observed baseline was selected post hoc; the results do not imply superiority on every dataset, task or RAG pipeline. The overall study covers five datasets, 506 indexed tables and 2,363 unique questions.

The [paper branch](https://github.com/hallymgitoslab/H-ROTS/tree/paper) contains research implementation, experimental protocols, results and limitations. This `main` branch focuses on the lightweight library and public API. The original core comes from paper commit `39ab0685ccc71f6f08ff0f184ba703dec090eddb` (blob `ef5bbabbd1951d51cc86dc8d30077e597e06ef2b`). A formal bibliographic citation will be added when available.

## Scope and limitations

- H-ROTS is an early-stage, deterministic HTML table preprocessing library, not an OCR engine or a general document parser.
- Heuristic inference can be ambiguous, especially in irregular or previously unseen layouts. Output should be validated for critical applications.
- The framework does not implement retrieval, embeddings, answer generation or arithmetic reasoning. The reported QA evaluation focuses on direct cell lookup.
- Compact supports reconstruction of intermediate records, not lossless reconstruction of the source HTML.
- Process untrusted HTML with appropriate input size and resource limits in your application.

## Development and contributions

Bug reports, unusual table examples and integration feedback are welcome. When reporting incorrect inference, include a minimal, non-sensitive HTML example, the expected semantic relationship, actual output and package version.

[Open an issue](https://github.com/hallymgitoslab/H-ROTS/issues) · [Research branch](https://github.com/hallymgitoslab/H-ROTS/tree/paper)

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m pip install build twine
python -m build
python -m twine check dist/*
```

See the [release guide](docs/releasing.md) for PyPI Trusted Publishing.

## Contributors

| GitHub | Role |
| --- | --- |
| [@hallymgitoslab](https://github.com/hallymgitoslab) | Developer |
| [@Iamjunseok](https://github.com/Iamjunseok) | Development Support |
| [@waitinghm-creator](https://github.com/waitinghm-creator) | Development Support |
| [@hero707](https://github.com/hero707) | Technical Advisor / Project Support |

## Acknowledgments

This research was supported by the ANCHOR program(Glocal University30) through the Gangwon ANCHOR Center, funded by the Ministry of Education(MOE) and the Gangwon State(G.S.),Republic of Korea.(2026-ANCHOR-10-009)

## License

Original H-ROTS software and documentation are licensed under [Apache-2.0](LICENSE). Third-party dependencies and datasets retain their respective licenses. Research data is not distributed in this package.
