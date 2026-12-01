#!/usr/bin/env python3
"""Local Table-RAG runner. Run from repository root. See --help."""
import argparse, concurrent.futures as cf, csv, hashlib, json, os, pathlib, re, runpy, signal, sqlite3, subprocess, sys, time, urllib.request, threading, traceback
from collections import defaultdict
P = pathlib.Path
DS = {'wtq':830, 'hitab':919, 'realhitbench':235}
QA_N = {**DS, 'realhitbench':34}
MODELS = ('gemma4:26b','gemma4:31b')
LOCK = threading.Lock()

def read(p): return json.loads(P(p).read_text())
def save(p,x):
    p=P(p); p.parent.mkdir(parents=True,exist_ok=True); tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)); tmp.replace(p)
def digest(p): return hashlib.sha256(P(p).read_bytes()).hexdigest()
def csvwrite(p,rows):
    p=P(p); p.parent.mkdir(parents=True,exist_ok=True); tmp=p.with_suffix(p.suffix+'.tmp'); fields=list(dict.fromkeys(k for r in rows for k in r))
    with tmp.open('w',encoding='utf-8',newline='') as f:
        if fields:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()} for r in rows)
    tmp.replace(p)
def get(url, data=None, timeout=600):
    req=urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(), headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=timeout) as r: return json.load(r)
def native(port,model,messages,ctx,maxout,fmt=None):
    body={'model':model,'messages':messages,'think':False,'stream':False,'keep_alive':-1,'options':{'temperature':0,'seed':42,'num_ctx':ctx,'num_predict':maxout}}
    if fmt is not None: body['format']=fmt
    result=get(f'http://127.0.0.1:{port}/api/chat',body)
    if (result.get('message',{}).get('thinking') or '').strip(): raise RuntimeError('Thinking text returned despite think=false')
    if not (result.get('message',{}).get('content') or '').strip(): raise RuntimeError('Empty answer from Ollama')
    if not result.get('done',False): raise RuntimeError('Incomplete response from Ollama')
    if result.get('prompt_eval_count',0)+maxout>=ctx: raise RuntimeError('Context limit approached; check truncation or increase --ctx')
    return result

