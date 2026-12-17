import sys
from types import SimpleNamespace

from domains.theraskill.theraskill_contribution.candidate import Phase6SemanticDeduplicator
from domains.theraskill.theraskill_contribution.contracts import StructuredKnowledgeCandidate


def test_candidate_dedup_uses_active_lexical_index_without_embedding(monkeypatch, tmp_path):
    candidate = StructuredKnowledgeCandidate(
        knowledge_type="demonstration", dedup_family="style_response",
        canonical_label="Reflecting uncertainty", summary="Reflect uncertainty before a gentle question.",
        applicable_context="Low-risk support", risk_level="low", evidence_source="reviewed transcript",
        evidence_spans=[{"quote": "I feel uncertain"}], source_evidence_tier="synthetic", language="en",
    )
    monkeypatch.setattr("theraskill_agent.resources.active_index",
        lambda: (tmp_path, {"embedding": None}))
    monkeypatch.setitem(sys.modules, "retrieve_hybrid_v3_llm_structured", None)
    def search(path, query, *, limit, filters):
        assert path == tmp_path and limit == 8
        assert filters == {"dedup_family": "style_response"}
        assert "Reflecting uncertainty" in query
        return {"matches": [{"retrieval_id": "r1", "release_unit_id": "u1",
            "dedup_family": "style_response", "canonical_label": "Reflecting uncertainty",
            "retrieval_text": "Example response", "score": 0.8}]}
    monkeypatch.setattr("theraskill_agent.indexing.builder.retrieve_index", search)
    monkeypatch.setattr("domains.theraskill.theraskill_contribution.candidate.chat_json_with_repair",
        lambda _client, _prompt, payload, **_kwargs: {
            "relation": "related_non_duplicate", "rationale": "Different context",
            "most_relevant_release_unit_ids": [payload["nearest_release_units"][0]["release_unit_id"]],
        })
    dedup = Phase6SemanticDeduplicator.__new__(Phase6SemanticDeduplicator)
    dedup.embedding_client = SimpleNamespace(embed=lambda _: (_ for _ in ()).throw(AssertionError("embedding called")))
    dedup.llm_client = object()
    dedup.embedding_model = "test-embedding"
    dedup.llm_model = "test-llm"
    dedup.nearest_k = 8
    dedup.prompt = "Compare"

    result = dedup.check(candidate)

    assert result.disposition == "continue"
    assert result.nearest_release_units[0]["text_preview"] == "Example response"
    assert result.max_cosine_similarity is None
    assert result.embedding_model == "lexical-only"
