#!/usr/bin/env python3
"""Recompute paired table-cluster bootstrap of micro association F1.
Input: details.jsonl from compare_header_associations.py. CPU only.
Percentile intervals are individual, unadjusted, exploratory.
"""
import argparse, csv, hashlib, json, random
from collections import defaultdict
from pathlib import Path

METHODS = ('hrots', 'ltem_official', 'pandas_csv', 'tableprovider_nl_sep_pandas_adapter', 'table2rules_official')
MODES = ('explicit', 'contextual')

def f1(v):
    tp, fp, fn = v
    d = 2*tp+fp+fn
    return 2*tp/d if d else 0.0

def main():
    p=argparse.ArgumentParser(); p.add_argument('--details',type=Path,required=True); p.add_argument('--out',type=Path,required=True); p.add_argument('--replicates',type=int,default=20000); p.add_argument('--seed',type=int,default=42); a=p.parse_args()
    assert a.replicates>=100
    records={m:{} for m in METHODS}; gt={}
    with a.details.open(encoding='utf-8') as f:
        for line in f:
            if not line.strip(): continue
            r=json.loads(line); m=r['method']; k=(r['table_id'],tuple(r['cell'])); ref={tuple(x) for x in r['reference']}
            assert k not in records[m] and (k not in gt or gt[k]==ref)
            gt[k]=ref; records[m][k]=r
    assert len(gt)==10520 and len({k[0] for k in gt})==95 and sum(map(len,gt.values()))==44428
    assert all(set(v)==set(gt) for v in records.values())
    common={k for k in gt if all(records[m][k]['mapped'] for m in METHODS)}; assert len(common)==8577
    results=[]; metrics=[]
    for scope,keys in [('all_abstain_as_missing',set(gt)),('common_mapped',common)]:
        tables=sorted({k[0] for k in keys}); counts={m:{mode:defaultdict(lambda:[0,0,0]) for mode in MODES} for m in METHODS}
        for k in keys:
            for m in METHODS:
                r=records[m][k]
                for mode in MODES:
                    pred={tuple(x) for x in r[mode]} if r['mapped'] else set(); ref=gt[k]; v=counts[m][mode][k[0]]
                    for i,n in enumerate((len(pred&ref),len(pred-ref),len(ref-pred))): v[i]+=n
        for m in METHODS:
            for mode in MODES:
                v=[sum(counts[m][mode][t][i] for t in tables) for i in range(3)]; metrics.append(dict(scope=scope,method=m,mode=mode,cells=len(keys),tables=len(tables),mapped=sum(records[m][k]['mapped'] for k in keys),tp=v[0],fp=v[1],fn=v[2],f1=f1(v)))
        vectors={m:[counts[m]['contextual'][t] for t in tables] for m in METHODS}; rng=random.Random(a.seed); sims={m:[] for m in METHODS[1:]}; n=len(tables)
        obs={m:f1([sum(v[i] for v in vectors[m]) for i in range(3)]) for m in METHODS}
        for _ in range(a.replicates):
            idx=rng.choices(range(n),k=n); vals={}
            for m in METHODS:
                v=vectors[m]; t=p=f=0
                for j in idx: x,y,z=v[j]; t+=x; p+=y; f+=z
                vals[m]=f1((t,p,f))
            for m in sims: sims[m].append(100*(vals['hrots']-vals[m]))
        for m,sim in sims.items():
            sim.sort(); results.append(dict(scope=scope,baseline=m,cells=len(keys),tables=n,replicates=a.replicates,seed=a.seed,delta_pp=100*(obs['hrots']-obs[m]),ci_low_pp=sim[int(.025*(len(sim)-1))],ci_high_pp=sim[int(.975*(len(sim)-1))]))
    a.out.mkdir(parents=True,exist_ok=False)
    for name,rr in [('paired_bootstrap.csv',results),('recomputed_metrics.csv',metrics)]:
        with (a.out/name).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
    (a.out/'manifest.json').write_text(json.dumps(dict(details_sha256=hashlib.sha256(a.details.read_bytes()).hexdigest(),rows=sum(map(len,records.values())),replicates=a.replicates,seed=a.seed,method='paired nonparametric table-cluster bootstrap of contextual micro-F1 difference; common scope samples only tables represented there; floor-index percentile intervals, unadjusted'),indent=2)+'\n')
    for r in results: print(r)
if __name__=='__main__': main()
