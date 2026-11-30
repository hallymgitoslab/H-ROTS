#!/usr/bin/env python3
"""Evaluate frozen serializer output without calling Grid or any renderer.

Uses the existing retrieval / answer / judge code with either historical fixed
chunking or LangChain's public recursive text splitter. No table parser is used.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

if __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from . import evaluate_baselines as ev
    from .serialize_upstream import load_dataset, sha_bytes, sha_text
else:
    import evaluate_baselines as ev
    from serialize_upstream import load_dataset, sha_bytes, sha_text

MODES = ("bm25", "bge-m3", "text-embedding-3-small", "text-embedding-3-large")


def load_frozen(dataset, serialized):
    tables, dataset_hash = load_dataset(dataset)
    manifest_path = serialized.parent / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["dataset_sha256"] != dataset_hash:
        raise ValueError("Serialization input dataset SHA256 mismatch")
    method = serialized.name
    meta = manifest["methods"][method]
    if not meta["complete"] or meta["failed"] or meta["serialized"] != len(tables):
        raise ValueError("Incomplete method; no silent subset or fallback")
    path = serialized / "serializations.jsonl"
    if meta["output"] != str(path.relative_to(serialized.parent)):
        raise ValueError("Unexpected manifest output path")
    raw = path.read_bytes()
    if sha_bytes(raw) != meta["output_sha256"]:
        raise ValueError("Serialized file SHA256 mismatch")
    rows = [json.loads(line) for line in raw.splitlines()]
    by_id = {str(row["id"]): row for row in rows}
    if len(rows) != len(by_id) or set(by_id) != {str(t["id"]) for t in tables}:
        raise ValueError("Duplicate or missing serialized IDs")
    docs = {}
    for t in tables:
        tid = str(t["id"])
        row = by_id[tid]
        text = row["text"]
        if (row["html_sha256"] != sha_text(t["html"])
                or row["text_sha256"] != sha_text(text)
                or row["part_sha256"] != [sha_text(part) for part in row["parts"]]
                or text != "\n\n".join(row["parts"])):
            raise ValueError("Source/output hash or framing mismatch: " + tid)
        docs[tid] = {"text": text, "title": str(t.get("title", ""))}
    return tables, docs, dataset_hash, method, meta


class RecursiveEngine(ev.RetrievalEngine):
    """Only adapt the official splitter to the existing retrieval interface.

    The exact frozen text is the only splitter input, regardless of method.
    Title framing is identical to the historical fixed-token track.
    """
    def __init__(self, args):
        super().__init__(args)
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        self.splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name="cl100k_base",
            chunk_size=args.chunk_tokens,
            chunk_overlap=args.chunk_overlap,
            strip_whitespace=False,
            disallowed_special=(),
        )

    def chunk(self, tid, doc):
        bodies = self.splitter.split_text(doc["text"])
        if not bodies:
            raise ValueError("Recursive splitter returned no chunks: " + str(tid))
        return [
            {"id": str(tid) + "#" + str(i), "table_id": tid,
             "text": "Title: " + doc["title"] + "\n" + body}
            for i, body in enumerate(bodies)
        ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--serializations", type=Path, required=True,
                   help="Complete method directory from serialize_upstream.py")
    p.add_argument("--out-dir", type=Path, required=True)
    ev.add_retrieval_args(p, extra_chunking=("recursive",))
    p.set_defaults(retrieval="bm25", top_k=5, chunking="fixed")
    p.add_argument("--qa-mode", choices=("skip", "openai"), default="skip")
    p.add_argument("--model", default="gpt-4o")
    p.add_argument("--temperature", type=float, default=0)
    p.add_argument("--judge-mode", choices=("off", "openai"), default="openai")
    p.add_argument("--judge-model", default="gpt-4.1-2025-04-14")
    p.add_argument("--judge-workers", type=int, default=4)
    p.add_argument("--judge-cache", type=Path, default=ev.DEFAULT_CACHE)
    a = p.parse_args()
    if a.retrieval not in MODES or a.chunking not in ("fixed", "recursive"):
        p.error("Only the four chunk-based retrievers and fixed/recursive chunking are allowed")
    if (a.qa_mode == "openai" or a.retrieval.startswith("text-embedding-")) and not os.environ.get("OPENAI_API_KEY"):
        p.error("OPENAI_API_KEY required")
    if a.qa_mode == "openai" and a.judge_mode == "openai" and a.model == a.judge_model:
        p.error("Answer and judge models must differ")
    settings = ev.retrieval_config(a)
    if a.chunking == "recursive":
        from importlib.metadata import version
        settings.update(splitter="langchain_text_splitters.RecursiveCharacterTextSplitter",
                        splitter_version=version("langchain-text-splitters"),
                        splitter_kwargs={"encoding_name": "cl100k_base",
                                         "strip_whitespace": False,
                                         "disallowed_special": [],
                                         "chunk_size": a.chunk_tokens,
                                         "chunk_overlap": a.chunk_overlap})
    tables, docs, digest, method, meta = load_frozen(a.dataset, a.serializations)
    out = a.out_dir
    out.mkdir(parents=True, exist_ok=False)
    config = {
        "scope": "common retrieval evaluation of complete frozen outputs, not paper-native RAG",
        "dataset_sha256": digest, "method": method, "serializer": meta,
        "serializer_manifest_sha256": sha_bytes((a.serializations.parent / "manifest.json").read_bytes()),
        "runner_sha256": sha_bytes(Path(__file__).read_bytes()),
        "retrieval_implementation_sha256": sha_bytes(Path(ev.__file__).read_bytes()),
        "judge_implementation_sha256": sha_bytes(Path(ev.__file__).with_name("ai_judge.py").read_bytes()),
        "retrieval_settings": settings, "model": a.model, "temperature": a.temperature,
        "qa_mode": a.qa_mode, "system_prompt": ev.SYSTEM,
        "ai_judge": ev.judge_settings(a.judge_model) if a.qa_mode == "openai" and a.judge_mode == "openai" else None,
        "complete": False,
    }
    ev.write_json(out / "manifest.json", config)
    engine = (RecursiveEngine(a) if a.chunking == "recursive" else ev.RetrievalEngine(a))
    index = engine.build(docs)
    if engine.embedding is not None:
        config["embedding_cache_model_identity"] = engine.embedding.prefix
    ev.write_json(out / "manifest.json", config)
    rrows, qrows = [], []
    with (out / "chunks.jsonl").open("x", encoding="utf-8") as f:
        for c in index.chunks:
            f.write(ev.jd(c) + "\n")
    with (out / "retrieval_contexts.jsonl").open("x", encoding="utf-8") as contexts, (out / "qa.jsonl").open("x", encoding="utf-8") as answers:
        for d in tables:
            tid = str(d["id"])
            for qi, qa in enumerate(d.get("qas", [])):
                q = str(qa["question"])
                gold = str(qa["answer"])
                ctx, rr = index.search(q, tid)
                rec = {"id": tid, "qid": qa.get("qid", qi), "question": q,
                       "method": method, "dataset": a.dataset.stem, **rr}
                rrows.append(rec)
                contexts.write(ev.jd({**rec, "context": ctx}) + "\n")
                contexts.flush()
                if a.qa_mode == "openai":
                    pred, usage, actual = ev.api_answer(a.model, a.temperature, ctx, q)
                    ans = {**rec, "cache_key": ev.sha(ev.jd([digest, method, tid, qi, a.model, a.temperature, ev.SYSTEM, ctx, q, gold])), "gold": gold, "prediction": pred,
                           "repeat": 0, "exact": ev.correct(pred, gold),
                           "numeric": ev.correct(pred, gold, True),
                           "actual_model": actual, "prompt_tokens": usage.get("prompt_tokens"),
                           "completion_tokens": usage.get("completion_tokens")}
                    answers.write(ev.jd(ans) + "\n")
                    answers.flush()
                    qrows.append(ans)
    expected = sum(len(t.get("qas", [])) for t in tables)
    if len(rrows) != expected or (a.qa_mode == "openai" and len(qrows) != expected):
        raise ValueError("Incomplete evaluation")
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    result = {
        "dataset": a.dataset.stem, "method": method, "tables": len(tables),
        "tokens": sum(len(enc.encode(doc["text"], disallowed_special=())) for doc in docs.values()),
        "indexed_chunks": len(index.chunks), "vector_bytes": index.index_bytes,
        "qa_n": len(qrows), "exact_match": sum(x["exact"] for x in qrows)/len(qrows) if qrows else None,
        "numeric_match": sum(x["numeric"] for x in qrows)/len(qrows) if qrows else None,
        **ev.retrieval_summary(rrows),
        **({"chunking": "recursive", "splitter_version": settings["splitter_version"]}
           if a.chunking == "recursive" else {}),
    }
    if qrows and a.judge_mode == "openai":
        judge = ev.Judge(a.judge_model, a.judge_cache, a.judge_workers)
        judged, stats = judge.score(qrows)
        result.update(stats)
        result.update(final_accuracy=stats["ai_accuracy"], final_metric="ai_accuracy")
        ev.write_judged(out / "qa_ai_judged.jsonl", judged)
    ev.write_json(out / "summary.json", [result])
    ev.write_csv(out / "summary.csv", [result])
    config["complete"] = True
    ev.write_json(out / "manifest.json", config)
    print(ev.jd(result), flush=True)


if __name__ == "__main__":
    main()
