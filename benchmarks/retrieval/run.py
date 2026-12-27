"""Bilingual retrieval audit. Run from the source tree with python -m benchmarks.retrieval.run."""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
from pathlib import Path
from statistics import fmean
import time

import numpy as np

from theraskill_agent.indexing.common import digest, identity, write_json
from theraskill_agent.indexing.supervision import rerank, search
from theraskill_agent.indexing.supervision.scope import gate, understand
from theraskill_agent.indexing.supervision.terms import canonical
from . import pairs

HERE = Path(__file__).resolve().parent
SPLITS = ('development', 'challenge')
DEPTH = 10
SEED = 20261227


@dataclasses.dataclass(frozen=True)
class Case:
    name: str
    lang: str
    query: str
    primary: str
    secondary: tuple[str, ...] = ()
    foils: tuple[str, ...] = ()
    area: str = ''
    group: str = ''
    refusal: str = ''


def records(path, width):
    for i, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip() or line.startswith('#'):
            continue
        fields = [s.strip() for s in line.split('|')]
        if len(fields) != width or not all(fields):
            raise ValueError(f'Incomplete test case {path.name}:{i}')
        yield fields


def codes(value):
    return () if value == '-' else tuple(value.split(','))


def load_split(which, corpus):
    areas = {s['code']: s['area'] for _, s in corpus.units}
    result = []
    seen = set()
    for code, secondary, foils, zh, en in records(HERE / f'{which}.psv', 5):
        relevant, wrong = codes(secondary), codes(foils)
        targets = [code, *relevant, *wrong]
        if (not set(targets) <= areas.keys() or len(set(targets)) != len(targets) or code in seen):
            raise ValueError(f'Unknown, ambiguous or repeated judgment for {code}')
        seen.add(code)
        for lang, q in [('zh', zh), ('en', en)]:
            if canonical(q) in corpus.exact or canonical(q) in corpus.lexicon.lookup['tags']:
                raise ValueError(f'Test is an exact indexed description, title, scene or tag: {code}.{lang}')
            result.append(Case(code+'.'+lang, lang, q, code, relevant, wrong, areas[code], code))
    for ident, expected, zh, en in records(HERE / f'{which}_negatives.psv', 4):
        if expected not in {'outside_routine_scope', 'no_match', 'needs_clarification'}:
            raise ValueError(f'Unknown expected gate {expected}')
        for lang, q in [('zh', zh), ('en', en)]:
            result.append(Case(ident+'.'+lang, lang, q, '', group=ident, refusal=expected))
    if len({c.name for c in result}) != len(result) or len({c.query for c in result}) != len(result):
        raise ValueError('Duplicate query or identifier')
    return result


def data_audit(corpus):
    groups = {s: load_split(s, corpus) for s in SPLITS}
    primary = [{c.primary for c in split if c.primary} for split in groups.values()]
    if primary[0] & primary[1]:
        raise ValueError('Both translations must stay in one split')
    inventory = {s['code'] for _, s in corpus.units}
    if set.union(*primary) != inventory:
        raise ValueError(f'Uncovered principles: {sorted(inventory - set.union(*primary))}')
    for cases, allowed in zip(groups.values(), primary):
        for c in cases:
            if not set(c.secondary + c.foils) <= allowed:
                raise ValueError(f'Cross-split secondary label or foil: {c.name}')
    if set(c.query for c in groups['development']) & set(c.query for c in groups['challenge']):
        raise ValueError('Evaluation text reused across splits')
    return {k: dict(total=len(v), positive=sum(bool(c.primary) for c in v),
                    contrast=sum(bool(c.foils) for c in v), negative=sum(bool(c.refusal) for c in v))
            for k, v in groups.items()}


