"""Managed supervision retrieval with comparable, independently testable channels."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
import time

from ..common import identity, read_json, safe_path
from ..embedding import require_compatible, resolve
from . import ROLE, is_profile
from .build import DIM, SNAPSHOT, key_records, load_matrix, load_units
from .scope import gate, select, understand
from . import rerank
from .terms import BM25, Lexicon, canonical


@dataclass(frozen=True)
class Ranking:
    """Cosine plus bounded bonuses. The final number is not a probability."""
    version: str = 'supervision-ranking-v1'
    lexical: float = .17
    tag: float = .045
    tag_cap: float = .09
    body_share: float = .20
    scenario_share: float = .20
    exact_cap: float = .20
    exact_label: float = .45
    step: float = .055
    dense_floor: float = .54
    weak_floor: float = .46
    lexical_floor: float = .135


DEFAULT = Ranking()
DENSE = frozenset({'body', 'bilingual', 'max_view', 'dense', 'dense_lexical', 'dense_tags', 'full'})
METHODS = ('body', 'bilingual', 'max_view', 'dense', 'lexical', 'tags', 'dense_lexical', 'dense_tags',
           'lexical_tags', 'full')


@dataclass
class Signals:
    dense: list
    dense_keys: list
    bilingual: list
    body: list
    lexical: dict
    lexical_keys: dict
    matched: list
    tag_hits: dict
    exact: frozenset


class Corpus:
    """All state is read-only across requests. No client queries are cached."""

    def __init__(self, root, manifest):
        self.manifest = manifest
        self.units, self.cards = load_units(safe_path(root, SNAPSHOT))
        self.by_card = {c['id']: c for c in self.cards}
        self.links = defaultdict(set)
        self.lookup = {}
        self.lexicon = Lexicon([s for _, s in self.units])
        self.matrix = load_matrix(root, manifest, self.units) if manifest.get('embedding') else None
        self.keys = []
        self.owners = []
        self.exact = defaultdict(set)
        for i, (r, s) in enumerate(self.units):
            uid = r['release_unit_id']
            self.lookup[uid] = i
            self.keys.append(('principle', uid, r['retrieval_text']))
            self.owners.append(i)
            for link in s['skill_links']:
                self.links[(link['id'], link['step'])].add(i)
            self.exact[canonical(r['canonical_label'])].add(i)
            self.exact[canonical(s['search_en'])].add(i)
            for scene in s['situations']:
                self.lookup[scene['id']] = i
                self.exact[canonical(scene['query'])].add(i)
        for key in key_records(self.units, self.cards):
            if key[0].startswith('skill_'):
                break
            self.keys.append(key)
            self.owners.append(self.lookup[key[1]])
        self.bm25 = BM25([t for _, _, t in self.keys])

    @property
    def mode(self):
        return 'full' if self.matrix is not None else 'lexical_tags'

    def encode(self, texts, config=None):
        import numpy as np
        from domains.theraskill.theraskill_llm import OpenAICompatibleEmbeddingClient

        active = resolve(config)
        require_compatible(self.manifest.get('embedding'), active)
        vectors = np.array(OpenAICompatibleEmbeddingClient(active).embed(texts), dtype='float32')
        if vectors.shape != (len(texts), DIM) or not np.isfinite(vectors).all():
            raise ValueError('Invalid BGE-M3 query embedding')
        norms = np.linalg.norm(vectors, axis=1)
        if not np.isfinite(norms).all() or (norms < 1e-10).any():
            raise ValueError('Invalid BGE-M3 query vector norm')
        return vectors / norms[:, None]

    def card_scores(self, vector):
        import numpy as np
        start, count = len(self.owners), len(self.cards)
        values = np.einsum('ij,j->i', self.matrix[start:], vector).tolist()
        return {c['id']: max(values[j], values[count+j]) for j, c in enumerate(self.cards)}

    def channels(self, text, vector=None):
        """Compute once per query, with no information about relevance labels."""
        n = len(self.units)
        lexical, lexical_keys = {}, {}
        for position, score in self.bm25.score(text).items():
            owner = self.owners[position]
            if score > lexical.get(owner, 0):
                lexical[owner], lexical_keys[owner] = score, position
        matched = self.lexicon.match(text)
        tag_hits = defaultdict(list)
        for record in matched:
            for i in self.lexicon.parents[record['zh']]:
                tag_hits[i].append(record)
        dense, body, bilingual, dense_keys = [], [], [], []
        if vector is not None:
            import numpy as np
            if self.matrix is None:
                raise ValueError('Dense search requires a hybrid index')
            if (vector.shape != (DIM,) or not np.isfinite(vector).all()
                    or not np.isclose(np.linalg.norm(vector), 1., atol=1e-4)):
                raise ValueError('Expected a unit BGE-M3 query vector')
            # A single contiguous dot product keeps CPU cost bounded and avoids
            # creating a large BLAS worker pool for a single request.
            values = np.einsum('ij,j->i', self.matrix[:len(self.owners)], vector).tolist()
            body, dense_keys = values[:n], list(range(n))
            dense = list(body)
            for j in range(n, len(self.owners)):
                i = self.owners[j]
                if values[j] > dense[i]:
                    dense[i], dense_keys[i] = values[j], j
                if j + 1 == n * 2:
                    bilingual = list(dense)
        return Signals(dense, dense_keys, bilingual, body, lexical, lexical_keys, matched,
                       dict(tag_hits), frozenset(self.exact.get(canonical(text), ())))

    def rank(self, signals, method, *, scope=None, config=DEFAULT, step=None, limit=8, abstain=True):
        if method not in METHODS:
            raise ValueError('Unsupported supervision retrieval method')
        with_dense = method in DENSE
        if with_dense and not signals.dense:
            raise ValueError('Missing BGE-M3 query vector')
        with_terms = method in ('full', 'lexical', 'dense_lexical', 'lexical_tags')
        with_tags = method in ('full', 'tags', 'dense_tags', 'lexical_tags')
        scope = range(len(self.units)) if scope is None else scope
        channel = {'body': signals.body, 'bilingual': signals.bilingual, 'max_view': signals.dense}.get(method)
        if with_dense and channel is None:
            # A capped share for the best scene protects principles with few
            # scenes from being crowded out by a large family of search keys.
            channel = [
                config.body_share * base + (1 - config.body_share - config.scenario_share) * bilingual
                + config.scenario_share * best
                for base, bilingual, best in zip(signals.body, signals.bilingual, signals.dense)
            ]
        if abstain and with_dense and max((channel[i] for i in scope), default=0.) < config.dense_floor:
            if not signals.exact.intersection(scope) and not any(
                    t['exact'] for i in scope for t in signals.tag_hits.get(i, ())):
                return []
        links = self.links.get(step, set()) if step and method == 'full' else set()
        maximum = max((channel[i] for i in scope), default=0) if with_dense and links else 0
        ranked = []
        for i in scope:
            dense = channel[i] if with_dense else 0.
            lexical = signals.lexical.get(i, 0.) if with_terms else 0.
            tags = signals.tag_hits.get(i, ()) if with_tags else ()
            exact = any(t['exact'] for t in tags)
            weight = sum(t['weight'] for t in tags)
            if not with_dense and not (lexical or weight):
                continue
            if abstain and i not in signals.exact and not exact:
                if with_dense and dense < config.weak_floor:
                    continue
                if not with_dense and not tags and lexical < config.lexical_floor:
                    continue
            term_bonus = config.lexical * lexical
            tag_bonus = min(config.exact_cap if exact else config.tag_cap, weight * config.tag)
            if any(t['exact'] and t['via'] != 'alias' for t in tags):
                # A bare canonical label expresses a direct lookup. Never apply
                # this priority to phrases embedded in a longer sentence.
                tag_bonus += config.exact_label
            linked = i in links and dense >= max(config.weak_floor, maximum - .12)
            link_bonus = config.step if linked else 0.
            if i in signals.exact and with_terms:
                term_bonus += .5
            score = dense + term_bonus + tag_bonus + link_bonus
            ranked.append((i, score, (dense, term_bonus, tag_bonus, link_bonus)))
        # Deterministic tie breaking independent of source and index order.
        ranked.sort(key=lambda r: (-r[1], self.units[r[0]][0]['release_unit_id']))
        if abstain and ranked and with_dense:
            high = ranked[0][1]
            ranked = [r for r in ranked if r[1] >= high - .16]
        return ranked[:limit]
    def render(self, ranked, signals, *, include_links=True):
        results = []
        for i, score, contributions in ranked:
            row, s = self.units[i]
            dense, lexical, tag, step, *reranked = contributions
            key_pos = signals.dense_keys[i] if signals.dense_keys else signals.lexical_keys.get(i)
            key = self.keys[key_pos] if key_pos is not None else None
            term_pos = signals.lexical_keys.get(i)
            r = {name: row[name] for name in (
                'retrieval_id', 'release_unit_id', 'release_unit_type', 'canonical_label',
                'canonical_knowledge_type', 'dedup_family', 'primary_knowledge_type', 'default_route',
                'primary_evidence_tier', 'primary_dataset', 'dataset_keys', 'primary_language',
                'retrieval_text', 'retrieval_text_chars', 'retrieval_eligible', 'embedding_eligible',
                'registry_status',
            )}
            r.update(
                unit_id=row['release_unit_id'], code=s['code'], evidence_role=ROLE,
                text_preview=row['retrieval_text'], text_sha256=row['retrieval_text_sha256'],
                text_truncated=False, source_index_id=self.manifest['index_id'],
                knowledge_sha256=self.manifest['input']['knowledge_sha256'],
                allowed_use=s['allowed_use'], forbidden_use=s['forbidden_use'], risk_scope=s['risk_scope'],
                human_reviewed=False, area=s['area'], area_zh=s['area_zh'], search_en=s['search_en'],
                tags_zh=s['tags_zh'], tags_en=s['tags_en'], matched_tags=signals.tag_hits.get(i, []),
                score=round(score, 7), relevance_score=round(score, 7),
                score_parts={'dense': round(dense, 7), 'lexical': round(lexical, 7),
                             'tags': round(tag, 7), 'skill_step': round(step, 7),
                             'reranker': round(reranked[0], 7) if reranked else 0.},
                matched_view=key[0] if key else 'tags', matched_key_id=key[1] if key else None,
                dense_view=key[0] if signals.dense_keys else None,
                lexical_view=self.keys[term_pos][0] if term_pos is not None else None,
                lexical_key_id=self.keys[term_pos][1] if term_pos is not None else None,
                scenario_is_evidence=False, step_link=bool(step),
            )
            if include_links:
                r['skill_links'] = s['skill_links']
            results.append(r)
        # Caller code (notably prompt compaction) may edit its private copies.
        from copy import deepcopy
        return deepcopy(results)


@lru_cache(maxsize=4)
def _load(path, fingerprint, file_stats):
    from ..builder import verify_index
    manifest = verify_index(path)
    if not is_profile(manifest) or identity(manifest) != fingerprint:
        raise ValueError('Selected supervision index changed during load')
    return Corpus(path, manifest)


def open_corpus(root, manifest=None):
    root = Path(root).resolve()
    manifest = manifest or read_json(root / 'manifest.json')
    if not is_profile(manifest) or manifest.get('status') != 'complete':
        raise ValueError('Select a completed bilingual supervision index')
    stamps = []
    for file in ['manifest.json', *sorted(manifest['files'])]:
        stat = safe_path(root, file).stat()
        stamps.append((stat.st_size, stat.st_mtime_ns, stat.st_ino))
    return _load(root, identity(manifest), tuple(stamps))


def retrieve(root, manifest, query, *, limit=8, embedding_config=None, skill=None, filters=None):
    started = time.monotonic()
    info = understand(query, skill=skill, filters=filters)
    reason = gate(info)
    matched, hits, scope = [], [], ()
    dense_time, counts = 0., {}
    rerank_time, scored = 0., {}
    warnings = list(info['warnings'])
    index_id = manifest['index_id']
    method = 'full' if manifest.get('embedding') else 'lexical_tags'
    if not reason:
        corpus = open_corpus(root, manifest)
        text = info['normalized_query']
        scope = select(corpus, info['filters'])
        if not scope:
            reason = 'empty_filter_scope'
        elif info['needs_clarification'] and not corpus.lexicon.match(text):
            reason = 'needs_clarification'
        else:
            info['needs_clarification'] = False
            vector = None
            if method == 'full':
                tick = time.monotonic()
                vector = corpus.encode([text], embedding_config)[0]
                dense_time = time.monotonic() - tick
            signals = corpus.channels(text, vector)
            matched = signals.matched
            counts = dict(dense=len(scope) if signals.dense else 0,
                          lexical=len(scope.intersection(signals.lexical)),
                          tags=len(scope.intersection(signals.tag_hits)))
            take = max(1, min(int(limit), 50))
            port = rerank.configured_port() if method == 'full' else None
            depth = max(take, rerank.DEPTH) if port else take
            ranked = corpus.rank(signals, method, scope=scope, limit=depth)
            if port:
                tick = time.monotonic()
                ranked, scored = rerank.apply(corpus, text, signals, ranked, port=port)
                rerank_time = time.monotonic() - tick
                if scored:
                    method = 'reranked'
            hits = corpus.render(ranked[:take], signals)
            if not hits:
                reason = 'insufficient_match'
    if reason:
        warnings.append(reason)
    info['matched_tags'] = matched
    info['exact_tag_lookup'] = any(t['exact'] and t['via'] != 'alias' for t in matched)
    return dict(query=str(query), release_id=index_id, index_id=index_id, skill=skill or 'general',
                knowledge_sha256=manifest['input']['knowledge_sha256'],
                retrieval_mode='supervision_' + method, matches=hits, count=len(hits),
                query_understanding=info, filters=info['filters'], warnings=warnings,
                diagnostics=dict(
                    reranker=dict(weights=rerank.WEIGHTS if scored else None, pairs=len(scored)),
                    ranking=asdict(DEFAULT), planner_status='deterministic', channel_counts=counts,
                    abstention=reason, scope_trace=dict(eligible=len(scope), grouped_by='release_unit_id'),
                    timings=dict(total_seconds=round(time.monotonic() - started, 6),
                                 embedding_seconds=round(dense_time, 6), reranking_seconds=round(rerank_time, 6)),
                ))
