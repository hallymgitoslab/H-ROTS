import csv,io,glob,tarfile,json,hashlib,collections,pathlib
import argparse,statistics
HERE=pathlib.Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description='Reassemble exact historical verdicts and frozen conversational direct reviews; no new judgments.')
parser.add_argument('--archive',type=pathlib.Path,required=True)
parser.add_argument('--out',type=pathlib.Path,required=True)
args=parser.parse_args()
ROOT=HERE.parents[3]
OUT=args.out;OUT.mkdir(parents=True,exist_ok=True)
audit=json.load(open(ROOT/'paper/results/tomate_rag_20261220/audit.json'))
def ident(r,fields):return tuple(str(r[f]) for f in fields)
F='dataset id qid question gold prediction'.split()
def sha(k):return hashlib.sha256(json.dumps(k,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
rows=[]
with args.archive.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==audit['archive_sha256']
with tarfile.open(args.archive) as tar:
 for e in audit['evidence']:
  b=tar.extractfile(e['qa_path']).read()
  assert hashlib.sha256(b).hexdigest()==e['qa_sha256']
  for l in b.splitlines():
   r=json.loads(l); k=ident(r,F)
   rows.append(dict(key=k,uid=sha(k),condition=[e[f] for f in ('retriever','generator','dataset','method')]))
assert len(rows)==32094
freq=collections.Counter(tuple(r['key']) for r in rows)
cache=collections.defaultdict(list)
def add(k,v,s,reason,source):
 assert len(k)==6
 if v in ('1','0','1.0','0.0','True','False'):
  cache[k].append((int(v in ('1','1.0','True')),s,reason,source))
for model in ['26b','31b']:
 files=sorted((ROOT/f'results/v4/{model}/qwen3_embedding/qa_parts').glob('*.txt'))
 raw=b''.join(f.read_bytes() for f in files)
 r=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
 count=0
 for x in r:
  add(ident(x,F),x['semantic_correct'],f'results/v4/{model}/qwen3_embedding/qa_parts/part-*.txt (concatenated):{r.line_num}',x['judgment_reason'],x['judge_source']);count+=1
 print(model,count)
p=ROOT/'results/v4/26b/paper_cpu/analysis/proposed_qa_with_structure.csv'
with p.open(encoding='utf-8-sig',newline='') as h:
 r=csv.DictReader(h)
 for x in r:add(ident(x,'dataset table_id qid question reference_answer candidate_answer'.split()),x['llm_correct'],f'{p.relative_to(ROOT)}:{r.line_num}',x['new_review_reason'],x['judge_source'])
for p in sorted(ROOT.glob('paper/results/nlsep_addon_20261201/llm_direct/NL-Sep_LLM_labels_parts/*.csv')):
 with p.open(encoding='utf-8-sig',newline='') as h:
  r=csv.DictReader(h)
  for x in r:add(ident(x,'dataset table_id question_id question reference prediction'.split()),x['judge_correct'],f'{p.relative_to(ROOT)}:{r.line_num}',x['judge_reason'],'NL-Sep direct conversational review')
import lzma
meta=json.load(open(ROOT/'results/v4/qwen/qwen3_embedding/verdict_index.json'))
d=json.load(lzma.open(ROOT/'results/paper_complete_20261129/qa_evidence.json.xz'))
qr=[]
for q,c,p,*_ in d['rows']:
 cond=d['conditions'][c]
 if cond[0].startswith('embedding_qwen3'):
  qr.append((cond[2],*d['questions'][q],d['predictions'][p]))
keys=sorted(set(qr))
assert len(qr)==meta['response_count'] and len(keys)==meta['unique_key_count']==len(meta['codes'])
assert hashlib.sha256(''.join(json.dumps(k,ensure_ascii=False,separators=(',',':'))+'\n' for k in keys).encode()).hexdigest()==meta['key_sha256']
for i,(k,code) in enumerate(zip(keys,meta['codes'])):
 add(k,str(int(code in '1cC')),f'results/v4/qwen/qwen3_embedding/verdict_index.json:codes[{i}]',meta['codes_legend'][code],f'Qwen index {meta["codes_legend"][code]}')
reused=[];pending=[]
for k,n in sorted(freq.items(),key=lambda kv:(-kv[1],kv[0])):
 c=cache.get(k,[])
 if c and len({x[0] for x in c})==1:
  reused.append(dict(uid=sha(k),label=c[0][0],count=n,sources=list(dict.fromkeys(c))))
 else:pending.append(dict(uid=sha(k),key=k,count=n,conflicting_cache=bool(c)))
print('Unique',len(freq),'reused',len(reused),sum(r['count'] for r in reused),'pending',len(pending),sum(r['count'] for r in pending),'conflicts',sum(r['conflicting_cache'] for r in pending))
print('reused source counts',collections.Counter(s for r in reused for s in {c[3] for c in r['sources']}))

# Historical cache source priority: independently identifiable conversational
# provenance first, then previous labels, then explicitly deterministic history.
# All existing sources must agree, regardless of priority.
def priority(c):
 s=c[3].lower()
 return (0 if 'direct' in s or 'question-aware' in s or 'question_aware' in s else
         2 if 'deterministic' in s else 1, c[2]=='', c[1],c[2])
direct=list(csv.DictReader((HERE/'direct_verdicts.csv').open(encoding='utf-8',newline='')))
by_uid={r['uid']:r for r in direct}
assert len(by_uid)==len(direct)==len(pending) and set(by_uid)=={r['uid'] for r in pending}
ledger={}
for r in reused:
 c=min(r['sources'],key=priority)
 ledger[r['uid']]=dict(uid=r['uid'],correct=r['label'],response_count=r['count'],provenance='historical_exact_six_field',
    source=c[1],source_kind=c[3],reason=c[2] or 'Previously recorded semantic verdict; original rationale not recorded.',
    reason_code='',historical_conflict=0)
for r in pending:
 a=by_uid[r['uid']]
 assert int(a['response_count'])==r['count'] and int(a['historical_conflict'])==int(r['conflicting_cache'])
 assert a['correct'] in ('0','1') and a['reason_code'] in 'NV MPEFU'.replace(' ','') and a['reason']
 assert int(a['correct'])==int(a['reason_code'] in 'EF')
 ledger[r['uid']]=dict(uid=r['uid'],correct=int(a['correct']),response_count=r['count'],
    provenance='new_direct_conversational_review',source='direct_verdicts.csv',source_kind='direct conversational GPT-6.2 review',
    reason=a['reason'],reason_code=a['reason_code'],historical_conflict=int(r['conflicting_cache']))
assert len(ledger)==len(freq)==3922 and sum(r['response_count'] for r in ledger.values())==len(rows)==32094
def write(name,data):
 with (OUT/name).open('w',encoding='utf-8',newline='') as h:
  w=csv.DictWriter(h,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
write('verdict_ledger.csv',list(ledger.values()))
groups=collections.defaultdict(list)
for r in rows:
 a=ledger[r['uid']]
 groups[tuple(r['condition'])].append((r,a))
def calc(items):
 n=len(items);c=sum(a['correct'] for _,a in items)
 return dict(responses=n,semantic_correct=c,semantic_micro_pct=100*c/n,
             new_direct_responses=sum(a['provenance'].startswith('new') for _,a in items))
conditions=[]
for (retr,gen,ds,m),items in sorted(groups.items()):
 conditions.append(dict(retriever=retr,generator=gen,dataset=ds,method=m,**calc(items)))
assert len(conditions)==54
write('semantic_conditions.csv',conditions)
def group_metrics(keys):
 output=[]
 grouped=collections.defaultdict(list)
 for (retr,gen,ds,m),items in groups.items():
  c=dict(retriever=retr,generator=gen,dataset=ds,method=m)
  grouped[tuple(c[k] for k in keys)].extend(items)
 for key,items in sorted(grouped.items()):
  data=collections.defaultdict(list); tables=collections.defaultdict(list)
  for r,a in items:
   data[r['condition'][2]].append(a['correct'])
   tables[tuple(r['key'][:2])].append(a['correct'])
  output.append(dict(zip(keys,key),**calc(items),
   semantic_dataset_macro_pct=100*statistics.mean(statistics.mean(v) for v in data.values()),
   semantic_table_macro_pct=100*statistics.mean(statistics.mean(v) for v in tables.values())))
 return output
write('semantic_aggregate.csv',group_metrics(['method']))
write('semantic_by_model_retriever.csv',group_metrics(['method','generator','retriever']))
write('semantic_by_dataset.csv',group_metrics(['method','dataset']))
write('semantic_overall.csv',group_metrics([]))
prov=collections.defaultdict(list)
for a in ledger.values():prov[(a['provenance'],a['source_kind'])].append(a)
write('semantic_provenance.csv',[dict(provenance=k[0],source_kind=k[1],unique_inputs=len(v),responses=sum(a['response_count'] for a in v),correct_responses=sum(a['response_count']*a['correct'] for a in v)) for k,v in sorted(prov.items())])
info=dict(archive_sha256=audit['archive_sha256'],responses=len(rows),conditions=len(groups),unique_inputs=len(ledger),historical_unique=len(reused),historical_responses=sum(x['count'] for x in reused),new_unique=len(pending),new_responses=sum(x['count'] for x in pending),new_correct_unique=sum(int(x['correct']) for x in direct),new_correct_responses=sum(int(x['correct'])*int(x['response_count']) for x in direct),historical_conflicts=sum(x['conflicting_cache'] for x in pending),missing=0,judge='Direct conversational GPT-6.2; reasoning-effort metadata not independently available; no API; historical labels preserve original provenance',direct_verdicts_sha256=hashlib.sha256((HERE/'direct_verdicts.csv').read_bytes()).hexdigest())
(OUT/'semantic_audit.json').write_text(json.dumps(info,indent=2)+'\n')
print(json.dumps(info,indent=2))

# Descriptive matched-embedding comparison: three generators, three datasets,
# one retriever. Historical aggregate is not a fresh uniform-judge rerun.
comparison=[]
for m in sorted({k[3] for k in groups}):
 selected=[pair for k,items in groups.items() if k[0]=='qwen3-embedding-0.6b' and k[3]==m for pair in items]
 assert len(selected)==5349
 ds=collections.defaultdict(list);tables=collections.defaultdict(list)
 for r,a in selected:
  ds[r['key'][0]].append(a['correct']); tables[tuple(r['key'][:2])].append(a['correct'])
 comparison.append(dict(method=m,responses=len(selected),semantic_correct=sum(a['correct'] for _,a in selected),semantic_micro_pct=100*statistics.mean(a['correct'] for _,a in selected),semantic_dataset_macro_pct=100*statistics.mean(statistics.mean(v) for v in ds.values()),semantic_table_macro_pct=100*statistics.mean(statistics.mean(v) for v in tables.values()),source='TOMATE retrospective mixed-provenance review'))
with (ROOT/'results/v4/qwen/qwen3_embedding/all_generators_rankings.csv').open() as h:
 for r in csv.DictReader(h):
  if r['method'] not in ('proposed_compact','proposed_fullpath'):continue
  assert int(r['n'])==5349
  comparison.append(dict(method=r['method'],responses=int(r['n']),semantic_correct=int(r['semantic_correct']),semantic_micro_pct=float(r['semantic_micro_pct']),semantic_dataset_macro_pct=float(r['semantic_dataset_macro_pct']),semantic_table_macro_pct=float(r['semantic_table_macro_pct']),source='Historical H-ROTS embedding semantic rankings'))
assert len(comparison)==4
write('semantic_matched_embedding_comparison.csv',comparison)
