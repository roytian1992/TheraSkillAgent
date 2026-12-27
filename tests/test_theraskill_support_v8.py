from pathlib import Path
from types import SimpleNamespace

import pytest

from domains.theraskill.theraskill_support.engine import LLMSupportEngine


def test_turn_preferences():
    from domains.theraskill.skill_grounding import policy
    previous = {'mode':'decline','card':'pause-scope','step':0}
    assert policy('好的',previous)[0]=='listen'
    assert policy('只想听你给建议',previous)[0]=='fresh'
    assert policy('你理解错了',previous)[0]=='repair'
    assert policy('下一步',{'card':'first-step','step':0})==('continue','first-step',1)
    assert policy('下一步',{'card':'first-step','step':2})[0]=='exit'


def test_explicit_user_boundary_skips_ordinary_retrieval(tmp_path):
    """Listening/declining turns must not expose unrelated evidence."""
    from types import SimpleNamespace

    engine = LLMSupportEngine.__new__(LLMSupportEngine)
    engine.work_root = tmp_path
    engine.top_k = 6
    engine.retriever = None
    route = SimpleNamespace(
        primary_skill="emotional-support",
        risk_level="none_observed",
        requires_immediate_safety_attention=False,
        retrieval_query="user stress",
        runtime_policy={"route": "boundary", "boundary_state": "listen"},
    )

    bundle, path, _ = engine._retrieve("session", "job", route, utterance="只想让你听我说")

    assert path.is_file()
    assert bundle["retrieval_mode"] == "skipped_boundary"
    assert bundle["skip_reason"] == "user_boundary_listen"
    assert bundle["items"] == []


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


def test_stateful_step_requires_affirmative_continuation_and_respects_questions():
    from domains.theraskill.skill_grounding import policy

    previous = {'mode': 'fresh', 'card': 'first-step', 'step': 0}
    assert policy('我准备好了，可以推进下一步', previous) == ('continue', 'first-step', 1)
    assert policy('我愿意继续刚才的练习', previous) == ('continue', 'first-step', 1)
    assert policy('下一步是什么？', previous)[0] == 'fresh'
    assert policy('我不确定要不要继续下一步', previous)[0] == 'fresh'
    assert policy('你刚才说“下一步”，我还没准备好', previous)[:2] == ('decline', 'pause-scope')
    assert policy('我可以继续吗？', previous)[0] == 'fresh'


def test_research_conditions_reach_the_actual_response_payload(monkeypatch, tmp_path):
    import json
    import re
    from types import SimpleNamespace
    from domains.theraskill.theraskill_support.contracts import RoutingDecision
    import domains.theraskill.theraskill_llm as llm

    sent = []
    def respond(system, payload, **_options):
        sent.append((system, payload))
        return json.dumps({"response_text": "先核对你想谈的主题。", "presentation_mode": "conversation",
                           "structured_content": {}})
    def checked_response(client, system, payload, **options):
        result = json.loads(client.chat(system, payload, **options))
        if options.get("validate"):
            options["validate"](result)
        return result
    monkeypatch.setattr(llm, "chat_json_with_repair", checked_response)
    conditions = ("base", "examples", "skill", "independent", "joint")
    seen = {}
    for condition in conditions:
        engine = LLMSupportEngine.__new__(LLMSupportEngine)
        engine.client = SimpleNamespace(model="test-condition-model", chat=respond)
        engine.response_prompt = "Frozen common response prompt"
        engine.max_runtime_prompt_tokens = 12000
        engine.research_condition = condition
        engine.estimate_prompt_tokens = lambda value: len(str(value)) // 4
        engine._skill_context = lambda skill: {"instruction": "RESEARCH SKILL FIXTURE"}
        record = SimpleNamespace(output_language="zh")
        route = RoutingDecision(primary_skill="emotional-support", task_type="support",
            detected_language="zh", risk_level="none_observed", retrieval_query="当前主题",
            user_intent_summary="用户说明主题")
        bundle = {"retrieval_mode": "support_v8_joint", "study_condition": condition,
                  "candidate_card": {"id": "fixture-step", "current_move": "reflect"},
                  "skill_state": {"mode": "fresh", "card": "fixture-step", "step": 0},
                  "items": [{"release_unit_id": "example-1", "text_preview": "fixture example",
                             "evidence_role": "style_example"}]}
        engine._respond(record, route, bundle, "用户当前输入", None, [],
                        {"applied": False}, 0, {"items": []})
        seen[condition] = sent[-1][1]

    for condition, payload in seen.items():
        assert sent[conditions.index(condition)][0] == "Frozen common response prompt"
        assert payload["retrieved_context"] == ([] if condition in {"base", "skill"} else
                                                 LLMSupportEngine._retrieved_context({"items": [
                                                     {"release_unit_id": "example-1", "text_preview": "fixture example",
                                                      "evidence_role": "style_example"}]}))
        assert bool(payload["skill_guidance"]) == (condition in {"skill", "independent", "joint"})
        assert (payload["optional_research_card"] is not None) == (condition in {"skill", "independent", "joint"})
    assert all(seen[condition]["routing"] == seen["base"]["routing"] for condition in conditions)
    assert all(seen[condition]["latest_user_message"] == "用户当前输入" for condition in conditions)


