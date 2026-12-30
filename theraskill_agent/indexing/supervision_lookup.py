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


def browse_filtered(root, *, filters, skill=None, limit=20, offset=0):
    """Browse a controlled metadata intersection. Never interpret a question or rank records."""
    from ..query_understanding import understand_query
    from .supervision import FAMILY
    from .supervision.search import Signals
    from .supervision.scope import select

    allowed_keys = {'tag', 'tags', 'tags_all', 'area', 'skill_id', 'skill_step'}
    if not isinstance(filters, Mapping) or not filters or set(filters) - allowed_keys:
        raise ValueError('Choose a topic, tag, linked Skill or step')
    normalized = {}
    for key, raw in filters.items():
        values = [raw] if isinstance(raw, str) else raw
        if (not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 64
                or not all(isinstance(v, str) and 0 < len(v.strip()) <= 160 for v in values)):
            raise ValueError(f'Invalid metadata filter: {key}')
        field = 'tags' if key == 'tag' else key
        normalized.setdefault(field, []).extend(v.strip() for v in values)
    if 'skill_step' in normalized and 'skill_id' not in normalized:
        raise ValueError('A linked step requires its Skill')
    if 'skill_step' in normalized and any(
        step.rpartition('.')[0] not in normalized['skill_id'] for step in normalized['skill_step']
    ):
        raise ValueError('The step does not belong to the selected Skill')
    allowed = understand_query('', skill=skill)['route']['allowed_families']
    reason = ('outside_routine_scope' if skill == 'risk-triage' else
              'skill_outside_scope' if allowed and FAMILY not in allowed else None)
    corpus = open_corpus(root)
    normalized, _ = resolve_tags(corpus, normalized)
    matched = {m['zh']: m for field in ('tags', 'tags_all') for tag in normalized.get(field, ())
               for m in corpus.lexicon.match(tag) if m['exact']}
    scope = () if reason else select(corpus, normalized)
    if not scope:
        reason = reason or 'empty_filter_scope'
    ordered = sorted(scope, key=lambda i: corpus.units[i][0]['release_unit_id'])
    start = max(0, int(offset))
    take = min(50, max(1, int(limit)))
    page = ordered[start:start + take]
    signals = Signals([], [], [], [], {}, {}, [], {}, frozenset())
    hits = corpus.render([(i, 0., (0., 0., 0., 0.)) for i in page], signals)
    for hit in hits:
        for key in ('score', 'relevance_score', 'score_parts', 'step_link'):
            hit.pop(key, None)
        hit.update(matched_view='metadata', matched_tags=[m for z, m in matched.items() if z in hit['tags_zh']])
    return dict(query='', index_id=corpus.manifest['index_id'], retrieval_mode='supervision_metadata',
                knowledge_sha256=corpus.manifest['input']['knowledge_sha256'], filters=normalized,
                count=len(hits), total=len(scope), offset=start, limit=take,
                matches=hits, warnings=[reason] if reason else [])
