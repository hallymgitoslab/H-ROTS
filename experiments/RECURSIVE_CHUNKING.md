# Public recursive text splitting (frozen-output evaluation)

This is a sensitivity-analysis track, not a new table parser or a
paper-native reproduction. The historical fixed-token algorithm remains
available as the default. All methods use the same public LangChain API:
https://reference.langchain.com/python/langchain-text-splitters/character/RecursiveCharacterTextSplitter

The sole splitter input is the exact hash-verified frozen serialization
for each method. No HTML parsing, Grid, proposed parser, custom separator
selection, header reinsertion, semantic normalization or method-specific
record handling occurs. The existing shared title prefix is added after
splitting, exactly as in fixed mode. The public recursive splitter's default
separators apply equally to CSV, HTML, JSON, Markdown and Proposed; long
records may be split. The 512-token body target and 64-token overlap are
configured in cl100k_base; actual overlap depends on separator boundaries.
The library version and settings are recorded in the evaluation manifest.
The proposed implementation is lazy-loaded only by legacy rendering paths,
not the frozen evaluator. This track does not guarantee intact headers.

Use the existing environment and record the installed splitter version:
```bash
.upstream-env/venv/bin/python -m pip show langchain-text-splitters
# If absent, install a version compatible with the existing LangChain environment.
.upstream-env/venv/bin/python -m pip install langchain-text-splitters
.upstream-env/venv/bin/python -m unittest discover -s tests -p test_evaluate_upstream_outputs.py
```

Retrieval-only preflight (use the actual serialization_path from
preprocessed/summary.json if it differs):

```bash
RUN=experiment_20261126_041724
.upstream-env/venv/bin/python experiments/evaluate_upstream_outputs.py \
  --dataset dataset/wtq.json \
  --serializations "$RUN/preprocessed/wtq/pandas_csv" \
  --out-dir "$RUN/recursive_bm25/wtq/pandas_csv" \
  --retrieval bm25 --chunking recursive --chunk-tokens 512 \
  --chunk-overlap 64 --top-k 5 --context-budget 4096 \
  --qa-mode skip --judge-mode off
```

Local runner (same existing source, models and GPU requirements; use a new
output directory and the same model options as the historical fixed run):

```bash
python experiments/run_local_table_rag.py \
  --source experiment_20261126_041724 \
  --out local_gemma_bm25_bge_recursive \
  --chunking recursive --phase all
```

The runner recomputes BM25 references for recursive mode and uses a separate
BGE preflight and QA run. Do not mix the old and new result directories.
No serializer or dataset is regenerated or modified. No results are claimed
until the full paired QA evaluation is complete.
