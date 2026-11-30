# Combined table evaluation: Triple F1 + tokens + QA

This directory adds a **single command** to evaluate the same HTML tables
with two serializations:

- **Full-Path**: existing `html_table_to_multiline_text()`
- **Markdown**: existing span-expanded baseline in `compare_markdown_tokens.py`

Metrics are computed together from the same dataset:

1. **Exact semantic-triple micro Precision/Recall/F1** for independently annotated paths and values. Duplicate triples count as false positives. A simple Markdown-to-triples heuristic is used for that baseline and is intentionally limited with multi-level headers. Missing gold is `null`, not an assumed zero.
2. **Actual token counts** using `tiktoken` (default `o200k_base`), total and per-table. Positive `saved_pct` means Full-Path is shorter.
3. **Table-QA exact match + retrieval Recall@K** using the **same corpus, retrieval algorithm, top-K, LLM model and prompt**. QA requires an API key and is never fabricated. Without API access, `--qa-mode skip` runs the other two axes and marks QA as `null`.

## Install (from repo root)

~~~bash
python -m pip install beautifulsoup4 fastapi "tiktoken>=0.7,<1"
~~~

## All three metrics in one command

~~~bash
export OPENAI_API_KEY="YOUR_API_KEY"

python experiments/evaluate_tables.py \
  --dataset experiments/fixtures/combined_eval_cases.json \
  --qa-mode openai \
  --model gpt-4o-mini \
  --retrieval lexical \
  --top-k 1 \
  --encoding o200k_base \
  --out-dir combined_results
~~~

`--qa-mode openai` sends selected table content and the dataset's questions to the OpenAI API and **incurs API charges**. Do not upload private or licensed datasets unless permitted. The default model is illustrative; replace with one accessible to your account. Answers are exact-matched after case folding and whitespace normalization; this is not the official WikiTableQuestions answer evaluator.

To test without API access, run:

~~~bash
python experiments/evaluate_tables.py --out-dir combined_results
python -m unittest discover -s tests -p "test_*.py"
~~~

This evaluates Triple F1 and tokens with 4 small **illustrative** cases (3 have manually annotated triple gold, all have QA pairs) and correctly reports QA as unavailable. The regression suite uses a mocked QA transport; it **does not** represent model performance.

## Retrieval settings

- `--retrieval lexical` (default): genuine multi-table lexical retrieval using the **same** deterministic token-overlap scorer. Table title and serialization are the index text. It is a simple baseline, not an embedding retriever. Retrieval@K is reported.
- `--retrieval oracle`: supply the known target **table identity only**, not the answer. This is a **controlled table-QA setting** to isolate serialization quality from retrieval failure. Do **not** label its results end-to-end retrieval performance. All questions come from the same source tables and are processed with the same LLM prompt.
- `--top-k 1`: number of whole-table documents shown to the LLM. No truncation occurs. If total tables exceed the model context, shorten/filter inputs. Mark truncation and API failures explicitly rather than treating them as negative QA examples.

The experiment runs QA **twice per question** (Markdown and Full-Path); API cost scales accordingly.

## Dataset format

Pass any JSON list with records of this shape:

~~~json
[
  {
    "id": "example_01",
    "category": "two_axis_headers",
    "title": "2026년 분기별 실적",
    "html": "<table><tr><th></th><th>Q1</th></tr><tr><th>매출</th><td>100</td></tr></table>",
    "gold_triples": [
      {"path": ["매출", "Q1"], "value": "100"}
    ],
    "qas": [
      {"question": "2026년 분기별 실적의 매출 Q1 값은?", "answer": "100"}
    ]
  }
]
~~~

**Do not derive `gold_triples` from Full-Path outputs**, because that would leak the evaluated method into the ground truth. Gold must come from independent annotation of the HTML (ideally two annotators and adjudication). A missing `gold_triples` field means **no triple annotation**, not "zero facts". A present empty array means the annotator asserts the table has no scalar facts.

The current triple scorer expects scalar `path: value` lines and literal header paths separated by periods. Multi-line values, table titles and header texts containing literal periods require an improved representation. The Markdown triple baseline is an intentionally simple heuristic: first visual row as headers; blank first column activates row labels. Evaluate the limitations of each extraction method before publication.

## Import WikiTableQuestions (WTQ)

Official dataset: <https://github.com/ppasupat/WikiTableQuestions>

WTQ offers original `csv/.../*.html` files **and** `data/pristine-unseen-tables.tsv` QA labels. The latter references files named `csv/.../*.csv`, whose matching `.html` files are stored alongside them.

~~~bash
git clone --depth 1 https://github.com/ppasupat/WikiTableQuestions.git

python experiments/import_wtq.py \
  --wtq-root ./WikiTableQuestions \
  --split data/pristine-unseen-tables.tsv \
  --limit 100 --seed 42 \
  --out wtq_100.json

export OPENAI_API_KEY="YOUR_API_KEY"
python experiments/evaluate_tables.py \
  --dataset wtq_100.json \
  --qa-mode openai --retrieval oracle \
  --out-dir wtq_results
~~~

The converter randomly selects a fixed seeded subset, reads real HTML, and groups questions by table. It **filters multi-valued answers** because the simple exact-match scorer does not implement WTQ's official list/date/number evaluation. **Do not present this result as the official WTQ leaderboard metric.** For public-paper reporting, use the official evaluation script and transparently identify this filtered subset.

Crucially, WTQ supplies **QA labels but not triple-level header paths**. Therefore the WTQ run produces tokens and QA accuracy but reports Triple F1 as unavailable until independently annotated triples are added to `wtq_100.json`. For a one-command three-metric WTQ experiment, create those annotations once; they are then read by the same runner. Do not invent triple labels automatically.

## Saved results

`combined_results/` contains:

- `summary.json`: overall scores and `null` for missing evaluation axes
- `details.json`: per-case outputs, scores, retrieval ids, predictions, and references
- `tokens.csv`: per-table tokens and savings
- `triples.csv`: per-table precision/recall/F1
- `qa.csv`: per-question gold, prediction, exact match, retrieval hit

These four outputs are generated by **one invocation**. The existing token-only benchmark remains available separately.

## Research-quality protocol

Use the fixed WTQ **held-out test split**, not train examples, for a final assessment. Do not tune parser rules, prompts, or dataset sampling on that test split. For meaningful papers, report stratified tables, error categories, confidence intervals or bootstrap across tables, and the full model/tokenizer versions. The basic lexical retriever may fail for questions that never mention table title, so distinguish `oracle` table-QA and `lexical` end-to-end scores.

Finally, **lower token count is not proof of higher semantic fidelity**. A method that drops facts can be shorter. Triple F1 and QA performance must be interpreted alongside token efficiency.
