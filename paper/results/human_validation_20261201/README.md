# Blinded single-author semantic-label validation (2026-12-01)

The new 300-row audit preserves the submitted human labels and the original AI labels without reconciliation. The main 26B proposed-method sample was redrawn from the documented 2,229 unique question/reference/candidate combinations (7,132 responses) using seed 42 because the earlier sample file was unavailable. All 150 sampled identities were matched by six fields to stored labels in H-ROTS paper `results/v4/26b/paper_cpu/analysis/proposed_qa_with_structure.csv` (blob db4e37e741091d36bec36ef8beab078f9e060df6). The NL-Sep sample contains 30 unique identities per dataset (WTQ, HiTab, RealHiTBench, AIT-QA, HCT-QA), sampled using seed 42 from the provisional 5,775-label pool. Only question, reference and candidate were exposed during grading. No full-dataset labels or prior results were changed.

- Main: 147/150, 98.00%, kappa 0.9268.
- NL-Sep provisional: 143/150, 95.33%, kappa 0.9026.
- Previously reported external sample: 146/150, 97.33%, kappa 0.9453 (existing sample, not repeated here).
- Combined descriptive agreement: 436/450 = 96.89%; not a population-weighted estimate. No pooled kappa reported.

The new audit is in H-ROTS_Human_Review_300_Agreement.csv (SHA-256 bee6c28789e04225cde68285bca419d85126ca9a29eccfe75779ccdfe0aadba2). Run `python verify_agreement.py` to verify the two new cohorts. The earlier external results are included in summary.csv for context only. Single-author sample agreement is not independent multi-rater validation; NL-Sep remains provisional pending historical label alignment and paired semantic comparison. Human grading is not a new evaluation of all responses.
