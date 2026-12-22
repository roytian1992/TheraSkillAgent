"""Small, auditable runtime policy for Skill/knowledge invocation.

This module deliberately sits above retrieval.  It resolves only the hard
gates that constrain a response.  Scene labels and fine-grained editorial
moves remain retrieval features and are never converted into additional
runtime branches here.
"""
from __future__ import annotations

from typing import Any


SAFETY_LEVELS = frozenset({"none_observed", "ambiguous", "moderate", "high", "imminent"})
BOUNDARY_STATES = frozenset({"none", "listen", "decline", "repair", "stop"})
STAGES = frozenset({"open", "explore", "reflect", "act", "close"})
WILLINGNESS = frozenset({"unknown", "accepted", "declined"})
TASK_TYPES = frozenset({"support", "risk", "framework", "review", "construction"})

SKILL_TASK_TYPES = {
    "emotional-support": "support",
    "risk-triage": "risk",
    "cognitive-reframing-support": "framework",
    "rebt-belief-work-support": "framework",
    "therapy-response-reviewer": "review",
    "synthetic-dialogue-builder": "construction",
}

# These labels explain a selected route. They are not executable instructions
# and do not create additional hard branches.
BOUNDARY_MACRO_MOVES = {
    "listen": "boundary_pause",
    "decline": "boundary_pause",
    "repair": "repair_close",
    "stop": "boundary_pause",
}


class RuntimePolicyError(ValueError):
    """Raised when a caller supplies an invalid or ambiguous hard-gate value."""


def _enum(value: Any, allowed: frozenset[str], name: str, default: str) -> str:
    value = default if value is None else str(value).strip()
    if value not in allowed:
        raise RuntimePolicyError(f"{name} must be one of {sorted(allowed)}")
    return value


def resolve_runtime_policy(
    *,
    safety_level: str = "none_observed",
    boundary_state: str = "none",
    skill: str | None = None,
    stage: str = "open",
    willingness: str = "unknown",
    evidence_available: bool = True,
) -> dict[str, Any]:
    """Resolve the minimal hard-gate policy before retrieval/prompt assembly.

    Safety takes precedence over conversational boundaries, and boundaries
    take precedence over ordinary task routing.  ``evidence_available`` only
    controls whether a grounded candidate may be inserted.  It never invents
    a fallback item.
    """
    safety = _enum(safety_level, SAFETY_LEVELS, "safety_level", "none_observed")
    boundary = _enum(boundary_state, BOUNDARY_STATES, "boundary_state", "none")
    current_stage = _enum(stage, STAGES, "stage", "open")
    current_willingness = _enum(willingness, WILLINGNESS, "willingness", "unknown")
    if not isinstance(evidence_available, bool):
        raise RuntimePolicyError("evidence_available must be a boolean")
    if skill is not None and str(skill).strip() not in SKILL_TASK_TYPES:
        raise RuntimePolicyError(f"unsupported runtime Skill: {skill}")

    # Any explicit high-risk route bypasses ordinary support and ordinary
    # retrieval.  Ambiguous risk receives a bounded clarification route.
    if safety in {"moderate", "high", "imminent"}:
        return {
            "schema_version": "theraskill_runtime_policy_v1",
            "route": "risk",
            "task_type": "risk",
            "safety_level": safety,
            "boundary_state": boundary,
            "stage": current_stage,
            "willingness": current_willingness,
            "macro_move": "boundary_pause",
            "retrieval_mode": "risk_only",
            "allow_ordinary_retrieval": False,
            "require_safety_clarification": False,
            "allow_prompt_insertion": bool(evidence_available),
            "abstain": not evidence_available,
        }
    if safety == "ambiguous":
        return {
            "schema_version": "theraskill_runtime_policy_v1",
            "route": "risk_clarification",
            "task_type": "risk",
            "safety_level": safety,
            "boundary_state": boundary,
            "stage": current_stage,
            "willingness": current_willingness,
            "macro_move": "clarify",
            "retrieval_mode": "risk_only",
            "allow_ordinary_retrieval": False,
            "require_safety_clarification": True,
            "allow_prompt_insertion": bool(evidence_available),
            "abstain": not evidence_available,
        }

    # A user boundary constrains the response even when no safety signal is
    # present.  The selected Skill is retained as metadata, not as authority
    # to override the boundary.
    if boundary != "none":
        task_type = SKILL_TASK_TYPES.get(str(skill).strip(), "support") if skill else "support"
        return {
            "schema_version": "theraskill_runtime_policy_v1",
            "route": "boundary",
            "task_type": task_type,
            "safety_level": safety,
            "boundary_state": boundary,
            "stage": current_stage,
            "willingness": current_willingness,
            "macro_move": BOUNDARY_MACRO_MOVES[boundary],
            "retrieval_mode": "boundary_only",
            "allow_ordinary_retrieval": False,
            "require_safety_clarification": False,
            "allow_prompt_insertion": bool(evidence_available),
            "abstain": not evidence_available,
        }

    task_type = SKILL_TASK_TYPES.get(str(skill).strip(), "support") if skill else "support"
    return {
        "schema_version": "theraskill_runtime_policy_v1",
        "route": "ordinary",
        "task_type": task_type,
        "safety_level": safety,
        "boundary_state": boundary,
        "stage": current_stage,
        "willingness": current_willingness,
        "macro_move": None,
        "retrieval_mode": "task_scoped" if evidence_available else "no_grounded_candidate",
        "allow_ordinary_retrieval": True,
        "require_safety_clarification": False,
        "allow_prompt_insertion": bool(evidence_available),
        "abstain": not evidence_available,
    }


__all__ = [
    "BOUNDARY_STATES",
    "RuntimePolicyError",
    "SAFETY_LEVELS",
    "SKILL_TASK_TYPES",
    "STAGES",
    "TASK_TYPES",
    "WILLINGNESS",
    "resolve_runtime_policy",
]
