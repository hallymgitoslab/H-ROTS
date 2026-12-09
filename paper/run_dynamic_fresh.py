import sys
import json
import subprocess
import warnings
from pathlib import Path
from collections import Counter

import run_ablation_extended as ext

n = ext.native
ROOT = ext.ROOT
OUT = ROOT / "paper/rs/dynamic_fresh_v1"
SRC = OUT / "source"

n.WORK = OUT / "work"

VAR = "no_dynamic_body_context"

METHODS = (
    "proposed_compact",
    "proposed_fullpath",
    VAR + "__proposed_compact",
    VAR + "__proposed_fullpath",
)

COUNTS = {
    "wtq": 830,
    "hitab": 919,
    "realhitbench": 235,
}

def prepare():
    sys.path.insert(0, str(ROOT))

    from bs4 import MarkupResemblesLocatorWarning

    warnings.filterwarnings(
        "ignore",
        category=MarkupResemblesLocatorWarning
    )

    ext.generate()

    control = n.loadmod(
        ROOT / "html_table.py",
        "fresh_control"
    )

    variant = n.loadmod(
        ROOT / "paper/variants" / (VAR + ".py"),
        "fresh_variant"
    )

    summary = []

    for ds in n.DS:
        dp = ROOT / "dataset" / (ds + ".json")
        data = n.read(dp)

        assert len(data) == 100
        assert len({str(t["id"]) for t in data}) == 100
        assert sum(len(t.get("qas", [])) for t in data) == COUNTS[ds]

        dd = SRC / "preprocessed" / ds

        manifest = {
            "schema": "upstream-only-serialization-v1",
            "stage": "serialization_only",
            "dataset_path": str(dp),
            "dataset_sha256": n.digest(dp),
            "requested_tables": 100,
            "runner_sha256": n.digest(Path(__file__)),
            "complete": True,
            "methods": {},
        }

        for method in METHODS:
            ablated = method.startswith(VAR)
            parser = variant if ablated else control

            mode = (
                "compact"
                if method.endswith("compact")
                else "fullpath"
            )

            rows = []
            changed = 0

            for t in data:
                h = t["html"]

                text = parser.html_table_to_multiline_text(
                    h, mode=mode
                )

                assert isinstance(text, str)
                assert text.strip()

                if ablated:
                    base = control.html_table_to_multiline_text(
                        h, mode=mode
                    )
                    changed += int(text != base)

                hh = n.sha(text)

                rows.append({
                    "id": str(t["id"]),
                    "text": text,
                    "parts": [text],
                    "html_sha256": n.sha(h),
                    "text_sha256": hh,
                    "part_sha256": [hh],
                    "upstream_stats": {},
                })

            path = dd / method / "serializations.jsonl"

            raw = "".join(
                json.dumps(r, ensure_ascii=False) + "\n"
                for r in rows
            ).encode()

            n.put(path, raw)

            meta = {
                "requested": 100,
                "serialized": 100,
                "failed": 0,
                "complete": True,
                "output": method + "/serializations.jsonl",
                "output_sha256": n.digest(path),
                "render_modes": {},
                "changed_vs_control": changed,
            }

            manifest["methods"][method] = meta

            summary.append({
                **meta,
                "dataset": ds,
                "method": method,
                "serialization_path": str(path.parent),
            })

            print(
                "[SERIALIZED]", ds, method,
                "changed=", changed,
                flush=True
            )

        n.put(dd / "manifest.json", n.js(manifest))

    n.put(
        SRC / "preprocessed/summary.json",
        n.js(summary)
    )

    runner = n.patched_runner(
        n.RUN.read_text(),
        "gemma4:26b",
        METHODS
    )

    n.put(
        OUT / "runner.py",
        runner.encode()
    )

    print("[BM25 PREPARATION]", flush=True)

    n.bm25(SRC, summary)

    print("[PREPARE COMPLETE]", flush=True)


def run():
    assert (OUT / "runner.py").is_file()

    cmd = [
        sys.executable,
        str(OUT / "runner.py"),
        "--root", str(ROOT),
        "--source", str(SRC),
        "--out", str(OUT / "native_v4"),
        "--python", sys.executable,
        "--ctx", "8192",
        "--maxout", "256",
        "--batch", "16",
        "--cache-kind", "file",
        "--kv-type", "f16",
        "--port-base", "11535",
        "--phase", "all",
    ]

    import os

    revision = os.environ.get("BGE_REVISION")

    if not revision:
        raise RuntimeError("Set BGE_REVISION first")

    cmd += ["--revision", revision]

    n.put(
        OUT / "launch.json",
        n.js({
            "command": cmd,
            "parser_sha256": n.digest(ROOT / "html_table.py"),
            "bge_revision": revision,
            "ollama_version": subprocess.check_output(
                ["ollama", "--version"], text=True
            ).strip(),
            "models": subprocess.check_output(
                ["ollama", "list"], text=True
            ),
            "historical_control_verified": False,
        })
    )

    subprocess.run(cmd, cwd=ROOT, check=True)


def report():
    import ablation_extended_report as rep

    rep.OUT = OUT

    rows = []
    conditions = Counter()

    flags = sorted(
        (OUT / "native_v4").glob(
            "qa/*/*/*/*/_verified.json"
        )
    )

    for flag in flags:
        meta = n.read(flag)

        ret = flag.parts[-5]
        ds = flag.parts[-3]
        method = flag.parts[-2]

        assert method in METHODS

        ablated = method.startswith(VAR)

        m = method.split("__")[-1]
        v = VAR if ablated else "control"

        qa = n.jsonl(
            Path(meta["attempt"]) / "evaluation/qa.jsonl"
        )

        expected = {
            "wtq": 830,
            "hitab": 919,
            "realhitbench": 34,
        }[ds]

        assert len(qa) == expected

        conditions[v, ds, ret, m] += 1

        for raw in qa:
            r = rep.norm(raw, ret, m, v)
            r["review_id"] = rep.label_id(r)
            rows.append(r)

    assert len(rows) == 14264
    assert len(conditions) == 24
    assert all(x == 1 for x in conditions.values())

    base = {
        rep.key(r): r for r in rows
        if r["variant"] == "control"
    }

    alt = {
        rep.key(r): r for r in rows
        if r["variant"] != "control"
    }

    assert len(base) == len(alt) == 7132
    assert set(base) == set(alt)

    for k in base:
        assert base[k]["question"] == alt[k]["question"]
        assert base[k]["gold"] == alt[k]["gold"]

    labels = {
        r["review_id"]: {
            "review_id": r["review_id"],
            **{k: r[k] for k in rep.FIELDS},
            "verdict": "",
            "reason": "",
        }
        for r in rows
    }

    n.put(
        OUT / "responses.jsonl",
        "".join(
            json.dumps(r, ensure_ascii=False) + "\n"
            for r in rows
        ).encode()
    )

    n.put(
        OUT / "semantic_review_blank.csv",
        rep.as_csv([labels[k] for k in sorted(labels)])
    )

    rep.analyze(rows, None, 20000, 20261129)

    print("[REPORT COMPLETE]", flush=True)


if __name__ == "__main__":
    {
        "prepare": prepare,
        "run": run,
        "report": report,
    }[sys.argv[1]]()
