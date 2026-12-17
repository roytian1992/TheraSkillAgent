"""Bayesian skill estimates and course selection on an approved case pool."""
from __future__ import annotations

import math
import random
from collections import defaultdict

from .mechanism_audit import digest

BANDS = {"low":-0.9, "easy":-0.9, "standard":0.0, "medium":0.0, "high":0.9, "hard":0.9}
# Discrete quadrature of a logistic learner intercept and an implicit-cue slope.
GRID = [(a/2, delta) for a in range(-7,8) for delta in (-1.6,-0.8,0.0,0.8,1.6)]


def sigmoid(x):
    return 1/(1+math.exp(-x))


def response_prob(theta, difficulty, cue, support):
    ability, slope = theta
    return sigmoid(ability - BANDS[difficulty] + (slope if cue == "implicit" else 0)
                   + {"none":0, "hint":0.7, "example":1.2, "comment":0.9}[support])


def normalized(log_weights):
    mx = max(log_weights)
    weights = [math.exp(x - mx) for x in log_weights]
    total = sum(weights)
    return [v/total for v in weights]


def entropy(ps):
    return -sum(p*math.log(p) for p in ps if p > 0)


def usable_observations(history, *, as_of, model_weight):
    """One contribution per original opportunity. Independent teacher judgments take precedence."""
    sources = {}
    for row in history:
        if row["at"] > as_of or row.get("observed") is not True or type(row.get("success")) is not bool:
            continue
        if row.get("difficulty") not in BANDS or row.get("cue") not in {"implicit","explicit"}:
            continue
        if row.get("support") not in {"none","hint","example","comment"}:
            continue
        source = row["source"]
        weight = 1.0 if source in {"teacher_independent","teacher_review"} else model_weight if source == "model" else 0
        if not weight:
            continue
        rank = (source == "teacher_independent", source == "teacher_review", row["support"] == "none",
                not row.get("rewrite",False), row["at"])
        key = (row["source_group"], row["skill"])
        if key not in sources or rank > sources[key][0]:
            sources[key] = (rank,row,weight)
    return [(r,w) for _,r,w in sources.values()]


def posterior(history, skill, *, as_of, model_weight=0.0, tracking=False):
    observations = usable_observations(history,as_of=as_of,model_weight=model_weight)
    others = [(r,w) for r,w in observations if r["skill"] != skill and r["support"] == "none"]
    # The population log-odds prior is weakly pooled with this learner's other skills.
    pos = sum(w*r["success"] for r,w in others)
    neg = sum(w*(1-r["success"]) for r,w in others)
    mean = 0.4*math.log((2+pos)/(2+neg))
    prior = normalized([-0.5*((a-mean)/1.4)**2 - 0.5*((d+0.4)/0.9)**2 for a,d in GRID])
    ps = prior[:]
    used = sorted(((r,w) for r,w in observations if r["skill"] == skill),key=lambda x:x[0]["at"])
    for r,w in used:
        likelihoods = [response_prob(theta,r["difficulty"],r["cue"],r["support"]) for theta in GRID]
        ps = normalized([math.log(max(v,1e-300)) + w*math.log(p if r["success"] else 1-p)
                         for v,p in zip(ps,likelihoods)])
        if tracking:
            # A discrete practice transition. Its state evolution can be compared on forward held-out data.
            evolved = [0.0]*len(ps)
            for i,p in enumerate(ps):
                evolved[i] += p*0.93
                evolved[min(i+5,len(ps)-5+i%5)] += p*0.07
            ps = evolved
    return ps, len(used)


def predict(ps, case):
    likelihoods = [response_prob(theta,case["difficulty"],case["cue"],"none") for theta in GRID]
    probability = sum(p*l for p,l in zip(ps,likelihoods))
    ig = entropy([probability,1-probability]) - sum(p*entropy([l,1-l]) for p,l in zip(ps,likelihoods))
    variance = sum(p*(l-probability)**2 for p,l in zip(ps,likelihoods))
    return probability, variance, max(0.0,ig)


