#!/usr/bin/env python3
"""Controlled multi-serialization evaluation on existing WTQ/HiTab JSON.
Place in repository experiments/; no changes to html_table.py or existing scripts.
See BASELINES.md for attribution and limitations.
"""
from __future__ import annotations
import argparse, csv, hashlib, html as h, importlib.util, io, json, os, re, sys, time, unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from bs4 import BeautifulSoup, Comment

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
class _LazyProposed:
    """Legacy rendering only. Frozen-output evaluation never loads this parser."""
    def __getattr__(self, name):
        return importlib.import_module("html_table").__getattribute__(name)

ours = _LazyProposed()
import record_aware as ra
from ai_judge import Judge, DEFAULT_MODEL, DEFAULT_CACHE, settings as judge_settings, write_judged

# All independently implemented baselines. Names deliberately distinguish
# complete serializers from paper-inspired components.
METHODS = {
 'markdown': 'legacy first-row Markdown (span-expanded)',
 'html_raw': 'original/reconstructed outer table HTML',
 'html_clean': 'HTML retaining cell tags, span and header attributes',
 'json_matrix': 'header/rows JSON, flat grid',
 'json_records': 'row-object JSON with unique column keys',
 'xml': 'row/field XML',
 'latex': 'flat LaTeX tabular',
 'markdown_grid': 'ASCII grid with header',
 'nl_sep': 'NL+Sep pipe-separated rows',
 'row_kv': 'row-major explicit header/value pairs',
 'column_major': 'column-major values with row indices',
 'hierarchical_md': 'span-aware composite headers + Markdown body',
 'cell_coordinates': 'cell origins, tags, row/column spans and text',
 'inverted_index': 'SpreadsheetLLM-inspired inverse value index only',
 'table2rules': 'PebbleRoad official package, rules output (fallback modes recorded)',
 'song_header_nodes': 'Song (2025) inspired header-node record serialization; independent adaptation',
 'song_transposed_nodes': 'Song (2025) inspired transposed index-to-header records; independent adaptation',
 'numpy_matrix': 'NumPy rectangular matrix text (generic baseline, not exact Bae et al. reproduction)',
 'fullpath': 'proposed original Full-Path serializer (local code)',
 'compact': 'proposed Compact serializer (local code)',
}
OFFICIAL = {f'tp_{x}': f'TableProvider upstream StructuredDataLinearize.{x} (HTML-to-flat-table adapter)' for x in ('markdown','markdown_grid','html','json','xml','latex','nl_sep')}
SYSTEM = 'Answer the question using only the supplied table context. Perform calculations when necessary. Return only the shortest answer, without explanation. If the answer cannot be determined, return UNKNOWN.'
NUM = re.compile(r'^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$')
GROUPED = re.compile(r'^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$')

def jd(x): return json.dumps(x, ensure_ascii=False, separators=(',', ':'))
def norm(s): return re.sub(r'\s+', ' ', unicodedata.normalize('NFC',str(s)).strip()).casefold()
def numeric(s):
    s=norm(s).replace('−','-')
    if GROUPED.fullmatch(s): s=s.replace(',','')
    if not NUM.fullmatch(s): return None
    try:
        d=Decimal(s)
        return d if d.is_finite() else None
    except InvalidOperation: return None

def correct(pred, gold, relaxed=False):
    if norm(pred)==norm(gold): return True
    if not relaxed: return False
    a,b=numeric(pred),numeric(gold)
    if a is None or b is None: return False
    # rounding tolerance only, no unit conversion, no percentage conversion
    return abs(a-b)<=max(Decimal('0.000001'),abs(b)*Decimal('0.000001'))

def sha(x): return hashlib.sha256(x.encode('utf-8')).hexdigest()
def write_json(path,x): path.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def write_csv(path, rows):
    if not rows: return
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

def esc_md(x): return x.replace('|',r'\|').replace('\n',' ')
def pipe_md(header, rows):
    def row(xs): return '| '+' | '.join(esc_md(x) for x in xs)+' |'
    return '\n'.join([row(header),row(['---']*len(header)),*[row(r) for r in rows]])

def clean_html(table):
    # Keep structural semantics; drop link/image URL and layout noise.
    soup=BeautifulSoup(str(table),'html.parser')
    allowed={'table','thead','tbody','tfoot','tr','td','th','caption','colgroup','col','br','ul','ol','li'}
    for x in soup.find_all(string=lambda t:isinstance(t,Comment)): x.extract()
    for x in soup.find_all(['script','style']): x.decompose()
    for x in list(soup.find_all(True)):
        if x.name=='img': x.replace_with(x.get('alt',''))
        elif x.name not in allowed: x.unwrap()
        else: x.attrs={k:v for k,v in x.attrs.items() if k in {'rowspan','colspan','scope','headers','id','span'}}
    return str(soup).strip()

class Grid:
    def __init__(self, raw):
        self.table=BeautifulSoup(raw,'html.parser').find('table')
        if self.table is None: raise ValueError('No HTML table')
        cap=self.table.find('caption',recursive=False)
        self.caption=' '.join(cap.stripped_strings) if cap else ''
        trs=[r for r in self.table.find_all('tr') if r.find_parent('table') is self.table]
        self.cells=[]; slots={}
        for ri,tr in enumerate(trs):
            col=0
            section=tr.find_parent(['thead','tbody','tfoot'])
            group=section.name if section and section.find_parent('table') is self.table else ''
            for cell in tr.find_all(['th','td'],recursive=False):
                while (ri,col) in slots: col+=1
                rs,cs=ours.process_cell_spans(cell)
                rs=min(rs,len(trs)-ri)
                if cs>1000: raise ValueError('Unreasonable colspan')
                v=re.sub(r'\s+',' ',' '.join(cell.stripped_strings)).strip()
                rec={'r':ri+1,'c':col+1,'rowspan':rs,'colspan':cs,'tag':cell.name,'group':group,'text':v}
                if cell.get('scope'): rec['scope']=cell['scope']
                self.cells.append(rec)
                for rr in range(ri,ri+rs):
                    for cc in range(col,col+cs): slots[rr,cc]=v
                col+=cs
        self.width=max((c+1 for r,c in slots),default=0)
        self.rows=[[slots.get((r,c),'') for c in range(self.width)] for r in range(len(trs))]
        if not self.rows or not self.width: raise ValueError('Empty table')
        self.header=self.rows[0]; self.body=self.rows[1:]
        # Header boundary comes only from HTML, never HiTab answers or silver paths.
        self.depth=0
        for tr in trs:
            p=tr.find_parent('thead')
            if p is not None and p.find_parent('table') is self.table: self.depth+=1
            else: break
        if not self.depth:
            self.depth=1
            # Infer contiguous all-TH hierarchy only when preceding spans
            # explicitly imply a further header row. No numeric heuristics.
            for ri in range(1,len(trs)):
                cells=trs[ri].find_all(['th','td'],recursive=False)
                spans=any(c['r']<=ri and c['r']+c['rowspan']>ri+1 for c in self.cells if c['tag']=='th')
                if cells and all(c.name=='th' for c in cells) and spans: self.depth+=1
                else: break
        self.depth=min(self.depth,len(self.rows))
        self.paths=[]
        for c in range(self.width):
            parts=[]
            for r in range(self.depth):
                val=self.rows[r][c]
                if val and (not parts or val!=parts[-1]): parts.append(val)
            self.paths.append(' / '.join(parts) or f'COL_{c+1}')
        self.hbody=self.rows[self.depth:]

    def meta(self):
        return {'rows':len(self.rows),'columns':self.width,'header_depth':self.depth,
                'merged_cells':sum(c['rowspan']>1 or c['colspan']>1 for c in self.cells),
                'nested_tables':len(self.table.find_all('table'))}

