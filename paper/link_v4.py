#!/usr/bin/env python3
"""Connect completed intrinsic audit to the frozen V4 26B archive, without reparsing."""
import csv, hashlib, json, subprocess, sys, tarfile
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
paper = root / "paper"
intr = paper / "rs/intrinsic"
out = paper / "rs/v4_link"
out.mkdir(parents=True, exist_ok=True)

def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def rows(f):
    for line in f:
        if line.strip():
            yield json.loads(line)

def key(r):
    return r["dataset"], str(r["table_id"]), r["method"]

with (intr / "summary.json").open() as f:
    intrinsic = json.load(f)
with (intr / "serializations.jsonl").open() as f:
    current = {key(r): r["text"] for r in rows(f)}
with (intr / "tables.csv").open() as f:
    geo = {(r["dataset"], r["table_id"]): r for r in csv.DictReader(f)}

old = {}
qa = []
with tarfile.open(root / "paper_results_v4_26b.tar.gz", "r:*") as t:
    for member in t:
        if not member.isfile():
            continue
        parts = Path(member.name).parts
        if member.name.endswith("/serializations.jsonl") and "preprocessed" in parts:
            d, m = parts[-3:-1]
            m = m.removeprefix("proposed_")
            if m not in ("compact", "fullpath"):
                continue
            with t.extractfile(member) as f:
                for r in rows(f):
                    k = (d, str(r["id"]), m)
                    if k in old:
                        raise ValueError("Duplicate serialization: " + str(k))
                    old[k] = r
        elif member.name.endswith("/qa.jsonl") and "gemma4_26b" in parts:
            j = parts.index("gemma4_26b")
            ret, d, m = parts[j-1], parts[j+1], parts[j+2]
            with t.extractfile(member) as f:
                for r in rows(f):
                    qa.append({**r, "dataset": d, "method": m,
                               "retriever": ret, "model": "gemma4_26b"})
    parser_hash = None
    try:
        with t.extractfile("html_table.py") as f:
            parser_hash = hashlib.sha256(f.read()).hexdigest()
    except KeyError:
        pass

if not old or not qa:
    raise ValueError("Archive serialization or 26B QA missing")

result = []
for k in sorted(set(old) | set(current)):
    r, s = old.get(k), current.get(k)
    prev = sha(r["text"]) if r is not None else ""
    now = sha(s) if s is not None else ""
    result.append(dict(dataset=k[0], table_id=k[1], method=k[2],
        status="missing_archive" if r is None else "missing_current" if s is None
               else "match" if s == r["text"] else "mismatch",
        current_sha256=now, archive_sha256=prev,
        stored_digest_ok=(prev == r["text_sha256"]) if r and r.get("text_sha256") else None,
        source_digest_ok=(geo.get(k[:2], {}).get("source_sha256") == r["html_sha256"])
                         if r and r.get("html_sha256") else None))

with (out / "hash_comparison.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(result[0]))
    w.writeheader()
    w.writerows(result)

with (out / "qa_26b.jsonl").open("w") as f:
    for r in qa:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

summary = dict(current=len(current), archive=len(old),
    expected=intrinsic["expected_tables"]*2,
    status=dict(Counter(r["status"] for r in result)),
    source_digest_mismatches=sum(r["source_digest_ok"] is False for r in result),
    stored_digest_mismatches=sum(r["stored_digest_ok"] is False for r in result),
    current_parser_sha256=intrinsic["parser_sha256"], archive_parser_sha256=parser_hash,
    qa_rows=len(qa), qa_actual_models=dict(Counter(str(r.get("actual_model")) for r in qa)),
    semantic_available=False)
(out / "summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2), flush=True)

subprocess.run([sys.executable, str(paper/"audit.py"), "stats",
    "--qa", "auto="+str(out/"qa_26b.jsonl"),
    "--model", "26b", "--bootstrap", "2000"], cwd=root, check=True)
print("Done: 26B proposed-method EM statistics; semantic/baseline rows require separate archive.", flush=True)
