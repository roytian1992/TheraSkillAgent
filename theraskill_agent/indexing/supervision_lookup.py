"""Resolve explicit alias selectors before the frozen free-text ranker.

Only an entire, unique term in the language-neutral tag field can be
resolved. No word in a longer question is silently turned into a restriction.
"""
from __future__ import annotations

from collections.abc import Mapping

from .supervision_context import postprocess
from .supervision.scope import gate, understand
from .supervision.search import open_corpus, retrieve as rank
from .supervision.terms import canonical


def resolve_tags(corpus, selectors):
    filters, resolved = dict(selectors), []
    for field in ('tag', 'tags', 'tags_all'):
        if field not in filters:
            continue
        original = filters[field]
        terms = [original] if isinstance(original, str) else list(original)
        for pos, term in enumerate(terms):
            hits = corpus.lexicon.match(term)
            if len(hits) != 1 or not hits[0]['exact'] or hits[0]['via'] != 'alias':
                continue
            zh, en = hits[0]['zh'], hits[0]['en']
            terms[pos] = en if term.isascii() else zh
            resolved.append(dict(field=field, requested=term, canonical=terms[pos], zh=zh, en=en))
        filters[field] = terms[0] if isinstance(original, str) else terms
    return filters, resolved


def retrieve(root, manifest, query, *, limit=8, embedding_config=None, skill=None, filters=None):
    options = dict(limit=limit, embedding_config=embedding_config, skill=skill)
    if not isinstance(filters, Mapping) or not set(filters).intersection({'tag', 'tags', 'tags_all'}):
        result = rank(root, manifest, query, filters=filters, **options)
        return postprocess(root, manifest, result, embedding_config)
    info = understand(query, skill=skill, filters=filters)
    if gate(info):
        return rank(root, manifest, query, filters=filters, **options)
    normalized, changes = resolve_tags(open_corpus(root, manifest), filters)
    # Preserve raw wording on a question submitted alongside an explicit
    # selector. Canonicalize only a standalone selected alias.
    text = next((r['canonical'] for r in changes
                 if canonical(query) == canonical(r['requested'])), query)
    result = rank(root, manifest, text, filters=normalized, **options)
    if changes:
        result['query'] = result['query_understanding']['raw_query'] = str(query)
        result['query_understanding']['resolved_selectors'] = changes
    return postprocess(root, manifest, result, embedding_config)