def test_authored_boundary_set_handles_quoted_questioned_and_reversed_yes():
    from domains.theraskill.skill_grounding import policy

    previous = {'mode': 'fresh', 'card': 'first-step', 'step': 0}
    examples = [
        ('你能等我说了再做下一步吗？', False),
        ('下一步？', False),
        ('我准备好了会告诉你，下一步先等等。', False),
        ('我不想进入下一步。', False),
        ('之前说可以进入下一步的是她。', False),
        ('先看看下一步的说明，暂时别开始。', False),
        ('“好，那我们继续上一步。”', False),
        ('可以推进下一步，不过我改变主意了。', False),
        ('下一步', True),
        ('请推进下一步。', True),
        ('好，那我们继续上一步。', True),
        ('我考虑好了，咱俩接着刚才的步骤往下走。', True),
        ('没问题，就按刚才说的继续吧。', True),
        ('我决定继续刚才的步骤。', True),
    ]
    for text, expected in examples:
        actual = policy(text, previous)[0] in {'continue', 'exit'}
        assert actual is expected, (text, actual, expected)


@pytest.fixture
def installed_library(tmp_path, monkeypatch):
    """Exercise the real packaged index, using its own stored keys as queries."""
    from theraskill_agent import resources
    from domains.theraskill.supervision_support import SupervisionLibrary
    from scripts.release_source import SUPERVISION_PACKAGES

    monkeypatch.setenv('THERASKILL_AGENT_ROOT', str(tmp_path))
    monkeypatch.delenv('THERASKILL_SUPERVISION_RERANK_PORT', raising=False)
    monkeypatch.delenv('THERASKILL_SUPERVISION_CONTEXT', raising=False)
    for rel, checksum in SUPERVISION_PACKAGES.items():
        resources.install_package(Path(__file__).parents[1] / rel, expected_sha256=checksum)
    resources.activate_index('tsa-supervision-bge-m3', knowledge='tsa-supervision-zh-en')
    lib = SupervisionLibrary(resources.active_index())
    corpus = lib.corpus
    texts = [s['search_en'] for _, s in corpus.units]

    def stored(inputs, config=None):
        return [corpus.matrix[len(corpus.units) + texts.index(q)] for q in inputs]

    monkeypatch.setattr(corpus, 'encode', stored)
    return lib


def test_selected_index_drives_support(installed_library, tmp_path):
    lib = installed_library
    engine = LLMSupportEngine.__new__(LLMSupportEngine)
    engine.work_root, engine.top_k, engine.retriever = tmp_path, 5, None
    query = lib.corpus.units[lib.corpus.lookup['principle_a1']][1]['search_en']
    route = SimpleNamespace(primary_skill='emotional-support', risk_level='none_observed',
                            requires_immediate_safety_attention=False, retrieval_query=query)
    bundle, path, _ = engine._retrieve('s', 'job', route)
    assert path.is_file()
    assert bundle['items'][0]['code'] == 'A1'
    assert bundle['candidate_card']['id'] == 'assent-outcome'
    assert bundle['candidate_card']['current_move'] == 'check'
    assert bundle['candidate_card']['returned_step_link_count'] == 1
    assert engine._public_evidence_summary(bundle)[0]['source_index_id'] == lib.identity
    assert len(lib.corpus.cards) == 62 and len(lib.corpus.units) == 362
    assert engine._retrieve('s', 'stop', route, utterance='我不想继续谈了')[0]['items'] == []
    route.risk_level = 'ambiguous'
    assert engine._retrieve('s', 'risk', route)[0]['retrieval_mode'] == 'v8_safety_bypass'


def test_versioned_steps(installed_library):
    lib = installed_library
    query = lib.corpus.units[lib.corpus.lookup['principle_a1']][1]['search_en']
    state = lib.search(query, 5)['skill_state']
    assert state['move'] == 'check'
    next_step = lib.search('下一步', 5, previous=state)
    assert next_step['skill_state']['move'] == 'clarify'
    assert not next_step['items']
    for reply in ('我不想试这个练习', 'Just listen', 'I did not say that'):
        blocked = lib.search(query, 5, utterance=reply, previous=state)
        assert not blocked['items'] and not blocked['candidate_card']
        assert not lib.search('继续', 5, previous=blocked['skill_state'])['candidate_card']


def test_indexed_resource_conditions(installed_library):
    lib = installed_library
    q = lib.corpus.units[lib.corpus.lookup['principle_a1']][1]['search_en']
    examples, skill, independent, joint = [lib.search(q, 5, condition=c)
                                           for c in ('examples_only', 'skill_only', 'independent', 'joint')]
    assert not examples['candidate_card'] and not examples['skill_state']['card']
    assert examples['items'] == independent['items'] and not skill['items']
    assert skill['candidate_card'] == independent['candidate_card']
    assert not any('skill_links' in r for r in examples['items'])
    assert joint['candidate_card']['id'] == 'assent-outcome'
    assert joint['items'][0]['step_link'] and not independent['items'][0]['step_link']
    assert independent['study_condition'] == 'independent' and joint['study_condition'] == 'joint'


def test_support_configuration_ignores_historical_directory(tmp_path, monkeypatch):
    from domains.theraskill.services.support_api.app import SupportAPISettings

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    monkeypatch.setenv("THERASKILL_KNOWLEDGE_RELEASE_ID", "unrelated")
    monkeypatch.setenv("THERASKILL_V8_DIR", str(tmp_path))
    (tmp_path / "manifest.json").write_text('{"format":"support-v8-joint"}')
    assert SupportAPISettings().knowledge_release_id == "supervision-unconfigured"
    assert SupportAPISettings(knowledge_release_id="custom").knowledge_release_id == "custom"
