#!/usr/bin/env python3
import json, subprocess, sys
from pathlib import Path
from audit import ROOT, PAPER, RS
p=Path(sys.argv[1]) if len(sys.argv)>1 else PAPER/'inputs.json'
c=json.loads(p.read_text());d=[z for k,v in c['datasets'].items() for z in ('--dataset',k+'='+v)];s=[z for v in c.get('serializations',[]) for z in ('--serial',v)];q=[z for v in c.get('qa',[]) for z in ('--qa',v)]
def run(*args):subprocess.run([sys.executable,str(PAPER/'audit.py'),*args],cwd=ROOT,check=True)
run('intrinsic',*d,*s,'--expected',str(c.get('expected_tables',300)),'--repeats',str(c.get('repeats',3)),'--encoding',c.get('encoding','o200k_base'))
run('variants')
if q:
    run('stats',*q,'--model',c.get('model_filter','26b'),'--bootstrap',str(c.get('bootstrap',2000)))
    run('sample',*q,'--model',c.get('model_filter','26b'),'--n',str(c.get('human_sample',150)))
else:print('No raw QA inputs: stats and human review not executed.')