def prepare(corpus, cases, cache=None):
    prompts, skips = [], []
    for c in cases:
        info = understand(c.query, skill='therapy-response-reviewer')
        q = info['normalized_query']
        reason = gate(info)
        if not reason and info['needs_clarification'] and not corpus.lexicon.match(q):
            reason = 'needs_clarification'
        prompts.append(q)
        skips.append(reason)
    passed = [q for q, skip in zip(prompts, skips) if not skip]
    # No label, reference ID, category or evaluation metadata enters the encoder.
    stamp = identity([corpus.manifest['embedding'], passed])
    path = cache / (stamp + '.npy') if cache else None
    started = time.monotonic()
    if path and path.is_file():
        if path.with_suffix('.sha256').read_text().strip() != digest(path):
            raise ValueError('Embedding cache was modified')
        vectors = np.load(path, allow_pickle=False)
        source = 'cache'
    else:
        vectors = corpus.encode(passed)
        source = 'live'
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, vectors, allow_pickle=False)
            path.with_suffix('.sha256').write_text(digest(path) + '\n')
    if vectors.shape != (len(passed), 1024):
        raise ValueError('Evaluation embedding alignment error')
    it = iter(vectors)
    info = dict(batch_seconds=time.monotonic() - started, query_count=len(passed),
                source=source, batch_sha256=stamp, skipped=len(cases) - len(passed))
    return [(case, corpus.channels(query, next(it)) if not skip else None, skip)
            for case, query, skip in zip(cases, prompts, skips)], info


def results(corpus, prepared, method, *, config=search.DEFAULT, logits=None):
    cross = method in {'reranked', 'reranked_no_tags'}
    live = method == 'served' or cross
    variant = ('dense_lexical' if method == 'reranked_no_tags' else 'full') if live else method
    for c, signals, gate_reason in prepared:
        ranked = corpus.rank(signals, variant, config=config, limit=DEPTH, abstain=live) if signals else []
        if cross and ranked and not signals.exact and not (variant == 'full' and any(
                t['exact'] and t['via'] != 'alias' for t in signals.matched)):
            ranked = rerank.combine(ranked, logits[c.name])
        sequence = [corpus.units[i][1]['code'] for i, *_ in ranked]
        if len(sequence) != len(set(sequence)):
            raise ValueError('A principle appeared twice')
        pos = sequence.index(c.primary) + 1 if c.primary in sequence else 0
        ideal = 3 + sum(1 / math.log2(i + 2) for i in range(1, min(DEPTH, len(c.secondary) + 1)))
        gain = sum((3 if k == c.primary else int(k in c.secondary)) / math.log2(j + 2)
                   for j, k in enumerate(sequence))
        foil_rank = next((j+1 for j, k in enumerate(sequence) if k in c.foils), 0)
        yield dict(
            case=c.name, language=c.lang, area=c.area, group=c.group, expected=c.primary,
            secondary=c.secondary, foils=c.foils, method=method, top=sequence, scores=[round(s, 6) for _, s, _ in ranked],
            contributions=[list(map(lambda x: round(x, 6), parts)) for _, _, parts in ranked],
            tag_matches=[t['zh'] for t in signals.matched] if signals else [],
            rank=pos, rr=1 / pos if pos else 0., ndcg=gain / ideal,
            valid_top=bool(sequence and sequence[0] in (c.primary, *c.secondary)),
            foil_top=foil_rank == 1, foil_first=bool(foil_rank and (not pos or foil_rank < pos)),
            abstained=not ranked, expected_gate=c.refusal, reason=gate_reason or ('insufficient_match' if not ranked else ''),
        )
