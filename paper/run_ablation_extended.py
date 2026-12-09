#!/usr/bin/env python3
"""Isolated two-variant extension of the historical V4-native ablation."""
import argparse, ast, csv, difflib, json, sys, subprocess
from collections import Counter
from pathlib import Path
import run_native_gpu_v4 as native

ROOT = native.ROOT
P = ROOT / 'paper'
OUT = P / 'rs' / 'ablation_extended_v1'
VAR = ('no_origin_transition_guards', 'no_dynamic_body_context')
PARSER_SHA = '84d5e83d82e4d5b0261f234b653a9c106b796f89d77feb9ebad012bc0c8a128f'
NATIVE_SHA = 'bd2cb3a4573d75e019dc32bd21483029612462dc749716c78c91d534f07a89a6'

def require(ok, message):
    if not ok: raise RuntimeError(message)

def replace(src, old, new):
    require(src.count(old) == 1, 'Unexpected parser layout: '+old[:100])
    return src.replace(old, new, 1)

def transform_function(src, name, edit):
    matches = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == name]
    require(len(matches)==1, 'Missing/duplicate function: '+name)
    n = matches[0]; lines = src.splitlines(keepends=True)
    body = ''.join(lines[n.lineno-1:n.end_lineno]); updated = edit(body)
    require(body != updated, 'No edit in '+name)
    return ''.join(lines[:n.lineno-1])+updated+''.join(lines[n.end_lineno:])

def origin_th(s):
    s=replace(s,'                split_sections[j] = None\n                inherited_rows.add(j)\n','                inherited_rows.add(j)  # diagnostic: do not suppress inherited split-section candidates\n')
    s=replace(s,'if unit_text and row_idx not in inherited_rows and row_idx + 1 < len(rows):','if unit_text and row_idx + 1 < len(rows):')
    start=s.index('            inherited = [j for j, c in enumerate(full_origins[row_idx])')
    end=s.index('            flush_buffer()\n            current_headers = new_headers',start)
    return s[:start]+'            # Ablation: apply detected schema as a full replacement, without origin-aware guard.\n'+s[end:]

def origin_td(s):
    return replace(s,'if end > start and not inherited and not spanning and i + 1 < len(rows):','if end > start and i + 1 < len(rows):  # ablate body rowspan transition guards')

def frozen_th(s):
    s=replace(s,'unit_text = _detect_unit_row(tr, current_headers)','unit_text = None  # retain initial unit only')
    s=replace(s,'new_headers = _detect_schema_refresh_row(tr, current_headers, allow_all_th_schema_refresh=allow_all_th_schema_refresh)','new_headers = None  # retain initial headers only')
    s=replace(s,'section_text = _detect_section_row(tr, current_headers)','section_text = None  # retain initial section only')
    return replace(s,'if not section_text and split_sections[row_idx]:','if False and split_sections[row_idx]:  # no body section transitions')

def frozen_td(s):
    return replace(s,'if end > start and not inherited and not spanning and i + 1 < len(rows):','if False:  # freeze initial TD body context')

def variant_sources(src):
    result={}
    for name, f, g in [(VAR[0],origin_th,origin_td),(VAR[1],frozen_th,frozen_td)]:
        v=transform_function(src,'_extract_data_with_dynamic_headers',f)
        v=transform_function(v,'_extract_td_matrix',g)
        compile(v,name,'exec');result[name]=v
    return result

def generate():
    require(native.digest(ROOT/'html_table.py')==PARSER_SHA,'Parser differs from uploaded version; do not patch automatically')
    require(native.digest(Path(native.__file__))==NATIVE_SHA,'Native runner differs from uploaded version; review first')
    src=(ROOT/'html_table.py').read_text()
    for name,v in variant_sources(src).items():
        target=P/'variants'/f'{name}.py'
        native.put(target,v.encode());native.put(target.with_suffix('.json'),native.js(dict(source_sha256=PARSER_SHA,variant_sha256=native.digest(target),disabled=['body rowspan transition guards'] if name==VAR[0] else ['body header/section/unit transitions'],functions=['_extract_data_with_dynamic_headers','_extract_td_matrix'])))
        diff=''.join(difflib.unified_diff(src.splitlines(True),v.splitlines(True),fromfile='html_table.py',tofile=target.name))
        native.put(OUT/'diffs'/f'{name}.patch',diff.encode())
        print('[VARIANT]',target,flush=True)

def setup():
    native.VAR=VAR
    native.WORK=OUT/'gpu_native'
    sys.path.insert(0,str(ROOT))
    generate()

