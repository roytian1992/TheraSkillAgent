"""One learner's comparison of original and rewritten responses at the same event boundary."""
import hashlib
import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .course_mechanisms import CourseMechanisms


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: str = Field(min_length=1,max_length=600)
    skill: str | None = Field(default=None,min_length=1,max_length=160)


class Debrief(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    arm: Literal["original","rewrite"]
    role: Literal["trainee","patient"]
    quote: str = Field(min_length=1,max_length=1000)
    supported: str = Field(min_length=1,max_length=2000)
    alternative: str = Field(min_length=1,max_length=2000)


def load(practice, job_id, rewrite_id):
    job = practice.jobs.get(job_id)
    if not job or job["status"]!="completed":
        raise KeyError(job_id)
    with practice.repo._connect() as db:
        row = db.execute("SELECT payload FROM learning_feedback_actions WHERE job_id=? AND kind='rewrite' AND request_id=?",
                         (job_id,rewrite_id)).fetchone()
    if not row:
        raise KeyError(rewrite_id)
    action = json.loads(row[0])
    if not action["session_id"]:
        raise ValueError("This single-turn exercise has no historical session")
    return job,action


def saved(practice, job_id, rewrite_id, stage, payload):
    with practice.repo._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload FROM learning_branch_debrief WHERE job_id=? AND rewrite_id=? AND stage=?",
                         (job_id,rewrite_id,stage)).fetchone()
        if row:
            old = json.loads(row[0])
            if old["value"]!=payload:
                raise ValueError("This stage already has a saved response for this rewrite")
            return old
        record = {"at":datetime.now(timezone.utc).isoformat(),"value":payload}
        db.execute("INSERT INTO learning_branch_debrief VALUES (?,?,?,?)",
                   (job_id,rewrite_id,stage,json.dumps(record,ensure_ascii=False)))
    return record


def history(practice, job_id, rewrite_id):
    with practice.repo._connect() as db:
        rows = db.execute("SELECT stage,payload FROM learning_branch_debrief WHERE job_id=? AND rewrite_id=?",
                          (job_id,rewrite_id)).fetchall()
    return {stage:json.loads(raw) for stage,raw in rows}


def pair_at(turns, idx, text):
    if idx is None or len(turns)<idx+2:
        raise ValueError("The immediate patient response at this turn is unavailable")
    trainee,patient = turns[idx:idx+2]
    if trainee["role"] not in {"trainee","therapist","human_therapist"} or trainee["text"]!=text or patient["role"] not in {"patient","patient_agent","human_patient"}:
        raise ValueError("The saved dialogue does not match this rewrite")
    return {role:{"turn_id":turn["turn_id"],"text":turn["text"]} for role,turn in (("trainee",trainee),("patient",patient))}


def prepare(practice, job_id, rewrite_id, form):
    job,action = load(practice,job_id,rewrite_id)
    turns = job["request"]["snapshot"]["transcript"]
    index = next((i for i,t in enumerate(turns) if t["turn_id"]==action["turn_id"]),None)
    original = pair_at(turns,index,action["original"])
    skill = form.skill or action["objective_id"]
    if skill not in {g["id"] for g in job["request"]["snapshot"]["objectives"]}:
        raise ValueError("Choose a skill from the frozen course rubric")
    saved(practice,job_id,rewrite_id,"intent",{"action":form.action,"skill":skill})
    existing = history(practice,job_id,rewrite_id)
    if "comparison" in existing:
        return existing
    sid,_ = practice.branch_rewrite(job_id,rewrite_id)
    snap = practice.learning.sessions.get_snapshot(sid)
    origin = snap.session.metadata["practice_branch"]
    branch_turns = [t.model_dump(mode="json") for t in snap.public_view.transcript]
    # The job transcript can omit non-dialogue events. Use the actual restored snapshot length.
    prior = practice.learning.sessions.repository.snapshot_before_turn(action["session_id"],action["turn_id"])
    if origin["snapshot_id"]!=prior.snapshot_id:
        raise ValueError("Historical prefix differs from the restored branch")
    rewrite = pair_at(branch_turns,len(prior.public_view.transcript),action["response"])
    comparison = {"original":original,"rewrite":rewrite,"parent":action["session_id"],"branch":sid,
                  "prefix":origin,"skill":skill,"viewed":action.get("viewed",[])}
    saved(practice,job_id,rewrite_id,"comparison",comparison)
    return history(practice,job_id,rewrite_id)


def reflect(practice, job_id, rewrite_id, form):
    load(practice,job_id,rewrite_id)
    rows = history(practice,job_id,rewrite_id)
    if "comparison" not in rows:
        raise ValueError("Open both continuations before saving the debrief")
    pair = rows["comparison"]["value"]
    turn = pair[form.arm][form.role]
    start = turn["text"].find(form.quote)
    if start<0:
        raise ValueError("The quotation must appear in the chosen turn")
    note = {**form.model_dump(),"turn_id":turn["turn_id"],"start":start,"end":start+len(form.quote)}
    return saved(practice,job_id,rewrite_id,"reflection",note)


def transfer_decision(practice, job_id, rewrite_id):
    job,action = load(practice,job_id,rewrite_id)
    rows = history(practice,job_id,rewrite_id)
    if "reflection" not in rows:
        raise ValueError("Save an evidence-based comparison before requesting a transfer case")
    assignment_id = job["request"]["snapshot"]["context"]["assignment_id"]
    key = hashlib.sha256(json.dumps([job_id,rewrite_id]).encode()).hexdigest()
    transfer = {"job_id":job_id,"rewrite_id":rewrite_id,"skill":rows["comparison"]["value"]["skill"],"condition":"unprompted"}
    return CourseMechanisms(practice.learning).decide(assignment_id,"transfer-"+key,transfer=transfer)
