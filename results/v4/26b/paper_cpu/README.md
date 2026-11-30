# H-ROTS V4 26B CPU validation and statistical analysis

This private research snapshot records the CPU experiment and integrated statistical analyses supplied by the author. The existing parser, frozen benchmark, experiment scripts and previous leaderboard are unchanged. GPU-based ablation, 31B evaluation, cross-model generation and human scoring are not completed here.

## Results
- 300 source tables; 600/600 archived FullPath/Compact strings matched; 300/300 Compact record roundtrips; 0 parser errors and 0 empty outputs; all 14 paper example outputs matched.
- 13/300 fallback routes (4.33%); 9 outer branches; 739,979 FullPath versus 696,730 Compact tokens (o200k_base); 5.84% savings. Timing was measured concurrently with the running 31B experiment, and memory is peak Python allocation (tracemalloc), not process RSS.
- 7,132 proposed-method raw responses matched to their historical semantic verdicts. All-method group analysis uses table-level counts of 83,924 responses, 24 representations (23 complete), 209 evaluation tables.
- Stratified paired table bootstrap, 10,000 replicates, seed 42. Reported intervals are pointwise, not adjusted for multiple comparisons. Baseline table IDs and per-table response counts match; individual baseline QA identity cannot be independently checked from the aggregate archive.
- Compact semantic micro 91.36%; 95% CI 89.11–93.38%; difference from Pandas CSV +4.80 pp (95% CI +3.02 to +6.63 pp); from FullPath +0.14 pp (95% CI -0.56 to +0.84 pp).
- Ablation preflight: dynamic schema refresh disabled changes 3 tables; implicit TD inference disabled changes 97. These are output changes, not measured accuracy contributions. Changed evaluation targets do not bound corpus-wide retrieval effects.
- 150 blind sample hashes matched; no human labels were present. Keep the sample and private answer key separate from reviewers. The raw QA CSV contains historical AI verdicts; reviewers should not access it.

## Directory contents
- analysis/: full subgroup counts/accuracy, token/time/memory, changed-table lists, coverage, verified joined 7,132-response CSV.
- bootstrap/: full per-method confidence intervals and paired differences, metadata.
- cpu/: byte-verified selected original CPU summaries. The intrinsic summary's reproduction_verified=false is intentional: it was produced before connecting the archive. The separate v4_link summary records all 600 matches. The original coverage file precedes the semantic join.
- source_archives.json: source archive SHA-256 values and preservation status.
- Git blob hashes in verified_blobs.json record byte-level equality of committed CSVs and selected original summaries to their local source files.

## Preservation and limits
The source archives and some unexposed individual members (including all 600 serialization/hash rows and original baseline table-count files) are retained separately, not committed by this transfer. The GitHub connector accepts text, and binary archive transfer is unavailable. The 194 MiB paper_analysis.tar.gz is not duplicated here. The downloaded HROTS_CPU_final_analysis.zip includes the full integrated analysis and analysis scripts. Original archives are required to independently repeat all source-level checks. Historical semantic judgments are single-LLM verdicts, not independent human validation. Roundtrip guarantees apply to parsed records, not lossless preservation of the original HTML. Multiheader classification is a source-HTML proxy. Results are conditional on the evaluated tables and do not establish held-out generalization. Keep this private pending verification of upstream source-data rights.

For original audit code, see paper/ (PR #24). To reproduce the integrated analyses from the full research archive, use bootstrap/bootstrap.py and merge_paper_cpu.py in HROTS_CPU_final_analysis.zip. Do not use summary results as substitutes for raw evaluation inputs.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../../../../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../../../../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
