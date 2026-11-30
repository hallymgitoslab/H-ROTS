# GPU experiment semantic evaluation (2026-11-29)

## Scope and provenance
Inputs: `paper_gpu_results.tar.gz`, `v4_final_evaluation(1).zip`.
Local result bundle: `H-ROTS_GPU_의미정확도_평가결과.zip` (not committed in this PR).
Related runner: PR #26. No parser, runner, dataset or original response is modified.

54 additional conditions, 32,094 responses (Qwen 30 conditions/17,830; Gemma 26B ablation 24 conditions/14,264). The existing 7,132 Gemma 26B H-ROTS baseline responses are reused for paired comparisons and are not new responses. Each method has 3,566 responses, corresponding to 1,783 questions × 2 retrievers. RealHiTBench has 34 questions per retriever.

## Semantic judging
The existing V4 26B/31B judgment is reused only when dataset, table_id, qid, question, reference_answer, candidate_answer all match. 30,901 responses reused; 1,193 responses newly judged (714 unique combinations; 151 positive combinations, 354 positive responses); 0 missing judgments. New combinations were inspected by a conversational AI using question, reference and candidate without method/model labels or prior EM/Numeric labels. Equivalent units/notation and unambiguous explanatory answers are allowed; conflicting answers, different values and unclear answers are rejected. This is exploratory single-AI evaluation, not independent human adjudication or a new API judge run. The consistency between old and new judgments has not been independently validated. Individual rationales were not recorded. Not all source HTML tables were inspected.

## Qwen3-30B-A3B-Instruct-2507 Q4_K_M (5 methods)
| Method | Correct / 3566 | EM % | Numeric % | Semantic Micro % | Dataset Macro % | Table Macro % |
|---|---:|---:|---:|---:|---:|---:|
| Compact | 3175 | 83.03 | 83.20 | 89.04 | 85.46 | 87.50 |
| FullPath | 3168 | 82.78 | 82.98 | 88.84 | 80.61 | 85.99 |
| Table2Rules | 2936 | 76.95 | 77.15 | 82.33 | 75.83 | 80.03 |
| Pandas CSV | 2924 | 64.95 | 76.08 | 82.00 | 72.22 | 79.97 |
| LTEM | 2825 | 72.27 | 72.60 | 79.22 | 70.28 | 77.32 |

Compact vs Table2Rules semantic Micro: +6.70 percentage points (239/3566 more correct). Both proposed methods rank first/second on Micro and both Macro metrics within this restricted comparison.

| Dataset | Retriever | Compact | FullPath | Table2Rules | LTEM | Pandas CSV |
|---|---|---:|---:|---:|---:|---:|
| WTQ | BM25 | 87.23 (2) | 88.19 (1) | 85.54 | 74.46 | 82.17 |
| WTQ | BGE-M3 | 89.88 (1) | 89.16 (2) | 85.54 | 81.93 | 83.37 |
| HiTab | BM25 | 89.66 (1) | 89.34 (2) | 81.28 | 80.41 | 81.83 |
| HiTab | BGE-M3 | 90.10 (2) | 90.53 (1) | 79.11 | 81.94 | 83.03 |
| RealHiTBench | BM25 | 82.35 (1) | 67.65 (2) | 61.76 | 47.06 | 52.94 |
| RealHiTBench | BGE-M3 | 73.53 (1) | 58.82 (3) | 61.76 | 55.88 | 50.00 |

Ranks in parentheses are competition ranks among the 5 methods. At least one H-ROTS representation is first in 6/6 Qwen conditions. Together with the two Gemma evaluations, this is 17/18 conditions (post-hoc best of two representations; differing comparison sets). Gemma 31B WTQ BM25 is the exception. TP NL-Sep is absent from the Qwen comparison; this is not a claim of superiority over all 23 common methods in Qwen.

## Gemma 26B ablation
| Format | Variant | Correct / 3566 | Semantic Micro % | Dataset Macro % | Table Macro % |
|---|---|---:|---:|---:|---:|
| Compact | Original | 3258 | 91.36 | 85.60 | 89.43 |
| Compact | no_schema_refresh | 3262 | 91.48 | 85.68 | 89.57 |
| Compact | no_td_inference | 3237 | 90.77 | 74.36 | 86.25 |
| FullPath | Original | 3253 | 91.22 | 84.09 | 88.88 |
| FullPath | no_schema_refresh | 3261 | 91.45 | 84.25 | 89.11 |
| FullPath | no_td_inference | 3238 | 90.80 | 75.33 | 86.38 |

RealHiTBench semantic accuracy by format/retriever:
| Format | Retriever | Original % | TD removal % | Delta pp |
|---|---|---:|---:|---:|
| Compact | BM25 | 79.41 | 38.24 | -41.18 |
| Compact | BGE-M3 | 67.65 | 41.18 | -26.47 |
| FullPath | BM25 | 73.53 | 47.06 | -26.47 |
| FullPath | BGE-M3 | 64.71 | 38.24 | -26.47 |

RealHiTBench pooled over 2 formats × 2 retrievers: 97/136 → 56/136 (71.32% → 41.18%, -30.15 pp). Overall pooled semantic Micro: original 6511/7132; schema removal 6523/7132 (+0.17 pp); TD removal 6475/7132 (-0.50 pp). TD removal is a combined removal of several inference paths, not isolation of a single rule. Dynamic schema refresh does not demonstrate an accuracy benefit in this experiment. Dataset weighting dilutes the RealHiTBench effect in Micro. No new semantic bootstrap or independent human evaluation is claimed.

## Artifact inventory (local bundle)
- all_gpu_qa_rescored.csv: full 32,094 per-response labels and metadata
- new_direct_verdicts.csv: 714 newly judged combinations
- ablation_existing_baseline.csv: 7,132 existing baseline responses
- qwen_overall.csv, qwen_dataset.csv, qwen_condition.csv
- ablation_overall.csv, ablation_dataset.csv, ablation_condition.csv, ablation_paired_differences.csv
- reproduce.py, README_ko.txt

This PR records aggregate results and methodological limitations only; the local archive contains the per-response data and reproduction script.
