#!/usr/bin/env python3
"""Audit a private TOMATE RAG archive and export aggregate-only evidence.

No question, source table, answer, prediction or retrieved context is exported.
Run from any directory with Python 3.10+ and the frozen paper dataset directory.
"""
import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import statistics
import tarfile
from pathlib import Path, PurePosixPath

DATASETS = ('hitab', 'realhitbench', 'wtq')
RETRIEVERS = ('bge-m3', 'bm25', 'qwen3-embedding-0.6b')
GENERATORS = ('gemma4:26b', 'gemma4:31b', 'qwen3:30b-a3b-instruct-2507-q4_K_M')
METHODS = ('tomate_json', 'tomate_text')
EXPECTED = set(itertools.product(RETRIEVERS, GENERATORS, DATASETS, METHODS))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def file_sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def need(ok, why):
    if not ok:
        raise ValueError(why)


def approx(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-8, abs_tol=1e-8)


def write_csv(p, rows):
    with p.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def audit(archive, datasets, out, historical):
    hashes, ref = {}, {}
    for ds in DATASETS:
        raw = (datasets / f'{ds}.json').read_bytes()
        hashes[ds] = sha(raw)
        tables = json.loads(raw)
        ref[ds] = {(str(t['id']), str(q['qid'])): (q['question'], q['answer'])
                   for t in tables for q in t['qas']}
    raw = (datasets / 'realhitbench_lookup34_ids.json').read_bytes()
    hashes['realhitbench_lookup34_ids'] = sha(raw)
    selection = {tuple(map(str, v)) for v in json.loads(raw)}
    ref['realhitbench'] = {k: v for k, v in ref['realhitbench'].items() if k in selection}
    need({k: len(v) for k, v in ref.items()} == {'hitab': 919, 'realhitbench': 34, 'wtq': 830}, 'Unexpected frozen question counts')

    markers, manifests, responses, context_hash, summaries = {}, {}, {}, {}, {}
    retrieval_markers = []
    seen = set()
    with tarfile.open(archive, 'r|gz') as tar:
        for member in tar:
            need(member.isfile(), f'Unexpected non-file member: {member.name}')
            path = PurePosixPath(member.name)
            need(not path.is_absolute() and '..' not in path.parts and member.name not in seen, 'Unsafe or duplicate member path')
            seen.add(member.name)
            kind = path.name
            if kind == 'failures.json':
                need(not json.load(tar.extractfile(member)), f'Nonempty failure list: {member.name}')
            if 'qa' not in path.parts:
                if kind == '_verified.json' and 'retrieval' in path.parts:
                    v = json.load(tar.extractfile(member))
                    need(v['qa_n'] == 0, 'Retrieval marker contains QA')
                    retrieval_markers.append(member.name)
                if kind == 'summary.csv' and path.parent.name == 'native_v4':
                    buf = tar.extractfile(member).read()
                    for row in csv.DictReader(io.StringIO(buf.decode('utf-8'))):
                        key = tuple(row[k] for k in ('retriever', 'generator', 'dataset', 'method'))
                        need(key not in summaries, f'Duplicate consolidated summary {key}')
                        summaries[key] = row
                continue
            qpos = path.parts.index('qa')
            group = '/'.join(path.parts[:qpos + 5])
            if kind == '_verified.json':
                buf = tar.extractfile(member).read()
                need(group not in markers, f'Duplicate QA marker {group}')
                markers[group] = (json.loads(buf), sha(buf))
            elif kind in ('manifest.json', 'qa.jsonl', 'retrieval_contexts.jsonl') and path.parent.name == 'evaluation':
                attempt = path.parent.parent.as_posix()
                buf = tar.extractfile(member).read()
                if kind == 'manifest.json':
                    manifests[attempt] = (json.loads(buf), sha(buf))
                elif kind == 'retrieval_contexts.jsonl':
                    context_hash[attempt] = (sha(buf), sum(bool(line.strip()) for line in buf.splitlines()))
                else:
                    rows = [json.loads(line) for line in buf.splitlines() if line.strip()]
                    ds = path.parts[qpos + 3]
                    method = path.parts[qpos + 4]
                    keys = [(str(r['id']), str(r['qid'])) for r in rows]
                    need(len(keys) == len(set(keys)) and set(keys) == set(ref[ds]), f'Question identity set mismatch {attempt}')
                    for k, r in zip(keys, rows):
                        need((r['question'], r['gold']) == ref[ds][k], f'Frozen question/reference mismatch {attempt} {k}')
                        need(r['dataset'] == ds and r['method'] == method and r['repeat'] == 0, f'Unexpected QA condition {attempt}')
                        need(all(type(r[k]) is bool for k in ('exact', 'numeric', 'retrieval_hit')), f'Missing binary score {attempt}')
                    responses[attempt] = {
                        'sha256': sha(buf), 'qa_n': len(rows), 'exact_correct': sum(r['exact'] for r in rows),
                        'numeric_correct': sum(r['numeric'] for r in rows), 'retrieval_hits': sum(r['retrieval_hit'] for r in rows),
                        'rr_sum': math.fsum(r['rr_at_k'] for r in rows), 'dcg_sum': math.fsum(r['first_hit_dcg'] for r in rows),
                        'context_tokens_sum': sum(r['context_tokens'] for r in rows),
                        'prompt_tokens_sum': sum(r['prompt_tokens'] for r in rows),
                        'completion_tokens_sum': sum(r['completion_tokens'] for r in rows),
                        'models': sorted({r['actual_model'] for r in rows})}
    need(len(markers) == len(EXPECTED), 'Incorrect QA marker count')
    need(set(summaries) == EXPECTED, 'Incorrect consolidated summary conditions')
    conditions, evidence = [], []
    for group, (v, marker_sha) in sorted(markers.items()):
        key = tuple(v[k] for k in ('retriever', 'generator', 'dataset', 'method'))
        retr, gen, ds, method = key
        need(key in EXPECTED, f'Unexpected condition {key}')
        matches = [p for p in responses if p.startswith(group + '/') and v['attempt'].endswith('/' + p)]
        need(len(matches) == 1, f'Cannot resolve verified attempt {group}: {matches}')
        attempt = matches[0]
        raw = responses[attempt]
        manifest, manifest_sha = manifests[attempt]
        context_sha, context_n = context_hash[attempt]
        need(manifest['complete'] and manifest['dataset_sha256'] == hashes[ds] and manifest['qa_selection_n'] == len(ref[ds]), f'Manifest mismatch: {key}')
        need(manifest['method'] == method and manifest['model'] == gen and manifest['qa_mode'] == 'openai', f'Manifest condition mismatch: {key}')
        need(manifest['temperature'] == 0 and manifest['ai_judge'] is None, f'Unexpected evaluation settings: {key}')
        if ds == 'realhitbench':
            need(manifest['lookup_ids_sha256'] == hashes['realhitbench_lookup34_ids'], 'RealHiTBench lookup identity mismatch')
        settings = manifest['retrieval_settings']
        need((settings['retrieval'], settings['chunking'], settings['chunk_tokens'], settings['chunk_overlap'], settings['top_k'], settings['context_budget']) == (retr, 'fixed', 512, 64, 5, 4096), f'Retrieval settings mismatch: {key}')
        serializer = manifest['serializer']
        need(serializer['library'] == 'tablextract' and serializer['version'] == '1.4.5' and serializer['complete'] and serializer['failed'] == 0 and serializer['serialized'] == 100, f'Unexpected serializer metadata: {key}')
        n = raw['qa_n']
        need(n == v['qa_n'] == v['retrieval_n'] == context_n and raw['models'] == [gen], f'Answer/context count or actual model mismatch: {key}')
        scores = {'exact_match': raw['exact_correct'] / n, 'numeric_match': raw['numeric_correct'] / n,
                  'recall_at_k': raw['retrieval_hits'] / n, 'mrr_at_k': raw['rr_sum'] / n,
                  'first_hit_discount_at_k': raw['dcg_sum'] / n, 'mean_context_tokens': raw['context_tokens_sum'] / n}
        for field, score in scores.items():
            need(approx(score, v[field]) and approx(score, summaries[key][field]), f'Score mismatch {key}: {field}')
        conditions.append(dict(retriever=retr, generator=gen, dataset=ds, method=method, qa_n=n,
                               exact_correct=raw['exact_correct'], numeric_correct=raw['numeric_correct'],
                               retrieval_hits=raw['retrieval_hits'], rr_sum=raw['rr_sum'], dcg_sum=raw['dcg_sum'],
                               context_tokens_sum=raw['context_tokens_sum'], prompt_tokens_sum=raw['prompt_tokens_sum'],
                               completion_tokens_sum=raw['completion_tokens_sum'], **scores))
        evidence.append(dict(retriever=retr, generator=gen, dataset=ds, method=method,
                             verified_path=group + '/_verified.json', verified_sha256=marker_sha,
                             qa_path=attempt + '/evaluation/qa.jsonl', qa_sha256=raw['sha256'],
                             manifest_sha256=manifest_sha, retrieval_context_sha256=context_sha,
                             source_dataset_sha256=manifest['dataset_sha256'], serializer_output_sha256=serializer['output_sha256'],
                             serializer_manifest_sha256=manifest['serializer_manifest_sha256'], runner_sha256=manifest['runner_sha256'],
                             retrieval_implementation_sha256=manifest['retrieval_implementation_sha256'],
                             judge_implementation_sha256=manifest['judge_implementation_sha256'],
                             tablextract_version=serializer['version'], serializer_options=serializer['options'],
                             chunk_tokenizer=settings['chunk_tokenizer']))
    need(len(conditions) == len({tuple(r[k] for k in ('retriever','generator','dataset','method')) for r in conditions}) == 54, 'Incomplete or duplicate QA condition grid')
    need(sum(r['qa_n'] for r in conditions) == 32094, 'Unexpected total logical QA count')
    conditions.sort(key=lambda r: (r['retriever'], r['generator'], r['dataset'], r['method']))
    aggregate = []
    for method in METHODS:
        rows = [r for r in conditions if r['method'] == method]
        n = sum(r['qa_n'] for r in rows)
        aggregate.append(dict(method=method,conditions=len(rows),responses=n,
                              exact_micro_pct=100*sum(r['exact_correct'] for r in rows)/n,
                              exact_dataset_macro_pct=100*statistics.mean(r['exact_match'] for r in rows),
                              numeric_micro_pct=100*sum(r['numeric_correct'] for r in rows)/n,
                              numeric_dataset_macro_pct=100*statistics.mean(r['numeric_match'] for r in rows),
                              recall_micro_pct=100*sum(r['retrieval_hits'] for r in rows)/n,
                              recall_dataset_macro_pct=100*statistics.mean(r['recall_at_k'] for r in rows),
                              mrr_micro=sum(r['rr_sum'] for r in rows)/n,
                              mrr_dataset_macro=statistics.mean(r['mrr_at_k'] for r in rows)))
    comparison = [dict(method=r['method'], conditions=r['conditions'], responses=r['responses'],
                       exact_micro_pct=r['exact_micro_pct'], exact_dataset_macro_pct=r['exact_dataset_macro_pct'],
                       source='TOMATE archived QA') for r in aggregate]
    if historical:
        old = list(csv.DictReader(historical.open(encoding='utf-8')))
        for method in ('proposed_compact', 'proposed_fullpath'):
            rows = [r for r in old if r['method'] == method]
            expected_keys = {(a,b.replace(':','_'),c) for a,b,c,_ in EXPECTED}
            need({(r['retriever'],r['generator'],r['dataset']) for r in rows} == expected_keys and len(rows) == 27, 'Historical comparison grid mismatch')
            need(all(int(r['responses']) == len(ref[r['dataset']]) for r in rows), 'Historical response counts mismatch')
            n = sum(int(r['responses']) for r in rows)
            comparison.append(dict(method=method,conditions=len(rows),responses=n,
                                   exact_micro_pct=100*sum(int(r['exact_correct']) for r in rows)/n,
                                   exact_dataset_macro_pct=100*statistics.mean(int(r['exact_correct'])/int(r['responses']) for r in rows),
                                   source='Historical H-ROTS V4 conditions'))
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out/'condition_counts.csv', conditions)
    write_csv(out/'aggregate.csv', aggregate)
    write_csv(out/'comparison_em.csv', comparison)
    report = dict(archive_name=archive.name, archive_sha256=file_sha(archive), archive_bytes=archive.stat().st_size,
                  archive_members=len(seen), qa_conditions=len(conditions), logical_qa_responses=sum(r['qa_n'] for r in conditions),
                  retrieval_only_verified_markers=len(retrieval_markers), frozen_dataset_hashes=hashes,
                  question_counts={k:len(v) for k,v in ref.items()},
                  evaluation_scope='common fixed-chunk RAG, not native TOMATE RAG; semantic judge off',
                  verification='Each QA row matched frozen question/reference identity exactly; raw QA counts and metrics matched verified and consolidated summaries.',
                  historical_comparison_sha256=file_sha(historical) if historical else None,
                  evidence=evidence)
    (out/'audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='evidence'},indent=2))
    print(json.dumps(aggregate,indent=2))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--dataset-dir',type=Path,required=True)
    p.add_argument('--out-dir',type=Path,required=True)
    p.add_argument('--historical-condition-counts',type=Path)
    a=p.parse_args()
    audit(a.archive,a.dataset_dir,a.out_dir,a.historical_condition_counts)
