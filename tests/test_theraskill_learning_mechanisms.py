"""Exercise source binding, information boundaries and released mechanism choices."""
import copy
import json
from pathlib import Path

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient

from domains.theraskill.theraskill_simulation import adaptive_course as adaptive
from domains.theraskill.theraskill_simulation.contracts import ActorRole
from domains.theraskill.theraskill_simulation.course_mechanisms import CourseMechanisms, PatientPolicy
from domains.theraskill.theraskill_simulation.feedback_evolution import (
    BGECorrectionMemory, examples_from_corrections, few_shot_for_judge, select_candidate)
from domains.theraskill.theraskill_simulation.learning_api import create_learning_router
from domains.theraskill.theraskill_simulation.learning_judge import LearningJudge, load_guidance
from domains.theraskill.theraskill_simulation.mechanism_dataset import (
    freeze_groups,read_jsonl,check_partitions,export_blind,import_blind,redact_excerpt)
from domains.theraskill.theraskill_simulation.transition_policy import assess_transition, sample_behavior, train_transition
from theraskill_agent.skills import SkillManager
from tests.test_theraskill_learning import make_learning_state as setup_learning_state
from tests.test_theraskill_learning_judge import Client,OBJECTIVES,TRANSCRIPT

EXAMPLES=Path(__file__).resolve().parents[1]/"examples/learning_mechanisms"


def test_publication_pins_pause_wording_without_mutating_saved_policy():
    model = {"kind": "conditional", "weights": {
        key: {} for key in ("explore", "pause", "clarify_or_correct", "change_topic")}}
    policy = {"strategy": "conditional", "transition": model}
    published = PatientPolicy.model_validate(policy)
    assert published.transition["pause_expression"] == "explicit_request_zh_v1"
    assert "pause_expression" not in model
    model["pause_expression"] = "label_only"
    assert PatientPolicy.model_validate(policy).transition["pause_expression"] == "label_only"
    model["pause_expression"] = "unknown"
    with pytest.raises(ValueError, match="Unknown pause expression"):
        PatientPolicy.model_validate(policy)


def test_loaded_guidance_reaches_the_actual_judge_and_invalidates_checkpoints(tmp_path):
    document=SkillManager().resolve("course-feedback-guidance").read_text()
    client=Client()
    judge=LearningJudge(tmp_path,tmp_path/"config",client=client,retrieve=lambda *a,**kw:None)
    for marker in ("GUIDANCE-ONE","GUIDANCE-TWO"):
        guide=load_guidance(document+"\n"+marker)
        result=judge.evaluate(objectives=OBJECTIVES,transcript=TRANSCRIPT,guidance=guide,checkpoint_dir=tmp_path)
        assert marker in client.calls[-1][0] and result["guidance"]["sha256"]==guide["sha256"]
        assert result["calls"][0]["guidance_sha256"]==guide["sha256"]
    assert len(client.calls)==2


def test_split_blind_packet_and_disagreement_are_auditable():
    prefixes=read_jsonl(EXAMPLES/"prefixes.jsonl")
    protocol=json.loads((EXAMPLES/"protocol.json").read_text())
    rubric=json.loads((EXAMPLES/"rubric.json").read_text())
    split=freeze_groups(prefixes,protocol,rubric)
    assert split==json.loads((EXAMPLES/"split.json").read_text())
    foreign=next(r for r in prefixes if split["source_groups"][r["source_group"]]=="test")
    with pytest.raises(ValueError,match="Held-out"):
        check_partitions(split,prefixes,[{"source_group":"other","text":foreign["actions"]["changed"]}])
    corrections=read_jsonl(EXAMPLES/"development_corrections.jsonl")
    assert len(examples_from_corrections(corrections+[dict(corrections[0],source_group=foreign["source_group"])],split))==len(corrections)
    public,lookup=export_blind([{"id":"1","condition":"algorithm-name","source":"synthetic_design","export_authorized":True,
                "source_group":"private-group","objective":"invite","turn_id":"pvt-turn","judgment":"an invitation",
                "excerpt":[{"role":"trainee","text":"Pat wrote a@b.com"}]}],b"key",seed=3,redact=lambda s:redact_excerpt(s,["Pat"]))
    visible=json.dumps(public)
    assert all(k not in visible for k in ["Pat","a@b","pvt-turn","private-group","algorithm-name"])
    labels=[{"item":public[0]["item"],"reviewer":r,"kind":"independent","supported":i==0} for i,r in enumerate(["A","B"])]
    assert import_blind(labels,lookup)[0]["disagreement"]


