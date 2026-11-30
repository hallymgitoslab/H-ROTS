#!/usr/bin/env python3
"""H-ROTS V4: coordinate-based header association evaluation on existing HiTab audit.

Run with the frozen parser, dataset and prior structural evaluation directory.
No model calls. Runtime provenance instrumentation must preserve parser output.
Report explicit associations and a separate, declared record-context decoder.
"""
import argparse
import ast
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from bs4 import BeautifulSoup, Tag

PARSER_SHA = '84d5e83d82e4d5b0261f234b653a9c106b796f89d77feb9ebad012bc0c8a128f'
DATASET_SHA = '204b0d0c2d33a1a62ecf7aa1dd46edd229b42a329f1ba86eb96d368d7c312f6e'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def plain(x):
    return str(x)


class S(str):
    """Each character retains its source DOM cell coordinate, or None."""
    def __new__(cls, text, marks=None):
        obj = super().__new__(cls, text)
        obj.marks = tuple(marks) if marks is not None else (None,) * len(obj)
        assert len(obj.marks) == len(obj)
        return obj

    def __getitem__(self, key):
        v = super().__getitem__(key)
        return S(v, self.marks[key] if isinstance(key, slice) else (self.marks[key],))

    def strip(self, chars=None):
        start = len(self) - len(super().lstrip(chars))
        end = len(super().rstrip(chars))
        return self[start:max(start, end)]

    def lstrip(self, chars=None):
        return self[len(self)-len(super().lstrip(chars)):]

    def rstrip(self, chars=None):
        return self[:len(super().rstrip(chars))]

    def split(self, sep=None, maxsplit=-1):
        parts = super().split(sep, maxsplit)
        result, pos = [], 0
        for part in parts:
            start = self.find(part, pos)
            result.append(self[start:start+len(part)])
            pos = start + len(part) + (len(sep) if sep is not None else 0)
        return result

    def __add__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return S(plain(self)+plain(other), self.marks + marks(other))

    def __radd__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return S(plain(other)+plain(self), marks(other) + self.marks)


def marks(s):
    return s.marks if isinstance(s, S) else (None,) * len(s)


def origins(s):
    return {c for c in s.marks if c is not None} if isinstance(s, S) else set()


def traced_str(x=''):
    return x if isinstance(x, S) else str(x)


def traced_join(sep, values):
    values = list(values)
    result = plain(sep).join(values)
    if not isinstance(sep, S) and not any(isinstance(v, S) for v in values):
        return result
    out = []
    for i, v in enumerate(values):
        if i:
            out.extend(marks(sep))
        out.extend(marks(v))
    return S(result, out)


def carry(before, after):
    """Retain source coordinates through normalization (not arbitrary edits)."""
    if not isinstance(before, S) or not isinstance(after, str):
        return after
    if plain(before) == plain(after):
        return S(after, before.marks)
    out = [None]*len(after)
    for op, i, j, k, l in SequenceMatcher(None, plain(before), plain(after), autojunk=False).get_opcodes():
        if op == 'equal':
            out[k:l] = before.marks[i:j]
        elif op == 'replace':
            src = {c for c in before.marks[i:j] if c is not None}
            if len(src) == 1:
                out[k:l] = [next(iter(src))]*(l-k)
    return S(after, out)


class Instrument(ast.NodeTransformer):
    """Only change string construction to propagate provenance, not branches."""
    def visit_Call(self, node):
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == 'str':
            node.func = ast.Name(id='_trace_str', ctx=ast.Load())
        elif isinstance(node.func, ast.Attribute) and node.func.attr == 'join' and len(node.args) == 1 and not node.keywords:
            node = ast.Call(func=ast.Name(id='_trace_join', ctx=ast.Load()), args=[node.func.value, node.args[0]], keywords=[])
        return node

    def visit_JoinedStr(self, node):
        # Preserve simple f-string substitutions, including generated suffixes.
        if all(isinstance(v, ast.Constant) or (isinstance(v, ast.FormattedValue) and v.conversion == -1 and v.format_spec is None) for v in node.values):
            args = [v if isinstance(v, ast.Constant) else ast.Call(func=ast.Name(id='_trace_str', ctx=ast.Load()), args=[self.visit(v.value)], keywords=[]) for v in node.values]
            return ast.Call(func=ast.Name(id='_trace_join', ctx=ast.Load()), args=[ast.Constant(''), ast.List(elts=args, ctx=ast.Load())], keywords=[])
        return node


