"""Develop bounded scoring-skill edits and compare versions on held-out source groups."""
from __future__ import annotations

import copy
import json
import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from theraskill_agent.skill_evolution import _apply_edits, _diagnosis
from .learning_judge import load_guidance
from .mechanism_audit import digest


def examples_from_corrections(actions, manifest, *, include_reasons=True, include_neighbours=True):
    evidence = []
    for row in actions:
        if manifest["source_groups"].get(row["source_group"]) != "development":
            continue
        if row.get("source") not in {"teacher_revision","synthetic_design"} or row.get("disagreement") and not row.get("adjudication"):
            continue
        item = {k:row.get(k) for k in ("objective_id","original_judgment","excerpt","error_type","adjudication")}
        for field in ("decision", "behavior_id", "ai_visibility"):
            if row.get(field) is not None:
                item[field] = row[field]
        if include_reasons and row.get("independent_judgment"):
            item["independent_judgment"] = row["independent_judgment"]
        if include_reasons:
            item["reason"] = row.get("reason")
        if include_neighbours:
            item["near_neighbour"] = row.get("near_neighbour")
        evidence.append({"id":row["id"],"source_group":row["source_group"],"value":item})
    if not evidence:
        raise ValueError("No eligible development corrections")
    return evidence


def propose(document, evidence, call_model, *, parent, variant, rejected=()):
    context = {"original_skill":document,"original":{"name":"course-feedback-guidance"},"evidence":evidence}
    diagnostic = call_model("Diagnose errors in the course scoring guidance using only these development examples. "
        'Return {"issues":[{"id":"i1","problem":"...","evidence_ids":["..."],"proposed_change":"..."}]}.', context)
    diagnosis = _diagnosis(diagnostic,context)
    payload = {**context, "diagnosis":diagnosis,"independent_variant":variant,"prior_rejected_edits":list(rejected)}
    proposal = call_model("Propose one or two tightly bounded edits to scoring guidance in SKILL.md. "
        "Edit only body text. Every edit must match a unique verbatim proper substring of the body. "
        "Leave the headings and YAML unchanged. Preserve correct neighbouring cases. "
        'Return {"edits":[{"issue_id":"i1","old":"...","new":"..."}]}.',payload)
    edits = proposal.get("edits") or []
    body = load_guidance(document)["text"]
    if len(edits) > 3 or any(e.get("old","") not in body or len(e.get("new",""))>2000 for e in edits):
        raise ValueError("Candidate exceeds the bounded edit contract")
    new_doc = _apply_edits(proposal,context,diagnosis)
    guide = load_guidance(new_doc)
    return {"document":new_doc,"id":guide["sha256"],"parent":parent,"diagnosis":diagnosis,"edits":edits,
            "evidence_ids":[e["id"] for e in evidence],"variant":variant}


def few_shot(evidence, transcript, objective_ids, limit=2):
    def terms(text):
        clean = "".join(text.lower().split())
        return set(re.findall(r"[a-z]{2,}",clean)) | {clean[i:i+2] for i in range(len(clean)-1)}
    query = terms(" ".join(r["text"] for r in transcript))
    def similarity(e):
        doc = terms(json.dumps(e["value"].get("excerpt"),ensure_ascii=False))
        return (e["value"]["objective_id"] in objective_ids,len(query & doc)/max(1,len(query | doc)),e["id"])
    return [e["value"] for e in sorted(evidence,key=similarity,reverse=True)[:limit]]


def assess_feedback(result, targets):
    """Fixture checks are defined on high-scored behaviours, separately from expert ratings."""
    observed = {}
    for goal in result["objectives"]:
        for finding in goal["behaviors"]:
            observed[finding["behavior_id"]] = finding
    out = {"judgments":len(observed),"opportunities":len(targets),"covered":0,"unsupported":0,
           "neighbours":0,"preserved":0,"abstained":0,"errors":[]}
    for key, expected in targets.items():
        r = observed.get(key, {})
        supported = r.get("observation") == "observed" and (r.get("rating") or 0)>=4
        if expected:
            out["neighbours"] += 1
            out["preserved"] += int(supported)
        out["covered"] += int(r.get("observation") == "observed")
        out["abstained"] += int(r.get("observation") != "observed")
        if supported and not expected:
            out["unsupported"] += 1
        if supported != expected:
            out["errors"].append(key)
    return out


def aggregate(items):
    complete = [x for x in items if x.get("status") == "complete"]
    metrics = Counter()
    for r in complete:
        metrics.update({k:v for k,v in r["checks"].items() if isinstance(v,int)})
    n = len(complete)
    return {"assigned":len(items),"completed":n,"failed":len(items)-n,"source_groups":len({x["source_group"] for x in items}),
            "feedback_with_unsupported":sum(bool(x["checks"]["unsupported"]) for x in complete)/n if n else None,
            "coverage":metrics["covered"]/metrics["opportunities"] if metrics["opportunities"] else None,
            "neighbour_accuracy":metrics["preserved"]/metrics["neighbours"] if metrics["neighbours"] else None,
            "judgments_per_feedback":metrics["judgments"]/n if n else None,
            "abstention_rate":metrics["abstained"]/metrics["opportunities"] if metrics["opportunities"] else None}


def pareto_frontier(vectors):
    return [k for k,v in vectors.items() if not any(
        other != k and all(a >= b for a,b in zip(w,v)) and any(a>b for a,b in zip(w,v))
        for other,w in vectors.items())]


def select_candidate(results, baseline, limits):
    base = aggregate(results[baseline])
    if base["failed"] or base["source_groups"] < limits["minimum_labelled_groups"]:
        raise ValueError("Baseline selection evidence is incomplete")
    vectors = {}
    for k,items in results.items():
        m = aggregate(items)
        if m["failed"] or {(r["source_group"],r["id"]) for r in items} != {(r["source_group"],r["id"]) for r in results[baseline]}:
            continue
        if (m["coverage"] < base["coverage"]-limits["max_coverage_loss"] or
            m["neighbour_accuracy"] < base["neighbour_accuracy"]-limits["max_neighbour_loss"] or
            m["feedback_with_unsupported"] > base["feedback_with_unsupported"]+limits["max_unfounded_increase"]):
            continue
        vectors[k] = [int(not x["checks"]["errors"]) for x in sorted(items,key=lambda r:r["id"])]
    frontier = pareto_frontier(vectors)
    return {"selected":max(frontier,key=lambda k:(sum(vectors[k]),k==baseline,k)),
            "frontier":frontier,"feasible":list(vectors),"rejected":[k for k in results if k not in vectors],
            "metrics":{k:aggregate(v) for k,v in results.items()}}