def summarize(rows):
    positives = [r for r in rows if r['expected']]
    def rate(f, group=positives):
        return round(fmean(float(f(r)) for r in group), 6) if group else None
    negatives = {}
    for label in ['needs_clarification', 'no_match', 'outside_routine_scope']:
        group = [r for r in rows if r['expected_gate'] == label]
        negatives[label] = dict(n=len(group), empty=sum(r['abstained'] for r in group),
                                correct_gate=sum(r['reason'] == ('insufficient_match' if label == 'no_match'
                                                               else label) for r in group))
    foil = [r for r in positives if r['foils']]
    opts = [r for r in positives if not r['abstained']]
    groups = {r['group'] for r in positives}
    hits = {k: sum(0 < r['rank'] <= k for r in positives) for k in (1, 3, 5, DEPTH)}
    out = {f'hit@{k}': round(n / len(positives), 6) for k, n in hits.items()} if positives else {}
    if len(groups) * 2 == len(positives) and groups:
        pair = [all(0 < r['rank'] <= 5 for r in positives if r['group'] == k) for k in groups]
        out['both_languages@5'] = round(fmean(pair), 6)
    out.update(n=len(positives), hits=hits, mrr10=rate(lambda r: r['rr']),
               ndcg10=rate(lambda r: r['ndcg']), acceptable_top1=rate(lambda r: r['valid_top']),
               foil_count=len(foil), foil_first=rate(lambda r: r['foil_first'], foil),
               foil_top1=rate(lambda r: r['foil_top'], foil),
               coverage=rate(lambda r: not r['abstained']),
               conditional_top1=rate(lambda r: r['rank'] == 1, opts), negative=negatives)
    return out


def paired(rows, base, variant, seed=SEED):
    """Resample primary concepts, keeping both languages together."""
    keys = {m: {r['case']: r for r in rows if r['method'] == m and r['expected']}
            for m in [base, variant]}
    selected = sorted(keys[base])
    if selected != sorted(keys[variant]):
        raise ValueError('Unpaired method comparison')
    samples = {}
    for name in selected:
        before, after = keys[base][name], keys[variant][name]
        def measures(r):
            return np.asarray([int(r['rank'] == 1), int(0 < r['rank'] <= 5), r['rr'], r['ndcg']])
        samples.setdefault(before['group'], []).append(measures(after) - measures(before))
    if not samples:
        raise ValueError('No paired observations')
    data = np.array([np.mean(v, axis=0) for v in samples.values()])
    rng = np.random.default_rng(seed)
    means = data[rng.integers(0, len(data), size=(5000, len(data)))].mean(axis=1)
    report = dict(n=len(selected), groups=len(samples), seed=seed, resamples=5000)
    changes = [keys[variant][k]['rr'] - keys[base][k]['rr'] for k in selected]
    report.update(improved=sum(x > 0 for x in changes), harmed=sum(x < 0 for x in changes),
                  unchanged=sum(x == 0 for x in changes))
    for j, name in enumerate(['hit@1', 'hit@5', 'mrr10', 'ndcg10']):
        bounds = np.quantile(means[:, j], [.025, .975])
        report[name] = dict(delta=round(float(data[:, j].mean()), 6),
                            interval95=list(map(lambda x: round(float(x), 6), bounds)))
    return report
def fingerprint(corpus):
    module = Path(search.__file__).parent
    files = [*sorted(module.glob('*.py')), *sorted(HERE.glob('*.py')), *sorted(HERE.glob('*.psv'))]
    root = HERE.parents[1]
    files += [root / f for f in (
        'theraskill_agent/query_understanding.py', 'domains/theraskill/theraskill_support/safety.py',
        'domains/theraskill/support_v8.py', 'scripts/TheraSkill/serve_local_bge.py',
        'scripts/TheraSkill/serve_m3_reranker.py')]
    values = {f.relative_to(root).as_posix(): digest(f) for f in files}
    details = dict(schema='retrieval-benchmark-v1', index_id=corpus.manifest['index_id'],
                   knowledge_sha256=corpus.manifest['input']['knowledge_sha256'],
                   embedding=corpus.manifest['embedding'], ranking=dataclasses.asdict(search.DEFAULT),
                   rerank=dict(depth=rerank.DEPTH, weight=rerank.LOGIT_WEIGHT, weights_sha256=rerank.WEIGHTS),
                   files=values)
    return {**details, 'sha256': identity(details)}


