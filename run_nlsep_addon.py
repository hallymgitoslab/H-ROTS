#!/usr/bin/env python3
"""Run from original H-ROTS project root. Isolated NL-Sep extension."""
import argparse, importlib.util, json, os, re, subprocess, sys
from pathlib import Path
from urllib.request import build_opener, ProxyHandler
from importlib.metadata import version
ROOT=Path.cwd().resolve(); W=ROOT/'paper/rs/nlsep_addon'
M='tableprovider_nl_sep_pandas_adapter'; METHODS=(M,)
ORIG=('proposed_fullpath','proposed_compact','pandas_csv','table2rules_official','ltem_official')
JOBS=[('hctqa',512),('hctqa',256),('hctqa',128),('aitqa',512),('aitqa',256),('aitqa',128)]
def req(ok,msg):
    if not ok: raise RuntimeError(msg)
def load(p,name):
    spec=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(spec); sys.modules[name]=m; spec.loader.exec_module(m); return m
def change(s,a,b):
    req(s.count(a)==1,'Unexpected source: '+a); return s.replace(a,b)
def read(p): return json.loads(Path(p).read_text())
def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists(): req(p.read_text()==s,'Existing file differs: '+str(p))
    else: p.write_text(s)
def external(ds,size):
    tag=f'{ds}_c{size}'; p=ROOT/(f'run_{ds}_v4.py' if size==512 else f'run_{tag}_v4.py')
    s=p.read_text(); origpath=f'paper/rs/{ds}_external/v4_'+('native' if size==512 else f'c{size}')
    s=change(s,origpath,f'paper/rs/nlsep_addon/{tag}')
    s=change(s,'METHODS='+repr(ORIG).replace(', ',','),'METHODS='+repr(METHODS))
    s=change(s,'s=ext.patch(s)','ext.METHODS=METHODS; s=ext.patch(s)')
    s=change(s,'assert len(jobs)==5 and','assert len(jobs)==1 and')
    s=change(s,'METHODS[:2]',repr(ORIG[:2]))
    a="            package={'pandas_csv':'pandas','table2rules_official':'table2rules','ltem_official':'ltem-core'}[m]\n            req(mm['version']==version(package),'Serialization package version changed: '+package)"
    b="            old=read(root/'local_gemma_cell_lookup/config.json'); base=Path(old.get('source',str(root/'experiment_20261126_041724')))\n            if not (base/'preprocessed').is_dir(): base=root/'experiment_20261126_041724'\n            ref=read(base/'preprocessed/wtq/manifest.json')['methods'][m]\n            for k in ('commit','source_sha256','pandas_version','api','options','input_adapter'):\n                req(mm[k]==ref[k],'NL-Sep historical serializer mismatch: '+k)"
    s=change(s,a,b)
    n=478 if ds=='aitqa' else 102
    s=change(s,f'len(data)=={45*n} and len(frozen)==15',f'len(data)=={9*n} and len(frozen)==3')
    s=change(s,"'conditions':45","'conditions':9"); s=change(s,"'retrieval_context_sets':len(frozen)","'retrieval_context_sets':len(frozen)")
    s=change(s,f'45 conditions; {45*n} planned responses',f'9 conditions; {9*n} planned responses')
    q=W/'wrappers'/f'{tag}.py'; compile(s,str(q),'exec'); write(q,s); return q

def main_runners():
    native=load(ROOT/'paper/run_native_gpu_v4.py','nl_native'); emb=load(ROOT/'paper/run_qwen_embedding_v4.py','nl_emb')
    native.WORK=W/'main_work'; emb.METHODS=METHODS
    raw=native.RUN.read_text(); cross=native.patched_runner(raw,native.QWEN,METHODS)
    qwork=W/'embedding'; qrun=emb.patch(raw); qrun=change(qrun,'assert len(jobs)==15,len(jobs)','assert len(jobs)==3,len(jobs)')
    shim=qwork/'qwen_evaluator.py'; ep=ROOT/'paper/run_qwen_embedding_v4.py'
    code=f"import importlib.util,sys\nfrom pathlib import Path\ns=importlib.util.spec_from_file_location('nlsep_qeval',{str(ep)!r})\nm=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m)\nm.WORK=Path({str(qwork)!r})\nm.evaluate()\n"
    qrun=change(qrun,"str(a.root/'paper/run_qwen_embedding_v4.py')",repr(str(shim)))
    for p,s in [(W/'main_work/runner_cross.py',cross),(qwork/'runner.py',qrun),(shim,code)]: compile(s,str(p),'exec');write(p,s)
    return native,emb

