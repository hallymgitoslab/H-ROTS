#!/usr/bin/env python3
"""Isolated V4-native ablations and Qwen cross-model jobs; no source overwrite."""
import argparse, concurrent.futures, csv, hashlib, importlib.util, json, os, re, shutil, subprocess, sys, time
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'paper'; RS=P/'rs'; WORK=RS/'gpu_native'
DS=('wtq','hitab','realhitbench')
OURS=('proposed_fullpath','proposed_compact')
BASE=('pandas_csv','table2rules_official','ltem_official')
VAR=('no_schema_refresh','no_td_inference')
QWEN='qwen3:30b-a3b-instruct-2507-q4_K_M'
RUN=ROOT/'run_v4_cell_lookup.py'; EV=ROOT/'experiments/evaluate_upstream_cell_lookup.py'
CFG=ROOT/'local_gemma_cell_lookup_v4/config.json'

def read(p): return json.loads(Path(p).read_text())
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def js(x): return (json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
def req(ok,msg):
    if not ok: raise RuntimeError(msg)
def put(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        req(p.read_bytes()==b,'Existing file differs: '+str(p));return
    t=p.with_name(p.name+'.tmp');t.write_bytes(b);t.replace(p)
def log(*x): print(*x,flush=True)
def jsonl(p):
    with Path(p).open() as f:return [json.loads(l) for l in f if l.strip()]
def loadmod(p,name):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m

def patched_runner(src,model,methods):
    # The V4 runner is retained verbatim except for its model/method list and fixed job-count assumptions.
    edits=[(r'(?m)^MODELS[ \t]*=[^\n]+$', 'MODELS = '+repr((model,))),
           (r'(?m)^([ \t]*if method not in )\([^\n]*proposed_fullpath[^\n]*\)(:[ \t]*continue[ \t]*)$',lambda m:m[1]+repr(tuple(methods))+m[2]),
           (r'assert len\(jobs\)\s*==\s*6\b','assert len(jobs)=='+str(3*len(methods))),
           (r'len\(jobs\)\s*\*\s*4\b','len(jobs)*2*len(MODELS)'),
           (r'(sum\(QA_N\[ds\] for ds,\*_ in jobs\))\s*\*\s*4\b',r'\1*2*len(MODELS)')]
    for i,(pat,val) in enumerate(edits):
        src,n=re.subn(pat,val,src)
        if i<3:req(n==1,'Unexpected V4 runner layout: patch '+str(i)+' matched '+str(n)+'; stop before GPU execution')
        else:log('Runner counter patch',i,'matches',n)
    req(not re.search(r'len\(jobs\)\s*\*\s*4\b',src),'Unpatched job-count assumption')
    compile(src,'native_runner','exec');return src

def check(c,stage):
    req(digest(RUN)==c['runner_sha256'],'V4 runner differs from historical config')
    req(digest(EV)==c['evaluator_sha256'],'V4 evaluator differs from historical config')
    req(all(digest(ROOT/'dataset'/f'{d}.json')==c['dataset_hashes'][d] for d in DS),'Frozen dataset hash mismatch')
    req(digest(ROOT/'dataset/realhitbench_lookup34_ids.json')==c['lookup_ids_sha256'],'34-question allowlist hash mismatch')
    req(c['qa_counts']=={'wtq':830,'hitab':919,'realhitbench':34},'Unexpected QA scope')
    for k,v in {'ctx':8192,'maxout':256,'batch':16,'cache_kind':'file','kv_type':'f16','think':False,'temperature':0,'seed':42,'chunk_tokens':512,'chunk_overlap':64,'top_k':5,'context_budget':4096,'allow_offload':False}.items():req(c[k]==v,'Unexpected historical setting: '+k)
    v4=Path(c['source']);req(digest(v4/'preprocessed/summary.json')==c['preprocess_summary_sha256'],'V4 preprocessing summary hash mismatch')
    for d in DS:
        for m in OURS:
            req(digest(v4/'preprocessed'/d/m/'serializations.jsonl')==c['serialization_hashes'][f'{d}/{m}']['serializations.jsonl'],'V4 frozen text hash mismatch '+d+'/'+m)
    req(subprocess.check_output(['ollama','--version'],text=True).strip()==c['ollama_version'],'Ollama version changed; review settings before comparison')
    import urllib.request
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open('http://127.0.0.1:11434/api/tags',timeout=10) as f:tags={x['name']:x['digest'] for x in json.load(f)['models']}
    if stage!='cross':
        req(tags.get('gemma4:26b')==c['model_digests']['gemma4:26b'],'Gemma 26B digest mismatch')
        s=read(RS/'intrinsic/summary.json');req(digest(ROOT/'html_table.py')==s['parser_sha256'],'Parser changed after CPU audit')
        h=read(RS/'v4_link/summary.json');req(h['hashes']=={'match':600} and h['current']==600 and h['archived']==600,'Historical control not fully reproduced')
        for name in VAR:
            x=read(P/'variants'/f'{name}.json');req(x['source_sha256']==s['parser_sha256'] and x['variant_sha256']==digest(P/'variants'/f'{name}.py'),'Variant hash mismatch '+name)
    return v4

def source(stage,v4,c):
    dst=WORK/'sources'/stage; rows=[]; maps={}
    variants={v:loadmod(P/'variants'/f'{v}.py','paper_'+v) for v in VAR} if stage=='ablation' else {}
    oldcfg=ROOT/'local_gemma_cell_lookup/config.json'
    old=read(oldcfg) if oldcfg.is_file() else {}
    base=Path(old.get('source',str(ROOT/'experiment_20261126_041724')))
    if not (base/'preprocessed').is_dir():base=ROOT/'experiment_20261126_041724'
    methods=tuple(v+'__'+m for v in VAR for m in OURS) if stage=='ablation' else OURS+BASE
    for d in DS:
        dp=ROOT/'dataset'/f'{d}.json'; data=read(dp);req(len(data)==100,'Expected 100 tables in '+d)
        dd=dst/'preprocessed'/d; manifest=dict(schema='upstream-only-serialization-v1',stage='serialization_only',dataset_path=str(dp),dataset_sha256=digest(dp),requested_tables=100,runner_sha256=digest(Path(__file__)),complete=True,methods={})
        for method in methods:
            variant,sep,m=method.partition('__')
            if not sep:m=method;variant=None
            src=(v4 if m in OURS else base)/'preprocessed'/d
            sm=read(src/'manifest.json');meta=dict(sm['methods'][m]);sp=src/m/'serializations.jsonl'
            req(sm['dataset_sha256']==digest(dp) and meta['complete'] and meta['serialized']==100 and meta['failed']==0 and digest(sp)==meta['output_sha256'],'Source manifest mismatch '+str(sp))
            historic=(c if m in OURS else old).get('serialization_hashes',{}).get(d+'/'+m,{}).get('serializations.jsonl')
            if historic:req(digest(sp)==historic,'Historical source hash mismatch '+str(sp))
            maps[d+'/'+method]={'source':str(sp),'source_sha256':digest(sp),'historical_digest_verified':bool(historic)}
            if variant:
                parser=variants[variant];rr=[];changed=0;prior={str(r['id']):r['text'] for r in jsonl(sp)}
                for t in data:
                    h=t['html'];tid=str(t['id']);text=parser.html_table_to_multiline_text(h,mode='compact' if m.endswith('compact') else 'fullpath')
                    req(isinstance(text,str) and bool(text.strip()),'Empty ablated output '+d+'/'+tid);changed+=text!=prior[tid];hh=sha(text)
                    rr.append(dict(id=tid,text=text,parts=[text],html_sha256=sha(h),text_sha256=hh,part_sha256=[hh],upstream_stats={}))
                raw=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rr).encode()
                meta.update(source=str(P/'variants'/f'{variant}.py'),source_sha256=digest(P/'variants'/f'{variant}.py'),scope='V4 structural ablation',variant=variant,original_method=m,changed_vs_control=changed)
            else:raw=sp.read_bytes()
            path=dd/method/'serializations.jsonl';put(path,raw)
            meta.update(output=f'{method}/serializations.jsonl',output_sha256=digest(path));manifest['methods'][method]=meta
            rows.append(dict(meta,dataset=d,method=method,serialization_path=str(path.parent)))
            log('[SOURCE]',stage,d,method,'changed',meta.get('changed_vs_control','frozen'))
        put(dd/'manifest.json',js(manifest))
    put(dst/'preprocessed/summary.json',js(rows));put(dst/'source_map.json',js(maps))
    return dst,methods,rows

def bm25(dst,rows):
    # The original runner expects full-dataset BM25 summaries as references;
    # it independently applies the 34-question allowlist in its QA stage.
    env={**os.environ,'CUDA_VISIBLE_DEVICES':'','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','TOKENIZERS_PARALLELISM':'false','OMP_NUM_THREADS':'2','MKL_NUM_THREADS':'2','PYTHONPATH':str(ROOT)}
    def one(r):
        d,m=r['dataset'],r['method'];p=dst/'bm25'/d/m
        if (p/'summary.json').exists():return
        p.mkdir(parents=True,exist_ok=True);attempt=p/f'attempt_{time.time_ns()}'
        cmd=[sys.executable,str(EV),'--dataset',str(ROOT/'dataset'/f'{d}.json'),'--serializations',r['serialization_path'],'--out-dir',str(attempt),'--retrieval','bm25','--chunking','fixed','--chunk-tokens','512','--chunk-overlap','64','--top-k','5','--context-budget','4096','--qa-mode','skip','--judge-mode','off','--temperature','0']
        with (p/'prepare.log').open('a') as f:subprocess.run(cmd,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
        s=read(attempt/'summary.json');req(len(s)==1 and s[0]['qa_n']==0 and s[0]['retrieval_n']=={'wtq':830,'hitab':919,'realhitbench':235}[d],'Incomplete BM25 reference '+d+'/'+m)
        req(read(attempt/'manifest.json')['complete'],'BM25 manifest incomplete');put(p/'summary.json',(attempt/'summary.json').read_bytes());log('[BM25 READY]',d,m)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:list(ex.map(one,rows))

def compare(out):
    old=jsonl(RS/'v4_link/qa_26b.jsonl')
    def key(r,ret,method):return (ret,r['dataset'],method,str(r.get('id',r.get('table_id'))),str(r['qid']),str(r.get('repeat',0)))
    ref={key(r,r['retriever'],r['method']):r for r in old};req(len(ref)==7132,'Control keys are not 7132 unique rows')
    groups=defaultdict(list);seen=set()
    for flag in sorted(out.glob('qa/*/*/*/*/_verified.json')):
        meta=read(flag);ret,d,method=flag.parts[-5],flag.parts[-3],flag.parts[-2];v,m=method.split('__',1)
        for r in jsonl(Path(meta['attempt'])/'evaluation/qa.jsonl'):
            k=key(r,ret,m);req((v,k) not in seen,'Duplicate ablation QA');seen.add((v,k));b=ref[k]
            req((r['question'],str(r['gold']))==(b['question'],str(b['gold'])),'Question/gold mismatch')
            for g in ((v,d,ret,m),(v,'all','combined',m),(v,'all','combined','all')):groups[g].append((int(b['exact']),int(r['exact'])))
    req(len(seen)==14264,'Incomplete ablation QA coverage')
    p=out/'paired_em.csv';fields=['variant','dataset','retriever','method','n','control_em_pct','ablation_em_pct','delta_pp']
    with p.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(fields)
        for k,z in sorted(groups.items()):
            b=100*sum(x for x,y in z)/len(z);a=100*sum(y for x,y in z)/len(z);w.writerow([*k,len(z),b,a,a-b])
    log('[PAIRED EM]',p)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--stage',choices=('all','ablation','cross'),default='all');ap.add_argument('--prepare-only',action='store_true');a=ap.parse_args()
    WORK.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(ROOT));c=read(CFG);v4=check(c,a.stage)
    stages=('ablation','cross') if a.stage=='all' else (a.stage,)
    # Verify both runner transformations before starting GPU jobs.
    models={'ablation':'gemma4:26b','cross':QWEN}
    for stage in stages:
        methods=tuple(v+'__'+m for v in VAR for m in OURS) if stage=='ablation' else OURS+BASE
        put(WORK/f'runner_{stage}.py',patched_runner(RUN.read_text(),models[stage],methods).encode())
    pull=None;f=None
    try:
        if 'cross' in stages and not a.prepare_only:
            f=(RS/'qwen_pull.log').open('a');pull=subprocess.Popen(['ollama','pull',QWEN],env={**os.environ,'OLLAMA_HOST':'127.0.0.1:11434'},stdout=f,stderr=subprocess.STDOUT);log('[QWEN PULL]',pull.pid)
        for stage in stages:
            log('[STAGE]',stage);dst,methods,rows=source(stage,v4,c);bm25(dst,rows)
            if a.prepare_only:continue
            if stage=='cross' and pull is not None:req(pull.wait()==0,'Qwen pull failed; see paper/rs/qwen_pull.log')
            out=RS/('ablation' if stage=='ablation' else 'cross_model')/'native_v4'
            cmd=[sys.executable,str(WORK/f'runner_{stage}.py'),'--root',str(ROOT),'--source',str(dst),'--out',str(out),'--python',sys.executable,'--ctx',str(c['ctx']),'--maxout',str(c['maxout']),'--batch',str(c['batch']),'--cache-kind',c['cache_kind'],'--kv-type',c['kv_type'],'--port-base','11535','--phase','all']
            if c.get('bge_revision'):cmd+=['--revision',c['bge_revision']]
            subprocess.run(cmd,cwd=ROOT,check=True)
            if stage=='ablation':compare(out)
            log('[STAGE COMPLETE]',stage,out)
        log('GPU PIPELINE DONE' if not a.prepare_only else 'PREPARE ONLY DONE')
    finally:
        if f is not None:f.close()
if __name__=='__main__':main()
