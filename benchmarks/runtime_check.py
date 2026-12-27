"""Replay the bilingual development fixtures through the public search API.

Invoke as a dedicated process. Environment selectors change between sequential
requests. Every query calls the configured local models with no test cache.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import time

import numpy as np

from theraskill_agent.indexing import retrieve_index
from theraskill_agent.indexing import builder, supervision_lookup, supervision_intent, supervision_context
from theraskill_agent.indexing.common import digest, read_json, write_json
from theraskill_agent.indexing.supervision.search import open_corpus
from .retrieval.run import SEED, SPLITS, fingerprint, load_split

HERE = Path(__file__).resolve().parent
PROFILES = ('served', 'reranked', 'served_context', 'reranked_context')


def invoke(root, query, mode, port):
    if mode.startswith('reranked'):
        os.environ['THERASKILL_SUPERVISION_RERANK_PORT'] = str(port)
    else:
        os.environ.pop('THERASKILL_SUPERVISION_RERANK_PORT', None)
    os.environ['THERASKILL_SUPERVISION_CONTEXT'] = str(int(mode.endswith('_context')))
    tick = time.perf_counter()
    env = retrieve_index(root, query, limit=10, skill='therapy-response-reviewer')
    elapsed = time.perf_counter() - tick
    diag = env['diagnostics']
    codes = [h['code'] for h in env['matches']]
    if len(set(codes)) != len(codes) or env['count'] != len(codes):
        raise ValueError('Duplicate or miscounted results')
    return dict(top=codes, reason=diag['abstention'], seconds=round(elapsed, 6),
                pairs=diag['reranker']['pairs'], context=diag.get('context'),
                timing=diag['timings'], index=env['index_id'])


def measure(rows):
    group = [r for r in rows if r['expected']]
    def count(label, key):
        return sum(r['negative'] == label and (not key or r['top'] != []) for r in rows)

    def delays(field):
        values = [r['seconds'] if field == 'total' else r['timing'].get(field, 0.) for r in group]
        return {f'p{x}': round(float(np.percentile(values, x)) * 1000, 2) for x in (50, 95, 99)}

    return dict(n=len(rows), positive=len(group),
                hits={str(k): sum(r['expected'] in r['top'][:k] for r in group) for k in (1, 5, 10)},
                empty=sum(not r['top'] for r in group),
                negative={k: dict(n=count(k, False), false_return=count(k, True))
                          for k in ('outside_routine_scope', 'needs_clarification', 'no_match')},
                latency_ms={field: delays(field) for field in
                            ('total', 'embedding_seconds', 'reranking_seconds', 'context_seconds')},
                score_pairs=sum(r['pairs'] for r in rows))


def audit(rows, reference):
    """Top-10 differences are retained, including harmless tail tie changes."""
    keyed = {(r['case'], r['method']): r for r in rows}
    if len(keyed) != len(reference) * 2:
        raise ValueError('A runtime condition is missing')
    diff = []
    for key, old in reference.items():
        item = keyed[key]
        strict = keyed[(key[0], key[1] + '_context')]
        if old['top'] != item['top']:
            diff.append(dict(case=key[0], method=key[1], expected=old['top'], received=item['top'],
                             changed_top1=old['top'][:1] != item['top'][:1],
                             changed_hit5=(old['expected'] in old['top'][:5]) != (old['expected'] in item['top'][:5])))
        if strict['top'] != item['top'] and (strict['top'] or strict['reason'] != 'context_mismatch'):
            raise ValueError(f'The context switch changed ranking or added matches: {key!r}')
    return diff


def run(root, split, reference_dir, out, port):
    corpus = open_corpus(root)
    frozen = read_json(HERE / 'frozen/frozen-v1.json')
    ref = read_json(reference_dir / 'metrics.json')
    trace = reference_dir / 'by-query.jsonl'
    if (ref['split'] != split or ref['inputs'] != frozen['fingerprint'] or
            ref['inputs'] != fingerprint(corpus) or digest(trace) != ref['trace_sha256']):
        raise ValueError('Reference run or index has changed')
    with trace.open() as stream:
        expected = {(r['case'], r['method']): r for r in map(json.loads, stream)
                    if r['method'] in PROFILES[:2]}
    cases = load_split(split, corpus)
    if set(expected) != {(c.name, method) for c in cases for method in PROFILES[:2]}:
        raise ValueError('Both first-stage and reranked reference results are required')
    out.mkdir(parents=True, exist_ok=False)
    random.Random(SEED).shuffle(cases)
    start = time.monotonic()
    files = [Path(__file__), *(Path(m.__file__) for m in
             (builder, supervision_lookup, supervision_intent, supervision_context))]
    hashes = {f.name: digest(f) for f in files}
    records = []
    warmup = next(c for c in cases if c.primary and expected[c.name, 'reranked']['top'])
    for mode in PROFILES:
        invoke(root, warmup.query, mode, port)
    path = out / 'requests.jsonl'
    with path.open('x') as stream:
        for i, c in enumerate(cases):
            offset = i % len(PROFILES)
            for method in PROFILES[offset:] + PROFILES[:offset]:
                record = dict(case=c.name, method=method, expected=c.primary, negative=c.refusal,
                              **invoke(root, c.query, method, port))
                if record['index'] != ref['inputs']['index_id']:
                    raise ValueError('Index switched during runtime check')
                records.append(record)
                stream.write(json.dumps(record, ensure_ascii=False) + '\n')
                stream.flush()
            if (i + 1) % 20 == 0:
                print('completed', i + 1, 'of', len(cases), 'in', round(time.monotonic() - start, 2), flush=True)
    differences = audit(records, expected)
    measures = {m: measure([r for r in records if r['method'] == m]) for m in PROFILES}
    if hashes != {f.name: digest(f) for f in files} or ref['inputs'] != fingerprint(corpus):
        raise ValueError('Runtime or protocol changed during the test')
    report = dict(schema='theraskill.runtime-replay.v1', split=split, index=corpus.manifest['index_id'],
                  hashes=hashes, frozen=ref['inputs']['sha256'], reference_sha256=ref['trace_sha256'],
                  requests=len(records), warmup=len(PROFILES), case_order_seed=SEED, concurrency=1,
                  corpus_warm=True, live_requests=True, latency_denominator='all positives, including empty results',
                  trace_sha256=digest(path), measures=measures, top10_differences=differences,
                  reasons=dict(Counter(r['reason'] for r in records if r['reason'])),
                  elapsed_seconds=round(time.monotonic() - start, 3))
    write_json(out / 'metrics.json', report)
    print('requests', len(records), 'different sequences', len(differences), flush=True)
    for k, v in measures.items():
        print(k, v['hits'], v['latency_ms']['total'])
    return 1 if any(d['changed_top1'] or d['changed_hit5'] for d in differences) else 0


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--split', choices=SPLITS, required=True)
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--rerank-port', type=int, required=True)
    opts = p.parse_args()
    raise SystemExit(run(opts.index, opts.split, opts.reference, opts.output, opts.rerank_port))
