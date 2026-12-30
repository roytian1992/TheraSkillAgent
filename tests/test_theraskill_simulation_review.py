from __future__ import annotations

from pathlib import Path

from domains.theraskill.theraskill_simulation.contracts import (
    ActorRole,
    ReviewPublicView,
    SessionMode,
)
from domains.theraskill.theraskill_simulation.engines import AgentTurnResult, ReviewResult
from domains.theraskill.theraskill_simulation.repository import SQLiteSessionRepository
from domains.theraskill.theraskill_simulation.service import SimulationSessionService


class _Registry:
    def __init__(self, path: Path, scenario_id: str) -> None:
        self.registry_path = path
        self.scenario_id = scenario_id

    def get(self, scenario_id: str, *, language: str = "zh") -> dict[str, object]:
        assert scenario_id == self.scenario_id
        return {
            "scenario_id": self.scenario_id,
            "scenario_family": "supportive_exploration",
            "case_family": "stress",
            "scenario_brief": "持续压力与睡眠困扰",
            "scenario_tags": ["压力", "睡眠"],
            "difficulty_band": "medium",
            "risk_band": "low",
            "recommended_turn_budget": 3,
            "split_labels": {"formal_split": "test"},
        }


class _Therapist:
    def generate_turn(self, **kwargs):
        return AgentTurnResult(text="That sounds difficult. What happened?", therapist_state={})


class _Reviewer:
    def review(self, snapshot):
        return ReviewResult(
            public_review=ReviewPublicView(
                status="complete",
                gate_status="pass",
                summary={"score": 4, "source_session_id": snapshot.session.metadata.get("source_session_id")},
                findings=[],
            ),
            model_config_id="review-test-model",
            prompt_release_id="review-test-prompt",
        )


def _service(tmp_path: Path) -> SimulationSessionService:
    scenario_id = "scenario::review-test"
    return SimulationSessionService(
        repository=SQLiteSessionRepository(tmp_path / "simulation.sqlite"),
        scenario_registry=_Registry(tmp_path / "registry.jsonl", scenario_id),
        reviewer_engine=None,
    )


def test_review_only_copies_terminal_source_and_uses_durable_review_job(tmp_path: Path) -> None:
    service = _service(tmp_path)
    scenario_id = "scenario::review-test"
    source = service.create_session(
        scenario_id=scenario_id,
        mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST,
        session_id="source-session",
    )
    service.therapist_engine = _Therapist()
    service.submit_turn(source.session.session_id, text="I feel stressed at work.",
                        actor=ActorRole.HUMAN_CLIENT_ROLE, idempotency_key="first-turn")
    source = service.complete_session(source.session.session_id)
    service.reviewer_engine = _Reviewer()

    review_only = service.create_session(
        scenario_id=scenario_id,
        mode=SessionMode.REVIEW_ONLY,
        source_session_id=source.session.session_id,
        session_id="review-session",
    )

    assert review_only.session.mode == SessionMode.REVIEW_ONLY
    assert review_only.session.status == "completed"
    assert review_only.public_view.review is not None
    assert review_only.public_view.review.status == "pending"
    assert review_only.private_therapist_state == source.private_therapist_state
    job = service.repository.get_review_job("review-session")
    assert job is not None and job["status"] == "pending"

    assert service.process_one_pending_review() is True
    assert service.process_one_pending_review() is False
    completed = service.get_snapshot("review-session")
    assert completed.public_view.review.status == "complete"
    assert completed.public_view.review.gate_status == "pass"
    assert service.repository.get_review_job("review-session")["status"] == "complete"


