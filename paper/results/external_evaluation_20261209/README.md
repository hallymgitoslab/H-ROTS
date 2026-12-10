# Non-author semantic evaluation — corrected B submission

Three non-author reviewers A, B and C each assessed 150 unique question/reference/candidate triples sampled from the frozen main Gemma 4 26B Compact/FullPath experiment (7,132 responses, 2,229 distinct triples, seed 20261209). Fifty cases were shared by all three reviewers; each had 100 additional distinct cases. There are 350 distinct triples and 450 rating occurrences.

The research owner reported an error in reviewer B's original workbook and supplied a corrected workbook. The questions and answers were unchanged; 23 ratings changed from 0 to 1. Both versions are preserved (initial snapshot: [c7591896](https://github.com/hallymgitoslab/H-ROTS/tree/c75918963950c5804e272eb9157cc966e953cf68/paper/results/external_evaluation_20261209)). Continued blinding during the correction was not independently established; the corrected results are a resubmission sensitivity analysis, not new independent evidence.

| Reviewer | H+A+ | H+A- | H-A+ | H-A- | Agreement | Cohen's kappa |
|---|---:|---:|---:|---:|---:|---:|
| [A](reviewer_01/README.md) | 120 | 0 | 4 | 26 | 97.33% | 0.9123 |
| [B (corrected)](reviewer_02/README.md) | 119 | 0 | 7 | 24 | 95.33% | 0.8447 |
| [C](reviewer_03/README.md) | 124 | 0 | 0 | 26 | 100.00% | 1.0000 |
| Total (corrected) | 363 | 0 | 11 | 76 | 97.56% | — |

H = human; A = AI; + = correct; - = incorrect. Corrected agreement: 439/450. No pooled kappa is reported.

## Shared 50 cases (corrected submission)

| Pair | Agreement | Cohen's kappa |
|---|---:|---:|
| A–B | 49/50 (98%) | 0.9493 |
| A–C | 47/50 (94%) | 0.8408 |
| B–C | 48/50 (96%) | 0.8906 |

Three-way unanimous agreement: 47/50 (94%). Counts of items by number of positive human votes (0,1,2,3): 11,2,1,36. Fleiss' kappa = 0.8942669172932329; mean observed pair agreement = 0.96; expected agreement = 0.621688888888889.

## Initial versus corrected results

| Metric | Initial | Corrected |
|---|---:|---:|
| Reviewer B agreement | 120/150 (80.00%) | 143/150 (95.33%) |
| Reviewer B Cohen's kappa | 0.5059 | 0.8447 |
| Non-author agreement | 416/450 (92.44%) | 439/450 (97.56%) |
| Main agreement including author (147/150) | 563/600 (93.83%) | 586/600 (97.67%) |
| Shared-case Fleiss' kappa | 0.6825 | 0.8943 |

Pooled counts are descriptive and include repeated items. The earlier author NL-Sep sample is a separate baseline check (144/150, kappa 0.9183). The samples do not establish absence of method-dependent bias. Neither the initial nor corrected judgments have been adjudicated.
