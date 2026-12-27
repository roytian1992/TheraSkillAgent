"""Score actual retrieved pairs only. Keep the pair-score cache local to development."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from theraskill_agent.indexing.common import identity
from theraskill_agent.indexing.supervision.rerank import document, score_pairs, WEIGHTS
from theraskill_agent.query_understanding import normalize_query


def score(corpus, prepared, *, port, cache=None, depth=10, verbose=False):
    started = time.monotonic()
    stored, result = {}, {}
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        if cache.is_file():
            for line in cache.read_text().splitlines():
                key, val = json.loads(line)
                if not math.isfinite(val):
                    raise ValueError('Invalid reranker cache')
                stored[key] = val
    hits = len(stored)
    count = 0
    for c, sig, reason in prepared:
        if reason:
            continue
        order = []
        candidates = set()
        for method in ['full', 'dense_lexical']:
            picked = corpus.rank(sig, method, abstain=True, limit=depth)
            for row in picked:
                if row[0] not in candidates:
                    order.append(row)
                    candidates.add(row[0])
        if not order:
            result[c.name] = {}
            continue
        text = normalize_query(c.query)
        pairs = [(i, [text, document(corpus.units[i])]) for i, *_ in order]
        keys = [(i, identity([WEIGHTS, pair]), pair) for i, pair in pairs]
        todo = [(k, pair) for _, k, pair in keys if k not in stored]
        if todo:
            values = score_pairs([pair for k, pair in todo], port=port)
            records = [(k, v) for (k, _), v in zip(todo, values, strict=True)]
            if cache:
                with cache.open('a') as f:
                    for record in records:
                        f.write(json.dumps(record) + '\n')
            stored.update(records)
        result[c.name] = {i: stored[k] for i, k, _ in keys}
        count += len(order)
        if verbose and (len(result) == 1 or len(result) % 10 == 0):
            print('pairs', count, 'seconds', round(time.monotonic() - started, 2), flush=True)
    return result, dict(seconds=time.monotonic() - started, scored_pairs=len(stored) - hits,
                        pair_count=count, depth=depth, weights_sha256=WEIGHTS)
