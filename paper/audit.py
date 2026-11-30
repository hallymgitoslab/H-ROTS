#!/usr/bin/env python3
"""Read-only paper audit. Explicit inputs; no guessed experiment provenance."""
import argparse, ast, csv, hashlib, importlib.util, io, json, random, re, sqlite3, statistics, sys, tarfile, time, tracemalloc
import os
from contextlib import closing
from collections import Counter, defaultdict
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
PAPER=ROOT/'paper'; RS=PAPER/'rs'
def sha(x): return hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()
def dump(p,x): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def table(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with p.open('w',encoding='utf-8',newline='') as f:
        if fields: w=csv.DictWriter(f,fields);w.writeheader();w.writerows(rows)
def pick(r,*keys,default=None): return next((r[k] for k in keys if k in r and r[k] is not None and r[k]!=''),default)
def records(spec):
    name,sep,member=str(spec).partition('::');p=Path(name)
    if not p.is_absolute():p=ROOT/p
    if p.suffix in ('.db','.sqlite','.sqlite3'):
        if not sep:raise ValueError('SQLite requires path::table')
        if not re.fullmatch(r'[\w]+',member):raise ValueError('Unsafe table name')
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row;return [dict(r) for r in db.execute(f'SELECT * FROM "{member}"')]
    if sep:
        with tarfile.open(p,'r:*') as t:
            f=t.extractfile(member)
            if f is None:raise ValueError(spec)
            s=f.read().decode('utf-8-sig')
        ext=Path(member).suffix
    else:s=p.read_text(encoding='utf-8-sig');ext=p.suffix
    if ext=='.csv':return list(csv.DictReader(io.StringIO(s)))
    if ext=='.jsonl':return [json.loads(l) for l in s.splitlines() if l.strip()]
    a=json.loads(s)
    if isinstance(a,dict):a=pick(a,'tables','data','records','results')
    if not isinstance(a,list) or not all(isinstance(r,dict) for r in a):raise ValueError('Expected record array: '+str(spec))
    return a
def named(s):
    n,sep,p=s.partition('=')
    if not sep:raise ValueError('Use NAME=PATH: '+s)
    return n.lower(),p
def datasets(specs):
    out={}
    for spec in specs:
        ds,p=named(spec)
        for r in records(p):
            tid=str(pick(r,'table_id','id',default=''));html=pick(r,'html','table_html')
            if not tid or not isinstance(html,str):raise ValueError('Dataset requires id and html: '+p)
            if (ds,tid) in out:raise ValueError('Duplicate dataset/table: '+tid)
            out[ds,tid]=r
    return out
def canon(m):
    m=str(m).lower().replace('-','_')
    return {'proposed_compact':'compact','proposed_fullpath':'fullpath','h_rots_compact':'compact','h_rots_fullpath':'fullpath','table2rules':'table2rules_official','ltem':'ltem_official'}.get(m,m)
def ident(r,ds=None):
    return str(pick(r,'dataset','dataset_name','benchmark',default=ds or '')).lower(),str(pick(r,'table_id','id','tid',default=''))
def load_parser(path):
    path=Path(path).resolve();sys.path.insert(0,str(ROOT));s=importlib.util.spec_from_file_location('paper_parser',path);m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;s.loader.exec_module(m);return m
def inventory_paths():
    excluded={'.git','paper','__pycache__','.venv','venv','.retrieval_cache','node_modules'}
    for root, dirs, files in os.walk(ROOT, followlinks=False):
        dirs[:]=sorted(d for d in dirs if d not in excluded and not d.startswith('.'))
        for name in sorted(files):
            yield Path(root)/name

def inventory():
    out=[]
    for p in inventory_paths():
        if not p.is_file():continue
        if p.suffix not in ('.json','.jsonl','.csv','.sqlite','.sqlite3','.db','.gz','.py'):continue
        row={'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size}
        try:
            if p.name.endswith(('.tar.gz','.tgz')):
                with tarfile.open(p) as t:row['members']='\n'.join(m.name for m in t if m.isfile() and Path(m.name).suffix in ('.json','.jsonl','.csv','.db','.sqlite','.sqlite3'))
            elif p.suffix in ('.sqlite','.sqlite3','.db'):
                with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:row['schema']=json.dumps(db.execute("SELECT name,sql FROM sqlite_master WHERE type='table'").fetchall(),ensure_ascii=False)
            elif p.suffix=='.json' and p.stat().st_size<=50_000_000:
                try:
                    a=records(str(p));row['keys']=str(list(a[0])) if a else '[]'
                    if a and all(isinstance(x.get('html'),str) and isinstance(x.get('qas'),list) for x in a):row.update(dataset_tables=len(a),dataset_questions=sum(len(x['qas']) for x in a))
                except (ValueError,TypeError,KeyError):pass
            elif p.suffix in ('.csv','.jsonl'):
                with p.open(encoding='utf-8-sig',errors='replace') as f:row['keys']=str(next(csv.reader(f))) if p.suffix=='.csv' else str(list(json.loads(f.readline())))
        except Exception as e:row['error']=str(e)
        out.append(row)
    table(RS/'inventory'/'files.csv',out)
    dump(RS/'inventory'/'dataset_candidates.json',[r for r in out if 'dataset_tables' in r])
    print('Inventory:',RS/'inventory'/'files.csv')
    for r in out:
        if r.get('keys') or r.get('members') or r.get('schema'):print(r['path'],str(r.get('keys') or r.get('schema') or r.get('members'))[:500])
def geometry(html):
    soup=BeautifulSoup(html,'html.parser');t=soup.find('table')
    if not t:return dict(rowspan=0,colspan=0,nested=0,explicit_header_rows=0,leading_th_rows=0,multiheader=False)
    cells=[c for c in t.find_all(['th','td']) if c.find_parent('table') is t];rows=[r for r in t.find_all('tr') if r.find_parent('table') is t]
    def span(c,k):
        try:return int(c.get(k,1))>1
        except:return False
    n=sum(r.find_parent('thead') is not None for r in rows);leading=0
    for r in rows:
        c=r.find_all(['td','th'],recursive=False)
        if c and all(x.name=='th' for x in c):leading+=1
        else:break
    return dict(rowspan=sum(span(c,'rowspan') for c in cells),colspan=sum(span(c,'colspan') for c in cells),nested=len(t.find_all('table')),explicit_header_rows=n,leading_th_rows=leading,multiheader=max(n,leading)>1)
BRANCHES={'_extract_data_with_headers':'explicit_thead','_infer_mixed_matrix':'mixed_matrix','_infer_header_row_table_from_first_row':'inferred_th_header','_infer_section_title_row':'sectioned_kv','_extract_data_scenario_2':'th_kv','_extract_td_report_preamble':'td_report','_extract_td_matrix':'td_matrix','_extract_td_spanned_fallback':'td_spanned_fallback','_extract_td_typed_fallback':'td_typed_fallback','_extract_td_offset_pairs':'td_offset_fallback','_extract_data_scenario_3':'td_legacy_fallback'}
def traced(m,html):
    fn=m.process_html_table_be;path=fn.__code__.co_filename;tree=ast.parse(Path(path).read_text());lines={}
    for x in ast.walk(tree):
        if isinstance(x,ast.Assign) and isinstance(x.value,ast.Name) and x.value.id in ('unit_text','new_headers','section_text'):
            for t in x.targets:
                if isinstance(t,ast.Name) and t.id in ('current_unit','current_headers','current_section'):lines[x.lineno]=t.id
    stack=[];events=Counter();outer=[];candidate=Counter()
    def trace(f,event,arg):
        if f.f_code.co_filename!=path:return None
        name=f.f_code.co_name
        if event=='call' and name==fn.__name__:stack.append(f)
        if event=='line' and name=='_extract_data_with_dynamic_headers' and f.f_lineno in lines:events[('outer:' if len(stack)==1 else 'nested:')+lines[f.f_lineno]]+=1
        if event=='return' and stack:
            if name in BRANCHES and f.f_back is stack[-1]:
                accepted=(arg is not None if name in ('_infer_mixed_matrix','_extract_td_report_preamble','_extract_td_matrix') else bool(arg) if name.startswith('_infer') or 'fallback' in name or name=='_extract_td_offset_pairs' else True)
                candidate[('outer:' if len(stack)==1 else 'nested:')+name+(':accepted' if accepted else ':rejected')]+=1
                if accepted and len(stack)==1:outer.append(BRANCHES[name])
            if name in ('_extract_td_parallel_blocks','_extract_td_sparse_matrix') and arg is not None:events[('outer:' if len(stack)==1 else 'nested:')+name]+=1
            if name==fn.__name__ and stack[-1] is f:stack.pop()
        return trace
    old=sys.gettrace();sys.settrace(trace)
    try:r=fn(html)
    finally:sys.settrace(old)
    return r,outer[-1] if outer else 'unclassified',dict(events),dict(candidate)
def same(a,b):
    if type(a)!=type(b):return False
    if isinstance(a,dict):return list(a)==list(b) and all(same(a[k],b[k]) for k in a)
    if isinstance(a,list):return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    return a==b
EXAMPLES={'A':'csv/203-csv/503.csv','B':'hitab:1569','C':'economy-table39','F':'environment-table34'}
SYN={'D':'<table><tr><th>Country</th><td>Korea</td><th>Capital</th><td>Seoul</td></tr><tr><th>Country</th><td>Japan</td><th>Capital</th><td>Tokyo</td></tr></table>','E':'<table><tr><th colspan="2">Profile</th></tr><tr><th>Name</th><td>Alice</td></tr><tr><th>Age</th><td>25</td></tr></table>','G':'<table><thead><tr><th>Region</th><th>Details</th></tr></thead><tbody><tr><td>Asia</td><td><table><thead><tr><th>Year</th><th>Count</th></tr></thead><tbody><tr><td>2023</td><td>10</td></tr></tbody></table></td></tr></tbody></table>'}
def intrinsic(a):
    ds=datasets(a.dataset);m=load_parser(a.parser);out=RS/a.out;out.mkdir(parents=True,exist_ok=True);old={}
    for spec in a.serial:
        for r in records(spec):
            k=(*ident(r),canon(pick(r,'method','serializer','representation')));s=pick(r,'text','serialization','serialized_text','content',default=None)
            if k[-1] not in ('fullpath','compact'):continue
            if not isinstance(s,str) or not all(k):raise ValueError('Stored serialization requires dataset,id,method,text')
            if k in old and old[k]!=s:raise ValueError('Conflicting historical serialization: '+str(k))
            old[k]=s
    enc=None
    try:
        import tiktoken;enc=tiktoken.get_encoding(a.encoding)
    except Exception as e:print('Token metric unavailable:',e)
    rows=[];serial=[];examples=[];fail=[];branch=Counter();event_counts=Counter()
    for (d,i),rec in ds.items():
        h=pick(rec,'html','table_html');row={'dataset':d,'table_id':i,'source_sha256':sha(h),**geometry(h)}
        try:
            r,b,ev,can=traced(m,h);row.update(branch=b,fallback='fallback' in b,events=json.dumps(ev),candidates=json.dumps(can),records=len(r));branch[b]+=1;event_counts.update(ev)
            c=m.rows_to_compact_text(r);row['roundtrip']=same(r,m.compact_text_to_rows(c));row['nonempty']=bool(r)
            if not row['roundtrip']:fail.append(dict(dataset=d,table_id=i,records=r,compact=c,decoded=m.compact_text_to_rows(c)))
            for mode in ('fullpath','compact'):
                fun=lambda:m.html_table_to_multiline_text(h,mode=mode);s=fun();times=[]
                for _ in range(a.repeats):t=time.perf_counter();fun();times.append((time.perf_counter()-t)*1000)
                tracemalloc.start()
                try:fun();peak=tracemalloc.get_traced_memory()[1]
                finally:tracemalloc.stop()
                k=(d,i,mode);prior=old.get(k);row.update({mode+'_sha256':sha(s),mode+'_stored_sha256':sha(prior) if prior is not None else '',mode+'_hash_status':'missing' if prior is None else 'match' if s==prior else 'mismatch',mode+'_median_ms':statistics.median(times),mode+'_peak_python_bytes':peak,mode+'_tokens':len(enc.encode(s,disallowed_special=())) if enc else None});serial.append(dict(dataset=d,table_id=i,method=mode,text=s))
            for x,tid in EXAMPLES.items():
                if i==tid or i.endswith(':'+tid):examples.append((x,d,i,h))
        except Exception as e:row['error']=repr(e)
        rows.append(row)
    examples.extend((x,'synthetic',x,h) for x,h in SYN.items())
    ex=[]
    for x,d,i,h in examples:
        try:ex.append(dict(example=x,dataset=d,table_id=i,html=h,records=m.process_html_table_be(h),fullpath=m.html_table_to_multiline_text(h),compact=m.html_table_to_multiline_text(h,mode='compact')))
        except Exception as e:ex.append(dict(example=x,error=repr(e)))
    expected={
        'A':('Rank: 1\nName: Matti Hautamäki\nNationality: FIN\n1st (m): 132.0\n2nd (m): 131.5\nPoints: 274.3',)*2,
        'B':('age group: 15 or older\nwomen.non-aboriginal.percent: 14.7\nwomen.aboriginal.percent: 22.0\nmen.non-aboriginal.percent: 12.5\nmen.aboriginal.percent: 14.6','age group: 15 or older\nwomen:\n    non-aboriginal.percent: 14.7\n    aboriginal.percent: 22.0\nmen:\n    non-aboriginal.percent: 12.5\n    aboriginal.percent: 14.6'),
        'C':('Client: Client 1\nPolicy: WKF018956\n2016 Commission: $200.00\n2017 Commission: $225.00\n\nClient: Client 1\nPolicy: CPP65338791\n2016 Commission: $89.00\n2017 Commission: $99.00',)*2,
        'D':('Country: Korea\nCapital: Seoul\n\nCountry: Japan\nCapital: Tokyo',)*2,
        'E':('Profile.Name: Alice\n\nProfile.Age: 25',)*2,
        'F':('End Use: Potable use\nDaily Exposure Volume (L): 2.4\nExposure Frequency (days/year): 365\nFraction of Population Exposed: 1\nKey Assumptions: 90th percentile per capita U.S. ingestion1,2',)*2,
        'G':('Region: Asia\nDetails:\n    Details.Year: 2023\n    Details.Count: 10','Region: Asia\nDetails: @list\n    - @dict\n        Year: 2023\n        Count: 10')}
    for x in ex:
        if 'error' in x:continue
        for mode,exp in zip(('fullpath','compact'),expected[x['example']]):
            actual=x[mode];actual=actual.split('\n\n',1)[1] if actual.startswith('## ') and '\n\n' in actual else actual
            x[mode+'_paper_match']=actual==exp if x['example'] in SYN else actual==exp or actual.startswith(exp+'\n\n')
            x[mode+'_paper_expected']=exp
    dump(out/'examples_A_G.json',ex);dump(out/'roundtrip_failures.json',fail);table(out/'tables.csv',rows);table(out/'branches.csv',[dict(branch=k,tables=v) for k,v in branch.items()]);dump(out/'events.json',event_counts)
    with (out/'serializations.jsonl').open('w') as f:
        for r in serial:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    summary=dict(parser=str(a.parser),parser_sha256=sha(Path(a.parser).read_bytes()),datasets=a.dataset,stored_sources=a.serial,tables=len(rows),expected_tables=a.expected,roundtrip_pass=sum(r.get('roundtrip') is True for r in rows),empty=sum(r.get('nonempty') is False for r in rows),errors=sum('error'in r for r in rows),hash_status={mode:dict(Counter(r.get(mode+'_hash_status','error') for r in rows)) for mode in ('fullpath','compact')},extra_stored=len(set(old)-{(r['dataset'],r['table_id'],r['method']) for r in serial}),examples_found=sorted(set(x['example'] for x in ex)),token_encoding=a.encoding if enc else None,header_definition='max(explicit THEAD rows, leading all-TH rows)>1; proxy, not gold',memory_definition='tracemalloc Python allocations only')
    summary['fallback_tables']=sum(r.get('fallback') is True for r in rows);summary['fallback_ratio']=summary['fallback_tables']/len(rows) if rows else None
    summary['reproduction_verified']=len(rows)==a.expected and not summary['errors'] and summary['roundtrip_pass']==len(rows) and not summary['empty'] and all(r.get(mode+'_hash_status')=='match' for r in rows for mode in ('fullpath','compact'))
    summary['paper_examples_match']={x['example']:{mode:x.get(mode+'_paper_match') for mode in ('fullpath','compact')} for x in ex}
    branch_rows=[];metrics=[]
    for name in sorted({r['dataset'] for r in rows}|{'all'}):
        subset=[r for r in rows if name=='all' or r['dataset']==name];n=len(subset)
        for b,count in Counter(r.get('branch','error') for r in subset).items():branch_rows.append(dict(dataset=name,branch=b,tables=count,ratio=count/n))
        for mode in ('fullpath','compact'):
            z=[r for r in subset if mode+'_median_ms' in r];times=sorted(r[mode+'_median_ms'] for r in z);tokens=[r[mode+'_tokens'] for r in z if r[mode+'_tokens'] is not None];peaks=[r[mode+'_peak_python_bytes'] for r in z]
            if z:metrics.append(dict(dataset=name,method=mode,tables=n,measured=len(z),median_ms=statistics.median(times),mean_ms=statistics.mean(times),p95_ms=times[max(0,__import__('math').ceil(.95*len(times))-1)],peak_python_bytes=max(peaks),median_peak_python_bytes=statistics.median(peaks),total_tokens=sum(tokens) if len(tokens)==len(z) else None,token_tables=len(tokens)))
    table(out/'branch_by_dataset.csv',branch_rows);table(out/'performance.csv',metrics);table(out/'events.csv',[dict(event=k,count=v) for k,v in sorted(event_counts.items())])
    dump(out/'summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))
    if len(rows)!=a.expected or summary['errors'] or summary['roundtrip_pass']!=len(rows) or summary['empty'] or any(r.get(mode+'_hash_status')!='match' for r in rows for mode in ('fullpath','compact')):print('AUDIT INCOMPLETE OR FAILED: inspect summary; no verified reproduction claim')
def bit(x):
    if x is None or x=='':return None
    s=str(x).strip().lower()
    if s in ('1','1.0','true','correct','yes'):return 1
    if s in ('0','0.0','false','incorrect','no'):return 0
    raise ValueError('Not binary: '+str(x))
def qa_rows(specs,model):
    out={}
    for spec in specs:
        ret,p=named(spec)
        for r in records(p):
            actual=str(pick(r,'model','actual_model','model_name',default=''));rr=str(pick(r,'retriever','retrieval',default=ret)).lower()
            if actual and model.lower() not in actual.lower():continue
            if ret!='auto' and rr!=ret:continue
            d,i=ident(r);m=canon(pick(r,'method','serializer','representation'));q=pick(r,'question','query');g=pick(r,'gold','reference_answer','answer','ground_truth');pred=pick(r,'prediction','candidate_answer','pred','response','generated_answer',default=None)
            if not d or not i or not m or m=='none' or not q or g is None or pred is None or rr=='auto':raise ValueError('Missing QA identity, answer, method or retriever: '+p)
            qid=str(pick(r,'qid','question_id',default=q));rep=str(pick(r,'repeat',default='0'));k=(d,i,qid,rr,rep,m)
            x=dict(dataset=d,table_id=i,qid=qid,retriever=rr,repeat=rep,method=m,question=str(q),gold=str(g),prediction=str(pred),exact=bit(pick(r,'exact','exact_match','exact_correct','em')),semantic=bit(pick(r,'llm_correct','semantic_correct','semantic_match','ai_correct','judge_correct','llm_verdict')),model=actual)
            if k in out and out[k]!=x:raise ValueError('Conflicting QA row: '+str(k))
            out[k]=x
    if not out:raise ValueError('No matching QA records')
    return list(out.values())
def bootstrap(a):
    out=RS/'qa_stats';rows=qa_rows(a.qa,a.model);geo={(r['dataset'],r['table_id']):r for r in records(str(RS/a.intrinsic/'tables.csv'))};groups=defaultdict(list);missing=[]
    for r in rows:
        g=geo.get((r['dataset'],r['table_id']));
        if g is None:missing.append((r['dataset'],r['table_id']));continue
        for axis,val in [('branch',g['branch']),('multiheader_proxy',g['multiheader']),('all','all')]:groups[(r['dataset'],r['retriever'],r['method'],axis,val)].append(r)
    summary=[]
    for (d,ret,m,axis,v),items in sorted(groups.items()):
        for metric in ('exact','semantic'):
            z=[r[metric] for r in items if r[metric] is not None];summary.append(dict(dataset=d,retriever=ret,method=m,axis=axis,group=v,metric=metric,n=len(items),scored=len(z),tables=len(set(r['table_id'] for r in items)),accuracy=sum(z)/len(z) if z else None))
    table(out/'subgroups.csv',summary);pairs=[];rng=random.Random(a.seed)
    def key(r):return r['dataset'],r['table_id'],r['qid'],r['retriever'],r['repeat']
    by=defaultdict(dict)
    for r in rows:by[r['method']][key(r)]=r
    for base in sorted(set(by)-{'compact'}):
        if 'compact' not in by:break
        for metric in ('exact','semantic'):
            p=defaultdict(lambda:[0,0,0]);common=set(by['compact'])&set(by[base]);valid=0
            for k in sorted(common):
                x,y=by['compact'][k],by[base][k]
                if (x['question'],x['gold'])!=(y['question'],y['gold']):raise ValueError('Paired question/gold differs: '+str(k))
                if x[metric] is None or y[metric] is None:continue
                p[k[:2]][0]+=x[metric]-y[metric];p[k[:2]][1]+=1;valid+=1
            strata=defaultdict(list)
            for (d,i),(delta,n,_) in p.items():strata[d].append((delta,n))
            if not p:continue
            def stat(z):return sum(x for x,n in z)/sum(n for x,n in z)
            obs=[t for z in strata.values() for t in z];sim=sorted(stat([t for z in strata.values() for t in rng.choices(z,k=len(z))]) for _ in range(a.bootstrap))
            pairs.append(dict(comparator=base,metric=metric,paired_responses=valid,common_keys=len(common),compact_keys=len(by['compact']),baseline_keys=len(by[base]),tables=len(p),delta_pp=100*stat(obs),ci_low_pp=100*sim[int(.025*(len(sim)-1))],ci_high_pp=100*sim[int(.975*(len(sim)-1))],replicates=a.bootstrap,seed=a.seed))
    intervals=[]
    for (ret,m) in sorted({(r['retriever'],r['method']) for r in rows}|{('combined',r['method']) for r in rows}):
        subset=[r for r in rows if r['method']==m and (ret=='combined' or r['retriever']==ret)]
        for metric in ('exact','semantic'):
            clusters=defaultdict(lambda:[0,0])
            for r in subset:
                if r[metric] is not None:
                    z=clusters[r['dataset'],r['table_id']];z[0]+=r[metric];z[1]+=1
            strata=defaultdict(list)
            for (d,i),z in clusters.items():strata[d].append(tuple(z))
            if not clusters:continue
            obs=list(clusters.values());sims=[[],[]]
            for _ in range(a.bootstrap):
                z=[t for v in strata.values() for t in rng.choices(v,k=len(v))];sims[0].append(sum(x for x,n in z)/sum(n for x,n in z));sims[1].append(statistics.mean(x/n for x,n in z))
            for agg,observed,sim in zip(('micro','table_macro'),(sum(x for x,n in obs)/sum(n for x,n in obs),statistics.mean(x/n for x,n in obs)),sims):
                sim.sort();intervals.append(dict(retriever=ret,method=m,metric=metric,aggregation=agg,n=sum(n for x,n in obs),tables=len(obs),accuracy=observed,ci_low=sim[int(.025*(len(sim)-1))],ci_high=sim[int(.975*(len(sim)-1))],replicates=a.bootstrap,seed=a.seed))
    table(out/'accuracy_table_bootstrap.csv',intervals)
    table(out/'paired_table_bootstrap.csv',pairs);dump(out/'coverage.json',dict(rows=len(rows),missing_geometry=sorted(set(missing)),missing_model=sum(not r['model'] for r in rows),missing_semantic=sum(r['semantic'] is None for r in rows),inputs=a.qa,model_filter=a.model));print('QA stats:',out)
def sample(a):
    rows=qa_rows(a.qa,a.model);unique={};counts=Counter()
    for r in rows:
        if r['semantic'] is None:continue
        k=sha(json.dumps([r['question'],r['gold'],r['prediction']],ensure_ascii=False));counts[k]+=1
        if k in unique and unique[k]['semantic']!=r['semantic']:raise ValueError('Inconsistent semantic verdict: '+k)
        unique[k]=r
    keys=sorted(unique);rng=random.Random(a.seed);rng.shuffle(keys);keys=keys[:a.n];blind=[];secret=[]
    for j,k in enumerate(keys,1):
        r=unique[k];b=dict(review_id=f'R{j:04}',dataset=r['dataset'],table_id=r['table_id'],question=r['question'],reference_answer=r['gold'],candidate_answer=r['prediction'],human_correct='',human_reason='');blind.append(b);secret.append(dict(review_id=b['review_id'],triple_sha256=k,ai_correct=r['semantic'],response_count=counts[k]))
    out=RS/'human_review';table(out/'blind.csv',blind);table(out/'private_key.csv',secret);dump(out/'sample_manifest.json',dict(unique_pool=len(unique),sample=len(keys),seed=a.seed,unit='uniform unique question/reference/candidate triple'));print('Review blind.csv only; keep private_key.csv hidden until finished')
def agreement(a):
    out=RS/'human_review';key={r['review_id']:bit(r['ai_correct']) for r in records(str(out/'private_key.csv'))};human={}
    for r in records(a.blind):
        i=r['review_id'];v=bit(r['human_correct']);
        if i in human or i not in key:raise ValueError('Invalid review ID: '+i)
        if v is not None:human[i]=v
    if not human:raise ValueError('No human ratings')
    n=len(human);po=sum(v==key[i] for i,v in human.items())/n;p=sum(human.values())/n;q=sum(key[i] for i in human)/n;pe=p*q+(1-p)*(1-q);dump(out/'agreement.json',dict(rated=n,total=len(key),agreement=po,cohen_kappa=(po-pe)/(1-pe) if pe!=1 else None,confusion={f'human_{x}_ai_{y}':sum(v==x and key[i]==y for i,v in human.items()) for x in (0,1) for y in (0,1)}));print((out/'agreement.json').read_text())
def variants(a):
    src=Path(a.parser).read_text();tree=ast.parse(src);out=PAPER/'variants';out.mkdir(exist_ok=True)
    sets={'no_schema_refresh':['_detect_schema_refresh_row'],'no_td_inference':['_extract_td_report_preamble','_extract_td_matrix','_extract_td_spanned_fallback','_extract_td_typed_fallback','_extract_td_offset_pairs']}
    for name,targets in sets.items():
        edits=[]
        for n in tree.body:
            if isinstance(n,ast.FunctionDef) and n.name in targets:
                x=n.body[1] if isinstance(n.body[0],ast.Expr) and isinstance(n.body[0].value,ast.Constant) and isinstance(n.body[0].value.value,str) else n.body[0];edits.append((x.lineno-1,' '*x.col_offset+'return None  # paper ablation\n'))
        if len(edits)!=len(targets):print('SKIP unsupported parser version:',name);continue
        lines=src.splitlines(keepends=True)
        for i,l in sorted(edits,reverse=True):lines.insert(i,l)
        s=''.join(lines);compile(s,name,'exec');p=out/(name+'.py');p.write_text(s);dump(out/(name+'.json'),dict(source_sha256=sha(src),variant_sha256=sha(s),disabled=targets));print(p)
def main():
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True);sp.add_parser('inventory');i=sp.add_parser('intrinsic');i.add_argument('--dataset',action='append',required=True);i.add_argument('--serial',action='append',default=[]);i.add_argument('--parser',default=str(ROOT/'html_table.py'));i.add_argument('--out',default='intrinsic');i.add_argument('--expected',type=int,default=300);i.add_argument('--repeats',type=int,default=3);i.add_argument('--encoding',default='o200k_base');s=sp.add_parser('stats');s.add_argument('--intrinsic',default='intrinsic');s.add_argument('--bootstrap',type=int,default=2000);h=sp.add_parser('sample');h.add_argument('--n',type=int,default=150)
    for x in (s,h):x.add_argument('--qa',action='append',required=True);x.add_argument('--model',default='26b');x.add_argument('--seed',type=int,default=42)
    g=sp.add_parser('agreement');g.add_argument('--blind',default=str(RS/'human_review'/'blind.csv'));v=sp.add_parser('variants');v.add_argument('--parser',default=str(ROOT/'html_table.py'));a=p.parse_args();{'inventory':lambda _:inventory(),'intrinsic':intrinsic,'stats':bootstrap,'sample':sample,'agreement':agreement,'variants':variants}[a.cmd](a)
if __name__=='__main__':main()
