# Non-author semantic evaluation — final submitted ratings

Three non-author evaluators A, B and C each assessed 150 question/reference/candidate triples from the main Gemma 4 26B Compact/FullPath experiment (7,132 responses, 2,229 unique triples; seed 20261209). Fifty cases were shared, with 100 reviewer-specific cases per evaluator: 350 distinct triples and 450 rating occurrences.

| Reviewer | H+A+ | H+A- | H-A+ | H-A- | Agreement | Cohen's kappa |
|---|---:|---:|---:|---:|---:|---:|
| [A](reviewer_01/README.md) | 120 | 0 | 4 | 26 | 97.33% | 0.9123 |
| [B](reviewer_02/README.md) | 119 | 0 | 7 | 24 | 95.33% | 0.8447 |
| [C](reviewer_03/README.md) | 124 | 0 | 0 | 26 | 100.00% | 1.0000 |
| Total | 363 | 0 | 11 | 76 | 97.56% | — |

H = human; A = AI; + = correct; - = incorrect. Non-author agreement: 439/450. Including the earlier author main sample (147/150, kappa 0.9268), main agreement: 586/600 (97.67%).

## Shared 50 cases

| Pair | Agreement | Cohen's kappa |
|---|---:|---:|
| A–B | 49/50 (98%) | 0.9493 |
| A–C | 47/50 (94%) | 0.8408 |
| B–C | 48/50 (96%) | 0.8906 |

Three-way unanimous agreement: 47/50 (94%). Fleiss' kappa: 0.8943. Positive-vote counts (0,1,2,3): 11,2,1,36. Aggregate rates are descriptive and include repeated items; no pooled kappa is reported. The author NL-Sep audit is separate (144/150, kappa 0.9183).

Reviewer B's final ratings were supplied after a reported workbook error. Twenty-three ratings changed; continued blinding during resubmission was not independently established. The initial submission and its statistics are preserved in [the original snapshot](https://github.com/hallymgitoslab/H-ROTS/tree/c75918963950c5804e272eb9157cc966e953cf68/paper/results/external_evaluation_20261209). No researcher-side reconciliation was performed. These samples do not establish equivalent scoring reliability for all methods.