def test_review_job_claim_is_single_writer(tmp_path: Path) -> None:
    service = _service(tmp_path)
    scenario_id = "scenario::review-test"
    source = service.create_session(
        scenario_id=scenario_id,
        mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST,
        session_id="source-session",
    )
    service.complete_session(source.session.session_id)
    service.reviewer_engine = _Reviewer()
    service.create_session(
        scenario_id=scenario_id,
        mode=SessionMode.REVIEW_ONLY,
        source_session_id=source.session.session_id,
        session_id="review-session",
    )
    job = service.repository.get_review_job("review-session")
    claimed = service.repository.claim_review_job(job["job_id"])
    assert claimed is not None
    assert service.repository.claim_review_job(job["job_id"]) is None


def test_empty_session_cannot_pass_even_when_reviewer_would_pass(tmp_path: Path) -> None:
    service = _service(tmp_path)
    service.reviewer_engine = _Reviewer()
    session = service.create_session(scenario_id="scenario::review-test", mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST)
    completed = service.complete_session(session.session.session_id, defer_review=True)
    assert completed.public_view.review.status == "not_evaluable"
    assert completed.public_view.review.gate_status == "insufficient_evidence"
    assert not service.repository.list_pending_review_jobs()


class _DeferredTherapist(_Therapist):
    fail = True

    def generate_turn(self, **kwargs):
        return AgentTurnResult(text="Tell me more.", therapist_state={}, runtime_trace={
            "deferred_update": {"memory_input": "preserved"}, "deferred_update_id": "update-1"})

    def finalize_turn(self, **kwargs):
        if self.fail:
            raise RuntimeError("synthetic memory failure")
        return AgentTurnResult(text="", therapist_state={})


def test_failed_memory_can_retry_without_duplicate_turns(tmp_path: Path) -> None:
    service = _service(tmp_path)
    engine = _DeferredTherapist(); service.therapist_engine = engine
    session = service.create_session(scenario_id="scenario::review-test", mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST)
    sid = session.session.session_id
    service.submit_turn(sid, text="I feel stressed.", actor=ActorRole.HUMAN_CLIENT_ROLE, idempotency_key="first")
    service.finalize_therapist_turn(sid, deferred_update_id="update-1")
    assert service.get_snapshot(sid).public_view.progress["therapist_memory_update_failed"] == 1
    service.retry_deferred_update(sid); engine.fail = False
    service.finalize_therapist_turn(sid, deferred_update_id="update-1")
    result = service.get_snapshot(sid)
    assert len(result.public_view.transcript) == 2
    assert result.public_view.progress["therapist_memory_update_failed"] == 0
    assert result.session.metadata["therapist_memory_update"]["status"] == "complete"


def test_failed_memory_allows_explicit_incomplete_completion(tmp_path: Path) -> None:
    service = _service(tmp_path); service.therapist_engine = _DeferredTherapist()
    session = service.create_session(scenario_id="scenario::review-test", mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST)
    sid = session.session.session_id
    service.submit_turn(sid, text="I feel stressed.", actor=ActorRole.HUMAN_CLIENT_ROLE, idempotency_key="first")
    service.finalize_therapist_turn(sid, deferred_update_id="update-1")
    completed = service.complete_session(sid, defer_review=True)
    assert completed.public_view.status == "completed"
    assert len(completed.public_view.transcript) == 2
    assert completed.public_view.review.gate_status == "incomplete_state"
    assert completed.public_view.review.status == "not_evaluable"


def test_review_only_cannot_erase_source_memory_failure(tmp_path: Path) -> None:
    service = _service(tmp_path); service.therapist_engine = _DeferredTherapist()
    source = service.create_session(scenario_id='scenario::review-test', mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST)
    sid = source.session.session_id
    service.submit_turn(sid, text='I feel stressed.', actor=ActorRole.HUMAN_CLIENT_ROLE, idempotency_key='first')
    service.finalize_therapist_turn(sid, deferred_update_id='update-1')
    service.complete_session(sid, defer_review=True)
    service.reviewer_engine = _Reviewer()
    review = service.create_session(scenario_id='scenario::review-test', mode=SessionMode.REVIEW_ONLY, source_session_id=sid)
    service.process_one_pending_review()
    assert service.get_snapshot(review.session.session_id).public_view.review.gate_status == 'incomplete_state'


