# V4 — Gemma4 26B Cell Lookup evaluation

**Status: interim, 26B only.** The 31B V4 generation and semantic assessment are not included.

## Scope

- 12 completed proposed-method conditions: FullPath and Compact × BM25 and BGE-M3 × WTQ, HiTab and RealHiTBench.
- 7,132 V4 proposed-method responses; 76,792 unchanged 26B baseline responses; 83,924 responses in the combined comparison.
- 24 representations, of which 23 cover all three datasets. TableProvider HTML has no WTQ result and is excluded from cross-dataset ranks.
- V3 is used only for the paired version comparison; V3 proposed-method responses are not included in the V4 leaderboard.
- Existing generation answers were not changed. Stored verdicts for identical question/reference/candidate triples were reused for 7,104 V4 responses; 25 newly observed unique triples (28 responses) were directly reviewed in ChatGPT, with four unique triples accepted. The previous verdicts have not been independently revalidated. This is exploratory single-LLM adjudication, not independent API-based evaluation.

## Results (%)

| Method | Exact Micro | Semantic Micro | Semantic Dataset Macro | Semantic Table Macro |
| --- | ---: | ---: | ---: | ---: |
| Compact V4 | 79.70 | 91.36 | 85.60 | 89.43 |
| FullPath V4 | 79.22 | 91.22 | 84.09 | 88.88 |

Both methods rank first or second on the three overall semantic aggregation metrics among the 23 fully covered representations.

## Files committed here

- overall_rankings.csv — 24 methods
- condition_rankings.csv — 142 model/retriever/dataset/method conditions (26B)
- dataset_rankings.csv — 71 dataset/method aggregates
- retriever_rankings.csv — 48 retriever/method aggregates
- v3_v4_comparison.csv — 20 paired-version aggregates
- new_llm_verdicts.csv — 25 newly reviewed unique triples and reasons

Micro weights every evaluated response equally. Dataset Macro averages the three dataset-level accuracies equally; Table Macro averages accuracy across the 209 evaluated tables equally. Competition ranks are used for ties. Numeric Match is the original evaluator's numeric score; Semantic Match is the recorded binary LLM verdict.

The committed summaries were reconstructed from CSV text and checked against the source, with numeric values compared to six decimal places and missing-value/format normalization. New verdict content matches the original CSV after BOM and record-line-ending normalization.

## Full archive (not committed)

The full original export `v4_26b_evaluation.zip` (792264 bytes; SHA-256 `97774ec335a6569d66b20da7f9527d83050d281791f31194f565d9ed57ddd670`) was delivered in the research conversation. It contains the additional full files `v4_all_qa_rescored.csv` (7,132 original responses and verdicts), `table_rankings.csv` (4,927 rows), and `table_condition_rankings.csv` (9,854 rows). These three large files and the archive are not committed here because the available file-transfer interface truncates large CSV previews and does not expose ZIP bytes to the repository writer. Upload the original ZIP or those files to complete the repository export. Do not treat the present folder as a complete raw-answer archive.

No parser or dataset changes are included in this results branch. No 31B V4 results have been inferred or estimated.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../../../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../../../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
