# Paper and public-implementation reproduction protocol

This PR extends the upstream-only track; the proposed parser, all frozen QA data, and the historical evaluator/results are unchanged. It does NOT claim all papers have been reproduced. No unverified method is silently substituted.

## Audited inventory (2026-11-26)

| Historical method | New executable / disposition | Source and scope |
| --- | --- | --- |
| csv | pandas_csv | pandas read_html + to_csv |
| json_matrix | pandas_json_split | pandas read_html + to_json(split) |
| json_records | pandas_json_records | pandas read_html + to_json(records) |
| xml | pandas_xml | pandas read_html + to_xml |
| latex | pandas_latex | pandas read_html + to_latex |
| markdown | pandas_markdown | pandas read_html + to_markdown |
| markdown_grid | pandas_markdown_grid | pandas read_html + to_markdown(tablefmt=grid) |
| html_raw | html_original | exact input string, identity |
| html_clean | htmlrag_clean | author htmlrag.clean_html, paper component only |
| table2rules | table2rules_official | public package, native mode/fallback reporting |
| htmlrag_blocks | run_htmlrag_author.py | author's full two-stage pruning CLI; requires retrieved documents and models, separate query-dependent track |
| nl_sep | tableprovider_nl_sep_pandas_adapter | author serializer, documented flat input adapter; no claim of full WSDM pipeline |
| song_header_nodes | song_header_nodes_reproduction | independent implementation of Sec. III-C Fig. 4/6, source-only annotations required |
| song_transposed_nodes | song_transposed_nodes_reproduction | same record algorithm, swap axes and annotated paths; controlled all-transpose variant |
| inverted_index | spreadsheetllm_inverse_reproduction | Eq. 6, nonempty values and exact address-range aggregation; independent component reproduction |
| numpy_matrix | numpy_array | NumPy public array2string on native pandas column and value arrays; generic library baseline, not Bae et al. reproduction |
| row_kv | langchain_csvloader | public CSVLoader on native Pandas CSV, not same as historical row_kv / not TabLLM |
| column_major | pandas_json_columns | public column-oriented JSON, not same as historical row/column ID format |
| hierarchical_md | ltem_official | LTEM reference HTML-to-table-model-to-LTEM API, a different published method; not historical composite-header Markdown |
| cell_coordinates | spreadsheetllm_vanilla_reproduction | Sec. 3.1 Eq. 2, row-major address/value serialization; HTML lacks workbook number formats |
| fullpath | proposed_fullpath | user-selected source file and SHA256, direct existing API |
| compact | proposed_compact | same frozen file, direct existing API |

Additional author TableProvider methods: tableprovider_markdown_pandas_adapter, tableprovider_markdown_grid_pandas_adapter, tableprovider_html_pandas_adapter, tableprovider_json_pandas_adapter, tableprovider_xml_pandas_adapter, tableprovider_latex_pandas_adapter. These call the actual WSDM serializer, not our own approximations.

## Verified sources and exact boundaries

