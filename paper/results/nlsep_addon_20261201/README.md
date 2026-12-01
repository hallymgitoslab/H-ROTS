# NL-Sep supplementary QA evaluation — 2026-12-01

The TableProvider NL-Sep pandas-adapter baseline was added to the previously restricted generator, retriever and external dataset/chunk-size comparisons. Generation is complete: 69 verified conditions, 24,575 logical QA responses. The original EM/numeric metric release is preserved below; provisional semantic accuracy is now supplied separately.

## Results (response-weighted micro aggregation within each scope)

| Scope | Conditions | Responses | EM (%) | Numeric match (%) | Recall@5 (%) | MRR@5 |
|---|---:|---:|---:|---:|---:|---:|
| aitqa_c128 | 9 | 4302 | 23.48 | 32.38 | 77.75 | 0.6006 |
| aitqa_c256 | 9 | 4302 | 27.41 | 37.61 | 78.59 | 0.6079 |
| aitqa_c512 | 9 | 4302 | 30.66 | 42.45 | 80.33 | 0.6222 |
| cross_model | 6 | 3566 | 64.86 | 75.86 | 96.69 | 0.9019 |
| embedding | 9 | 5349 | 67.69 | 80.00 | 97.98 | 0.9363 |
| hctqa_c128 | 9 | 918 | 40.52 | 41.83 | 95.10 | 0.8685 |
| hctqa_c256 | 9 | 918 | 57.19 | 59.15 | 96.73 | 0.8800 |
| hctqa_c512 | 9 | 918 | 68.85 | 70.81 | 97.39 | 0.8959 |

The cross_model scope contains 6 conditions (3 datasets, 2 retrievers, Qwen generator). The embedding scope contains 9 (3 datasets, Qwen3-Embedding, 3 generators). Each external dataset/chunk scope contains 9 (3 retrievers, 3 generators); chunk sizes 128/256/512 use overlaps 16/32/64, top-k 5. The same question is evaluated repeatedly across conditions. Retrieval scores are response-weighted here, not additional independent retrieval events. These results do not establish semantic equivalence or a comparative semantic ranking.

## Provenance and release files

- `conditions.csv`: 69 condition-level integer counts, reciprocal-rank sums, mean context tokens and parallel-prefill flags.
- `aggregate.csv`: 8 pooled scope summaries calculated from the integer counts and rank sums.
- `audit.json`: archived source identity, verification checks, metrics, code hashes and pending evaluation status.

The source archive is `nlsep_addon_final_20261201_075216.tar.gz`, SHA-256 `3597b1799804d051f8e33ec14a200f5b01230a1fb490f23d166e247787b7157c`. The archive audit checked verified markers and matched raw evaluation JSONL/CSV records. Before publication the archive hash and derived 24,575 response records were rechecked against all 69 condition-level counts, exact/numeric matches, retrieval hits and rank sums. The original archive, raw table content, question/reference/prediction text, caches and logs are retained outside this aggregate release. The server snapshot of the runner and port-wait/parallel-prefill patches is identified by hashes in audit.json; those snapshot files are not included in this release. Six-GPU parallel cache prefill was used for 15 conditions (7,170 responses); evaluation subsequently used the native evaluator. This records an execution scheduling change, not a change to the serializer or an independent test of bitwise GPU equivalence.

## Outstanding analysis

Provisional semantic evaluation is available; independent validation remains pending. The 24,575 response occurrences correspond to 5,775 unique six-field judge inputs (dataset, table_id, qid, question, reference_answer, candidate_answer); 18,800 repeated occurrences can reuse the same verdict. Reuse historical labels only under matching judge protocol and exact six-field identity. Do not infer semantic labels from EM/numeric scores. Paired table-cluster comparisons for the new semantic results and human review remain pending. With the previously documented 653 conditions and 304,987 responses, the cumulative experiment count is 722 conditions and 329,562 responses, with unchanged 5 datasets, 506 tables and 2,363 questions. Counts are logical QA responses, not independent questions or actual model calls.

## NL-Sep supplementary semantic accuracy (provisional)

TableProvider NL-Sep pandas-adapter only: 69 conditions, 24,575 response occurrences, 5,775 unique judge inputs. 16,196 occurrences judged correct (65.90% response-weighted micro accuracy). Rule/AI labels are provisional; historical judge protocol alignment, independent human review, and paired semantic comparisons are not complete.

`NL-Sep_semantic_conditions.csv` contains the condition-level counts. Full response-level label CSV is not included in this commit. Existing results are unchanged. No manuscript DOCX is included.
