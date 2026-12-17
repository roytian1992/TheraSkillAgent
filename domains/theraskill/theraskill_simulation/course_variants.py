"""Generate a missing teaching opportunity and admit reviewed variants to its assignment."""
import json
from typing import Literal

from pydantic import BaseModel, Field

from .course_mechanisms import CourseMechanisms, now
from .mechanism_audit import digest
from .scenario_generation import ScenarioGenerationBatchRequest


class VariantRequest(BaseModel):
    skill: str
    cue: Literal["implicit","explicit"]
    difficulty: Literal["low","medium","high"] = "medium"
    count: int = Field(default=2, ge=1, le=12)
    parent_scenario_id: str | None = None
    minutes: int = Field(default=10, gt=0, le=360)
    language: Literal["zh","en"] = "zh"


class VariantAdmission(BaseModel):
    scenario_ids: list[str] = Field(min_length=1)
    reviewer: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    expected_revision: int = Field(ge=0)


def generation_request(learning, assignment_id, form):
    assignment = learning.assignment(assignment_id)
    course = learning.repo.get_course(assignment.course_id) if assignment.course_id else None
    goals = course.learning_objectives if course else [{"id":s,"description":s} for s in assignment.skill_tags]
    goal = next((g for g in goals if g["id"] == form.skill), None)
    if not goal:
        raise ValueError("Choose a target from this course")
    policy = CourseMechanisms(learning).policies(assignment_id)["curriculum"]["config"]
    for field, value in (("skills",form.skill), ("difficulties",form.difficulty), ("risks","low")):
        if policy[field] and value not in policy[field]:
            raise ValueError("Requested variant falls outside course constraints")
    parent_group = None
    parent_brief = ""
    if form.parent_scenario_id:
        if form.parent_scenario_id not in assignment.scenario_ids:
            raise ValueError("Parent scenario must belong to the assignment")
        parent = learning.sessions.scenario_registry.get(form.parent_scenario_id)
        parent_group = (parent.get("source_group") or policy["opportunities"].get(form.parent_scenario_id,{}).get("source_group")
                        or parent.get("parent_scenario_id") or parent.get("case_id") or form.parent_scenario_id)
        parent_brief = parent.get("scenario_brief","")
    gap = {**form.model_dump(), "assignment_id":assignment_id, "parent_group":parent_group}
    return ScenarioGenerationBatchRequest(course_title=assignment.title, language=form.language,
        brief=f"Create distinct practice opportunities for {goal['description']}. Present a {form.cue} cue. {parent_brief}"[:1200],
        constraints=f"Adult low-risk simulation. Target {form.skill}. Respect these course contexts: {policy['contexts']}.",
        difficulty_band=form.difficulty, count=form.count, skill_tags=[form.skill], learning_objectives=[goal],
        design_retrieval={"course_opportunity_gap":gap})


def admit(learning, assignment_id, job, handoff, rows, form):
    gap = job["request"].get("design_retrieval",{}).get("course_opportunity_gap",{})
    if gap.get("assignment_id") != assignment_id or not handoff["ready"]:
        raise ValueError("Admission requires this assignment's approved batch and current coverage review")
    candidates = {r["scenario_id"]:r for r in rows}
    if len(set(form.scenario_ids)) != len(form.scenario_ids) or set(form.scenario_ids)-set(candidates):
        raise ValueError("Pick distinct approved members of this batch")
    mechanisms = CourseMechanisms(learning)
    with learning.repo._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload_json FROM training_assignments WHERE assignment_id=?", (assignment_id,)).fetchone()
        if not row:
            raise KeyError(assignment_id)
        assignment = json.loads(row[0])
        old = mechanisms._policy(db, assignment_id, "curriculum")
        if set(form.scenario_ids) <= set(assignment["scenario_ids"]):
            return old
        if old["revision"] != form.expected_revision:
            raise ValueError("Curriculum changed since review")
        config = old["config"]
        for key in form.scenario_ids:
            scenario = candidates[key]
            config["opportunities"][key] = {"skill":gap["skill"], "cue":gap["cue"], "minutes":gap["minutes"],
                "context":scenario.get("case_family") or "", "source_group":gap.get("parent_group") or scenario.get("case_id") or key}
        assignment["scenario_ids"] = list(dict.fromkeys([*assignment["scenario_ids"], *form.scenario_ids]))
        db.execute("UPDATE training_assignments SET payload_json=? WHERE assignment_id=?",
                   (json.dumps(assignment,ensure_ascii=False), assignment_id))
        version = digest(config)
        item = {"mechanism":"curriculum", "revision":old["revision"]+1, "version":version,"parent":old["version"],
                "config":config,"reviewer":form.reviewer,"reason":form.reason,"batch_id":job["job_id"],"at":now()}
        db.execute("INSERT INTO course_policy_changes VALUES (?,?,?,?,?)",
                   (assignment_id,"curriculum",item["revision"],version,json.dumps(item,ensure_ascii=False)))
    return item