def main_prepare(native,emb):
    c=native.read(native.CFG); v4=native.check(c,'cross'); cross=read(ROOT/'paper/rs/cross_model/native_v4/config.json'); qbase=ROOT/'paper/rs/embedding_qwen3'; qcfg=read(qbase/'native_v4/config.json'); meta=read(qbase/'embedding_manifest.json')
    for k in ('ctx','maxout','batch','cache_kind','kv_type','think','temperature','seed','chunk_tokens','chunk_overlap','top_k','context_budget','allow_offload'):
        req(c[k]==cross[k]==qcfg[k],'Historical setting mismatch: '+k)
    req(c.get('bge_revision')==cross.get('bge_revision'),'BGE revision mismatch')
    req(qcfg['embedding_metadata']==meta and meta['extension_sha256']==native.digest(ROOT/'paper/run_qwen_embedding_v4.py'),'Embedding metadata mismatch')
    req(Path(meta['snapshot']).is_dir(),'Qwen embedding snapshot missing')
    for p,v in meta['packages'].items():req(version(p)==v,'Dependency drift: '+p)
    req(subprocess.check_output(['ollama','--version'],text=True).strip()==c['ollama_version']==cross['ollama_version']==qcfg['ollama_version'],'Ollama version drift')
    with build_opener(ProxyHandler({})).open('http://127.0.0.1:11434/api/tags',timeout=10) as f: tags={x['name']:x['digest'] for x in json.load(f)['models']}
    for cfg in (c,cross,qcfg): req(all(tags.get(k)==v for k,v in cfg['model_digests'].items()),'Model digest mismatch')
    req(set(emb.MODELS)<=set(qcfg['model_digests']),'Missing historical generator digests')
    native.OURS=();native.BASE=METHODS
    src,_,rows=native.source('cross',v4,c);native.bm25(src,rows)
    write(W/'embedding/embedding_manifest.json',json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
    return c,meta,src

def run_main(native,emb,stage):
    c,meta,src=main_prepare(native,emb); q=stage=='embedding'; out=W/('embedding/native_v4' if q else 'cross_model'); runner=W/('embedding/runner.py' if q else 'main_work/runner_cross.py')
    cmd=[sys.executable,str(runner),'--root',str(ROOT),'--source',str(src),'--out',str(out),'--python',sys.executable,'--ctx',str(c['ctx']),'--maxout',str(c['maxout']),'--batch',str(c['batch']),'--cache-kind',c['cache_kind'],'--kv-type',c['kv_type'],'--port-base','11735','--phase','all']
    rev=meta['revision'] if q else c.get('bge_revision')
    if rev:cmd+=['--revision',rev]
    subprocess.run(cmd,cwd=ROOT,check=True)
    # Independently verify coverage and identity of all QA output records.
    import itertools
    expected={(d,r,g) for d in emb.COUNTS for r in ((emb.RET,) if q else ('bm25','bge-m3')) for g in (emb.MODELS if q else (native.QWEN,))}
    seen=set(); total=0; frozen={}
    for f in out.glob('qa/*/*/*/*/_verified.json'):
        v=read(f); d,r,g=v['dataset'],v['retriever'],v['generator']; k=(d,r,g)
        req(k in expected and k not in seen and v['method']==M and v['qa_n']==emb.COUNTS[d],'Unexpected condition '+str(k)); seen.add(k)
        a=Path(v['attempt'])/'evaluation'; aa=emb.rows(a/'qa.jsonl'); ctx=emb.rows(a/'retrieval_contexts.jsonl')
        req(len(aa)==len(ctx)==emb.COUNTS[d] and len({(str(x['id']),str(x['qid'])) for x in aa})==len(aa) and {(str(x['id']),str(x['qid'])) for x in aa}=={(str(x['id']),str(x['qid'])) for x in ctx},'QA/context mismatch')
        cset={(str(x['id']),str(x['qid'])):(x['question'],x['context'],x['retrieved_chunks']) for x in ctx}
        if (d,r) in frozen: req(cset==frozen[d,r],'Retrieval context drift')
        else: frozen[d,r]=cset
        total+=len(aa)
    req(seen==expected and total==(5349 if q else 3566) and read(out/'failures.json')==[],'Incomplete main addon')
    write(out/'addon_verification.json',json.dumps({'conditions':len(seen),'responses':total,'semantic':'pending'},indent=2)+'\n')

def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['patch-test','cpu','cross','embedding','external','all']);a=p.parse_args()
    native,emb=main_runners(); wrappers=[external(d,s) for d,s in JOBS]
    if a.stage=='patch-test':
        for i,w in enumerate(wrappers):
            m=load(w,'nl_test_'+str(i)); dest=W/'patch_test'/w.stem
            for q in (False,True):
                s=m.patch(ROOT,dest,q);compile(s,'generated','exec');req('assert len(jobs)==1 and' in s,'Wrong generated count');req(repr(METHODS) in s,'Method missing')
        print('ALL PATCHES OK');return
    if a.stage=='cpu':
        main_prepare(native,emb)
        for w in wrappers:subprocess.run([sys.executable,str(w),'--cpu-only'],cwd=ROOT,check=True)
        return
    if a.stage in ('cross','all'):run_main(native,emb,'cross')
    if a.stage in ('embedding','all'):run_main(native,emb,'embedding')
    if a.stage in ('external','all'):
        for w in wrappers:subprocess.run([sys.executable,str(w)],cwd=ROOT,check=True)
if __name__=='__main__':main()