def test_selection_uses_only_past_evidence_and_delayed_overlap():
    cases=[{"id":cue,"skill":"empathy","difficulty":"medium","cue":cue,"approved":True} for cue in ("explicit","implicit")]
    rows=[{"skill":"empathy","at":str(i),"source":"teacher_independent","observed":True,"success":True,"difficulty":"medium",
           "cue":"explicit","support":"none","source_group":str(i)} for i in range(6)]
    decided=adaptive.recommend(cases,rows,as_of="5")
    assert decided["selected"]=="implicit"
    future=[dict(rows[0],source_group="later",at="9",success=False)]
    assert decided==adaptive.recommend(cases,rows+future,as_of="5")
    missing=[dict(rows[0],observed=False,success=None),dict(rows[0],source="model")]
    assert adaptive.posterior(missing,"empathy",as_of="6")[1]==0
    assert adaptive.recommend(cases,rows,strategy="learning_gain",as_of="5")["reason"]=="insufficient_delayed_overlap"
    observed=[dict(at="4",unassisted=True,novel=True,delayed=True,observed=True,chosen=c["id"],gain=i,
                   propensities={"explicit":.5,"implicit":.5}) for i,c in enumerate(cases)]
    bandit=adaptive.recommend(cases,rows,strategy="learning_gain",as_of="5",delayed=observed)
    assert bandit["used"]=="learning_gain" and all(p>0 for p in bandit["propensities"].values())
    assert adaptive.recommend([dict(cases[0],cue=None)],[],as_of="5")["reason"]=="missing_opportunity_or_difficulty"


def test_release_override_and_persisted_case_decision_through_http(tmp_path):
    learning,views=setup_learning_state(tmp_path)
    class Registry:
        def get(self,id):
            return {"scenario_id":id,"difficulty_band":"medium","risk_band":"low","generated":False}
    views.scenario_registry=Registry()
    def actor(x_role:str=Header(default="human_therapist")):
        return ActorRole(x_role)
    app=FastAPI()
    app.include_router(create_learning_router(learning,views,actor))
    base="/assignments/a"
    teacher={"X-Role":"instructor"}
    with TestClient(app) as api:
        initial=api.get(base+"/mechanisms").json()["policies"]["curriculum"]
        config={**initial["config"],"strategy":"information_gain","opportunities":{
            "s1":{"skill":"empathy","cue":"implicit","source_group":"g1","minutes":8},
            "s2":{"skill":"empathy","cue":"explicit","source_group":"g2","minutes":8}}}
        change={"config":config,"expected_revision":0,"reviewer":"T","reason":"reviewed cue opportunities"}
        assert api.post(base+"/mechanisms/curriculum",json=change).status_code==403
        release=api.post(base+"/mechanisms/curriculum",headers=teacher,json=change).json()
        assert release["revision"]==1
        decision=api.post(base+"/decisions",json={"request_id":"same"}).json()
        assert api.post(base+"/decisions",json={"request_id":"same"}).json()==decision
        alternative=next(r["id"] for r in decision["candidates"] if r["id"]!=decision["selected"])
        choice={"scenario_id":alternative,"reason":"different context"}
        path=base+"/decisions/"+decision["id"]+"/choice"
        assert api.post(path,json=choice).status_code==422
        assert api.post(path,json=choice,headers=teacher).json()["override"]
        rollback=api.post(base+"/mechanisms/curriculum",headers=teacher,json={**change,"config":initial["config"],
                          "expected_revision":1,"reason":"rollback"}).json()
        assert rollback["version"]==initial["version"] and rollback["revision"]==2
        assert api.get(base+"/mechanisms").json()["latest"]["version"]==release["version"]


def test_transition_probabilities_are_distinct_from_observational_calibration():
    cases=[{"partition":"development","source_group":str(i),"source":"synthetic_design","state":{},
            "action":action,"behavior":b} for i in range(3) for action,b in [("invite","explore"),("reflect","clarify_or_correct")]]
    model=train_transition(cases)
    draw=sample_behavior(model,"invite",{},seed=17)
    assert draw==sample_behavior(model,"invite",{},seed=17)
    assert draw["probabilities"]["explore"]>sample_behavior(model,"reflect",{},seed=17)["probabilities"]["explore"]
    trial={"source_group":"g","source":"synthetic_design","allowed":["explore"],**draw}
    result=assess_transition([trial])
    assert result["outside_allowed"]["n"]==1 and result["observed_brier"]["n"]==0
    assert assess_transition([{**trial,"source":"authorized_observation"}])["observed_brier"]["n"]==1

