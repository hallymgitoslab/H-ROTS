#!/usr/bin/env python3
"""Restore and verify the full semantic response archive."""
import csv
import hashlib
from pathlib import Path

root = Path(__file__).resolve().parent
parts = sorted((root / "responses_parts").glob("all_responses.csv.part-*"))
expected_names = [f"all_responses.csv.part-{i:03d}" for i in range(1, 28)]
assert [p.name for p in parts] == expected_names, "Missing or unexpected parts"
expected_sha = "96ea86793bb9b2bce073fdf41f19840221c5a62f371de3b40a1a3f9b69f3f7bf"
data = b"".join(p.read_bytes() for p in parts)
assert hashlib.sha256(data).hexdigest() == expected_sha, "Source checksum mismatch"
out = root / "all_responses.csv"
assert not out.exists() or out.read_bytes() == data, "Refusing to overwrite different data"
out.write_bytes(data)
with out.open(encoding="utf-8-sig", newline="") as f:
    n = sum(1 for _ in csv.DictReader(f))
assert n == 78300, f"Unexpected response count: {n}"
print(f"Verified {n:,} responses from {len(parts)} parts: {out}")
