"""Optional, masked bilingual relevance audit. No model calls or pre-filled scores.

Pool the top three of four variants, deduplicate per query and independently
shuffle each sheet. The mapping belongs with the coordinator. Use two
independent assessments. All disagreements require explicit adjudication.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import random
from statistics import fmean

from theraskill_agent.indexing.common import digest, identity, read_json, write_json
from theraskill_agent.indexing.supervision.search import open_corpus
from .report import checked_rows, csv_report, sheet_value
from .retrieval.run import SEED

METHODS = ('body', 'dense_lexical', 'served', 'reranked')
FIELDS = ('item', 'question', 'title', 'principle', 'grade', 'comment')
CONTENT = FIELDS[:4]
VERSION = 'supervision-pool-v1'


def draw(cases, per_area, seed):
    """Pick concepts within each area independently of rank. Always include both languages."""
    groups = defaultdict(set)
    for case in cases.values():
        if case.primary:
            groups[case.area].add(case.group)
    rng = random.Random(seed)
    selected = set()
    for area in sorted(groups):
        choices = sorted(groups[area])
        selected.update(rng.sample(choices, min(len(choices), per_area)))
    subset = [c for c in cases.values() if c.primary and c.group in selected]
    if len(subset) != 2 * len(selected):
        raise ValueError('Expected a complete bilingual pair for every concept')
    return subset


def materialize(cases, keyed, units, seed):
    # No target, rank, evidence source, tag, skill, raw case ID or model score
    # is visible to the person rating a pair.
    forms, refs, tasks = {}, {}, {}
    for c in cases:
        order = {m: keyed[m][c.name]['top'][:3] for m in METHODS}
        refs[c.name] = dict(area=c.area, language=c.lang, group=c.group, methods=order)
        for code in sorted({k for v in order.values() for k in v}):
            unit = units[code]
            title = unit['canonical_label']
            body = unit['retrieval_text'].removeprefix(title).strip()
            tasks[c.name + '/' + code] = dict(question=c.query, title=title, principle=body,
                                              grade='', comment='')
    if not tasks:
        raise ValueError('The four variants returned no material')
    for j, key in enumerate(('A', 'B', 'C')):
        rng = random.Random(seed + 101 * (j + 1))
        streams = sorted(refs)
        rng.shuffle(streams)
        rows = {}
        for name in streams:
            ids = [k for k in sorted(tasks) if k.startswith(name + '/')]
            rng.shuffle(ids)
            for rid in ids:
                token = key + f'{rng.getrandbits(72):018x}'
                if token in rows:
                    raise ValueError('Repeated item identifier')
                rows[token] = {'link': rid, 'record': {'item': token, **tasks[rid]}}
        forms[key] = rows
    return refs, forms


def prepare(index, source, out, per_area=1, seed=SEED):
    if per_area < 1:
        raise ValueError('per_area must be positive')
    corpus = open_corpus(index)
    ref, cases, keyed = checked_rows(corpus, source)
    if not set(METHODS) <= keyed.keys():
        raise ValueError('This audit needs the full reference comparison')
    selected = draw(cases, per_area, seed)
    refs, forms = materialize(selected, keyed, {s['code']: r for r, s in corpus.units}, seed)
    info = dict(schema=VERSION, seed=seed, split=ref['split'], source_sha256=ref['trace_sha256'],
                index_id=ref['inputs']['index_id'], methods=METHODS, depth=3,
                areas=len({c.area for c in selected}), concepts=len(selected) // 2,
                questions=len(selected), items_per_assessor=len(forms['A']), per_area=per_area,
                labels_collected=0, status='blank forms, software pilot only')
    out.mkdir(parents=True, exist_ok=False)
    for key in ('A', 'B'):
        csv_report(out / f'assessor-{key}.csv', (item['record'] for item in forms[key].values()), FIELDS)
    payload = dict(info=info, queries=refs, forms=forms)
    write_json(out / 'coordinator.json', dict(payload=payload, sha256=identity(payload)))
    write_json(out / 'plan.json', info)
    print(json.dumps(info))


def read_sheet(path, spec):
    grades = {}
    with path.open(encoding='utf-8-sig', newline='') as text:
        sheet = csv.DictReader(text)
        if tuple(sheet.fieldnames or ()) != FIELDS:
            raise ValueError('Retain the original sheet header')
        for row in sheet:
            token = row['item']
            if token not in spec or None in row:
                raise ValueError(f'Unexpected task {token!r}')
            task = spec[token]
            link = task['link']
            if link in grades:
                raise ValueError(f'Repeated task {token}')
            if any(row[k] != sheet_value(task['record'][k]) for k in CONTENT):
                raise ValueError(f'Question or candidate changed in {token}')
            value = (row['grade'] or '').strip()
            if value not in ('0', '1', '2'):
                raise ValueError(f'{token} requires an explicit grade of 0, 1 or 2')
            grades[link] = int(value)
    if len(grades) != len(spec):
        raise ValueError(f'Incomplete sheet, expected {len(spec)} distinct judgments')
    return grades


def agreement(a, b):
    if not a or set(a) != set(b):
        raise ValueError('Expected two complete aligned sheets')
    cell = [[0] * 3 for _ in range(3)]
    for key in a:
        cell[a[key]][b[key]] += 1
    n = len(a)
    size_x = [sum(r) for r in cell]
    size_y = [sum(col) for col in zip(*cell)]
    observed = sum((i - j) ** 2 * cell[i][j] for i in range(3) for j in range(3)) / n
    expected = sum((i - j) ** 2 * size_x[i] * size_y[j] for i in range(3) for j in range(3)) / (n * n)
    return dict(n=n, matrix=cell, exact=sum(cell[i][i] for i in range(3)) / n,
                quadratic_kappa=(1 - observed / expected) if expected else None)


def pooled_metrics(queries, labels):
    """Each metric gives equal weight to each question in the stratified sample.

    Unknown responses are never imputed. Empty lists get zero. nDCG is
    relative to the observed pool only, with gains 0, 1 and 3.
    """
    def dcg(grades):
        return sum((2 ** grade - 1) / math.log2(rank + 2) for rank, grade in enumerate(grades[:3]))

    result = {}
    for method in METHODS:
        vals = []
        for name, info in queries.items():
            orders = info['methods']
            pool = {code for order in orders.values() for code in order}
            truth = {code: labels[name + '/' + code] for code in pool}
            grades = [truth[code] for code in orders[method]]
            ideal = dcg(sorted(truth.values(), reverse=True))
            vals.append(dict(usable_first=int(grades[:1] == [2]), usable_top3=int(2 in grades),
                             pooled_ndcg3=dcg(grades) / ideal if ideal else 0.,
                             nonempty=int(bool(grades)), pool_with_direct=int(2 in truth.values())))
        result[method] = dict(questions=len(vals), **{k: fmean(x[k] for x in vals) for k in vals[0]})
    return result


def resolve(pool, a_file, b_file, out, decisions=None):
    doc = read_json(pool / 'coordinator.json')
    cfg = doc['payload']
    if identity(cfg) != doc['sha256'] or cfg['info']['schema'] != VERSION:
        raise ValueError('Invalid audit key')
    forms = cfg['forms']
    left, right = read_sheet(a_file, forms['A']), read_sheet(b_file, forms['B'])
    pre = agreement(left, right)
    unresolved = {k: v for k, v in forms['C'].items() if left[v['link']] != right[v['link']]}
    results = dict(provenance=cfg['info'], sheet_hashes=[digest(a_file), digest(b_file)],
                   before_adjudication=pre, disagreements=len(unresolved), coordinator_hash=doc['sha256'])
    if not decisions and unresolved:
        out.mkdir(parents=True, exist_ok=False)
        csv_report(out / 'adjudicate.csv', (v['record'] for v in unresolved.values()), FIELDS)
        write_json(out / 'agreement.json', {**results, 'status': 'adjudication_required'})
        print('Disagreements to adjudicate:', len(unresolved))
        return
    final = dict(left)
    if decisions:
        final.update(read_sheet(decisions, unresolved))
        results['adjudication_sha256'] = digest(decisions)
    results.update(status='resolved', pooled_grades=len(final), measures=pooled_metrics(cfg['queries'], final))
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / 'resolved-grades.json', final)
    write_json(out / 'metrics.json', results)
    print('Resolved', len(final), 'items')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_subparsers(dest='action', required=True)
    make = actions.add_parser('prepare')
    make.add_argument('--source', type=Path, required=True)
    make.add_argument('--index', type=Path, required=True)
    make.add_argument('--output', type=Path, required=True)
    make.add_argument('--per-area', type=int, default=1)
    make.add_argument('--seed', type=int, default=SEED)
    assess = actions.add_parser('resolve')
    for arg in ('pool', 'a', 'b', 'output'):
        assess.add_argument('--' + arg, type=Path, required=True)
    assess.add_argument('--decisions', type=Path)
    args = p.parse_args()
    if args.action == 'prepare':
        prepare(args.index, args.source, args.output, args.per_area, args.seed)
    else:
        resolve(args.pool, args.a, args.b, args.output, args.decisions)


if __name__ == '__main__':
    main()
