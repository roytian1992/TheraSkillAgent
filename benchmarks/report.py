"""Validate recorded traces and produce error lists, stratified tag comparisons and workload summaries."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path

from theraskill_agent.indexing.common import digest, read_json, write_json
from theraskill_agent.indexing.supervision.search import open_corpus
from .retrieval.run import fingerprint, load_split, paired, summarize, SPLITS


def trace(path, checksum):
    """Accept either the original or a losslessly compressed trace."""
    import hashlib

    raw = path.read_bytes() if path.is_file() else gzip.decompress(Path(str(path) + '.gz').read_bytes())
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError(f'Invalid trace checksum for {path.name}')
    return [json.loads(row) for row in raw.splitlines()]


def checked_rows(corpus, folder):
    data = read_json(folder / 'metrics.json')
    if data['inputs'] != fingerprint(corpus) or data['split'] not in SPLITS:
        raise ValueError('This report requires an unchanged source and matching evaluation corpus')
    cases = {c.name: c for c in load_split(data['split'], corpus)}
    rows = trace(folder / 'by-query.jsonl', data['trace_sha256'])
    keyed = defaultdict(dict)
    for r in rows:
        c = cases[r['case']]
        m = r['method']
        if (c.name in keyed[m] or c.primary != r['expected'] or c.group != r['group'] or
                c.refusal != r['expected_gate'] or c.lang != r['language']):
            raise ValueError(f'Invalid case alignment for {c.name!r}')
        codes = r['top']
        rank = codes.index(c.primary) + 1 if c.primary in codes else 0
        if (rank != r['rank'] or r['abstained'] != (not codes) or len(set(codes)) != len(codes)
                or len(codes) > 10 or r['rr'] != (1 / rank if rank else 0)):
            raise ValueError(f'Rank information disagrees with {c.name!r}')
        keyed[m][c.name] = r
    if keyed.keys() != data['measures'].keys():
        raise ValueError('Missing or unexpected methods')
    for m, column in keyed.items():
        if column.keys() != cases.keys():
            raise ValueError(f'Missing cases in {m}')
        report = json.loads(json.dumps(summarize(list(column.values()))))
        if report != data['measures'][m]['overall']:
            raise ValueError(f'Trace does not match the summary in {m}')
    return data, cases, keyed


def tag_effect(keyed, a, b):
    by_label = defaultdict(list)
    for name, row in keyed[b].items():
        if not row['expected']:
            continue
        for label in ('all', row['language'], 'matched' if row['tag_matches'] else 'unmatched'):
            by_label[label].append(name)
    result = {}
    for label, ids in by_label.items():
        rows = [keyed[method][n] for method in (a, b) for n in ids]
        def first(method, n):
            return keyed[method][n]['rank'] == 1
        result[label] = dict(
            before_top1=sum(first(a, n) for n in ids), after_top1=sum(first(b, n) for n in ids),
            promoted=[n for n in ids if first(b, n) and not first(a, n)],
            demoted=[n for n in ids if first(a, n) and not first(b, n)],
            intervals=paired(rows, a, b))
    return result


def sheet_value(v):
    if isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + v
    return v


def csv_report(path, rows, fields):
    """Use spreadsheet-safe values for the hand-authored benchmark."""
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        stream = csv.DictWriter(f, fieldnames=fields)
        stream.writeheader()
        for row in rows:
            stream.writerow({k: sheet_value(row[k]) for k in fields})


def problem(row, full):
    if not row['expected']:
        return 'unexpected_result' if row['top'] else ''
    if row['rank'] == 1:
        return ''
    if row['abstained']:
        return 'positive_withheld'
    if row['foil_top']:
        return 'contrast_first'
    if row['valid_top']:
        return 'secondary_first'
    if row['rank'] == 0:
        return 'below_filter' if full['rank'] else 'outside_candidate_10'
    return 'rank_2_to_5' if row['rank'] <= 5 else 'rank_6_to_10'


def generate(root, source, output, replay=None):
    corpus = open_corpus(root)
    data, cases, keyed = checked_rows(corpus, source)
    labels = {s['code']: row['canonical_label'] for row, s in corpus.units}
    modes = [m for m in ('served', 'reranked') if m in keyed]
    if not modes:
        raise ValueError('Missing live ranking condition')
    primary = modes[-1]
    info = dict(split=data['split'], index=data['inputs']['index_id'], fingerprint=data['inputs']['sha256'],
                trace_sha256=data['trace_sha256'], methods=len(keyed), tests=len(cases),
                tags_unthresholded=tag_effect(keyed, 'dense_lexical', 'full'))
    if 'reranked' in modes:
        info['tags_reranked'] = tag_effect(keyed, 'reranked_no_tags', 'reranked')
    strict = {}
    if replay:
        rec = read_json(replay / 'metrics.json')
        if (rec['reference_sha256'] != info['trace_sha256'] or rec['split'] != data['split']
                or rec['index'] != info['index']):
            raise ValueError('Inconsistent runtime reference')
        runtime = trace(replay / 'requests.jsonl', rec['trace_sha256'])
        strict = {r['case']: r for r in runtime if r['method'] == primary + '_context'}
        if strict.keys() != cases.keys():
            raise ValueError('Missing runtime requests')
        changed = [k for k in cases if strict[k]['top'] != keyed[primary][k]['top']]
        info['strict_diagnostic'] = dict(
            lost_positive=[k for k in changed if cases[k].primary and not strict[k]['top']],
            removed_false_returns=[k for k in changed if not cases[k].primary and not strict[k]['top']],
            remaining_false_returns=[k for k, c in cases.items() if not c.primary and strict[k]['top']],
            differences=rec['top10_differences'], requests_sha256=rec['trace_sha256'])
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for name, c in cases.items():
        fast, final, full = [keyed[k][name] for k in ('served', primary, 'full')]
        tag_delta = ''
        if 'reranked_no_tags' in keyed and c.primary:
            before = keyed['reranked_no_tags'][name]['rank']
            tag_delta = int(final['rank'] == 1) - int(before == 1)
        first = next(iter(final['top']), '')
        rows.append(dict(
            id=name, group=c.group, language=c.lang, area=c.area, query=c.query, target=c.primary,
            expected_title=labels.get(c.primary, ''), scope=c.refusal, observed=first,
            observed_title=labels.get(first, ''), issue=problem(final, full), gate=final['reason'],
            rank_body=keyed['body'][name]['rank'], rank_hybrid_before_gate=full['rank'],
            rank_fast=fast['rank'], rank_final=final['rank'], first5=' '.join(final['top'][:5]),
            matched_tags=' · '.join(final['tag_matches']), tags_change_hit1=tag_delta,
            accepted_others=' '.join(c.secondary), contrasts=' '.join(c.foils),
            strict_suppressed=bool(final['top'] and not strict[name]['top']) if strict else '',
        ))
    all_fields = list(rows[0])
    csv_report(output / 'all.csv', rows, all_fields)
    wrong = [r for r in rows if r['issue']]
    info['primary'] = primary
    info['failure_counts'] = dict(Counter(r['issue'] for r in wrong))
    info['strict_additional_positive_losses'] = sum(bool(r['strict_suppressed'] and r['target']) for r in rows)
    if not strict:
        info.pop('strict_additional_positive_losses')
    csv_report(output / 'failures.csv', wrong, all_fields)
    info['files'] = {p.name: digest(p) for p in sorted(output.glob('*.csv'))}
    write_json(output / 'summary.json', info)
    print(info['split'], primary, info['failure_counts'])
    return info


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--replay', type=Path)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    generate(args.index, args.source, args.output, args.replay)