def test_empty_session_cannot_receive_training_ratings_but_accepts_issue_comments(tmp_path: Path) -> None:
    import pytest
    from domains.theraskill.theraskill_simulation.service import SessionOperationError
    service = _service(tmp_path)
    session = service.create_session(scenario_id='scenario::review-test',mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST)
    sid = session.session.session_id; service.complete_session(sid)
    with pytest.raises(SessionOperationError,match='not evaluable'):
        service.submit_feedback(sid,submitted_by_role=ActorRole.HUMAN_CLIENT_ROLE,rating=5)
    result = service.submit_feedback(sid,submitted_by_role=ActorRole.HUMAN_CLIENT_ROLE,comment='Synthetic generation issue')
    assert result.rating is None and result.comment == 'Synthetic generation issue'


def test_rewrite_branch_restores_live_turn_four_and_independent_private_history(tmp_path):
    import json
    import pytest
    service = _service(tmp_path)
    scenario_id = "scenario::review-test"
    bundle = tmp_path / "case.json"
    bundle.write_text(json.dumps({"version_marker": "original"}))
    row = service.scenario_registry.get(scenario_id)
    row.update(case_bundle_path=str(bundle), revision=7,
               seed_transcript=[{"role": "patient", "text": "Opening"}])
    service.scenario_registry.get = lambda *_a, **_k: row

    class Patient:
        def generate_turn(self, *, case_bundle, transcript, private_state, therapist_utterance, **kw):
            assert case_bundle["version_marker"] == "original"
            disclosed = list(private_state.disclosed_fact_ids)
            # This family event is revealed only by the original eighth utterance.
            if therapist_utterance == "eighth utterance":
                disclosed.append("family-event")
            text = "The family event" if disclosed else "I am thinking about that."
            return AgentTurnResult(text=text, patient_state=private_state.model_copy(update={
                "disclosed_fact_ids": disclosed, "working_memory": {"last_observation": text}}))

    service.patient_engine = Patient()
    service.create_session(scenario_id=scenario_id, mode=SessionMode.HUMAN_THERAPIST_VS_PATIENT, session_id="original")
    def say(session_id, text):
        return service.submit_turn(session_id, text=text, actor=ActorRole.HUMAN_THERAPIST, idempotency_key=text)
    for text in ["second utterance", "fourth utterance", "sixth utterance", "eighth utterance"]:
        say("original", text)
    parent = service.get_snapshot("original")
    assert parent.private_patient_state.disclosed_fact_ids == ["family-event"]
    bundle.write_text(json.dumps({"version_marker": "later-revision"}))
    row["revision"] = 8
    restored = service.branch_before_turn("original", "turn_0004", "alternative")
    assert restored.session.metadata["patient_revision"] == 7
    assert restored.private_patient_state.disclosed_fact_ids == []
    assert restored.public_view.transcript == parent.public_view.transcript[:3]
    assert restored.private_patient_state.working_memory == {"last_observation": "I am thinking about that."}
    assert restored.session.metadata["practice_branch"]["turn_id"] == "turn_0004"
    assert restored.public_view.progress["practice_branch"] == 1
    assert "turn_0004" in service.repository.branchable_turns("original")
    say("alternative", "alternative fourth utterance")
    say("alternative", "alternative sixth utterance")
    assert service.branch_before_turn("original", "turn_0004", "alternative").public_view.current_turn_index == 7
    assert service.get_snapshot("original") == parent
    alternative = service.get_snapshot("alternative")
    assert all("family event" not in t.text for t in alternative.public_view.transcript)
    assert alternative.private_patient_state.disclosed_fact_ids == []

    # Launch the saved rewrite through the learning API as a learner.
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from domains.theraskill.theraskill_simulation.learning import LearningService
    from domains.theraskill.theraskill_simulation.learning_practice import LearningPracticeService, create_practice_router
    from domains.theraskill.theraskill_simulation.training import SQLiteTrainingRepository, TrainingAssignment
    training = SQLiteTrainingRepository(tmp_path / "training.sqlite")
    training.add_assignment(TrainingAssignment(assignment_id="practice", title="Practice", assignee="learner",
                                              scenario_ids=[scenario_id], skill_tags=["reflection"]))
    learning = LearningService(training, service)
    attempt = learning.link("practice", "original")
    class Judge:
        def evaluate(self, **kwargs):
            return {"status":"complete", "assessment_kind":"formative", "objectives":[
                {"objective_id":"reflection", "transcript_evidence":[{"turn_id":"turn_0004", "quote":"fourth utterance"}]}]}
    practice = LearningPracticeService(learning, Judge, tmp_path / "jobs")
    try:
        job = practice.judge_attempt(attempt["id"], "en")
        practice.jobs._executor.shutdown(wait=True)
        app = FastAPI()
        app.include_router(create_practice_router(practice, lambda: ActorRole.HUMAN_THERAPIST))
        path = "/learning/judge-jobs/" + job["job_id"]
        with TestClient(app) as client:
            assert "turn_0004" in client.get(path + "/context").json()["branchable_turns"]
            saved = client.post(path + "/rewrites", json={"objective_id":"reflection", "turn_id":"turn_0004",
                                "request_id":"again", "response":"My rewritten response"})
            assert saved.status_code == 201
            route = path + "/rewrites/again/branch"
            new_id = client.post(route).json()["session_id"]
            assert client.post(route).json()["session_id"] == new_id
            assert [t.text for t in service.get_snapshot(new_id).public_view.transcript[3:]] == [
                "My rewritten response", "I am thinking about that."]
    finally:
        practice.jobs._executor.shutdown(wait=True)

    # Legacy sessions may still have a transcript without its private predecessor.
    with service.repository.transaction() as db:
        db.execute("DELETE FROM snapshots WHERE session_id=? AND snapshot_id=?",
                   ("original", restored.session.metadata["practice_branch"]["snapshot_id"]))
    assert "turn_0004" not in service.repository.branchable_turns("original")
    with pytest.raises(ValueError, match="restorable snapshot"):
        service.branch_before_turn("original", "turn_0004", "legacy")


