"""Within a named annotation system, prioritize explicitly requested label families."""
import re
from .compact_search import ScopedLibrary, method_scope

ALIASES = {
    "mi_method_step": {
        "reflection": r"反映|反射式倾听|\breflections?\b",
        "question": r"提问|问句|\bquestions?\b",
        "therapist_input": r"咨询师输入|therapist[ _]input",
    },
    "change_talk_pattern": {
        "change": r"改变言语|改变语言|change talk",
        "sustain": r"维持言语|维持语言|sustain talk",
    },
    "empathy_quality_rubric": {
        "emotional_reactions": r"情感反应|情绪反应|emotional[ _]reactions?",
        "explorations": r"探索|explorations?",
        "interpretations": r"解释|诠释|interpretations?",
    },
    "thinking_trap_unit": {
        "All-or-nothing thinking": r"全或无|非黑即白|all.or.nothing",
        "Catastrophizing": r"灾难化|catastrophizing",
        "Overgeneralizing": r"过度概括|以偏概全|overgeneralizing",
        "Mind reading": r"读心|mind reading",
    },
}
ALIASES["mi_quality_rubric"] = ALIASES["mi_method_step"]
SUBTYPES = {
    "reflection": {"simple":r"简单|简短|simple", "complex":r"复杂|complex"},
    "question": {"open":r"开放|open", "closed":r"封闭|闭合|closed"},
}


def family(query, topic):
    def matches(options):
        return [key for key, pattern in options.items() if re.search(pattern, query, re.I)]
    targets = matches(ALIASES.get(topic, {}))
    if len(targets) != 1:
        return None
    label, = targets
    if topic == "mi_method_step":
        children = matches(SUBTYPES.get(label, {}))
        if len(children) == 1:
            return label + " / " + children[0]
    return label


class TeachingLibrary(ScopedLibrary):
    def fuse(self, text, matrix, *, lane, topic=None, limit=3, exclude_sources=()):
        if lane != "method":
            return super().fuse(text, matrix, lane=lane, topic=topic, limit=limit, exclude_sources=exclude_sources)
        if not 1 <= limit <= 30:
            raise ValueError("Specify a result limit of 1 to 30")
        scope = topic or method_scope(text)
        target = family(text, scope)
        if target is None:
            return super().fuse(text, matrix, lane=lane, topic=topic, limit=limit, exclude_sources=exclude_sources)
        allowed = {k:label for k,label in self.db.execute(
            "SELECT id,input FROM examples WHERE lane='method' AND topic=?", (scope,))
            if label == target or label.startswith(target+" / ")}
        # All five annotation scopes in this snapshot contain at most 16 labels.
        ranked = super().fuse(text, matrix, lane=lane, topic=scope, limit=30, exclude_sources=exclude_sources)
        hits = [item for item in ranked if item[0] in allowed]
        hits.sort(key=lambda item: allowed[item[0]] != target)
        return hits[:limit]
