"""Cluster-aware descriptive and prospective training-study estimators."""
from __future__ import annotations

import math
import random
from collections import Counter,defaultdict


def cluster_interval(rows,group,value,seed=1208,repetitions=1000):
    clusters=defaultdict(list)
    for r in rows:
        if r.get(value) is not None:
            clusters[r[group]].append(float(r[value]))
    means=[sum(x)/len(x) for x in clusters.values()]
    if not means:
        return {"clusters":0,"observations":0,"mean":None,"interval":None}
    rng=random.Random(seed)
    draws=sorted(sum(rng.choices(means,k=len(means)))/len(means) for _ in range(repetitions))
    return {"clusters":len(means),"observations":sum(map(len,clusters.values())),"mean":sum(means)/len(means),
            "interval":[draws[int(.025*repetitions)],draws[min(repetitions-1,int(.975*repetitions))]] if len(means)>1 else None}


def rater_agreement(packets):
    pairs=[]
    for row in packets:
        labels=[v["supported"] for v in row["judgments"] if v["kind"]=="independent"]
        if len(labels)>1:
            pairs.extend((a,b) for i,a in enumerate(labels) for b in labels[i+1:])
    if not pairs:
        return {"pairs":0,"agreement":None,"kappa":None}
    p=sum(a==b for a,b in pairs)/len(pairs)
    marginal=sum(sum(pair) for pair in pairs)/(2*len(pairs))
    expected=marginal**2+(1-marginal)**2
    return {"pairs":len(pairs),"agreement":p,"kappa":(p-expected)/(1-expected) if expected<1 else None}


def stratified_allocation(participants, arms, seed):
    if len(arms)<2 or len(set(arms))!=len(arms):
        raise ValueError("At least two unique trial arms are required")
    by_stratum=defaultdict(list)
    seen=set()
    for r in participants:
        if r["learner"] in seen:
            raise ValueError("Each learner has one allocation")
        seen.add(r["learner"])
        by_stratum[r["pretest_stratum"]].append(r["learner"])
    rng=random.Random(seed)
    output={}
    for stratum,people in sorted(by_stratum.items()):
        people.sort()
        rng.shuffle(people)
        order=list(arms)
        rng.shuffle(order)
        for i,person in enumerate(people):
            output[person]={"arm":order[i%len(arms)],"stratum":stratum,"marginal_propensity":1/len(arms)}
    return output


def paired_outcomes(outcomes):
    retained=[r for r in outcomes if r.get("unassisted") and r.get("novel") and r.get("blind")
              and r.get("observed") and r.get("pretest") is not None and r.get("posttest") is not None]
    groups=defaultdict(list)
    for r in retained:
        groups[(r["assessment"],r["arm"])].append(r)
    # Common within-arm pretest slope, estimated separately at each assessment.
    result={}
    for (test,arm),rows in groups.items():
        xb=sum(r["pretest"] for r in rows)/len(rows); yb=sum(r["posttest"] for r in rows)/len(rows)
        xy,xx=0.0,0.0
        cohort=[r for r in retained if r["assessment"]==test]
        for (condition,group),others in groups.items():
            if condition!=test:continue
            gx=sum(r["pretest"] for r in others)/len(others);gy=sum(r["posttest"] for r in others)/len(others)
            xy+=sum((r["pretest"]-gx)*(r["posttest"]-gy) for r in others)
            xx+=sum((r["pretest"]-gx)**2 for r in others)
        beta=xy/xx if xx else 0.0
        grand=sum(r["pretest"] for r in cohort)/len(cohort)
        values=[{**r,"adjusted":r["posttest"]-beta*(r["pretest"]-grand)} for r in rows]
        result.setdefault(test,{})[arm]=cluster_interval(values,"learner","adjusted")
    return {"assigned_records":len(outcomes),"eligible":len(retained),"adjusted_by_assessment":result}
