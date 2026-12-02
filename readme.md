# H-ROTS

**Adaptive Structural Inference and Hierarchical Semantic Path Serialization of Complex Tables for Retrieval-Augmented Generation**

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
![Branch](https://img.shields.io/badge/branch-paper-informational)
![Preprocessing](https://img.shields.io/badge/preprocessing-deterministic-success)

H-ROTS is a deterministic, query-independent preprocessing framework for complex HTML tables in retrieval-augmented generation (RAG). It infers structural roles and resolves semantic context **before serialization and indexing**, rather than relying on the downstream language model to reconstruct table structure from retrieved fragments.

This is the research implementation and reproducibility branch accompanying the H-ROTS manuscript. The [`main` branch](https://github.com/hallymgitoslab/H-ROTS/tree/main) contains the lightweight production-oriented Python library and CLI.

## Why H-ROTS?

A table value often has little meaning in isolation. Its interpretation depends on hierarchical column headers, row identifiers, merged cells, section labels, and units. Flat serialization and subsequent chunking can separate those attributes from their values.

H-ROTS constructs ordered intermediate semantic records from the HTML structure, then provides two textual representations of the same records:

- **FullPath:** explicitly serializes hierarchical semantic paths.
- **Compact:** factors adjacent shared path prefixes while preserving record boundaries, order, and supported values; includes a decoder for reconstructing the intermediate records.

Neither structural inference nor serialization requires model training, embeddings, or LLM calls. Retrieval and answer generation are separate downstream stages.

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
| TableProvider NL-Sep | 88.38% | — |

Compact exceeds the strongest observed semantic baseline (TableProvider NL-Sep) by **4.07 percentage points** (individual 95% CI: 2.44–5.78 pp; approximate Holm-adjusted p = 0.0006). FullPath exceeds the same baseline by 3.79 pp. Baseline selection is post hoc; these are exploratory paired comparisons, not confirmatory superiority tests.

Compact reduces serialization tokens by **5.84%** relative to FullPath and reconstructs all 300 tested intermediate record sets. The results do not establish statistical equivalence or a universal accuracy advantage of Compact over FullPath.

### Full study scope

| Item | Count |
| --- | ---: |
| Datasets | 5 |
| Tables | 506 |
| Unique evaluation questions | 2,363 |
| Experimental conditions | 722 |
| QA response records | 329,562 |

The five collections are WTQ, HiTab, RealHiTBench, AIT-QA and HCT-QA (derived or selected evaluation subsets). Response records include repeated questions across experimental conditions; they are not independent samples or necessarily new inference calls.

With unchanged inference rules, Compact leads five of six external dataset–chunk-size combinations among the six compared representations. CSV leads AIT-QA at the 512-token setting. On HCT-QA, Compact exceeds CSV by up to 12.85 percentage points.

### Supplementary NL-Sep evaluation

The previous inventory (653 conditions, 304,987 responses) is extended by 69 conditions and 24,575 NL-Sep response occurrences. These correspond to 5,775 unique six-field judge inputs. The direct conversational LLM judgment archive reports 14,811 correct occurrences (60.27%); 1,406 uncertain occurrences are counted as incorrect. The earlier provisional 65.90% label set is retained as historical evidence and is not the final direct-judgment score. No deterministic API replay or independent inter-judge validation is claimed.

See the [supplementary evaluation inventory](paper/results/nlsep_addon_20261201/README.md) and [direct judgment audit](paper/results/nlsep_addon_20261201/llm_direct/NL-Sep_LLM_audit.json).

### Human agreement audit

Blinded single-author scoring is documented for a main proposed-method cohort (147/150, 98.00%, kappa 0.9268), an NL-Sep **provisional-label** cohort (143/150, 95.33%, kappa 0.9026), and an earlier external cohort (146/150, 97.33%, kappa 0.9453). Combined descriptive agreement is 436/450 (96.89%); it is not a population-weighted estimate. The provisional-label cohort does not independently validate the later direct-judgment labels. See the [human validation archive](paper/results/human_validation_20261201/README.md).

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
| [NL-Sep supplementary evaluation](paper/results/nlsep_addon_20261201/) | 69 additional conditions and 24,575 response occurrences; historical and direct-judgment evidence. |
| [Human agreement audit](paper/results/human_validation_20261201/) | Blinded single-author sample agreement and verification scripts. |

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

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](LICENSE) (SPDX: Apache-2.0).

Third-party datasets, source tables, materials and dependencies retain their original licenses and applicable use and redistribution conditions. Apache-2.0 does not grant additional rights to those materials. Review the [dataset rights and attribution documentation](dataset/README.md) and applicable upstream terms before redistribution; public repository visibility does not itself establish redistribution permission.
