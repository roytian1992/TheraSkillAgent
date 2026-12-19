import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from domains.theraskill.theraskill_support.engine import LLMSupportEngine


@pytest.mark.skipif(not os.getenv('THERASKILL_V8_DIR'), reason='private local resource required')
def test_installed_support_v8(tmp_path):
    e = LLMSupportEngine.__new__(LLMSupportEngine)
    e.work_root, e.top_k, e.retriever = tmp_path, 5, None
    r = SimpleNamespace(primary_skill='emotional-support', risk_level='none_observed',
                        requires_immediate_safety_attention=False)
    for query, expected in [('不想说细节，只想有人陪我', 'company-without-disclosure'),
                            ('我想把复习任务拆成第一步', 'first-step')]:
        r.retrieval_query = query
        bundle, path, _ = e._retrieve('s', 'job', r)
        assert path.is_file() and bundle['candidate_card']['id'] == expected
        assert bundle['candidate_card']['current_move']
        assert bundle['candidate_card']['step_link_count'] >= bundle['candidate_card']['returned_step_link_count']
        assert len({x['dedup_family'] for x in e._retrieved_context(bundle)}) == 5
        assert e._public_evidence_summary(bundle)[0]['source_index_id'] == e.retriever.identity
    assert len(e.retriever.cards) == 62
    assert len(e.retriever.docs) == 3199
    r.retrieval_query = '我不想继续谈了'
    assert e._retrieve('s','stop',r)[0]['items'] == []
    r.risk_level = 'ambiguous'
    r.retrieval_query = '生活压力'
    assert e._retrieve('s','risk',r)[0]['retrieval_mode'] == 'v8_safety_bypass'


def test_turn_preferences():
    from domains.theraskill.skill_grounding import policy
    previous = {'mode':'decline','card':'pause-scope','step':0}
    assert policy('好的',previous)[0]=='listen'
    assert policy('只想听你给建议',previous)[0]=='fresh'
    assert policy('你理解错了',previous)[0]=='repair'
    assert policy('下一步',{'card':'first-step','step':0})==('continue','first-step',1)
    assert policy('下一步',{'card':'first-step','step':2})[0]=='exit'


@pytest.mark.skipif(not os.getenv('THERASKILL_V8_DIR'), reason='private local resource required')
def test_grounded_steps():
    from domains.theraskill.support_v8 import Library, resource_dir
    lib = Library(resource_dir())
    a = lib.search('我想把复习任务拆成第一步', 5)
    b = lib.search('下一步', 5, previous=a['skill_state'])
    assert b['skill_state']['move']=='plan'
    c = lib.search('我不想试这个练习', 5, previous=b['skill_state'])
    assert c['skill_state']['mode']=='decline'
    d = lib.search('嗯', 5, previous=c['skill_state'])
    assert d['skill_state']['mode']=='listen'
    assert not any(set(lib.docs[lib.positions[i['release_unit_id']]]['move']) & {'plan','suggestion','coping'} for i in d['items'])
    assert lib.search('只想听你给建议',5,previous=d['skill_state'])['skill_state']['card']!='listening-space'


def test_policy_handles_natural_boundary_paraphrases_and_stateful_continuation():
    from domains.theraskill.skill_grounding import policy

    assert policy('这个办法没有效果，我想换一种方式', {})[:2] == ('retry', 'retry-after-setback')
    assert policy('不要给我建议，先听我说完', {})[:2] == ('listen', 'listening-space')
    assert policy('我准备好了，可以推进下一步', {'mode': 'fresh', 'card': 'first-step', 'step': 0}) == ('continue', 'first-step', 1)
    assert policy('现在我想听建议，告诉我下一步', {'mode': 'listen', 'card': 'listening-space', 'step': 0})[0] == 'fresh'
    assert policy('好，但我不想继续这个练习', {'mode': 'fresh', 'card': 'first-step', 'step': 0})[:2] == ('decline', 'pause-scope')
    assert policy('我只是想倾诉，不用急着给方案', {})[:2] == ('listen', 'listening-space')
    assert policy('之前照做了还是没改善', {})[:2] == ('retry', 'retry-after-setback')
    assert policy('你把我想表达的内容说反了', {})[:2] == ('repair', 'accept-correction')
    assert policy('算了换个主题', {})[:2] == ('reset', 'topic-switch')