def load_parser(path, trace=False):
    spec = importlib.util.spec_from_file_location('hrots_trace' if trace else 'hrots_plain', path)
    mod = importlib.util.module_from_spec(spec)
    if trace:
        mod.__dict__.update(_trace_str=traced_str, _trace_join=traced_join)
        tree = ast.fix_missing_locations(Instrument().visit(ast.parse(path.read_text(encoding='utf-8'))))
        exec(compile(tree, str(path), 'exec'), mod.__dict__)
    else:
        spec.loader.exec_module(mod)
    return mod


def get_grid(mod, soup):
    table = soup.find('table')
    if table is None or table.find('table'):
        raise ValueError('missing or nested table (not supported by this evaluation)')
    rows = [r for r in table.find_all('tr') if r.find_parent('table') is table]
    return mod._cell_origin_grid(rows)


def lookup_grid(grid):
    coord, tags = {}, {}
    for r, row in enumerate(grid):
        for c, tag in enumerate(row):
            if tag is not None and id(tag) not in coord:
                coord[id(tag)] = (r,c)
                tags[(r,c)] = tag
    return coord, tags


def jsontext(x):
    return json.dumps(x, ensure_ascii=False)


class Tracer:
    def __init__(self, mod):
        self.mod = mod

    def run(self, html):
        m = self.mod
        lookup, tags, keep = {}, {}, []
        original_parse = m._parse_table_document
        original_cell = m.process_cell
        original_get_text = Tag.get_text
        originals = {name: getattr(m,name) for name in ('_clean_text','_clean_header_text','_clean_multiline_text','_normalize_value_for_storage')}
        def parse(html):
            soup = original_parse(html)
            if not keep:
                keep.append(soup)
                l,t = lookup_grid(get_grid(m,soup))
                lookup.update(l); tags.update(t)
            return soup
        def label(text, tag):
            coord = lookup.get(id(tag))
            if isinstance(text,str) and coord is not None:
                return S(text,[coord]*len(text))
            return text
        def get_text(tag,*args,**kwargs):
            return label(original_get_text(tag,*args,**kwargs),tag)
        def process_cell(tag):
            return label(original_cell(tag),tag)
        def wrapped(fn):
            def f(value,*args,**kwargs):
                return carry(value,fn(value,*args,**kwargs))
            return f
        try:
            m._parse_table_document = parse
            m.process_cell = process_cell
            Tag.get_text = get_text
            for name, fn in originals.items():
                setattr(m,name,wrapped(fn))
            records = m.process_html_table_be(html)
        finally:
            Tag.get_text = original_get_text
            m.process_cell = original_cell
            m._parse_table_document = original_parse
            for name,fn in originals.items():
                setattr(m,name,fn)
        return records, tags


def unresolved_key(key):
    """Unattributed non-synthetic path fragments: abstain, never assume TP/FP."""
    if not isinstance(key,S):
        key = S(key)
    out=[]
    for i, part in enumerate(key.split('.')):
        if not part.strip():
            continue
        if origins(part):
            # A partially attributed segment can still conceal an untracked label.
            if any(c.isalnum() and mark is None for c,mark in zip(part,part.marks)):
                out.append(plain(part))
            continue
        if re.fullmatch(r'COL(?:_\d+)?',part,re.I) or (i>0 and part.isdigit()):
            continue
        out.append(plain(part))
    return out


def unit_applies(k,target):
    a,b=str(k).split('.'),str(target).split('.')
    return a[-1].casefold()=='unit' and (len(a)==1 or b[:len(a)-1]==a[:-1])


