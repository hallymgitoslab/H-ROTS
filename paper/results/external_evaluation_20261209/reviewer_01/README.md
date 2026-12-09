# External evaluation 01 (2026-12-09)

## Scope and protocol

External reviewer 01 (Reviewer A), as identified by the research owner, completed 150 blinded semantic judgments of model answers from the main Gemma 4 26B Compact/FullPath evaluation (WTQ, HiTab, RealHiTBench). This is a new external evaluation, separate from the earlier single-author validation. The reviewer compared the question, reference answer, and candidate answer; existing AI judgments were not supplied in the evaluation workbook. The original O/X labels have been preserved without reconciliation. O maps to 1 (correct); X maps to 0 (incorrect). No reasons were entered.

The submitted workbook was `H-ROTS_Blind_Reviewer_A_150.xlsx` (SHA-256: `67d4d370a320a725b6e998a1d1c5838018c516fbec2e56067ce7df25d5fb8897`). The [CSV](external_evaluation_01.csv) preserves its 150 evaluation rows and six columns, with English column names. All question/reference/candidate triples were verified against the frozen source and matching key; no submitted answers or labels were altered. The workbook binary itself is not included.

Source: [proposed_qa_with_structure.csv](../../../../results/v4/26b/paper_cpu/analysis/proposed_qa_with_structure.csv), Git blob `db4e37e741091d36bec36ef8beab078f9e060df6`. Source population: 7,132 responses, 2,229 unique question/reference/candidate triples. Sampling seed: 20261209, 150 unique triples for reviewer A, part of a three-reviewer partial-overlap design (50 shared, 100 reviewer-specific items per reviewer). No cross-reviewer agreement is reported until the other reviews are received. The reviewer's personal identity and credentials have not been independently verified here.

## Results

| Human / AI | AI correct | AI incorrect |
|---|---:|---:|
| Human correct | 120 | 0 |
| Human incorrect | 4 | 26 |

- Completed: 150/150; missing: 0.
- Human correct: 120/150 (80.00%); AI correct: 124/150 (82.67%).
- Agreement: 146/150 (97.33%).
- Cohen's kappa: 0.9122807017543861.
- Disagreements: 4. All original human labels retained.
- These are descriptive results for the sampled proposed-method answer triples, not a population-weighted estimate or validation of all baseline methods.

Do not distribute this completed review or its results to remaining reviewers before their independent evaluations are complete.
