"""Independent HTML geometry; no proposed serializer dependencies."""
from bs4 import BeautifulSoup

def source_grid(raw):
    table=BeautifulSoup(raw,'html.parser').find('table')
    if table is None or table.find('table'): raise ValueError('missing or nested table')
    trs=[r for r in table.find_all('tr') if r.find_parent('table') is table]
    if not trs: raise ValueError('no rows')
    cells=[]; slots={}; groups=[]
    for r,tr in enumerate(trs):
        section=tr.find_parent(['thead','tbody','tfoot'])
        group=section.name if section and section.find_parent('table') is table else ''
        groups.append(group); c=0
        for tag in tr.find_all(['td','th'],recursive=False):
            while (r,c) in slots: c+=1
            try: rs,cs=int(tag.get('rowspan',1)),int(tag.get('colspan',1))
            except (TypeError,ValueError): raise ValueError('invalid span')
            if not (1<=rs<=len(trs)-r and 1<=cs<=1000): raise ValueError('unsupported span')
            v=' '.join(' '.join(tag.stripped_strings).split())
            if len(v)>2000: raise ValueError('oversized cell')
            i=len(cells)
            cells.append(dict(row=r+1,column=c+1,rowspan=rs,colspan=cs,tag=tag.name,scope=tag.get('scope',''),value=v))
            for rr in range(r,r+rs):
                for cc in range(c,c+cs):
                    if (rr,cc) in slots: raise ValueError('overlapping cells')
                    slots[rr,cc]=i
            c+=cs
    if not slots: raise ValueError('empty table')
    width=max(c for r,c in slots)+1
    depth=0
    while depth<len(groups) and groups[depth]=='thead': depth+=1
    if not depth:
        first=[x for x in cells if x['row']==1]
        if not first or any(x['tag']!='th' for x in first): raise ValueError('ambiguous header boundary')
        depth=1
        while depth<len(trs):
            current=[x for x in cells if x['row']==depth+1]
            crossing=any(x['tag']=='th' and x['row']<=depth<x['row']+x['rowspan']-1 for x in cells)
            if current and all(x['tag']=='th' for x in current) and crossing: depth+=1
            else: break
    if depth>=len(trs): raise ValueError('no body')
    cap=table.find('caption',recursive=False)
    caption=' '.join(' '.join(cap.stripped_strings).split()) if cap else ''
    return cells,slots,width,depth,groups,caption

