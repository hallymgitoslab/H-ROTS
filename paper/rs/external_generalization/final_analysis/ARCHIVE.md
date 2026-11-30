# External generalization analysis archive

The response-level analysis is stored as 27 ordered byte-preserving text parts. They are fragments of a single UTF-8 BOM CSV, not independent CSVs. Restore it with:

```bash
python paper/rs/external_generalization/final_analysis/restore_responses.py
```

The restored CSV must contain 78,300 response rows, 18,886,280 bytes, and SHA-256 `96ea86793bb9b2bce073fdf41f19840221c5a62f371de3b40a1a3f9b69f3f7bf`.

Included: summary.csv, conditions.csv, retrievers.csv, chunk_stats.csv, paired_comparisons.csv, chunk_interaction.csv, new_verdicts.jsonl, blind_sample_150.csv, blind_sample_key.csv, README.txt, and the split response-level CSV. The original inference logs and binary ZIP are separate artifacts, not included in this analysis directory. AI semantic labels are provisional pending independent human evaluation. Do not share blind_sample_key.csv with the human evaluator before they finish.
