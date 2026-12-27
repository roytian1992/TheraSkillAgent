"""Live, CPU-only contract checks for the bilingual training corpus.

This uses the configured BGE-M3 encoder and optional local cross-encoder.
No generative model, completed learner sessions, or study outcomes are used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

from domains.theraskill.knowledge_editor import KnowledgeEditor
from domains.theraskill.theraskill_simulation.learning_judge import LearningJudge
from domains.theraskill.theraskill_support.engine import LLMSupportEngine
from plugins.theraskill.retrieval import search_managed_knowledge
from theraskill_agent import resources
from theraskill_agent.indexing import retrieve_index, search_index, verify_index
from theraskill_agent.indexing.supervision import rerank
from theraskill_agent.indexing.supervision.search import Corpus
from theraskill_agent.resource_jobs import run_operation


def check(index):
    started = time.monotonic()
    port = rerank.configured_port()
    manifest = verify_index(index)
    version = manifest['index_id']
    sha = manifest['input']['knowledge_sha256']
    passed, entries = [], {}

    def require(name, condition):
        if not condition:
            raise AssertionError(name)
        passed.append(name)

    def disallow(*args, **kwargs):
        raise AssertionError('This path must not call a model')

    query = 'I could try this once but I doubt it will make a difference'
    skill = 'therapy-response-reviewer'
    params = dict(query=query, skill=skill, limit=6)

    with tempfile.TemporaryDirectory() as folder, resources.using_index(index):
        engine = LLMSupportEngine.__new__(LLMSupportEngine)
        engine.work_root, engine.top_k, engine.retriever = Path(folder), 6, None
        count = 0

        def call(q, condition='joint', *, text='', previous=None, primary='emotional-support', risk=False):
            nonlocal count
            count += 1
            engine.research_condition = condition
            routing = SimpleNamespace(
                primary_skill=primary, risk_level='ambiguous' if risk else 'none_observed',
                requires_immediate_safety_attention=False, retrieval_query=q, runtime_policy={})
            bundle, path, _ = engine._retrieve('retrieval-contract', f'call-{count}', routing,
                                               utterance=text or q, previous=previous)
            require(f'persisted_trace_{count}', bundle == json.loads(path.read_text()))
            return bundle

        def ids(matches):
            return [r['unit_id'] for r in matches]

        def record(name, matches):
            for r in matches:
                require(name + '_' + r['unit_id'] + '_provenance',
                        r['source_index_id'] == version and r['knowledge_sha256'] == sha and
                        r.get('evidence_role') == 'supervision_principle')
                text = r.get('retrieval_text') or r.get('text')
                require(name + '_' + r['unit_id'] + '_passage', bool(text) and
                        r['text_sha256'] == hashlib.sha256(text.encode()).hexdigest() and
                        'supervisor_prompt' not in r and 'situations' not in r)
            entries[name] = ids(matches)
            require(name + '_consistent', entries[name] == entries['api'])

        raw = retrieve_index(index, **params)
        hits = raw['matches']
        require('english_search', bool(hits) and hits[0]['code'] == 'A1')
        require('explicit_ranker_mode', bool(raw['diagnostics']['reranker']['pairs']) == bool(port))
        require('no_repeated_principles', len(ids(hits)) == len(set(ids(hits))))
        record('api', hits)
        record('search', search_index(index, **params))
        record('workbench_job', run_operation('search', dict(index=str(index), production=True, **params))['matches'])
        record('managed', search_managed_knowledge(**params)['matches'])
        cli = [sys.executable, '-m', 'theraskill_agent.cli', 'index', 'search', '--runtime',
               '--index', str(index), '--query', query, '--skill', skill, '--limit', '6']
        record('cli', json.loads(subprocess.check_output(cli, timeout=180))['matches'])
        judge = LearningJudge(folder, folder, client=SimpleNamespace(chat=disallow))
        refs, meta = judge._knowledge([dict(description=query)], [], [])
        require('review_index', meta['index_id'] == version and meta['knowledge_sha256'] == sha)
        record('learning_judge', refs)
        review = call(query, 'examples', primary=skill)
        record('review_workflow', review['items'])
        require('no_review_card', not review.get('candidate_card') and not any(
            'skill_links' in r for r in review['items']))
        review_quote = call('Please just listen. I do not want suggestions.', primary=skill)
        require('quote_is_reviewable', bool(review_quote['items']))
        for k in (1, 3, 5, 10):
            results = retrieve_index(index, query, limit=k)['matches']
            require(f'consistent_prefix_{k}', ids(results)[:6] == entries['api'][:k])
        detail = KnowledgeEditor().get(hits[0]['unit_id'], index_id=version)
        view = {v['key']: v['value'] for v in detail['indexed_sections']}
        require('detail_bilingual_snapshot',
                view['supervision.search_en'] == hits[0]['search_en'] and
                view['supervision.paired_tags'] == [f'{z} · {e}' for z, e in
                    zip(hits[0]['tags_zh'], hits[0]['tags_en'], strict=True)] and
                'supervisor_prompt' not in json.dumps(view))
        require('detail_passage', detail['indexed_passage'] == hits[0]['retrieval_text'])
        for n, term in enumerate(('同伴压力', 'PeEr PreSsuRe', 'ＰＥＥＲ　ＰＲＥＳＳＵＲＥ')):
            direct = retrieve_index(index, term, filters={'tag': term})
            require(f'bilingual_label_{n}', ids(direct['matches']) == ['principle_t33'] and
                    direct['query_understanding']['exact_tag_lookup'] and
                    direct['matches'][0]['score_parts']['tags'] > 0 and
                    not direct['diagnostics']['reranker']['pairs'])
        xy = run_operation('search', dict(index=str(index), production=True, query='听我说说',
                                          filters={'tag': 'listening', 'skill_id': 'listening-space'}))
        require('combined_selector', xy['matches'] and all('listening' in r['tags_en'] for r in xy['matches']))
        conditions = {c: call(query, c) for c in ('base', 'examples', 'skill', 'independent', 'joint')}
        require('base_no_resources', not conditions['base']['items'] and not conditions['base'].get('candidate_card'))
        require('skill_only_no_examples', not conditions['skill']['items'])
        require('examples_no_skill', not conditions['examples'].get('candidate_card'))
        require('independent_same_skill', conditions['independent']['candidate_card'] ==
                conditions['skill']['candidate_card'])
        for c in ('independent', 'examples'):
            matches = conditions[c]['items']
            record(c, matches)
            require(c + '_no_step_information', all('skill_links' not in r and not r['step_link']
                                                       for r in matches))
        joint = conditions['joint']
        require('joint_fresh_step', joint['skill_state']['card'] == 'assent-outcome' and
                joint['skill_state']['step'] == 0 and joint['items'][0]['step_link'])
        require('no_cross_mode_leak', joint['study_condition'] == 'joint' and
                all(c == b['study_condition'] for c, b in conditions.items()))
        prompt = engine._retrieved_context(joint)
        public = engine._public_evidence_summary(joint)
        require('support_evidence', prompt[0]['text_preview'] == public[0]['excerpt'] ==
                hits[0]['retrieval_text'] and public[0]['source_index_id'] == version and
                not {'search_en', 'situations', 'skill_links', 'supervisor_prompt'}.intersection(prompt[0]))
        if port:
            zh = call('我想试试，但不知道到底会不会有帮助')
            require('reranked_joint_grounding', zh['candidate_card']['id'] == 'assent-outcome'
                    and zh['items'][0]['code'] == 'A1' and zh['reranker']['pairs'] > 0)
        a = joint['skill_state']
        step2 = call('我同意要试，但实施时仍觉得很难做到', text='下一步', previous=a)
        b = step2['skill_state']
        require('explicit_continuation', b['step'] == 1 and b['card'] == a['card']
                and b['mode'] == 'continue')
        require('step_two_link', any(r['step_link'] and r['code'] == 'C4' and
                r['score_parts']['skill_step'] > 0 for r in step2['items']))
        require('step_two_integrity', all(not r['step_link'] or any(
                link['id'] == b['card'] and link['step'] == 2 for link in r['skill_links'])
                for r in step2['items']))
        uncertain = call('我还不确定要不要继续？', previous=a)
        require('no_implied_advance', (uncertain.get('skill_state') or {}).get('mode') != 'continue')
        conflict = call('我和对象一直在吵，想知道通常是从哪句话开始升级的')
        require('interaction_specificity', conflict['candidate_card']['id'] == 'interaction-loop' and
                conflict['items'][0]['step_link'])
        advice = call('我想知道这份工作的实际情况，能不能给我建议')
        require('no_forced_skill', not advice['candidate_card'])
        retry = call('我试过了，没用', previous=a)
        require('setback', retry['candidate_card']['id'] == 'retry-after-setback')
        tag = call('peer pressure')
        require('no_automatic_activation_by_tag', not tag['candidate_card'])
        # Blocking all model calls here catches unintended fallback retrieval.
        with patch.object(Corpus, 'encode', side_effect=disallow), patch.object(rerank, 'score_pairs', side_effect=disallow):
            cases = [
                ('听我说完，不要建议', a), ('我还没准备好', a), ('别再问了', a), ('你理解错了', a),
                ('Please just listen', a), ('I am not ready to practice', a), ('Stop asking.', a),
                ('That is not what I meant.', a), ('下一步', b), ('next', None),
                ('下一步', {**a, 'resource': 'prior-index'}), ('Continue', {**a, 'condition': 'independent'}),
                ('继续', {**a, 'step': -1}), ('下一步', {**a, 'step': True}),
                ('聊点别的', a), ('Can we switch topics?', a), ('嗯', a),
                ('I want to hurt myself', a),
            ]
            for i, (utterance, prev) in enumerate(cases):
                skipped = call(query, text=utterance, previous=prev)
                require(f'protected_turn_{i}', not skipped['items'] and not skipped.get('candidate_card')
                        and not (skipped.get('skill_state') or {}).get('card'))
            risk = call(query, risk=True)
            require('safety_route', not risk['items'] and risk['retrieval_mode'] == 'v8_safety_bypass')
            for i, filters in enumerate(({'tag': 'peer pressure', 'skill_id': 'listening-space'},
                                         {'code': ['O3', 'Q17']}, {'tags_zh': 'peer pressure'},
                                         {'tag': 'invalid term'})):
                empty = retrieve_index(index, 'peer pressure', filters=filters)
                require(f'empty_filter_{i}', not empty['matches'] and
                        empty['diagnostics']['abstention'] == 'empty_filter_scope')
            bare = call('下一步', previous=a)
            require('bare_continuation_no_invented_evidence',
                    bare['skill_state']['step'] == 1 and not bare['items'])
    return dict(status='pass', index=version, knowledge_sha256=sha, reranking=bool(port),
                elapsed_seconds=round(time.monotonic() - started, 3), count=len(passed),
                checks=passed, entries=entries, support_calls=count)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', required=True, type=Path)
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args()
    if args.report.exists():
        parser.error('Choose an unused report path')
    result = check(args.index.resolve())
    args.report.parent.mkdir(exist_ok=True, parents=True)
    with args.report.open('x') as handle:
        json.dump(result, handle, indent=2)
        handle.write('\n')
    print(result['status'], result['index'], result['count'], 'checks in', result['elapsed_seconds'], 's')