* Sui et al., **Table Meets LLM**, WSDM 2024: https://github.com/microsoft/TableProvider ; author commit 8cf2329208b8299875944ce2934ec69dd85a668a, file table_meets_llm/utils/structured_data_linearize.py, Git blob fd840495a10cc0d0d9876d829b96c626c4f14373. Signature is retrieve_linear_function(func, use_structure_mark, add_grammar, change_order, structured_data_dict). Its input is a rectangular header/rows object, not raw HTML. We use public Pandas read_html, string representation of the returned column labels and astype(str) for the string-only API; title/context/caption are empty. MultiIndex labels are represented by their Python string representation, not by our hierarchical path logic. No author code is edited. The wrapper is a declared input adapter, and the author's entire output (including its answer prompt suffix) is retained. Its constructor changes DataFrame.to_xml, so it is run in an isolated subprocess. This is not TAP4LLM sampling/augmentation or an exact paper benchmark.
* **HtmlRAG**, WWW 2025: https://arxiv.org/abs/2411.02959 ; https://github.com/plageon/HtmlRAG ; author commit 93de4a63e1a82d7d6dabf27b0ec23ecd596f3c27. The verified author demonstration CLI html4rag/run_htmlrag_pipeline.py runs cleaning, block-tree embedding pruning and generative pruning. The wrapper invokes this script unchanged and saves the complete stdout/stderr. The paper's benchmark and search pipeline are not reproduced by this demonstration. Its input must be genuinely retrieved HTML, not an oracle target chosen using the reference answer. Cleaning alone is a separate serializer-only baseline.
* Song, **Enhancing RAG Performance by Representing Hierarchical Nodes in Headers for Tabular Data**, IEEE Access 2025, https://doi.org/10.1109/ACCESS.2025.3569872 . Section I describes author judgment of transposition and domain-dependent hierarchical nodes; the paper also compares collection/retrieval settings. No verified author implementation was located. The earlier automatic HTML-derived nodes are not a faithful reproduction. The separate paper_reproductions.py implements the published Fig. 4 grouping and Fig. 6 row records, with source-only manual annotations supplying the semantics. The common experiment provides separate non-transposed/transposed variants; this differs from author-selected per-table orientation.
* Dong et al., **Encoding Spreadsheets for Large Language Models**, EMNLP 2024, https://aclanthology.org/2024.emnlp-main.1154/ , Fig. 2 and Sec. 3. The source workbook includes addresses and formats. No verified author implementation was located; third-party implementations are not automatically official. HTML does not necessarily carry the same spreadsheet styles and number formats. The former inverted_index and cell_coordinates are not the paper's methods. Independent implementations of Eq. 2 and Eq. 6 are included. Format metadata absent on HTML is not invented. These are distinct paper components, not the full SheetEncoder/CoS workflow.
* Bae et al., **Analyzing the Effects of Table Preprocessing Methods on Korean Question-Answering Performance**, ISR 27(2), 2025, DOI https://doi.org/10.14329/isr.2025.27.2.071 . The publication's abstract verifies the NumPy comparison, not the exact serialization code. No verified author code or full input protocol was located in this audit. The new NumPy method is a generic library comparison, not an exact Bae reproduction.
* **LTEM: LLM-Friendly Table-Enhanced Markdown for Table Understanding and Generation**, EMNLP 2026, https://arxiv.org/abs/2610.29188 ; https://hugman.github.io/ltem/libraries ; reference package ltem-core==0.1.1. Uses from_html and write unchanged. Records all native warnings; does not repair nested structures. Paper results are not reproduced by the serializer alone.
* LangChain CSVLoader: https://reference.langchain.com/python/langchain-community/document_loaders/csv_loader/CSVLoader . A public library baseline, not a claim of a paper reproduction. Pandas CSV input to the loader is explicit; multiple header rows are not hand-corrected.
* Pandas https://pandas.pydata.org/docs/reference/api/pandas.read_html.html ; NumPy https://numpy.org/doc/stable/reference/generated/numpy.array2string.html ; Table2Rules https://github.com/PebbleRoad/table2rules . Use native APIs, no custom Grid, no output corrections.
* RealHiTBench (ACL Findings 2025), https://aclanthology.org/2025.findings-acl.371/ ; https://huggingface.co/datasets/spzy/RealHiTBench ; author release includes CSV/Markdown/LaTeX/HTML. A separate author-format comparison is recommended only after source IDs, revision and HTML hashes are verified against our frozen subset. The paper uses a different evaluation protocol. No author formats are silently substituted here.

## Installation

Run from a fresh repository checkout. Existing server code, original backups and experiment directories must remain untouched.

```bash
# Use a separate Python 3.11/3.12 environment, and optionally install the model-heavy HtmlRAG.
PYTHON=python3.11 INSTALL_HTMLRAG=1 bash experiments/install_upstreams.sh "$HOME/table-upstream-env"
export TABLEPROVIDER_ROOT="$HOME/table-upstream-env/TableProvider"
P="$HOME/table-upstream-env/venv/bin/python"
"$P" -m unittest discover -s tests -p 'test_*.py' -v
```

The installer calls pip and git checkout for the original repositories/packages; no code patches. It records resolved dependencies. Use a new environment path for a new lock, and archive lock files for repeatability. HtmlRAG uses a separate environment because of model/dependency size. For its cleaning-only run, use that interpreter with the method htmlrag_clean (do not mix environments in one method manifest). The author model environment and full model weights are not CI-validated. For the dense common evaluator install openai and/or sentence-transformers in a compatible separate evaluation environment and freeze its versions; do not replace the preprocessing package versions.

## Existing frozen datasets / independent serializations

