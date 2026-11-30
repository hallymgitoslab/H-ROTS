#!/usr/bin/env bash
# Existing native-overflow evaluator is intentionally left untouched.
set -euo pipefail
mode=${1:-skip}
retrieval=${2:-bm25}
k=${3:-5}
chunking=${4:-native-overflow}
datasets=${5:-rag_cell_qa_datasets}
model=${RAG_QA_MODEL:-gpt-4o-mini}
case "$mode" in skip|openai) ;; *) echo 'mode must be skip or openai' >&2; exit 2;; esac
case "$retrieval" in bm25|bge-m3|text-embedding-3-small|text-embedding-3-large) ;; *) echo 'unsupported retrieval' >&2; exit 2;; esac
case "$chunking" in fixed|native-overflow) ;; *) echo 'unsupported chunking' >&2; exit 2;; esac
[[ "$k" =~ ^[1-9][0-9]*$ ]] || { echo 'K must be positive' >&2; exit 2; }
# Fail closed unless question generation has finished and the dataset is unchanged.
fingerprint=$(python - "$datasets" "$model" <<'PY'
import sys, json, hashlib
from pathlib import Path
p=Path(sys.argv[1]);model=sys.argv[2]
m=json.loads((p/'generation_manifest.json').read_text(encoding='utf-8'))
c=json.loads((p/'generation_config.json').read_text(encoding='utf-8'))
if m.get('status')!='complete': raise SystemExit('Dataset not frozen')
if hashlib.sha256(json.dumps(c,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()!=m['config_sha256']:raise SystemExit('Config hash mismatch')
if model in (c['generator_model'],c['reviewer_model']):raise SystemExit('QA model must be distinct from generation/review models')
for name in ('wtq','hitab'):
    if hashlib.sha256((p/(name+'.json')).read_bytes()).hexdigest()!=m['output_sha256'][name]:raise SystemExit('Frozen dataset hash mismatch: '+name)
print(hashlib.sha256(json.dumps([m['output_sha256'],model],sort_keys=True).encode()).hexdigest()[:12])
PY
)
out="rag_cell_qa_${fingerprint}_${mode}_${retrieval}_k${k}_${chunking}"
python experiments/evaluate_baselines.py \
 --dataset "wtq=$datasets/wtq.json" --dataset "hitab=$datasets/hitab.json" \
 --methods all --qa-mode "$mode" --model "$model" --temperature 0 \
 --retrieval "$retrieval" --chunking "$chunking" --top-k "$k" \
 --chunk-tokens 512 --chunk-overlap 64 --context-budget 4096 --out-dir "$out"
python experiments/analyze_rag_cell_qa.py \
 --dataset "wtq=$datasets/wtq.json" --dataset "hitab=$datasets/hitab.json" --results "$out"
