# Exploratory HiTab header-association comparison — server run 20261130_183501

Source: structural_comparison_results.tar.gz supplied from the original server. The original comparison script is compare_header_associations.py. The 52,600 per-cell records were independently re-aggregated and a paired table-cluster bootstrap was executed on the supplied archive. No LLM calls or GPU operations. No change to the frozen parser, datasets, original comparison output or prior QA results.

## Scope and provenance

- H-ROTS prior verified cohort: 10,520 mapped eligible cells, 95 tables, 44,428 reference associations.
- Common mapped subset: 8,577 cells, 93 tables, 35,160 reference associations.
- This cohort excludes the original 856 unresolved/merged origins and 552 eligible cells from five unverified tables; not a full 100-table structural accuracy result.
- HiTab dataset SHA-256: 204b0d0c2d33a1a62ecf7aa1dd46edd229b42a329f1ba86eb96d368d7c312f6e
- Prior association reference details SHA-256: 052c60a846c26f8932b08155e48b306b84dbb96e82044f43c8cfa572be543b80
- Comparison details.jsonl SHA-256: 8bcdf8c2f1e234f510f49934bc36ab8b3422b7fcfa05178e754fb7febeb685c1
- Frozen baseline serializations.jsonl SHA-256:
  - pandas_csv: 5f8476404d2baf1a8bc901ce52420124df306f72b4247eb211832b9a43a8d29d
  - tableprovider_nl_sep_pandas_adapter: c732cfe977a4fd8374aad47f56e93d8494a45f24e02c5bc6aea4fb77babc798f
  - ltem_official: b7ffc7b5ee13ecf8fdb031145841f93ed17cf3dec18451e37eda39d1967333b8
  - table2rules_official: f16823a8605d77476576251be6b7d041ce92e523b3a97ead18a861af8682dd4b

## Full prior cohort (abstentions as missing)

All metrics are micro-aggregated; percentages rounded from integer counts. Missing predictions are treated as empty sets for this conservative recovery score.

| Method | Mode | Mapped | TP | FP | FN | Precision % | Recall % | F1 % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H-ROTS | Explicit | 10520 | 29173 | 129 | 15255 | 99.56 | 65.66 | 79.13 |
| H-ROTS | Contextual | 10520 | 39358 | 129 | 5070 | 99.67 | 88.59 | 93.80 |
| LTEM | Column | 10520 | 22747 | 5793 | 21681 | 79.70 | 51.20 | 62.35 |
| LTEM | Contextual | 10520 | 35101 | 5793 | 9327 | 85.83 | 79.01 | 82.28 |
| Pandas CSV | Column | 10304 | 22315 | 5577 | 22113 | 80.01 | 50.23 | 61.71 |
| Pandas CSV | Contextual | 10304 | 34453 | 5577 | 9975 | 86.07 | 77.55 | 81.59 |
| TP NL-Sep | Column | 10304 | 22315 | 5577 | 22113 | 80.01 | 50.23 | 61.71 |
| TP NL-Sep | Contextual | 10304 | 34453 | 5577 | 9975 | 86.07 | 77.55 | 81.59 |
| Table2Rules | Rule (both modes) | 8651 | 32444 | 4179 | 11984 | 88.59 | 73.03 | 80.06 |

## Common mapped cells

| Method | Mode | TP | FP | FN | Precision % | Recall % | F1 % |
|---|---|---:|---:|---:|---:|---:|---:|
| H-ROTS | Explicit | 24639 | 81 | 10521 | 99.67 | 70.08 | 82.29 |
| H-ROTS | Contextual | 32210 | 81 | 2950 | 99.75 | 91.61 | 95.51 |
| LTEM / CSV / NL-Sep (each) | Column | 18916 | 4142 | 16244 | 82.04 | 53.80 | 64.98 |
| LTEM / CSV / NL-Sep (each) | Contextual | 28455 | 4142 | 6705 | 87.29 | 80.93 | 83.99 |
| Table2Rules | Rule (both modes) | 32222 | 4105 | 2938 | 88.70 | 91.64 | 90.15 |

## Paired table-cluster bootstrap

The adjacent bootstrap_header_associations.py script was executed using 20,000 replicates and seed 42. Within each scope, sample its represented tables with replacement, keep all evaluated cells per sampled table, apply the same draw to all methods, pool TP/FP/FN, compute micro-F1 and subtract baseline F1 from H-ROTS contextual F1. Individual 95% percentile intervals use floor indices of (B-1)*0.025 and (B-1)*0.975. No multiple-comparison correction. All differences below in percentage points.

| Scope | Baseline | Delta | 95% CI |
|---|---|---:|---|
| Full prior cohort | LTEM | +11.53 | [9.28, 13.93] |
| Full prior cohort | CSV | +12.22 | [9.65, 15.07] |
| Full prior cohort | NL-Sep | +12.22 | [9.65, 15.07] |
| Full prior cohort | Table2Rules | +13.75 | [9.53, 18.69] |
| Common mapped | LTEM | +11.52 | [8.93, 14.09] |
| Common mapped | CSV | +11.52 | [8.93, 14.09] |
| Common mapped | NL-Sep | +11.52 | [8.93, 14.09] |
| Common mapped | Table2Rules | +5.36 | [3.65, 7.18] |

Intervals are exploratory, not simultaneous or confirmatory. These are the newly reproduced script's intervals, replacing earlier preliminary rounded interval estimates.

## Reproduction

From repository root, with the original server details available:

```sh
python3 experiments/structural_reference/bootstrap_header_associations.py \
  --details paper/rs/structural_comparison_20261130_183501/details.jsonl \
  --out paper/rs/structural_bootstrap_reproduced \
  --replicates 20000 --seed 42
```

Outputs: recomputed_metrics.csv, paired_bootstrap.csv, manifest.json. Output directory must not exist. The cell-level source archive stays on the experiment server; only aggregates and code are published here.

## Interpretation and limitations

This is a post hoc source-aligned decoder comparison, not native parser inference F1, serialized-text-only recoverability, or an independent annotation of semantic truth. H-ROTS predictions reuse the existing coordinate-traced evaluation; the contextual decoder uses original DOM information. Positional baseline decoders use source row/column geometry and leading TH information; Table2Rules uses a different rule-based coordinate alignment. Thus decoder design and mapping coverage are confounded with representation. Common-support selection is also conditional on successful mapping, not an unbiased sample. CSV, NL-Sep and LTEM agree on common mapped cells because they use the same positional relation extraction. Table2Rules has higher explicit/rule F1 than H-ROTS explicit, and slightly higher common-subset recall than H-ROTS contextual. Table2Rules abstains on ambiguous alignments and two native flat fallback tables; CSV/NL-Sep each reject the same table on source-value alignment. A bootstrap interval cannot eliminate these design limitations. Report as supplementary exploratory source-assisted recovery evidence only, not proof of intrinsic structural superiority.
