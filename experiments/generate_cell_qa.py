#!/usr/bin/env python3
"""Deterministic source-cell lookup questions, independent of serializers."""
import argparse, hashlib, json, random, re, unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from bs4 import BeautifulSoup


def norm(s):
    return ' '.join(unicodedata.normalize('NFC', str(s)).casefold().split())

def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def label(s):
    return json.dumps(s, ensure_ascii=False)

def numeric(s):
    return bool(re.fullmatch(r'[+\-−]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?%?', s))


def source_grid(raw):
    table=BeautifulSoup(raw,'html.parser').find('table')
    if table is None or table.find('table'): raise ValueError('missing or nested table')
    trs=[r for r in table.find_all('tr') if r.find_parent('table') is table]
    if not trs: raise ValueError('no rows')
    cells=[]; slots={}; groups=[]
    for r,tr in enumerate(trs):
        section=tr.find_parent(['thead','tbody','tfoot'])
        group=section.name if section and section.find_parent('table') is table else ''
        groups.append(group); c=0
        for tag in tr.find_all(['td','th'],recursive=False):
            while (r,c) in slots: c+=1
            try: rs,cs=int(tag.get('rowspan',1)),int(tag.get('colspan',1))
            except (TypeError,ValueError): raise ValueError('invalid span')
            if not (1<=rs<=len(trs)-r and 1<=cs<=1000): raise ValueError('unsupported span')
            v=' '.join(' '.join(tag.stripped_strings).split())
            if len(v)>2000: raise ValueError('oversized cell')
            i=len(cells)
            cells.append(dict(row=r+1,column=c+1,rowspan=rs,colspan=cs,tag=tag.name,scope=tag.get('scope',''),value=v))
            for rr in range(r,r+rs):
                for cc in range(c,c+cs):
                    if (rr,cc) in slots: raise ValueError('overlapping cells')
                    slots[rr,cc]=i
            c+=cs
    if not slots: raise ValueError('empty table')
    width=max(c for r,c in slots)+1
    depth=0
    while depth<len(groups) and groups[depth]=='thead': depth+=1
    if not depth:
        first=[x for x in cells if x['row']==1]
        if not first or any(x['tag']!='th' for x in first): raise ValueError('ambiguous header boundary')
        depth=1
        while depth<len(trs):
            current=[x for x in cells if x['row']==depth+1]
            crossing=any(x['tag']=='th' and x['row']<=depth<x['row']+x['rowspan']-1 for x in cells)
            if current and all(x['tag']=='th' for x in current) and crossing: depth+=1
            else: break
    if depth>=len(trs): raise ValueError('no body')
    cap=table.find('caption',recursive=False)
    caption=' '.join(' '.join(cap.stripped_strings).split()) if cap else ''
    return cells,slots,width,depth,groups,caption


def candidates(d,name):
    cells,slots,width,depth,groups,caption=source_grid(d['html'])
    def origin(r,c): return slots.get((r,c))
    def val(r,c):
        i=origin(r,c);return cells[i]['value'] if i is not None else ''
    def unique_origins(ids): return list(dict.fromkeys(i for i in ids if i is not None and cells[i]['value']))
    paths=[unique_origins(origin(r,c) for r in range(depth)) for c in range(width)]
    path_labels=[[cells[i]['value'] for i in p] for p in paths]
    path_keys=[tuple(map(norm,p)) for p in path_labels]
    path_counts=Counter(path_keys)
    leaf_counts=Counter(norm(p[-1]) for p in path_labels if p)
    body=[r for r in range(depth,len(groups)) if groups[r]!='tfoot']
    prefix_counts={n:Counter(tuple(norm(val(r,c)) for c in range(n)) for r in body) for n in range(1,min(3,width-1)+1)}
    results=[]
    for i,x in enumerate(cells):
        r=x['row']-1;c=x['column']-1;answer=x['value']
        if r not in body or c<1 or x['tag']!='td' or x['scope'] or x['rowspan']!=1 or x['colspan']!=1:continue
        if not answer or len(answer)>160 or norm(answer) in {'-','–','—','n/a','na','unknown','null','?','…'}:continue
        if not paths[c] or path_counts[path_keys[c]]!=1:continue
        if any(cells[j]['tag']!='th' for j in paths[c]):continue
        row_ids=None
        for n in range(1,min(3,c)+1):
            ids=[origin(r,k) for k in range(n)]; labels=[val(r,k) for k in range(n)]
            if None in ids or i in ids or len(set(ids))!=len(ids) or not all(labels):continue
            if any(cells[j]['row']<=depth for j in ids):continue
            if prefix_counts[n][tuple(map(norm,labels))]==1:
                row_ids=ids;break
        if row_ids is None:continue
        rows=[cells[j]['value'] for j in row_ids]; cols=path_labels[c]
        # Explicit labels and full paths; no target value or opaque table ID in question.
        subject=('In the table '+label(caption)+', ') if caption and len(caption)<=180 else ''
        question=subject+'What is the value in the row beginning with '+', '.join(map(label,rows))+' under '+ ' > '.join(map(label,cols))+'?'
        # Prevent literal answer leakage through labels or caption, including numeric token boundaries.
        if re.search(r'(?<!\w)'+re.escape(norm(answer))+r'(?!\w)', norm(question)):continue
        typ='header_disambiguation' if len(cols)>1 and leaf_counts[norm(cols[-1])]>1 else ('hierarchical_column' if len(cols)>1 else ('multi_label_row' if len(rows)>1 else 'single_cell'))
        qid='cellqa-'+hashlib.sha256(json.dumps([name,d['id'],r,c],ensure_ascii=False).encode()).hexdigest()[:24]
        evidence=lambda j: {k:cells[j][k] for k in ('row','column','rowspan','colspan','value')}
        results.append(dict(qid=qid,question=question,answer=answer,question_type=typ,value_type='numeric' if numeric(answer) else 'text',row_labels=rows,column_path=cols,evidence={'target':evidence(i),'row_identifiers':[evidence(j) for j in row_ids],'column_headers':[evidence(j) for j in paths[c]]},header_depth=depth))
    return results


