"""Restore the original NL-Sep labels CSV and verify all part hashes."""
import hashlib, json, csv, io
from pathlib import Path
root = Path(__file__).resolve().parent
m = json.loads((root / "manifest.json").read_text())
chunks = []
for p in m["parts"]:
    b = (root / p["name"]).read_bytes()
    assert len(b) == p["bytes"] and hashlib.sha256(b).hexdigest() == p["sha256"], p["name"]
    chunks.append(b)
raw = b"".join(chunks)
assert len(raw) == m["bytes"] and hashlib.sha256(raw).hexdigest() == m["sha256"]
rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
assert len(rows) == m["rows"] == 5775
assert sum(int(r["response_count"]) for r in rows) == 24575
assert sum(int(r["response_count"]) * int(r["semantic_label"]) for r in rows) == 16196
out = root.parent / m["filename"]
out.write_bytes(raw)
print(f"Restored {out}; {len(rows)} rows; SHA-256 {m['sha256']}")
