#!/usr/bin/env python3
"""Qwen3 embedding extension of the frozen V4 native experiment."""
import argparse, hashlib, json, os, re, runpy, sqlite3, subprocess, sys
from pathlib import Path
from importlib.metadata import version

SELF = Path(__file__).resolve()
ROOT = SELF.parents[1]
WORK = ROOT/'paper/rs/embedding_qwen3'
OUT = WORK/'native_v4'
RUN = ROOT/'run_v4_cell_lookup.py'
EV = ROOT/'experiments/evaluate_upstream_cell_lookup.py'
BASE = ROOT/'experiments/evaluate_baselines.py'
MODEL = 'Qwen/Qwen3-Embedding-0.6B'
RET = 'qwen3-embedding-0.6b'
MODELS = ('gemma4:26b','gemma4:31b','qwen3:30b-a3b-instruct-2507-q4_K_M')
METHODS = ('proposed_fullpath','proposed_compact','pandas_csv','table2rules_official','ltem_official')
COUNTS = {'wtq':830,'hitab':919,'realhitbench':34}
QUERY = 'Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: '

def read(p): return json.loads(Path(p).read_text())
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def req(ok,msg):
    if not ok: raise RuntimeError(msg)
def put(p,text):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists(): req(p.read_text()==text,'Existing experiment differs: '+str(p)); return
    t=p.with_suffix(p.suffix+'.tmp'); t.write_text(text); t.replace(p)
