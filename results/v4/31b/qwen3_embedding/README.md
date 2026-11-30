# V4 Gemma 31B + Qwen3-Embedding-0.6B semantic results

15 conditions, 8,915 responses (1,783 per representation). WTQ 830, HiTab 919, RealHiTBench 34 direct lookup questions. Retrieval contexts match the corresponding 26B responses for all 8,915 records.

| Method | Exact match (%) | Semantic accuracy (%) |
|---|---:|---:|
| H-ROTS Compact | 79.87 | 94.62 |
| H-ROTS FullPath | 83.40 | 94.50 |
| Pandas CSV | 69.83 | 93.83 |
| LTEM | 80.03 | 90.41 |
| Table2Rules | 78.63 | 88.61 |

Point-estimate rankings are not evidence of significant superiority over CSV: paired table-cluster bootstrap 95% intervals for Compact minus CSV (+0.79 pp, -0.87 to +2.53) and FullPath minus CSV (+0.67 pp, -0.94 to +2.43) include zero. Intervals are pointwise, unadjusted, stratified by dataset, seed 42, 10,000 replicates.

Semantic adjudication: 8,419 reused exact question/gold/prediction triples; 156 new deterministic judgments; 340 new question-aware ChatGPT judgments. There are 344 new unique triples, 228 reviewed question-aware, and no pending labels. No independent human validation. Historical BM25/BGE comparisons with missing labels retain bounds.

## Reconstruct the original QA CSV

Run from this directory:

```sh
cat qa_parts/part-*.txt > qa_rescored.csv
sha256sum qa_rescored.csv
```

The nine parts are consecutive physical-line slices, not independent CSVs. The reconstructed file has 7,375,262 bytes, 8,915 data records and SHA-256 `fafb49d92546e9db38525868eb1f9886c3a8bc2e241d76568f6c5598391dfdc7`. All original text files and shards were checked against their local Git blob SHA-1 values before creating this commit.

Source archive `paper_embedding_31b_results.tar.gz` SHA-256: `680f69ad892e35c6408d91ab11e499da3c8d2f8c129ebf2b80b4bcf689a34158`.
Analysis archive `HROTS_embedding_31b_semantic_results.zip` SHA-256: `be61d0c1752ce78ba74c0f574d9ccebe4f21439811b07301a8466cf98f2cc7c6`.

Binary archives and full retrieval context payloads are not committed here. The scored QA includes context hashes and judgment provenance. See README.txt, config.json, embedding_manifest.json and verification.json for the original analysis metadata.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../../../../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../../../../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