def recommend(cases, history, *, as_of, strategy="information_gain", constraints=None, seed=0,
              model_weight=0.0, tracking=False, delayed=()):
    constraints = constraints or {}
    if strategy not in {"fixed","lowest_score","information_gain","learning_gain"} or not 0 <= model_weight <= 1:
        raise ValueError("Invalid curriculum policy")
    pool = [r for r in cases if r.get("approved") and
            (not constraints.get("risks") or r.get("risk") in constraints["risks"]) and
            (not constraints.get("difficulties") or r.get("difficulty") in constraints["difficulties"]) and
            (not constraints.get("contexts") or r.get("context") in constraints["contexts"]) and
            (not constraints.get("skills") or r.get("skill") in constraints["skills"]) and
            (not constraints.get("minutes") or 0 < (r.get("minutes") or math.inf) <= constraints["minutes"])]
    rows, missing = [], False
    for case in pool:
        row = dict(case)
        if not row.get("skill") or row.get("difficulty") not in BANDS or row.get("cue") not in {"implicit","explicit"}:
            missing = True
            row.update(probability=None, variance=None, information_gain=None, observations=0)
        else:
            ps,n = posterior(history,row["skill"],as_of=as_of,model_weight=model_weight,tracking=tracking)
            p,v,i = predict(ps,row)
            row.update(probability=p,variance=v,information_gain=i,observations=n)
        rows.append(row)
    used = strategy
    reason = "teacher_order" if strategy == "fixed" else strategy
    if not rows:
        return {"strategy":strategy,"used":"fixed","reason":"empty_approved_pool","candidates":[],
                "selected":None,"propensities":{}, "as_of":as_of}
    if missing and used != "fixed":
        used, reason = "fixed","missing_opportunity_or_difficulty"
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate candidate case")
    propensities = dict.fromkeys(ids,0.0)
    if used == "learning_gain":
        # Require overlap and delayed, independent outcomes on unfamiliar cases.
        outcomes = defaultdict(list)
        for row in delayed:
            if row["at"] <= as_of and row.get("unassisted") and row.get("novel") and row.get("delayed") and row.get("observed"):
                if all(row.get("propensities",{}).get(i,0)>0 for i in ids) and row["chosen"] in ids:
                    outcomes[row["chosen"]].append(row)
        if not all(outcomes[i] for i in ids):
            used, reason = "information_gain","insufficient_delayed_overlap"
        else:
            for row in rows:
                values = outcomes[row["id"]]
                # Kernel smoothing estimates gain for the current pre-decision mastery.
                # Historical records without mastery contribute only to the pooled estimate.
                weights = []
                for sample in values:
                    then = sample.get("predicted_before")
                    similarity = math.exp(-0.5*((then-row["probability"])/0.2)**2) if then is not None else 0.25
                    weights.append(similarity/sample["propensities"][row["id"]])
                row["expected_gain"] = sum(v["gain"]*w for v,w in zip(values,weights))/sum(weights)
                row["contextual_outcomes"] = sum(v.get("predicted_before") is not None for v in values)
            best = max(rows,key=lambda r:r["expected_gain"])["id"]
            propensities = {i:0.15/len(ids) + 0.85*(i==best) for i in ids}
    if used == "learning_gain":
        choice = random.Random(seed).choices(ids,weights=list(propensities.values()))[0]
    else:
        index = 0
        if used == "lowest_score":
            index = min(range(len(rows)),key=lambda i: rows[i]["probability"])
        elif used == "information_gain":
            index = max(range(len(rows)),key=lambda i: rows[i]["information_gain"])
        choice = ids[index]
        propensities[choice] = 1.0
        exploration = constraints.get("exploration", 0.0)
        if used != "fixed" and exploration:
            if not 0 <= exploration <= 1:
                raise ValueError("Exploration probability is outside [0,1]")
            propensities = {i: exploration/len(ids) + (1-exploration)*(i==choice) for i in ids}
            choice = random.Random(seed).choices(ids, weights=list(propensities.values()))[0]
    return {"strategy":strategy,"used":used,"reason":reason,"as_of":as_of,"candidates":rows,"selected":choice,
            "propensities":propensities,"seed":seed,"history_sha256":digest([r for r in history if r["at"]<=as_of])}