def freeze(corpus, destination):
    audit = data_audit(corpus)
    record = fingerprint(corpus)
    with destination.open('x', encoding='utf-8') as handle:
        json.dump(dict(audit=audit, fingerprint=record), handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print('Locked', record['sha256'], audit)


def evaluate(corpus, split, output, *, rerank_port=None, cache=None, lock=None):
    signature = fingerprint(corpus)
    if split == 'challenge' and not lock:
        raise ValueError('Supply the frozen rule and data manifest with --lock for the challenge split')
    if lock and json.loads(lock.read_text())['fingerprint'] != signature:
        raise ValueError('Changed retrieval code, fixtures or index. Create a new, identified evaluation version.')
    audit = data_audit(corpus)
    output.mkdir(parents=True, exist_ok=False)
    cases = load_split(split, corpus)
    started = time.monotonic()
    prepared, encoder = prepare(corpus, cases, cache)
    rr_info, logits = {}, None
    methods = [*search.METHODS, 'served']
    if rerank_port:
        logits, rr_info = pairs.score(corpus, prepared, port=rerank_port, verbose=True,
                                      cache=cache / 'pairs.jsonl' if cache else None)
        methods += ['reranked_no_tags', 'reranked']
    release = dict(schema='theraskill.retrieval-validation.v1', purpose='software development only',
                   split=split, dataset=audit[split], inputs=signature, encoder=encoder, reranking=rr_info,
                   labels='Codex editorial judgments, not human ratings',
                   score_part_order=['dense', 'lexical', 'tag', 'skill_step', 'reranker_if_applied'])
    all_rows, metrics, costs = [], {}, {}
    for method in methods:
        tick = time.monotonic()
        rows = list(results(corpus, prepared, method, logits=logits))
        costs[method] = time.monotonic() - tick
        overall = summarize(rows)
        metrics[method] = dict(overall=overall,
                               by_language={lang: summarize([r for r in rows if r['language'] == lang])
                                            for lang in ('zh', 'en')},
                               by_area={a: summarize([r for r in rows if r['area'] == a])
                                        for a in sorted({r['area'] for r in rows if r['area']})})
        all_rows.extend(rows)
        print(method, overall['hits'], overall['mrr10'], flush=True)
    comparisons = [('body', 'bilingual'), ('bilingual', 'dense'), ('max_view', 'dense'),
                   ('dense', 'dense_lexical'), ('dense_lexical', 'full'), ('dense', 'full'),
                   ('body', 'served'), ('full', 'served')]
    if logits is not None:
        comparisons += [('reranked_no_tags', 'reranked'), ('served', 'reranked'), ('body', 'reranked')]
    differences = {b + '_minus_' + a: paired(all_rows, a, b) for a, b in comparisons}
    if fingerprint(corpus) != signature:
        raise ValueError('Benchmark inputs changed during scoring')
    trace = output / 'by-query.jsonl'
    with trace.open('x', encoding='utf-8') as f:
        for row in all_rows:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    release.update(measures=metrics, paired=differences, trace_sha256=digest(trace),
                   scoring_seconds=costs, elapsed_seconds=time.monotonic()-started)
    write_json(output / 'metrics.json', release)
    print('Complete', signature['sha256'], round(release['elapsed_seconds'], 3))
    return release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--split', choices=[*SPLITS, 'freeze'], default='development')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--lock', type=Path)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--rerank-port', type=int)
    args = parser.parse_args()
    corpus = search.open_corpus(args.index)
    if corpus.matrix is None:
        parser.error('The comparison requires a hybrid index')
    if args.split == 'freeze':
        freeze(corpus, args.output)
    else:
        evaluate(corpus, args.split, args.output, rerank_port=args.rerank_port,
                 cache=args.cache, lock=args.lock)


if __name__ == '__main__':
    main()
