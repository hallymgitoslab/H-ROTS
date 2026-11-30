import json, random
from collections import Counter
from audit import ROOT, PAPER, RS, datasets, records, load_parser, table, dump, qa_rows, sha

ds=datasets([f"{d}=dataset/{d}.json" for d in ("wtq","hitab","realhitbench")])
original={(r["dataset"],str(r["table_id"]),r["method"]):r["text"]
          for r in records(RS/"intrinsic/serializations.jsonl")}
out=RS/"ablation_preflight"
out.mkdir(parents=True,exist_ok=True)
for name in ("no_schema_refresh","no_td_inference"):
    m=load_parser(PAPER/"variants"/(name+".py"))
    result=[]
    for (d,i),r in ds.items():
        x=dict(dataset=d,table_id=i)
        try:
            h=r["html"]
            z=m.process_html_table_be(h)
            x["nonempty"]=bool(z)
            x["roundtrip"]=m.compact_text_to_rows(m.rows_to_compact_text(z))==z
            for mode in ("fullpath","compact"):
                s=m.html_table_to_multiline_text(h,mode=mode)
                x[mode+"_changed"]=s!=original[d,i,mode]
        except Exception as e:
            x["error"]=repr(e)
        result.append(x)
    table(out/(name+".csv"),result)
    summary=dict(variant=name,tables=len(result),errors=sum("error" in r for r in result),
        empty=sum(r.get("nonempty") is False for r in result),
        fullpath_changed=sum(r.get("fullpath_changed") is True for r in result),
        compact_changed=sum(r.get("compact_changed") is True for r in result),
        roundtrip_pass=sum(r.get("roundtrip") is True for r in result))
    dump(out/(name+".json"),summary)
    print(summary,flush=True)

rows=qa_rows(["auto="+str(RS/"v4_link/qa_26b.jsonl")],"26b")
unique={};counts=Counter()
for r in rows:
    k=sha(json.dumps([r["question"],r["gold"],r["prediction"]],ensure_ascii=False))
    unique[k]=r;counts[k]+=1
keys=sorted(unique);random.Random(42).shuffle(keys)
blind=[];secret=[]
for j,k in enumerate(keys[:150],1):
    r=unique[k];i=f"R{j:04}"
    blind.append(dict(review_id=i,dataset=r["dataset"],table_id=r["table_id"],
        question=r["question"],reference_answer=r["gold"],
        candidate_answer=r["prediction"],human_correct="",human_reason=""))
    secret.append(dict(review_id=i,triple_sha256=k,ai_correct="",response_count=counts[k]))
out=RS/"human_review_pending";out.mkdir(exist_ok=True)
if (out/"blind.csv").exists():
    print("Existing blind sample preserved",flush=True)
else:
    table(out/"blind.csv",blind);table(out/"private_key.csv",secret)
    dump(out/"sample_manifest.json",dict(unique_pool=len(unique),sample=len(blind),
        seed=42,scope="V4 proposed methods only; AI verdict pending"))
print("CPU PREFLIGHT DONE",flush=True)