def associate(record, key, target, tags):
    """Prediction is independent of HiTab header coordinates or labels.

    Explicit: actual source coordinates in target key + applicable section/unit
    metadata. Contextual: also source TH fields to the left of the target in the
    same record, and their body-origin path labels. This is a decoder policy,
    not a claim the original parser emits all such associations explicitly.
    """
    explicit = origins(key)
    uncertain = unresolved_key(key)
    evidence = defaultdict(set)
    for c in explicit:
        evidence[c].add('target_key')
    for k,v in record.items():
        if k==key or not isinstance(v,str):
            continue
        last = k.split('.')[-1]
        leaf = str(last).casefold()
        # A parser-generated metadata marker has no source header coordinate.
        # A real column literally named 'Section' or 'unit' is not metadata.
        if not origins(last) and (leaf=='section' or unit_applies(k,key)):
            src = origins(v)
            if src and all(c[0] < target[0] for c in src):
                explicit |= src
                for c in src:
                    evidence[c].add('section_or_unit')
            elif not src and str(v).strip():
                uncertain.append('untraced_metadata:'+str(k))
    contextual = set(explicit)
    for k,v in record.items():
        if k==key or not isinstance(v,str):
            continue
        src = origins(v)
        if len(src)!=1:
            continue
        c = next(iter(src)); tag = tags.get(c)
        if tag is None or tag.name!='th' or c[1]>=target[1] or c[0]>target[0]:
            continue
        # A TH may be a numeric observation rather than a row identifier.
        # Use explicit row scope, or a left-leading body TH before the first TD.
        scope=str(tag.get('scope','')).lower()
        row=tag.find_parent('tr')
        cells=row.find_all(['td','th'],recursive=False) if row else []
        leading=[]
        for cell in cells:
            if cell.name!='th':
                break
            leading.append(cell)
        if scope not in ('row','rowgroup') and not (any(cell.name=='td' for cell in cells) and any(cell is tag for cell in leading)):
            continue
        contextual.add(c); evidence[c].add('row_identifier_field')
        # A named row field's own column-header name is not an association of
        # the target value. Only add preceding body TH origins (e.g. section).
        for parent in origins(k):
            ptag=tags.get(parent)
            if ptag is not None and ptag.name=='th' and parent[1] <= c[1] and parent[0]<c[0] and ptag.find_parent('thead') is None:
                contextual.add(parent); evidence[parent].add('row_identifier_key')
    explicit.discard(target); contextual.discard(target)
    return explicit, contextual, uncertain, {','.join(map(str,c)):sorted(v) for c,v in evidence.items() if c!=target}


def accum(counter, predicted, row_gt, col_gt):
    gt=row_gt|col_gt
    counter.update(tp=len(predicted & gt), fp=len(predicted-gt), fn=len(gt-predicted),
                   row_hit=len(predicted&row_gt), row_total=len(row_gt),
                   col_hit=len(predicted&col_gt), col_total=len(col_gt),
                   exact=int(predicted==gt), cells=1)


def ratio(a,b):
    return a/b if b else None


