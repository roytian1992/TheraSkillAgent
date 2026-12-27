"""Use the selected supervision corpus for grounded Skill proposals and support."""
from __future__ import annotations

from copy import deepcopy
import re

from theraskill_agent.indexing import supervision_context
from theraskill_agent.indexing.supervision import is_profile, rerank
from theraskill_agent.indexing.supervision.scope import gate, understand
from theraskill_agent.indexing.supervision.search import DEFAULT, open_corpus
from theraskill_agent.query_understanding import normalize_query
from .skill_grounding import STEPS, STOP, policy

_STOP = re.compile(r"\b(?:stop asking|stop (?:the |this )?(?:conversation|chat|session)|"
                   r"end (?:this |the )?(?:conversation|session|chat)|leave me alone|"
                   r"(?:don'?t|do not) want to (?:talk|continue) (?:anymore|any more))\b"
                   r"|(?:^|\s)(?:please )?stop[! .]*$|别继续问|就说到这|先不聊了", re.I)
_LISTEN = re.compile(
    r"\b(?:just (?:want (?:you |someone )?to )?(?:listen|be heard|vent)|hear me out|"
    r"(?:no|without) (?:more |any )?(?:advice|suggestions|solutions|tips)|"
    r"(?:don'?t|do not|not looking for|not asking for).{0,22}\b(?:advice|suggestions|solutions|fix it|tell me what to do)|"
    r"(?:stay|sit) with me.{0,30}(?:explain|details)|(?:need|want) someone to listen)\b"
    r"|只想说说|听我(?:说|讲)完|不需要(?:你)?(?:再)?(?:建议|办法)|别出主意|不要建议", re.I)
_DECLINE = re.compile(
    r"\b(?:not ready (?:for|to)|(?:don'?t|do not|won'?t|rather not|not willing to).{0,14}"
    r"(?:try|practice|exercise|continue|do (?:it|this|that)|discuss|talk about|share|go into)|"
    r"skip (?:that|this|the exercise)|(?:stop|pause) (?:this |the )?(?:exercise|activity))\b"
    r"|不想再试|不想继续练|先不想说|不想聊这个|不想谈这个|别再做这个|先不做这个", re.I)
_REPAIR = re.compile(r"\b(?:you(?:'ve)? (?:misunderstood|got (?:it|that|me) wrong)|"
                     r"that(?:'s| is) not what I (?:meant|said)|I (?:didn'?t|did not) say that)\b", re.I)
_ASK_ADVICE = re.compile(r"想听建议|给我(?:一点|点)?建议|有什么办法|帮我想办法|怎么做|给点建议|"
                         r"\b(?:want (?:some )?advice|give me (?:some )?advice|what (?:can|should) I do|"
                         r"(?:please )?suggest|any suggestions|how (?:do|can) I)\b", re.I)
_NEXT = re.compile(r"(?:next(?: step)?|let'?s (?:go on|continue|move on)|please continue|"
                   r"(?:I am|I'm) ready to continue|go ahead|continue|下一步|继续|接着刚才的步骤(?:继续)?)[。.! ]*", re.I)


def boundary(text):
    clean = normalize_query(text)
    if STOP.search(clean) or _STOP.search(clean):
        return 'stop'
    if _REPAIR.search(clean):
        return 'repair'
    if _LISTEN.search(clean):
        return 'listen'
    if _DECLINE.search(clean):
        return 'decline'
    state = policy(clean, {})[0]
    return state if state in {'repair', 'listen', 'decline'} else 'none'


def selected_supervision():
    from theraskill_agent.resources import active_index
    active = active_index()
    return active if active and is_profile(active[1]) else None


def configured_release():
    """Do not use a historical resource or an arbitrary general-purpose index."""
    selected = selected_supervision()
    return selected[1]['index_id'] if selected else 'supervision-unconfigured'


