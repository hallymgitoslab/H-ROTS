"""Offline packing checks. --real uses actual tiktoken and Table2Rules.
Run from repo: python3 experiments/test_record_aware.py --real
Optional --dataset PATH tests every supplied table.
"""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from collections import Counter
import evaluate_baselines as ev

class CharacterEncoder:
    """Test double only: one Unicode code point per token."""
    def encode(self,s,**kwargs): return list(s)
    def decode_with_offsets(self,t): return ''.join(t),list(range(len(t)))

class TestEngine:
    def __init__(self,enc):
        self.enc=enc;self.a=SimpleNamespace(chunking='record-aware',chunk_tokens=512,chunk_overlap=64,context_budget=4096,retrieval='bm25');self.chunk_cache={}
    def count(self,s): return len(self.enc.encode(s,disallowed_special=()))
    def fits_native(self,s): return self.count(s)<=self.a.context_budget
    chunk=ev.RetrievalEngine.chunk

FIXTURES=[
 '<table><caption>Results</caption><tr><th>City</th><th>Area (km²)</th></tr>'+''.join(f'<tr><td>City {i}</td><td>{i+100}</td></tr>' for i in range(70))+'</table>',
 '<table><thead><tr><th>Team</th><th colspan="2">Score</th></tr><tr><th>Name</th><th>W</th><th>L</th></tr></thead><tbody><tr><th rowspan="2">A</th><td>2</td><td>1</td></tr><tr><td>3</td><td>0</td></tr></tbody></table>',
 '<table><tr>'+''.join(f'<th>Header {i}</th>' for i in range(30))+'</tr><tr>'+''.join(f'<td>Value {i}</td>' for i in range(30))+'</tr></table>',
 '<table><tr><th>Name</th><th>Description</th></tr><tr><td>A</td><td>'+('long text 한글 🙂 '*180)+'</td></tr></table>',
]

def main():
    p=argparse.ArgumentParser();p.add_argument('--real',action='store_true');p.add_argument('--dataset',action='append',type=Path,default=[]);a=p.parse_args()
    if a.real:
        import tiktoken
        enc=tiktoken.get_encoding('cl100k_base');t2r=ev.load_table2rules()[0]
    else:
        enc=CharacterEncoder()
        # Test the newline rule adapter, not the third-party rule generator.
        def t2r(raw): return '\n'.join('Rule: '+r[0] for r in ev.Grid(raw).rows),None
    cases=list(FIXTURES)
    for path in a.dataset: cases.extend(t['html'] for t in json.loads(path.read_text(encoding='utf-8')))
    totals=Counter(); errors=[]
    for i,raw in enumerate(cases):
        g=ev.Grid(raw)
        for method in ev.METHODS:
            try:
                text=ev.render(method,g,raw,t2r=t2r)
                if not text.strip(): raise ValueError('Empty serialization')
                e=TestEngine(enc);doc=ev.make_retrieval_doc(method,g,raw,text,'Test title',e.a)
                chunks=e.chunk(str(i),doc)
                assert chunks==e.chunk(str(i),doc)
                assert all(0<c['chunk_tokens']<=512 and c['chunk_tokens']==e.count(c['text']) for c in chunks)
                assert {r for c in chunks for r in c['record_ids']}=={str(i)+'#r'+str(j) for j in range(len(doc['record_layout']['records']))}
                assert len({c['id'] for c in chunks})==len(chunks)
                assert all(c['overlap_records']<len(c['record_ids']) for c in chunks)
                totals['cases']+=1;totals['chunks']+=len(chunks);totals['token_fragments']+=sum(c['overflow_mode']=='token_fragment' for c in chunks)
            except Exception as exc: errors.append((i,method,repr(exc)))
    print('REAL' if a.real else 'CHARACTER TEST DOUBLE / MOCK TABLE2RULES',dict(totals))
    for error in errors: print('ERROR',error)
    if errors: raise SystemExit(1)
if __name__=='__main__': main()
