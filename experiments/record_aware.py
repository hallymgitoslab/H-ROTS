"""Ordered record packing for the 21 local serializers (no QA labels).
The caller supplies the existing baseline functions; no serializer is replaced.
"""
from __future__ import annotations
import csv
import io
import json
import re
from collections import defaultdict
from bs4 import BeautifulSoup

VERSION = 'record-aware-v1'

def jd(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'))

def layout(records, prefix='', sep='\n', suffix='', kind='text', **extra):
    # Header-only tables still produce a searchable chunk.
    return dict(records=list(records) or [''],prefix=prefix,sep=sep,suffix=suffix,kind=kind,**extra)

def make_layout(method,g,text,pairs,helpers):
    """Use the original serialization's logical atoms, not gold labels.
    Repeat necessary framing (header, caption, wrappers) per chunk.
    """
    H,B=g.header,g.body
    unique,esc_md,latex,colname=helpers
    U=unique(H)
    cap='Caption: '+g.caption+'\n' if g.caption else ''
    if pairs is not None:
        # Our normal serializer emits one caption for the table; repeat once
        # per packed chunk rather than once per record.
        caption=pairs[0][1].get('caption','') if pairs[0][1].get('kind')=='ours' else ''
        return layout([b.removeprefix(caption) for b,u in pairs],prefix=caption,sep='\n\n',units=[u for b,u in pairs],boundary='native_record')
    if method in ('markdown','hierarchical_md'):
        # Use the actual Markdown serializer, including escaped pipes.
        lines=text.splitlines(); header=next(i for i,s in enumerate(lines) if s.startswith('|'))
        return layout(lines[header+2:],prefix='\n'.join(lines[:header+2])+'\n',boundary='row')
    if method=='csv':
        def row(r):
            f=io.StringIO();csv.writer(f,lineterminator='\n').writerow(r);return f.getvalue().removesuffix('\n')
        return layout(map(row,B),prefix=cap+row(H)+'\n',boundary='row')
    if method=='nl_sep':
        def row(r): return '|'.join(map(esc_md,r))
        return layout(map(row,B),prefix=cap+row(H)+'\n',boundary='row')
    if method=='json_matrix':
        return layout(map(jd,B),prefix=cap+'{"header":'+jd(H)+',"rows":[',sep=',',suffix=']}',boundary='row_array') if B else layout([text],boundary='header_only')
    if method=='json_records':
        return layout([jd(dict(zip(U,r))) for r in B],prefix=cap+'[',sep=',',suffix=']',boundary='row_object') if B else layout([text],boundary='header_only')
    if method=='xml':
        import html
        rows=['<row>'+''.join('<field name="'+html.escape(k,quote=True)+'">'+html.escape(v)+'</field>' for k,v in zip(U,r))+'</row>' for r in B]
        return layout(rows,prefix=cap+'<table>\n',suffix='\n</table>',boundary='row_element')
    if method=='latex':
        def row(r): return ' & '.join(map(latex,r))+' '+r'\\'
        return layout(map(row,B),prefix=cap+r'\begin{tabular}{'+'l'*len(H)+'}\n'+row(H)+'\n',suffix='\n'+r'\end{tabular}',boundary='row')
    if method=='markdown_grid':
        from tabulate import tabulate
        # Re-render each group with the same tabulate options; no column truncation.
        return layout(B,kind='grid',header=H,caption=cap,boundary='row') if B else layout([text],boundary='header_only')
    if method=='numpy_matrix':
        return layout(B,kind='numpy',header=H,caption=cap,boundary='row_array') if B else layout([text],boundary='header_only')
    if method=='row_kv':
        return layout([f'Row {i}: '+'; '.join(jd(k)+': '+jd(v) for k,v in zip(U,r)) for i,r in enumerate(B,1)],prefix=cap,boundary='row')
    if method=='column_major':
        return layout([jd(k)+': '+', '.join(f'R{i}={jd(r[c])}' for i,r in enumerate(B,1)) for c,k in enumerate(U)],prefix=cap,boundary='column')
    if method=='cell_coordinates':
        return layout(map(jd,g.cells),prefix=cap+'{"shape":'+jd([len(g.rows),g.width])+',"cells":[',sep=',',suffix=']}',boundary='cell_origin')
    if method=='inverted_index':
        idx=defaultdict(list)
        for r,row in enumerate(g.rows,1):
            for c,v in enumerate(row,1): idx[v].append(colname(c)+str(r))
        return layout([jd(k)+':'+jd(v) for k,v in idx.items()],prefix=cap+'{"shape":'+jd([len(g.rows),g.width])+',"value_to_cells":{',sep=',',suffix='}}',boundary='index_entry')
    if method in ('html_raw','html_clean'):
        table=BeautifulSoup(text,'html.parser').find('table')
        if table is None: raise ValueError('HTML serialization has no table')
        shell=BeautifulSoup(str(table),'html.parser').find('table');shell.clear()
        opening=str(shell).removesuffix('</table>')
        rows=[r for r in table.find_all('tr') if r.find_parent('table') is table]
        # Group contiguous rows covered by a body rowspan so a span is not cut
        # in ordinary packing. Header/body-spanning headers remain as rendered.
        heads=rows[:g.depth]; body=rows[g.depth:]
        def rowdata(r):
            sec=r.find_parent(['thead','tbody','tfoot'])
            if sec is not None and sec.find_parent('table') is table:
                sh=BeautifulSoup(str(sec),'html.parser').find(sec.name);sh.clear()
                return [str(sh).removesuffix('</'+sec.name+'>'),'</'+sec.name+'>',str(r)]
            return ['','',str(r)]
        groups=[];start=g.depth
        while start<len(rows):
            end=start+1
            while True:
                extend=max([end]+[min(len(rows),c['r']-1+c['rowspan']) for c in g.cells if start<=c['r']-1<end])
                if extend==end: break
                end=extend
            groups.append([rowdata(r) for r in rows[start:end]]);start=end
        nonrows=''.join(str(x) for x in table.find_all(['caption','colgroup'],recursive=False))
        return layout(groups,kind='html',opening=opening,nonrows=nonrows,headers=[rowdata(r) for r in heads],boundary='rowspan_connected_rows') if body else layout([text],boundary='header_only')
    if method=='table2rules':
        # The package outputs newline-delimited rules or flat KV lines.
        # No reconstruction into our own row-KV format.
        return layout(text.splitlines(),boundary='package_output_line')
    raise ValueError('record-aware unsupported method: '+method)

def split_baseline(method,g,lay,i,fit,helpers):
    """Split oversized records at fields where the serialization supports it.
    Repeat the corresponding local header; leave original indices unchanged.
    Returning None requests the explicitly logged text-fragment fallback.
    """
    unique,esc_md,latex,colname=helpers
    H,B=g.header,g.body; U=unique(H)
    cap='Caption: '+g.caption+'\n' if g.caption else ''
    if not B and method!='inverted_index': return None
    def pack(items,render):
        pending=[];parts=[]
        for item in items:
            candidate=pending+[item]
            if fit(render(candidate)): pending=candidate;continue
            if pending: parts.append(render(pending))
            pending=[item]
            if not fit(render(pending)): return None
        if pending: parts.append(render(pending))
        return parts or None
    if method=='column_major':
        return pack(list(enumerate(B,1)),lambda xs:cap+jd(U[i])+': '+', '.join(f'R{j}={jd(r[i])}' for j,r in xs))
    if method=='inverted_index':
        k,values=next(iter(json.loads('{'+lay['records'][i]+'}').items()))
        return pack(values,lambda xs:lay['prefix']+jd(k)+':'+jd(xs)+lay['suffix'])
    if method not in ('markdown','hierarchical_md','csv','json_matrix','json_records','xml','latex','markdown_grid','nl_sep','row_kv','numpy_matrix'): return None
    if method=='hierarchical_md': H,B=g.paths,g.hbody
    if i>=len(B): return None
    row=B[i]
    def csvrow(r):
        f=io.StringIO();csv.writer(f,lineterminator='\n').writerow(r);return f.getvalue().removesuffix('\n')
    def render(cols):
        h=[H[c] for c in cols];r=[row[c] for c in cols];u=[U[c] for c in cols]
        if method in ('markdown','hierarchical_md'):
            def mr(xs): return '| '+' | '.join(map(esc_md,xs))+' |'
            return ('**'+g.caption+'**\n\n' if method=='markdown' and g.caption else '')+ '\n'.join([mr(h),mr(['---']*len(h)),mr(r)])
        if method=='csv': return cap+csvrow(h)+'\n'+csvrow(r)
        if method=='nl_sep': return cap+'\n'.join('|'.join(map(esc_md,x)) for x in (h,r))
        if method=='json_matrix': return cap+jd({'header':h,'rows':[r]})
        if method=='json_records': return cap+jd([dict(zip(u,r))])
        if method=='xml':
            import html
            return cap+'<table>\n<row>'+''.join('<field name="'+html.escape(k,quote=True)+'">'+html.escape(v)+'</field>' for k,v in zip(u,r))+'</row></table>'
        if method=='latex':
            def lr(xs): return ' & '.join(map(latex,xs))+' '+chr(92)*2
            return cap+chr(92)+'begin{tabular}{'+'l'*len(h)+'}\n'+lr(h)+'\n'+lr(r)+'\n'+chr(92)+'end{tabular}'
        if method=='markdown_grid': return render_group(layout([r],kind='grid',header=h,caption=cap),[r])
        if method=='numpy_matrix': return render_group(layout([r],kind='numpy',header=h,caption=cap),[r])
        if method=='row_kv': return cap+f'Row {i+1}: '+'; '.join(jd(k)+': '+jd(v) for k,v in zip(u,r))
    # For row fragments, repeat the first column as a descriptor when feasible,
    # exactly like the existing native Full-Path/Compact overflow policy.
    cols=list(range(len(row)))
    if len(cols)>1 and all(fit(render([0,c])) for c in cols[1:]):
        return pack(cols[1:],lambda xs:render([0,*xs]))
    return pack(cols,render)


def render_group(lay,records):
    kind=lay['kind']
    if kind=='grid':
        from tabulate import tabulate
        return lay['caption']+tabulate(records,headers=lay['header'],tablefmt='grid',disable_numparse=True)
    if kind=='numpy':
        import numpy as np
        import sys
        return lay['caption']+np.array2string(np.asarray([lay['header'],*records],dtype=str),threshold=sys.maxsize,max_line_width=100000,separator=', ')
    if kind=='html':
        rows=lay['headers']+[r for group in records for r in group]
        parts=[lay['opening'],lay['nonrows']]; active=('','')
        for op,cl,row in rows:
            if (op,cl)!=active:
                parts.extend([active[1],op]);active=(op,cl)
            parts.append(row)
        parts.extend([active[1],'</table>'])
        return ''.join(parts)
    return lay['prefix']+lay['sep'].join(records)+lay['suffix']

def fragment_text(body,prefix,fits,enc):
    """Last resort: lossless ordered Unicode slices, no dropped content.
    Fragments are explicitly marked by chunk metadata, not disguised as records.
    """
    toks=enc.encode(body,disallowed_special=());decoded,offsets=enc.decode_with_offsets(toks)
    if decoded!=body: raise ValueError('Tokenizer failed lossless roundtrip')
    cuts=sorted(set([0,len(body),*offsets])); start=0;parts=[]
    # Binary search a fitting end; always check actual rendered tokens.
    while start<len(cuts)-1:
        lo=start+1;hi=len(cuts)-1;best=None
        while lo<=hi:
            mid=(lo+hi)//2;candidate=body[cuts[start]:cuts[mid]]
            if fits(prefix+candidate): best=mid;lo=mid+1
            else: hi=mid-1
        if best is None: raise ValueError('Title plus one Unicode segment exceeds chunk cap')
        parts.append(body[cuts[start]:cuts[best]]);start=best
    if ''.join(parts)!=body: raise AssertionError('Overflow fragments lost data')
    return parts

def pack_document(engine,tid,doc,split_native,helpers):
    lay=doc['record_layout']; records=lay['records']; units=lay.get('units');a=engine.a
    prefix='Title: '+doc['title']+'\n'; result=[];pending=[]
    fits=lambda s: engine.count(s)<=a.chunk_tokens and engine.fits_native(s)
    body=lambda ids: render_group(lay,[records[i] for i in ids])
    def emit(text,ids,overlap=0,overflow=None,original=None,part=None,parts=None):
        rendered=prefix+text
        if not fits(rendered): raise AssertionError('record-aware cap exceeded')
        result.append({'id':str(tid)+'#'+str(len(result)),'table_id':tid,'text':rendered,'record_ids':[str(tid)+'#r'+str(i) for i in ids],'record_boundary':lay['boundary'],'chunk_tokens':engine.count(rendered),'overlap_records':overlap,'overflow':overflow is not None,'overflow_mode':overflow,'original_record_tokens':original,'part':part,'parts':parts})
    overlap=0
    for i in range(len(records)):
        one=body([i])
        if not fits(prefix+one):
            if pending: emit(body(pending),pending,overlap);pending=[];overlap=0
            chunks=None
            if units:
                try: chunks=split_native(units[i],lambda s:fits(prefix+s))
                except ValueError: pass
            if not chunks and 'overflow_grid' in doc:
                from types import SimpleNamespace
                chunks=split_baseline(doc['record_method'],SimpleNamespace(**doc['overflow_grid']),lay,i,lambda s:fits(prefix+s),helpers)
            mode='structural_fields'
            if not chunks:
                mode='token_fragment';chunks=fragment_text(one,prefix,fits,engine.enc)
            for j,part in enumerate(chunks): emit(part,[i],overflow=mode,original=engine.count(prefix+one),part=j+1,parts=len(chunks))
            continue
        if pending and not fits(prefix+body(pending+[i])):
            emit(body(pending),pending,overlap)
            # Whole-record suffix overlap. Measure raw record payload (without
            # shared framing) and re-check the fully rendered next chunk.
            tail=[]
            for j in reversed(pending):
                test=[j,*tail]
                payload='\n'.join(r if isinstance(r,str) else jd(r) for r in [records[k] for k in test])
                if engine.count(payload)>a.chunk_overlap or not fits(prefix+body(test+[i])): break
                tail=test
            pending=tail;overlap=len(tail)
        pending.append(i)
    if pending: emit(body(pending),pending,overlap)
    if not result: raise ValueError('No record-aware chunks')
    covered={rid for c in result for rid in c['record_ids']}
    if covered!={str(tid)+'#r'+str(i) for i in range(len(records))}: raise AssertionError('Missing record IDs')
    return result