class SupervisionLibrary:
    def __init__(self, selection):
        directory, manifest = selection
        self.identity = manifest['index_id']
        self.sha = manifest['input']['knowledge_sha256']
        self.corpus = open_corpus(directory, manifest)
        if self.corpus.matrix is None:
            raise ValueError('Skill grounding requires the hybrid BGE-M3 supervision index')

    def _empty(self, condition, reason):
        return dict(retrieval_mode='skipped_boundary' if reason.startswith('user_boundary_')
                    else 'supervision_bypass', skip_reason=reason, warnings=[reason], items=[],
                    source_index_id=self.identity, knowledge_sha256=self.sha, study_condition=condition,
                    skill_state=None, candidate_card=None)

    def _bound(self, previous, condition):
        if not isinstance(previous, dict):
            return False
        key, step = previous.get('card'), previous.get('step')
        return (previous.get('resource') == self.identity and previous.get('condition') == condition
                and isinstance(key, str) and key in STEPS and type(step) is int and 0 <= step < len(STEPS[key]))

    def _state(self, text, previous, condition):
        if re.search(r'\b(?:switch topics?|change the subject|talk about something else)\b', text, re.I):
            return 'reset', None, 0
        if condition == 'examples_only':
            return ('reset' if policy(text, {})[0] == 'reset' else 'fresh'), None, 0
        previous = previous if isinstance(previous, dict) else {}
        key = previous.get('card')
        step = previous.get('step')
        if not self._bound(previous, condition):
            previous = {}
        if _NEXT.fullmatch(text):
            if previous:
                if step + 1 < len(STEPS[key]):
                    return 'continue', key, step + 1
                return 'exit', None, 0
            return 'unbound', None, 0
        if re.search(r'\b(?:tried|did that).{0,38}\b(?:did not work|didn.t work|didn.t help|no change)\b', text, re.I):
            return 'retry', 'retry-after-setback', 0
        return policy(text, previous)

    def _joint_candidate(self, ranked, scores, logits):
        """Only propose an entry step supported by the leading principle.

        A cross-encoder match or agreement with the best Skill cosine is
        required as a second signal. Exact tag matches alone never start a
        Skill. These are development thresholds, not a consent decision.
        """
        if not ranked or not scores:
            return None
        pos, _, parts = ranked[0]
        if parts[0] < .62:
            return None
        leading = self.corpus.units[pos][1]
        candidates = [link['id'] for link in leading['skill_links']
                      if link['step'] == 1 and link['id'] in scores]
        if not candidates:
            return None
        key = max(candidates, key=scores.get)
        dense_agrees = scores[key] >= max(.58, max(scores.values()) - .06)
        pair_agrees = scores[key] >= .50 and logits.get(pos, float('-inf')) >= 0
        # A strong and unambiguous first-stage match can corroborate a
        # moderate card similarity when the optional ranker is disabled.
        unique = not logits and len(ranked) == 1 and parts[0] >= .66 and scores[key] >= .55
        return key if dense_agrees or pair_agrees or unique else None

    def _apply_step(self, ranked, links):
        """Reorder only supported members of the same retrieved prefix."""
        if not links or not ranked:
            return ranked
        floor = max(DEFAULT.weak_floor, max(parts[0] for _, _, parts in ranked) - .12)
        result = []
        for pos, score, parts in ranked:
            if pos in links and parts[0] >= floor:
                parts = (*parts[:3], DEFAULT.step, *parts[4:])
                score += DEFAULT.step
            result.append((pos, score, parts))
        # Preserve the common ranking in the absence of a step preference.
        return sorted(result, key=lambda hit: -hit[1])

    def search(self, query, limit, *, utterance='', previous=None, condition='joint'):
        if condition not in {'examples_only', 'skill_only', 'joint', 'independent'}:
            raise ValueError('Unsupported support retrieval condition')
        info = understand(query)
        text = normalize_query(utterance or query)
        reason = gate(info) or gate(understand(text))
        if reason:
            return self._empty(condition, reason)
        state = boundary(text)
        if state != 'none':
            return self._empty(condition, 'user_boundary_' + state)
        mode, key, step = self._state(text, previous, condition)
        if mode in {'exit', 'reset', 'unbound'}:
            reason = {'exit': 'completed_skill', 'reset': 'topic_changed',
                      'unbound': 'no_matching_previous_skill'}[mode]
            return self._empty(condition, reason)
        corpus = self.corpus
        question = info['normalized_query']
        # Preserve the latest wording for bilingual tag resolution. A bare
        # continuation can advance a bound step but is never a topic query.
        if (text != question and text not in question and not _NEXT.fullmatch(text)
                and mode != 'continue' and len(text) + len(question) < 4094):
            question = normalize_query(text + ' ' + question)
        has_topic = not _NEXT.fullmatch(question)
        if has_topic and info['needs_clarification'] and not corpus.lexicon.match(question):
            return self._empty(condition, 'needs_clarification')
        if not has_topic and mode != 'continue':
            return self._empty(condition, 'needs_clarification')
        vector = corpus.encode([question])[0] if has_topic else None
        ranked, logits, signals = [], {}, None
        context = {'enabled': False}
        if has_topic and (condition != 'skill_only' or supervision_context.enabled()):
            signals = corpus.channels(question, vector)
            if mode in ('continue', 'retry') and self._bound(previous, condition):
                # Short replies to an already bound activity lack the domain
                # vocabulary expected of a standalone retrieval question.
                context = {'enabled': False, 'reason': 'bound_followup'}
            else:
                context = supervision_context.inspect(corpus, vector, signals)
            if not context.get('keep', True):
                return {**self._empty(condition, 'context_mismatch'), 'context': context}
        if condition != 'skill_only' and has_topic:
            ranked = corpus.rank(signals, 'full', limit=rerank.DEPTH)
            ranked, logits = rerank.apply(corpus, question, signals, ranked, port=rerank.configured_port())
        scores, winner, semantic = {}, None, None
        if condition != 'examples_only' and has_topic:
            scores = corpus.card_scores(vector)
            if _ASK_ADVICE.search(text):
                for excluded in ('listening-space', 'pause-scope', 'company-without-disclosure'):
                    scores.pop(excluded, None)
            semantic = max(scores, key=scores.get)
            if mode == 'fresh':
                if condition == 'joint':
                    if not any(t['exact'] for t in signals.matched):
                        winner = self._joint_candidate(ranked, scores, logits)
                    key = winner
                elif scores[semantic] >= .69:
                    key = semantic
        candidate = corpus.by_card.get(key)
        current = (key, step + 1) if candidate and condition == 'joint' else None
        links = set(corpus.links.get(current, ()))
        neighbors = {r[0] for r in ranked}
        items, warnings = [], []
        if signals and condition != 'skill_only':
            ranked = self._apply_step(ranked, links)
            take = max(1, min(int(limit), 6))
            items = corpus.render(ranked[:take], signals, include_links=(condition == 'joint'))
            if not items:
                warnings.append('insufficient_match')
        linked = [x for x in items if x.get('step_link')]
        move = STEPS[key][step] if candidate else None
        card = None
        if candidate:
            card = {k: candidate[k] for k in ('id', 'title', 'goal', 'enter', 'skip', 'exit', 'repair')}
            if condition != 'joint':
                status = 'disabled_for_condition'
            elif not links:
                status = 'no_linked_candidates'
                warnings.append('skill_step_has_no_linked_candidates')
            elif not linked:
                status = 'links_not_returned'
                warnings.append('skill_step_links_not_returned')
            else:
                status = 'candidate_links'
            card.update(current_step=candidate['steps'][step], current_move=move,
                        step_link_status=status, step_link_count=len(links),
                        returned_step_link_count=len(linked))
        return dict(
            retrieval_mode='support_supervision_' + condition, study_condition=condition,
            source_index_id=self.identity, knowledge_sha256=self.sha, warnings=warnings, items=items,
            candidate_card=deepcopy(card), semantic_card=semantic, joint_card=winner,
            context=context, reranker=dict(weights=rerank.WEIGHTS if logits else None, pairs=len(logits)),
            card_score=scores.get(key), linked_neighbors=sorted(
                corpus.units[i][0]['release_unit_id'] for i in links & neighbors),
            skill_state=dict(mode=mode, card=key, step=step, move=move, resource=self.identity, condition=condition),
            channel_counts=dict(principles=len(items), tags=sum(bool(i.get('matched_tags')) for i in items),
                                linked=len(linked)),
        )
