#!/usr/bin/env python3
"""Exploratory source-aligned association decoding from frozen HiTab outputs.
Not native inference F1: positional formats use source row/header geometry;
rule lines use strict, reference-independent text/coordinate alignment.
Abstentions are reported; score common support and full cohort separately.
"""
import argparse, ast, csv, hashlib, io, json, re, unicodedata
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from bs4 import BeautifulSoup

DATASET_SHA='204b0d0c2d33a1a62ecf7aa1dd46edd229b42a329f1ba86eb96d368d7c312f6e'
METHODS=('pandas_csv','tableprovider_nl_sep_pandas_adapter','ltem_official','table2rules_official')
def sha(b): return hashlib.sha256(b).hexdigest()
def req(ok,msg):
    if not ok: raise ValueError(msg)
def rows(p):
    with p.open(encoding='utf-8') as f: return [json.loads(l) for l in f if l.strip()]
def norm(x): return ' '.join(unicodedata.normalize('NFC',str(x)).split()).casefold()
def eq(a,b):
    a,b=norm(a),norm(b)
    if a==b: return True
    if not a and b=='nan': return True
    pat=r'[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?'
    if re.fullmatch(pat,a) and re.fullmatch(pat,b):
        return Decimal(a.replace(',',''))==Decimal(b.replace(',',''))
    return False

def grid(html):
    soup=BeautifulSoup(html,'html.parser'); t=soup.find('table')
    req(t is not None and t.find('table') is None,'Nested/missing table')
    rr=t.find_all('tr'); h=sum(r.find_parent('thead') is not None for r in rr)
    req(h>0 and all(r.find_parent('thead') is not None for r in rr[:h]),'No contiguous THEAD')
    slots={}; tags={}; vals={}; leading=set()
    for i,r in enumerate(rr):
        j=0; cells=r.find_all(['td','th'],recursive=False); front=True
        for cell in cells:
            while (i,j) in slots: j+=1
            o=(i,j); tags[o]=cell; vals[o]=norm(cell.get_text(' ',strip=True))
            if cell.name=='th' and (str(cell.get('scope','')).lower() in ('row','rowgroup') or (front and any(c.name=='td' for c in cells))): leading.add(o)
            if cell.name!='th': front=False
            rs,cs=int(cell.get('rowspan',1)),int(cell.get('colspan',1));req(rs>0 and cs>0,'Invalid span')
            for y in range(i,i+rs):
                for x in range(j,j+cs):
                    req((y,x) not in slots,'Overlap');slots[y,x]=o
            j+=cs
    w=max(c for r,c in slots)+1; n=len(rr)
    req(max(r for r,c in slots)<n,'Span beyond grid')
    return slots,vals,leading,h,n,w

