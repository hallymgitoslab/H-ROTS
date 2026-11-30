# Upstream-only baseline protocol (serialization track)

## Binding rules

* Paper baselines: use author code at an immutable commit and reproduce its documented settings. Reproduce the complete pipeline separately from a serializer-only comparison. If the official code is unavailable, an independently implemented method must be explicitly labeled as a reproduction, justified against the paper, and kept out of the official-code results until validated.
* Library baselines: call the public upstream API directly on the unchanged input HTML. Do not feed a custom expanded grid, inferred schema, repaired header, filled values, or a proposed-parser result to an upstream library. Do not rewrite upstream outputs.
* Native library parsing, type inference, missing-value handling, span expansion and internal fallback behavior are properties of that implementation. Record them; do not override them with hand-written behavior.
* Freeze input dataset, source commit, package environment, API options and outputs. No question/answer labels may influence preprocessing.
* Failures are reported per source; no custom fallback or silent substitution. Compare the same successfully covered IDs only with coverage reported, or require full coverage. Never drop tables silently.
* FullPath and Compact are separate proposed methods. This change does not alter or restore their source code. Identify the intended original version from historical manifest and SHA256 before evaluation.
* Do not merge legacy results with upstream-only results or advertise legacy adaptations as official reproductions.

## Executable upstream serializers

| Method | Exact public API |
| --- | --- |
| html_original | unchanged dataset HTML field (identity) |
| pandas_csv | pandas.read_html(StringIO(html), flavor="lxml"); DataFrame.to_csv(index=False) |
| pandas_json_split | same read_html; DataFrame.to_json(orient="split", index=False, force_ascii=False) |
| pandas_json_records | same read_html; DataFrame.to_json(orient="records", force_ascii=False) |
| pandas_xml | same read_html; DataFrame.to_xml(index=False) |
| pandas_latex | same read_html; DataFrame.to_latex(index=False) |
| pandas_markdown | same read_html; DataFrame.to_markdown(index=False) |
| pandas_markdown_grid | same read_html; DataFrame.to_markdown(index=False, tablefmt="grid") |
| table2rules_official | table2rules.process_tables_with_stats(html), default options |

These are library baselines, not claimed reproductions of any paper. Sources: [pandas I/O](https://pandas.pydata.org/docs/reference/io.html), [read_html](https://pandas.pydata.org/docs/reference/api/pandas.read_html.html), [table2rules](https://github.com/PebbleRoad/table2rules).

Pandas may return multiple DataFrames, including nested-table results; each native output is retained verbatim in `parts`, with hashes. A document-level `text` joins the parts with two newlines, without additional labels. No separate HTML extraction or selection is performed. This framing is a declared evaluation adapter, not a new serializer. The legacy proposed method may only process the first table; before a common RAG run, explicitly verify input scope compatibility and report multi-table coverage. Pandas may infer numeric types, NaN, column labels, or duplicate header names; these are library behavior, not externally corrected. Some serializers may reject a MultiIndex or invalid XML field name. Record failures. Table2Rules's own flat/passthrough output is retained and mode is recorded; skipped tables are failures. The raw HTML baseline preserves CSS, metadata, whitespace, and all source tables as supplied, not reconstructed markup.

## Usage

Use an isolated environment compatible with upstream dependencies (e.g. Python 3.12; don't change the existing experiment environment). Example setup:

```bash
python3.12 -m venv .venv-upstream
source .venv-upstream/bin/activate
python -m pip install pandas lxml tabulate jinja2 table2rules
python -m pip freeze --all > upstream-environment.lock
python -m unittest discover -s tests -p 'test_serialize_upstream.py' -v
python experiments/serialize_upstream.py \
  --dataset /absolute/path/to/realhitbench.json \
  --methods html_original pandas_csv pandas_json_split pandas_json_records pandas_xml pandas_latex pandas_markdown pandas_markdown_grid table2rules_official \
  --out-dir upstream_serializations/realhitbench
```

The setup command resolves versions only for the initial environment; freeze and archive the resolved environment before the formal run. Use the exact lock for repeat runs. No API key is needed. Existing datasets, code and run directories are not overwritten. New directories only. For each method a manifest reports source API, options, actual package versions, SHA256 of input and output, source IDs, and coverage. Incomplete methods produce partial_serializations.jsonl and failures.jsonl rather than serializations.jsonl. Exit code 2 means at least one incomplete method. Do not treat partial outputs as complete. Native parts are retained for auditing and downstream scope decisions.

## Legacy inventory / paper status

| Legacy identifier | Disposition |
| --- | --- |
| csv | Removed from the legacy evaluator registry and renderer. Use only `pandas_csv` as the standard CSV baseline. Historical custom Grid-based CSV results are not an independent published baseline; retain them separately for audit or future research, not in the current paper's baseline rankings. |
| json_matrix, json_records, xml, latex, markdown, markdown_grid | Grid/custom or mixed legacy output; use separately named upstream library outputs above |
| html_raw | Legacy re-parsed first table; use html_original for identity |
| html_clean, nl_sep, row_kv, column_major, hierarchical_md, cell_coordinates, numpy_matrix | Custom/adapter-dependent; not official-code results, exclude from this track until a specific upstream protocol is verified |
| table2rules | Use the official package directly on raw input; no common Grid or method-specific record rewriting |
| inverted_index | Not a full SpreadsheetLLM reproduction; exclude pending author-code verification |
| song_header_nodes, song_transposed_nodes | Independent partial adaptations; exclude pending exact paper and protocol reproduction |
| tp_* | Author TableProvider serializers exist, but their rectangular input adapter in the old harness is custom. Do not label an HTML adapter as the official pipeline. |
| htmlrag_blocks | Block-only adaptation is not the full HtmlRAG paper; exclude from paper reproduction until author cleaning, retrieval and pruning stages are reproduced |
| fullpath, compact | Proposed algorithms, unchanged by this PR |

Official paper repositories to verify separately: [TableProvider (WSDM 2024 / EMNLP 2024)](https://github.com/microsoft/TableProvider), [HtmlRAG (WWW 2025)](https://github.com/plageon/HtmlRAG). Record exact author commit, model weights, preprocessing, retrieval and evaluation configuration before reporting reproductions. Do not fabricate an adapter just to include a paper.

## Evaluation boundary

This runner implements serialization only. It intentionally does not run the old evaluate_baselines.py, which constructs Grid and method-specific record-aware adapters. A subsequent common evaluation must consume the saved outputs directly, not call Grid or render again, use identical retrieval and chunking configuration without method-specific transformations (unless explicitly evaluating a paper-native pipeline), and freeze the proposed version. Report coverage, input scope, tokens, retrieval metrics and answer accuracy separately. Existing runs remain legacy evidence; do not delete or overwrite them. Do not change gold labels as part of this preprocessing update.
