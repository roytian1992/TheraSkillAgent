"""Same tag, different task. Paired domain test using real BGE-M3 and M3 logits."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import time

from benchmarks.retrieval.run import SPLITS, load_split, records, fingerprint, gate, understand, canonical
from theraskill_agent.indexing import supervision_intent as policy
from theraskill_agent.indexing.common import read_json, write_json, identity, digest
from theraskill_agent.indexing.supervision import rerank
from theraskill_agent.indexing.supervision.search import open_corpus

HERE = Path(__file__).resolve().parent


def cases(corpus):
    tags = {s['code']: list(zip(s['tags_zh'], s['tags_en'])) for _, s in corpus.units}
    seen = {canonical(c.query) for part in SPLITS for c in load_split(part, corpus)}
    anchors = read_json(HERE / 'anchor_pairs.json')
    seen.update(canonical(s) for group in anchors.values() for texts in group for s in texts)
    rows = []
    for code, zh, en, left, right, a, b in records(HERE / 'cases.psv', 7):
        if (zh, en) not in tags[code]:
            raise ValueError(f'Unpaired label {code}')
        for lang, term, context, task in [('zh', zh, left, right), ('en', en, a, b)]:
            for purpose, q in [('context', context), ('task', task)]:
                key = canonical(q)
                if (canonical(term) not in key or key in seen or key in corpus.exact
                        or key in corpus.lexicon.lookup['tags']):
                    raise ValueError(f'Unmatched or reused text {code} {lang} {purpose}')
                seen.add(key)
                rows.append(dict(id=f'{code}.{lang}.{purpose}', group=code, lang=lang, tag=zh,
                                 purpose=purpose, query=q))
    if len(rows) != len({r['id'] for r in rows}):
        raise ValueError('Duplicate cases')
    return rows


def lock(corpus):
    files = [HERE / x for x in ('anchor_pairs.json', 'cases.psv', 'run.py')] + [Path(policy.__file__)]
    items = cases(corpus)
    spec = dict(version=policy.VERSION, minimum=policy.MINIMUM,
                hashes={p.name: digest(p) for p in files}, index=fingerprint(corpus)['sha256'],
                n=len(items), concepts=len(items)//4,
                purpose='Constructed diagnostic pairs. Development only.',
                criteria={'max_added_empty': 2, 'min_fraction_false_returns_removed': .5})
    return dict(spec=spec, sha256=identity(spec))


def metrics(trace, role):
    pos = [r for r in trace if r['purpose'] == 'context']
    neg = [r for r in trace if r['purpose'] == 'task']
    accepted = {r['id']: r[role] for r in trace}
    pair = sum(r['group'] in r[role][:5] and not accepted[r['group']+'.'+r['lang']+'.task'] for r in pos)
    return dict(context_n=len(pos), irrelevant_n=len(neg),
                hit1=sum(r['group'] in r[role][:1] for r in pos),
                hit5=sum(r['group'] in r[role][:5] for r in pos),
                empty_context=sum(not r[role] for r in pos), false_return=sum(bool(r[role]) for r in neg),
                both_correct5=pair)


def run(corpus, port, path, frozen):
    started = time.monotonic()
    initial = lock(corpus)
    if read_json(frozen) != initial:
        raise ValueError('Changed diagnostic protocol')
    path.mkdir(parents=True, exist_ok=False)
    data = cases(corpus)
    axis = policy.build_axis(corpus, read_json(HERE / 'anchor_pairs.json'))
    (path/'intent-axis.f32').write_bytes(axis.astype('<f4').tobytes())
    parsed = [understand(r['query']) for r in data]
    # Never send a gated request to a model.
    reasons = [gate(info) or ('needs_clarification' if info['needs_clarification']
               and not corpus.lexicon.match(info['normalized_query']) else None) for info in parsed]
    texts = [info['normalized_query'] for info, reason in zip(parsed, reasons) if not reason]
    vectors = iter(corpus.encode(texts))
    methods = ['fast', 'fast_context', 'reranked', 'reranked_context']
    trace = []
    pairs = 0
    for row, info, reason in zip(data, parsed, reasons, strict=True):
        text = info['normalized_query']
        row = {k: v for k, v in row.items() if k != 'query'}
        if reason:
            trace.append({**row, **{k: [] for k in methods}, 'gate': reason, 'margin': None})
            continue
        vector = next(vectors)
        sig = corpus.channels(text, vector)
        accepted, margin = policy.decision(axis, vector, sig)
        top = corpus.rank(sig, 'full', limit=10)
        cross, logits = rerank.apply(corpus, text, sig, top, port=port)
        pairs += len(logits)
        for method, hits in [('fast', top), ('reranked', cross)]:
            predicted = [corpus.units[i][1]['code'] for i, *_ in hits]
            row[method] = predicted
            row[method + '_context'] = predicted if accepted else []
        trace.append({**row, 'gate': None, 'margin': margin, 'score_pairs': len(logits),
                      'shared_tag_identified': any(t['zh'] == row['tag'] for t in sig.matched)})
        if len(trace) % 20 == 0:
            print('completed', len(trace), round(time.monotonic() - started, 2), flush=True)
    if lock(corpus) != initial:
        raise ValueError('Diagnostic protocol changed during scoring')
    record = path / 'traces.jsonl'
    with record.open('x') as f:
        for r in trace:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    scores = {method: {lang: metrics([r for r in trace if lang == 'both' or r['lang'] == lang], method)
                       for lang in ('both', 'zh', 'en')} for method in methods}
    raw, new = (scores[key]['both'] for key in ['reranked', 'reranked_context'])
    spec = initial['spec']['criteria']
    ok = (new['empty_context'] - raw['empty_context'] <= spec['max_added_empty'] and
          raw['false_return'] > 0 and
          new['false_return'] <= raw['false_return'] * (1 - spec['min_fraction_false_returns_removed']))
    report = dict(lock=initial, metrics=scores, test_criteria=ok, index=corpus.manifest['index_id'],
                  queries=len(trace), gated=dict(Counter(r['gate'] for r in trace if r['gate'])),
                  matched=sum(bool(r.get('shared_tag_identified')) for r in trace), views_scored=pairs,
                  source='live', trace_sha256=digest(record), axis_sha256=digest(path/'intent-axis.f32'),
                  seconds=round(time.monotonic() - started, 3))
    write_json(path/'metrics.json', report)
    print(json.dumps(dict(raw=raw, new=new, criterion_met=ok)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--lock', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--rerank-port', type=int)
    args = parser.parse_args()
    corpus = open_corpus(args.index)
    if args.output:
        if not args.rerank_port:
            parser.error('Provide the local reranker port')
        run(corpus, args.rerank_port, args.output, args.lock)
    else:
        data = lock(corpus)
        with args.lock.open('x') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
        print('locked', data['sha256'])
