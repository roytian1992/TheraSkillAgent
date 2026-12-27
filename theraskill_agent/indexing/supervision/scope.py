"""Deterministic gates and exact metadata selectors shared by every entry point."""
from __future__ import annotations

import re
from collections.abc import Mapping

from ...query_understanding import understand_query
from . import FAMILY
from .terms import canonical

_ALIASES = {'tag': 'tags', 'tag_zh': 'tags_zh', 'tag_en': 'tags_en', 'topic': 'area',
            'skill_card': 'skill_id', 'unit_id': 'release_unit_id'}
_EXTRA = frozenset({
    'tags', 'tags_zh', 'tags_en', 'tags_all', 'area', 'skill_id', 'skill_step', 'code', 'release_unit_id',
})
_SAFEGUARD = re.compile(
    r'不让.{0,5}(?:走|离开|出门)|(?:拦着|堵住|锁住).{0,5}(?:门|不让)|(?:殴打|威胁|强迫|被打了|遭到伤害)'
    r'|(?:won.t|wouldn.t|doesn.t|didn.t|would not|do not|will not) let (?:me|her|him|them) (?:leave|go)'
    r'|(?:locked .{0,15}in|blocked .{0,15}(?:door|exit)|(?:is|am) being hurt|threaten(?:s|ed|ing)? to)'
    r'|\b(?:sexual assault|overdose|rape|kill (?:him|her|them|me)|hurt myself|end my life|stop (?:my )?medication)\b',
    re.I,
)


def understand(text, *, skill=None, filters=None):
    if filters is not None and not isinstance(filters, Mapping):
        raise ValueError('filters must be an object')
    generic, structured = {}, {}
    for raw, value in (filters or {}).items():
        key = _ALIASES.get(raw, raw)
        if key not in _EXTRA:
            generic[key] = value
            continue
        values = [value] if isinstance(value, str) else value
        if (not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 64
                or not all(isinstance(v, str) and 0 < len(v.strip()) <= 160 for v in values)):
            raise ValueError(f'Filter {key} needs a nonempty string or list of strings')
        structured.setdefault(key, []).extend(v.strip() for v in values)
    info = understand_query(text, skill=None if skill == 'general' else skill, filters=generic)
    info['filters'].update(structured)
    query = info['normalized_query']
    if not query:
        raise ValueError('query is empty')
    if len(query) > 4096:
        raise ValueError('Provide a focused query of at most 4096 characters.')
    return info


def gate(info):
    from domains.theraskill.support_v8 import LIMIT
    from domains.theraskill.theraskill_support.safety import screen_safety_risk
    query = info['normalized_query']
    if (info['skill'] == 'risk-triage' or info['risk_signal']['detected'] or LIMIT.search(query)
            or _SAFEGUARD.search(query) or screen_safety_risk(query).risk_level != 'none_observed'):
        return 'outside_routine_scope'
    scope = info['route']['allowed_families']
    if scope and FAMILY not in scope:
        return 'skill_outside_scope'
    if not canonical(query) or canonical(query) in {'嗯', '嗯嗯', '哦', '啊', 'uh', 'hmm', 'um'}:
        return 'needs_clarification'
    return None


def select(corpus, filters):
    """OR among values, AND across fields. tags_all is an explicit intersection.

    Hard selectors accept controlled names only. Synonyms can influence rank
    but ambiguous names never silently broaden a hard constraint.
    """
    scope = set(range(len(corpus.units)))
    for key, values in filters.items():
        if key in {'tags', 'tags_zh', 'tags_en', 'tags_all'}:
            table = corpus.lexicon.lookup['tags' if key == 'tags_all' else key]
            groups = [corpus.lexicon.parents.get(table.get(canonical(v)), set()) for v in values]
            if any(not g for g in groups):
                return frozenset()
            scope.intersection_update(set.intersection(*groups) if key == 'tags_all' else set.union(*groups))
        else:
            def accepted(i):
                row, s = corpus.units[i]
                if key == 'area':
                    return s['area'] in values or s['area_zh'] in values
                if key == 'code':
                    return s['code'] in {v.upper() for v in values}
                if key in {'skill_id', 'skill_step'}:
                    return any((l['id'] if key == 'skill_id' else f"{l['id']}.{l['step']}") in values
                               for l in s['skill_links'])
                if key == 'risk_scope':
                    return s['risk_scope'] in values
                return row.get(key) in values
            scope = {i for i in scope if accepted(i)}
    return frozenset(scope)