def worker():
    # Intercept SDK HTTP transport, not the repository's retrieval, prompts or scoring.
    import openai, httpx
    cfg=read(sys.argv[2]); argv=sys.argv[3:]; port=cfg['port']; model=cfg['model']; folder=P(cfg['folder']); folder.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(folder/'requests.sqlite',check_same_thread=False); db.execute('PRAGMA journal_mode=WAL'); db.execute('CREATE TABLE IF NOT EXISTS calls (key TEXT PRIMARY KEY, request TEXT NOT NULL, response TEXT NOT NULL, latency REAL NOT NULL)'); db.commit()
    call_lock=threading.Lock(); counts={'logical':0,'cached':0,'native':0,'failed':0}; errors=[]
    def textcontent(c):
        if isinstance(c,str): return c
        if not isinstance(c,list): raise ValueError('Unsupported message content')
        if any(not isinstance(i,dict) or i.get('type') not in ('text','input_text','output_text') for i in c): raise ValueError('Non-text content is not supported by this QA adapter')
        return '\n'.join(i['text'] for i in c)
    def handle(req):
        try:
            if req.method!='POST' or req.url.path not in ('/v1/chat/completions','/v1/responses'): raise ValueError(f'Unsupported OpenAI endpoint: {req.method} {req.url.path}')
            q=json.loads(req.content); isresp=req.url.path.endswith('/responses')
            if q.get('model')!=model: raise ValueError(f'Unexpected model: {q.get("model")}')
            if q.get('stream') or q.get('tools') or q.get('n',1)!=1 or q.get('previous_response_id'): raise ValueError('Unsupported streaming/tools/multiple/stateful API request')
            if isresp:
                inp=q.get('input'); items=[{'role':'user','content':inp}] if isinstance(inp,str) else inp
                if not isinstance(items,list): raise ValueError('Unsupported Responses input')
                messages=([{'role':'system','content':q['instructions']}] if q.get('instructions') else [])+items
                rf=q.get('text',{}).get('format') or {}
            else: messages=q['messages']; rf=q.get('response_format') or {}
            msgs=[]
            for m in messages:
                if m.get('role') not in ('system','developer','user','assistant'): raise ValueError(f'Unsupported role: {m.get("role")}')
                msgs.append({'role':'system' if m['role']=='developer' else m['role'],'content':textcontent(m['content'])})
            fmt=None
            if rf.get('type')=='json_object': fmt='json'
            elif rf.get('type')=='json_schema': fmt=rf.get('schema') if isresp else rf.get('json_schema',{}).get('schema'); assert fmt is not None
            elif rf.get('type') not in (None,'text'): raise ValueError('Unsupported response format')
            key=hashlib.sha256(json.dumps([model,cfg['model_digest'],cfg['ctx'],cfg['maxout'],msgs,fmt],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            with call_lock:
                counts['logical']+=1; row=db.execute('SELECT response FROM calls WHERE key=?',(key,)).fetchone()
                if row: result=json.loads(row[0]); counts['cached']+=1
                else:
                    start=time.monotonic(); result=native(port,model,msgs,cfg['ctx'],cfg['maxout'],fmt); elapsed=time.monotonic()-start
                    db.execute('INSERT INTO calls VALUES (?,?,?,?)',(key,json.dumps(q,ensure_ascii=False),json.dumps(result,ensure_ascii=False),elapsed)); db.commit(); counts['native']+=1
                # Persist progress even if the original evaluator writes only at the end.
                with (folder/'call_progress.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps({'attempt':cfg['attempt'],'key':key,'cached':bool(row),'answer':result['message']['content']},ensure_ascii=False)+'\n')
                progress=folder/'call_progress.csv'; first=not progress.exists() or progress.stat().st_size==0
                with progress.open('a',encoding='utf-8',newline='') as f:
                    w=csv.writer(f)
                    if first: w.writerow(['attempt','request_sha256','cached','answer','prompt_tokens','output_tokens','done_reason'])
                    w.writerow([cfg['attempt'],key,bool(row),result['message']['content'],result.get('prompt_eval_count'),result.get('eval_count'),result.get('done_reason')])
            answer=result['message']['content']; it=result.get('prompt_eval_count',0); ot=result.get('eval_count',0); stop='length' if result.get('done_reason')=='length' else 'stop'
            if isresp:
                status='incomplete' if stop=='length' else 'completed'
                obj={'id':'resp_'+key,'object':'response','created_at':int(time.time()),'model':model,'status':status,'error':None,'incomplete_details':{'reason':'max_output_tokens'} if stop=='length' else None,'output':[{'type':'message','id':'msg_'+key,'role':'assistant','status':status,'content':[{'type':'output_text','text':answer,'annotations':[]}]}],'usage':{'input_tokens':it,'output_tokens':ot,'total_tokens':it+ot,'input_tokens_details':{'cached_tokens':0},'output_tokens_details':{'reasoning_tokens':0}}}
            else:
                obj={'id':'chatcmpl-'+key,'object':'chat.completion','created':int(time.time()),'model':model,'choices':[{'index':0,'message':{'role':'assistant','content':answer},'finish_reason':stop}],'usage':{'prompt_tokens':it,'completion_tokens':ot,'total_tokens':it+ot}}
            return httpx.Response(200,json=obj)
        except Exception as e:
            with call_lock: counts['failed']+=1; errors.append(repr(e))
            raise
    original=openai.OpenAI.__init__
    def init(self,*a,**kw):
        kw.update(api_key='local-only',base_url=f'http://127.0.0.1:{port}/v1',http_client=httpx.Client(transport=httpx.MockTransport(handle),timeout=600),max_retries=0)
        return original(self,*a,**kw)
    openai.OpenAI.__init__=init

    # Support urllib-based evaluator calls.
    import io
    from urllib.parse import urlsplit
    original_urlopen = urllib.request.urlopen

    def local_urlopen(url, data=None, *args, **kwargs):
        req = (
            url if isinstance(url, urllib.request.Request)
            else urllib.request.Request(url, data=data)
        )

        endpoint = urlsplit(req.full_url).path

        if endpoint not in (
            '/v1/chat/completions',
            '/v1/responses'
        ):
            return original_urlopen(url, data, *args, **kwargs)

        body = req.data if data is None else data

        adapted = httpx.Request(
            req.get_method(),
            req.full_url,
            content=body
        )

        response = handle(adapted)

        result = io.BytesIO(response.content)
        result.status = response.status_code
        result.headers = response.headers

        return result

    urllib.request.urlopen = local_urlopen
    # Prevent accidental external requests through ordinary HTTP clients.
    os.environ.update(OPENAI_API_KEY='local-only',OPENAI_BASE_URL=f'http://127.0.0.1:{port}/v1')
    try:
        sys.argv=[argv[0]]+argv[1:]; sys.path.insert(0,str(P(argv[0]).resolve().parent)); runpy.run_path(argv[0],run_name='__main__')
    finally:
        save(P(cfg['attempt'])/'adapter_stats.json',{'counts':counts,'errors':errors}); db.close()
    if errors: raise RuntimeError(f'Native adapter errors: {errors[:3]}')

def summary(path):
    x=read(P(path)/'summary.json'); assert isinstance(x,list) and len(x)==1,(path,x); return x[0]
def validate(new, old, ds):
    if new.get('retrieval_n')!=DS[ds]: raise RuntimeError(f'Wrong retrieval_n: {new.get("retrieval_n")}')
    for k in ('recall_at_k','mrr_at_k','tokens','indexed_chunks'):
        if k not in new or k not in old or abs(new[k]-old[k])>1e-8: raise RuntimeError(f'Retrieval drift: {k}: {new.get(k)} vs {old.get(k)}')
def validate_selected(new, old, ds, compare_retrieval=True):
    if new.get('retrieval_n') != QA_N[ds]: raise RuntimeError(f'Wrong selected retrieval_n: {new.get("retrieval_n")}')
    keys = ['tokens', 'indexed_chunks']
    if compare_retrieval: keys += ['recall_at_k', 'mrr_at_k']
    for k in keys:
        if k not in new or k not in old or abs(new[k]-old[k])>1e-8:
            raise RuntimeError(f'Selected validation drift: {k}: {new.get(k)} vs {old.get(k)}')

def evaluator(a, ds, serial, dst, retrieval, cache, qa=False, model=None, device='cpu'):
    cmd=[str(a.root/'experiments/evaluate_upstream_cell_lookup.py'),'--dataset',str(a.root/'dataset'/f'{ds}.json'),'--serializations',str(serial),'--out-dir',str(dst),'--retrieval',retrieval,'--chunking','fixed','--chunk-tokens','512','--chunk-overlap','64','--top-k','5','--context-budget','4096','--qa-mode','openai' if qa else 'skip','--judge-mode','off','--temperature','0']
    if ds=='realhitbench': cmd += ['--lookup-ids',str(a.root/'dataset/realhitbench_lookup34_ids.json')]
    if qa: cmd+=['--model',model]
    if retrieval=='bge-m3':
        cmd+=['--embedding-cache',str(cache),'--embedding-batch-size',str(a.batch),'--bge-device',device]
        if a.revision: cmd+=['--bge-revision',a.revision]
    return cmd

def execute(cmd,log,env):
    log=P(log); log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('w') as f: subprocess.run(cmd,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)

def extract_calls(folder, meta):
    db=sqlite3.connect(folder/'requests.sqlite'); rows=[]
    for key,q,r,lat in db.execute('SELECT key,request,response,latency FROM calls ORDER BY rowid'):
        r=json.loads(r); rows.append({**meta,'request_sha256':key,'request_json':q,'answer':r['message']['content'],'prompt_tokens':r.get('prompt_eval_count'),'output_tokens':r.get('eval_count'),'done_reason':r.get('done_reason'),'latency_s':lat})
    db.close(); csvwrite(folder/'llm_calls.csv',rows)

def predictions(attempt,folder,meta,n):
    # Preserve exact evaluator rows if an identifiable per-question artifact is present.
    for p in sorted(attempt.rglob('*')):
        if not p.is_file() or p.name in ('summary.json','adapter_stats.json','worker.json') or p.suffix not in ('.jsonl','.json','.csv'): continue
        try:
            if p.suffix=='.jsonl': rows=[json.loads(s) for s in p.read_text().splitlines() if s.strip()]
            elif p.suffix=='.csv':
                with p.open() as f: rows=list(csv.DictReader(f))
            else:
                rows=read(p)
                if isinstance(rows,dict): rows=next((rows[k] for k in ('predictions','qa_results','results','details') if isinstance(rows.get(k),list)),[])
            if not isinstance(rows,list) or len(rows)!=n or not isinstance(rows[0],dict): continue
            keys=set(rows[0]); pred={'prediction','predicted_answer','predicted','response','model_answer','generated_answer','answer_pred','pred'}
            if not keys.intersection(pred) or not keys.intersection({'question','question_id','qid','qa_id','gold_answer','gold','expected_answer','reference_answer','expected'}): continue
            csvwrite(folder/'predictions.csv',[{**r,**meta} for r in rows]); return str(p)
        except (ValueError,TypeError,UnicodeError): continue
    return None

def aggregate(out):
    rows=[]
    for p in out.glob('qa/*/*/*/*/_verified.json'): rows.append(read(p))
    rows.sort(key=lambda r:(r['dataset'],r['method'],r['retriever'],r['generator']))
    csvwrite(out/'summary.csv',rows)
    groups=defaultdict(list)
    for r in rows: groups[(r['retriever'],r['generator'],r['method'])].append(r)
    macro=[]
    for (retr,gen,method),rs in groups.items():
        if len(rs)!=3: continue
        row={'retriever':retr,'generator':gen,'method':method,'datasets':3}
        for k in ('exact_match','numeric_match','recall_at_k','mrr_at_k'):
            if all(isinstance(r.get(k),(int,float)) for r in rs):
                vals=[r[k] for r in rs]; mean=sum(vals)/3; row.update({f'{k}_mean':mean,f'{k}_min':min(vals),f'{k}_std':(sum((v-mean)**2 for v in vals)/3)**.5})
        macro.append(row)
    csvwrite(out/'macro.csv',macro)

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--root',type=P,default=P.cwd()); ap.add_argument('--source',type=P,default=P('experiment_20261126_041724')); ap.add_argument('--out',type=P,default=P('local_gemma_bm25_bge')); ap.add_argument('--python',type=P,default=P('.upstream-env/venv/bin/python')); ap.add_argument('--models-dir',type=P); ap.add_argument('--ctx',type=int,default=8192); ap.add_argument('--maxout',type=int,default=256); ap.add_argument('--batch',type=int,default=16); ap.add_argument('--revision'); ap.add_argument('--cache-kind',choices=['dir','file'],default='file'); ap.add_argument('--phase',choices=['prepare','qa','all'],default='all'); ap.add_argument('--pilot',action='store_true',help='Only WTQ CSV, Compact, Fullpath, NL Sep (full question sets)'); ap.add_argument('--allow-offload',action='store_true'); ap.add_argument('--kv-type',choices=['f16','q8_0','q4_0'],default='f16'); ap.add_argument('--port-base',type=int,default=11435); a=ap.parse_args()
    global ROOT; a.root=a.root.resolve(); ROOT=a.root; a.source=(ROOT/a.source).resolve(); a.out=(ROOT/a.out).resolve(); a.python=(ROOT/a.python).absolute(); a.out.mkdir(parents=True,exist_ok=True)
    assert not a.pilot, 'This run is for all three datasets'
    assert len(read(ROOT/'dataset/realhitbench_lookup34_ids.json')) == 34
    source=a.source; out=a.out; script=P(__file__).resolve(); env=os.environ.copy()
    for k in list(env):
        if k.endswith('_API_KEY') or k in ('OPENAI_BASE_URL','OPENAI_API_BASE','OPENAI_API_KEY'): env.pop(k,None)
    env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',PYTHONPATH=str(ROOT)+os.pathsep+env.get('PYTHONPATH',''))
    # Fail closed for accidental standard HTTP requests to external services.
    localenv={**env,'HTTP_PROXY':'http://127.0.0.1:1','HTTPS_PROXY':'http://127.0.0.1:1','ALL_PROXY':'http://127.0.0.1:1','http_proxy':'http://127.0.0.1:1','https_proxy':'http://127.0.0.1:1','all_proxy':'http://127.0.0.1:1','NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost','OPENAI_API_KEY':'local-only'}
    subprocess.run([str(a.python),'-c','import openai,httpx'],check=True,env=env)
    rows=read(source/'preprocessed/summary.json'); jobs=[]
    for r in rows:
        if not(r['complete'] and r['serialized']==100 and r['failed']==0): continue
        ds,method=r['dataset'],r['method']
        if method not in ('proposed_fullpath','proposed_compact'): continue
        if a.pilot and (ds!='wtq' or method not in ('pandas_csv','proposed_compact','proposed_fullpath','tableprovider_nl_sep_pandas_adapter')): continue
        serial=P(r['serialization_path']); assert serial.is_dir(),serial
        bm=summary(source/'bm25'/ds/method); validate(bm,bm,ds)
        cache=out/'embedding_cache'/ds/method; cache.parent.mkdir(parents=True,exist_ok=True)
        if a.cache_kind=='dir': cache.mkdir(exist_ok=True)
        else: cache=cache.with_suffix('.sqlite')
        jobs.append((ds,method,serial,bm,cache))
    assert len(jobs)==6,len(jobs)
    hashes={ds:digest(ROOT/'dataset'/f'{ds}.json') for ds in DS}; expected={'wtq':'33a0330d8e978eaff6981e07116b82c61aaa48e8a2ae2e293b79e6262f73d537','hitab':'204b0d0c2d33a1a62ecf7aa1dd46edd229b42a329f1ba86eb96d368d7c312f6e','realhitbench':'88b05876b3292d69669447bcc1760cc38745b27a2a211f1147d3b53ad46161a3'}; assert hashes==expected,hashes
    config={'dataset_hashes':hashes,'source':str(source),'preprocess_summary_sha256':digest(source/'preprocessed/summary.json'),'evaluator_sha256':digest(ROOT/'experiments/evaluate_upstream_cell_lookup.py'),'runner_sha256':digest(script),'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'ctx':a.ctx,'maxout':a.maxout,'batch':a.batch,'bge_revision':a.revision,'cache_kind':a.cache_kind,'kv_type':a.kv_type,'pilot':a.pilot,'models':MODELS,'ollama_version':subprocess.check_output(['ollama','--version'],text=True).strip(),'think':False,'temperature':0,'seed':42,'chunk_tokens':512,'chunk_overlap':64,'top_k':5,'context_budget':4096,'allow_offload':a.allow_offload}
    config['lookup_ids_sha256'] = digest(ROOT/'dataset/realhitbench_lookup34_ids.json')
    config['qa_counts'] = QA_N
    config['scope'] = 'all_datasets_cell_lookup_realhitbench34'
    # Bind the cache to the exact frozen files, not just the method names.
    config['serialization_hashes']={f'{ds}/{m}':{str(p.relative_to(s)):digest(p) for p in sorted(s.rglob('*')) if p.is_file()} for ds,m,s,_,_ in jobs}
    model_digests={x['name']:x['digest'] for x in get('http://127.0.0.1:11434/api/tags')['models']}
    config['model_digests']={m:model_digests[m] for m in MODELS}; config['models']=list(MODELS)
    if (out/'config.json').exists():
        if read(out/'config.json')!=config: raise RuntimeError('Configuration changed; use a new --out directory (or restore previous settings)')
    else: save(out/'config.json',config)
    print(f'Planned: {len(jobs)*4} QA combinations; {sum(QA_N[ds] for ds,*_ in jobs)*4:,} logical QA items',flush=True)
    gpu_rows=[s.split(', ') for s in subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True).strip().splitlines()]; assert len(gpu_rows)>=6
    def idle(index):
        used=int(subprocess.check_output(['nvidia-smi','-i',gpu_rows[index][0],'--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip());
        if used>1024: raise RuntimeError(f'GPU {index} already in use: {used} MiB; not stopping existing jobs')
    if a.phase in ('prepare','all'):
        import queue

        pending = queue.Queue()
        stop = threading.Event()

        for i, job in enumerate(jobs, 1):
            ds, m, *_ = job
            flag = out/'retrieval'/'bge-m3'/ds/m/'_verified.json'
            if not flag.exists():
                pending.put((i, job))

        for gpu in range(6):
            idle(gpu)

        print(
            f"[BGE PARALLEL] 6 GPUs, {pending.qsize()} pending jobs",
            flush=True
        )

        def bge_worker(gpu):
            while not stop.is_set():
                try:
                    i, job = pending.get_nowait()
                except queue.Empty:
                    return

                ds, m, s, bm, cache = job
                d = out/'retrieval'/'bge-m3'/ds/m
                flag = d/'_verified.json'
                d.mkdir(parents=True, exist_ok=True)
                attempt = d/f'attempt_{time.time_ns()}'

                try:
                    print(
                        f"[BGE GPU {gpu}] [{i}/{len(jobs)}] {ds}/{m}",
                        flush=True
                    )

                    execute(
                        [
                            str(a.python),
                            *evaluator(
                                a, ds, s, attempt,
                                'bge-m3', cache, device='cuda'
                            )
                        ],
                        d/'prepare.log',
                        {
                            **env,
                            'CUDA_VISIBLE_DEVICES': gpu_rows[gpu][0]
                        }
                    )

                    r = summary(attempt)
                    assert r['qa_n'] == 0
                    validate_selected(r, bm, ds, compare_retrieval=False)

                    if not (
                        cache.is_file() and cache.stat().st_size > 0
                        or cache.is_dir() and any(
                            p.is_file() and p.stat().st_size > 0
                            for p in cache.rglob('*')
                        )
                    ):
                        raise RuntimeError(f"No embedding cache: {cache}")

                    save(flag, r)

                    print(
                        f"[BGE DONE GPU {gpu}] {ds}/{m}",
                        flush=True
                    )

                except Exception:
                    stop.set()
                    print(
                        f"[BGE FAILED GPU {gpu}] {ds}/{m}: "
                        f"{d/'prepare.log'}",
                        flush=True
                    )
                    raise

                finally:
                    pending.task_done()

        with cf.ThreadPoolExecutor(max_workers=6) as pool:
            futures = [
                pool.submit(bge_worker, gpu)
                for gpu in range(6)
            ]
            try:
                for future in cf.as_completed(futures):
                    future.result()
            except BaseException:
                stop.set()
                raise

        for ds,m,s,bm,cache in jobs:
            if ds != 'realhitbench': continue
            d = out/'retrieval'/'bm25'/ds/m
            flag = d/'_verified.json'
            if not flag.exists():
                attempt = d/f'attempt_{time.time_ns()}'
                execute([str(a.python), *evaluator(a,ds,s,attempt,'bm25',cache)], d/'prepare.log', env)
                r = summary(attempt)
                assert r['qa_n'] == 0
                validate_selected(r,bm,ds,compare_retrieval=False)
                save(flag,r)
        ret=[]
        for ds,m,s,bm,cache in jobs:
            ref = read(out/'retrieval'/'bm25'/ds/m/'_verified.json') if ds=='realhitbench' else bm
            ret.extend([{**ref,'retriever':'bm25'},{**read(out/'retrieval'/'bge-m3'/ds/m/'_verified.json'),'retriever':'bge-m3'}])
        csvwrite(out/'retrieval_summary.csv',ret)
    if a.phase=='prepare': return
    for ds,m,*_ in jobs: assert (out/'retrieval'/'bge-m3'/ds/m/'_verified.json').is_file(), 'Run --phase prepare first'
    for ds,m,*_ in jobs:
        if ds=='realhitbench': assert (out/'retrieval'/'bm25'/ds/m/'_verified.json').is_file(), 'Run --phase prepare first'
    for i in range(6): idle(i)
    modeldir=a.models_dir
    if modeldir is None:
        modeldir=next((p for p in [P(os.environ.get('OLLAMA_MODELS',str(P.home()/'.ollama/models'))),P('/usr/share/ollama/.ollama/models')] if (p/'manifests').is_dir() and os.access(p/'manifests',os.R_OK|os.X_OK)),None)
    if modeldir is None: raise RuntimeError('Model store not readable; pass --models-dir with correct readable path')
    servers=[]; handles=[]; logdir=out/'ollama_logs'; logdir.mkdir(exist_ok=True)
    def cleanup(*_):
        for s in servers:
            if s.poll() is None: s.terminate()
        for s in servers:
            try: s.wait(timeout=20)
            except subprocess.TimeoutExpired: s.kill(); s.wait()
        for f in handles: f.close()
    def interrupted(*_): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupted)
    failures=[]; total=len(jobs)*4
    for stage_model in MODELS:
        pending = any(not (out/'qa'/retr/stage_model.replace(':','_')/ds/m/'_verified.json').is_file()
                      for retr in ('bm25','bge-m3') for ds,m,*_ in jobs)
        if not pending:
            print(f'[MODEL SKIP] {stage_model}: all QA jobs already verified',flush=True)
            continue
        for i in range(6): idle(i)
        print(f'[MODEL START] {stage_model}: all 6 GPUs',flush=True)
        try:
            for i in range(6):
                port=a.port_base+i; model=stage_model
                # Bind test before launch, so an existing unrelated Ollama is never reused.
                import socket
                with socket.socket() as sock: sock.bind(('127.0.0.1',port))
                f=(logdir/f'{stage_model.replace(":","_")}_gpu{i}.log').open('w'); handles.append(f)
                se={**env,'CUDA_VISIBLE_DEVICES':gpu_rows[i][0],'OLLAMA_HOST':f'127.0.0.1:{port}','OLLAMA_MODELS':str(modeldir),'OLLAMA_NUM_PARALLEL':'1','OLLAMA_MAX_LOADED_MODELS':'1','OLLAMA_CONTEXT_LENGTH':str(a.ctx),'OLLAMA_KEEP_ALIVE':'-1','OLLAMA_FLASH_ATTENTION':'1','OLLAMA_KV_CACHE_TYPE':a.kv_type}
                proc=subprocess.Popen(['ollama','serve'],env=se,stdout=f,stderr=subprocess.STDOUT); servers.append(proc)
                for _ in range(60):
                    if proc.poll() is not None: raise RuntimeError(f'Ollama GPU {i} stopped; inspect {f.name}')
                    try: get(f'http://127.0.0.1:{port}/api/tags',timeout=2); break
                    except Exception: time.sleep(1)
                else: raise RuntimeError(f'Ollama port {port} did not become ready')
                tags={x['name']:x['digest'] for x in get(f'http://127.0.0.1:{port}/api/tags')['models']}; assert tags.get(model)==model_digests[model], 'Model digest mismatch'
                native(port,model,[{'role':'user','content':'What is 2+2? Answer only.'}],a.ctx,a.maxout)
                ps=get(f'http://127.0.0.1:{port}/api/ps')['models']; x=next(z for z in ps if z['name']==model or z.get('model')==model)
                if not a.allow_offload and x['size_vram']<x['size']: raise RuntimeError(f'GPU {i}: CPU offloading detected. Try a new output directory with --kv-type q8_0, or reduce --ctx after checking input lengths.')
                print(f'[GPU {i}] {model} ready :{port}, VRAM={x["size_vram"]:,}',flush=True); save(logdir/f'{stage_model.replace(":","_")}_gpu{i}_ps.json',x)
            # All six GPUs share one queue for the active generator.
            import queue
            for retr in ('bm25','bge-m3'):
                q=queue.Queue()
                for j in jobs: q.put(j)
                def gpu_worker(i):
                    model=stage_model; port=a.port_base+i
                    while True:
                        try: ds,m,s,bm,cache=q.get_nowait()
                        except queue.Empty: return
                        folder=out/'qa'/retr/model.replace(':','_')/ds/m; folder.mkdir(parents=True,exist_ok=True); flag=folder/'_verified.json'
                        if flag.exists(): continue
                        attempt=folder/f'attempt_{time.time_ns()}'; attempt.mkdir(); meta={'dataset':ds,'method':m,'retriever':retr,'generator':model,'thinking':False,'gpu':i}
                        cfg={'port':port,'model':model,'model_digest':model_digests[model],'ctx':a.ctx,'maxout':a.maxout,'folder':str(folder),'attempt':str(attempt)}; save(attempt/'worker.json',cfg)
                        try:
                            print(f'[GPU {i}] {retr} {model} {ds}/{m}',flush=True)
                            execute([str(a.python),str(script),'_worker',str(attempt/'worker.json'),*evaluator(a,ds,s,attempt/'evaluation',retr,cache,qa=True,model=model,device='cpu')],attempt/'run.log',{**localenv,'CUDA_VISIBLE_DEVICES':'','OPENAI_BASE_URL':f'http://127.0.0.1:{port}/v1'})
                            r=summary(attempt/'evaluation'); ref=(read(out/'retrieval'/'bm25'/ds/m/'_verified.json') if ds=='realhitbench' else bm) if retr=='bm25' else read(out/'retrieval'/'bge-m3'/ds/m/'_verified.json'); validate_selected(r,ref,ds)
                            stats=read(attempt/'adapter_stats.json')['counts']
                            if r.get('qa_n')!=QA_N[ds] or stats['logical']<QA_N[ds] or stats['failed'] or not isinstance(r.get('exact_match'),(int,float)): raise RuntimeError(f'Incomplete QA or adapter not used: {r.get("qa_n")}, {stats}')
                            extract_calls(folder,meta); pred=predictions(attempt,folder,meta,QA_N[ds]); save(flag,{**r,**meta,'adapter_calls':stats['logical'],'native_calls_this_attempt':stats['native'],'cached_calls_this_attempt':stats['cached'],'predictions_source':pred or 'not found; see llm_calls.csv and raw evaluator outputs','attempt':str(attempt)})
                            with LOCK: aggregate(out); print(f'[DONE {len(list(out.glob("qa/*/*/*/*/_verified.json")))}/{total}] {retr} {model} {ds}/{m} EM={r["exact_match"]}',flush=True)
                        except Exception as e:
                            with LOCK: failures.append({**meta,'error':repr(e),'attempt':str(attempt)}); print(f'[FAILED] {meta} {e}; {attempt}/run.log',flush=True)
                            # Fail fast on this worker; leave other unfinished combinations for resume.
                            return
                with cf.ThreadPoolExecutor(max_workers=6) as pool:
                    for f in [pool.submit(gpu_worker,i) for i in range(6)]: f.result()
                if failures: break
            aggregate(out); save(out/'failures.json',failures)
            if failures: raise RuntimeError(f'{len(failures)} worker(s) failed; inspect failures.json and run.log; rerun same command to resume')
        finally:
            cleanup()
            servers.clear()
            handles.clear()
        print(f'[MODEL DONE] {stage_model}: all 6 GPUs released',flush=True)
    aggregate(out); save(out/'failures.json',failures)
    assert len(list(out.glob('qa/*/*/*/*/_verified.json')))==total,'Incomplete run'
    print(f'[DONE] {out}/summary.csv and macro.csv',flush=True)

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='_worker': worker()
    else: main()
