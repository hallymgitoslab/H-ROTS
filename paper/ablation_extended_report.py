#!/usr/bin/env python3
"""Paired EM/NM and optional same-rubric semantic reporting. No API calls."""
import argparse, csv, hashlib, io, json
from collections import defaultdict, Counter
from pathlib import Path
import numpy as np
import run_ablation_extended as ext
n=ext.native
OUT=ext.OUT
FIELDS=('dataset','table_id','qid','question','gold','prediction')
COUNTS={'wtq':830,'hitab':919,'realhitbench':34}

def req(ok,msg):ext.require(ok,msg)
def norm(r,ret,method,variant):
    return dict(variant=variant,dataset=str(r['dataset']),table_id=str(r.get('id',r.get('table_id'))),qid=str(r['qid']),repeat=str(r.get('repeat',0)),retriever=ret,method=method,question=str(r['question']),gold=str(r['gold']),prediction=str(r['prediction']),exact=bit(r['exact']),numeric=bit(r['numeric']))
def bit(v):
    s=str(v).lower();req(s in ('1','0','1.0','0.0','true','false'),'Invalid binary value: '+s);return int(s in ('1','1.0','true'))
def key(r):return tuple(r[k] for k in ('dataset','table_id','qid','repeat','retriever','method'))
def label_id(r):return hashlib.sha256(json.dumps([r[k] for k in FIELDS],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def as_csv(rows):
    req(bool(rows),'Empty CSV');f=io.StringIO();w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows);return f.getvalue().encode()
def export():
    base=[norm(r,r['retriever'],r['method'],'control') for r in n.jsonl(n.RS/'v4_link/qa_26b.jsonl')]
    controls={key(r):r for r in base};req(len(controls)==len(base)==7132,'Invalid control count')
    rows=list(base);seen=set();groups=Counter()
    for flag in sorted((OUT/'native_v4').glob('qa/*/*/*/*/_verified.json')):
        meta=n.read(flag);ret,d,method=flag.parts[-5],flag.parts[-3],flag.parts[-2];v,m=method.split('__',1)
        req(v in ext.VAR and d in COUNTS and ret in ('bm25','bge-m3') and m in n.OURS,'Unexpected condition: '+str(flag))
        count=0
        for raw in n.jsonl(Path(meta['attempt'])/'evaluation/qa.jsonl'):
            r=norm(raw,ret,m,v);k=key(r);req(r['dataset']==d and k in controls and (v,k) not in seen,'Invalid/duplicate QA key')
            b=controls[k];req((r['question'],r['gold'])==(b['question'],b['gold']),'Question/gold mismatch')
            seen.add((v,k));rows.append(r);count+=1
        req(count==COUNTS[d],'Condition count mismatch');groups[v,d,ret,m]+=1
    req(len(groups)==24 and all(x==1 for x in groups.values()) and len(seen)==14264 and len(rows)==21396,'Incomplete paired QA coverage')
    for r in rows:r['review_id']=label_id(r)
    labels={r['review_id']:{'review_id':r['review_id'],**{k:r[k] for k in FIELDS},'verdict':'','reason':''} for r in rows}
    n.put(OUT/'responses.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode())
    n.put(OUT/'semantic_review_blank.csv',as_csv([labels[k] for k in sorted(labels)]))
    print('Exported',len(rows),'responses;',len(labels),'unique blinded scoring inputs (no semantic scores yet).')
    analyze(rows,None,20000,20261129)

def bootstrap(z,metric,iterations,seed):
    # A cluster contains every matched response of one table. Resample tables
    # independently within each dataset; pooled micro retains response weighting.
    groups=defaultdict(lambda:defaultdict(lambda:[0,0,0]))
    for b,a in z:
        g=groups[b['dataset']][b['table_id']];g[0]+=b[metric];g[1]+=a[metric];g[2]+=1
    rng=np.random.default_rng(seed);numer=np.zeros(iterations);denom=np.zeros(iterations)
    for d in sorted(groups):
        data=np.array([groups[d][t] for t in sorted(groups[d])],dtype=np.int64);count=len(data)
        for start in range(0,iterations,1000):
            end=min(start+1000,iterations);s=data[rng.integers(0,count,size=(end-start,count))].sum(axis=1)
            numer[start:end]+=s[:,1]-s[:,0];denom[start:end]+=s[:,2]
    ci=np.percentile(100*numer/denom,[2.5,97.5]);return float(ci[0]),float(ci[1])

def analyze(rows,labels,iterations,seed):
    if labels is not None:
        valid={'correct':1,'incorrect':0,'uncertain':0};expected={r['review_id']:r for r in rows};judged={}
        with Path(labels).open(encoding='utf-8-sig',newline='') as f:
            for l in csv.DictReader(f):
                i=l['review_id'];req(i in expected and i not in judged,'Unexpected/duplicate judgment '+i)
                req(all(l[k]==expected[i][k] for k in FIELDS),'Judgment identity mismatch '+i)
                verdict=l['verdict'].strip().lower();req(verdict in valid,'Missing/invalid verdict '+i);judged[i]=valid[verdict]
        req(set(judged)==set(expected),'Incomplete semantic labels; no mixed or partial scores')
        for r in rows:r['semantic']=judged[r['review_id']]
    controls={key(r):r for r in rows if r['variant']=='control'};groups=defaultdict(list)
    for a in rows:
        if a['variant']=='control':continue
        b=controls[key(a)]
        for d in (a['dataset'],'all'):
            for ret in (a['retriever'],'combined'):
                for m in (a['method'],'combined'):groups[a['variant'],d,ret,m].append((b,a))
    result=[]
    for (v,d,ret,m),z in sorted(groups.items()):
        for metric in ('exact','numeric') if labels is None else ('exact','numeric','semantic'):
            b=100*sum(x[metric] for x,y in z)/len(z);a=100*sum(y[metric] for x,y in z)/len(z)
            lo,hi=bootstrap(z,metric,iterations,seed)
            by_d=defaultdict(list);by_t=defaultdict(list)
            for x,y in z:by_d[x['dataset']].append((x,y));by_t[x['dataset'],x['table_id']].append((x,y))
            def macro(gs,i):return 100*sum(sum(pair[i][metric] for pair in g)/len(g) for g in gs.values())/len(gs)
            result.append(dict(variant=v,dataset=d,retriever=ret,method=m,metric=metric,n=len(z),tables=len(by_t),control_micro_pct=b,variant_micro_pct=a,delta_pp=a-b,ci95_low_pp=lo,ci95_high_pp=hi,control_dataset_macro_pct=macro(by_d,0),variant_dataset_macro_pct=macro(by_d,1),control_table_macro_pct=macro(by_t,0),variant_table_macro_pct=macro(by_t,1)))
    path=OUT/('paired_metrics_semantic.csv' if labels is not None else 'paired_metrics_em_nm.csv');n.put(path,as_csv(result));print(path)
    print('Individual percentile 95% CIs, stratified table-cluster bootstrap; exploratory, no multiplicity correction.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=('export','analyze'));p.add_argument('--labels');p.add_argument('--iterations',type=int,default=20000);p.add_argument('--seed',type=int,default=20261129);a=p.parse_args()
    if a.phase=='export':export()
    else:
        req(a.iterations>0,'Iterations must be positive');analyze(n.jsonl(OUT/'responses.jsonl'),a.labels,a.iterations,a.seed)
if __name__=='__main__':main()
