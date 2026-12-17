"""Learning routes attached to the existing simulation API."""
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field,ConfigDict,StrictFloat,StrictInt,StrictBool
from typing import Literal
from .contracts import ActorRole,SessionMode,SessionLanguage
from .course_mechanisms import OpportunityRecord, DelayedOutcome


class AttemptRequest(BaseModel):
    session_id:str


class PracticeRequest(BaseModel):
    scenario_id:str
    decision_id:str|None=None
    language:SessionLanguage=SessionLanguage.ZH
    request_id:str=Field(min_length=1,max_length=160)


class ReleaseRequest(BaseModel):
    config: dict
    expected_revision: int = Field(ge=0)
    reviewer: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=1, max_length=2000)


class DecisionRequest(BaseModel):
    request_id: str = Field(min_length=1, max_length=160)


class ChoiceRequest(BaseModel):
    scenario_id: str
    reason: str = Field(default="", max_length=2000)


class BehaviorObservation(BaseModel):
    """One teacher observation of one configured course behaviour."""
    model_config = ConfigDict(extra='forbid')
    behavior: str = Field(min_length=1, max_length=500)
    status: Literal['observed', 'not_observed', 'not_applicable']
    score: StrictFloat | StrictInt | None = Field(default=None, ge=1, le=5)
    note: str = Field(default='', max_length=2000)


class ObjectiveObservation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['observed', 'not_observed', 'not_applicable']
    note: str = Field(default='', max_length=2000)


class ReviewRequest(BaseModel):
    ai_visibility: Literal["hidden", "revealed", "unknown"] = "unknown"
    seen_judge_jobs: list[str] = Field(default_factory=list, max_length=100)
    objective_observations: dict[str,ObjectiveObservation] = Field(default_factory=dict, max_length=32)
    model_config = ConfigDict(extra='forbid')
    decision:str
    ratings:dict[str,StrictFloat|StrictInt]=Field(default_factory=dict)
    comment:str=Field(min_length=1)
    reviewer:str=Field(min_length=1)
    safety_issue: StrictBool = False
    performance_level:str=Field(default='guided', pattern='^(guided|independent)$')
    transfer_context:str=Field(default='', max_length=500)
    evidence_unit_ids:list[str]=Field(default_factory=list, max_length=30)
    behavior_observations:dict[str,list[BehaviorObservation]]=Field(default_factory=dict, max_length=32)


class ReflectionRequest(BaseModel):
    reflection:str=Field(default='', max_length=2000)