def stats(c):
    return {**dict(c),'precision':ratio(c['tp'],c['tp']+c['fp']),
            'recall':ratio(c['tp'],c['tp']+c['fn']),
            'f1':ratio(2*c['tp'],2*c['tp']+c['fp']+c['fn']),
            'row_reference_recall':ratio(c['row_hit'],c['row_total']),
            'column_reference_recall':ratio(c['col_hit'],c['col_total']),
            'exact_association_match':ratio(c['exact'],c['cells'])}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project',type=Path,default=Path('/home/yuko/tables/table_Preprocessor'))
    ap.add_argument('--results',type=Path,required=True,help='prior structural evaluation directory')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--parser',type=Path)
    ap.add_argument('--dataset',type=Path)
    a=ap.parse_args()
    parser=(a.parser or a.project/'html_table.py').resolve(); dataset=(a.dataset or a.project/'dataset/hitab.json').resolve()
    if sha(parser.read_bytes())!=PARSER_SHA or sha(dataset.read_bytes())!=DATASET_SHA:
        raise SystemExit('Frozen parser or dataset SHA-256 mismatch.')
    base=json.loads((a.results/'metrics.json').read_text())
    if base['parser_sha256']!=PARSER_SHA or base['dataset_sha256']!=DATASET_SHA:
        raise SystemExit('Previous structural evaluation version mismatch.')
    audit={x['table_id']:x for x in json.loads((a.results/'audit.json').read_text())}
    by_table=defaultdict(list)
    for line in (a.results/'cell_details.jsonl').open():
        d=json.loads(line)
        if d['status']=='mapped':
            by_table[d['table_id']].append(d)
    if sum(map(len,by_table.values()))!=base['counts']['mapped']:
        raise SystemExit('Previous mapped count mismatch')
    tables=json.loads(dataset.read_text()); tables=tables['tables'] if isinstance(tables,dict) else tables
    sys.path.insert(0,str(parser.parent))
    original=load_parser(parser); tracer=Tracer(load_parser(parser,True))
    totals=defaultdict(Counter); per_table=defaultdict(lambda:defaultdict(Counter)); diagnostics=Counter(); errors=[]
    a.out.mkdir(parents=True,exist_ok=False)
    with (a.out/'header_association_details.jsonl').open('w',encoding='utf-8') as details:
        for t in tables:
            tid=str(t['id']); rows=by_table.get(tid,[])
            if not rows:
                continue
            try:
                if audit[tid]['status']!='ok' or sha(t['html'].encode())!=audit[tid]['html_sha256']:
                    raise ValueError('prior audit or HTML hash mismatch')
                soup=BeautifulSoup(t['html'],'html.parser'); original._remove_comments(soup)
                html=str(soup.find('table'))
                baseline=original.process_html_table_be(html)
                traced,tags=tracer.run(html)
                if jsontext(baseline)!=jsontext(traced):
                    raise ValueError('instrumented parser output changed')
                pending=[]
                for x in rows:
                    ref=x['reference']; prev=x['prediction']; target=tuple(ref['cell']); idx=prev['record_index']
                    rec=traced[idx]; key=next((k for k in rec if k==prev['key']),None)
                    if key is None or rec[key]!=prev['value'] or origins(rec[key])!={target}:
                        pending.append((x,None,'target_provenance_mismatch')); continue
                    if [(str(k),str(v)) for k,v in rec.items() if isinstance(v,str)] != [(f['key'],f['value']) for f in prev['fields']]:
                        raise ValueError('prior stored record differs')
                    pred=associate(rec,key,target,tags)
                    pending.append((x,pred,None))
                for x,pred,error in pending:
                    ref=x['reference']; target=tuple(ref['cell']); diagnostics['previous_mapped_cells']+=1
                    if error:
                        diagnostics[error]+=1
                        details.write(jsontext({'table_id':tid,'cell':target,'status':error})+'\n'); continue
                    e,c,uncertain,evidence=pred
                    row_gt={tuple(h['coord']) for h in ref['row_headers']}-{target}
                    col_gt={tuple(h['coord']) for h in ref['column_headers']}-{target}
                    diagnostics['traced_cells']+=1
                    diagnostics['cells_with_unattributed_fragments']+=bool(uncertain)
                    for name,p in [('explicit',e),('contextual_decoder',c)]:
                        accum(totals[name+'_all_traced'],p,row_gt,col_gt)
                        accum(per_table[tid][name+'_all_traced'],p,row_gt,col_gt)
                        if not uncertain:
                            accum(totals[name+'_resolved'],p,row_gt,col_gt)
                            accum(per_table[tid][name+'_resolved'],p,row_gt,col_gt)
                    details.write(jsontext({'table_id':tid,'cell':target,'status':'traced','row_reference':sorted(row_gt),'column_reference':sorted(col_gt),'explicit_prediction':sorted(e),'contextual_prediction':sorted(c),'unattributed_fragments':uncertain,'evidence':evidence})+'\n')
                print(tid, 'traced',sum(pred is not None for _,pred,_ in pending),'/',len(rows),flush=True)
            except Exception as exc:
                diagnostics['table_trace_failed_cells']+=len(rows); errors.append({'table_id':tid,'error':str(exc)})
                print(tid,'ERROR',exc,flush=True)
    summary={}
    for name,c in totals.items():
        macro={}
        for metric in ('precision','recall','f1','row_reference_recall','column_reference_recall','exact_association_match'):
            vals=[stats(t[name])[metric] for t in per_table.values() if t[name]['cells']]
            vals=[v for v in vals if v is not None]
            macro[metric]=ratio(sum(vals),len(vals))
        summary[name]={'micro':stats(c),'table_macro':macro,'tables':sum(t[name]['cells']>0 for t in per_table.values())}
    report={'parser_sha256':PARSER_SHA,'dataset_sha256':DATASET_SHA,'prior_mapped_cells':base['counts']['mapped'],'prior_eligible_cells':base['counts']['eligible'],
            'trace_coverage_of_prior_mapped':ratio(diagnostics['traced_cells'],base['counts']['mapped']),
            'resolved_coverage_of_prior_mapped':ratio(diagnostics['traced_cells']-diagnostics['cells_with_unattributed_fragments'],base['counts']['mapped']),
            'diagnostics':dict(diagnostics),'metrics':summary,'errors':errors,
            'limitations':['HiTab reference, not independent human ground truth','Combined coordinate association set, not separately predicted row/column roles','All-traced scores ignore unattributed fragments; resolved scores exclude affected cells','Contextual decoder adds independently defined leading TH fields; separate from explicit parser associations','Reference omissions and extra legitimate metadata can appear as false positives relative to HiTab']}
    (a.out/'header_association_metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2)); print('OUTPUT:',a.out)
    if not diagnostics['traced_cells']:
        raise SystemExit('No cells traced; inspect errors')


if __name__=='__main__':
    main()
