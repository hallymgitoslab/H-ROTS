# Markdown vs Full-Path Token Efficiency Benchmark

This experiment compares the **same HTML table** serialized as:

1. **Normalized Markdown:** the first visual row is the Markdown header; rowspan and colspan are expanded into a rectangular grid; nested table text is flattened into its parent cell.
2. **Full-Path Key-Value:** produced by this repository's existing `html_table_to_multiline_text()` (no changes to the parser).

The goal is to **measure**, not assume, whether Full-Path text uses fewer tokens. A negative token-saving percentage is a valid result and means Markdown is smaller.

## Setup

From the repository root, with Python 3.10+:

~~~bash
python -m pip install beautifulsoup4 fastapi "tiktoken>=0.7,<1"
python -m unittest discover -s tests -p "test_*.py"
python experiments/compare_markdown_tokens.py --out-dir benchmark_results
~~~

The benchmark evaluates **both** `cl100k_base` and `o200k_base`. The first invocation of a tiktoken encoding may download its vocabulary; results thereafter depend on the installed tiktoken version and chosen encoding.

Inspect actual serializations:

~~~bash
python experiments/compare_markdown_tokens.py --encodings o200k_base --show-outputs
~~~

Add UTF-8 HTML files collected from real pages:

~~~bash
python experiments/compare_markdown_tokens.py \
  --html-dir /path/to/html_samples \
  --encodings o200k_base \
  --out-dir benchmark_results
~~~

Or use custom cases (JSON list with `id`, `html`, optional `category` and `expected_values`):

~~~bash
python experiments/compare_markdown_tokens.py --cases my_cases.json --out-dir benchmark_results
~~~

The script prints case-level totals and micro-aggregated totals, plus:

- `benchmark_results/results.csv`: compact metrics for analysis;
- `benchmark_results/results.json`: metrics **and both exact text outputs** per case, for manual audit.

## Data and experimental design

The committed fixtures cover **10 categories/cases**:

| Case | Structural challenge |
|---|---|
| `simple_named_columns` | Ordinary tabular data |
| `blank_corner_row_headers` | Two-axis row/column headers |
| `multi_level_headers` | Header colspan and rowspan |
| `rowspan_department` | Repeated row-group value |
| `all_th_data` | Non-standard all-`th` data rows |
| `dynamic_schema_section` | Section row and middle-of-table header replacement |
| `nested_table` | Child table inside data cell |
| `td_only_key_values` | `td`-only Key-Value table |
| `caption_multiple_tbodies_footnote` | Caption, multiple bodies, tfoot |
| `wide_repetitive_table` | Many rows where Markdown may be more compact |

These are **illustrative synthetic fixtures, not an unbiased accuracy benchmark**. Add independent, license-compliant real-world data before making statistical or publication claims. Do not select test cases based on which representation wins.

## Metrics and interpretation

For each tokenizer, the report includes:

- `markdown_tokens`, `fullpath_tokens`: actual encoded token counts;
- `saved_tokens = markdown_tokens - fullpath_tokens`;
- `token_saving_pct = 100 * saved_tokens / markdown_tokens`;
- UTF-8 `bytes` per output;
- counts of cases where either serialization is shorter;
- `expected_value_count` and `*_value_hits`: **literal substring presence** of manually specified values.

**Important limitations**

- `value_hits` is a crude data-presence sanity check. It **does not** test correct header association, semantic triple F1, hallucinations, or RAG answer accuracy. Values are annotated manually for included fixtures. Unannotated external files are excluded from value-presence coverage calculations.
- The Markdown renderer is a simple, deterministic **span-expanded Markdown baseline**, not LTEM, pandas, a commercial model, or an enhanced table serializer. It does not represent nested table structure: it flattens nested cell text. Markdown itself has no rowspan/colspan syntax.
- The default Full-Path representation repeats header paths for each fact. It may use **more** tokens on wide or simple tables. A compression advantage should be reported only when empirically observed.
- Report exact tokenizer names, dataset version, sample-selection criteria, number of cases, and **per-structure results**. For a paper, separately measure relationship-level correctness with independently annotated ground-truth triples and downstream RAG QA, using an identical retrieval and model setup. Token count alone is not semantic efficiency.
- If one representation loses information (for example, the Markdown baseline flattens nested tables), do not interpret lower token count as a quality improvement.

The benchmark **does not alter** `html_table.py` or any existing public API.
