#!/usr/bin/env python3
"""Run the author's unmodified HtmlRAG pipeline on already-retrieved HTML.

This is query-dependent pruning, not a corpus serializer. No gold table
selection or custom block tree is supplied by this wrapper.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

COMMIT = "93de4a63e1a82d7d6dabf27b0ec23ecd596f3c27"
BLOB = "0ac0842b7e2217302ddacadaeed7523ec41ba1b5"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--htmlrag-root", type=Path, required=True)
    p.add_argument("--htmlrag-python", type=Path, required=True)
    p.add_argument("--retrieved-html", type=Path, required=True)
    p.add_argument("--question", required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    # README example values; local immutable model snapshots are preferable.
    p.add_argument("--embed-model", default="BAAI/bge-large-en")
    p.add_argument("--gen-model", default="zstanjj/HTML-Pruner-Phi-3.8B")
    p.add_argument("--chat-tokenizer-name", default="meta-llama/Llama-3.1-70B-Instruct")
    a = p.parse_args()
    root = a.htmlrag_root.resolve()
    commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if commit != COMMIT:
        raise ValueError("Wrong HtmlRAG checkout")
    if subprocess.check_output(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"], text=True).strip():
        raise ValueError("Tracked HtmlRAG source modified")
    script = root / "html4rag/run_htmlrag_pipeline.py"
    b = script.read_bytes()
    if hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest() != BLOB:
        raise ValueError("Wrong author pipeline script")
    html = a.retrieved_html.resolve()
    python = a.htmlrag_python.resolve()
    out = a.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    args = [str(python), str(script), "--html_file", str(html), "--question", a.question,
            "--lang", "en", "--embed_model", a.embed_model,
            "--gen_model", a.gen_model, "--chat_tokenizer_name", a.chat_tokenizer_name,
            "--max_node_words_embed", "256", "--max_context_window_embed", "4096",
            "--max_node_words_gen", "128", "--max_context_window_gen", "2048"]
    manifest = {
        "scope": "author demonstration pipeline on externally retrieved HTML; not original paper benchmark",
        "author_commit": COMMIT, "script_sha256": hashlib.sha256(b).hexdigest(),
        "input_sha256": hashlib.sha256(html.read_bytes()).hexdigest(),
        "command": args, "complete": False,
        "environment": subprocess.check_output([str(python), "-m", "pip", "freeze", "--all"], text=True),
    }
    def save():
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    save()
    with (out / "author_stdout.txt").open("w", encoding="utf-8") as stdout, (out / "author_stderr.txt").open("w", encoding="utf-8") as stderr:
        result = subprocess.run(args, cwd=root, stdout=stdout, stderr=stderr)
    manifest["returncode"] = result.returncode
    manifest["complete"] = result.returncode == 0
    save()
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
