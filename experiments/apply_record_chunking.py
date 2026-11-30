#!/usr/bin/env python3
"""Apply record-aware retrieval to the previously distributed local evaluators.

The two evaluators are not tracked in this repository. Match the original
source anchors before writing either file; do not replace unrelated code.
Run with --check to validate compatibility without changing files.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Unexpected evaluator version or already patched: " + old[:120])
    return source.replace(old, new)


def patch_baselines(source):
    def rep(a, b):
        nonlocal source
        source = replace_once(source, a, b)

    rep('def song_records(g, transpose=False):',
        'def song_records(g, transpose=False, *, as_blocks=False):')
    rep("        return jd({'header_rows':g.rows[:g.depth],'rows':g.hbody})\n    return '\\n\\n'.join(blocks)",
        "        fallback=jd({'header_rows':g.rows[:g.depth],'rows':g.hbody})\n        return [fallback] if as_blocks else fallback\n    return blocks if as_blocks else '\\n\\n'.join(blocks)")
    rep('def add_retrieval_args(p):', '''NATIVE_RECORD_METHODS = frozenset({'fullpath', 'compact', 'song_header_nodes', 'song_transposed_nodes'})


def make_retrieval_doc(method, g, raw, text, title, args):
    """Keep the original serialization and attach intact native retrieval units.

    Never split rendered text on blank lines: the parser's records are the
    source of truth. Song's adapted serializer exposes its own record blocks.
    All other representations retain the original fixed-size policy.
    """
    doc={'text':text,'terms':words(title+' '+text),'title':title}
    if (getattr(args, 'chunking', 'fixed') != 'native'
            or args.retrieval in ('oracle', 'lexical')
            or method not in NATIVE_RECORD_METHODS):
        return doc
    if method.startswith('song_'):
        blocks=song_records(g, transpose=method=='song_transposed_nodes', as_blocks=True)
    else:
        records=ours.process_html_table_be(raw)
        if method=='compact':
            blocks=[ours.rows_to_compact_text([record]) for record in records]
        else:
            blocks=[ours.json_to_multiline_text(jd([record])) for record in records]
        blocks=[block for block in blocks if block.strip()]
        if g.caption:
            blocks=['## '+g.caption+'\\n\\n'+block for block in blocks]
    doc['record_blocks']=blocks or [text]
    return doc


def add_retrieval_args(p):''')
    rep("    p.add_argument('--chunk-overlap',type=int,default=64)",
        "    p.add_argument('--chunk-overlap',type=int,default=64)\n    p.add_argument('--chunking',choices=('fixed','native'),default='fixed',help='native: one intact record per chunk for Full-Path, Compact and both Song adaptations; fixed-size for other methods')")
    rep("'embedding_cache_version':1}",
        "'embedding_cache_version':1,'chunking':getattr(a,'chunking','fixed'),'native_record_methods':sorted(NATIVE_RECORD_METHODS) if getattr(a,'chunking','fixed')=='native' else []}")
    rep("        key=(tid,sha(jd([doc['title'],doc['text']])))\n        if key in self.chunk_cache: return self.chunk_cache[key]", '''        blocks=doc.get('record_blocks')
        key=(tid,sha(jd([doc['title'],doc['text'],blocks])))
        if key in self.chunk_cache: return self.chunk_cache[key]
        if blocks is not None:
            result=[]
            for i,block in enumerate(blocks):
                text='Title: '+doc['title']+'\\n'+block
                n=self.count(text)
                if n>self.a.context_budget:
                    raise ValueError(f'Native record {tid}#{i} has {n} tokens, exceeding context budget {self.a.context_budget}; increase the common budget or use fixed chunking')
                result.append({'id':str(tid)+'#'+str(i),'table_id':tid,'text':text})
            self.chunk_cache[key]=result
            return result''')
    rep("                        doc={'text':s,'terms':words(str(d.get('title',''))+' '+s),'title':str(d.get('title',''))}",
        "                        doc=make_retrieval_doc(m,g,d['html'],s,str(d.get('title','')),args)")
    rep("    retrieval_settings=retrieval_config(args)\n",
        "    retrieval_settings=retrieval_config(args)\n    if getattr(args,'chunking','fixed')=='native' and 'compact' in methods and not hasattr(ours,'rows_to_compact_text'):\n        raise ValueError('Native Compact requires the prefix-compressed Key-Value html_table.py')\n")
    return source


def patch_grounding(source):
    def rep(a, b):
        nonlocal source
        source = replace_once(source, a, b)

    rep("    if not methods or len(methods)!=len(set(methods)) or any(m not in registry for m in methods): raise ValueError('Invalid --methods')",
        "    if not methods or len(methods)!=len(set(methods)) or any(m not in registry for m in methods): raise ValueError('Invalid --methods')\n    if getattr(a,'chunking','fixed')=='native' and 'compact' in methods and not hasattr(b.ours,'rows_to_compact_text'):\n        raise ValueError('Native Compact requires the prefix-compressed Key-Value html_table.py')")
    rep("                            base_docs[m][d['id']]={'title':title,'text':text,'terms':b.words(title+' '+text)}",
        "                            base_docs[m][d['id']]=b.make_retrieval_doc(m,g,d['html'],text,title,a)")
    rep("                        changed[tid]={'title':title,'text':text,'terms':b.words(title+' '+text)}",
        "                        raw=p['changed_html']\n                        changed[tid]=b.make_retrieval_doc(m,b.Grid(raw),raw,text,title,a)")
    return source


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', action='store_true')
    p.add_argument('--experiments-dir', type=Path, default=Path(__file__).resolve().parent)
    a = p.parse_args()
    pending = []
    for name, patch in [('evaluate_baselines.py', patch_baselines),
                        ('evaluate_grounding.py', patch_grounding)]:
        path = a.experiments_dir / name
        original = path.read_text(encoding='utf-8')
        result = patch(original)
        compile(result, str(path), 'exec')
        backup = path.with_suffix('.py.before_record_chunking')
        if backup.exists() and not a.check:
            raise FileExistsError(f'Backup already exists: {backup}')
        pending.append((path, backup, result))
    if a.check:
        print('Both evaluator source versions are compatible.')
        return
    # Keep both originals; validate both before the first write.
    for path, backup, _ in pending:
        shutil.copy2(path, backup)
    for path, _, result in pending:
        path.write_text(result, encoding='utf-8')
        print('Patched', path)
    print('Backups saved. Use --chunking native with a new --out-dir.')


if __name__ == '__main__':
    main()
