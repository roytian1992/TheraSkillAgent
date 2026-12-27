"""Exhaustive alias routing and lookup tests, independent of paraphrase quality."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import time

from .retrieval.run import Case, prepare
from theraskill_agent.indexing.common import digest
from theraskill_agent.indexing.supervision.scope import select, understand
from theraskill_agent.indexing.supervision.search import open_corpus
from theraskill_agent.indexing.supervision_lookup import resolve_tags


def evaluate(index):
    from theraskill_agent.indexing import supervision_lookup
    from theraskill_agent.indexing.supervision import terms
    started = time.monotonic()
    corpus = open_corpus(index)
    aliases = {}
    for _, s in corpus.units:
        for z, forms in s['synonyms'].items():
            for a in forms:
                aliases[a] = z
    cases = []
    checks, groups, key_cases = Counter(), {}, {}
    for n, (form, zh) in enumerate(aliases.items()):
        lang = 'en' if form.isascii() else 'zh'
        opts, resolved = resolve_tags(corpus, {'tag': form})
        if len(resolved) != 1 or resolved[0]['zh'] != zh:
            raise AssertionError('Term not resolved: ' + form)
        scope = select(corpus, understand(form, filters=opts)['filters'])
        if not scope or scope != frozenset(i for i, (_, s) in enumerate(corpus.units) if zh in s['tags_zh']):
            raise AssertionError('Wrong scope: ' + form)
        checks[lang] += 1
        name = 'alias' + str(n)
        cases.append(Case(name, lang, form, ''))
        lookup = resolved[0]['canonical']
        key_cases.setdefault(lookup, Case('canonical' + str(n), lang, lookup, ''))
        groups[name] = (scope, lookup)
    raw, meta = prepare(corpus, cases)
    labels, label_meta = prepare(corpus, list(key_cases.values()))
    by_label = {c.query: signals for c, signals, reason in labels if not reason}
    counts = {}
    errors = []
    for c, signals, reason in raw:
        targets, label = groups[c.name]
        for method in ('body', 'dense_lexical', 'full', 'explicit_filter'):
            if method == 'explicit_filter':
                source = by_label.get(label)
                chosen = corpus.rank(source, 'full', scope=targets, limit=10) if source else []
            else:
                chosen = corpus.rank(signals, method, limit=10) if not reason else []
            rank = next((i + 1 for i, (p, *_) in enumerate(chosen) if p in targets), None)
            if method == 'explicit_filter' and (rank != 1 or any(p not in targets for p, *_ in chosen)):
                errors.append(c.name)
            for lang in ('both', c.lang):
                totals = counts.setdefault(method, {}).setdefault(lang, Counter())
                totals['total'] += 1
                for k in (1, 5, 10):
                    totals[f'hit@{k}'] += int(rank is not None and rank <= k)
                totals['empty'] += int(not chosen)
    return dict(index=corpus.manifest['index_id'], schema='supervision-alias-wiring-v1',
                purpose='Controlled vocabulary tests. Not a natural question benchmark.',
                hashes={x.name: digest(x) for x in
                        (Path(__file__), Path(supervision_lookup.__file__), Path(terms.__file__))},
                encoder=meta, label_encoder=label_meta, selectors=checks, results=counts,
                errors=errors, elapsed_seconds=round(time.monotonic() - started, 3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', required=True, type=Path)
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args()
    if args.report.exists():
        parser.error('Choose a new report path')
    result = evaluate(args.index)
    args.report.parent.mkdir(exist_ok=True, parents=True)
    with args.report.open('x') as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write('\n')
    print(result['results'])
    raise SystemExit(int(bool(result['errors'])))
