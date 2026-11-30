#!/usr/bin/env bash
# Run from repository root. Default is retrieval-only BM25; no LLM API calls.
set -euo pipefail
mode=${1:-skip}
retrieval=${2:-bm25}
k=${3:-5}
chunking=${4:-native-overflow}
case "$mode" in skip|openai) ;; *) echo 'mode must be skip or openai' >&2; exit 2;; esac
case "$retrieval" in bm25|bge-m3|text-embedding-3-small|text-embedding-3-large) ;; *) echo 'unsupported retrieval' >&2; exit 2;; esac
case "$chunking" in fixed|native-overflow) ;; *) echo 'unsupported chunking' >&2; exit 2;; esac
out="cell_qa_${mode}_${retrieval}_k${k}_${chunking}"
python experiments/evaluate_baselines.py \
 --dataset wtq=cell_qa_datasets/wtq.json --dataset hitab=cell_qa_datasets/hitab.json \
 --methods all --qa-mode "$mode" --model gpt-4o-mini --temperature 0 \
 --retrieval "$retrieval" --chunking "$chunking" --top-k "$k" \
 --chunk-tokens 512 --chunk-overlap 64 --context-budget 4096 --out-dir "$out"
python experiments/analyze_cell_qa.py \
 --dataset wtq=cell_qa_datasets/wtq.json --dataset hitab=cell_qa_datasets/hitab.json --results "$out"
