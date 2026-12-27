"""Optional local pairwise reranking. The service accepts ordered pairs, not prompts."""
from __future__ import annotations

import http.client
import json
import math
import os



WEIGHTS = 'd9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286'


def score_pairs(pairs, *, port, timeout=120):
    if not pairs:
        return []
    if type(port) is not int or not 1024 <= port < 65536 or not 1 <= len(pairs) <= 64:
        raise ValueError('Invalid loopback reranking request')
    # No proxy, redirects, model credentials, source conversation or user history.
    client = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        data = json.dumps(dict(weights_sha256=WEIGHTS, pairs=pairs), ensure_ascii=False).encode()
        client.request('POST', '/v1/rerank', body=data, headers={'Content-Type': 'application/json'})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f'Local M3 reranker returned HTTP {response.status}')
        record = json.loads(response.read(16384))
    finally:
        client.close()
    values = record.get('logits')
    if (record.get('weights_sha256') != WEIGHTS or not isinstance(values, list)
            or len(values) != len(pairs) or any(type(v) not in {float, int} or not math.isfinite(v) for v in values)):
        raise ValueError('Invalid reranker identity, alignment or scores')
    return values


DEPTH = 10
LOGIT_WEIGHT = .02


def configured_port():
    """Only the local process can opt in. Web requests cannot select endpoints."""
    value = os.environ.get('THERASKILL_SUPERVISION_RERANK_PORT', '').strip()
    if not value:
        return None
    if not value.isdecimal() or not 1024 <= int(value) <= 65535:
        raise ValueError('Expected a numeric loopback reranking port')
    return int(value)


def document(unit):
    r, s = unit
    return r['canonical_label'] + '。' + s['search_en'] + '\n' + r['retrieval_text']
def combine(ranked, logits, *, depth=DEPTH):
    """Rerank the prefix. Preserve all first-stage candidates and tie order.

    A common shift keeps the re-ordered prefix above any unscored tail. It
    does not affect order within the prefix or the initial abstention decision.
    """
    front = ranked[:depth]
    if not front:
        return []
    try:
        values = [float(logits[i]) for i, *_ in front]
    except KeyError as exc:
        raise ValueError('Missing score for a retrieved document') from exc
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Non-finite reranking score')
    floor = min(0., min(values))
    result = []
    for (i, score, parts), val in zip(front, values, strict=True):
        contribution = (val - floor) * LOGIT_WEIGHT
        result.append((i, score + contribution, (*parts, contribution)))
    result.sort(key=lambda r: -r[1])
    return result + ranked[depth:]


def apply(corpus, text, signals, ranked, *, port):
    if not port or not ranked or signals.exact or any(t['exact'] and t['via'] != 'alias' for t in signals.matched):
        return ranked, {}
    positions = [i for i, *_ in ranked[:DEPTH]]
    pairs = [[text, document(corpus.units[i])] for i in positions]
    try:
        scores = score_pairs(pairs, port=port)
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError('Configured loopback M3 reranker unavailable. Start it or select fast mode.') from exc
    logits = dict(zip(positions, scores, strict=True))
    return combine(ranked, logits), logits
