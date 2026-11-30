#!/usr/bin/env python3
"""Run configured local GPU jobs sequentially. No package installation or model pull."""
import json, subprocess, sys
from pathlib import Path
from audit import ROOT,PAPER,RS,table,records
c=json.loads(Path(sys.argv[1] if len(sys.argv)>1 else PAPER/'gpu.json').read_text());inp=json.loads((PAPER/'inputs.json').read_text());data=[z for k,v in inp['datasets'].items() for z in ('--dataset',k+'='+v)]
def run(*args):subprocess.run([sys.executable,str(PAPER/'gpu.py'),*args],cwd=ROOT,check=True)
url=c['url'];prompt=str(PAPER/'prompt.json')
if not Path(prompt).is_file():raise SystemExit('Create paper/prompt.json from the exact local evaluation prompt first')
if any('REPLACE' in str(v) for v in inp['datasets'].values()):raise SystemExit('Configure frozen datasets first')
if 'REPLACE' in json.dumps(c):raise SystemExit('Fill actual model IDs and historical context paths in gpu.json (disable unused job with null)')
if c.get('cross_model'):
    x=c['cross_model'];contexts=[z for v in x['contexts'] for z in ('--contexts',v)]
    run('replay',*data,*contexts,'--model',x['model'],'--url',url,'--prompt',prompt,'--workers',str(x.get('workers',2)),'--out','cross_model')
if c.get('ablation'):
    x=c['ablation'];common=x['evaluator_args'];model=x['model'];rows=[]
    if any(t in common for t in ('--retrieval','--dataset','--methods','--out-dir','--model','--qa-mode','--temperature','--judge-mode')):raise SystemExit('evaluator_args must contain only common retrieval/tokenization settings')
    for variant,parser in [('control',ROOT/'html_table.py'),('no_schema_refresh',PAPER/'variants'/'no_schema_refresh.py'),('no_td_inference',PAPER/'variants'/'no_td_inference.py')]:
        if variant!='control' and variant not in x.get('variants',[]):continue
        if not parser.is_file():raise SystemExit('Missing variant: '+str(parser))
        for ret in x['retrievers']:
            out=RS/'ablation'/variant/ret
            run('ablation','--parser',str(parser),'--model',model,'--url',url,'--prompt',prompt,'--',*data,'--methods','compact','fullpath','--retrieval',ret,*common,'--embedding-cache',str(RS/'ablation'/'embedding_cache.sqlite3'),'--out-dir',str(out))
            for r in records(str(out/'summary.csv')):rows.append(dict(variant=variant,retriever=ret,**{k:v for k,v in r.items() if k!='retriever'}))
    table(RS/'ablation'/'summary_all.csv',rows)
    controls={(r['dataset'],r['retriever'],r['method']):r for r in rows if r['variant']=='control'};delta=[]
    for r in rows:
        if r['variant']=='control':continue
        base=controls[(r['dataset'],r['retriever'],r['method'])];n=int(r['qa_n']);bn=int(base['qa_n']);d=dict(variant=r['variant'],dataset=r['dataset'],retriever=r['retriever'],method=r['method'],qa_n=n,control_qa_n=bn)
        for key in ('exact_match','numeric_match','recall_at_k','mrr_at_k'):
            d[key+'_delta_pp']=100*(float(r[key])-float(base[key])) if n==bn and r.get(key) not in (None,'') and base.get(key) not in (None,'') else None
        delta.append(d)
    table(RS/'ablation'/'delta.csv',delta)
