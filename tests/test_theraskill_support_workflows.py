from pathlib import Path
import json

import pytest
from fastapi.testclient import TestClient

from domains.theraskill.services.support_api.app import SupportAPISettings, create_app
from domains.theraskill.theraskill_support.contracts import (
    RoutingDecision,
    SupportEngineResult,
)
from domains.theraskill.theraskill_support.engine import SupportEngine
from domains.theraskill.theraskill_support.repository import SQLiteSupportRepository
from domains.theraskill.theraskill_support.service import SupportSessionService


class _RiskEngine(SupportEngine):
    def generate(self, record, job_id: str) -> SupportEngineResult:
        return SupportEngineResult(
            response_text="先确认你现在是否安全，并联系身边可信任的人。",
            presentation_mode="risk_support",
            routing=RoutingDecision(
                primary_skill="risk-triage",
                task_type="risk_attention",
                detected_language="zh",
                risk_level="high",
                requires_immediate_safety_attention=True,
                safety_signal_codes=["plan_or_means"],
                retrieval_query="crisis safety support",
                user_intent_summary="需要安全支持",
            ),
            retrieval_report_path="/tmp/retrieval.json",
            retrieved_unit_ids=["unit-1"],
            retrieval_summary={
                "retrieval_mode": "hybrid_v3",
                "hit_count": 1,
                "source_index_id": "test-index",
                "knowledge_sha256": "test-knowledge",
            },
            model_config_id="test-model",
            prompt_release_id="test-prompt",
        )


def test_saved_provider_changes_reach_the_next_assistant_turn(tmp_path: Path, monkeypatch) -> None:
    versions = {"current": "before"}

    class VersionedEngine(_RiskEngine):
        def __init__(self, **_kwargs) -> None:
            self.version = versions["current"]

        def generate(self, record, job_id: str) -> SupportEngineResult:
            result = super().generate(record, job_id)
            return result.model_copy(update={"response_text": self.version, "model_config_id": self.version})

    monkeypatch.setattr("domains.theraskill.services.support_api.app.LLMSupportEngine", VersionedEngine)
    settings = SupportAPISettings(
        database_path=tmp_path / "support.sqlite", worker_enabled=False,
        contribution_api_url=None,
    )
    with TestClient(create_app(settings)) as client:
        session_id = client.post("/sessions", json={}).json()["session_id"]
        for version in ("before", "after"):
            versions["current"] = version
            response = client.post(
                f"/sessions/{session_id}/messages",
                json={"text": "Test message"},
                headers={"Idempotency-Key": version},
            )
            assert response.status_code == 202
            current = client.get(f"/sessions/{session_id}").json()
            assert current["messages"][-1]["text"] == version


@pytest.mark.parametrize("override, expected", [({}, 60), ({"timeout_seconds": 12}, 12), ({"assistant_timeout_seconds": 900}, 900)])
def test_assistant_caps_interactive_provider_waits(tmp_path: Path, monkeypatch, override, expected) -> None:
    from domains.theraskill.theraskill_support.engine import LLMSupportEngine
    import domains.theraskill.theraskill_llm as llm

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    monkeypatch.setattr(llm, "merged_model_config", lambda *_args: {
        "name": "test-model", "base_url": "http://127.0.0.1:1/v1",
        "timeout_seconds": 600, "retry_attempts": 2,
        **override,
    })
    extraction_config = tmp_path / "extraction.yaml"
    model_config = tmp_path / "retrieval.yaml"
    extraction_config.write_text("{}", encoding="utf-8")
    model_config.write_text("{}", encoding="utf-8")
    engine = LLMSupportEngine(
        project_root=Path(__file__).resolve().parents[1],
        extraction_config=extraction_config,
        model_config=model_config,
        work_root=tmp_path / "runtime",
        knowledge_release_id="test",
    )
    assert engine.client.timeout_seconds == expected
    assert engine.client.retry_attempts == 0


