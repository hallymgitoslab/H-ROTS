# Dynamic body context ablation — 2026-12-09

This is a separate, newly executed paired experiment, not a replacement for the historical V4 control. Both the original control and the ablated variant were generated under the same new-run settings. The historical control was unavailable on the execution host.

## Configuration

- 300 indexed tables; 209 evaluated tables; 1,783 direct-lookup questions (WTQ 830, HiTab 919, RealHiTBench 34).
- Gemma 4 26B (Ollama model ID prefix 001e5dafc3c7), Ollama 0.40.8; six RTX 3090 GPUs.
- BM25 and BGE-M3 (revision 5617a9f61b028005a4858fdac845db406aefb181).
- Compact and FullPath; 512-token chunks, 64-token overlap, top 5, 4096-token retrieval budget; 8192 model context, 256 output tokens.
- 24 verified QA conditions; 14,264 responses; 7,132 matched control/ablation pairs.
- Individual percentile 95% confidence intervals from 20,000 paired table-cluster bootstrap replicates stratified by dataset, seed 20261129. Subgroup intervals are exploratory and not multiplicity adjusted.

The original parser is unchanged. The ablation disables selected body-level header, section and unit transitions, retaining initial context and both serialization modes. It is a joint rule-group intervention, not removal of all source-cell identity tracking.

## CPU diagnostic

| Dataset | Indexed tables | Changed with no dynamic body context (each mode) | Changed with no origin transition guards (each mode) |
|---|---:|---:|---:|
| WTQ | 100 | 15 | 0 |
| HiTab | 100 | 33 | 0 |
| RealHiTBench | 100 | 9 | 0 |
| Total | 300 | 57 | 0 |

The origin-guard variant produced identical text in both modes on this sample; no separate GPU run was performed for that variant. This does not establish that source-cell identities or guards are unnecessary in general.

## Main results

| Metric / subset | Pairs | Control (%) | Ablated (%) | Delta (pp) | Individual 95% CI (pp) |
|---|---:|---:|---:|---:|---|
| Pooled EM | 7132 | 79.46 | 77.79 | -1.67 | [-2.98, -0.47] |
| Pooled NM | 7132 | 79.58 | 77.92 | -1.67 | [-2.98, -0.47] |
| WTQ EM | 3320 | 80.51 | 80.30 | -0.21 | [-1.22, 0.79] |
| HiTab EM | 3676 | 79.27 | 76.25 | -3.02 | [-5.50, -0.90] |
| RealHiTBench EM | 136 | 58.82 | 58.09 | -0.74 | [-2.68, 0.00] |
| BM25 EM | 3566 | 79.56 | 77.79 | -1.77 | [-3.15, -0.53] |
| BGE-M3 EM | 3566 | 79.36 | 77.79 | -1.57 | [-3.00, -0.25] |
| Compact EM | 3566 | 79.70 | 78.38 | -1.32 | [-2.87, 0.11] |
| FullPath EM | 3566 | 79.22 | 77.20 | -2.02 | [-3.37, -0.76] |

EM: 293 correct-to-incorrect transitions, 174 incorrect-to-correct transitions, net loss of 119 correct responses. UNKNOWN responses increased from 442 to 538.

## Preliminary hybrid semantic assessment

2,447 unique scoring inputs: 1,596 normalized exact-match acceptances, 280 literal UNKNOWN rejections and 571 ChatGPT-reviewed remaining inputs. 39 uncertain judgments were assigned no credit. Occurrences are weighted in the response-level metric.

Pooled preliminary semantic accuracy: 90.80% vs 88.38%, delta -2.43 pp, individual 95% CI [-3.98, -1.09]. HiTab: 92.22% vs 87.79%, delta -4.43 pp, individual 95% CI [-7.39, -2.02].

This is a hybrid protocol, distinct from the manuscript's original direct-LLM assessment. Do not pool the scores or treat the protocols as identical. No independent human validation of these new judgments has been performed.

## Files

- [Full original EM/NM aggregate CSV (72 rows)](paired_metrics_em_nm.csv)
- [Full original preliminary hybrid semantic aggregate CSV (36 rows)](dynamic_semantic_hybrid_metrics.csv)
- [Suggested manuscript supplement](manuscript_supplement.md)
- [Fresh paired experiment runner](../../run_dynamic_fresh.py)
- [Variant generation / historical extension helper](../../run_ablation_extended.py)
- [Paired statistics and reporting helper](../../ablation_extended_report.py)

The two helper scripts and the two aggregate CSVs are byte-identical to the supplied artifacts (Git blob hashes verified). The fresh runner is reconstructed from the exact terminal command supplied for the completed run; its server-side file hash has not been independently checked. No DOCX is included.

## Reproduction

From repository root, with the frozen evaluation inputs and existing native V4 dependencies available:

```sh
python3 paper/run_dynamic_fresh.py prepare
export BGE_REVISION=5617a9f61b028005a4858fdac845db406aefb181
python3 -u paper/run_dynamic_fresh.py run
python3 paper/run_dynamic_fresh.py report
```

Local outputs are written to paper/rs/dynamic_fresh_v1; generated parser variants are stored under paper/variants. The fresh runner does not require the missing historical V4 control configuration. The older run_ablation_extended.py preflight/run phases do require the historical configuration; use the fresh runner for this experiment.

## Provenance and data availability

The public commit includes aggregate statistics, reproduction scripts and manuscript text only. The question/answer-bearing raw response and review records remain in the supplied local artifacts and are not published here: verify third-party source-data redistribution conditions before public release. See [dataset rights](../../../dataset/README.md). The original launch metadata is retained locally.

Expected SHA-256 hashes of original artifacts:

- responses.jsonl: cd958ac0a7e9abd73d9079aa98c1b7fba1970eafbdb9fd73f8949f96c7239056
- paired_metrics_em_nm.csv: a2a323666dda867fd5c2237fe01ab52236ce83607a024ec76a6cb55a4f2a0715
- semantic_review_blank.csv: f96f094f8cc7cbd5b18d4a0aa742e88e742e230db49f7123835ae40a955cede0
- launch.json: a8c4731e3c5a3f840ab5c14b1befb248b86cd425664797fad3910323c3234a38
- dynamic_semantic_hybrid_review.csv: addf0739b448d3333d53fd4a20987429c34abd535376861ef97c1f4dc77fd377
- dynamic_semantic_hybrid_metrics.csv: 7e559a4ba7c14cf59aec776ad05c02a5e79af54ae213882301d1e62c5bdd7848

Parser SHA-256: 84d5e83d82e4d5b0261f234b653a9c106b796f89d77feb9ebad012bc0c8a128f. The supplied source snapshot matches the paper-branch Git blobs for html_table.py (ef5bbabbd1951d51cc86dc8d30077e597e06ef2b) and paper/run_native_gpu_v4.py (bbe3e365f9d1231ced3d46095371d54bad5c44f8). The server native V4 runner has not been independently hash-verified against the public branch.

No claim is made that every individual disabled rule improves accuracy or that the results generalize to every dataset.
