#!/usr/bin/env python3
"""Join baseline logs to generated gold cells; literal coverage is only a proxy."""
import argparse, csv, html, json, re, unicodedata
from collections import defaultdict
from pathlib import Path

def norm(s): return ' '.join(unicodedata.normalize('NFC', str(s)).casefold().split())
def contains(text,value): return bool(re.search(r'(?<!\w)'+re.escape(norm(value))+r'(?!\w)',text))
def read_lines(path):
    if not path.exists():return
    with path.open(encoding='utf-8') as f:
        for i,line in enumerate(f,1):
            try:yield json.loads(line)
            except json.JSONDecodeError as e:raise ValueError(f'{path}:{i}: invalid JSON') from e

def key(x):return (x['dataset'],str(x['id']),str(x['qid']),x['method'])
def ratio(xs):return sum(xs)/len(xs) if xs else None

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',action='append',required=True,metavar='NAME=PATH');p.add_argument('--results',type=Path,required=True);a=p.parse_args()
    gold={}
    for arg in a.dataset:
        name,sep,path=arg.partition('=')
        if not sep:raise ValueError('NAME=PATH required')
        for table in json.loads(Path(path).read_text(encoding='utf-8')):
            for q in table['qas']:
                k=(name,str(table['id']),str(q['qid']))
                if k in gold:raise ValueError('duplicate gold key')
                gold[k]=q
    qa=defaultdict(dict)
    for r in read_lines(a.results/'qa.jsonl'):
        k=key(r);repeat=r.get('repeat',0)
        if repeat in qa[k] and qa[k][repeat]['cache_key']!=r['cache_key']:raise ValueError('conflicting QA logs; use a single experiment directory')
        qa[k][repeat]=r
    rows=[];seen=set()
    for r in read_lines(a.results/'retrieval_contexts.jsonl'):
        k=key(r)
        if k in seen:raise ValueError('duplicate retrieval log key')
        seen.add(k);q=gold[k[:3]]
        if r['question']!=q['question']:raise ValueError('question differs from dataset')
        t=norm(html.unescape(r['context']));v=contains(t,q['answer']);row=all(contains(t,x) for x in q['row_labels']);col=all(contains(t,x) for x in q['column_path'])
        ans=list(qa[k].values());
        if any(x['gold']!=q['answer'] or x['question']!=q['question'] or x['retrieved_chunks']!=r['retrieved_chunks'] for x in ans):raise ValueError('QA and retrieval logs disagree')
        rows.append(dict(dataset=k[0],id=k[1],qid=k[2],method=k[3],question_type=q['question_type'],value_type=q['value_type'],question=q['question'],gold=q['answer'],gold_row=q['evidence']['target']['row'],gold_column=q['evidence']['target']['column'],table_hit=bool(r['retrieval_hit']),context_tokens=r['context_tokens'],value_literal_present=v,row_labels_literal_present=row,column_labels_literal_present=col,all_literals_present=v and row and col,table_hit_and_all_literals=bool(r['retrieval_hit']) and v and row and col,qa_repeats=len(ans),exact_match=ratio([x['exact'] for x in ans]),numeric_match=ratio([x['numeric'] for x in ans]),unknown_rate=ratio([norm(x['prediction'])=='unknown' for x in ans])))
    if not rows:raise ValueError('no retrieval rows')
    grouped=defaultdict(list)
    for r in rows:
        for group in ['all','type:'+r['question_type'],'value:'+r['value_type']]:grouped[r['dataset'],r['method'],group].append(r)
    summary=[]
    for (dataset,method,group),rs in sorted(grouped.items()):
        qa_rows=[r for r in rs if r['qa_repeats']];hit_qa=[r for r in qa_rows if r['table_hit']]
        item=dict(dataset=dataset,method=method,group=group,n=len(rs),qa_n=len(qa_rows),table_recall=ratio([r['table_hit'] for r in rs]),mean_context_tokens=ratio([r['context_tokens'] for r in rs]),exact_match=ratio([r['exact_match'] for r in qa_rows]),numeric_match=ratio([r['numeric_match'] for r in qa_rows]),em_given_table_hit=ratio([r['exact_match'] for r in hit_qa]),unknown_rate=ratio([r['unknown_rate'] for r in qa_rows]))
        for f in ('value_literal_present','row_labels_literal_present','column_labels_literal_present','all_literals_present','table_hit_and_all_literals'):item[f+'_rate']=ratio([r[f] for r in rs])
        summary.append(item)
    for filename,records in [('cell_qa_details.csv',rows),('cell_qa_summary.csv',summary)]:
        with (a.results/filename).open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    (a.results/'cell_qa_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Wrote',a.results/'cell_qa_summary.csv','and cell_qa_details.csv')
    print('Literal coverage is NOT cell provenance recall: values/labels may occur in distractor cells or separate chunks, or be escaped differently.')
if __name__=='__main__':main()