def leaves(x):
    if isinstance(x,dict):
        for v in x.values():yield from leaves(v)
    elif isinstance(x,list):
        for v in x:yield from leaves(v)
    elif x not in ('',None):yield json.dumps(x,ensure_ascii=False)

def preflight(v4,c):
    control=native.loadmod(ROOT/'html_table.py','extended_control')
    mods={v:native.loadmod(P/'variants'/f'{v}.py','extended_'+v) for v in VAR}
    rows=[]
    for d in native.DS:
        data=native.read(ROOT/'dataset'/f'{d}.json'); require(len(data)==100,'Expected 100 tables: '+d)
        frozen={m:{str(r['id']):r['text'] for r in native.jsonl(v4/'preprocessed'/d/m/'serializations.jsonl')} for m in native.OURS}
        require(all(len(v)==100 for v in frozen.values()),'Frozen ID count mismatch')
        for t in data:
            tid=str(t['id']); h=t['html']; base=control.process_html_table_be(h)
            for m in native.OURS:
                mode=m.removeprefix('proposed_'); require(control.html_table_to_multiline_text(h,mode=mode)==frozen[m][tid],f'Frozen output mismatch: {d}/{tid}/{m}')
            for name,mod in mods.items():
                z=mod.process_html_table_be(h)
                require(bool(z),f'Empty records: {d}/{tid}/{name}')
                compact=mod.html_table_to_multiline_text(h,mode='compact')
                full=mod.html_table_to_multiline_text(h,mode='fullpath')
                require(bool(compact.strip()) and bool(full.strip()),f'Empty serialization: {d}/{tid}/{name}')
                require(json.dumps(mod.compact_text_to_rows(mod.rows_to_compact_text(z)),ensure_ascii=False)==json.dumps(z,ensure_ascii=False),f'Ordered roundtrip failed: {d}/{tid}/{name}')
                b,a=Counter(leaves(base)),Counter(leaves(z))
                rows.append(dict(variant=name,dataset=d,table_id=tid,compact_changed=compact!=frozen['proposed_compact'][tid],fullpath_changed=full!=frozen['proposed_fullpath'][tid],control_records=len(base),variant_records=len(z),removed_scalar_occurrences=sum((b-a).values()),added_scalar_occurrences=sum((a-b).values())))
        print('[PREFLIGHT]',d,flush=True)
    require(len(rows)==600,'Unexpected preflight count')
    OUT.mkdir(parents=True,exist_ok=True)
    import io
    buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    native.put(OUT/'preflight_tables.csv',buf.getvalue().encode())
    summary=[]
    for v in VAR:
        for d in (*native.DS,'all'):
            z=[r for r in rows if r['variant']==v and (d=='all' or r['dataset']==d)]
            summary.append(dict(variant=v,dataset=d,tables=len(z),compact_changed=sum(r['compact_changed'] for r in z),fullpath_changed=sum(r['fullpath_changed'] for r in z),scalar_multiset_changed=sum(bool(r['removed_scalar_occurrences'] or r['added_scalar_occurrences']) for r in z)))
    native.put(OUT/'preflight_summary.json',native.js(summary));print(json.dumps(summary,indent=2),flush=True)
    require(all(any(r['compact_changed'] or r['fullpath_changed'] for r in rows if r['variant']==v) for v in VAR),'A variant changed no tables: no GPU run warranted')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('phase',choices=('generate','preflight','prepare','run'));a=ap.parse_args()
    setup()
    if a.phase=='generate':return
    c=native.read(native.CFG);v4=native.check(c,'ablation')
    preflight(v4,c)
    if a.phase=='preflight':return
    methods=tuple(v+'__'+m for v in VAR for m in native.OURS)
    runner=native.WORK/'runner_ablation.py'
    native.put(runner,native.patched_runner(native.RUN.read_text(),'gemma4:26b',methods).encode())
    dst,_,rows=native.source('ablation',v4,c);native.bm25(dst,rows)
    if a.phase=='prepare':return
    out=OUT/'native_v4'
    cmd=[sys.executable,str(runner),'--root',str(ROOT),'--source',str(dst),'--out',str(out),'--python',sys.executable,'--ctx',str(c['ctx']),'--maxout',str(c['maxout']),'--batch',str(c['batch']),'--cache-kind',c['cache_kind'],'--kv-type',c['kv_type'],'--port-base','11535','--phase','all']
    if c.get('bge_revision'):cmd+=['--revision',c['bge_revision']]
    subprocess.run(cmd,cwd=ROOT,check=True)
    native.compare(out)
    subprocess.run([sys.executable,str(P/'ablation_extended_report.py'),'export'],cwd=ROOT,check=True)

if __name__=='__main__':main()
