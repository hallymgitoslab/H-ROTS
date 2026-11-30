# Native record chunking

The current local 21-method retrieval evaluators are not tracked on main.
This opt-in patch targets the previously distributed retrieval-benchmark
versions of both `evaluate_baselines.py` and `evaluate_grounding.py`.
It requires the current local prefix-compressed Key-Value `html_table.py`.
Do not replace that file with the older version on main.

## Apply

```bash
python experiments/apply_record_chunking.py --check
python experiments/apply_record_chunking.py
python experiments/evaluate_baselines.py --help
python experiments/evaluate_grounding.py --help
```

The installer checks both source versions and compiles both patched files
before writing; original copies are saved with the suffix
`.py.before_record_chunking`. If the source anchors differ, do not force the
patch. Review the local evaluator versions first.

## Experimental conditions

- `--chunking fixed` (default): existing token-window policy for all methods.
- `--chunking native`: one intact parsed record for Full-Path and Compact;
  one output row block for Song Header Nodes; one transposed column block
  for Song Transposed Nodes. Other methods retain the fixed window.
  This is a native-pipeline comparison, not an isolated serialization
  comparison or a full reproduction of the Song paper.
- Oracle and lexical remain table-level.
- The same policy is used for original and counterfactual corpora.
  No original record survives when a table is replaced by its changed version.
- Native records ignore the fixed chunk size and overlap. Titles and available
  caption/record context accompany chunks. Serialization token counts still
  describe the original complete serialization, not the repeated index text.
- An intact record exceeding the common context budget raises an error rather
  than silently truncating it. The existing embedding length guards also apply.
  Transposed records can be particularly long. Preflight both datasets with
  QA skipped; if necessary increase the common budget for all methods within
  model limits. A budget change is a new experimental condition.
- Existing top-k and context selection behavior remain unchanged. A top-k
  chunk comparison does not equalize numbers of retrieved rows or tokens.
  Report retrieved-context tokens and chunk counts alongside performance.

## Offline preflight

```bash
python experiments/evaluate_baselines.py \
  --dataset wtq=dual_results/datasets/wtq.json \
  --dataset hitab=dual_results_corrected/datasets/hitab.json \
  --methods all --qa-mode skip --retrieval bm25 \
  --chunking native --top-k 5 --chunk-tokens 512 --chunk-overlap 64 \
  --context-budget 4096 --out-dir native_preflight_bm25
```

Use the actual WTQ path on your machine. Run the QA and grounding evaluators
with the same retrieval options, `--qa-mode openai --model gpt-4o-mini
--temperature 0`, and distinct new output directories. BM25, BGE-M3,
text-embedding-3-small and text-embedding-3-large are supported by the existing
retrieval engine. Real dense retrieval and API accuracy have not been
validated by this patch.

Keep the old fixed-window run and the new native run as separate conditions.
For the corrected HiTab corpus, validate identical sample IDs and questions.
The optional HiTab header corrections do not repair every possible table.
