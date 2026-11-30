# One-command WikiTableQuestions + HiTab experiments

**Goal:** evaluate two published table datasets against the same Markdown and
Full-Path table serializations, with **separate** reports for structure, tokens
and optional real LLM QA. Existing preprocessor logic is unchanged.

This command takes **both** repos (downloads them if absent) and runs both:

~~~bash
python -m pip install beautifulsoup4 fastapi "tiktoken>=0.7,<1"

python experiments/run_dual_datasets.py \
  --download \
  --wtq-limit 100 \
  --hitab-limit 100 \
  --qa-mode skip \
  --out-dir dual_results
~~~

To also run GPT QA, use a **new, private** API key and choose a model accessible
to your account (this makes **2 calls per question**, one per serialization):

~~~bash
export OPENAI_API_KEY="YOUR_NEW_PRIVATE_KEY"

python experiments/run_dual_datasets.py \
  --download \
  --wtq-limit 100 \
  --hitab-limit 100 \
  --max-questions 1 \
  --qa-mode openai \
  --model gpt-4o-mini \
  --retrieval oracle \
  --hitab-silver-triples \
  --top-k 1 \
  --out-dir dual_results
~~~

**API cost:** with 100 tables/dataset and 1 question per table, up to
**400 API calls** (2 serializations × 2 datasets × 100 questions).
Start with 10 tables/dataset to check runtime, model support and billing.
Always remove previously leaked API keys from the API console.

The dataset clones are kept in local `./WikiTableQuestions` and `./HiTab`.
To use existing checkouts:

~~~bash
python experiments/run_dual_datasets.py \
  --wtq-root /path/to/WikiTableQuestions \
  --hitab-root /path/to/HiTab \
  --qa-mode skip --out-dir dual_results
~~~

## Exactly what is evaluated

| Aspect | WikiTableQuestions (WTQ) | HiTab |
|---|---|---|
| Source | Released **original extracted .html** | Released **JSON matrix with merged regions and hierarchy** |
| Input into your preprocessor | Original HTML | **Reconstructed HTML** with `thead`, `th`, `td`, `rowspan`, `colspan` |
| Default split | `data/pristine-unseen-tables.tsv` | `data/test_samples_qualitycheck.jsonl` (2025 quality-check version) |
| QA | One scalar answer per question; filtered | One scalar answer per question; filtered |
| Tokens | Both serializers, `o200k_base` | Both serializers, `o200k_base` |
| Triple F1 | **Unavailable** unless independently annotated | **Unavailable** by default; optional tree-derived SILVER references |
| Dataset-scale QA | Optional real LLM exact match | Optional real LLM exact match |

**The two datasets are not pooled into a single leaderboard score.**
Each source has different annotation and structural conditions.

## HiTab structure and silver triples

HiTab's released `data/tables.zip` includes tables in e.g.
`tables/hmt/{table_id}.json`. The importer directly reads this ZIP (no
manual extraction required). It preserves the supplied matrix and explicit
merged regions as HTML cells. It does **not** claim that this is the exact
original website HTML. Structural conversion may change the observed parser
difficulty.

With `--hitab-silver-triples` the importer also derives reference relations
from HiTab's **own** `top_root` and `left_root` header trees. If a data
cell cannot be mapped unambiguously, its entire table is **left unannotated**,
not scored as an incorrect parser outcome. These triples are **silver** and
not equivalent to independently adjudicated human relation annotations.
Do not compare their F1 directly to WTQ (which lacks triples) or claim it
is official HiTab structural F1 without an annotation audit.

Without `--hitab-silver-triples`, Triple F1 is `null` for HiTab too.
Manually annotated `gold_triples` can be added to either dataset JSON later,
then evaluated with `experiments/evaluate_tables.py`.

## Retrieval protocols

- `--retrieval oracle`: the target table identity is given. This is
  **controlled table QA**, not retrieval-augmented accuracy. Recommended
  first to isolate effects of table serialization.
- `--retrieval lexical`: same simple token-overlap retrieval from the
  whole selected table collection. `retrieval_recall_at_k` is reported.
  This provides a lightweight RAG baseline, **not** an embedding-based
  dense retriever or state-of-the-art RAG setup.

**QA exact match is intentionally simple**, with case/whitespace
normalization. WTQ's official evaluator includes more sophisticated
normalization and multi-value answers; HiTab also includes arithmetic and
multi-step questions. Therefore report these outputs as **subset pilot
evaluations**, not official leaderboard numbers.

## Output files

~~~text
dual_results/
├── combined_summary.json       # two datasets, separate totals and caveats
├── datasets/
│   ├── wtq.json                # sampled original HTML + QA
│   └── hitab.json              # reconstructed HTML + QA (+ optional silver)
├── wtq/
│   ├── summary.json
│   ├── details.json
│   ├── tokens.csv
│   ├── triples.csv
│   └── qa.csv
└── hitab/
    ├── summary.json
    ├── details.json
    ├── tokens.csv
    ├── triples.csv
    └── qa.csv
~~~

The import is deterministic for a fixed repo version and `--seed 42`.
Missing or invalid tables are skipped, and the **actual** imported count is
printed; do not silently assume that exactly 100 were processed.

For a publication: keep the evaluation split fixed, publish a list of
included table IDs, independently annotate a common Triple F1 subset,
run comparable baselines, fix the prompt/model and tokenizer versions, and
report 95% confidence intervals over tables. HiTab synthetic HTML should be
reported separately from naturally occurring HTML.