def _service(tmp_path: Path) -> SupportSessionService:
    return SupportSessionService(
        repository=SQLiteSupportRepository(tmp_path / "support.sqlite"),
        engine=_RiskEngine(),
        knowledge_release_id="test-release",
    )


def test_research_conditions_complete_real_service_multiturn_flow_without_provider_calls(tmp_path: Path, monkeypatch) -> None:
    """Exercise the session engine and durable service with an explicitly fake model client."""
    from types import SimpleNamespace

    import domains.theraskill.theraskill_llm as llm
    from domains.theraskill.skill_grounding import policy
    from domains.theraskill.theraskill_support.engine import LLMSupportEngine

    prompts = {
        "routing": "FROZEN ROUTING PROMPT",
        "response": "FROZEN RESPONSE PROMPT",
    }

    class FakeClient:
        model = "development-fake-support-model"

        def __init__(self):
            self.records = []
            self.prompts = []

        def chat(self, system, payload, **_kwargs):
            self.records.append(payload)
            self.prompts.append(system)
            return json.dumps({"response_text": "我先按你刚才的选择来谈。",
                               "presentation_mode": "conversation", "structured_content": {}})

    class FakeRetriever:
        identity = "synthetic-v8-resource"

        def search(self, query, limit, *, utterance="", previous=None, condition="joint"):
            previous = previous or {}
            mode, card, step = policy(utterance or query, previous)
            if condition == "examples_only":
                mode, card, step = "fresh", None, 0
            if condition == "joint" and mode == "fresh":
                card = "first-step"
            if condition in {"skill_only", "independent"} and mode == "fresh":
                card = "first-step"
            item = {"step_link": condition == "joint", "release_unit_id": f"example-{step}",
                    "dedup_family": "fixture-family", "canonical_label": "test-example",
                    "evidence_role": "style_example", "allowed_use": "style only",
                    "forbidden_use": "Never copy or infer facts.", "text_preview": "synthetic example text",
                    "source_index_id": self.identity, "knowledge_sha256": "d" * 64}
            return {"retrieval_mode": f"support_v8_{condition}", "study_condition": condition,
                    "items": [item] if condition in {"examples_only", "independent", "joint"} else [],
                    "source_index_id": self.identity, "knowledge_sha256": "d" * 64,
                    "skill_state": {"mode": mode, "card": card, "step": step,
                                    "move": "plan" if card else None, "resource": self.identity},
                    "candidate_card": ({"id": card, "current_move": "plan", "current_step": "a small step"}
                                       if card and condition != "examples_only" else None),
                    "warnings": []}

    utterances = ["我想把复习安排拆出第一步，可以先想一个很小的动作。",
                  "好，那我们继续上一步。",
                  "我不想继续这个练习。",
                  "嗯。",
                  "你理解错了，我说的是先暂停复习练习。"]
    all_condition_payloads = {}
    for condition in ("base", "examples", "skill", "independent", "joint"):
        model = FakeClient()
        engine = LLMSupportEngine.__new__(LLMSupportEngine)
        engine.project_root = Path(__file__).resolve().parents[1]
        engine.work_root = tmp_path / condition / "runtime"
        engine.top_k = 5
        engine.retriever = FakeRetriever()
        engine.research_condition = condition
        engine.memory_provider = None
        engine.client = model
        engine.model_name = model.model
        engine.response_prompt = prompts["response"]
        engine.max_runtime_prompt_tokens = 12000
        engine.estimate_prompt_tokens = lambda value: len(str(value)) // 4
        engine._skill_context = lambda _skill: {"instruction": "SYNTHETIC RESEARCH SKILL"}

        def route(_record, latest, _summary, _recent):
            from domains.theraskill.theraskill_support.contracts import RoutingDecision
            return RoutingDecision(primary_skill="emotional-support", task_type="support",
                detected_language="zh", risk_level="none_observed", routing_source="llm",
                retrieval_query=latest, user_intent_summary="synthetic test only"), 0

        def compact(record, latest):
            prior = [{"role": str(message.role), "text": message.text}
                     for message in record.public.messages[:-1]]
            return record.conversation_summary, prior[-8:], latest, {"applied": False}, 0

        engine._route = route
        engine._compact_history = compact
        monkeypatch.setattr(llm, "chat_json_with_repair", lambda client, system, payload, **kwargs:
                            json.loads(client.chat(system, payload, **kwargs)))
        (tmp_path / condition).mkdir(parents=True, exist_ok=True)
        service = SupportSessionService(repository=SQLiteSupportRepository(tmp_path / condition / "support.sqlite"),
                                        engine=engine, knowledge_release_id="synthetic-v8")
        session = service.create_session(owner_id="development-test")
        for index, utterance in enumerate(utterances):
            job = service.submit_message(session.session_id, text=utterance, owner_id="development-test",
                                         idempotency_key=f"{condition}-{index}")
            service.finalize_response(session.session_id, job_id=job.job_id)
        public = service.get_public(session.session_id, owner_id="development-test")
        record = service.repository.get(session.session_id)
        assert len(public.messages) == 10 and len(record.turn_traces) == 5, [
            {"status": trace.status, "stage": trace.failure_stage, "error": trace.error}
            for trace in record.turn_traces]
        assert all(trace.status == "complete" for trace in record.turn_traces)
        assert len(model.records) == 5 and model.prompts == [prompts["response"]] * 5
        assert model.records[1]["recent_messages"]
        assert public.messages[-1].retrieval_summary["research_condition"] == condition
        all_condition_payloads[condition] = model.records

    for condition, records in all_condition_payloads.items():
        for payload in records:
            assert payload["skill_guidance"] == ({} if condition in {"base", "examples"}
                                                   else {"instruction": "SYNTHETIC RESEARCH SKILL"})
            assert payload["optional_research_card"] is None if condition in {"base", "examples"} else \
                payload["optional_research_card"] is not None
            assert bool(payload["retrieved_context"]) == (condition in {"examples", "independent", "joint"})
            assert all(item["evidence_role"] == "style_example" for item in payload["retrieved_context"])