```bash
BASE="$HOME/table_Preprocessor-main"
RUN="$BASE/upstream_repro_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$RUN"
for ds in wtq hitab realhitbench; do
  DATA="$BASE/rag_cell_qa_datasets_v3/$ds.json"
  if [[ "$ds" == realhitbench ]]; then DATA="$BASE/dataset/realhitbench.json"; fi
  "$P" experiments/serialize_upstream.py --dataset "$DATA" \
    --methods html_original pandas_csv pandas_json_split pandas_json_records pandas_xml pandas_latex pandas_markdown pandas_markdown_grid table2rules_official numpy_array pandas_json_columns langchain_csvloader ltem_official tableprovider_nl_sep_pandas_adapter \
    --out-dir "$RUN/$ds" || echo "Incomplete methods: inspect $RUN/$ds/manifest.json"
  "$HOME/table-upstream-env/htmlrag-venv/bin/python" experiments/serialize_upstream.py \
    --dataset "$DATA" --methods htmlrag_clean --out-dir "$RUN/$ds-htmlrag" || echo "Inspect HtmlRAG failures"
done
```

The original WTQ and HiTab lookup subsets, and RealHiTBench subset, must be retained byte-for-byte. Expected SHA256: WTQ 33a0330d8e978eaff6981e07116b82c61aaa48e8a2ae2e293b79e6262f73d537; HiTab 204b0d0c2d33a1a62ecf7aa1dd46edd229b42a329f1ba86eb96d368d7c312f6e; RealHiTBench 88b05876b3292d69669447bcc1760cc38745b27a2a211f1147d3b53ad46161a3. Verify these against the original experiment manifests before accepting results. No gold audit filtering.

For proposed methods, explicitly identify the intended historical file and expected SHA256 independently from the historical manifests, and export PROPOSED_SOURCE and PROPOSED_SHA256. The runner validates the supplied hash and calls the unchanged functions. It does not automatically select a version or restore files. Use a distinct output directory with --methods proposed_fullpath proposed_compact. No method can borrow proposed processing.

## Common RAG evaluation (new fixed chunking track)

```bash
"$P" experiments/evaluate_upstream_outputs.py \
  --dataset "$BASE/dataset/realhitbench.json" \
  --serializations "$RUN/realhitbench/pandas_csv" \
  --retrieval bm25 --top-k 5 --chunk-tokens 512 --chunk-overlap 64 \
  --context-budget 4096 --qa-mode skip \
  --out-dir "$RUN/rag_bm25_realhitbench_pandas_csv"
```

The evaluator validates the dataset/file/per-table/part hashes and demands complete coverage before invoking existing retrieval and QA/judge code. It does not call Grid, render, or make_retrieval_doc. Shared fixed chunking counts body tokens (the existing fixed policy adds the title prefix; this is not the old record-aware hard cap). All methods must be rerun in this common policy; do not mix with earlier record-aware results. For real QA use --qa-mode openai --model gpt-4o --judge-model gpt-4.1-2025-04-14 --judge-workers 4. Remote embeddings and QA incur API charges; preflight BM25 with QA skipped first. The evaluator supports the four historical retrievers; dense dependencies/model revision must be frozen. It does not silently skip incomplete methods, resume an interrupted run, or certify answer correctness. All partial logs are preserved.

## Official HtmlRAG query-dependent track

```bash
"$P" experiments/run_htmlrag_author.py \
  --htmlrag-root "$HOME/table-upstream-env/HtmlRAG" \
  --htmlrag-python "$HOME/table-upstream-env/htmlrag-venv/bin/python" \
  --retrieved-html /path/to/retrieved_documents.html \
  --question 'A real retrieval question' \
  --out-dir "$RUN/htmlrag_author_example"
```

Default model names and budgets match the author's README demonstration. The Llama tokenizer may require Hugging Face access; for reproducible runs use actual immutable local snapshots for all three model/tokenizer paths and archive their revisions. This command runs the original author pipeline and records stdout/stderr. It is not yet a batched evaluation of our 1,984 queries, nor a claim of a successful paper-native experiment.

## Release gates

1. CI public API checks and retrieval-without-Grid smoke test must pass.
2. Verify 300-table input hashes and inspect native serializer failures/warnings (MultiIndex/invalid XML/duplicate labels, nested HTML, etc.). Do not silently repair or substitute any output.
3. Select one frozen proposed parser version by evidence; verify identical input document scope for all methods, including multi-table cases.
4. Only then perform paid RAG runs. Publish coverage and separate fixed-chunking vs native paper pipelines.
5. Independently reproduced Song/SpreadsheetLLM components require validation and explicit input-adapter disclosure. Exact Bae reproduction remains blocked by lack of accessible method details; generic NumPy is not an exact reproduction.