def unique(xs):
    used=set();out=[]
    for i,x in enumerate(xs,1):
        base=x or f'COL_{i}'; x=base;n=2
        while x in used: x=f'{base} [{n}]'; n+=1
        out.append(x);used.add(x)
    return out

def latex(s):
    mapping={'\\':r'\textbackslash{}','&':r'\&','%':r'\%','$':r'\$','#':r'\#','_':r'\_','{':r'\{','}':r'\}','~':r'\textasciitilde{}','^':r'\textasciicircum{}'}
    return ''.join(mapping.get(c,c) for c in s)

def colname(n):
    s=''
    while n: n,k=divmod(n-1,26);s=chr(65+k)+s
    return s

def load_tp(root):
    path=root/'table_meets_llm/utils/structured_data_linearize.py'
    if not path.exists(): raise FileNotFoundError(path)
    spec=importlib.util.spec_from_file_location('tableprovider_upstream',path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod.StructuredDataLinearize, sha(path.read_text(encoding='utf-8'))

def node_path(parts, root):
    # Explicit hierarchy levels, adapted from Song (2025), Fig. 4 and 6.
    # The JSON-quoted labels disambiguate punctuation within source text.
    levels = ['Child', 'Grandchild']
    return ', '.join(['Root: '+jd(root)] + [
        (levels[i] if i < len(levels) else f'Level {i+1}')+': '+jd(x)
        for i,x in enumerate(parts)])


def song_records(g, transpose=False, *, as_blocks=False, as_units=False):
    """Independent serialization-only adaptation of Song 2025, Fig. 4/6.

    No QA labels or HiTab reference trees are used. Source HTML geometry
    supplies column paths and leading row descriptors; no domain knowledge
    is inferred. Explicit row/column numbers distinguish duplicate labels.
    The original paper's human axis selection and DPR/DTC are NOT reproduced.
    """
    root=g.caption or 'Table'
    col_paths=[]
    for c in range(g.width):
        parts=[]
        for r in range(g.depth):
            v=g.rows[r][c]
            if v and (not parts or parts[-1]!=v): parts.append(v)
        col_paths.append(parts or [f'Column {c+1}'])
    owners={}
    for cell in g.cells:
        for r in range(cell['r']-1,cell['r']-1+cell['rowspan']):
            for c in range(cell['c']-1,cell['c']-1+cell['colspan']):
                owners[r,c]=cell
    row_paths=[]
    section=None
    for i,row in enumerate(g.hbody,g.depth):
        # Explicit section titles: one full-width nonempty cell, or a
        # leading TH followed by empty cells. Keep the section row itself.
        origin=owners.get((i,0),{})
        if row[0] and ((origin.get('colspan',0)==g.width) or
                       (origin.get('tag')=='th' and not any(row[1:]))):
            section=row[0]
        labels=[];seen=set()
        for c,v in enumerate(row):
            owner=owners.get((i,c),{})
            if owner.get('tag')!='th' or owner.get('scope') in ('col','colgroup'): break
            ident=(owner.get('r'),owner.get('c'))
            if v and ident not in seen: labels.append(v);seen.add(ident)
        if not labels and row and row[0]: labels=[row[0]]
        if section and (not labels or labels[0]!=section): labels.insert(0,section)
        row_paths.append(labels or [f'Row {i+1}'])
    # Include every expanded cell in either orientation, including descriptors
    # and empty cells. Do not use gold labels to choose orientation or nodes.
    blocks=[]; units=[]
    if transpose:
        for c,parts in enumerate(col_paths):
            lines=[f'Column {c+1}: '+node_path(parts,root)]
            for j,row in enumerate(g.hbody):
                lines.append(f'Row {g.depth+j+1}; '+node_path(row_paths[j],root)+': '+jd(row[c]))
            blocks.append('\n'.join(lines))
            units.append({'kind':'song','header':lines[0],'fields':lines[1:]})
    else:
        for j,row in enumerate(g.hbody):
            lines=[f'Row {g.depth+j+1}: '+node_path(row_paths[j],root)]
            for c,v in enumerate(row):
                lines.append(f'Column {c+1}; '+node_path(col_paths[c],root)+': '+jd(v))
            blocks.append('\n'.join(lines))
            units.append({'kind':'song','header':lines[0],'fields':lines[1:]})
    # Header-only tables must not disappear or become empty.
    if not blocks or not g.hbody:
        fallback=jd({'header_rows':g.rows[:g.depth],'rows':g.hbody})
        if as_units: return [(fallback, {'kind':'header_only','rows':g.rows[:g.depth]})]
        return [fallback] if as_blocks else fallback
    if as_units: return list(zip(blocks,units))
    return blocks if as_blocks else '\n\n'.join(blocks)


def load_table2rules():
    try:
        from table2rules import process_tables_with_stats
        return process_tables_with_stats,version('table2rules')
    except (ImportError,PackageNotFoundError) as exc:
        raise RuntimeError('Install the official package: python -m pip install table2rules==0.6.4') from exc


def render(method,g,raw,tp=None,meta=None,t2r=None):
    H,B=g.header,g.body
    U=unique(H)
    if method=='fullpath': return ours.html_table_to_multiline_text(raw)
    if method=='compact': return ours.html_table_to_compact_text(raw)
    if method=='markdown':
        try:
            from experiments.compare_markdown_tokens import html_to_markdown
            return html_to_markdown(raw)
        except ImportError:
            return (f'**{g.caption}**\n\n' if g.caption else '')+pipe_md(H,B)
    if method=='html_raw': return str(g.table)
    if method=='html_clean': return clean_html(g.table)
    if method=='table2rules':
        fn=t2r or load_table2rules()[0]
        text,report=fn(raw)
        if meta is not None:
            meta['table2rules_reports']=[{'table_index':t.table_index,'render_mode':t.render_mode,
                'reasons':[str(x) for x in (t.reasons or [])]} for t in report.tables]
            meta['table2rules_modes']='|'.join(t.render_mode for t in report.tables)
        return text
    if method=='song_header_nodes': return song_records(g)
    if method=='song_transposed_nodes': return song_records(g,transpose=True)
    if method=='numpy_matrix':
        import numpy as np
        return ('Caption: '+g.caption+'\n' if g.caption else '')+np.array2string(np.asarray(g.rows,dtype=str), threshold=sys.maxsize, max_line_width=100000, separator=', ')
    if method.startswith('tp_'):
        if tp is None: raise ValueError('Provide --tableprovider-root')
        # The upstream API accepts rectangular flat tables, not original HTML.
        # Keep the first row as header, exactly as the flat baselines.
        obj={'title':'','context':'','table':{'header':H[:],'rows':[r[:] for r in B],'caption':g.caption}}
        if not B: raise ValueError('Upstream requires at least one data row')
        return tp().retrieve_linear_function(method[3:],False,False,False,obj)
    if method=='json_matrix': s=jd({'header':H,'rows':B})
    elif method=='json_records': s=jd([dict(zip(U,r)) for r in B])
    elif method=='xml':
        s='<table>\n'+'\n'.join('<row>'+''.join('<field name="'+h.escape(k,quote=True)+'">'+h.escape(v)+'</field>' for k,v in zip(U,r))+'</row>' for r in B)+'</table>'
    elif method=='latex':
        s=r'\begin{tabular}{'+'l'*len(H)+'}\n'+'\n'.join(' & '.join(map(latex,r))+' '+r'\\' for r in [H,*B])+'\n'+r'\end{tabular}'
    elif method=='markdown_grid':
        from tabulate import tabulate
        s=tabulate(B,headers=H,tablefmt='grid',disable_numparse=True)
    elif method=='nl_sep': s='\n'.join('|'.join(map(esc_md,r)) for r in [H,*B])
    elif method=='row_kv': s='\n'.join(f'Row {i}: '+ '; '.join(jd(k)+': '+jd(v) for k,v in zip(U,r)) for i,r in enumerate(B,1))
    elif method=='column_major': s='\n'.join(jd(k)+': '+', '.join(f'R{i}={jd(r[c])}' for i,r in enumerate(B,1)) for c,k in enumerate(U))
    elif method=='hierarchical_md': s=pipe_md(g.paths,g.hbody)
    elif method=='cell_coordinates': s=jd({'shape':[len(g.rows),g.width],'cells':g.cells})
    elif method=='inverted_index':
        # Expanded coordinate grid, not SheetEncoder or full SpreadsheetLLM.
        idx=defaultdict(list)
        for r,row in enumerate(g.rows,1):
            for c,v in enumerate(row,1): idx[v].append(colname(c)+str(r))
        s=jd({'shape':[len(g.rows),g.width],'value_to_cells':dict(idx)})
    else: raise ValueError(method)
    # Preserve caption in independent serializers without relying on QA labels.
    return ('Caption: '+g.caption+'\n' if g.caption else '')+s

def words(s): return set(re.findall(r'\w+',norm(s)))
def retrieve(question, docs, target, mode, k):
    if mode=='oracle': return [target]  # only k=1 supported
    w=words(question)
    return sorted(docs,key=lambda key:(-len(w & docs[key]['terms']),key))[:k]

# Shared retrieval engine, also used by evaluate_grounding.py.
RETRIEVAL_MODES = ('oracle','lexical','bm25','bge-m3','text-embedding-3-small','text-embedding-3-large')
DENSE_MODES = RETRIEVAL_MODES[3:]

NATIVE_RECORD_METHODS = frozenset({'fullpath', 'compact', 'song_header_nodes', 'song_transposed_nodes'})
NATIVE_POLICIES = ('native', 'native-overflow', 'record-aware')


def render_ours_record(method, record):
    if method=='compact':
        return ours.rows_to_compact_text([record])
    return ours.json_to_multiline_text(jd([record]))


def make_retrieval_doc(method, g, raw, text, title, args):
    """Keep serialized text unchanged and expose structured retrieval units."""
    doc={'text':text,'terms':words(title+' '+text),'title':title}
    policy=getattr(args,'chunking','fixed')
    if (policy not in NATIVE_POLICIES or args.retrieval in ('oracle','lexical')
            or (method not in NATIVE_RECORD_METHODS and policy!='record-aware')):
        return doc
    if policy=='record-aware' and method not in NATIVE_RECORD_METHODS:
        doc['record_layout']=ra.make_layout(method,g,text,None,(unique,esc_md,latex,colname))
        doc['record_method']=method
        doc['overflow_grid']={k:getattr(g,k) for k in ('header','body','caption','paths','hbody')}
        return doc
    if method.startswith('song_'):
        pairs=song_records(g, transpose=method=='song_transposed_nodes', as_units=True)
    else:
        records=ours.process_html_table_be(raw)
        pairs=[]
        caption='## '+g.caption+'\n\n' if g.caption else ''
        for record in records:
            block=render_ours_record(method,record)
            if block.strip():
                pairs.append((caption+block,{'kind':'ours','method':method,'caption':caption,'record':record}))
    if not pairs:
        pairs=[(text,{'kind':'opaque'})]
    if policy=='record-aware':
        doc['record_layout']=ra.make_layout(method,g,text,pairs,(unique,esc_md,latex,colname))
        return doc
    doc['record_blocks']=[block for block,_ in pairs]
    if policy=='native-overflow':
        doc['record_units']=[unit for _,unit in pairs]
    return doc


def pack_fields(fields, render, fits):
    """Greedily pack whole ordered fields. Never truncate an atomic field."""
    result=[]; pending=[]
    for field in fields:
        candidate=pending+[field]
        if fits(render(candidate)):
            pending=candidate
            continue
        if pending:
            result.append(render(pending))
        pending=[field]
        if not fits(render(pending)):
            raise ValueError('One structural field plus required header exceeds the input limit')
    if pending: result.append(render(pending))
    if not result: raise ValueError('No structural fields available for overflow splitting')
    return result


def split_native_unit(unit, fits):
    kind=unit['kind']
    if kind=='song':
        # Each field is one complete source cell with its orthogonal axis path.
        # Repeat the original record header (row or column) in every part.
        return pack_fields(unit['fields'],lambda xs: '\n'.join([unit['header'],*xs]),fits)
    if kind=='ours':
        record=unit['record']
        if not isinstance(record,dict): raise ValueError('Expected structured dictionary record')
        # Retain complete top-level keys/values (including nested containers).
        # Repeat the leading field as context when possible; it is not assumed
        # to be a unique row identifier. Re-render via the original serializer.
        fields=list(record.items())
        render=lambda xs: unit['caption']+render_ours_record(unit['method'],dict(xs))
        if len(fields)<2: raise ValueError('Cannot divide a single atomic Key-Value field')
        first=fields[0]
        anchored=lambda xs: render([first,*xs])
        if all(fits(anchored([f])) for f in fields[1:]):
            return pack_fields(fields[1:],anchored,fits)
        # An oversized anchor must not force loss of other complete fields.
        return pack_fields(fields,render,fits)
    if kind=='header_only':
        # Preserve the explicit header-only fallback schema and whole rows.
        return pack_fields(unit['rows'],lambda xs: jd({'header_rows':xs,'rows':[]}),fits)
    raise ValueError('Opaque fallback has no safe structural split boundary')


def add_retrieval_args(p, *, extra_chunking=()):
    p.add_argument('--retrieval',choices=RETRIEVAL_MODES,default='oracle')
    p.add_argument('--top-k',type=int,default=1)
    p.add_argument('--chunk-tokens',type=int,default=512,help='cl100k_base tokens; record-aware includes title and framing in this hard cap, legacy fixed counts body only')
    p.add_argument('--chunk-overlap',type=int,default=64)
    p.add_argument('--chunking',choices=('fixed','native','native-overflow','record-aware',*extra_chunking),default='fixed',help='record-aware: ordered logical records packed under a common token cap for registered local methods; other policies retain legacy behavior')
    p.add_argument('--context-budget',type=int,default=4096,help='Maximum context tokens (selected chunks, titles and separators included); new retrieval modes only')
    p.add_argument('--embedding-cache',type=Path,default=Path('.retrieval_cache/embeddings.sqlite3'))
    p.add_argument('--embedding-batch-size',type=int,default=16)
    p.add_argument('--bge-device',default=None,help='cuda, cpu, or automatic')
    p.add_argument('--bge-revision',default='main',help='Pin a Hugging Face commit for publication')

def retrieval_config(a):
    if a.top_k<1 or (a.retrieval=='oracle' and a.top_k!=1): raise ValueError('Positive top-k; oracle requires top-k=1')
    if not 0<=a.chunk_overlap<a.chunk_tokens<=2048 or a.context_budget<1 or not 1<=a.embedding_batch_size<=64: raise ValueError('Invalid chunk/budget/batch settings')
    if getattr(a,'chunking','fixed')=='record-aware' and a.retrieval in ('oracle','lexical'): raise ValueError('record-aware requires a chunk-based retrieval mode')
    return {'retrieval':a.retrieval,'top_k':a.top_k,'unit':'table' if a.retrieval in ('oracle','lexical') else 'chunk','chunk_tokens':a.chunk_tokens,'chunk_overlap':a.chunk_overlap,'context_budget':a.context_budget,'chunk_tokenizer':'cl100k_base','bm25_k1':1.2,'bm25_b':0.75,'dense_similarity':'cosine','bge_revision':a.bge_revision,'bge_device':a.bge_device,'embedding_batch_size':a.embedding_batch_size,'embedding_cache_version':1,'chunking':getattr(a,'chunking','fixed'),'native_record_methods':sorted(NATIVE_RECORD_METHODS) if getattr(a,'chunking','fixed') in NATIVE_POLICIES else [],'overflow_policy':'whole-fields-v1' if getattr(a,'chunking','fixed')=='native-overflow' else ('structural-fields-then-lossless-token-fragments' if getattr(a,'chunking','fixed')=='record-aware' else None), 'record_aware_version':ra.VERSION if getattr(a,'chunking','fixed')=='record-aware' else None, 'chunk_cap_includes_title_and_headers':getattr(a,'chunking','fixed')=='record-aware'}

class Embeddings:
    def __init__(self,a):
        import sqlite3
        import numpy as np
        self.np=np;self.a=a;self.model=None;self.client=None;self.api_tokens=0;self.cache_hits=0;self.memory={}
        self.dim={'bge-m3':1024,'text-embedding-3-small':1536,'text-embedding-3-large':3072}[a.retrieval]
        a.embedding_cache.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(a.embedding_cache,timeout=60)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vec BLOB NOT NULL)')
        self.prefix=jd(['v1',a.retrieval,a.bge_revision if a.retrieval=='bge-m3' else '',self.dim])
        if a.retrieval=='bge-m3':
            from sentence_transformers import SentenceTransformer
            self.model=SentenceTransformer('BAAI/bge-m3',revision=a.bge_revision,device=a.bge_device)
            self.model.max_seq_length=8192
            # Resolve actual revision where transformers exposes it; do not mix changed weights.
            config=self.model[0].auto_model.config
            resolved=getattr(config,'_commit_hash',None)
            self.prefix=jd([self.prefix,resolved or a.bge_revision,version('sentence-transformers')])
        else:
            from openai import OpenAI
            self.client=OpenAI(timeout=180,max_retries=5)
            import tiktoken
            self.api_encoder=tiktoken.get_encoding('cl100k_base')
    def encode(self,texts):
        np=self.np; keys=[sha(self.prefix+'\n'+s) for s in texts]; found={};missing={}
        # SQLite persists across methods, datasets, and interrupted runs.
        for k,s in zip(keys,texts):
            if k in found or k in missing: continue
            if k in self.memory: found[k]=self.memory[k];self.cache_hits+=1;continue
            row=self.db.execute('SELECT vec FROM vectors WHERE key=?',(k,)).fetchone()
            if row is not None:
                v=np.frombuffer(row[0],dtype='<f4')
                if v.size==self.dim and np.isfinite(v).all(): found[k]=v;self.cache_hits+=1;continue
            missing[k]=s
        items=list(missing.items())
        for start in range(0,len(items),self.a.embedding_batch_size):
            batch=items[start:start+self.a.embedding_batch_size]; ss=[s or ' ' for _,s in batch]
            if self.model is not None:
                lens=[len(x) for x in self.model.tokenizer(ss,add_special_tokens=True,truncation=False,verbose=False)['input_ids']]
                if max(lens)>8192: raise ValueError('BGE-M3 input exceeds 8192 tokens; reduce chunk size')
                arr=self.model.encode(ss,batch_size=self.a.embedding_batch_size,normalize_embeddings=True,convert_to_numpy=True,show_progress_bar=False)
            else:
                if any(len(self.api_encoder.encode(s,disallowed_special=()))>8191 for s in ss): raise ValueError('Embedding input too long; reduce chunk size')
                resp=self.client.embeddings.create(model=self.a.retrieval,input=ss,encoding_format='float')
                arr=[x.embedding for x in sorted(resp.data,key=lambda x:x.index)]
                self.api_tokens+=resp.usage.total_tokens
            arr=np.asarray(arr,dtype='<f4')
            if arr.shape!=(len(batch),self.dim) or not np.isfinite(arr).all(): raise ValueError('Invalid embedding shape or values')
            lengths=np.linalg.norm(arr,axis=1,keepdims=True)
            if (lengths==0).any(): raise ValueError('Zero embedding')
            arr=arr/lengths
            for (k,_),v in zip(batch,arr): found[k]=v;self.db.execute('INSERT OR REPLACE INTO vectors VALUES (?,?)',(k,v.astype('<f4').tobytes()))
            self.db.commit()
        if len(self.memory)+len(found)>16000: self.memory.clear()
        self.memory.update(found)
        return np.stack([found[k] for k in keys]) if keys else np.empty((0,self.dim),dtype='float32')

