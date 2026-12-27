"""Exhaustive index wiring tests. These are deliberately separate from ranked QA."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import time

from theraskill_agent.indexing.common import write_json
from theraskill_agent.indexing.supervision.scope import select
from theraskill_agent.indexing.supervision.search import open_corpus
from .run import Case, prepare


def run(corpus, cache=None):
    started = time.monotonic()
    lex = corpus.lexicon
    cases, expected = [], []
    failures = []
    totals, errors = Counter(), Counter()

    def check(kind, key, ok, detail=None):
        totals[kind] += 1
        if not ok:
            errors[kind] += 1
            failures.append(dict(test=kind, key=key, detail=detail))

    for zh, en in lex.names.items():
        a = select(corpus, {'tags_zh': [zh]})
        b = select(corpus, {'tags_en': [en]})
        truth = frozenset(i for i, (_, s) in enumerate(corpus.units) if zh in s['tags_zh'])
        check('selector_equivalence', zh, a == b == truth and len(a) > 0)
        check('normalized_filter', en, select(corpus, {'tags': [en.upper().replace(' ', '-')]}) == truth)
        for value, lang in [(zh, 'zh'), (en, 'en')]:
            cases.append(Case('tag_'+lang, lang, value, '-'))
            expected.append(a)
    n = len(corpus.units)
    for i, (row, s) in enumerate(corpus.units):
        for alias, aliases in s['synonyms'].items():
            if min(lex.parents[alias]) == i:
                for form in aliases:
                    matches = lex.match(form)
                    check('aliases', form, len(matches) == 1 and matches[0]['zh'] == alias and matches[0]['exact'])
        check('tags_all', s['code'], i in select(corpus, {'tags_all': s['tags_en']}))
        check('area', s['code'], i in select(corpus, {'area': [s['area_zh']]}))
        for link in s['skill_links']:
            key, step = link['id'], link['step']
            check('skill_step', s['code'], i in select(corpus, {'skill_step': [f'{key}.{step}']})
                  and i in corpus.links[key, step] and link['automatic_activation'] is False)
        for kind, text in [('title', row['canonical_label']), ('description', s['search_en'])]:
            cases.append(Case(kind, 'en' if kind == 'description' else 'zh', text, s['code']))
            expected.append({i})
        for e in s['situations']:
            cases.append(Case('situation', 'zh', e['query'], s['code']))
            expected.append({i})
    print('integrity encoder calls for', len(cases), 'keys', flush=True)
    prepared, metadata = prepare(corpus, cases, cache)
    for (case, signals, reason), relevant in zip(prepared, expected, strict=True):
        key = case.query if case.name.startswith('tag') else case.primary
        if reason:
            check(case.name, key, False, reason)
            continue
        hits = corpus.rank(signals, 'full', limit=10)
        top = [i for i, *_ in hits]
        check(case.name, key, bool(top and top[0] in relevant),
              [corpus.units[i][1]['code'] for i in top[:3]])
        check('unique_parents', key, len(top) == len(set(top)))
    check('no_restricted', 'Q17 O3', not select(corpus, {'code': ['O3', 'Q17']}))
    check('no_unknown', 'unregistered', not select(corpus, {'tags': ['unregistered tag name']}))
    check('no_untagged', 'all', all(s['tags_en'] and s['tags_zh'] for _, s in corpus.units))
    return dict(index=corpus.manifest['index_id'], principles=n, checks=totals, errors=errors, failures=failures,
                seconds=time.monotonic()-started, encoder=metadata)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--cache', type=Path)
    args = parser.parse_args()
    result = run(open_corpus(args.index), args.cache)
    write_json(args.report, result)
    print({k: v for k, v in result.items() if k != 'failures'})
    raise SystemExit(int(bool(result['errors'])))
