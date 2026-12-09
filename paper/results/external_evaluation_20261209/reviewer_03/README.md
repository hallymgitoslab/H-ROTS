# External evaluation 03 (Reviewer C)

## Scope and protocol

Reviewer C was identified by the research owner as a non-author evaluator. The reviewer completed 150 blinded judgments of model answers from the main Gemma 4 26B Compact/FullPath evaluation (WTQ, HiTab, RealHiTBench). The evaluator compared the question, reference answer and candidate answer without being supplied the existing AI labels. Original lowercase o/x judgments are preserved without reconciliation (o = correct, x = incorrect); no reasons were entered.

Submitted workbook: `H-ROTS_Blind_Reviewer_C_150 (1).xlsx` (SHA-256: `0dfc7bdcf881d505587c73e2b5a57caf55f3fd5a9fb886e81b728857bce2b1f1`). The [CSV](external_evaluation_03.csv) preserves its 150 evaluation rows and six columns with English headers. All question/reference/candidate triples were verified against the matching key and the frozen [source CSV](../../../../results/v4/26b/paper_cpu/analysis/proposed_qa_with_structure.csv), blob `db4e37e741091d36bec36ef8beab078f9e060df6`. The workbook binary itself is not included.

Sampling population: 7,132 responses and 2,229 unique question/reference/candidate triples; sampling seed 20261209; 50 shared and 100 reviewer-specific cases. Reviewer identity, credentials and independent conduct have not been independently verified here.

## Results

| Human / AI | AI correct | AI incorrect |
|---|---:|---:|
| Human correct | 124 | 0 |
| Human incorrect | 0 | 26 |

- Completed: 150/150; missing: 0.
- Human and AI correct: 124/150 (82.67%).
- Observed agreement: 150/150 (100%).
- Cohen's kappa: 1.0000.
- Disagreements: 0.
- These descriptive results apply to the sampled responses, not all methods or the entire evaluation population.

Three-rater Fleiss' kappa remains pending reviewer B. Do not disclose completed judgments or results to remaining evaluators before independent grading is complete.