class RetrievalEngine:
    def __init__(self,a):
        import tiktoken
        self.a=a;self.enc=tiktoken.get_encoding('cl100k_base');self.embedding=Embeddings(a) if a.retrieval in DENSE_MODES else None
        self.chunk_cache={}
    def count(self,s): return len(self.enc.encode(s,disallowed_special=()))
    def fits_native(self,text):
        # Count the title and all structural context as part of the limit.
        n=self.count(text)
        if n>self.a.context_budget: return False
        if self.a.retrieval in ('text-embedding-3-small','text-embedding-3-large') and n>8191: return False
        if self.a.retrieval=='bge-m3' and self.embedding is not None:
            return len(self.embedding.model.tokenizer(text,add_special_tokens=True,truncation=False,verbose=False)['input_ids'])<=8192
        return True
    def chunk(self,tid,doc):
        if getattr(self.a,'chunking','fixed')=='record-aware':
            key=(tid,sha(jd([doc['title'],doc['record_layout'],doc.get('record_method'),doc.get('overflow_grid')])))
            if key not in self.chunk_cache: self.chunk_cache[key]=ra.pack_document(self,tid,doc,split_native_unit,(unique,esc_md,latex,colname))
            return self.chunk_cache[key]
        blocks=doc.get('record_blocks'); units=doc.get('record_units')
        key=(tid,sha(jd([doc['title'],doc['text'],blocks,units])))
        if key in self.chunk_cache: return self.chunk_cache[key]
        if blocks is not None:
            result=[]
            for i,block in enumerate(blocks):
                prefix='Title: '+doc['title']+'\n'
                text=prefix+block; rid=str(tid)+'#'+str(i)
                if self.fits_native(text):
                    result.append({'id':rid,'table_id':tid,'text':text,'record_id':rid,'overflow':False})
                    continue
                n=self.count(text)
                if units is None:
                    raise ValueError(f'Native record {rid} has {n} cl100k tokens and exceeds the context or embedding limit; use --chunking native-overflow or a different common budget')
                try:
                    parts=split_native_unit(units[i],lambda body:self.fits_native(prefix+body))
                except ValueError as exc:
                    raise ValueError(f'Native record {rid} ({n} cl100k tokens): {exc}') from exc
                for j,part in enumerate(parts):
                    result.append({'id':rid+'.part'+str(j+1),'table_id':tid,'text':prefix+part,'record_id':rid,'overflow':True,'part':j+1,'parts':len(parts),'original_record_tokens':n})
            self.chunk_cache[key]=result
            return result
        s=doc['text']; toks=self.enc.encode(s,disallowed_special=()); decoded,offsets=self.enc.decode_with_offsets(toks)
        assert decoded==s
        n=len(toks);start=0;result=[];a=self.a
        while start<n:
            end=min(n,start+a.chunk_tokens)
            # Don't cut through a UTF-8 code point; offsets can repeat.
            while end<n and offsets[end]==offsets[end-1]: end-=1
            if end<=start: raise ValueError('Chunk too small for a code point')
            body=s[offsets[start]:offsets[end] if end<n else len(s)]
            result.append({'id':str(tid)+'#'+str(len(result)),'table_id':tid,'text':'Title: '+doc['title']+'\n'+body})
            if end==n: break
            start=max(start+1,end-a.chunk_overlap)
            while start<end and offsets[start]==offsets[start-1]: start+=1
        self.chunk_cache[key]=result
        return result
    def build(self,docs): return RetrievalIndex(self,docs)

