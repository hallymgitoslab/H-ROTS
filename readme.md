# H-ROTS

**Adaptive Structural Inference and Hierarchical Semantic Path Serialization of Complex Tables for Retrieval-Augmented Generation**

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
![Branch](https://img.shields.io/badge/branch-paper-informational)
![Preprocessing](https://img.shields.io/badge/preprocessing-deterministic-success)

H-ROTS is a deterministic, query-independent preprocessing framework for complex HTML tables in retrieval-augmented generation (RAG). It infers structural roles and resolves semantic context **before serialization and indexing**, rather than relying on the downstream language model to reconstruct table structure from retrieved fragments.

This is the research implementation and reproducibility branch accompanying the H-ROTS manuscript. The `main` branch is reserved for the production library and future PyPI distribution.

## Why H-ROTS?

A table value often has little meaning in isolation. Its interpretation depends on hierarchical column headers, row identifiers, merged cells, section labels, and units. Flat serialization and subsequent chunking can separate those attributes from their values.

H-ROTS constructs ordered intermediate semantic records from the HTML structure, then provides two textual representations of the same records:

- **FullPath:** explicitly serializes hierarchical semantic paths.
- **Compact:** factors adjacent shared path prefixes while preserving record boundaries, order, and supported values; includes a decoder for reconstructing the intermediate records.

Neither structural inference nor serialization requires model training, embeddings, or LLM calls. Retrieval and answer generation are separate downstream stages.

## Architecture

```mermaid
flowchart TD
    A["Complex HTML table"] --> B["Cell-origin tracking and span-aware grid"]
    B --> C["Adaptive structural and schema inference"]
    C --> D["Dynamic context integration"]
    D --> E["Ordered intermediate semantic records"]
    E --> F["FullPath serialization"]
    E --> G["Compact serialization"]
    G --> H["Compact decoder"]
    H -. "Record reconstruction" .-> E
    F --> I["Chunking and indexing"]
    G --> I
    I --> J["Retrieval and answer generation"]
```

### Core components

| Component | Purpose |
| --- | --- |
| Cell-origin tracking | Preserves original cell identity when interpreting rowspan and colspan. |
| Hierarchical header construction | Builds ordered header paths from explicit and inferred structures. |
| Adaptive structural inference | Selects appropriate parsing strategies for conventional, key-value, implicit TD-only and irregular tables. |
| Dynamic contextual integration | Handles supported section, unit and schema transitions within tables. |
| Semantic record normalization | Constructs ordered records shared by both serialization modes. |
| Compact prefix factoring | Reduces repeated path prefixes without merging or reordering records. |

The parser also handles nested tables, row-group context and explicit header references where supported. In ambiguous cases, conservative fallback strategies are used rather than assuming a complete schema.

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

## Experimental results

The following results are reported in the H-ROTS manuscript; they are not new runs performed by this README.

### Main comparison

The main evaluation comprises 300 tables and 1,783 direct-lookup questions across WTQ-derived, HiTab-derived and RealHiTBench-derived inputs, with 23 representations including the two H-ROTS modes.

| Representation | Semantic micro accuracy | Exact match |
| --- | ---: | ---: |
| **H-ROTS Compact** | **92.44%** | 79.35% |
| **H-ROTS FullPath** | 92.16% | **80.71%** |

Compact exceeds the strongest observed semantic baseline (TableProvider NL-Sep) by **4.07 percentage points** (individual 95% CI: 2.44–5.78 pp; approximate Holm-adjusted p = 0.0006). FullPath exceeds the same baseline by 3.79 pp. Baseline selection is post hoc; these are exploratory paired comparisons, not confirmatory superiority tests.

Compact reduces serialization tokens by **5.84%** relative to FullPath and reconstructs all 300 tested intermediate record sets. The results do not establish statistical equivalence or a universal accuracy advantage of Compact over FullPath.

### Full study scope

| Item | Count |
| --- | ---: |
| Datasets | 5 |
| Tables | 506 |
| Unique evaluation questions | 2,363 |
| Experimental conditions | 653 |
| QA response records | 304,987 |

The five collections are WTQ, HiTab, RealHiTBench, AIT-QA and HCT-QA (derived or selected evaluation subsets). Response records include repeated questions across experimental conditions; they are not independent samples or necessarily new inference calls.

With unchanged inference rules, Compact leads five of six external dataset–chunk-size combinations. CSV leads AIT-QA at the 512-token setting. A blinded single-author review of 150 external responses yields 97.33% agreement with AI-assisted labels (Cohen's kappa = 0.9453); this is not independent multi-rater validation.

### Structural reference evaluation

A supplementary post hoc HiTab reference-hierarchy analysis maps 10,520 eligible cells across 95 of 100 tables (10,520/11,072 eligible cells).

| Mapped-cell metric | Result |
| --- | ---: |
| Normalized value agreement | 100% |
| Reference column-path containment | 100% |
| Final reference row-path label coverage | 100% |
| Complete record-aware reference context coverage | 84.43% |

Coordinate-based reference association results:

| Metric | Explicit associations | Post hoc contextual decoder |
| --- | ---: | ---: |
| Micro precision | 99.56% | 99.67% |
| Micro recall | 65.66% | 88.59% |
| Micro F1 | 79.13% | 93.80% |
| Row-reference recall | 38.66% | 79.61% |
| Column-reference recall | 100% | 100% |

The contextual decoder uses original DOM evidence in addition to record context and is distinct from the explicit parser output. The 93.80% F1 must not be attributed to the standalone parser. These results measure agreement against the HiTab reference on the mapped subset, not independent ground truth or superiority over structural baselines. See the [structural evaluation protocol](experiments/structural_reference/README.md) for exclusions, definitions and recorded metrics.

## Reproducibility

Start with the research guides rather than treating every archived result as a fresh experiment.

| Resource | Description |
| --- | --- |
| [Dataset documentation](dataset/README.md) | Frozen inputs, provenance, evaluation scope and upstream rights. |
| [Paper reproduction protocol](experiments/PAPER_REPRODUCTION.md) | Baseline implementations, adapters and reproduction boundaries. |
| [Paper validation tools](paper/README.md) | CPU audits, bootstrap analysis, ablations and GPU replay. |
| [Structural reference evaluation](experiments/structural_reference/README.md) | Version-pinned HiTab reference and coordinate association analyses. |
| [Main evidence inventory](results/paper_complete_20261129/README.md) | Archived condition counts, selected QA evidence and original summaries for 383 conditions. |
| [External generalization artifacts](paper/rs/external_generalization/final_analysis/) | External evaluation summaries, paired comparisons and response parts. |
| [GPU semantic evaluation](paper/results/gpu_semantic_evaluation_20261129.md) | Recorded semantic evaluation report. |

### Local tests

```bash
python -m pip install beautifulsoup4 fastapi pydantic lxml
python -m unittest discover -s tests -v
```

Some evaluation tests and full experiment runners require additional dependencies or original experiment inputs. Consult the linked protocols before running them.

### Inspect archived evidence without model calls

```bash
cd results/paper_complete_20261129
python3 unpack_qa.py qa_evidence.json.xz > qa_evidence.jsonl
unzip cpu_and_original_summaries.zip -d source_evidence
```

The compressed QA archive covers 226,687 responses in 383 conditions; the external evaluation artifacts are separate. This checkout is not a complete archive of all original retrieval contexts, server logs, configurations or raw experiment files. Some historical checks require separately retained originals and matching hashes. Do not substitute new output for historical evidence or infer semantic judgments from exact-match scores.

### Repository structure

```text
H-ROTS/
├── html_table.py        # Core structural inference and serialization
├── main.py              # Research-era API wrapper
├── dataset/             # Frozen evaluation inputs and provenance
├── experiments/         # Baselines, retrieval and evaluation scripts
│   └── structural_reference/
├── paper/               # Paper-specific validation and analysis tools
│   ├── results/
│   └── rs/
├── results/             # Archived evidence and experiment summaries
├── tests/               # Regression tests and structural fixtures
└── LICENSE              # Apache License 2.0
```

## Limitations

- Evaluation primarily targets direct factual table lookup, not general table reasoning or arbitrary computation.
- Structural inference uses deterministic heuristics; ambiguous schemas, layout artifacts and missing row ancestors remain challenges.
- RealHiTBench informed structural rule development; external benchmarks are selected subsets rather than complete leaderboards.
- Dynamic header refresh did not demonstrate an aggregate accuracy benefit in the reported ablation; TD inference effects were concentrated in development-exposed RealHiTBench.
- Semantic labels are largely AI-assisted. Independent multi-rater validation and comparative structural association baselines remain open.
- Path-rich representations can cost more tokens than CSV; Compact reduces FullPath redundancy, not necessarily total system latency or memory.

## Citation

Manuscript: *H-ROTS: Adaptive Structural Inference and Hierarchical Semantic Path Serialization of Complex Tables for Retrieval-Augmented Generation*.

Research implementation: https://github.com/hallymgitoslab/H-ROTS/tree/paper

A formal bibliographic citation and DOI will be added when available. No publication or acceptance status is asserted here.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](LICENSE) (SPDX: Apache-2.0).

Third-party datasets, source tables, materials and dependencies retain their original licenses and applicable use and redistribution conditions. Apache-2.0 does not grant additional rights to those materials. Review the [dataset rights and attribution documentation](dataset/README.md) and applicable upstream terms before redistribution; public repository visibility does not itself establish redistribution permission.
