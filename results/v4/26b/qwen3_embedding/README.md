# Qwen3-Embedding-0.6B / Gemma 4 26B results

15 conditions, 1,783 questions, 209 evaluated tables, five serialization methods, 8,915 responses. All responses have semantic labels: 7,697 historical exact-triple verdicts and 1,218 newly scored responses (974 unique triples; 696 deterministic clear cases, 278 question-aware ChatGPT review). This is exploratory, non-independent scoring, not human validation.

| Method | EM (%) | Semantic micro (%) |
|---|---:|---:|
| H-ROTS FullPath | 81.21 | 92.60 |
| H-ROTS Compact | 81.38 | 92.26 |
| Pandas CSV | 66.12 | 89.68 |
| LTEM | 77.73 | 88.33 |
| Table2Rules | 76.44 | 84.97 |

Paired table-cluster bootstrap stratified by dataset, 10,000 samples, seed 42. Individual 95% intervals are not multiplicity-adjusted. Against Pandas CSV: FullPath +2.92 pp (CI +1.00 to +4.99), Compact +2.58 pp (+0.56 to +4.73).

## Files
- semantic_rankings.csv: micro, dataset-macro, table-macro and subgroup scores.
- new_semantic_verdicts.csv: 974 new unique verdicts, reasons and source.
- semantic_bootstrap.csv: semantic pointwise bootstrap intervals.
- retriever_comparison_semantic.csv: BM25, BGE-M3 and Qwen3 comparison.
- condition_summary.csv, retrieval_summary.csv, paired_bootstrap.csv, retriever_comparison.csv: earlier EM, numeric and retrieval analyses.
- qa_parts/: lossless byte shards of qa_rescored.csv. They are not independently valid CSVs; multiline fields may cross boundaries. Concatenate in lexical order, with no inserted delimiters.

```sh
cat qa_parts/part-*.txt > qa_rescored.csv
sha256sum qa_rescored.csv
```

Expected SHA-256: 8681b0deef8513466483ead71e89e898353685290e7dbdd0085c226eff8341c3 (7,241,812 bytes; 8,915 records excluding header). Each uploaded data blob was verified against its local source Git blob SHA. The original binary archives and full retrieval contexts are retained separately, not included in this PR. Source archive SHA-256: a6732c27614bee24841ac00d82670c85990d2166e222cb1e5bb4f5c8fabe2e16. Semantic ZIP SHA-256: 4d43b0a163f0b8bff14a1c444a1894f9037385be8c1468debb2410db898e8496.

The embedding revision is 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3. The full cross-model experiment is still in progress; 31B and Qwen generator results are not included. Final cross-model context equality remains to be verified. Keep this private pending source-data rights review. No changes to experiment code or previous results.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../../../../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../../../../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