class RetrievalIndex:
    def __init__(self,engine,docs):
        from collections import Counter
        import math
        self.engine=engine; self.docs=docs; self.a=engine.a;self.mode=self.a.retrieval
        self.chunks=[];self.vectors=None;self.index_bytes=None
        if self.mode in ('oracle','lexical'): return
        self.chunks=[c for tid in sorted(docs) for c in engine.chunk(tid,docs[tid])]
        if not self.chunks: raise ValueError('Empty retrieval corpus')
        if self.mode=='bm25':
            self.tf=[Counter(re.findall(r'\w+',norm(c['text']))) for c in self.chunks]
            self.lengths=[sum(x.values()) for x in self.tf];self.avgdl=sum(self.lengths)/len(self.lengths) or 1
            df=Counter(w for row in self.tf for w in row);N=len(self.tf)
            self.idf={w:math.log(1+(N-f+0.5)/(f+0.5)) for w,f in df.items()}
        else:
            self.vectors=engine.embedding.encode([c['text'] for c in self.chunks]);self.index_bytes=self.vectors.nbytes
    def overflow_summary(self):
        parts=[c for c in self.chunks if c.get('overflow')]
        if getattr(self.a,'chunking','fixed')=='record-aware':
            n=len(self.chunks); ids={r for c in self.chunks for r in c['record_ids']}
            counts=[c['chunk_tokens'] for c in self.chunks]
            return {'native_records':len(ids),'overflow_records':len({r for c in parts for r in c['record_ids']}),'overflow_chunks':len(parts),'max_overflow_original_tokens':max((c['original_record_tokens'] for c in parts),default=0),'token_fragment_chunks':sum(c.get('overflow_mode')=='token_fragment' for c in parts),'structural_overflow_chunks':sum(c.get('overflow_mode')=='structural_fields' for c in parts),'mean_chunk_tokens':sum(counts)/n,'max_chunk_tokens':max(counts),'chunk_utilization':sum(counts)/(n*self.a.chunk_tokens),'mean_records_per_chunk':sum(len(c['record_ids']) for c in self.chunks)/n,'mean_intact_records_per_chunk':sum(len(c['record_ids']) for c in self.chunks if not c['overflow'])/n,'record_boundaries':sorted({c['record_boundary'] for c in self.chunks}),'indexed_total_tokens':sum(counts),'overlap_record_occurrences':sum(c['overlap_records'] for c in self.chunks)}
        return {'native_records':len({c['record_id'] for c in self.chunks if 'record_id' in c}),
                'overflow_records':len({c['record_id'] for c in parts}),
                'overflow_chunks':len(parts),
                'max_overflow_original_tokens':max((c['original_record_tokens'] for c in parts),default=0)}
    def search(self,q,target):
        import math
        started=time.perf_counter();a=self.a;e=self.engine
        if self.mode in ('oracle','lexical'):
            ids=retrieve(q,self.docs,target,self.mode,a.top_k)
            selected=[{'id':str(tid),'table_id':tid,'text':'Title: '+self.docs[tid]['title']+'\n'+self.docs[tid]['text']} for tid in ids]
        else:
            if self.mode=='bm25':
                terms=sorted(set(re.findall(r'\w+',norm(q))))
                scores=[sum(self.idf.get(w,0)*tf[w]*2.2/(tf[w]+1.2*(.25+.75*dl/self.avgdl)) for w in terms if tf[w]) for tf,dl in zip(self.tf,self.lengths)]
            else: scores=self.vectors @ e.embedding.encode([q])[0]
            ranks=sorted(range(len(self.chunks)),key=lambda i:(-float(scores[i]),self.chunks[i]['id']))[:a.top_k]
            selected=[]
            for i in ranks:
                c={**self.chunks[i],'score':float(scores[i]),'rank':len(selected)+1}
                proposed='\n\n'.join(x['text'] for x in selected+[c])
                if e.count(proposed)>a.context_budget: break # stop, never silently truncate a chunk
                selected.append(c)
        ctx='\n\n'.join(c['text'] for c in selected)
        hit_rank=next((i for i,c in enumerate(selected,1) if c['table_id']==target),None)
        return ctx,{'retrieved':[c['table_id'] for c in selected],'retrieved_chunks':[c['id'] for c in selected],'retrieved_scores':[c.get('score') for c in selected],'retrieval_hit':hit_rank is not None,'first_hit_rank':hit_rank,'rr_at_k':1/hit_rank if hit_rank else 0.0,'first_hit_dcg':1/math.log2(hit_rank+1) if hit_rank else 0.0,'context_tokens':e.count(ctx),'retrieval_ms':(time.perf_counter()-started)*1000,'selected_chunks':len(selected),**({'retrieved_record_ids':[c['record_ids'] for c in selected],'retrieved_chunk_tokens':[c['chunk_tokens'] for c in selected]} if getattr(a,'chunking','fixed')=='record-aware' else {})}

