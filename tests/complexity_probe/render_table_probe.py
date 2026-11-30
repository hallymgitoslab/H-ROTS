#!/usr/bin/env python3
"""Render the same parsed table as hierarchical text and JSON.

Usage:
  pip install beautifulsoup4
  python render_table_probe.py --module /path/to/new/html_table.py \
      --cases table_complexity_probe.jsonl --output rendered_probe.jsonl

This does not run HtmlRAG or CSV or any LLM. Compare outputs in an identical
retrieval/generation pipeline to isolate serialization from parsing.
"""
import argparse, importlib.util, json, pathlib

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--module',required=True,help='Checked-out html_table.py from your repository')
    p.add_argument('--cases',default='table_complexity_probe.jsonl')
    p.add_argument('--output',default='rendered_probe.jsonl')
    args=p.parse_args()
    spec=importlib.util.spec_from_file_location('user_html_table',args.module)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cache={}
    counts={'success':0,'failed':0}
    with open(args.cases,encoding='utf-8') as f, open(args.output,'w',encoding='utf-8') as out:
        for line in f:
            if not line.strip(): continue
            item=json.loads(line)
            table_id=item['table_id']
            if table_id not in cache:
                try:
                    parsed=mod.process_html_table_be(item['html'])
                    json_repr=json.dumps(parsed,ensure_ascii=False)
                    text_repr=mod.json_to_multiline_text(json_repr)
                    cache[table_id]={'hierarchical_text':text_repr,'json_same_parse':json_repr,'error':None}
                    counts['success']+=1
                except Exception as exc:
                    cache[table_id]={'hierarchical_text':None,'json_same_parse':None,'error':f'{type(exc).__name__}: {exc}'}
                    counts['failed']+=1
            obj={**item,**cache[table_id]}
            out.write(json.dumps(obj,ensure_ascii=False)+'\n')
    print(f'Wrote {args.output}: {len(cache)} tables, {counts["success"]} parsed, {counts["failed"]} exceptions')
if __name__=='__main__':main()