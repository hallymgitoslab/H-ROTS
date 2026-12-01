import csv, hashlib
from pathlib import Path
from collections import Counter
p = Path(__file__).with_name("H-ROTS_Human_Review_300_Agreement.csv")
assert hashlib.sha256(p.read_bytes()).hexdigest() == "bee6c28789e04225cde68285bca419d85126ca9a29eccfe75779ccdfe0aadba2"
with p.open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
assert len(rows) == len({r["sample_id"] for r in rows}) == 300
for group, expected in [("M", (124, 23, 2, 1)), ("N", (87, 56, 1, 6))]:
    a = [r for r in rows if r["group"] == group]
    assert len(a) == 150
    assert all(r["human_label"] in ("0", "1") and r["ai_label"] in ("0", "1") and int(r["agree"]) == (r["human_label"] == r["ai_label"]) for r in a)
    c = Counter((r["human_label"], r["ai_label"]) for r in a)
    tp, tn, fn, fp = (c[k] for k in [("1","1"),("0","0"),("1","0"),("0","1")])
    assert (tp, tn, fn, fp) == expected
    n = len(a)
    h, ai = tp + fn, tp + fp
    po = (tp + tn) / n
    pe = (h * ai + (n-h) * (n-ai)) / n**2
    print(group, "n=", n, "agreement=", po, "kappa=", (po-pe)/(1-pe), "confusion=", expected)
