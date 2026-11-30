# Universal record-aware chunk packing (21 local baselines)

Install the ZIP from repository root. It replaces `experiments/evaluate_baselines.py`
with a derivative of the supplied AI-judge evaluator, includes unchanged `ai_judge.py`,
and adds `record_aware.py` and `test_record_aware.py`. It does not replace `html_table.py`,
`evaluate_grounding.py`, generation scripts, or existing experiment outputs.

## Policy

`--chunking record-aware` enables ordered greedy packing for all 21 local methods.
The **entire** indexed chunk (title, separators, necessary repeated headers,
captions and wrappers) is at most `--chunk-tokens` cl100k_base tokens; also checks
context and embedding limits. Never mixes records across tables. No padding,
question-dependent packing, or record reordering. Overlap is a suffix of whole
records whose unframed payload fits `--chunk-overlap`, only when the next new
record fits. A record which itself cannot fit is isolated; try structural fields
first (repeating local header / first field if feasible), then lossless Unicode
text fragments if necessary. Fragments are explicitly flagged, may not be
independently parseable, and are not intact records. No silent truncation.
FullPath/Compact use the existing parser and renderer, Song uses the existing
independent adaptation. Caption is repeated once per packed chunk for ours.

* Row-oriented: Markdown, hierarchical Markdown, grid, CSV, JSON matrix,
  JSON records, XML, LaTeX, NL Sep, Row KV, NumPy: row units with native framing.
* Column Major: column; Cell Coordinates: cell origin; Inverted Index: value entry.
* HTML Raw/Clean: original outer rows (adjacent body rows connected by rowspan
  grouped together), original markup, repeated header and table framing. Header
  spans extending across body boundaries are not reconstructed; oversize groups
  may be token fragments. This is a retrieval serialization, not a guarantee
  of standalone HTML semantic reconstruction for every fragment.
* Table2Rules: logical newline-delimited package output lines, including fallback
  KV lines, not a reconstruction of source rows. Multiline package rules are not
  independently parsed. Existing package mode counts remain visible.
* Native FullPath, Compact, Song header and transpose: original record boundaries.

Oversize structural splitting supported for native methods, most row formats,
column-major and inverse-index; otherwise lossless text slices are used.
The 21-method comparison is structure-aware, not identical content granularity.
Optional TableProvider upstream methods are not supported by this policy.
Legacy fixed/native/native-overflow remain available; legacy fixed's budget was
body-only (title extra), so compare new results as a separate policy. The
existing AI judge is unchanged; uses question, gold, candidate, not table or
method; uncertain counts as not correct. No evidence-cell recall implemented:
record IDs are serializer-local, not gold-cell provenance.

## No-API verification (BM25)

Check input paths and QA counts first. Do not replace the original experimental
dataset with a different QA generation. Verify qids and golds against old results
if doing a paired comparison. The supplied archive had no copy of the current
830/919-question dataset. The test script can use the server's actual files.

```
python3 experiments/test_record_aware.py --real
python3 experiments/evaluate_baselines.py \
  --dataset wtq=cell_qa_datasets/wtq.json \
  --dataset hitab=cell_qa_datasets/hitab.json \
  --methods all --qa-mode skip --retrieval bm25 \
  --chunking record-aware --top-k 5 --chunk-tokens 512 \
  --chunk-overlap 64 --context-budget 4096 --out-dir record_aware_preflight
```

Check `summary.csv` / `chunks_*.jsonl`: full table coverage, `max_chunk_tokens`
<=512, `chunk_utilization`, `mean_records_per_chunk` (references, including
fragmented records), `mean_intact_records_per_chunk`, `overflow_records`,
`structural_overflow_chunks`, `token_fragment_chunks`, indexed total tokens.
`retrieval_contexts.jsonl` also carries retrieved record IDs and chunk lengths.
No answer-generation or judge requests in the above BM25 skip run. The new policy
fails if any table has no successful serialization, rather than hiding missing
coverage. `--real` requires the existing project dependencies, tiktoken and
Table2Rules 0.6.4. For offline development `test_record_aware.py` without `--real`
uses a character counter and mock rule generator; it is not a real token test.

## Main run

Use a new output directory. `--qa-mode openai --model gpt-4o --judge-mode openai
--judge-model gpt-4.1-2025-04-14 --judge-workers 8` enables generation and blind
answer-equivalence judging. Final metrics: `final_accuracy`, `ai_accuracy`,
EM, numeric match, TableRecall, MRR, context tokens, packing and overflow stats.
Both generation and judge API requests may incur cost. A different chunking
policy changes retrieval context, so regenerate answers; don't reuse old QA
scores as new experiment results. AI judge cache is reused by exact question,
reference, candidate and rubric/model combination. `qa_ai_judged.jsonl` stores
judge reasons. Use distinct output paths for each run / search method.

## Development validation

Syntax compilation and 504 packing combinations (four synthetic cases plus 10
WTQ and 10 HiTab tables from older provided datasets, 21 methods each) passed
using the character counter and mock Table2Rules. Actual tiktoken, Table2Rules,
current server parser/datasets, dense retrieval and paid APIs were not available
for runtime testing here. Run the no-API preflight on the server before paying
for full generation and judging. No claim that new accuracy improves.
