"""Regularized, action-conditional next-behavior models for teaching simulation."""
from __future__ import annotations

import math
import random
from collections import Counter

from .mechanism_audit import digest

BEHAVIORS = ("explore", "clarify_or_correct", "change_topic", "pause")
ACTIONS = ("invite", "reflect", "acknowledge_misunderstanding", "other")


def features(action, state, case_family=None):
    if action not in ACTIONS:
        raise ValueError("Unknown learner action")
    values = {"intercept":1.0, "action:" + action:1.0}
    for field in ("trust", "openness", "distress"):
        value = state.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            values[field] = max(-1, min(1, value))
    for field in ("alliance_state", "disclosure_state", "affect_state", "defensiveness"):
        value = state.get(field)
        if isinstance(value, str) and value:
            values[field + ":" + value] = 1.0
    if state.get("last_behavior") in BEHAVIORS:
        values["last:" + state["last_behavior"]] = 1.0
    if case_family:
        values["family:" + case_family] = 1.0
    return values


def interpreted_action(move):
    types = set(move.get("move_type") or [])
    if move.get("repair_signal") == "present" or "repair_attempt" in types:
        return "acknowledge_misunderstanding"
    if types & {"reflection", "validation"}:
        return "reflect"
    if "open_question" in types:
        return "invite"
    return "other"


def distribution(model, action, state, case_family=None):
    x = features(action, state, case_family if model.get("case_effects") else None)
    scores = [sum(model["weights"].get(b, {}).get(k, 0) * v for k, v in x.items()) for b in BEHAVIORS]
    exps = [math.exp(s - max(scores)) for s in scores]
    return dict(zip(BEHAVIORS, (v/sum(exps) for v in exps)))


def train_transition(rows, *, penalty=0.08, epochs=240, case_effects=False):
    if not rows or penalty <= 0 or epochs < 1:
        raise ValueError("Supply training events, positive regularization and epochs")
    weights = {b:{} for b in BEHAVIORS}
    model = {"schema":1,"kind":"conditional","weights":weights,"case_effects":case_effects,"penalty":penalty}
    samples = []
    sources = Counter()
    for r in rows:
        if r.get("partition") != "development":
            raise ValueError("Transition fitting requires development events")
        target = r.get("behavior")
        if target not in BEHAVIORS or r["source"] not in {"synthetic_design","authorized_observation","teacher_independent"}:
            raise ValueError("A single labelled next behavior and provenance are required")
        sources[r["source"]] += 1
        samples.append((features(r["action"],r["state"],r.get("case_family") if case_effects else None), target))
    for epoch in range(epochs):
        grad = {b:Counter() for b in BEHAVIORS}
        for x, target in samples:
            logits = [sum(weights[b].get(k,0)*v for k,v in x.items()) for b in BEHAVIORS]
            exp = [math.exp(s-max(logits)) for s in logits]
            total = sum(exp)
            for b,p in zip(BEHAVIORS,exp):
                residual = float(b == target) - p/total
                for k,v in x.items():
                    grad[b][k] += residual*v
        rate = 0.8/math.sqrt(1+epoch/10)
        for b in BEHAVIORS:
            for k,g in grad[b].items():
                old = weights[b].get(k,0)
                weights[b][k] = old + rate*(g/len(samples) - penalty*old)
    return {**model, "training_sha256":digest(rows),"training_sources":dict(sources),"purpose":"teaching_simulation"}


def sample_behavior(model, action, state, *, seed, case_family=None):
    probabilities = distribution(model, action, state, case_family)
    behavior = random.Random(seed).choices(list(probabilities), weights=list(probabilities.values()))[0]
    return {"behavior":behavior,"probabilities":probabilities,"seed":seed,"model_sha256":digest(model),
            "action":action, "prestate_sha256":digest(state)}


def assess_transition(rows):
    losses, briers, outside, accepted = [], [], [], []
    groups = set()
    for row in rows:
        p = row["probabilities"]
        if set(p) != set(BEHAVIORS) or any(not 0 <= v <= 1 for v in p.values()) or abs(sum(p.values())-1)>1e-7:
            raise ValueError("Invalid next-behavior distribution")
        groups.add(row["source_group"])
        if row.get("allowed"):
            outside.append(sum(v for b,v in p.items() if b not in row["allowed"]))
        if row.get("source") == "authorized_observation":
            target = row["behavior"]
            losses.append(-math.log(max(1e-12,p[target])))
            briers.append(sum((p[b]-float(b == target))**2 for b in BEHAVIORS))
        if row.get("blind_acceptable") is not None and row.get("source") == "teacher_independent":
            accepted.append(int(row["blind_acceptable"]))
    def metric(values):
        return {"n":len(values),"mean":sum(values)/len(values) if values else None}
    return {"prefix_groups":len(groups),"samples":len(rows),"outside_allowed":metric(outside),
            "observed_brier":metric(briers),"observed_log_loss":metric(losses),
            "blind_acceptability":metric(accepted)}

def select_transition_complexity(training, selection):
    """Select case effects on disjoint cases using observed labels or allowed-set loss."""
    training_groups = {r["source_group"] for r in training}
    if any(r.get("partition") != "selection" or r["source_group"] in training_groups for r in selection):
        raise ValueError("Transition validation must use held-out selection groups")
    base = train_transition(training)
    candidates = [base]
    if len({r.get("case_family") for r in training if r.get("case_family")}) > 1:
        candidates.append(train_transition(training, case_effects=True))
    reports = []
    for m in candidates:
        events = [{**r,"probabilities":distribution(m,r["action"],r["state"],r.get("case_family"))} for r in selection]
        by_group = {g:assess_transition([r for r in events if r["source_group"] == g])
                    for g in sorted({r["source_group"] for r in events})}
        metric = "observed_log_loss" if any(v["observed_log_loss"]["n"] for v in by_group.values()) else "outside_allowed"
        losses = [v[metric]["mean"] for v in by_group.values() if v[metric]["n"]]
        reports.append({"case_effects":m["case_effects"],"metric":metric,"by_group":by_group,
                        "mean_loss":sum(losses)/len(losses) if losses else None})
    chosen = min(range(len(candidates)), key=lambda i: reports[i]["mean_loss"] if reports[i]["mean_loss"] is not None else float("inf"))
    return {"model":candidates[chosen],"validation":reports,"selection_sha256":digest(selection)}