## Independent reproduction of paper algorithms (follow-up)

Policy: official author code is preferred; if unavailable, implement the published algorithm, not an arbitrary imitation. Record unresolved details and assumptions. The lack of author code alone is not a reason to exclude a published algorithm.

### SpreadsheetLLM (Dong et al., EMNLP 2024)

- Sec. 3.1 Eq. (2), Appendix L QA stage 2: row-major cell addresses and values, optional actual workbook format. Executable as spreadsheetllm_vanilla_reproduction. Delimiter-containing values are JSON-quoted (declared implementation choice).
- Sec. 3.3 Eq. (6): invert cell values to coordinate lists; omit empty cells and coalesce repeated values into address ranges. Executable as spreadsheetllm_inverse_reproduction. Since rectangle tie-breaking is unspecified, use deterministic nonoverlapping greedy rectangles starting at the top-left. The range decoder tests exhaust all 729 ternary 2-by-3 matrices; fidelity is to the input matrix, not necessarily raw HTML. Output uses JSON value-to-range-list notation. Shape is implicit; trailing empty dimensions are not reconstructable without separately supplied shape.
- Sec. 3.2/3.4, Appendix C/M and Sec. 3.5: the structural anchors and type aggregation are lossy and the paper restores original data for downstream QA (CoS). These stages are not included in the two component baselines. Do not label them full SheetEncoder. The paper explicitly treats the modules as independently usable.
- HTML adapter: public pandas.read_html(flavor='lxml', keep_default_na=False), prepend actual inferred column levels except generated RangeIndex, then use body. No proposed parser/Grid. Derived coordinates are not original Excel addresses; formats absent, native Pandas coercions retained. For actual workbooks, workbook_parts uses openpyxl with actual number formats; no fabricated formats.

### Song (IEEE Access 2025)

- Sec. III-C Fig. 4 gives the tree grouping pseudocode: use prefix before colon of prepared column names, group by it, use first-row entries as leaves. fig4_tree implements this; optional fig4_column_axis / fig4_row_axis annotation fields accept the prepared CSV labels and first row.
- Fig. 6 attaches the header paths and record index to each record. Type I/II use flat path labels; type III/IV attach root/child/grandchild labels to headers. Deeper annotated paths are explicitly labeled Level n (generalization for this corpus). Transpose swaps matrix and paths together. No QA labels are read. A separate annotation is necessary because the paper uses the author's domain and orientation judgment. Do not pretend automatic domain annotation is in the paper.
- The common comparison evaluates both orientation variants under identical retrieval. It does not reproduce the paper's full DPR/header retrieval or UCC/DTC experiment. Do not claim end-to-end reproduction.

Annotation file is JSON mapping source HTML SHA256 to one annotation per native Pandas frame in returned order. A source-only reviewer fills the domain root, type, header/index boundaries and paths before inspecting questions, gold or predictions. Example for a 3-row, 3-column frame with two measures and two periods:

```json
{
  "<actual HTML SHA256>": [{
    "type": "IV", "root": "Balance", "header_rows": 1, "index_cols": 1,
    "column_paths": [["Institution", "Fund"], ["Industry", "Manufacturing"]],
    "row_paths": [["2011"], ["2012"]]
  }]
}
```

Optional explicit Fig. 4 prepared labels for the same column axis: `"fig4_column_axis": {"columns": ["Period","Institution:1","Industry:1"],"first_row":["Category","Fund","Manufacturing"]}`. These are annotation inputs, not automatic inference. The runner verifies matching dimensions, HTML SHA keys, and annotation file hash; absence is an explicit failure, not a guessed tree. Full 300-table annotations have not been completed.

```bash
"$P" experiments/serialize_upstream.py --dataset "$DATA" \\
  --methods spreadsheetllm_vanilla_reproduction spreadsheetllm_inverse_reproduction \\
  --out-dir "$RUN/spreadsheetllm-$ds"
export SONG_ANNOTATIONS=/absolute/path/to/source-only-annotations.json
"$P" experiments/serialize_upstream.py --dataset "$DATA" \\
  --methods song_header_nodes_reproduction song_transposed_nodes_reproduction \\
  --out-dir "$RUN/song-$ds"
```

Bae et al. ISR 2025: KCI, DBpia and earticle abstract records confirm formats and conclusions, but the complete method section was not accessible in this audit. Keep numpy_array as a generic library baseline; no invented Bae algorithm. Full paper or author material is required to reconstruct the exact preprocessing.
