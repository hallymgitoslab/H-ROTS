# Qwen3-Embedding-0.6B / Qwen3-30B-A3B semantic results

Source: author-supplied paper_embedding_results.tar(1).gz (SHA-256 in verdict_index.json).
15 complete conditions, 8,915 responses; 1,783 questions per method. Source contains 45 complete embedding conditions / 26,745 responses across the three generators. Earlier 26B and 31B semantic results are unchanged.

| Method | Semantic correct / 1783 | Semantic micro |
|---|---:|---:|
| H-ROTS FullPath | 1607 | 90.13% |
| H-ROTS Compact | 1604 | 89.96% |
| Pandas CSV | 1504 | 84.35% |
| Table2Rules | 1480 | 83.01% |
| LTEM | 1471 | 82.50% |

Total Qwen generator correct: 7,666/8,915. Reuse 7,915 responses (7,373 correct) by exact dataset, table ID, question ID, question, gold and prediction match to both existing embedding verdict archives. All 17,830 historical rows were read; 3,343 unique keys, zero contradictory historical labels, and prior per-method correct counts verified. Remaining 1,000 responses comprised 689 unique keys: 446 deterministic equality/clear mismatch (634 responses; 117 correct), 243 question-aware ChatGPT review (366 responses; 176 correct). Newly judged: 157 correct unique keys / 293 correct responses. No pending judgments.

Adjudication: equivalent wording, scalar numeric notation, units consistent with the source table, aliases and unambiguous explanations are accepted; contradictory answers, incomplete requested fields, wrong units/values, or ambiguous multiple answers are rejected. Reference-based single conversational AI adjudication, not independent human or external API validation. Selected retrieved contexts were checked for ambiguity; not all original HTML tables were independently inspected. No new bootstrap or significance claims. Historical judgments were reused as recorded, not independently relabeled.

Files:
- semantic_rankings.csv: per-method micro, dataset macro, and table macro scores.
- condition_summary.csv: 15 per-dataset conditions with exact, numeric and semantic counts.
- all_generators_rankings.csv: pooled results over three generators, 5,349 responses per method; repeated question/table identities are intentionally pooled.
- verdict_index.json: complete compact verdict index, one code per sorted unique six-field key; includes exact source and key SHA-256 and label provenance.
- reproduce.py: reconstruct all 8,915 scored QA records from the original author archive; tested locally against the uploaded archive and correct counts. No model calls.

Run with Python 3.11+:
```sh
python reproduce.py '/path/to/paper_embedding_results.tar(1).gz' --output qa_rescored.csv
```

The full scored QA CSV and new unique verdict CSV with review reasons are delivered separately in the local result ZIP. They are not duplicated as plain text in this commit. The complete per-unique label index is committed, not just aggregates. Keep private pending source data rights review. Parser, original experiment outputs, and paper unchanged.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../../../../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../../../../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