def test_risk_response_creates_safety_state_and_follow_up_plan(tmp_path: Path) -> None:
    service = _service(tmp_path)
    session = service.create_session(owner_id="user-1")
    submitted = service.submit_message(
        session.session_id,
        text="我现在很危险",
        owner_id="user-1",
        idempotency_key="turn-1",
    )
    service.finalize_response(session.session_id, job_id=submitted.job_id)

    generated = service.get_public(session.session_id, owner_id="user-1")
    assert generated.messages[-1].retrieval_summary == {
        "retrieval_mode": "hybrid_v3",
        "hit_count": 1,
        "source_index_id": "test-index",
        "knowledge_sha256": "test-knowledge",
    }

    updated = service.update_plan(
        session.session_id,
        owner_id="user-1",
        goals=["先把今晚安全地度过"],
        action_items=["联系一位可信任的人"],
    )
    updated = service.record_safety_action(
        session.session_id, owner_id="user-1", action="trusted_person"
    )
    updated = service.record_check_in(
        session.session_id, owner_id="user-1", safe_now=True, note="已经有人陪着我"
    )

    assert updated.safety.attention_level == "urgent"
    assert updated.safety.handoff_status == "accepted"
    assert updated.safety.check_in_status == "safe"
    assert updated.plan.goals[0].text == "先把今晚安全地度过"
    assert updated.plan.action_items == ["联系一位可信任的人"]

    needs_support = service.record_check_in(
        session.session_id, owner_id="user-1", safe_now=False, note="仍然需要有人陪同"
    )
    assert needs_support.safety.attention_level == "urgent"
    assert needs_support.safety.check_in_status == "needs_support"
    assert "check_in_not_safe" in needs_support.safety.signal_codes


