import json
from types import SimpleNamespace

from domains.theraskill.theraskill_simulation.scenario_generation import (
    LLMScenarioGenerator, ScenarioGenerationRequest,
)


def test_patient_generation_retries_empty_long_query_with_source_phrases(monkeypatch):
    brief = "一名成年人因最近工作压力和持续睡眠困难前来寻求支持，希望练习共情倾听。"
    searched = []

    def search(query, *, skill, limit):
        searched.append(query)
        assert skill == "synthetic-dialogue-builder"
        if query == "睡眠困难":
            return {"index_id": "idx-test", "matches": [{"retrieval_id": "sleep-1", "release_unit_id": "unit-1", "retrieval_text": "Sleep support" * 500, "source_index_id": "idx-test"}], "warnings": []}
        return {"index_id": "idx-test", "matches": [], "warnings": []}

    monkeypatch.setattr("plugins.theraskill.retrieval.search_managed_knowledge", search)
    monkeypatch.setattr("domains.theraskill.theraskill_llm.chat_json_with_repair",
        lambda *_args, **_kwargs: {"queries": ["不存在的主题", "睡眠困难", "共情倾听"]})
    generator = LLMScenarioGenerator.__new__(LLMScenarioGenerator)
    generator.client = SimpleNamespace()

    result = generator._knowledge_context(ScenarioGenerationRequest(brief=brief))

    assert result["status"] == "grounded"
    assert result["index_id"] == "idx-test"
    assert result["items"][0]["retrieval_id"] == "sleep-1"
    source = json.loads(result["items"][0]["content"])
    assert source["release_unit_id"] == "unit-1"
    assert source["source_index_id"] == "idx-test"
    assert len(source["text_preview"]) == 1800
    assert searched == [brief, "睡眠困难", "共情倾听"]
    assert "不存在的主题" not in result["queries"]
