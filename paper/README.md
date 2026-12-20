# H-ROTS paper validation tools

These scripts read the existing local experiment and dataset files. They do not rewrite the parser, historical outputs, datasets or the main repository. Generated results/configuration remain under `paper/rs`, `paper/variants`, and `paper/*.json` (local configs ignored).

## Research status

The manuscript and detailed findings will be announced after acceptance, when disclosure is appropriate. The following instructions describe local validation tools.

## CPU

From repository root:

```sh
python3 paper/audit.py inventory
cat paper/rs/inventory/dataset_candidates.json
cp paper/inputs.example.json paper/inputs.json
# Edit paths to the exact frozen V4 sources and archived outputs first.
python3 paper/run_cpu.py > paper/rs/cpu.log 2>&1
```

`inputs.json`: `datasets` maps dataset name to frozen JSON array with `id`, `html`, `qas`; `serializations` lists historical JSONL/JSON/CSV with dataset, id/table_id, method and text; `qa` lists `retriever=path` with original answer rows (use `auto=path` if each row contains retriever). Archives can be read as `file.tar.gz::member/path.csv`; SQLite can be read as `db.sqlite3::table_name` in read-only mode. Use only 26B V4 and its unchanged baseline records, not the V3 proposed outputs. If the same path contains multiple models, filter with `model_filter`; missing model metadata is counted, not verified. If necessary export from the local evaluator to these row schemas first. Summary rankings alone are insufficient. Do not substitute newly generated text for a historical serialization. The original input locations and field schema of server-only runners are not available in the GitHub checkout.

Results: `intrinsic/tables.csv`, `branch_by_dataset.csv`, `events.csv`, `performance.csv`, `examples_A_G.json`, `roundtrip_failures.json`, `summary.json`; `qa_stats/subgroups.csv`, `paired_table_bootstrap.csv`, `accuracy_table_bootstrap.csv`, `coverage.json`; `human_review/blind.csv`, `private_key.csv`. Missing/mismatched historical hashes are reported as such. Timing includes parse+render, memory is Python allocation peak (`tracemalloc`), not RSS. Tokenization must match the original experiment. Multiheader is a source-HTML proxy. Branch counts distinguish accepted outer branches, accepted nested subpaths and dynamic assignments. Bootstrap resamples tables within datasets and preserves all paired responses within each sampled table; intervals do not eliminate development/evaluation overlap. For A/B/C/F the exact source IDs are required; D/E/G are synthetic. Empty output and parser failures are reported separately from roundtrip equality.

Human review: open only `blind.csv`, judge 0/1 against the source table, then `python3 paper/audit.py agreement`. Uniform unique triples are sampled, not a response-weighted sample. Kappa and agreement are descriptive; report human reviewer identity/independence truthfully. Do not claim a human validation until labels exist.

## GPU

```sh
cp paper/prompt.example.json paper/prompt.json
cp paper/gpu.example.json paper/gpu.json
# Verify and edit the model IDs, local API URL, actual archived contexts, original prompt and exact evaluator settings.
python3 paper/run_gpu.py > paper/rs/gpu.log 2>&1
```

`prompt.example.json` is the prompt from the public repository evaluator, not proof of the server-only historical runner settings. Cross-model replay uses saved retrieval contexts and checks full dataset/method/retriever coverage before requests. It does not rerender or rebuild indexes. If historical contexts are unavailable, re-run all selected methods under an explicitly matched setting rather than inventing contexts. Use a local OpenAI-compatible endpoint; `PAPER_LLM_API_KEY` is optional, never committed. Model serving/startup is not handled. `gpu.example.json` values are illustrative, not verified server settings. By default the replay methods are Compact, FullPath, Pandas CSV, Table2Rules and LTEM. New GPU outputs have EM/numeric scores; semantic evaluation requires a separate documented judge/human review. Replay resumes via a journal and rejects changed configuration. The local evaluator's ablation wrapper compares a fresh full control against AST-derived `no_schema_refresh` and `no_td_inference` variants, without touching `html_table.py`. The first disables dynamic header refresh only; the second disables implicit TD matrix/report/fallback inference, not all header inference. Use identical settings for all variants; do not directly compare the fresh ablations to historical V4 unless the evaluator/prompt/retrieval settings match. Confirm QA identities as well as counts before interpreting summary deltas. GPU duration depends on hardware, model serving and workload.

Local scripts tested with the uploaded 2026-11-28 parser snapshot and synthetic fixtures D/E/G, hash match smoke, bootstrap and blind agreement. Real 300-table inputs, raw 26B answers/contexts, local runner and GPU server were not available in the review environment. No real experiment results are asserted by these tools. Python dependencies: beautifulsoup4; tiktoken for tokens; GPU ablations additionally require the existing repository evaluator dependencies (BM25/BGE-M3, etc.).

Optional separate semantic judge (explicit paid API opt-in): `python3 paper/judge_new.py --qa paper/rs/cross_model/qa.jsonl --judge-model gpt-4.1-2025-04-14 --out cross_model_judged --confirm-api`. Use the same judge protocol on both historical and new comparison groups before claiming semantic cross-model differences; otherwise report new EM/numeric independently. Do not call the API if source-data terms prohibit it.

## Project contributors

| GitHub | Role |
| --- | --- |
| [@hallymgitoslab](https://github.com/hallymgitoslab) | Lead Developer |
| [@hero707](https://github.com/hero707) | Project Support |
| [@Iamjunseok](https://github.com/Iamjunseok) | Development Support |
| [@waitinghm-creator](https://github.com/waitinghm-creator) | Development Support |

These are project contribution roles, not a declaration of manuscript authorship or author contributions.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)

The authors also acknowledge Hallym University for its support.

## Additional dynamic body context ablation (2026-12-09)

The fresh paired ablation, reproduction instructions, full aggregate CSVs, and manuscript supplement are documented in [dynamic_ablation_20261209](results/dynamic_ablation_20261209/README.md). The separate preliminary hybrid semantic assessment must not be pooled with the manuscript's original direct-LLM scores without harmonizing the protocol.

## TOMATE supplementary RAG baseline (archive audit 2026-12-20)

The [TOMATE / Tablextract comparison](results/tomate_rag_20261220/README.md) adds 54 verified QA conditions (32,094 logical responses) for two extracted-record representations, the three existing frozen lookup datasets, three retrievers and three generators. The aggregate-only release includes audited condition counts, an archive provenance manifest, and an Exact Match comparison with historical H-ROTS V4; no new inference run or raw third-party source contexts are claimed or redistributed. The [retrospective semantic evaluation](results/tomate_rag_20261220/semantic/README.md) adds full-coverage Micro/Macro scores, direct verdicts, provenance and reproducible aggregation.