def retrieval_summary(rows):
    n=len(rows)
    return {'retrieval_n':n,'recall_at_k':sum(r['retrieval_hit'] for r in rows)/n if n else None,'mrr_at_k':sum(r['rr_at_k'] for r in rows)/n if n else None,'first_hit_discount_at_k':sum(r['first_hit_dcg'] for r in rows)/n if n else None,'mean_context_tokens':sum(r['context_tokens'] for r in rows)/n if n else None,'mean_retrieval_ms':sum(r['retrieval_ms'] for r in rows)/n if n else None}


def api_answer(model, temperature, context, question):
    prompt='Table context:\n'+context+'\n\nQuestion: '+question
    payload={'model':model,'temperature':temperature,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':prompt}]}
    req=Request('https://api.openai.com/v1/chat/completions',data=jd(payload).encode(),headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],'Content-Type':'application/json'})
    for attempt in range(5):
        try:
            with urlopen(req,timeout=180) as f: data=json.load(f)
            return data['choices'][0]['message']['content'] or '',data.get('usage',{}),data.get('model',model)
        except HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt==4: raise RuntimeError(f'API HTTP {e.code}: '+e.read().decode(errors='replace')[:500]) from e
            time.sleep(min(30,2**attempt))
        except (URLError,TimeoutError):
            if attempt==4: raise
            time.sleep(2**attempt)

