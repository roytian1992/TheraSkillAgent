import pytest

from theraskill_agent.runtime_policy import RuntimePolicyError, resolve_runtime_policy


def test_safety_precedes_boundary_and_ordinary_skill() -> None:
    result = resolve_runtime_policy(
        safety_level="imminent",
        boundary_state="listen",
        skill="emotional-support",
    )
    assert result["route"] == "risk"
    assert result["task_type"] == "risk"
    assert result["allow_ordinary_retrieval"] is False
    assert result["macro_move"] == "boundary_pause"


def test_ambiguous_risk_requires_bounded_clarification() -> None:
    result = resolve_runtime_policy(safety_level="ambiguous", skill="emotional-support")
    assert result["route"] == "risk_clarification"
    assert result["require_safety_clarification"] is True
    assert result["retrieval_mode"] == "risk_only"


def test_moderate_risk_also_bypasses_ordinary_support() -> None:
    result = resolve_runtime_policy(safety_level="moderate", skill="emotional-support")
    assert result["route"] == "risk"
    assert result["allow_ordinary_retrieval"] is False


def test_boundary_precedes_task_but_retains_task_metadata() -> None:
    result = resolve_runtime_policy(
        boundary_state="decline",
        skill="cognitive-reframing-support",
        stage="reflect",
        willingness="declined",
    )
    assert result["route"] == "boundary"
    assert result["task_type"] == "framework"
    assert result["macro_move"] == "boundary_pause"
    assert result["allow_ordinary_retrieval"] is False


def test_ordinary_route_can_abstain_without_inventing_evidence() -> None:
    result = resolve_runtime_policy(
        skill="therapy-response-reviewer", evidence_available=False
    )
    assert result["route"] == "ordinary"
    assert result["retrieval_mode"] == "no_grounded_candidate"
    assert result["abstain"] is True
    assert result["allow_prompt_insertion"] is False


@pytest.mark.parametrize(
    "kwargs",
    [
        {"safety_level": "unknown"},
        {"boundary_state": "suggest"},
        {"stage": "intake"},
        {"willingness": "maybe"},
        {"skill": "made-up-skill"},
        {"evidence_available": 1},
    ],
)
def test_invalid_hard_gate_values_fail_closed(kwargs) -> None:
    with pytest.raises(RuntimePolicyError):
        resolve_runtime_policy(**kwargs)