def generate(name,data,cap,seed):
    pools={}; skipped={}; question_counts=Counter()
    for d in data:
        try: qs=candidates(d,name)
        except ValueError as e: qs=[];skipped[str(d['id'])]=str(e)
        pools[d['id']]=qs
        question_counts.update(norm(q['question']) for q in qs)
    out=[]; types=Counter(); values=Counter(); excluded=0; eligible=0; pool_count=0
    for d in data:
        qs=[q for q in pools[d['id']] if question_counts[norm(q['question'])]==1]
        excluded+=len(pools[d['id']])-len(qs);pool_count+=len(qs)
        eligible+=bool(qs)
        rng=random.Random(int(hashlib.sha256(f'{seed}|{name}|{d["id"]}'.encode()).hexdigest(),16));rng.shuffle(qs)
        chosen=[];row_count=Counter();col_count=Counter();local_types=Counter();local_values=Counter()
        while qs and len(chosen)<cap:
            # Prefer diverse question categories, rows, columns and answer types.
            k=min(range(len(qs)),key=lambda k:(local_types[qs[k]['question_type']],row_count[qs[k]['evidence']['target']['row']],col_count[qs[k]['evidence']['target']['column']],local_values[qs[k]['value_type']]))
            q=qs.pop(k);chosen.append(q);row_count[q['evidence']['target']['row']]+=1;col_count[q['evidence']['target']['column']]+=1;local_types[q['question_type']]+=1;local_values[q['value_type']]+=1
        types.update(local_types);values.update(local_values)
        # Keep every original table as a retrieval distractor, even if zero eligible questions.
        out.append({**d,'qas':chosen})
    report=dict(dataset=name,source_tables=len(data),eligible_tables=eligible,questions=sum(types.values()),question_types=dict(types),value_types=dict(values),candidate_count=pool_count,duplicate_question_candidates_excluded=excluded,skipped_parse=skipped,zero_question_tables=[d['id'] for d in out if not d['qas']])
    return out,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',action='append',required=True,metavar='NAME=PATH');p.add_argument('--questions-per-table',type=int,default=5);p.add_argument('--seed',type=int,default=42);p.add_argument('--out-dir',type=Path,default=Path('cell_qa_datasets'));a=p.parse_args()
    if a.questions_per_table<1:p.error('positive cap required')
    a.out_dir.mkdir(parents=True,exist_ok=True);reports=[];names=set();sources={}
    for arg in a.dataset:
        name,sep,path=arg.partition('=')
        if not sep or not re.fullmatch(r'[A-Za-z0-9_-]+',name) or name in names:p.error('unique NAME=PATH required')
        names.add(name);raw=Path(path).read_bytes();data=json.loads(raw)
        if not isinstance(data,list) or not data or len({d['id'] for d in data})!=len(data):raise ValueError('invalid dataset or duplicate IDs')
        ds,report=generate(name,data,a.questions_per_table,a.seed);sources[name]=hashlib.sha256(raw).hexdigest();reports.append(report);write(a.out_dir/(name+'.json'),ds)
        print(json.dumps({k:v for k,v in report.items() if k not in ('skipped_parse','zero_question_tables')},ensure_ascii=False),flush=True)
    write(a.out_dir/'generation_report.json',reports);write(a.out_dir/'generation_manifest.json',dict(seed=a.seed,questions_per_table=a.questions_per_table,sources_sha256=sources,generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),notes='Generated lookup QA, not official WTQ/HiTab questions. Row prefix is a positional selector, not necessarily a semantic row hierarchy. Coordinates are 1-based span-expanded HTML coordinates. Uniqueness is conservatively checked over generated candidates; cross-table semantic ambiguity may remain.'))

if __name__=='__main__':main()
