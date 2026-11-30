#!/usr/bin/env python3
"""Optional paid API judge. Use same judge for all compared responses."""
import argparse, json, os, sys
from pathlib import Path
from collections import defaultdict
from audit import ROOT,RS,records,table,dump
p=argparse.ArgumentParser();p.add_argument('--qa',action='append',required=True);p.add_argument('--judge-model',required=True);p.add_argument('--workers',type=int,default=2);p.add_argument('--out',required=True);p.add_argument('--confirm-api',action='store_true');a=p.parse_args()
if not a.confirm_api or not os.environ.get('OPENAI_API_KEY'):raise SystemExit('This sends questions and answers to the OpenAI API and may incur charges; set key and pass --confirm-api explicitly')
sys.path.insert(0,str(ROOT/'experiments'));from ai_judge import Judge,write_judged,settings
out=RS/a.out;out.mkdir(parents=True,exist_ok=True);judge=Judge(a.judge_model,RS/'judge_cache.sqlite3',a.workers);rows=[]
for path in a.qa:
    for r in records(path):
        if not all(k in r for k in ('question','gold','prediction')):raise ValueError('Normalize input to question/gold/prediction: '+path)
        rows.append({**r,'source_file':path})
if not rows:raise ValueError('Empty input')
if any(a.judge_model in (r.get('model'),r.get('actual_model')) for r in rows):raise ValueError('Judge must differ from answer model')
j,stats=judge.score(rows);write_judged(out/'qa_ai_judged.jsonl',j);dump(out/'judge_manifest.json',dict(settings=settings(a.judge_model),stats=stats,inputs=a.qa));groups=defaultdict(list)
for r in j:groups[(r['source_file'],r.get('dataset'),r.get('retriever'),r.get('method'))].append(r)
table(out/'semantic_summary.csv',[dict(source_file=k[0],dataset=k[1],retriever=k[2],method=k[3],n=len(v),semantic_accuracy=sum(r['judge_correct'] for r in v)/len(v),uncertain=sum(r['judge_verdict']=='uncertain' for r in v)) for k,v in groups.items()])