def save(p,obj): put(p,json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def rows(p):
    with Path(p).open() as f: return [json.loads(s) for s in f if s.strip()]
def replace(s,old,new,n=1):
    req(s.count(old)==n,'Unexpected runner layout: '+old[:80]); return s.replace(old,new)

def patch(s):
    s=replace(s,"MODELS = ('gemma4:26b','gemma4:31b')",'MODELS = '+repr(MODELS))
    s=replace(s,"if method not in ('proposed_fullpath','proposed_compact'): continue",'if method not in '+repr(METHODS)+': continue')
    s=replace(s,'assert len(jobs)==6,len(jobs)','assert len(jobs)==15,len(jobs)')
    s=replace(s,'len(jobs)*4','len(jobs)*len(MODELS)',2)
    s=replace(s,'sum(QA_N[ds] for ds,*_ in jobs)*4','sum(QA_N[ds] for ds,*_ in jobs)*len(MODELS)')
    s=replace(s,"for retr in ('bm25','bge-m3')","for retr in ('bge-m3',)",2)
    start=s.index("        for ds,m,s,bm,cache in jobs:\n            if ds != 'realhitbench': continue")
    end=s.index("        csvwrite(out/'retrieval_summary.csv',ret)",start)
    s=s[:start]+"        ret=[{**read(out/'retrieval'/'bge-m3'/ds/m/'_verified.json'),'retriever':'bge-m3'} for ds,m,*_ in jobs]\n"+s[end:]
    s=replace(s,"    for ds,m,*_ in jobs:\n        if ds=='realhitbench': assert (out/'retrieval'/'bm25'/ds/m/'_verified.json').is_file(), 'Run --phase prepare first'\n",'')
    s=s.replace("'bge-m3'",repr(RET)).replace('[BGE ','[QWEN EMBED ')
    s=replace(s,"str(a.root/'experiments/evaluate_upstream_cell_lookup.py')","str(a.root/'paper/run_qwen_embedding_v4.py')")
    s=replace(s,"    config['lookup_ids_sha256']", "    config['embedding_extension_sha256']=digest(ROOT/'paper/run_qwen_embedding_v4.py')\n    config['embedding_metadata']=read(out.parent/'embedding_manifest.json')\n    config['lookup_ids_sha256']")
    compile(s,'patched_v4','exec'); return s

def evaluate():
    # Called inside the original V4 native QA transport, or as retrieval-only worker.
    sys.path.insert(0,str(ROOT/'experiments'))
    import evaluate_upstream_cell_lookup as e
    ev=e.ev; meta=read(WORK/'embedding_manifest.json')
    ev.RETRIEVAL_MODES += (RET,); ev.DENSE_MODES += (RET,); e.MODES += (RET,)
    Original=ev.Embeddings
    class CacheOnly:
        def tokenizer(self,*a,**kw): raise RuntimeError('Missing frozen embedding; rerun preparation in a new output directory')
    class QwenEmbeddings(Original):
        def __init__(self,a):
            import numpy as np
            self.np=np; self.a=a; self.client=None; self.api_tokens=0; self.cache_hits=0; self.memory={}; self.dim=1024; self.query=False
            req(a.retrieval==RET and a.bge_revision==meta['revision'],'Wrong retriever/revision')
            a.embedding_cache.parent.mkdir(parents=True,exist_ok=True)
            self.db=sqlite3.connect(a.embedding_cache,timeout=60)
            self.db.execute('PRAGMA journal_mode=WAL'); self.db.execute('CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vec BLOB NOT NULL)')
            self.prefix=ev.jd(['qwen-embedding-v1',meta])
            if a.bge_device=='cuda':
                import torch
                from sentence_transformers import SentenceTransformer
                self.model=SentenceTransformer(meta['snapshot'],device='cuda',local_files_only=True,trust_remote_code=False,model_kwargs={'torch_dtype':torch.float32})
                self.model.max_seq_length=8192; self.model.default_prompt_name=None; self.model.tokenizer.padding_side='left'
                req(self.model.get_sentence_embedding_dimension()==1024,'Unexpected embedding dimension')
            else: self.model=CacheOnly()
        def encode(self,texts):
            prior=self.prefix; self.prefix=prior+('::query' if self.query else '::document')
            try: return super().encode([QUERY+s for s in texts] if self.query else texts)
            finally: self.prefix=prior
    ev.Embeddings=QwenEmbeddings
    search=ev.RetrievalIndex.search
    def query_search(index,*args,**kwargs):
        index.engine.embedding.query=True
        try: return search(index,*args,**kwargs)
        finally: index.engine.embedding.query=False
    ev.RetrievalIndex.search=query_search
    e.main()

def verify(out):
    flags=list(out.glob('qa/*/*/*/*/_verified.json')); req(len(flags)==45,'Expected 45 verified conditions')
    total=0; frozen={}; seen=set()
    def contexts(p):
        rr=rows(p); keys=[(str(r['id']),str(r['qid'])) for r in rr]; req(len(keys)==len(set(keys)),'Duplicate context QA'); return {k:(r['question'],r['context'],r['retrieved_chunks']) for k,r in zip(keys,rr)}
    for flag in flags:
        f=read(flag); d,m,g=f['dataset'],f['method'],f['generator']; k=(d,m,g)
        req(k not in seen and d in COUNTS and m in METHODS and g in MODELS and f['retriever']==RET,'Unexpected QA condition'); seen.add(k)
        req(f['qa_n']==COUNTS[d],'Wrong QA count'); total+=f['qa_n']
        attempt=Path(f['attempt'])/'evaluation'; aa=rows(attempt/'qa.jsonl'); ctx=contexts(attempt/'retrieval_contexts.jsonl')
        req(len(aa)==len(ctx)==COUNTS[d] and {(str(r['id']),str(r['qid'])) for r in aa}==set(ctx),'QA/context mismatch')
        if (d,m) not in frozen:
            prep=out/'retrieval'/RET/d/m
            good=[p.parent for p in sorted(prep.glob('attempt_*/manifest.json')) if read(p).get('complete')]
            req(bool(good),'Missing completed retrieval attempt'); frozen[d,m]=contexts(good[-1]/'retrieval_contexts.jsonl')
        req(ctx==frozen[d,m],'Retrieval context drift: '+str(k))
    req(total==26745 and len(frozen)==15,'Incomplete experiment')
    req(read(out/'failures.json')==[],'Worker failures recorded')
    save(WORK/'verification.json',{'conditions':45,'responses':total,'frozen_context_sets':15,'context_matches':total,'semantic':'pending'})
    print('EMBEDDING PIPELINE DONE',flush=True)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--prepare-only',action='store_true'); ap.add_argument('--patch-test',action='store_true'); a=ap.parse_args()
    if a.patch_test: patch(RUN.read_text()); print('PATCH OK'); return
    WORK.mkdir(parents=True,exist_ok=True)
    old=read(ROOT/'local_gemma_cell_lookup_v4/config.json'); cross=read(ROOT/'paper/rs/cross_model/native_v4/config.json')
    for p,h in [(RUN,'2b2913488071abb9537b706544bae73764d50f055221194ffe80f3612607fb07'),(EV,'ad1a67b49f6b113df5e9e8f734a2bf2daa4b9c2843b4650fb67d569dc1bb259f'),(BASE,'05dc210abbeccafba0db40faeda552b9767ab3c995fca56602963cda122c664a')]: req(digest(p)==h,'Historical source hash mismatch: '+str(p))
    for k,v in {'ctx':8192,'maxout':256,'batch':16,'cache_kind':'file','kv_type':'f16','think':False,'temperature':0,'seed':42,'chunk_tokens':512,'chunk_overlap':64,'top_k':5,'context_budget':4096,'allow_offload':False,'qa_counts':COUNTS}.items(): req(old[k]==cross[k]==v,'Historical setting mismatch: '+k)
    source=Path(cross['source']); req(digest(source/'preprocessed/summary.json')==cross['preprocess_summary_sha256'],'Source summary mismatch')
    for d in COUNTS:
        req(digest(ROOT/'dataset'/f'{d}.json')==old['dataset_hashes'][d]==cross['dataset_hashes'][d],'Dataset mismatch: '+d)
        for m in METHODS:
            p=source/'preprocessed'/d/m/'serializations.jsonl'; req(digest(p)==cross['serialization_hashes'][d+'/'+m]['serializations.jsonl'],'Frozen serialization mismatch: '+str(p))
            if m in METHODS[:2]: req(digest(p)==old['serialization_hashes'][d+'/'+m]['serializations.jsonl'],'V4 proposed mismatch')
    req(digest(ROOT/'dataset/realhitbench_lookup34_ids.json')==old['lookup_ids_sha256']==cross['lookup_ids_sha256'],'Lookup scope mismatch')
    req(subprocess.check_output(['ollama','--version'],text=True).strip()==old['ollama_version']==cross['ollama_version'],'Ollama version drift')
    from urllib.request import build_opener, ProxyHandler
    with build_opener(ProxyHandler({})).open('http://127.0.0.1:11434/api/tags',timeout=10) as f: tags={x['name']:x['digest'] for x in json.load(f)['models']}
    expected={**old['model_digests'],**cross['model_digests']}; req(all(tags.get(m)==expected[m] for m in MODELS),'Generator missing or digest changed')
    put(WORK/'runner.py',patch(RUN.read_text()))
    gpu=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).splitlines(); req(len(gpu)>=6 and all(int(x)<=1024 for x in gpu[:6]),'Six idle GPUs required')
    from huggingface_hub import HfApi, snapshot_download
    from packaging.version import Version
    req(Version(version('transformers'))>=Version('4.51.0'),'Existing environment needs transformers>=4.51.0; no automatic package upgrade')
    mf=WORK/'embedding_manifest.json'; rev=read(mf)['revision'] if mf.exists() else HfApi().model_info(MODEL).sha
    req(bool(re.fullmatch('[0-9a-f]{40}',rev)),'Unpinned model revision')
    snapshot=snapshot_download(MODEL,revision=rev,allow_patterns=['*.json','*.safetensors','*.txt','*.model','*.jinja'])
    meta={'model':MODEL,'revision':rev,'snapshot':snapshot,'dimension':1024,'query_prefix':QUERY,'document_prefix':'','dtype':'float32','max_input_tokens':8192,'packages':{p:version(p) for p in ('torch','transformers','sentence-transformers','huggingface-hub','numpy')},'extension_sha256':digest(SELF)}
    save(mf,meta); print('EMBEDDING MODEL READY',rev,flush=True)
    cmd=[sys.executable,str(WORK/'runner.py'),'--root',str(ROOT),'--source',str(source),'--out',str(OUT),'--python',sys.executable,'--ctx','8192','--maxout','256','--batch','16','--cache-kind','file','--kv-type','f16','--revision',rev,'--port-base','11635','--phase','prepare' if a.prepare_only else 'all']
    subprocess.run(cmd,cwd=ROOT,check=True)
    if not a.prepare_only: verify(OUT)

if __name__=='__main__':
    if '--dataset' in sys.argv: evaluate()
    else: main()
