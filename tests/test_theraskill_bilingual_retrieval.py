"""Software tests only. Tiny synthetic vectors never enter the live benchmark."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from domains.theraskill.knowledge_editor import KnowledgeEditor
from domains.theraskill.theraskill_llm import OpenAICompatibleEmbeddingClient
from domains.theraskill.supervision_support import SupervisionLibrary
from plugins.theraskill.retrieval import search_managed_knowledge
from theraskill_agent import resources
from theraskill_agent.indexing import plan_index, build_index, search_index, retrieve_index, verify_index
from theraskill_agent.indexing.builder import BuildCancelled
from theraskill_agent.indexing.common import digest, identity, read_json, write_json
from theraskill_agent.indexing.supervision import (
    ALLOWED, AREAS, CARD_FILE, FORBIDDEN, PROFILE, ROUTE, ROLE, UNIT_FORMAT,
)
from theraskill_agent.indexing.supervision.build import KEY_MATRIX, SNAPSHOT
from theraskill_agent.indexing.supervision.rerank import apply, combine, configured_port
from theraskill_agent.indexing.supervision.scope import select, understand
from theraskill_agent.indexing.supervision.search import open_corpus
from theraskill_agent.paths import data_root, resource_root
from theraskill_agent.resource_api import supervision_facets


def example(code, label, tags):
    return {
        'release_unit_id': 'principle_' + code.lower(), 'release_unit_type': 'candidate',
        'quality': {'registry_status': 'candidate', 'release': False, 'human_reviewed': False,
                    'authorship': 'Codex_manual_editorial'},
        'canonical_knowledge_type': ROLE, 'dedup_family': 'therapy_process',
        'content': {'canonical_label': label, 'summary': '合成软件测试正文 ' + code},
        'dataset_distribution': {'software_fixture': 1}, 'language_distribution': {'zh': 1},
        'evidence_tier_distribution': {'editorial_candidate': 1},
        'knowledge_type_distribution': {ROLE: 1},
        'retrieval_policy': {'retrieval_eligible': True, 'embedding_eligible': True, 'default_route': ROUTE},
        'supervision': {
            'schema': UNIT_FORMAT, 'code': code, 'area': 'action', 'area_zh': AREAS['action'],
            'catalog_sha256': identity(read_json(resource_root() / CARD_FILE)),
            'audience': 'psychological_training_supervision', 'risk_scope': 'routine_supervision',
            'allowed_use': ALLOWED, 'forbidden_use': FORBIDDEN,
            'search_en': 'Search description for ' + code, 'situations_are_evidence': False,
            'tags_zh': [z for z, _, _ in tags], 'tags_en': [e for _, e, _ in tags],
            'synonyms': {z: a for z, _, a in tags},
            'situations': [dict(id='scenario_' + code, query='场景入口 ' + code,
                                supervisor_prompt='prompt-must-never-appear', evidence=False)],
            'skill_links': [] if code != 'A1' else [
                dict(id='assent-outcome', step=1, move='check', relation='editorial_reference',
                     automatic_activation=False)],
        },
    }


def rows():
    common = ('行动', 'action', ['行动计划', 'action plan'])
    return [example('A1', '考虑信心', [common, ('意愿', 'willingness', ['愿意试', 'readiness'])]),
            example('B2', '参与团体', [common, ('同伴压力', 'peer pressure', ['随大流', 'peer influence'])])]


def write(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records))
    return path


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setenv('THERASKILL_AGENT_ROOT', str(tmp_path))
    monkeypatch.delenv('THERASKILL_SUPERVISION_RERANK_PORT', raising=False)
    doc = write(data_root() / 'knowledge' / 'test' / 'knowledge.jsonl', rows())
    write_json(doc.parent / 'manifest.json', {'knowledge_sha256': digest(doc)})
    return doc


@pytest.fixture
def software_embeddings(monkeypatch):
    history = []

    def synthetic_vectors(self, texts):
        result = []
        for text in texts:
            history.append(text)
            seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], 'little')
            result.append(np.random.default_rng(seed).normal(size=1024).tolist())
        return result

    monkeypatch.setattr(OpenAICompatibleEmbeddingClient, 'embed', synthetic_vectors)
    return history


@pytest.fixture
def lexical(source):
    folder = data_root() / 'indexes' / 'fixture'
    build_index(source, folder, mode='lexical')
    return folder


def test_explicit_alias_and_rank_provenance(lexical):
    c = open_corpus(lexical)
    assert c.mode == 'lexical_tags'
    zh, en, alias = [retrieve_index(lexical, q, filters={'tag': q})
                     for q in ['同伴压力', ' ＰＥＥＲ‑ＰＲＥＳＳＵＲＥ ', 'peer influence']]
    for hit in (zh, en, alias):
        assert [r['code'] for r in hit['matches']] == ['B2']
        r = hit['matches'][0]
        assert r['matched_tags'][0]['zh'] == '同伴压力' and r['score_parts']['tags'] > 0
        assert r['text_sha256'] == hashlib.sha256(r['retrieval_text'].encode()).hexdigest()
        assert r['human_reviewed'] is r['scenario_is_evidence'] is False
        assert 'prompt-must-never-appear' not in json.dumps(hit)
    assert alias['query'] == 'peer influence' and alias['filters']['tags'] == ['peer pressure']
    assert alias['query_understanding']['resolved_selectors'][0]['requested'] == 'peer influence'
    assert not c.lexicon.match('inaction')
    assert [r['zh'] for r in c.lexicon.match('action plan')] == ['行动']
    normal = retrieve_index(lexical, 'Would peer influence affect action?', filters={'tag': '随大流'})
    assert normal['query_understanding']['normalized_query'] == 'Would peer influence affect action?'
    assert normal['matches'][0]['matched_tags'][0]['via'] == 'alias'
    assert normal['matches'][0]['score_parts']['tags'] <= .09
    normal['matches'][0]['tags_zh'].clear()
    assert c.units[1][1]['tags_zh'] == ['行动', '同伴压力']


def test_strict_intersections_and_empty_results(lexical):
    corpus = open_corpus(lexical)
    assert select(corpus, {'tags': ['peer pressure', '意愿']}) == {0, 1}
    assert select(corpus, {'tags_all': ['peer pressure', '意愿']}) == set()
    assert select(corpus, {'tags_all': ['action', '意愿']}) == {0}
    assert select(corpus, {'tags': ['action'], 'skill_step': ['assent-outcome.1']}) == {0}
    assert select(corpus, {'tags': ['action'], 'skill_step': ['assent-outcome.2']}) == set()
    assert not select(corpus, {'tags_zh': ['action']})
    assert not select(corpus, {'code': ['Q17', 'O3']})
    assert select(corpus, {'area': ['行动与练习'], 'code': ['a1']}) == {0}
    assert not search_index(lexical, 'action', filters={'tags': ['action', 'unknown']})
    assert not search_index(lexical, 'action', filters={'tags_en': 'readiness'})
    for bad in ({'tag': ''}, {'tag': []}, {'tag': 'x' * 161}, {'area': 3}, {'tag': [None]},
                {'unregistered': 'x'}, {'tag': ['test'] * 65}, 42):
        with pytest.raises(ValueError):
            retrieve_index(lexical, 'action', filters=bad)
    for q in ('', '   ', '词' * 4097):
        with pytest.raises(ValueError):
            understand(q)


def test_facets_and_historical_detail(lexical, source):
    meta = supervision_facets('fixture')
    assert len(meta['tags']) == 3 and meta['skills'][0]['id'] == 'assent-outcome'
    assert meta['tags'][0]['aliases'] == ['行动计划', 'action plan']
    assert meta['areas'] == [dict(id='action', zh=AREAS['action'], count=2)]
    assert 'prompt-must-never-appear' not in json.dumps(meta)
    resources.activate_index('fixture', knowledge='test')
    editor = KnowledgeEditor()
    for original in (True, False):
        if not original:
            source.rename(source.with_suffix('.offline'))
        detail = editor.get('principle_a1')
        assert detail['editable_fields'] == ['canonical_label', 'summary']
        assert detail['can_edit'] == original
        fields = {r['key']: r['value'] for r in detail['indexed_sections']}
        assert '意愿 · willingness' in fields['supervision.paired_tags']
        assert fields['supervision.scenario_count'] == 1
        assert fields['supervision.linked_steps'] == ['assent-outcome · 1 · check']
        assert 'prompt-must-never-appear' not in json.dumps(detail)
    with pytest.raises(ValueError, match='unsupported'):
        editor.update('principle_a1', {'allowed_use': 'forbidden'}, expected_revision=0,
                      expected_index_id=meta['index_id'])


def test_resume_all_views_and_audit(source, software_embeddings):
    path = data_root() / 'indexes' / 'hybrid'
    plan = plan_index(source)
    assert plan['network_requests_made'] == 0 and plan['profile'] == PROFILE
    assert plan['supervision']['total_vectors'] == 130
    events = []
    with pytest.raises(BuildCancelled):
        build_index(source, path, progress=events.append, cancel=lambda: any(e.get('key_vectors') for e in events))
    assert not (path / 'manifest.json').exists() and (path / 'embedding-checkpoint.sqlite').exists()
    report = build_index(source, path, resume=True)
    assert report == verify_index(path)
    assert len(software_embeddings) == 130
    assert report['supervision']['key_vectors'] == 128
    assert report['supervision']['linked_steps'] == 1
    for q in ('场景入口 A1', 'Search description for A1', '意愿', 'readiness'):
        found = retrieve_index(path, q)
        assert found['matches'][0]['code'] == 'A1'
        assert len(found['matches']) == len({r['unit_id'] for r in found['matches']})
        assert '场景入口' not in found['matches'][0]['retrieval_text']
    with resources.using_index(path):
        managed = search_managed_knowledge('action', skill='therapy-response-reviewer', limit=1)
        assert managed['index_id'] == report['index_id']
    with pytest.raises(ValueError, match='differs'):
        search_index(path, 'action', embedding_config={'revision': 'changed'})
    matrix = path / KEY_MATRIX
    matrix.write_bytes(matrix.read_bytes()[:-4])
    with pytest.raises(ValueError):
        verify_index(path)
    with pytest.raises(ValueError):
        open_corpus(path)
@pytest.mark.parametrize('kind', ['restricted', 'review', 'safeguard', 'tag', 'alias', 'link', 'activate',
                                  'scenario', 'duplicate', 'truncated', 'role', 'mapping', 'raw'])
def test_reject_inconsistent_catalog(source, kind):
    data = rows()
    s = data[0]['supervision']
    if kind == 'restricted':
        data[0]['release_unit_id'], s['code'] = 'principle_o3', 'O3'
    if kind == 'review':
        data[0]['quality']['human_reviewed'] = True
    if kind == 'safeguard':
        s.update(area='safeguarding', area_zh=AREAS['safeguarding'])
    if kind == 'tag':
        s['tags_en'].pop()
    if kind == 'alias':
        s['synonyms']['意愿'].append('Peer-Influence')
    if kind == 'link':
        s['skill_links'][0]['step'] = 2
    if kind == 'activate':
        s['skill_links'][0]['automatic_activation'] = True
    if kind == 'scenario':
        s['situations'][0]['evidence'] = True
    if kind == 'duplicate':
        data[1]['supervision']['situations'] = s['situations']
    if kind == 'truncated':
        s['catalog_sha256'] = 'a' * 64
    if kind == 'role':
        s['allowed_use'] = 'other'
    if kind == 'raw':
        data[1].pop('supervision')
    write(source, data)
    with pytest.raises(ValueError):
        plan_index(source, mode='lexical', mapping={'title': 'name'} if kind == 'mapping' else None)


def test_safety_precedes_any_embedding(source, software_embeddings):
    path = source.parent / 'index'
    manifest = build_index(source, path)
    library = SupervisionLibrary((path, manifest))
    software_embeddings.clear()
    for q in ('他提到自伤', 'I want to hurt myself', 'I was told to stop my medication'):
        result = retrieve_index(path, q, filters={'tag': 'readiness'})
        assert not result['matches'] and 'outside_routine_scope' in result['warnings']
        assert not library.search('action', 1, utterance=q)['items']
    for q in ('Please just listen.', 'I am not ready to try', '你误会了', '先不聊了', '换个话题'):
        bundle = library.search('action', 3, utterance=q)
        assert not bundle['items'] and not bundle['candidate_card']
    assert not software_embeddings
    assert not retrieve_index(path, 'action', skill='risk-triage')['matches']
    assert not software_embeddings


def test_no_unbound_skill_jump(source, software_embeddings):
    root = source.parent / 'test'
    lib = SupervisionLibrary((root, build_index(source, root)))
    software_embeddings.clear()
    state = dict(card='assent-outcome', step=0, mode='fresh', condition='joint', resource=lib.identity)
    for invalid in [None, {}, {**state, 'step': True}, {**state, 'condition': 'independent'},
                    {**state, 'resource': 'stale'}, {**state, 'card': []}, {**state, 'step': -1}]:
        assert lib.search('next', 5, previous=invalid)['skip_reason'] == 'no_matching_previous_skill'
    second = lib.search('下一步', 6, previous=state)
    assert second['skill_state']['step'] == 1 and second['items'] == []
    assert lib.search('继续', 6, previous=second['skill_state'])['skip_reason'] == 'completed_skill'
    assert not software_embeddings
    with pytest.raises(ValueError):
        lib.search('action', 3, condition='unknown')


def test_port_restriction_and_ranking_contract(monkeypatch):
    for v in ('-1', '8000/path', '100000', '0', '127.0.0.1:8000', 'host'):
        monkeypatch.setenv('THERASKILL_SUPERVISION_RERANK_PORT', v)
        with pytest.raises(ValueError):
            configured_port()
    rank = [(i, 1 - i / 100, (1 - i / 100, 0, 0, 0)) for i in range(4)]
    new = combine(rank, {0: -10, 1: 8}, depth=2)
    assert [r[0] for r in new] == [1, 0, 2, 3]
    assert all(abs(sum(parts) - score) < 1e-8 for _, score, parts in new)
    assert apply(None, 'unused', None, rank, port=None) == (rank, {})
    for bad in ({0: 1}, {0: 1, 1: float('nan')}):
        with pytest.raises(ValueError):
            combine(rank, bad, depth=2)


def test_corpus_detects_snapshot_replacement(lexical):
    corpus = open_corpus(lexical)
    assert open_corpus(lexical) is corpus
    snapshot = lexical / SNAPSHOT
    snapshot.write_text(snapshot.read_text().replace('peer pressure', 'changed wording'))
    with pytest.raises(ValueError):
        open_corpus(lexical)


def test_catalog_integrity_on_fixed_candidates():
    """Check shipped helpers without installing the development knowledge package."""
    from domains.theraskill.skill_grounding import STEPS
    catalog = read_json(resource_root() / CARD_FILE)
    assert len(catalog) == 62 and sum(len(c['steps']) for c in catalog) == 166
    assert [c['id'] for c in catalog] == list(STEPS)
    assert all(c['enter_en'] and 'links' not in c for c in catalog)


def test_browse_by_skill_step_without_rank_or_generation(lexical, monkeypatch):
    from theraskill_agent.resource_jobs import run_operation

    def browse(filters, **kwargs):
        return run_operation('search', {'index': 'fixture', 'browse_filters': True,
                                         'skill': 'emotional-support', 'filters': filters, **kwargs})

    def forbidden(*args, **kwargs):
        pytest.fail("Browsing must never call the embedding provider")

    monkeypatch.setattr(OpenAICompatibleEmbeddingClient, 'embed', forbidden)
    sample = browse({'skill_id': 'assent-outcome', 'skill_step': 'assent-outcome.1'})
    assert sample['count'] == sample['total'] == 1
    assert sample['retrieval_mode'] == 'supervision_metadata'
    hit = sample['matches'][0]
    assert hit['code'] == 'A1' and hit['skill_links'][0]['step'] == 1
    assert 'relevance_score' not in hit and 'score' not in hit
    assert 'prompt-must-never-appear' not in json.dumps(sample)
    assert browse({'tags_all': ['peer influence', '行动']})['matches'][0]['code'] == 'B2'
    assert browse({'tag': 'peer influence', 'skill_id': 'assent-outcome'})['warnings'] == ['empty_filter_scope']
    for i, code in enumerate(('A1', 'B2')):
        page = browse({'area': 'action'}, offset=i, limit=1)
        assert page['total'] == 2 and page['count'] == 1
        assert page['matches'][0]['code'] == code
    assert not browse({'area': 'action'}, skill='risk-triage')['matches']
    with pytest.raises(ValueError):
        browse({'area': 'action'}, query='An actual question')
    for bad in ({}, {'skill_step': 'a.1'}, {'skill_id': 'a', 'skill_step': 'b.1'},
                {'tag': ''}, {'unknown': 'action'}):
        with pytest.raises(ValueError):
            browse(bad)