def positional(method,text,g):
    slots,vals,leading,h,n,w=g
    if method=='pandas_csv':
        mat=list(csv.reader(io.StringIO(text))); req(len(mat)==n,'CSV row count')
    elif method=='ltem_official':
        lines=[l.strip() for l in text.splitlines() if l.strip()];req(all(l.startswith('|') and l.endswith('|') for l in lines),'LTEM syntax')
        mat=[[v.strip() for v in l[1:-1].split('|')] for l in lines]
        sep=[i for i,r in enumerate(mat) if r and all(re.fullmatch(r':?-{3,}:?',v) for v in r)]
        req(sep==[h],'LTEM header boundary');mat.pop(h);req(len(mat)==n,'LTEM row count')
        for r,row in enumerate(mat):
            for c,v in enumerate(row):
                if v in ('<<','^^'):
                    prev=(r,c-1) if v=='<<' else (r-1,c)
                    req(prev in slots and slots.get((r,c))==slots[prev],'LTEM merge marker differs from source')
                    mat[r][c]=mat[prev[0]][prev[1]]
    else:
        lines=text.strip('\n').splitlines();req(lines[-1].strip()=='The answer is','NL-Sep suffix');lines=[l for l in lines[:-1] if l.strip()];req(len(lines)==n-h+1,'NL-Sep row count')
        head=[]
        for v in lines[0].split('|'):
            if h==1: head.append((v,))
            else:
                t=ast.literal_eval(v);req(isinstance(t,tuple) and len(t)==h,'NL-Sep header depth');head.append(t)
        mat=[list(x) for x in zip(*head)]+[l.split('|') for l in lines[1:]]
    req(len(mat)==n and all(len(r)==w for r in mat),'Nonrectangular output')
    # Verify positional alignment with source values, ignoring only generated empty header labels.
    visible={}
    for r in range(n):
        for c in range(w):
            o=slots.get((r,c)); v=vals.get(o,''); a=mat[r][c]
            if eq(v,a):
                if o is not None and v: visible[r,c]=o
            elif r<h and not v and re.fullmatch(r'Unnamed: \d+(?:_level_\d+)?',a): pass
            elif r<h and re.fullmatch(re.escape(v)+r'\.\d+',norm(a)) and v: pass # pandas duplicate name: no provenance claimed
            else: raise ValueError('Source alignment mismatch at '+str((r,c)))
    out={}
    for o,v in vals.items():
        r,c=o
        if r<h or not v or visible.get(o)!=o: continue
        col={visible[y,c] for y in range(h) if (y,c) in visible}-{o}
        row={visible[r,x] for x in range(c) if (r,x) in visible and visible[r,x] in leading}-{o}
        out[o]=(col,col|row)
    return out

def rules(text,g):
    slots,vals,leading,h,n,w=g
    body=defaultdict(list); label_index=defaultdict(list)
    for o,v in vals.items():
        if o[0]>=h and v:
            body[v].append(o);label_index[v].append(o)
    colpaths={c:{vals[slots[r,c]]:set() for r in range(h) if (r,c) in slots and vals[slots[r,c]]} for c in range(w)}
    for c in range(w):
        for r in range(h):
            o=slots.get((r,c))
            if o is not None and vals[o]: colpaths[c][vals[o]].add(o)
    mapped=defaultdict(set)
    for line in text.splitlines():
        if ' | ' not in line or ': ' not in line: continue
        # Try every colon-space split; ambiguous delimiters cause abstention.
        matches=set()
        for m in re.finditer(': ',line):
            lhs,v=line[:m.start()],norm(line[m.end():]); p=lhs.split(' | ')
            if len(p)!=2: continue
            rp,cp=([norm(x) for x in part.split(' > ') if norm(x)] for part in p)
            if not cp: continue
            for o in body.get(v,[]):
                r,c=o; ch=colpaths[c]
                if any(len(ch.get(x,set()))!=1 for x in cp): continue
                assoc={next(iter(ch[x])) for x in cp}; same={slots[r,k] for k in range(c) if (r,k) in slots}; ok=True
                for j,x in enumerate(rp):
                    cand={a for a in same if vals[a]==x}
                    if not cand and j<len(rp)-1:
                        cand={a for a in label_index.get(x,[]) if a[0]<r and a[1]<c}
                    if len(cand)!=1: ok=False;break
                    assoc|=cand
                if ok: matches.add((o,frozenset(assoc-{o})))
        if len(matches)==1:
            o,assoc=next(iter(matches));mapped[o].add(assoc)
    return {o:(set(next(iter(a))),set(next(iter(a)))) for o,a in mapped.items() if len(a)==1}

def score(pred,gt):
    return Counter(tp=len(pred&gt),fp=len(pred-gt),fn=len(gt-pred),cells=1,exact=int(pred==gt))