def create_learning_router(learning,service,caller_role):
    from .course_mechanisms import CourseMechanisms
    mechanisms = CourseMechanisms(learning)
    router=APIRouter()
    def execute(fn):
        try:return fn()
        except KeyError:raise HTTPException(404,'Learning record not found') from None
        except ValueError as exc:raise HTTPException(422,str(exc)) from None

    @router.get('/assignments/{assignment_id}/mechanisms')
    def policies(assignment_id: str, _role: ActorRole=Depends(caller_role)):
        return execute(lambda: {"policies": mechanisms.policies(assignment_id), "latest": mechanisms.latest(assignment_id)})

    @router.post('/assignments/{assignment_id}/mechanisms/{mechanism}')
    def release(assignment_id: str, mechanism: Literal["patient","curriculum"], body: ReleaseRequest,
                role: ActorRole=Depends(caller_role)):
        if role != ActorRole.INSTRUCTOR:
            raise HTTPException(403, "Instructor role required")
        return execute(lambda: mechanisms.publish(assignment_id, mechanism, **body.model_dump()))

    @router.get('/assignments/{assignment_id}/mechanisms/{mechanism}/history')
    def releases(assignment_id: str, mechanism: Literal["patient","curriculum"], _role: ActorRole=Depends(caller_role)):
        return execute(lambda: mechanisms.history(assignment_id,mechanism))

    @router.post('/assignments/{assignment_id}/observations')
    def observation(assignment_id: str, body: OpportunityRecord, role: ActorRole=Depends(caller_role)):
        if role != ActorRole.INSTRUCTOR:
            raise HTTPException(403,"Instructor role required")
        return execute(lambda: mechanisms.record(assignment_id,body))

    @router.post('/assignments/{assignment_id}/delayed-outcomes')
    def outcome(assignment_id: str, body: DelayedOutcome, role: ActorRole=Depends(caller_role)):
        if role != ActorRole.INSTRUCTOR:
            raise HTTPException(403,"Instructor role required")
        return execute(lambda: mechanisms.record(assignment_id,body))

    @router.post('/assignments/{assignment_id}/decisions')
    def decide(assignment_id: str, body: DecisionRequest, _role: ActorRole=Depends(caller_role)):
        return execute(lambda: mechanisms.decide(assignment_id,body.request_id))

    @router.post('/assignments/{assignment_id}/decisions/{decision_id}/choice')
    def choice(assignment_id: str, decision_id: str, body: ChoiceRequest, role: ActorRole=Depends(caller_role)):
        return execute(lambda: mechanisms.choose(assignment_id,decision_id,body.scenario_id,role.value,body.reason))

    @router.get('/learning/report')
    def report(assignee:str|None=None,role:ActorRole=Depends(caller_role)):
        if role not in {ActorRole.INSTRUCTOR,ActorRole.RESEARCHER,ActorRole.SYSTEM} and not assignee:
            raise HTTPException(400,'Choose the assignment learner label')
        return execute(lambda:learning.report(assignee))

    @router.get('/assignments/{assignment_id}/progress')
    def progress(assignment_id:str,_role:ActorRole=Depends(caller_role)):
        return execute(lambda:learning.progress(assignment_id))

    @router.post('/assignments/{assignment_id}/attempts',status_code=201)
    def link(assignment_id:str,body:AttemptRequest,_role:ActorRole=Depends(caller_role)):
        return execute(lambda:learning.link(assignment_id,body.session_id))

    @router.post('/assignments/{assignment_id}/practice',status_code=201)
    def practice(assignment_id:str,body:PracticeRequest,_role:ActorRole=Depends(caller_role)):
        def start():
            import hashlib
            assignment=learning.assignment(assignment_id)
            if body.scenario_id not in assignment.scenario_ids:raise ValueError('Scenario is not in assignment')
            sid='session_'+hashlib.sha256((assignment_id+':'+body.request_id).encode()).hexdigest()[:32]
            from .repository import SessionNotFoundError
            options = {}
            if body.decision_id:
                latest = mechanisms.choice_for_practice(assignment_id, body.decision_id, body.scenario_id)
                patient = latest["patient"]
                options["course_run"] = {"decision_id": body.decision_id, "patient": patient,
                    "curriculum_version":latest.get("curriculum_version"), "guidance":latest.get("guidance")}
                if latest.get("transfer"):
                    options["course_run"]["transfer"] = latest["transfer"]
            elif hasattr(service,"patient_engine"):
                from .learning_judge import load_guidance
                policies = mechanisms.policies(assignment_id)
                options["course_run"] = {"patient":policies["patient"],"curriculum_version":policies["curriculum"]["version"],
                                         "guidance":load_guidance()}
            try:snapshot=service.get_snapshot(sid)
            except SessionNotFoundError:snapshot=service.create_session(scenario_id=body.scenario_id,mode=SessionMode.HUMAN_THERAPIST_VS_PATIENT,language=body.language,session_id=sid,**options)
            if snapshot.public_view.scenario.scenario_id!=body.scenario_id:raise ValueError('Request ID reused for a different scenario')
            if body.decision_id and snapshot.session.metadata.get("course_run",{}).get("decision_id") != body.decision_id:
                raise ValueError("Request ID reused for a different curriculum decision")
            return learning.link(assignment_id,sid)
        return execute(start)

    @router.post('/learning/attempts/{attempt_id}/review',status_code=201)
    def review(attempt_id:str,body:ReviewRequest,role:ActorRole=Depends(caller_role)):
        if role!=ActorRole.INSTRUCTOR:raise HTTPException(403,'Instructor role is required')
        return execute(lambda:learning.review(attempt_id,body.decision,body.ratings,body.comment,body.reviewer,
                                               performance_level=body.performance_level,transfer_context=body.transfer_context,
                                               ai_visibility=body.ai_visibility,seen_judge_jobs=body.seen_judge_jobs,
                                               evidence_unit_ids=body.evidence_unit_ids,safety_issue=body.safety_issue,
                                               objective_observations={key: value.model_dump() for key, value in body.objective_observations.items()},
                                               behavior_observations={key:[item.model_dump(mode='json') for item in value]
                                                                     for key,value in body.behavior_observations.items()}))

    @router.post('/learning/attempts/{attempt_id}/reflection')
    def reflection(attempt_id:str,body:ReflectionRequest,role:ActorRole=Depends(caller_role)):
        if role not in {ActorRole.HUMAN_THERAPIST, ActorRole.INSTRUCTOR}:
            raise HTTPException(403,'Learner or instructor role is required')
        return execute(lambda:learning.save_reflection(attempt_id,body.reflection))

    return router