def test_persisted_worker_claim_is_single_and_processes_pending_job(tmp_path: Path) -> None:
    service = _service(tmp_path)
    session = service.create_session(owner_id="user-1")
    submitted = service.submit_message(
        session.session_id,
        text="请帮我梳理一下现在的情况",
        owner_id="user-1",
        idempotency_key="worker-1",
    )

    assert service.process_one_pending_job() is True
    assert service.process_one_pending_job() is False
    completed = service.get_public(session.session_id, owner_id="user-1")
    assert completed.generation.status == "idle"
    assert completed.messages[-1].role == "assistant"

    # A second execution path cannot claim the same persisted job again.
    assert service.repository.claim_job(submitted.job_id) is None


def test_worker_restart_preserves_queue_and_recovers_only_dead_owner(tmp_path, monkeypatch) -> None:
    import os
    import domains.theraskill.theraskill_support.service as module
    service = _service(tmp_path)
    session = service.create_session(owner_id="user-1")
    submitted = service.submit_message(session.session_id, text="保存这一轮练习",
                                       owner_id="user-1", idempotency_key="recover")
    # Queued work is still eligible for the first claim, even if delayed.
    service.stale_job_seconds = 0
    assert service.recover_pending_jobs() == 0
    running = service.repository.claim_job(submitted.job_id)
    assert running.worker_pid == os.getpid()
    assert service.recover_pending_jobs() == 0
    service.stale_job_seconds = 900
    with monkeypatch.context() as patch:
        def missing(pid, signal):
            assert pid == running.worker_pid and signal == 0
            raise ProcessLookupError

        patch.setattr(module.os, "kill", missing)
        service._next_recovery = 0
        assert not service.process_one_pending_job()
    recovered = service.get_public(session.session_id, owner_id="user-1")
    assert recovered.generation.status == "failed" and recovered.generation.retryable
    assert service.recover_pending_jobs() == 0
    _, retry = service.retry_response(session.session_id, owner_id="user-1")
    assert service.repository.get_job(retry).worker_pid is None
    assert service.process_one_pending_job()
    final = service.get_public(session.session_id, owner_id="user-1")
    assert final.generation.status == "idle"
    assert [message.role for message in final.messages] == ["user", "assistant"]
    assert final.messages[0].text == "保存这一轮练习"


def test_support_api_exposes_safety_resources_plan_and_check_in(tmp_path: Path) -> None:
    resource_file = tmp_path / "safety_resources.json"
    resource_file.write_text(
        json.dumps({"cn": [{"kind": "official", "label": "配置文件资源"}]}),
        encoding="utf-8",
    )
    app = create_app(
        SupportAPISettings(
            database_path=tmp_path / "support.sqlite",
            initialize_llm_engine=False,
            safety_resources_path=resource_file,
        ),
        service_override=_service(tmp_path),
    )
    client = TestClient(app)
    headers = {"X-Support-User": "user-1", "X-Support-Role": "user"}
    created = client.post("/sessions", headers=headers, json={})
    assert created.status_code == 201
    session_id = created.json()["session_id"]

    resources = client.get("/safety/resources?region=cn", headers=headers)
    assert resources.status_code == 200
    assert resources.json()["resources"][0]["label"] == "配置文件资源"

    plan = client.patch(
        f"/sessions/{session_id}/plan",
        headers=headers,
        json={"goals": ["改善睡眠"], "action_items": ["今晚提前半小时休息"]},
    )
    assert plan.status_code == 200
    assert plan.json()["plan"]["goals"][0]["text"] == "改善睡眠"

    check_in = client.post(
        f"/sessions/{session_id}/safety/check-in",
        headers=headers,
        json={"safe_now": True},
    )
    assert check_in.status_code == 200
    assert check_in.json()["safety"]["check_in_status"] == "safe"


