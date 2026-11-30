# HiTab structural reference agreement (H-ROTS V4)

Reproduction of the supplementary cell-level structural evaluation in Section V-I / Table XIX of the H-ROTS manuscript. This is a CPU-only, post hoc analysis of the existing 100-table HiTab subset, not a new QA experiment. It does not modify the parser or regenerate the RAG runs.

## Inputs and version pinning

- Python 3.9+; install beautifulsoup4 and lxml in your existing environment.
- Official HiTab repository: https://github.com/microsoft/HiTab (data/tables.zip; use the original archive). The runner indexes JSON entries within the ZIP and checks reference schema and IDs, including ToTTo IDs.
- Frozen paper parser SHA-256: `84d5e83d82e4d5b0261f234b653a9c106b796f89d77feb9ebad012bc0c8a128f`.
- Original experimental dataset/hitab.json SHA-256: `204b0d0c2d33a1a62ecf7aa1dd46edd229b42a329f1ba86eb96d368d7c312f6e`.
- Stored FullPath serializations from `experiment_v4/preprocessed/hitab/proposed_fullpath/serializations.jsonl` (optional for computing metrics, required to reproduce the stored-output audit). The main-branch parser was synchronized to the supplied frozen V4 parser (commit e3497298c38b78fdd9de229d73b5781935ab7827; Git blob ef5bbabbd1951d51cc86dc8d30077e597e06ef2b). The evaluator stops if the parser or dataset SHA-256 differs. Use the existing paper experiment checkout or explicitly supply matching files if necessary.

## Run

From the repository root, with the original experimental files available:

```bash
git clone https://github.com/microsoft/HiTab.git ../HiTab_reference
python -m pip install beautifulsoup4 lxml
python experiments/structural_reference/run_eval_fixed.py \
  --project /path/to/frozen/paper/project \
  --hitab-zip ../HiTab_reference/data/tables.zip \
  --out /tmp/hrots_structural_eval
python experiments/structural_reference/evaluate_context_v2.py /tmp/hrots_structural_eval
```

For separate inputs, pass `--parser /path/to/frozen/html_table.py`, `--dataset /path/to/hitab.json`, and `--frozen-output /path/to/serializations.jsonl`. The output directory must not already exist. On the original experiment server the project is `/home/yuko/tables/table_Preprocessor` and the HiTab archive is `/home/yuko/tables/HiTab_reference/data/tables.zip`.

The two scripts are portable adaptations of the server scripts used for the original evaluation. The version checks and extra supplementary summary are added for reproduction; the primary and V2 scoring definitions are retained. The portable copies have not yet been rerun end-to-end on the original server.

## Output and expected results

First stage: trees.json, reference.jsonl, predictions.jsonl, cell_details.jsonl, audit.json, metrics.json. Second stage: context_metrics_v2.json, context_details_v2.jsonl, supplementary_metrics.json. See expected_results.json for the recorded run, not a CI-generated test result.

The reported run loaded all 100 references; 11,928 nonempty body-cell origins were identified, 728 excluded for unresolved references and 128 for merged data cells. Five HTML/JSON alignment failures account for 552 eligible cells. All 10,520 eligible cells in the remaining 95 tables were mapped.

| Metric | Result |
|---|---:|
| Table verification | 95/100 (95.00%) |
| Eligible-cell mapping | 10,520/11,072 (95.01%) |
| Normalized value agreement | 10,520/10,520 (100%) |
| Reference column path containment | 10,520/10,520 (100%) |
| Final reference row-path label coverage | 10,520/10,520 (100%) |
| Individual reference row-label coverage | 23,173/24,871 (93.17%) |
| Initial coordinate-aware context coverage | 4,999/10,520 (47.52%) |
| Metadata-aware context coverage | 8,585/10,520 (81.61%) |
| Record-aware context coverage | 8,882/10,520 (84.43%) |
| Record-aware table macro | 82.37% |

Record-aware coverage is 80.22% if all unverified eligible cells count as failures. There are 1,638 record-aware failures, involving 1,698 unmatched ancestor-label occurrences.

## Interpretation and limitations

References come from HiTab's top_root, left_root, merged_regions and grid coordinates, not independent human annotations of all associations. Target key containment is ordered for the column path but allows extra segments. Row evidence is accepted from target keys or coordinate-matched row fields, then (post hoc) from section/scoped unit metadata and row identifier keys. Textual evidence is not header-origin provenance. The final row-path node is not always in the designated left-header columns. Do not report these metrics as structural precision, F1, exact semantic-path accuracy, or comparative structural superiority. No baseline structural evaluation is performed. Keep exclusions and denominators in all reporting.

The stored server outputs, original experiment inputs and full raw logs are not included here. Only the scripts, run guide and aggregate recorded counts are added.

## Coordinate-based header association evaluation

After the earlier structural stages, run the exact script used on the experiment server:

```bash
python experiments/structural_reference/evaluate_header_associations.py \
  --project /path/to/frozen/paper/project \
  --results /tmp/hrots_structural_eval \
  --out /tmp/hrots_header_associations
```

The evaluator checks frozen parser/dataset hashes and the previous audit, propagates source DOM coordinates through strings at runtime, verifies unchanged intermediate records, and matches the prior target coordinates, keys and values. It predicts independently of the reference headers. Output: header_association_metrics.json and header_association_details.jsonl. The output directory must not exist.

Explicit associations use the target key and applicable preceding Section/unit metadata. A separate post hoc contextual decoder also uses qualifying leading TH/row-scope fields to the left of the target in the same record and qualifying earlier body-TH origins in their keys. It uses original DOM information and is not a change to the RAG pipeline. For each target, the reference is the union of row and column origin coordinates excluding the target itself. TP/FP/FN are set intersection/differences; the metric measures combined coordinates, not separate row/column roles.

Recorded server run association_results_20261130_165929 (header_association_metrics.json): all 10,520 previously mapped cells in 95 tables traced, zero errors and zero cells flagged for unattributed fragments. Original eligible-cell coverage remains 95.01%; five unverified tables and 856 excluded origins are not scored.

| Metric | Explicit | Contextual decoder |
|---|---:|---:|
| TP / FP / FN | 29,173 / 129 / 15,255 | 39,358 / 129 / 5,070 |
| Micro precision | 99.56% | 99.67% |
| Micro recall | 65.66% | 88.59% |
| Micro F1 | 79.13% | 93.80% |
| Table macro precision | 99.35% | 99.46% |
| Table macro recall | 66.42% | 89.00% |
| Table macro F1 | 78.00% | 93.45% |
| Row-reference recall (micro) | 38.66% | 79.61% |
| Column-reference recall (micro) | 100.00% | 100.00% |
| Exact coordinate-set match (micro) | 18.17% | 60.67% |

HiTab is not independently annotated ground truth. FP means extra coordinates relative to that reference, not necessarily incorrect semantic relations. No baseline association F1 is evaluated. Recorded aggregate metrics come from the server log; full cell-level association details remain on the experiment server. Exact evaluator SHA-256: 702e1a4d57b12bb96dc72a0fecf421ab307e1882a064eb295d5dea71790012d8.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
