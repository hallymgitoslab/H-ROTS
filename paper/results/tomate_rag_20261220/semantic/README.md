# TOMATE semantic accuracy: full archived QA review (2026-12-20)

This is a retrospective semantic evaluation of the 54 verified RAG conditions in
the parent TOMATE archive audit. No new inference or preprocessing was run.
Archive: `tomate-rag-results.tar.gz`, SHA-256
`9c9c28074facf4b229c947ca49a6c7179f70f7b328be1a32f8edace350500c65`.

## Method and full coverage

Follow the six-field identity and conservative reference-answer judgment used in
[GPU semantic evaluation](../../gpu_semantic_evaluation_20261129.md).
The key is the exact tuple (dataset, table ID, question ID, question, reference
answer, candidate answer), with dataset/ID strings as stored in the archived QA.
No case-folding, numeric normalization, or fuzzy identity substitution is used.
Existing V4 26B/31B verdicts, the V4 CPU structural analysis, the Qwen embedding
verdict index (reconstructed and checked against its key inventory SHA-256),
and the NL-Sep direct review are eligible for reuse. All matching prior verdicts
must agree. A conflict triggers a new review.

Of 32,094 response occurrences, 28,650 (2,626 unique inputs) had unanimous
historical exact keys. All remaining 3,444 occurrences (1,296 unique inputs,
including 10 conflicting historical keys) were newly reviewed directly in the
GPT-6.2 conversational session. The newly reviewed inputs were presented as the
question, reference and candidate only, without retriever, method, generator,
EM, or numeric-match scores. Equivalent values/units/notation and unambiguous
explanatory answers are allowed; missing, wrong, incomplete, or ambiguous
answers are counted as incorrect. No automatic correctness rule was used to
assign new verdicts. Reason codes record the selected decision basis, with
additional notes for selected nuanced cases. The 177 newly correct unique
inputs account for 513 newly correct response occurrences. No inputs remain
unjudged.

This is a mixed-provenance semantic result, not an all-new independent GPT judge
run. The requested judge is GPT-6.2 Sol High; this conversational GPT-6.2
session does not expose an independently verifiable Sol variant/reasoning-effort
identifier or an API execution manifest. Historical labels retain their original
provenance, including 412 response occurrences with explicitly deterministic
prior labels as the selected reuse source. Other historical labels may themselves
have been reused and their original model is not necessarily identifiable.
The direct assessment is single-judge and reference-based; original tables
were not independently adjudicated; no inter-rater agreement is claimed.
The category-level rationales are not distinct free-form explanations for
every row. The label replay is deterministic; fresh language-model judgment
is not guaranteed to reproduce these labels.

## Results (percent)

| Method | Correct / n | Semantic Micro | Dataset Macro | Table Macro |
|---|---:|---:|---:|---:|
| TOMATE JSON | 12,746 / 16,047 | 79.43 | 67.59 | 76.75 |
| TOMATE Text | 13,048 / 16,047 | 81.31 | 67.50 | 77.56 |

Micro = correct response occurrences / all occurrences. Dataset Macro = equal
weight for each of the three dataset-level accuracies (within a method,
each dataset has the same 9 model/retriever conditions).
Table Macro = equal weight for each distinct (dataset, table ID) accuracy,
pooling its QA occurrences across the selected settings. Per-condition scores,
per-model/retriever results, dataset results, overall pooled scores, and
provenance counts are provided separately. This is not a new paired
significance test or a claim of a uniform GPT-6.2 High comparison against
historical H-ROTS scores.

## Artifacts and replay

- `direct_verdicts.csv`: full 1,296 directly reviewed unique input hashes,
  binary labels, decision categories and rationales, occurrence counts, and
  historical conflict flags. Each hash is SHA-256 of the compact UTF-8 JSON
  array of the six exact key fields.
- `semantic_aggregate.csv`, `semantic_conditions.csv`,
  `semantic_by_model_retriever.csv`, `semantic_by_dataset.csv`,
  `semantic_overall.csv`: complete result tables.
- `semantic_provenance.csv`: disjoint selected provenance counts, so mixed
  historical/direct labels are not misrepresented.
- `semantic_audit.json`: coverage, counts, archive and label hashes.
- `reproduce.py`: verify the original archive and QA member hashes, rebuild
  the historical lookup, reject conflicting/unmatched cache keys, reconstruct
  the full 3,922-key verdict ledger and all scores from the saved direct labels.

From the repository root at this commit:

```bash
python paper/results/tomate_rag_20261220/semantic/reproduce.py \
  --archive /path/to/tomate-rag-results.tar.gz \
  --out /tmp/tomate-semantic-reproduced
```

The private source archive is required for reproduction; raw third-party
questions, references, predictions, and retrieved table content are not
redistributed in this addition. The script does not call a judge or a paid
API. It verifies the full input identity coverage and reconstructs the ledger
used for reproducible aggregation.

## Descriptive matched-embedding comparison

The saved H-ROTS embedding experiment and TOMATE share the three generators,
three lookup datasets, and Qwen3-Embedding-0.6B retriever (5,349 responses per
method). The matched-scope aggregate is
`semantic_matched_embedding_comparison.csv`. Historical H-ROTS semantic
rankings are used as recorded, not freshly rejudged:

| Method | Semantic Micro % | Dataset Macro % |
|---|---:|---:|
| H-ROTS FullPath | 92.41 | 83.82 |
| H-ROTS Compact | 92.28 | 88.12 |
| TOMATE Text | 81.66 | 67.78 |
| TOMATE JSON | 80.63 | 68.01 |

These are descriptive mixed-provenance scores (not a new homogeneous-judge
experiment). The comparison is restricted to the embedding scope, not all
three retrievers.
