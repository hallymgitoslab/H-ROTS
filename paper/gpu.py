#!/usr/bin/env python3
"""Local OpenAI-compatible generation on frozen contexts, and controlled ablations."""
import argparse, functools, hashlib, json, os, runpy, sys, time, unicodedata
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from audit import ROOT, RS, canon, datasets, dump, ident, named, pick, records, sha, table
METHODS=('compact','fullpath','pandas_csv','table2rules_official','ltem_official')
def norm(s):return ' '.join(unicodedata.normalize('NFC',str(s)).split()).casefold()
def number(s):
    import re
    s=norm(s).replace('−','-')
    if re.fullmatch(r'[+-]?\d{1,3}(,\d{3})+(\.\d+)?',s):s=s.replace(',','')
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?',s):return None
    try:return Decimal(s)
    except InvalidOperation:return None
def scores(p,g):
    em=norm(p)==norm(g);x,y=number(p),number(g);return em,em or (x is not None and y is not None and abs(x-y)<=max(Decimal('0.000001'),abs(y)*Decimal('0.000001')))
def prompt(a):
    cfg=json.loads(Path(a.prompt).read_text());assert isinstance(cfg['system'],str) and '{context}' in cfg['user_template'] and '{question}' in cfg['user_template'];return cfg
def messages(cfg,c,q):return [{'role':'system','content':cfg['system']},{'role':'user','content':cfg['user_template'].replace('{context}',c).replace('{question}',q)}]
def answer(a,msg,cfg):
    extra=cfg.get('generation',{});payload={**extra,'model':a.model,'messages':msg,'temperature':extra.get('temperature',0),'stream':False};headers={'Content-Type':'application/json'}
    if os.environ.get('PAPER_LLM_API_KEY'):headers['Authorization']='Bearer '+os.environ['PAPER_LLM_API_KEY']
    for attempt in range(4):
        try:
            with urlopen(Request(a.url,data=json.dumps(payload).encode(),headers=headers),timeout=a.timeout) as f:r=json.load(f)
            ch=r['choices'][0];p=ch['message'].get('content');
            if not isinstance(p,str):raise ValueError('Missing response content')
            return p,r.get('usage',{}),r.get('model',a.model),ch.get('finish_reason')
        except HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt==3:raise
        except (URLError,TimeoutError):
            if attempt==3:raise
        time.sleep(2**attempt)
def replay(a):
    d=datasets(a.dataset);cfg=prompt(a);methods={canon(x) for x in a.methods};gold={};qid_alias={}
    for (ds,tid),r in d.items():
        for j,q in enumerate(r.get('qas',[])):
            qid=str(pick(q,'qid','question_id',default=j));k=(ds,tid,qid);gold[k]=(str(q['question']),str(q['answer']));qid_alias.setdefault((ds,tid,str(q['question'])),[]).append(k)
    if not gold:raise ValueError('No QA in source datasets')
    jobs={};retrievers=set()
    for spec in a.contexts:
        ret,path=named(spec);retrievers.add(ret)
        for r in records(path):
            m=canon(pick(r,'method','serializer','representation'));actual=str(pick(r,'retriever','retrieval',default=ret)).lower()
            if m not in methods or actual!=ret:continue
            ds,tid=ident(r);q=str(pick(r,'question','query',default=''));qid=str(pick(r,'qid','question_id',default=''));k=(ds,tid,qid)
            if k not in gold:
                kk=qid_alias.get((ds,tid,q),[])
                if len(kk)!=1:raise ValueError('Unmatched context QA '+str(k))
                k=kk[0]
            qq,g=gold[k]
            if q and q!=qq:raise ValueError('Context question mismatch '+str(k))
            c=pick(r,'context','retrieval_context','context_text','prompt_context');msg=r.get('messages')
            if isinstance(msg,str):msg=json.loads(msg)
            if msg is None:
                if not isinstance(c,str):raise ValueError('Missing frozen context '+str(k))
                msg=messages(cfg,c,qq)
            if not isinstance(msg,list):raise ValueError('Invalid messages')
            j=(*k,ret,m);job=dict(dataset=ds,table_id=tid,qid=k[2],retriever=ret,method=m,question=qq,gold=g,messages=msg,context_sha256=sha(c) if isinstance(c,str) else None)
            if j in jobs and jobs[j]!=job:raise ValueError('Conflicting context '+str(j))
            jobs[j]=job
    expected={(ds,tid,qid,ret,m) for ds,tid,qid in gold for ret in retrievers for m in methods};missing=expected-set(jobs);extra=set(jobs)-expected
    out=RS/a.out;out.mkdir(parents=True,exist_ok=True);dump(out/'coverage.json',dict(expected=len(expected),available=len(jobs),missing=[list(x) for x in sorted(missing)],extra=[list(x) for x in sorted(extra)]))
    if missing or extra:raise ValueError('Coverage mismatch; see coverage.json; do not compare partial conditions')
    selected=[jobs[k] for k in sorted(jobs)];selected=selected[:a.limit] if a.limit else selected
    conf=dict(model=a.model,url=a.url,prompt=cfg,methods=sorted(methods),contexts=a.contexts,limit=a.limit,jobs_sha256=sha(json.dumps(selected,sort_keys=True,ensure_ascii=False)))
    manifest=out/'manifest.json'
    if manifest.exists() and json.loads(manifest.read_text())!=conf:raise ValueError('Output directory contains different experiment')
    dump(manifest,conf);journal=out/'qa.jsonl';done={}
    if journal.exists():
        for r in records(str(journal)):done[r['cache_key']]=r
    def work(job):
        key=sha(json.dumps([conf['model'],cfg,job],ensure_ascii=False,sort_keys=True))
        if key in done:return None
        p,u,actual,finish=answer(a,job['messages'],cfg);em,nm=scores(p,job['gold']);return {**job,'cache_key':key,'prediction':p,'exact':em,'numeric':nm,'model':a.model,'actual_model':actual,'finish_reason':finish,'usage':u}
    with journal.open('a',encoding='utf-8') as f,ThreadPoolExecutor(max_workers=a.workers) as ex:
        # Process small batches so a failure does not launch the entire remaining workload.
        for start in range(0,len(selected),max(a.workers*4,1)):
            for r in ex.map(work,selected[start:start+max(a.workers*4,1)]):
                if r is not None:f.write(json.dumps(r,ensure_ascii=False)+'\n');f.flush();done[r['cache_key']]=r
            if start%max(a.workers*40,1)==0:print(f'{len(done)}/{len(selected)}',flush=True)
    groups=defaultdict(list)
    for r in done.values():groups[r['dataset'],r['retriever'],r['method']].append(r)
    table(out/'summary.csv',[dict(dataset=k[0],retriever=k[1],method=k[2],n=len(v),em=sum(r['exact'] for r in v)/len(v),numeric=sum(r['numeric'] for r in v)/len(v),length_truncated=sum(r.get('finish_reason')=='length' for r in v)) for k,v in sorted(groups.items())]);print('Saved',out)
