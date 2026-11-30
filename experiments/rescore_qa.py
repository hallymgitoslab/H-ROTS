import csv, json, re, sys, unicodedata
from collections import Counter
from decimal import Decimal
from pathlib import Path

UNITS = {
    '%': r'%|percent(?:age)?|per cent|pct\.?',
    'km2': r'km\s*\^?\s*2|square kilomet(?:er|re)s?|sq\.?\s*km',
    'm2': r'm\s*\^?\s*2|square met(?:er|re)s?|sq\.?\s*m',
    'km': r'km|kilomet(?:er|re)s?',
    'kg': r'kg|kilograms?', 'lb': r'lbs?\.?|pounds?',
    'g': r'g|grams?', 'm': r'm|met(?:er|re)s?',
    'cm': r'cm|centimet(?:er|re)s?', 'mm': r'mm|millimet(?:er|re)s?',
    'year': r'years?|yrs?\.?', 'month': r'months?', 'day': r'days?',
    'hour': r'hours?|hrs?\.?', 'minute': r'minutes?|mins?\.?',
    'second': r'seconds?|secs?\.?', 'eur': r'eur|euros?|€',
    'usd': r'usd|us dollars?|u\.s\. dollars?|us\$',
}
NUM = r'[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?'

def norm(x):
    s = unicodedata.normalize('NFC', str(x)).casefold().strip()
    s = s.replace('\ufeff', '').replace('−','-').replace('²','2')
    s = re.sub(r'\s*\[\s*\d+\s*\]\s*$', '', s).strip()
    s = re.sub(r'\s+', ' ', s)
    if len(s)>1 and (s[0],s[-1]) in [('"','"'),('“','”'),('‘','’')]:
        s = s[1:-1].strip()
    s = re.sub(r'\s*([,;:/()])\s*', r'\1', s)
    s = re.sub(r'(?<=[a-z])\.$', '', s)
    return s

def parse(x):
    s = norm(x)
    m = re.fullmatch(r'(' + NUM + r')\s*(.*)', s)
    if not m:
        for u in ('eur','usd'):
            m = re.fullmatch(r'(?:' + UNITS[u] + r')\s*(' + NUM + r')', s)
            if m: return Decimal(m[1].replace(',','')), u
        return None
    v, suffix = Decimal(m[1].replace(',','')), m[2]
    if not suffix: return v, None
    for u,p in UNITS.items():
        if re.fullmatch(p,suffix): return v,u
    return None

def stated_units(s):
    s=norm(s)
    found=set()
    for u,p in UNITS.items():
        # Single-letter abbreviations are ambiguous in natural-language questions.
        if u=='m': p=r'met(?:er|re)s?'
        if u=='g': p=r'grams?'
        if re.search(r'(?<!\w)(?:'+p+r')(?!\w)',s): found.add(u)
    # Area expressions must not also match their base length unit.
    if 'km2' in found: found.discard('km')
    if 'm2' in found: found.discard('m')
    return found

def score(r, header):
    if r['exact']: return 'exact'
    p,g=norm(r['prediction']),norm(r['gold'])
    if not p or not g or p in {'unknown','n/a','..','-','none'} or g in {'unknown','n/a','..','-','none'}: return 'review'
    if p==g: return 'format'
    a,b=parse(r['prediction']),parse(r['gold'])
    if a is None or b is None or a[0]!=b[0]: return 'review'
    if a[1]==b[1]: return 'numeric_format'
    if a[1] and b[1]: return 'review'
    u=a[1] or b[1]
    h=stated_units(header); q=stated_units(r['question'])
    if h=={u} and (not q or u in q): return 'unit'
    if not h and q=={u}: return 'unit'
    return 'review'

def main(root, data):
    meta={}
    for ds in ('wtq','hitab'):
        for table in json.loads((data/f'{ds}.json').read_text(encoding='utf-8')):
            for qa in table.get('qas',[]):
                meta[(ds,table['id'],qa.get('qid'))]=qa
    results=[]; audit=[]
    for sp in sorted(root.rglob('summary.json')):
        jf=sp.with_name('qa.jsonl')
        if not jf.exists(): continue
        rows={}
        for line in jf.read_text(encoding='utf-8').splitlines():
            try: r=json.loads(line)
            except json.JSONDecodeError: continue
            rows[r['cache_key']]=r
        try: summaries=json.loads(sp.read_text(encoding='utf-8'))
        except json.JSONDecodeError:
            print('SKIP summary being written:',sp);continue
        for s in summaries:
            selected=[r for r in rows.values() if (r['dataset'],r['method'])==(s['dataset'],s['method'])]
            if not selected or len(selected)!=s['qa_n']:
                print('SKIP incomplete/count mismatch:',sp.parent,s['method']);continue
            counts=Counter()
            for r in selected:
                qa=meta.get((r['dataset'],r['id'],r['qid']),{})
                header=' | '.join(map(str,qa.get('column_path',[]))) if qa.get('question')==r['question'] and str(qa.get('answer'))==r['gold'] else ''
                reason=score(r,header);counts[reason]+=1
                audit.append({**{k:r[k] for k in ('dataset','method','qid','question','gold','prediction','exact','numeric')},'run':str(sp.parent),'column_path':header,'reason':reason,'normalized_correct':reason!='review'})
            n=len(selected); em=counts['exact']; ok=n-counts['review']
            results.append({**s,'run':str(sp.parent),'normalized_match':ok/n,'added_correct':ok-em,'format_added':counts['format'],'numeric_format_added':counts['numeric_format'],'unit_added':counts['unit'],'review_n':counts['review']})
            print(f"{s['dataset']:5} {s['method']:24} EM={em/n:.2%} normalized={ok/n:.2%} +{ok-em}")
    for name,rows in [('rescore_summary.csv',results),('rescore_audit.csv',audit)]:
        if not rows: continue
        keys=list(dict.fromkeys(k for r in rows for k in r))
        with (root/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

if __name__=='__main__': main(Path(sys.argv[1]),Path(sys.argv[2]))
