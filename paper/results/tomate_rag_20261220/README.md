# TOMATE / Tablextract supplementary RAG comparison (archive audit 2026-12-20)

This was initially an **aggregate-only release** of a previously executed experiment, not a new inference run or an evaluation of H-ROTS 0.1.4. The evaluated serializer is the public `tablextract` 1.4.5 implementation associated with TOMATE, invoked through `tablextract.tables` with the archived CSS compatibility patch and request cache disabled. The two experimental representations are `tomate_json` and `tomate_text`; their complete adapter source is not present in this upload. This evaluates extracted records with a common RAG pipeline, not an official TOMATE-native QA implementation or the original paper's independent extraction benchmark.

Reference: Roldán, Jiménez, Szekely and Corchuelo, *TOMATE: A heuristic-based approach to extract data from HTML tables*, Information Sciences 577 (2021), 49–68, https://doi.org/10.1016/j.ins.2021.04.087. Implementation: https://github.com/jcarlosroldan/tablextract.

## Verified coverage and settings

- 54 unique completed QA conditions = 3 datasets × 3 retrievers × 3 generators × 2 representations.
- 32,094 logical QA response occurrences (1,783 frozen questions per complete dataset sweep); 16,047 per representation. Separately, 14 retrieval-only verification records are present, not additional QA conditions.
- WTQ: 830 questions; HiTab: 919 questions; RealHiTBench: the fixed 34-lookup subset. These are the repository's frozen lookup QA inputs, not official full-dataset leaderboard scores. All 300 source tables were serialized per method according to the archived manifests.
- BM25, BGE-M3, Qwen3-Embedding-0.6B; Gemma4 26B and 31B, Qwen3 30B-A3B instruction model. Fixed 512-token chunks, overlap 64, top-k 5, context budget 4096, temperature 0. The manifests identify the tokenizer and implementation/serialization hashes. Semantic judging was disabled during original inference (`ai_judge: null`); see the separate retrospective [semantic evaluation](semantic/README.md).
- Each of the 32,094 raw QA records was checked against the frozen table/question ID, question text and reference answer. Condition counts, recorded exact/numeric judgments, retrieval hits, reciprocal ranks, first-hit discount and mean context tokens were recomputed and match both the corresponding `_verified.json` and consolidated summary rows. The archived per-response correctness labels were not independently re-adjudicated. Both consolidated failure lists are empty.

## Aggregate results

| Representation | EM micro (%) | EM dataset macro (%) | Numeric micro (%) | Numeric dataset macro (%) | Recall@5 micro (%) | MRR@5 micro |
|---|---:|---:|---:|---:|---:|---:|
| TOMATE JSON | 71.94 | 58.80 | 72.11 | 60.06 | 93.74 | 0.8832 |
| TOMATE Text | 74.34 | 60.19 | 74.41 | 60.87 | 94.95 | 0.9005 |

Micro weights response occurrences equally. Dataset macro averages condition-level accuracies equally across the balanced dataset/retriever/generator grid, so the small RealHiTBench subset is weighted as one dataset rather than by its question count.

The existing historical H-ROTS V4 condition-count file includes the matching 27 conditions per representation and records the same per-dataset response counts. A descriptive comparison is included in `comparison_em.csv`:

| Representation | EM micro (%) | EM dataset macro (%) |
|---|---:|---:|
| H-ROTS V4 Compact | 80.94 | 75.84 |
| H-ROTS V4 FullPath | 81.91 | 73.32 |
| TOMATE Text | 74.34 | 60.19 |
| TOMATE JSON | 71.94 | 58.80 |

Compact's dataset-macro EM is 15.65 percentage points above TOMATE Text on these archived grids. The historical comparison is an aggregate comparison, not a fresh paired significance test, not direct semantic correctness of the extracted tables, and not a claim of universal superiority. The original historical per-condition settings and independent semantic labels must be harmonized before stronger paired or Semantic Match claims. These 54 conditions are additional to the previously documented 722-condition inventory; the corresponding two-inventory sum is 776 conditions and 361,656 logical response occurrences, not independent questions or actual API calls. This addition does not attempt to update counts for other later studies.

## Files and provenance

- `condition_counts.csv`: 54 rows recalculated from archived `qa.jsonl`; exact/numeric and retrieval counts and rates, reciprocal rank, first-hit discount and token sums.
- `aggregate.csv`: pooled representation results and dataset-macro rates.
- `comparison_em.csv`: descriptive EM summary joined to the committed historical condition-count grid.
- `audit.json`: frozen dataset, source archive, verified attempts, serializer outputs, raw QA, retrieval context and manifest SHA-256 hashes; audited settings and coverage. The uploaded archive is 39,452,368 bytes (SHA-256 `9c9c28074facf4b229c947ca49a6c7179f70f7b328be1a32f8edace350500c65`).
- `audit_tomate.py`: standard-library audit script. With the original archive retained privately, reproduce the aggregate release without invoking an LLM:

```bash
python paper/results/tomate_rag_20261220/audit_tomate.py \
  --archive /path/to/tomate-rag-results.tar.gz \
  --dataset-dir dataset \
  --out-dir /tmp/tomate-audit \
  --historical-condition-counts results/paper_complete_20261129/condition_counts.csv
```

The original archive contains source-related question/reference/prediction and retrieval text and is retained separately, not included in this public aggregate release. The upload does not include semantic judge verdicts, serialized table bodies, the exact full serializer adapter source, or a complete historical execution environment; no such evidence is claimed. Respect the original dataset and dependency licenses in `dataset/README.md`. No third-party table text is redistributed by these derived CSVs.

## Retrospective semantic evaluation

The [complete semantic review](semantic/README.md) evaluates all 32,094 archived responses using unanimous exact historical verdict reuse plus direct conversational review of all remaining inputs. See that report for Micro/Macro scores, full coverage, judge provenance and limitations, and replay instructions.
