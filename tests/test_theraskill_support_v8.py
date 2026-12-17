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
        assert len({x['dedup_family'] for x in e._retrieved_context(bundle)}) == 5
        assert e._public_evidence_summary(bundle)[0]['source_index_id'] == e.retriever.identity
    assert len(e.retriever.cards) == 62
    assert len(e.retriever.docs) == 3199
    r.retrieval_query = '我不想继续谈了'
    assert e._retrieve('s','stop',r)[0]['items'] == []
    r.risk_level = 'ambiguous'
    r.retrieval_query = '生活压力'
    assert e._retrieve('s','risk',r)[0]['retrieval_mode'] == 'v8_safety_bypass'