def ablate(a):
    cfg=prompt(a);path=Path(a.parser).resolve();sys.path.insert(0,str(ROOT/'experiments'));sys.path.insert(0,str(ROOT));import importlib.util
    s=importlib.util.spec_from_file_location('html_table',path);m=importlib.util.module_from_spec(s);sys.modules['html_table']=m;s.loader.exec_module(m)
    ev=runpy.run_path(str(ROOT/'experiments'/'evaluate_baselines.py'),run_name='paper_evaluator');gl=ev['main'].__globals__;original=gl['run'];gl['SYSTEM']=cfg['system']
    def local_answer(model,temperature,context,question):
        p,u,actual,finish=answer(a,messages(cfg,context,question),cfg)
        if finish=='length':print('WARNING: answer truncated',file=sys.stderr)
        return p,u,actual
    gl['run']=functools.partial(original,answer_fn=local_answer);args=list(a.args)
    if args and args[0]=='--':args.pop(0)
    if any(x in args for x in ('--model','--qa-mode','--temperature')):raise ValueError('Use wrapper model and prompt generation temperature')
    if '--out-dir' not in args:raise ValueError('Supply --out-dir paper/rs/...')
    out=Path(args[args.index('--out-dir')+1]).resolve()
    if RS.resolve() not in out.parents:raise ValueError('Ablation output must be under paper/rs')
    conf=dict(parser_sha256=sha(path.read_bytes()),prompt=cfg,model=a.model,url=a.url,evaluator_sha256=sha((ROOT/'experiments'/'evaluate_baselines.py').read_bytes()),arguments=args)
    mf=out/'paper_wrapper_manifest.json'
    if mf.exists() and json.loads(mf.read_text())!=conf:raise ValueError('Output directory already contains another wrapper configuration')
    dump(mf,conf)
    # Local control and variants must use this same wrapper and settings.
    sys.argv=['evaluate_baselines.py','--qa-mode','openai','--model',a.model,'--judge-mode','off','--temperature',str(cfg.get('generation',{}).get('temperature',0)),*args];ev['main']()
def main():
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True);r=sp.add_parser('replay');r.add_argument('--dataset',action='append',required=True);r.add_argument('--contexts',action='append',required=True);r.add_argument('--methods',nargs='+',default=list(METHODS));r.add_argument('--workers',type=int,default=2);r.add_argument('--limit',type=int);r.add_argument('--out',required=True);b=sp.add_parser('ablation');b.add_argument('--parser',required=True);b.add_argument('args',nargs=argparse.REMAINDER)
    for x in (r,b):x.add_argument('--model',required=True);x.add_argument('--url',required=True);x.add_argument('--prompt',required=True);x.add_argument('--timeout',type=int,default=300)
    a=p.parse_args();{'replay':replay,'ablation':ablate}[a.cmd](a)
if __name__=='__main__':main()