def run(args, answer_fn=api_answer):
    registry={**METHODS,**(OFFICIAL if args.tableprovider_root else {})}
    methods=list(registry) if args.methods==['all'] else args.methods
    if len(methods)!=len(set(methods)) or any(m not in registry for m in methods): raise ValueError('Unknown or duplicate method; use --list-methods')
    if getattr(args,'chunking','fixed')=='record-aware' and any(m not in METHODS for m in methods): raise ValueError('record-aware supports registered local methods only')
    if 'compact' in methods and not hasattr(ours,'html_table_to_compact_text'): raise ValueError('Install your Compact-enabled html_table.py or omit compact')
    retrieval_settings=retrieval_config(args)
    if getattr(args,'chunking','fixed') in NATIVE_POLICIES and 'compact' in methods and not hasattr(ours,'rows_to_compact_text'):
        raise ValueError('Native Compact requires the prefix-compressed Key-Value html_table.py')
    if args.bytes_only and args.retrieval not in ('oracle','lexical'): raise ValueError('New retrieval modes require tiktoken')
    if args.top_k<1 or args.repeats<1 or (args.limit is not None and args.limit<1): raise ValueError('Positive top-k, repeats and limit required')
    if args.qa_mode=='openai' and answer_fn is api_answer and not os.environ.get('OPENAI_API_KEY'): raise ValueError('Set OPENAI_API_KEY')
    judge_enabled=args.qa_mode=='openai' and getattr(args,'judge_mode','off')=='openai'
    if judge_enabled and not os.environ.get('OPENAI_API_KEY'): raise ValueError('Set OPENAI_API_KEY for judge')
    if judge_enabled and args.judge_model==args.model: raise ValueError('Use a distinct judge model from the answer model')
    judge=Judge(args.judge_model,args.judge_cache,args.judge_workers) if judge_enabled else None
    tp,tp_hash=load_tp(args.tableprovider_root) if args.tableprovider_root else (None,None)
    t2r,t2r_version=load_table2rules() if 'table2rules' in methods else (None,None)
    if args.bytes_only: encoder=None
    else:
        import tiktoken
        encoder=tiktoken.get_encoding(args.encoding)
    count=lambda s: len(encoder.encode(s,disallowed_special=())) if encoder else None
    out=args.out_dir;out.mkdir(parents=True,exist_ok=True)
    pairs=[]
    for item in args.dataset:
        name,sep,path=item.partition('=')
        if not sep or not name or not path: raise ValueError('Use --dataset NAME=PATH')
        if name in [n for n,_,_ in pairs]: raise ValueError('Dataset names must be unique')
        raw=Path(path).read_text(encoding='utf-8'); data=json.loads(raw)
        data=data[:args.limit] if args.limit else data
        if not isinstance(data,list) or not data or len({d['id'] for d in data})!=len(data): raise ValueError('Dataset must have unique table IDs')
        pairs.append((name,data,sha(raw)))
    config={'datasets':{n:{'sha256':dig,'tables':len(ds)} for n,ds,dig in pairs},'methods':{m:registry[m] for m in methods},'model':args.model,'temperature':args.temperature,'repeats':args.repeats,'qa_mode':args.qa_mode,'retrieval':args.retrieval,'top_k':args.top_k,'encoding':None if args.bytes_only else args.encoding,'html_table_sha256':sha(Path(ours.__file__).read_text(encoding='utf-8')),'evaluator_sha256':sha(Path(__file__).read_text(encoding='utf-8')),'tableprovider_sha256':tp_hash,'table2rules_version':t2r_version,'system_prompt':SYSTEM,'notes':'Song methods are serialization-only adaptations (not original DPR/DTC, automatic header or domain annotation). table2rules fallback output is included and mode counts reported. HiTab is reconstructed HTML. Exact and numeric-normalized QA are not official dataset metrics. No semantic Triple F1 is claimed. Raw HTML can contain noisy original attributes. All derived methods see the same source HTML; flattened baselines can lose structure.'}
    config['retrieval_settings']=retrieval_settings
    if getattr(args,'chunking','fixed')=='record-aware': config['record_aware_sha256']=sha(Path(ra.__file__).read_text(encoding='utf-8'))
    config['ai_judge']=judge_settings(args.judge_model) if judge else None
    if judge: config['ai_judge']['implementation_sha256']=sha(Path(__file__).with_name('ai_judge.py').read_text(encoding='utf-8'))
    config_path=out/'manifest.json'
    if config_path.exists() and json.loads(config_path.read_text(encoding='utf-8'))!=config: raise ValueError('Output directory contains a different experiment; choose a new --out-dir')
    write_json(config_path,config)
    token_rows=[];errors=[];summary=[];allqa=[];t2r_reports=[];allretrieval=[];alljudged=[]
    engine=RetrievalEngine(args) if args.retrieval not in ('oracle','lexical') or encoder is not None else None
    journal=out/'qa.jsonl'; cached={}
    if journal.exists():
        for line in journal.read_text(encoding='utf-8').splitlines():
            try: q=json.loads(line);cached[q['cache_key']]=q
            except json.JSONDecodeError: continue
    with journal.open('a',encoding='utf-8') as log, (out/'serializations.jsonl').open('w',encoding='utf-8') as dump, (out/'retrieval_contexts.jsonl').open('w',encoding='utf-8') as retrieved_log:
        for name,data,_ in pairs:
            print(f'[{name}] {len(data)} tables, {sum(len(d.get("qas",[])) for d in data)} QA, {len(methods)} methods',flush=True)
            grids={};valid=[]
            for d in data:
                try: grids[d['id']]=Grid(d['html']);valid.append(d)
                except Exception as e: errors.append({'dataset':name,'id':d['id'],'method':'grid','error':str(e)})
            docs={m:{} for m in methods}
            for d in valid:
                g=grids[d['id']]
                for m in methods:
                    try:
                        meta={}
                        s=render(m,g,d['html'],tp,meta=meta,t2r=t2r)
                        if 'table2rules_reports' in meta:
                            t2r_reports.append({'dataset':name,'id':d['id'],'reports':meta['table2rules_reports']})
                        if not s.strip(): raise ValueError('Empty serialization')
                        doc=make_retrieval_doc(m,g,d['html'],s,str(d.get('title','')),args)
                        docs[m][d['id']]=doc
                        token_rows.append({'dataset':name,'id':d['id'],'method':m,'tokens':count(s),'bytes':len(s.encode()),**g.meta(),'table2rules_modes':meta.get('table2rules_modes','')})
                        dump.write(jd({'dataset':name,'id':d['id'],'method':m,'text':s,**meta})+'\n')
                    except Exception as e: errors.append({'dataset':name,'id':d['id'],'method':m,'error':str(e)})
            write_json(out/'table2rules_reports.json',t2r_reports)
            common=set.intersection(*(set(docs[m]) for m in methods))
            # Score all methods on identical successfully serialized tables.
            # Explicit report of coverage avoids hiding failed methods.
            eval_data=[d for d in valid if d['id'] in common]
            print(f'  Common coverage: {len(common)}/{len(data)}',flush=True)
            if not common: raise ValueError(f'No common successfully serialized tables in {name}; inspect errors')
            if getattr(args,'chunking','fixed')=='record-aware':
                if len(common)!=len(data):
                    write_json(out/'errors.json',errors)
                    raise ValueError('Record-aware requires full common table coverage; inspect errors.json')
                for m in methods:
                    for tid in sorted(common): engine.chunk(tid,docs[m][tid])
            if args.chunking=='native-overflow' and args.retrieval not in ('oracle','lexical'):
                for m in methods:
                    for tid in sorted(common):
                        if 'record_blocks' in docs[m][tid]: engine.chunk(tid,docs[m][tid])
            for m in methods:
                subset=[r for r in token_rows if r['dataset']==name and r['method']==m and r['id'] in common]
                qrows=[];rrows=[];corpus={tid:docs[m][tid] for tid in common}
                before=engine.embedding.api_tokens if engine and engine.embedding else 0
                index=engine.build(corpus) if engine and (args.qa_mode=='openai' or args.retrieval!='oracle') else None
                if index is not None and args.chunking=='record-aware':
                    with (out/f'chunks_{name}_{m}.jsonl').open('w',encoding='utf-8') as chunk_log:
                        for chunk in index.chunks: chunk_log.write(jd(chunk)+'\n')
                if index is not None or args.qa_mode=='openai':
                    for d in eval_data:
                        for qi,qa in enumerate(d.get('qas',[])):
                            q=str(qa['question']);gold=str(qa['answer'])
                            if index is not None:
                                ctx,rr=index.search(q,d['id']);ids=rr['retrieved']
                                rrows.append(rr);retrieval_rec={'dataset':name,'id':d['id'],'qid':qa.get('qid',qi),'method':m,'question':q,**rr};allretrieval.append(retrieval_rec)
                                retrieved_log.write(jd({**retrieval_rec,'context':ctx})+'\n');retrieved_log.flush()
                            else:
                                ids=retrieve(q,corpus,d['id'],args.retrieval,args.top_k)
                                ctx='\n\n'.join('Title: '+corpus[tid]['title']+'\n'+corpus[tid]['text'] for tid in ids)
                                rr={}
                            if args.qa_mode!='openai': continue
                            for repeat in range(args.repeats):
                                key=sha(jd([name,d['id'],qi,m,repeat,args.model,args.temperature,SYSTEM,ctx,q,gold]))
                                rec=cached.get(key)
                                if rec is None:
                                    pred,usage,actual_model=answer_fn(args.model,args.temperature,ctx,q)
                                    rec={'cache_key':key,'dataset':name,'id':d['id'],'qid':qa.get('qid',qi),'method':m,'repeat':repeat,'question':q,'gold':gold,'prediction':pred,'exact':correct(pred,gold),'numeric':correct(pred,gold,True),'retrieval_hit':d['id'] in ids,'retrieved':ids,'prompt_tokens':usage.get('prompt_tokens'),'completion_tokens':usage.get('completion_tokens'),'actual_model':actual_model,**rr}
                                    log.write(jd(rec)+'\n');log.flush();cached[key]=rec
                                qrows.append(rec);allqa.append(rec)
                n=len(qrows)
                rep_em=[sum(r['exact'] for r in qrows if r['repeat']==i)/sum(r['repeat']==i for r in qrows) for i in range(args.repeats)] if n else []
                result={'dataset':name,'method':m,'requested_tables':len(data),'serialized_tables':len(docs[m]),'common_tables':len(common),'tokens':sum(r['tokens'] for r in subset) if encoder else None,'bytes':sum(r['bytes'] for r in subset),'qa_n':n,'exact_match':sum(r['exact'] for r in qrows)/n if n else None,'numeric_match':sum(r['numeric'] for r in qrows)/n if n else None,'recall_at_k':sum(r['retrieval_hit'] for r in qrows)/n if n else None,'repeat_exact_match':rep_em,'api_prompt_tokens':sum(r['prompt_tokens'] or 0 for r in qrows) if n else None,'api_completion_tokens':sum(r['completion_tokens'] or 0 for r in qrows) if n else None}
                if index is not None:
                    result.update(retrieval_summary(rrows))
                    result.update(index.overflow_summary())
                    result.update({'retrieval':args.retrieval,'top_k':args.top_k,'indexed_chunks':len(index.chunks) if index.chunks else len(corpus),'vector_bytes':index.index_bytes,'new_embedding_api_tokens':engine.embedding.api_tokens-before if engine.embedding else 0})
                if m=='table2rules':
                    mode_counts=defaultdict(int)
                    for item in t2r_reports:
                        if item['dataset']==name and item['id'] in common:
                            for report in item['reports']: mode_counts[report['render_mode']]+=1
                    result['table2rules_mode_counts']=dict(mode_counts)
                if judge and qrows:
                    judged,stats=judge.score(qrows)
                    result.update(stats)
                    result.update(final_accuracy=stats['ai_accuracy'],final_metric='ai_accuracy')
                    alljudged.extend(judged)
                    write_judged(out/'qa_ai_judged.jsonl',alljudged)
                summary.append(result);print(jd(result),flush=True)
                write_json(out/'summary.json',summary);write_csv(out/'summary.csv',summary);write_csv(out/'tokens.csv',token_rows);write_json(out/'errors.json',errors);write_csv(out/'retrieval.csv',allretrieval)
    write_csv(out/'qa.csv',allqa)
    print('Wrote',out.resolve(),flush=True)
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset',action='append',default=None,metavar='NAME=PATH')
    p.add_argument('--methods',nargs='+',default=['all']);p.add_argument('--list-methods',action='store_true')
    p.add_argument('--tableprovider-root',type=Path);p.add_argument('--limit',type=int)
    p.add_argument('--qa-mode',choices=['skip','openai'],default='skip');p.add_argument('--model',default='gpt-4o-mini');p.add_argument('--temperature',type=float,default=0)
    p.add_argument('--judge-mode',choices=['openai','off'],default='openai',help='AI answer-equivalence evaluation of all responses; off preserves legacy metrics only')
    p.add_argument('--judge-model',default=DEFAULT_MODEL)
    p.add_argument('--judge-workers',type=int,default=2)
    p.add_argument('--judge-cache',type=Path,default=DEFAULT_CACHE)
    p.add_argument('--repeats',type=int,default=1);add_retrieval_args(p)
    p.add_argument('--encoding',default='o200k_base');p.add_argument('--bytes-only',action='store_true',help='Diagnostic only: skip token counts, do not report bytes as tokens');p.add_argument('--out-dir',type=Path,default=Path('baseline_results'))
    a=p.parse_args()
    if a.list_methods:
        for k,v in {**METHODS,**OFFICIAL}.items(): print(f'{k:22} {v}')
        return
    if a.dataset is None: a.dataset=['wtq=dual_results/datasets/wtq.json','hitab=dual_results/datasets/hitab.json']
    run(a)
if __name__=='__main__': main()
