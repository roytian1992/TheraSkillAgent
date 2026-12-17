"""Replay paired learner evidence, allocate a frozen trial, or analyze blinded transfer outcomes."""
import argparse
import math
import random
from collections import Counter
from pathlib import Path

from learning_mechanisms import read, write
from domains.theraskill.theraskill_simulation.adaptive_course import recommend
from domains.theraskill.theraskill_simulation.mechanism_audit import digest
from domains.theraskill.theraskill_simulation.study_statistics import stratified_allocation

ARMS = ("fixed","information_gain")
ENDPOINTS = ("immediate","delayed")


def sensitivity():
    skills = ("reflection","invitation")
    pool = [{"id":"fresh-"+skill,"skill":skill,"cue":"implicit","difficulty":"medium","approved":True} for skill in skills]
    results = []
    for weak in skills:
        history = [{"source_group":skill+"-"+cue,"at":"01","skill":skill,"source":"teacher_independent",
                    "cue":cue,"difficulty":"medium","success":skill!=weak or cue=="explicit","observed":True,"support":"none"}
                   for skill in skills for cue in ("explicit","implicit")]
        future = [{**o,"at":"03","source_group":"future-"+o["source_group"],"success":not o["success"]} for o in history]
        decisions = {p:recommend(pool,history,as_of="02",strategy=p) for p in ARMS}
        tests = {"targets_diagnostic_gap":decisions["information_gain"]["selected"]=="fresh-"+weak,
                 "future_blind":recommend(pool,history+future,as_of="02")==decisions["information_gain"],
                 "order_invariant":recommend(list(reversed(pool)),history,as_of="02")["selected"]=="fresh-"+weak}
        results.append({"weak":weak,"score":sum(o["success"] for o in history),"history":history,"decisions":decisions,"checks":tests})
    return {"source":"synthetic_designed_evidence_swap","learners":results,"all_pass":all(all(r["checks"].values()) for r in results)}


def unit_score(x):
    return type(x) in {float,int} and math.isfinite(x) and 0<=x<=1


def allocate(config, participants):
    for k in ("judge_version","patient_version","rubric_version","dose_minutes","cases_per_learner","seed","source"):
        if not config.get(k):
            raise ValueError("Missing trial binding: "+k)
    if config["source"] not in {"synthetic_dry_run","authorized_study"} or any(not unit_score(r.get("pretest")) for r in participants):
        raise ValueError("Need a trial source and normalized pretests")
    if any(not r.get("learner") or not r.get("pretest_stratum") for r in participants):
        raise ValueError("Missing participant or pretest stratum")
    groups = stratified_allocation(participants,list(ARMS),config["seed"])
    return {"config":config,"allocation":{r["learner"]:{**groups[r["learner"]],"pretest":r["pretest"]} for r in participants},
            "inputs_sha256":digest([config,participants]),"primary":"immediate","secondary":"delayed"}


def adjusted_difference(rows):
    """Arm effect in a regression of blinded score on arm and baseline score."""
    arms = [[r for r in rows if r["arm"]==a] for a in ARMS]
    if any(not arm for arm in arms):
        return None
    means = [(sum(r["pretest"] for r in arm)/len(arm),sum(r["score"] for r in arm)/len(arm)) for arm in arms]
    covariance = sum((r["pretest"]-x)*(r["score"]-y) for arm,(x,y) in zip(arms,means) for r in arm)
    variance = sum((r["pretest"]-x)**2 for arm,(x,y) in zip(arms,means) for r in arm)
    slope = covariance/variance if variance else 0.0
    return means[1][1]-means[0][1]-slope*(means[1][0]-means[0][0])


def analyze(binding, observations):
    config, cohort = binding["config"],binding["allocation"]
    seen = set()
    retained = []
    immediate_groups = {r["learner"]:r.get("source_group") for r in observations if r.get("assessment")=="immediate"}
    deviations = []
    for r in observations:
        learner,endpoint = r["learner"],r["assessment"]
        key = (learner,endpoint)
        if learner not in cohort or endpoint not in ENDPOINTS or key in seen:
            raise ValueError("Unknown participant, endpoint, or duplicate outcome")
        seen.add(key)
        failed = [k for k in ("judge_version","patient_version","rubric_version") if r.get(k)!=config[k]]
        failed += [k for k in ("blind","unassisted","observed") if r.get(k) is not True]
        if not r.get("source_group") or not isinstance(r.get("seen_groups"),list) or r["source_group"] in r["seen_groups"]:
            failed.append("novelty")
        elif endpoint=="delayed" and immediate_groups.get(learner)==r["source_group"]:
            failed.append("repeated_posttest_group")
        if not unit_score(r.get("score")):
            failed.append("score")
        dose = {k:r.get(k) for k in ("dose_minutes","cases_per_learner")}
        if failed or any(v!=config[k] for k,v in dose.items()):
            deviations.append({"learner":learner,"assessment":endpoint,"issues":failed,"actual_dose":dose})
        if not failed:
            retained.append({**r,**cohort[learner]})
    results = {}
    for endpoint in ENDPOINTS:
        rows = [r for r in retained if r["assessment"]==endpoint]
        arms = [[r for r in rows if r["arm"]==a] for a in ARMS]
        rng = random.Random(config["seed"])
        interval = None
        if all(len(arm)>=2 for arm in arms):
            draws = sorted(adjusted_difference(rng.choices(arms[0],k=len(arms[0]))+rng.choices(arms[1],k=len(arms[1]))) for _ in range(1000))
            interval = [draws[25],draws[974]]
        results[endpoint] = {"assigned":dict(Counter(r["arm"] for r in cohort.values())),
                            "observed":{k:len(arm) for k,arm in zip(ARMS,arms)},"adjusted_difference":adjusted_difference(rows),
                            "descriptive_95_interval":interval,"missing_records":sum((p,endpoint) not in seen for p in cohort)}
    return {"source":config["source"],"estimand":"assigned policy difference in observed eligible scores, adjusted for pretest",
            "outcomes":results,"deviations":deviations}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="task",required=True)
    sub.add_parser("sensitivity").add_argument("output",type=Path)
    for name,keys in (("allocate",("config","participants","output")),("analyze",("allocation","outcomes","output"))):
        stage=sub.add_parser(name)
        for k in keys:stage.add_argument(k,type=Path)
    args=parser.parse_args()
    if args.task=="sensitivity":
        value=sensitivity()
    elif args.task=="allocate":
        value=allocate(read(args.config),read(args.participants))
    else:
        value=analyze(read(args.allocation),read(args.outcomes))
    write(args.output,value)