def summarize(c):
    t,p,f=c['tp'],c['fp'],c['fn']
    return dict(c,precision=t/(t+p) if t+p else None,recall=t/(t+f) if t+f else None,f1=2*t/(2*t+p+f) if 2*t+p+f else None,exact_match=c['exact']/c['cells'] if c['cells'] else None)
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--project',type=Path,default=Path.cwd());ap.add_argument('--baselines',type=Path,required=True,help='directory containing four method subdirectories');ap.add_argument('--association-details',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    ds=a.project/'dataset/hitab.json';req(sha(ds.read_bytes())==DATASET_SHA,'Frozen dataset hash mismatch'); data=json.loads(ds.read_text()); data={str(t['id']):t['html'] for t in data};req(len(data)==100,'Expected 100 tables')
    frozen={}; inputs={}
    for m in METHODS:
        p=a.baselines/m/'serializations.jsonl'; rr=rows(p);frozen[m]={str(x['id']):x for x in rr};req(len(rr)==len(frozen[m])==100 and set(frozen[m])==set(data),'Invalid method scope '+m);inputs[m]=sha(p.read_bytes())
        for tid,x in frozen[m].items():req(sha(data[tid].encode())==x['html_sha256'] and sha(x['text'].encode())==x['text_sha256'],'Frozen output hash mismatch '+m+'/'+tid)
    predictions={m:{} for m in METHODS}; failures=[]
    for tid,html in data.items():
        g=grid(html)
        for m in METHODS:
            x=frozen[m][tid]
            try:
                if m=='table2rules_official':
                    req(x['upstream_stats']['table_reports'][0]['render_mode']=='rules','Native flat fallback');p=rules(x['text'],g)
                else:p=positional(m,x['text'],g)
                predictions[m].update({(tid,o):v for o,v in p.items()})
            except (ValueError,SyntaxError,IndexError,KeyError) as e:failures.append(dict(method=m,table_id=tid,reason=str(e)))
    # Reference read only AFTER predictions are finalized. Never used to select coordinates.
    refs=rows(a.association_details);gt={}; predictions['hrots']={}
    for x in refs:
        req(x['status']=='traced','Unexpected untraced H-ROTS cell');k=(x['table_id'],tuple(x['cell']));req(k not in gt,'Duplicate reference');gt[k]={tuple(o) for o in x['row_reference']+x['column_reference']};predictions['hrots'][k]=tuple({tuple(o) for o in x[f'{mode}_prediction']} for mode in ('explicit','contextual'))
    req(len(gt)==10520 and len({k[0] for k in gt})==95 and sum(map(len,gt.values()))==44428,'Reference cohort mismatch')
    common=set(gt).intersection(*(set(p) for p in predictions.values())); result=[]; details=[]
    for m,p in predictions.items():
        mapped=set(gt)&set(p)
        for i,mode in enumerate(('explicit_or_column','contextual')):
            for scope,keys in [('all_abstain_as_missing',set(gt)),('method_mapped',mapped),('common_mapped',common)]:
                c=Counter()
                for k in keys:c.update(score(p[k][i] if k in p else set(),gt[k]))
                result.append(dict(method=m,mode=mode,scope=scope,mapped_cells=len(mapped),common_cells=len(common),**summarize(c)))
        for k in sorted(gt): details.append(dict(method=m,table_id=k[0],cell=k[1],mapped=k in p,reference=sorted(gt[k]),explicit=sorted(p[k][0]) if k in p else [],contextual=sorted(p[k][1]) if k in p else []))
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'metrics.json').write_text(json.dumps({'protocol':'exploratory source-aligned decoder, not native structural F1; H-ROTS prior cohort; abstentions as missing is conservative recovery score','dataset_sha256':DATASET_SHA,'baseline_file_sha256':inputs,'reference_sha256':sha(a.association_details.read_bytes()),'cohort_cells':len(gt),'common_cells':len(common),'results':result,'alignment_failures':failures},indent=2),encoding='utf-8')
    with (a.out/'metrics.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
    with (a.out/'details.jsonl').open('w') as f:
        for x in details:f.write(json.dumps(x)+'\n')
    for x in result:
        if x['scope'] in ('all_abstain_as_missing','common_mapped'):print(x['method'],x['mode'],x['scope'],x['mapped_cells'],x['common_cells'], 'F1',x['f1'])
if __name__=='__main__':main()
