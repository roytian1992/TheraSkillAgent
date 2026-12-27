"""Opt-in task relevance test for pinned local BGE-M3, never used for risk triage."""
from __future__ import annotations

import base64
from functools import lru_cache
import hashlib
import os
import time

from ..paths import resource_root
from .common import identity, read_json
from .supervision.terms import canonical
from .supervision_intent import VERSION, decision

RECORD_SHA = 'c06375135c62d22bc12f53b0b896543a1ca3c793ca3505b1eb4180f6bfedb8eb'


def enabled():
    option = os.environ.get('THERASKILL_SUPERVISION_CONTEXT', '0').strip()
    if option not in {'0', '1'}:
        raise ValueError('Set THERASKILL_SUPERVISION_CONTEXT to 0 or 1')
    return option == '1'


@lru_cache(maxsize=1)
def axis(revision):
    import numpy as np

    spec = read_json(resource_root() / 'configs/theraskill/supervision_core_context.json')
    if identity(spec) != RECORD_SHA or spec['version'] != VERSION or revision != spec['revision']:
        raise ValueError('The context check needs the matching BGE-M3 revision and fixed anchor vectors')
    data = base64.b64decode(spec['vector'], validate=True)
    if hashlib.sha256(data).hexdigest() != spec['sha256'] or len(data) != 4096:
        raise ValueError('Invalid task relevance vector')
    return np.frombuffer(data, dtype='<f4')


def inspect(corpus, vector, signals):
    if not enabled():
        return {'enabled': False}
    projection = axis(corpus.manifest['embedding']['revision'])
    keep, margin = decision(projection, vector, signals)
    return {'enabled': True, 'version': VERSION, 'projection': RECORD_SHA,
            'keep': keep, 'margin': margin, 'exact_lookup': margin is None}


def postprocess(root, manifest, result, embedding_config):
    """Leave the frozen v1 free-text retriever and its timings intact.

    This deliberately incurs one extra encoding only for a nonempty, nonexact
    result in strict mode. No history or query cache is shared between users.
    """
    if not enabled() or not manifest.get('embedding') or not result['matches']:
        return result
    from .supervision.search import open_corpus

    started = time.monotonic()
    corpus = open_corpus(root, manifest)
    info = result['query_understanding']
    text = info['normalized_query']
    exact = canonical(text) in corpus.exact or any(m['exact'] for m in info['matched_tags'])
    if exact:
        status = dict(enabled=True, version=VERSION, keep=True, margin=None, exact_lookup=True)
    else:
        vector = corpus.encode([text], embedding_config)[0]
        status = inspect(corpus, vector, corpus.channels(text, vector))
    diagnostics = result['diagnostics']
    diagnostics['context'] = status
    elapsed = time.monotonic() - started
    diagnostics['timings']['context_seconds'] = round(elapsed, 6)
    diagnostics['timings']['total_seconds'] = round(diagnostics['timings']['total_seconds'] + elapsed, 6)
    if not status['keep']:
        result['matches'] = []
        result['count'] = 0
        result['warnings'].append('context_mismatch')
        diagnostics['abstention'] = 'context_mismatch'
    return result