def test_safety_screen_is_visible_before_generation_and_survives_failure(tmp_path: Path) -> None:
    service = _service(tmp_path)
    session = service.create_session(owner_id="user-1")
    submitted = service.submit_message(session.session_id, text="我现在想自杀，身边没人，我现在不安全。", owner_id="user-1", idempotency_key="urgent")
    assert submitted.session.generation.status == "pending"
    assert submitted.session.safety.attention_level == "urgent"
    assert len(submitted.session.messages) == 1
    service.engine = None
    service.finalize_response(session.session_id, job_id=submitted.job_id)
    result = service.get_public(session.session_id, owner_id="user-1")
    assert result.generation.status == "failed"
    assert result.safety.attention_level == "urgent"


def test_check_in_during_generation_is_not_lost(tmp_path: Path) -> None:
    service = _service(tmp_path)
    class ConcurrentEngine(_RiskEngine):
        def generate(self, record, job_id):
            service.record_check_in(record.public.session_id, owner_id="user-1", safe_now=False)
            return super().generate(record, job_id)
    service.engine = ConcurrentEngine()
    session = service.create_session(owner_id="user-1")
    submitted = service.submit_message(session.session_id, text="我现在想自杀。", owner_id="user-1", idempotency_key="urgent")
    service.finalize_response(session.session_id, job_id=submitted.job_id)
    result = service.get_public(session.session_id, owner_id="user-1")
    assert result.generation.status == "idle"
    assert result.safety.check_in_status == "needs_support"
    assert "check_in_not_safe" in result.safety.signal_codes


def test_retry_restores_expert_workflow_without_adding_another_user_turn(tmp_path: Path) -> None:
    service = _service(tmp_path)
    class Broken:
        def generate(self, record, job_id):
            raise RuntimeError('synthetic outage')
    service.engine = Broken()
    session = service.create_session(owner_id='user-1')
    submitted = service.submit_message(session.session_id,text='Review a response.',owner_id='user-1',idempotency_key='first')
    service.finalize_response(session.session_id,job_id=submitted.job_id)
    service.retry_response(session.session_id,owner_id='user-1',workflow='response_review',output_language='en')
    record = service.repository.get(session.session_id)
    assert record.workflow == 'response_review' and record.output_language == 'en'
    assert len(record.public.messages) == 1 and record.public.generation.status == 'pending'


def test_public_message_excludes_private_retrieval_diagnostics(tmp_path):
    class DiagnosticEngine(_RiskEngine):
        def generate(self, record, job_id):
            result = super().generate(record, job_id)
            result.retrieval_summary.update(warnings=["private path /private/knowledge"], structured_filter={"internal": "metadata"}, timings={"internal": 1})
            return result
    service = _service(tmp_path)
    service.engine = DiagnosticEngine()
    session = service.create_session(owner_id="user")
    submitted = service.submit_message(session.session_id, text="Synthetic question", owner_id="user", idempotency_key="private-diagnostics")
    service.finalize_response(session.session_id, job_id=submitted.job_id)
    record = service.repository.get(session.session_id)
    assert "warnings" in record.turn_traces[-1].retrieval_summary
    public = record.public.messages[-1].retrieval_summary
    assert public["source_index_id"] == "test-index"
    assert not ({"warnings", "structured_filter", "timings"} & public.keys())


def test_second_finalizer_cannot_steal_a_running_support_turn(tmp_path):
    """Force the interleaving where the background task and poller both run."""
    service = _service(tmp_path)
    sid = service.create_session().session_id
    job_id = service.submit_message(sid, text="test", owner_id="local-user", idempotency_key="one").job_id
    rival = _service(tmp_path)
    calls = []

    class CountingEngine(_RiskEngine):
        def generate(self, record, job):
            calls.append(job)
            return super().generate(record, job)

    class OwnerEngine(CountingEngine):
        def generate(self, record, job):
            rival.finalize_response(sid, job_id=job)
            return super().generate(record, job)

    rival.engine, service.engine = CountingEngine(), OwnerEngine()
    service.finalize_response(sid, job_id=job_id)
    assert calls == [job_id]
    record = service.repository.get(sid)
    assert record.turn_traces[0].status == "complete"
    assert len(record.public.messages) == 2