def test_review_failure_classifies_evidence_and_preserves_transcript_for_retry(tmp_path):
    import json
    from subprocess import CompletedProcess
    from domains.theraskill.theraskill_simulation.engines import _adapter_error

    report = tmp_path / "summary.json"
    detail = "Analysis must cite supplied source evidence"
    report.write_text(json.dumps({"error": {"type": "ValueError", "details": detail}}))
    stderr = json.dumps({"stage": "session_summary", "parsed_stdout": {"output": str(report)}})
    message = _adapter_error(CompletedProcess([], 1, stdout="", stderr=stderr))
    assert message == "ValueError: " + detail

    class Interrupted:
        def review(self, snapshot):
            raise RuntimeError(message + " " + str(report))

    service = _service(tmp_path)
    service.therapist_engine = _Therapist()
    service.reviewer_engine = Interrupted()
    source = service.create_session(scenario_id="scenario::review-test",
                                    mode=SessionMode.HUMAN_CLIENT_ROLE_VS_THERAPIST)
    sid = source.session.session_id
    service.submit_turn(sid, text="I am worried about work.", actor=ActorRole.HUMAN_CLIENT_ROLE,
                        idempotency_key="first")
    original = service.complete_session(sid, defer_review=True).public_view.transcript
    assert service.process_one_pending_review()
    visible = service.export_session(sid)
    assert visible["public_view"]["review"]["findings"][0]["code"] == "review_evidence_invalid"
    assert str(report) not in json.dumps(visible)
    service.reviewer_engine = _Reviewer()
    service.retry_review(sid)
    assert service.process_one_pending_review()
    result = service.get_snapshot(sid).public_view
    assert result.review.status == "complete"
    assert result.transcript == original
