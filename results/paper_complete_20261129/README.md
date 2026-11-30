# H-ROTS paper evidence inventory (2026-11-29)

This branch consolidates previously separate result branches without changing the parser, experiment code or existing results. Keep private pending data-rights review.

## Verified source response counts

| Experiment | Conditions | Responses |
|---|---:|---:|
| Gemma 26B/31B baseline (unchanged) | 260 | 153584 |
| Gemma 26B/31B V4 proposed | 24 | 14264 |
| Qwen cross-model | 30 | 17830 |
| Gemma 26B ablation | 24 | 14264 |
| Paper total | 338 | 199942 |
| Additional Qwen3 embedding (3 generators) | 45 | 26745 |
| Combined | 383 | 226687 |

condition_counts.csv is newly generated directly from the uploaded original QA JSONL records; it includes response count, EM correct count, numeric correct count, retrieval hits and reciprocal rank sum per condition. The source SHA-256 of the CSV is 5027ea123045e054fb0de95f1ba8fd2ba09decbd8879c28a27526f06eab52755 (Git blob 50e4e35a3aa7e8e12bb120e9711bbfb2bbbef53d). The CSV contains 383 data rows. Rates are derived by dividing counts/sums by responses. No semantic scores are inferred from EM or Numeric.

Sources: paper_results.tar.gz (baseline only, excluding V3), paper_results_v4_final.tar(1).gz (24 complete V4 QA conditions), paper_gpu_results.tar(2).gz (54 additional GPU conditions), paper_embedding_results.tar.gz (45 additional embedding conditions). The two GPU archives are byte-identical (SHA-256 4ea497b6c485fbc93fb7159cbd8fb2da49c3ea3912ad3c3853923ba9e6bed37c). The full embedding archive supplies all 26B, 31B and Qwen generation conditions; the separate truncated 31B archive is not used. Four partial 31B V4 attempts of 123, 119, 120 and 122 responses are excluded; their complete replacements are included. All complete QA files were parsed and counted, with expected 830 WTQ, 919 HiTab and 34 RealHiTBench responses per condition.

## Consolidated existing results
- results/v4/26b/qwen3_embedding/ (unchanged tree from results/qwen3-embedding-26b-semantic)
- results/v4/31b/qwen3_embedding/ (unchanged tree from results/qwen3-embedding-31b-semantic)
- paper/results/gpu_semantic_evaluation_20261129.md (unchanged blob from paper/gpu-semantic-evaluation-20261129)

## Per-response evidence and original artifacts

- `qa_evidence.json.xz`: lossless dictionary-encoded projection of selected original QA fields for all 226,687 responses across 383 complete conditions. Contains 1,783 unique question/reference identities and 5,293 distinct model predictions. It preserves original question, reference answer, candidate answer, model, retrieval/serialization condition, repeat, EM/Numeric labels, retrieval hit/rank/MRR/DCG, context token counts and prompt/completion token counts. It excludes full retrieval payloads, cache keys, individual retrieval timings and semantic verdicts. Original answer values are not changed. Git blob SHA-1: 9b5d152e355cf8f7fa4e16121b4777a5e9763144.
- `cpu_and_original_summaries.zip`: 33 byte-preserved source artifacts and provenance manifest, including intrinsic serializations, per-table CPU metrics, all 600 serialization hash comparisons, ablation changed-table outputs, original baseline/V4/GPU/embedding summary/macro/retrieval CSVs and original ablation paired EM CSV. Older CPU QA/bootstrap outputs are original intermediate outputs, not replacements for the final semantic analyses. The archive includes `source_manifest.json` with the original archive SHA-256 values and individual QA-member SHA-256 and response counts. ZIP SHA-256: abf9b6d6282fd96444e7749fbdd5d17187885e04f4270026d920ea7a80bbc153; Git blob SHA-1: 7ff540b75077e1e00ddff2a2be98a1f74dcd7447.
- `unpack_qa.py`: restore selected QA records as JSONL using standard-library Python; no model or external service is called.

```bash
cd results/paper_complete_20261129
python3 unpack_qa.py qa_evidence.json.xz > qa_evidence.jsonl
unzip cpu_and_original_summaries.zip -d source_evidence
```

## Remaining limitations
The original compressed source archives, full retrieval contexts/chunks, logs, and all unselected per-response fields are not included. Preserve the original files separately; the source-member hashes make later verification possible. Private blind-review keys were intentionally not published in this PR. No semantic scores are inferred from EM/Numeric. The original uploads lack complete combined 26B/31B semantic adjudication, newly judged GPU triples, final semantic bootstrap and Holm correction outputs; existing branch-level semantic reports and 26B/31B embedding verdicts are retained exactly. The source artifacts do not demonstrate independent human validation. Do not treat this commit as a complete reproduction archive.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
