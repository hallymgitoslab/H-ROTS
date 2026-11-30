#!/usr/bin/env python3
"""Score format-specific predictions for table_complexity_probe.jsonl.

Predictions: JSONL one record per question with {"id": "S01-Q1", "prediction": "..."}.
This is *exact-match* accuracy after whitespace/case/terminal punctuation cleanup;
use manual review for paraphrase, partial answers, and evidence correctness.
Usage:
  python score_table_probe.py --gold table_complexity_probe.jsonl \
    --pred ours=ours_answers.jsonl --pred json=json_answers.jsonl \
    --pred csv=csv_answers.jsonl --pred htmlrag=htmlrag_answers.jsonl
"""
import argparse,collections,json,re

def read_rows(path):
    with open(path,encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]

def norm(s):
    return re.sub(r'\s+','',str(s or '').strip().casefold().strip('.!?。！？'))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--gold',default='table_complexity_probe.jsonl')
    p.add_argument('--pred',action='append',required=True,help='name=file.jsonl (repeat per format)')
    args=p.parse_args()
    gold=read_rows(args.gold)
    pred_sets={}
    for spec in args.pred:
        name,path=spec.split('=',1)
        rows=read_rows(path)
        pred_sets[name]={row['id']:row.get('prediction','') for row in rows}
    for name,pred in pred_sets.items():
        print('\n===',name,'===')
        for tier in ['simple','medium','complex','all']:
            subset=gold if tier=='all' else [r for r in gold if r['complexity']==tier]
            correct=sum(norm(pred.get(r['id']))==norm(r['answer']) for r in subset)
            missing=sum(r['id'] not in pred for r in subset)
            print(f'{tier:7}: {correct}/{len(subset)} ({100*correct/len(subset):.1f}%)',f'missing={missing}')
        print('wrong IDs:',', '.join(r['id'] for r in gold if norm(pred.get(r['id']))!=norm(r['answer'])) or 'none')
if __name__=='__main__':main()