"""Language-aware tag matching and a compact BM25 index over search views."""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from ...query_understanding import normalize_query

_WORD = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]+")
_CJK = re.compile(r"[\u3400-\u9fff]")
_SEPARATORS = re.compile(r"[^a-z0-9\u3400-\u9fff]+")
_STOP = frozenset("""
a an the i me my we us our you your he him his she her it its they their them that these this those
is are am was were be been being to so at as in by on of about after for out with from over into and
but or if up then still much should can could would may has have had will do did does been what how when
why who which where there here any just even only way things really someone somebody person client
counselor counsellor trainee therapist student session says say said ask asks asking want wants
""".split())
_CJK_STOP = frozenset("一个 什么 怎么 如何 可以 已经 因为 所以 我们 他们 这个 那个 还是 没有 但是 觉得 自己 时候 学员 本人 提问".split())


def canonical(text):
    value = normalize_query(text).casefold().replace("'", '')
    return _SEPARATORS.sub(' ', value).strip()


def _stem(w):
    if len(w) > 5 and w.endswith('ies'):
        return w[:-3] + 'y'
    if len(w) > 4 and w.endswith('s') and not w.endswith(('ss', 'is')):
        return w[:-1]
    return w


def tokens(text):
    prev = None
    for part in _WORD.findall(canonical(text)):
        if _CJK.match(part):
            prev = None
            for size in (2, 3):
                for start in range(len(part) - size + 1):
                    term = part[start:start+size]
                    if term not in _CJK_STOP:
                        yield term
        elif part not in _STOP and not part.isdecimal():
            stem = _stem(part)
            yield stem
            if prev:
                yield prev + ' ' + stem
            prev = stem
        else:
            prev = None


class Lexicon:
    """Each name and alias maps to a controlled tag. No embeddings for tags."""

    def __init__(self, metadata):
        self.names = {}
        self.lookup = {'tags': {}, 'tags_zh': {}, 'tags_en': {}}
        self.parents = defaultdict(set)
        forms = defaultdict(list)
        for i, s in enumerate(metadata):
            for zh, en in zip(s['tags_zh'], s['tags_en']):
                self.parents[zh].add(i)
                if zh in self.names:
                    continue
                self.names[zh] = en
                for value, kind in [(zh, 'zh'), (en, 'en')]:
                    name = canonical(value)
                    if not name or self.lookup['tags'].setdefault(name, zh) != zh:
                        raise ValueError(f'Ambiguous canonical tag: {value}')
                    self.lookup['tags_' + kind][name] = zh
                    forms[name].append((zh, kind))
                for alias in s['synonyms'][zh]:
                    name = canonical(alias)
                    if name:
                        forms[name].append((zh, 'alias'))
        self.n = len(metadata)
        self._forms = {}
        # Prefer the controlled name in an alias collision, then allow ties
        # between synonyms with a shared, discounted contribution.
        for form, pairs in forms.items():
            primary = [p for p in pairs if p[1] != 'alias']
            self._forms[form] = tuple(dict.fromkeys(primary or pairs))
        literals = []
        for form in sorted(forms, key=lambda t: (-len(t), t)):
            start = '' if _CJK.match(form) else r'(?<![a-z0-9])'
            end = '' if _CJK.match(form[-1]) else r'(?![a-z0-9])'
            literals.append(start + re.escape(form) + end)
        self._pattern = re.compile('|'.join(literals))

    def match(self, text):
        found = {}
        clean = canonical(text)
        for match in self._pattern.finditer(clean):
            form = match.group()
            choices = self._forms[form]
            for zh, kind in choices:
                doc_count = len(self.parents[zh])
                specificity = math.log((self.n + 1) / (doc_count + 1)) / math.log(self.n + 1)
                strength = (0.2 + 0.8 * specificity) * (0.72 if kind == 'alias' else 1.0)
                if form.isascii() and len(form.split()) == 1 and clean != form:
                    strength *= .74
                strength /= len(choices)
                if clean == form:
                    strength *= 3.5
                prev = found.get(zh)
                if not prev or prev['weight'] < strength:
                    found[zh] = dict(zh=zh, en=self.names[zh], via=kind, matched=form,
                                     exact=clean == form, frequency=doc_count, weight=round(strength, 6))
        return list(found.values())


class BM25:
    """Small immutable inverted lists. Key frequency cannot inflate a parent."""

    def __init__(self, texts):
        documents = [Counter(tokens(t)) for t in texts]
        self.count = len(documents)
        lengths = [sum(d.values()) for d in documents]
        mean = sum(lengths) / max(len(lengths), 1) or 1
        self.postings = defaultdict(list)
        for i, doc in enumerate(documents):
            k = 1.2 * (0.45 + 0.55 * lengths[i] / mean)
            for token, tf in doc.items():
                self.postings[token].append((i, 2.2 * tf / (tf + k)))

    def score(self, query):
        terms = dict.fromkeys(tokens(query))
        denominator = 0.
        scores = defaultdict(float)
        for term in terms:
            hits = self.postings.get(term, ())
            # Missing terms should lower coverage, without making a paraphrase
            # with many long CJK trigrams impossible to match.
            weight = math.log((self.count + 1.) / (len(hits) + .5))
            if ' ' in term or (_CJK.match(term) and len(term) == 3):
                weight *= .6
            denominator += weight * (1 if hits else .23)
            for i, tf in hits:
                scores[i] += weight * tf
        if not denominator:
            return {}
        return {i: min(1., s / denominator / 1.45) for i, s in scores.items()}