def test_variant_generation_source_group_and_admission_are_atomic(tmp_path):
    from domains.theraskill.theraskill_simulation.course_variants import (
        VariantRequest, VariantAdmission, admit, generation_request)
    learning, views = setup_learning_state(tmp_path)
    class Registry:
        def get(self, key):
            return {"scenario_id":key,"source_group":"original-case","scenario_brief":"a difficulty at work",
                    "risk_band":"low","difficulty_band":"medium"}
    views.scenario_registry = Registry()
    req = generation_request(learning,"a",VariantRequest(skill="empathy",cue="implicit",parent_scenario_id="s1"))
    job = {"job_id":"batch","request":req.model_dump()}
    rows = [{"scenario_id":"variant","case_family":"work"}]
    form = VariantAdmission(scenario_ids=["variant"],reviewer="synthetic",reason="coverage reviewed",expected_revision=0)
    with pytest.raises(ValueError, match="coverage"):
        admit(learning,"a",job,{"ready":False},rows,form)
    assert "variant" not in learning.assignment("a").scenario_ids
    release = admit(learning,"a",job,{"ready":True},rows,form)
    assert release["config"]["opportunities"]["variant"]["source_group"] == "original-case"
    assert admit(learning,"a",job,{"ready":True},rows,form) == release
    assert learning.assignment("a").scenario_ids.count("variant") == 1

def test_conditional_complexity_is_chosen_without_training_group_overlap():
    from domains.theraskill.theraskill_simulation.transition_policy import select_transition_complexity
    rows = [{"source_group":g,"case_family":g,"source":"authorized_observation","action":"invite","state":{},
             "behavior":"explore","partition":"development"} for g in ("a","b")]
    selection = [{**rows[0],"source_group":"c","partition":"selection"}]
    fit = select_transition_complexity(rows,selection)
    assert len(fit["validation"]) == 2 and fit["validation"][0]["metric"] == "observed_log_loss"
    with pytest.raises(ValueError, match="held-out"):
        select_transition_complexity(rows,[{**selection[0],"source_group":"a"}])


def test_explicit_correction_of_abstention_survives_export_without_fabricated_evidence():
    from domains.theraskill.theraskill_simulation.correction_export import export_corrections

    finding = {"objective_id":"response", "rationale":"No opportunity observed", "transcript_evidence":[]}
    job = {"job_id":"job", "status":"completed", "request":{"source_id":"src","snapshot":{"transcript":[]}},
           "result":{"objectives":[finding]}}
    permit = {"src":{"source":"authorized_teaching","source_group":"G","export_authorized":True}}
    review = {"kind":"correction", "job_id":"job", "request_id":"R1", "objective_id":"response",
              "reviewer":"tutor", "decision":"revise", "reason":"There was an opportunity to ask."}
    assert not export_corrections([job], [], permit, b"test")
    row, _ = export_corrections([job], [review], permit, b"test")[0]
    assert row["excerpt"] == row["citations"] == []
    evidence, = examples_from_corrections([row], {"source_groups":{"G":"development"}})
    assert evidence["value"]["ai_visibility"] == "unknown" and "independent_judgment" not in evidence["value"]
    assert evidence["value"]["reason"] == review["reason"]
    assert not export_corrections([job], [review], {}, b"test")


def test_reason_ablation_removes_nested_adjudication_and_keeps_decision_only():
    row = {"id":"nested", "source_group":"G", "source":"teacher_revision", "objective_id":"response",
           "original_judgment":"The original label", "excerpt":[{"role":"trainee", "text":"A response"}],
           "error_type":"unsupported", "reason":"PRIMARY-REASON", "independent_judgment":{"rationale":"INDEPENDENT-REASON"},
           "adjudication":{"decision":"retain", "reason":"ADJUDICATED-REASON", "reviewer_note":"PRIVATE-REASON"},
           "near_neighbour":{"text":"NEIGHBOUR-EXAMPLE", "rationale":"NEIGHBOUR-REASON"}}
    manifest = {"source_groups":{"G":"development"}}
    without_reasons = examples_from_corrections([row], manifest, include_reasons=False, include_neighbours=False)[0]["value"]
    assert without_reasons["adjudication"] == {"decision":"retain"}
    for secret in ("PRIMARY-REASON", "INDEPENDENT-REASON", "ADJUDICATED-REASON", "PRIVATE-REASON", "NEIGHBOUR-EXAMPLE"):
        assert secret not in json.dumps(without_reasons)
    no_reason_with_neighbour = examples_from_corrections(
        [row], manifest, include_reasons=False, include_neighbours=True)[0]["value"]
    assert no_reason_with_neighbour["near_neighbour"]["text"] == "NEIGHBOUR-EXAMPLE"
    assert "NEIGHBOUR-REASON" not in json.dumps(no_reason_with_neighbour)


