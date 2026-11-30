#!/usr/bin/env python3
"""Expand the selected original QA fields into JSONL, without model calls."""
import argparse
import collections
import json
import lzma
import sys

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", default="qa_evidence.json.xz")
    args = parser.parse_args()
    with lzma.open(args.archive, "rt", encoding="utf-8") as source:
        data = json.load(source)
    schema = data["schema"]
    counts = collections.Counter()
    for row in data["rows"]:
        item = dict(zip(schema["rows"], row))
        question = data["questions"][item.pop("question_index")]
        condition = data["conditions"][item.pop("condition_index")]
        prediction = data["predictions"][item.pop("prediction_index")]
        record = dict(zip(schema["questions"], question))
        record.update(zip(schema["conditions"], condition))
        record["prediction"] = prediction
        record.update(item)
        counts[record["experiment_generator"]] += 1
        print(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
    assert sum(counts.values()) == len(data["rows"]) == 226687
    assert len(data["conditions"]) == 383
    print(json.dumps(dict(counts), ensure_ascii=False, sort_keys=True), file=sys.stderr)

if __name__ == "__main__":
    main()
