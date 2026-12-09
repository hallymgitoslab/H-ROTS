# Completed non-author semantic evaluation

Three non-author reviewers A, B and C each assessed 150 unique question/reference/candidate triples sampled from the frozen main Gemma 4 26B Compact/FullPath experiment (7,132 responses, 2,229 distinct triples, seed 20261209). Fifty cases were shared by all three reviewers; each had 100 additional distinct cases. There are 350 distinct triples and 450 rating occurrences. All submitted ratings are preserved, including disagreements.

| Reviewer | H+A+ | H+A- | H-A+ | H-A- | Agreement | Cohen's kappa |
|---|---:|---:|---:|---:|---:|---:|
| [A](reviewer_01/README.md) | 120 | 0 | 4 | 26 | 97.33% | 0.9123 |
| [B](reviewer_02/README.md) | 96 | 0 | 30 | 24 | 80.00% | 0.5059 |
| [C](reviewer_03/README.md) | 124 | 0 | 0 | 26 | 100.00% | 1.0000 |
| Total | 340 | 0 | 34 | 76 | 92.44% | — |

H = human; A = AI; + = correct; - = incorrect. Agreement: 416/450. No pooled kappa is reported.

## Shared 50 cases

| Pair | Agreement | Cohen's kappa |
|---|---:|---:|
| A–B | 42/50 (84%) | 0.6491 |
| A–C | 47/50 (94%) | 0.8408 |
| B–C | 41/50 (82%) | 0.5946 |

Three-way unanimous agreement: 40/50 (80%). Counts of items by number of positive human votes (0,1,2,3): 11,2,8,29. Fleiss' kappa = 0.6825396825396827; mean observed pair agreement = 0.8666666666666667; expected agreement = 0.58.

The earlier author main sample (147/150, kappa 0.9268) can be reported separately; combined main agreement is 563/600 (93.83%), a descriptive count including repeated items. The earlier author NL-Sep sample is a separate baseline check (144/150, kappa 0.9183). The samples do not establish absence of method-dependent bias. The lower agreement of reviewer B is reported without excluding or altering ratings. Differences in judgment cannot be attributed to a specific cause without further evidence.