def test_correction_memory_uses_only_frozen_development_and_bge_rank():
    import numpy as np
    rows = [
        {"id":"housing", "source_group":"G1", "value":{"objective_id":"response", "excerpt":"housing conversation"}},
        {"id":"work", "source_group":"G2", "value":{"objective_id":"response", "excerpt":"work conversation"}},
        {"id":"other-objective", "source_group":"G3", "value":{"objective_id":"invitation", "excerpt":"housing invitation"}},
    ]
    manifest = {"source_groups":{"G1":"development", "G2":"development", "G3":"development", "held":"test"}}
    calls=[]
    def fake_bge(texts):
        calls.append(list(texts))
        vectors=[]
        for text in texts:
            v=np.zeros(1024, dtype=np.float32)
            v[0 if "housing" in text else 1]=1
            vectors.append(v)
        return np.stack(vectors)

    memory = BGECorrectionMemory(rows, manifest, embedding_fn=fake_bge)
    hits = memory.retrieve([{"turn_id":"t1", "role":"trainee", "text":"housing case"}], {"response"}, limit=2)
    assert [h["id"] for h in hits] == ["housing", "work"]
    assert hits[0]["score"] > hits[1]["score"]
    assert memory.model == "bge-m3" and len(memory.index_sha256) == 64
    judge_rows = few_shot_for_judge(memory, [{"turn_id":"t1", "role":"trainee", "text":"housing case"}],
                                   {"response"}, manifest, limit=2)
    assert len(judge_rows) == 2 and all(row["split"] == "development" for row in judge_rows)
    assert all(row["source_group"] in {"G1", "G2", "G3"} for row in judge_rows)
    with pytest.raises(ValueError, match="frozen source partition"):
        few_shot_for_judge(memory, [{"turn_id":"t1", "role":"trainee", "text":"housing case"}],
                          {"response"}, {}, limit=2)
    assert len(calls) == 3 and len(calls[0]) == 3 and len(calls[1]) == 1 and len(calls[2]) == 1
    with pytest.raises(ValueError, match="only registered development"):
        BGECorrectionMemory(rows + [{"id":"held", "source_group":"held", "value":{"objective_id":"response"}}],
                            manifest, embedding_fn=fake_bge)


def _selection_rows():
    return [
        {"id": "response", "source_group": group, "status": "complete", "checks": {
            "judgments": 1, "opportunities": 1, "covered": 1, "unsupported": 0,
            "neighbours": 1, "preserved": 1, "abstained": 0, "errors": []}}
        for group in ("a", "b")
    ]


def test_duplicates_cannot_promote_an_identical_candidate():
    limits = {"minimum_labelled_groups": 2, "max_coverage_loss": 0,
              "max_neighbour_loss": 0, "max_unfounded_increase": 0}
    rows = _selection_rows()
    repeated = rows + [copy.deepcopy(rows[0])]
    report = select_candidate({"base": rows, "duplicate": repeated, "same": rows[::-1],
                               "replaced": [rows[0], rows[0]]}, "base", limits)
    assert report["selected"] == "base"
    assert set(report["feasible"]) == {"base", "same"}
    with pytest.raises(ValueError, match="Duplicate"):
        select_candidate({"base": repeated}, "base", limits)


def test_selection_does_not_treat_undefined_rates_as_observed():
    limits = {"minimum_labelled_groups": 2, "max_coverage_loss": 0,
              "max_neighbour_loss": 0, "max_unfounded_increase": 0}
    empty = _selection_rows()
    for item in empty:
        item["checks"].update(neighbours=0, preserved=0)
    assert select_candidate({"base": _selection_rows(), "undefined": empty}, "base", limits)["rejected"] == ["undefined"]
    with pytest.raises(ValueError, match="incomplete"):
        select_candidate({"base": empty}, "base", limits)


def test_retrieval_requires_a_frozen_source_and_valid_split():
    records = read_jsonl(EXAMPLES / "prefixes.jsonl")
    frozen = json.loads((EXAMPLES / "split.json").read_text())
    dev = next(k for k, v in frozen["source_groups"].items() if v == "development")
    check_partitions(frozen, records, [{"source_group": dev, "text": "Development only"}])
    for group in ("", " ", None, "not-in-the-split"):
        with pytest.raises(ValueError, match="source group"):
            check_partitions(frozen, records, [{"source_group": group, "text": "Distinct passage"}])
    tampered = copy.deepcopy(frozen)
    tampered["source_groups"][dev] = "test"
    with pytest.raises(ValueError, match="split"):
        check_partitions(tampered, records)


def test_generator_of_corrections_is_also_checked_for_text_overlap():
    records = read_jsonl(EXAMPLES / "prefixes.jsonl")
    frozen = json.loads((EXAMPLES / "split.json").read_text())
    dev = next(k for k, v in frozen["source_groups"].items() if v == "development")
    held = next(row for row in records if frozen["source_groups"][row["source_group"]] == "test")
    with pytest.raises(ValueError, match="Held-out text"):
        check_partitions(frozen, records, few_shot=iter([{"source_group": dev, "excerpt": held["cue"]}]))
