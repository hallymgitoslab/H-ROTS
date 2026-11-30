# Table RAG cell-lookup evaluation dataset (frozen v3 snapshot)

This directory preserves the recovered evaluation inputs used in the `rag_parallel_20261125_093816` experiment, as supplied by the repository owner. These are derived lookup QA datasets, not the official WTQ or HiTab question sets. Do not change questions, answers, ordering or HTML in this snapshot when reproducing the reported experiments.

| File | Source tables | QA pairs |
|---|---:|---:|
| wtq.json | 100 | 830 |
| hitab.json | 100 | 919 |
| Total | 200 | 1,749 |

Each record includes a table ID, title, HTML and a list of QA records with question ID, question and answer. Original uploaded bytes are preserved, including any additional fields. The files also match the recovered `rag_cell_qa_datasets_v3_recovered.zip` supplied for evaluation. Verify locally from the repository root:

```sh
(cd dataset && sha256sum -c SHA256SUMS)
```

## Generation and evaluation scope

The repository's [generation script](../experiments/generate_rag_cell_qa.py) and [independent HTML geometry parser](../experiments/rag_qa_source.py) implement source-grounded natural-language direct-cell lookup generation and independent review without using proposed serializer outputs. The available snapshot was recovered from prior evaluation artifacts; the original generation manifest, evidence annotations, exact model settings and original generation-time hashes are not included. Current generator code is not proof of the precise historical generation configuration.

The benchmark measures direct factual cell lookup, not general table reasoning or the official dataset leaderboards. It excludes questions requiring computation by design; synthetic questions may still be ambiguous or imperfect. The same frozen inputs are intended for every serializer/retriever. Keep any future corrected dataset as a separate version.

## Example evaluation

From the repository root, with dependencies installed and OPENAI_API_KEY set:

```sh
python3 experiments/evaluate_baselines.py \
  --dataset wtq=dataset/wtq.json \
  --dataset hitab=dataset/hitab.json \
  --methods compact fullpath \
  --qa-mode openai --model gpt-4o \
  --judge-mode openai --judge-model gpt-4.1-2025-04-14 \
  --judge-workers 4 --temperature 0 \
  --retrieval bm25 --chunking record-aware \
  --top-k 5 --chunk-tokens 512 --chunk-overlap 64 \
  --context-budget 4096 --out-dir dataset_repro_bm25
```

For full reproduction, record the actual evaluator commit, dependency and model versions, remaining methods and retrievers, and archived responses/judgments. Hosted API responses need not be identical even at temperature zero.

## Sources and rights

* WikiTableQuestions: Panupong Pasupat and Percy Liang, *Compositional Semantic Parsing on Semi-Structured Tables* (ACL 2015), [upstream repository](https://github.com/ppasupat/WikiTableQuestions), [upstream CC BY-SA 4.0 license](https://github.com/ppasupat/WikiTableQuestions/blob/master/LICENSE). Source tables originate from Wikipedia; retain applicable contributor attribution and original content licensing. The derived QA pairs are not the original WTQ questions.
* HiTab: Zhoujun Cheng et al., *HiTab: A Hierarchical Table Dataset for Question Answering and Natural Language Generation* (ACL 2022), [upstream repository](https://github.com/microsoft/HiTab), [Computational Use of Data Agreement v1.0](https://github.com/microsoft/HiTab/blob/main/LICENSE). Source collections include Statistics Canada, NSF and Wikipedia/ToTTo. HiTab data may be used and redistributed only in accordance with the C-UDA, including downstream terms and preservation of all received attribution. See upstream license sections 2 and 3.

The source-data rights are separate from the repository's software license. This snapshot is staged for private research reproducibility, not an unconditional public release. Before public redistribution, verify all upstream attribution, source-specific rights and the mechanism for binding recipients to C-UDA terms. No additional rights to third-party source material are asserted.

## License

The original H-ROTS software and original project documentation are licensed under the [Apache License 2.0](../LICENSE) (SPDX: Apache-2.0). Third-party datasets, source tables, materials, and dependencies retain their original licenses and applicable use and redistribution conditions. This license does not grant additional rights to those materials. See [dataset/README.md](../dataset/README.md) for source-data rights.

## Acknowledgments (지원 및 사사)

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
