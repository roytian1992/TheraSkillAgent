"""Assignment-scoped policy releases, observations and immutable case decisions."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .adaptive_course import BANDS, recommend
from .mechanism_audit import digest
from .transition_policy import BEHAVIORS


class CaseOpportunity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill: str = Field(min_length=1)
    cue: Literal["explicit","implicit"]
    minutes: int = Field(gt=0, le=360)
    source_group: str = Field(min_length=1)
    context: str = ""


class MicroOpportunity(CaseOpportunity):
    difficulty: Literal["low","easy","medium","standard","hard","high"]


class OpportunityRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1, max_length=160)
    source_group: str = Field(min_length=1)
    turn_id: str = Field(min_length=1)
    skill: str
    observed: bool
    success: bool | None
    cue: Literal["implicit","explicit"]
    difficulty: Literal["low","easy","medium","standard","hard","high"]
    source: Literal["teacher_independent","teacher_review","model"]
    support: Literal["none","hint","example","comment","unknown"]
    rewrite: bool = False
    reviewer: str = Field(min_length=1)
    original: str = Field(min_length=1)
    @model_validator(mode="after")
    def opportunity(self):
        if self.observed != (self.success is not None):
            raise ValueError("An observation opportunity needs a result, missing opportunities need a null result")
        return self


class DelayedOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1, max_length=160)
    decision_id: str
    test_case_group: str = Field(min_length=1)
    observed: bool
    unassisted: bool
    delayed: bool
    pretest: float = Field(ge=0,le=1)
    posttest: float = Field(ge=0,le=1)
    reviewer: str = Field(min_length=1)


class CalibrationPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_group: str
    partition: Literal["selection"]
    source: Literal["teacher_independent"]
    predicted: bool
    reference: bool


class CurriculumPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strategy: Literal["fixed","lowest_score","information_gain","learning_gain"] = "fixed"
    tracking: bool = False
    exploration: float = Field(default=0.0, ge=0, le=1)
    calibration: list[CalibrationPair] = Field(default_factory=list)
    opportunities: dict[str,CaseOpportunity] = Field(default_factory=dict)
    micro_opportunities: dict[str,MicroOpportunity] = Field(default_factory=dict)
    risks: list[str] = Field(default_factory=list)
    difficulties: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    contexts: list[str] = Field(default_factory=list)
    minutes: int | None = Field(default=None, gt=0, le=360)


class PatientPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strategy: Literal["baseline","direct","conditional"] = "baseline"
    transition: dict | None = None
    seed: int = 1208

    @model_validator(mode="after")
    def validate_transition(self):
        if self.strategy == "conditional":
            m = self.transition or {}
            if m.get("kind") != "conditional" or set(m.get("weights", {})) != set(BEHAVIORS):
                raise ValueError("Conditional simulation needs a fitted four-behavior model")
            if any(not math.isfinite(w) or abs(w) > 100 for weights in m["weights"].values() for w in weights.values()):
                raise ValueError("Invalid transition coefficients")
            expression = m.get("pause_expression", "explicit_request_zh_v1")
            if expression not in ("label_only", "explicit_request_zh_v1"):
                raise ValueError("Unknown pause expression version")
            self.transition = {**m, "pause_expression": expression}
        return self


POLICIES = {"curriculum":CurriculumPolicy, "patient":PatientPolicy}


def now():
    return datetime.now(timezone.utc).isoformat()


class CourseMechanisms:
    def __init__(self, learning):
        self.learning = learning
        self.repo = learning.repo
        with self.repo._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS course_policy_changes(
              assignment_id TEXT, mechanism TEXT, revision INTEGER, version TEXT, payload TEXT,
              PRIMARY KEY(assignment_id,mechanism,revision));
            CREATE TABLE IF NOT EXISTS course_decisions(
              id TEXT PRIMARY KEY, assignment_id TEXT NOT NULL, request_id TEXT NOT NULL, payload TEXT NOT NULL,
              UNIQUE(assignment_id,request_id));
            CREATE TABLE IF NOT EXISTS course_outcomes(
              assignment_id TEXT, kind TEXT, request_id TEXT, payload TEXT NOT NULL,
              PRIMARY KEY(assignment_id,kind,request_id));
            CREATE TABLE IF NOT EXISTS course_choices(
              id TEXT PRIMARY KEY REFERENCES course_decisions(id), payload TEXT NOT NULL);
            """)

    def _policy(self, db, assignment_id, mechanism):
        if mechanism not in POLICIES:
            raise ValueError("Unknown mechanism")
        row = db.execute("SELECT payload FROM course_policy_changes WHERE assignment_id=? AND mechanism=? "
                         "ORDER BY revision DESC LIMIT 1",(assignment_id,mechanism)).fetchone()
        if row:
            return json.loads(row[0])
        config = POLICIES[mechanism]().model_dump()
        return {"revision":0,"version":digest(config),"config":config,"mechanism":mechanism}

    def policies(self, assignment_id):
        self.learning.assignment(assignment_id)
        with self.repo._connect() as db:
            return {k:self._policy(db,assignment_id,k) for k in POLICIES}

    def publish(self, assignment_id, mechanism, config, expected_revision, reviewer, reason):
        assignment = self.learning.assignment(assignment_id)
        if not reason.strip() or not reviewer.strip() or mechanism not in POLICIES:
            raise ValueError("Choose the mechanism and identify the review decision")
        config = POLICIES[mechanism].model_validate(config).model_dump()
        if mechanism == "curriculum":
            course = self.repo.get_course(assignment.course_id) if assignment.course_id else None
            skills = {o["id"] for o in course.learning_objectives} if course else set(assignment.skill_tags)
            if set(config["opportunities"]) - set(assignment.scenario_ids):
                raise ValueError("Case annotations must belong to this assignment")
            micro = config["micro_opportunities"]
            if micro:
                exercises = {r["practice_id"]:r for r in (course.learning_units or {}).get("micro_practices",[])} if course else {}
                if any(key not in exercises or exercises[key].get("competency_id") != value["skill"] for key,value in micro.items()):
                    raise ValueError("Choose an assigned micro-practice and its target")
            if any(v["skill"] not in skills for v in config["opportunities"].values()):
                raise ValueError("Choose skills from the course rubric")
        with self.repo._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = self._policy(db,assignment_id,mechanism)
            version = digest(config)
            if old["version"] == version:
                return old
            if old["revision"] != expected_revision:
                raise ValueError("Policy changed since review")
            item = {"mechanism":mechanism, "revision":expected_revision+1,"version":version,
                    "parent":old["version"],"config":config,"reviewer":reviewer,"reason":reason,"at":now()}
            db.execute("INSERT INTO course_policy_changes VALUES (?,?,?,?,?)",
                       (assignment_id,mechanism,item["revision"],version,json.dumps(item,ensure_ascii=False)))
        return item

    def history(self, assignment_id, mechanism):
        with self.repo._connect() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT payload FROM course_policy_changes "
                    "WHERE assignment_id=? AND mechanism=? ORDER BY revision",(assignment_id,mechanism))]

    def cases(self, assignment, config):
        cases = []
        registry = self.learning.sessions.scenario_registry
        for scenario_id in assignment.scenario_ids:
            try:
                scenario = registry.get(scenario_id)
            except KeyError:
                continue
            metadata = config["opportunities"].get(scenario_id,{})
            cases.append({**metadata,"id":scenario_id,"difficulty":scenario.get("difficulty_band"),
                          "risk":scenario.get("risk_band"),"context":metadata.get("context") or scenario.get("case_family"),
                          "approved":not scenario.get("generated") or scenario.get("review_status") == "approved",
                          "source_group":scenario.get("source_group") or metadata.get("source_group") or scenario.get("parent_scenario_id") or scenario.get("case_id") or scenario_id})
        return cases

    def observations(self, assignment, cases, config):
        catalog = {c["id"]:c for c in cases}
        rows = []
        for a in self.learning.progress(assignment.assignment_id)["attempts"]:
            review = a.get("human_review")
            if not review or not a.get("human_review_current") or review.get("safety_issue"):
                continue
            case = catalog.get(a["scenario_id"],{})
            for skill,score in review["ratings"].items():
                if case.get("skill") != skill:
                    continue
                rows.append({"source_group":case["source_group"],"attempt_id":a["id"],"at":review["created_at"],
                             "skill":skill,"success":score>=4,"observed":True,"difficulty":case["difficulty"],
                             "cue":case["cue"],"source":"teacher_independent" if review.get("ai_visibility") == "hidden" else "teacher_review",
                             "support":"none" if review["performance_level"]=="independent" else "hint"})
        micro = config.get("micro_opportunities") or {}
        practice = getattr(self.learning, "practice", None)
        if micro and practice:
            submissions = practice.micro_practices(assignment.assignment_id)["submissions"]
            for item in submissions:
                meta = micro.get(item["practice_id"])
                if not meta or not item.get("exercise_current"):
                    continue
                base = {"source_group":meta["source_group"],"skill":meta["skill"],"difficulty":meta["difficulty"],
                        "cue":meta["cue"],"support":"hint" if item["hint_used"] else "none","original":item["response_text"],
                        "submission_id":item["submission_id"],"turn_id":"submission:"+item["submission_id"]}
                for review in item["human_reviews"]:
                    if review.get("score") is not None:
                        rows.append({**base,"at":review["created_at"],"observed":True,"success":review["score"]>=4,
                                     "source":"teacher_independent" if review.get("ai_visibility")=="hidden" else "teacher_review"})
                job = item.get("latest_judge_job") or {}
                if job.get("status")=="completed" and job.get("source_current"):
                    for goal in job["result"]["objectives"]:
                        if goal["objective_id"] == meta["skill"]:
                            score = goal.get("rating")
                            rows.append({**base,"at":job["updated_at"],"source":"model","observed":score is not None,
                                         "success":score>=4 if score is not None else None})
        return rows

    def record(self, assignment_id, entry):
        assignment = self.learning.assignment(assignment_id)
        raw = entry.model_dump()
        kind = "opportunity" if isinstance(entry,OpportunityRecord) else "delayed"
        item = {**raw,"at":now(),"input_sha256":digest(raw)}
        if kind == "opportunity":
            course = self.repo.get_course(assignment.course_id) if assignment.course_id else None
            if entry.skill not in ({o["id"] for o in course.learning_objectives} if course else set(assignment.skill_tags)):
                raise ValueError("Unknown skill for this assignment")
        with self.repo._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT payload FROM course_outcomes WHERE assignment_id=? AND kind=? AND request_id=?",
                              (assignment_id,kind,entry.request_id)).fetchone()
            if prior:
                value = json.loads(prior[0])
                if value["input_sha256"] != item["input_sha256"]:
                    raise ValueError("Outcome request reused for another record")
                return value
            if kind == "delayed":
                row = db.execute("SELECT d.payload,c.payload FROM course_decisions d JOIN course_choices c ON c.id=d.id "
                                 "WHERE d.assignment_id=? AND d.id=?",(assignment_id,entry.decision_id)).fetchone()
                if not row:
                    raise ValueError("Unknown confirmed selection")
                decision, choice = (json.loads(v) for v in row)
                practiced = {o["source_group"] for o in decision["observations"]}
                practiced.update(c["source_group"] for c in decision["candidates"] if c["id"]==choice["scenario_id"])
                chosen = next(c for c in decision["candidates"] if c["id"] == choice["scenario_id"])
                item.update(predicted_before=chosen.get("probability"), chosen=choice["scenario_id"], novel=entry.test_case_group not in practiced,
                            gain=entry.posttest-entry.pretest,propensities={} if choice["override"] else decision["propensities"])
            db.execute("INSERT INTO course_outcomes VALUES (?,?,?,?)",
                       (assignment_id,kind,entry.request_id,json.dumps(item,ensure_ascii=False)))
        return item

    def decide(self, assignment_id, request_id, *, transfer=None):
        assignment = self.learning.assignment(assignment_id)
        with self.repo._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT payload FROM course_decisions WHERE assignment_id=? AND request_id=?",
                                  (assignment_id,request_id)).fetchone()
            if existing:
                decision = json.loads(existing[0])
                if decision.get("transfer") != transfer:
                    raise ValueError("Decision request ID already has a different purpose")
                return decision
            version = self._policy(db,assignment_id,"curriculum")
            patient = self._policy(db,assignment_id,"patient")
            config = version["config"]
            cases = self.cases(assignment,config)
            history = self.observations(assignment,cases,config)
            completed = set(self.learning.progress(assignment_id)["completed_scenarios"])
            pool = [c for c in cases if c["id"] not in completed] or cases
            logged = db.execute("SELECT kind,payload FROM course_outcomes WHERE assignment_id=? ORDER BY rowid",
                                (assignment_id,)).fetchall()
            history += [json.loads(raw) for k,raw in logged if k=="opportunity"]
            if transfer:
                # Include in-progress and ungraded attempts across this learner's assignments.
                prior_groups = {o["source_group"] for o in history}
                for previous in self.repo.list_assignments(assignee=assignment.assignee):
                    previous_policy = self._policy(db,previous.assignment_id,"curriculum")["config"]
                    catalog = {c["id"]:c["source_group"] for c in self.cases(previous,previous_policy)}
                    for a in self.learning.attempts(previous.assignment_id):
                        prior_groups.add(catalog.get(a["scenario_id"],a["scenario_id"]))
                pool = [c for c in pool if c.get("skill")==transfer["skill"] and c["source_group"] not in prior_groups]
            delayed = [json.loads(raw) for k,raw in logged if k=="delayed"]
            calibration = config.get("calibration") or []
            # Conservative beta-binomial estimate of agreement with independent held-out reviewers.
            calibrated_weight = 0.0
            if calibration:
                by_group = {}
                for pair in calibration:
                    by_group.setdefault(pair["source_group"],[]).append(pair["predicted"]==pair["reference"])
                correct = sum(sum(v)/len(v) for v in by_group.values())
                calibrated_weight = max(0, 2*(correct+1)/(len(by_group)+2)-1)
            instant = now()
            key = digest([assignment_id,request_id])
            result = recommend(pool,history,as_of=instant,strategy=config["strategy"],constraints=config,
                               seed=int(key[:12],16),tracking=config["tracking"],model_weight=calibrated_weight,delayed=delayed)
            if transfer:
                result["transfer"] = transfer
                if not result["selected"]:
                    result["reason"] = "no_novel_target_case"
            from .learning_judge import load_guidance
            result.update(id=key,assignment_id=assignment_id,version=version["version"],patient=patient, guidance=load_guidance(),
                          request_id=request_id,observations=history)
            db.execute("INSERT INTO course_decisions VALUES (?,?,?,?)",
                       (key,assignment_id,request_id,json.dumps(result,ensure_ascii=False)))
            return result

    def choose(self, assignment_id, decision_id, scenario_id, actor, reason):
        with self.repo._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM course_decisions WHERE id=? AND assignment_id=?",
                             (decision_id,assignment_id)).fetchone()
            if not row:
                raise KeyError(decision_id)
            decision = json.loads(row[0])
            if scenario_id not in {c["id"] for c in decision["candidates"]}:
                raise ValueError("Choose an approved case from this decision")
            override = scenario_id != decision["selected"]
            if override and (actor != "instructor" or not reason.strip()):
                raise ValueError("Instructor override requires a reason")
            prior = db.execute("SELECT payload FROM course_choices WHERE id=?",(decision_id,)).fetchone()
            if prior:
                choice = json.loads(prior[0])
                if choice["scenario_id"] != scenario_id:
                    raise ValueError("This decision already has a final choice")
                return choice
            choice = {"decision_id":decision_id,"at":now(),"scenario_id":scenario_id,"override":override,
                      "actor":actor,"reason":reason,"patient":decision["patient"],"assignment_id":assignment_id,
                      "curriculum_version":decision["version"], "guidance":decision.get("guidance")}
            if decision.get("transfer"):
                choice["transfer"] = decision["transfer"]
            db.execute("INSERT INTO course_choices VALUES (?,?)",(decision_id,json.dumps(choice,ensure_ascii=False)))
            return choice

    def choice_for_practice(self, assignment_id, decision_id, scenario_id):
        with self.repo._connect() as db:
            row = db.execute("SELECT c.payload FROM course_choices c JOIN course_decisions d ON c.id=d.id "
                             "WHERE d.assignment_id=? AND d.id=?",(assignment_id,decision_id)).fetchone()
        if not row:
            raise ValueError("Confirm a case for this decision first")
        choice = json.loads(row[0])
        if choice["scenario_id"] != scenario_id:
            raise ValueError("Case does not match the confirmed choice")
        return choice

    def latest(self, assignment_id):
        with self.repo._connect() as db:
            row = db.execute("SELECT d.payload,c.payload FROM course_decisions d LEFT JOIN course_choices c ON c.id=d.id "
                             "WHERE d.assignment_id=? ORDER BY d.rowid DESC LIMIT 1",(assignment_id,)).fetchone()
        return {**json.loads(row[0]),"choice":json.loads(row[1]) if row[1] else None} if row else None
