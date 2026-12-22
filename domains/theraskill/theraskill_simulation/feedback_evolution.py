"""Develop bounded scoring-skill edits and compare versions on held-out source groups."""
from __future__ import annotations

import copy
import hashlib
import json
import math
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
        item = {k:row.get(k) for k in ("objective_id","original_judgment","excerpt","error_type")}
        adjudication = row.get("adjudication")
        if include_reasons and adjudication is not None:
            item["adjudication"] = adjudication
        elif isinstance(adjudication, dict):
            decision = {k:v for k,v in adjudication.items()
                        if str(k).casefold() in {"decision", "label", "outcome", "status"}}
            if decision:
                item["adjudication"] = decision
        for field in ("decision", "behavior_id", "ai_visibility"):
            if row.get(field) is not None:
                item[field] = row[field]
        if include_reasons and row.get("independent_judgment"):
            item["independent_judgment"] = row["independent_judgment"]
        if include_reasons:
            item["reason"] = row.get("reason")
        if include_neighbours:
            neighbour = row.get("near_neighbour")
            item["near_neighbour"] = neighbour if include_reasons else _without_reason_fields(neighbour)
        evidence.append({"id":row["id"],"source_group":row["source_group"],"value":item})
    if not evidence:
        raise ValueError("No eligible development corrections")
    return evidence


class BGECorrectionMemory:
    """Read-only correction retrieval over the frozen development partition."""

    def __init__(self, evidence, manifest, *, embedding_fn=None):
        from domains.theraskill.supervision_core import normalized

        groups = manifest.get("source_groups") if isinstance(manifest, dict) else None
        if not isinstance(groups, dict) or not groups:
            raise ValueError("BGE correction retrieval requires a frozen source-group manifest")
        if not evidence or any(not isinstance(row, dict) or not row.get("id")
                               or groups.get(row.get("source_group")) != "development"
                               for row in evidence):
            raise ValueError("BGE correction memory accepts only registered development corrections")
        if len({row["id"] for row in evidence}) != len(evidence):
            raise ValueError("Duplicate development correction ID")
        if embedding_fn is None:
            from domains.theraskill.supervision_core import local_embeddings
            embedding_fn = local_embeddings
        if not callable(embedding_fn):
            raise ValueError("A BGE-M3 embedding function is required")
        self.rows = tuple(copy.deepcopy(evidence))
        self.documents = tuple(_correction_text(row["value"]) for row in self.rows)
        self.embedding_fn = embedding_fn
        self.vectors = normalized(embedding_fn(list(self.documents)))
        if len(self.vectors) != len(self.rows):
            raise ValueError("BGE-M3 returned the wrong number of correction embeddings")
        self.model = "bge-m3"
        self.source_groups_sha256 = digest(sorted((row["id"], row["source_group"]) for row in self.rows))
        self.index_sha256 = digest({"model": self.model, "source_groups_sha256": self.source_groups_sha256,
                                    "documents": list(self.documents),
                                    "vectors_sha256": hashlib.sha256(self.vectors.astype("<f4", copy=False).tobytes()).hexdigest()})

    def retrieve(self, transcript, objective_ids, limit=2):
        from domains.theraskill.supervision_core import normalized

        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 8:
            raise ValueError("Correction memory limit must be between one and eight")
        objectives = set(objective_ids)
        if not objectives:
            raise ValueError("Correction memory retrieval requires objective IDs")
        query_text = "\n".join(str(row.get("text", "")) for row in transcript if isinstance(row, dict)).strip()
        if not query_text:
            raise ValueError("Correction memory query must contain transcript text")
        query = normalized(self.embedding_fn([query_text]))
        if len(query) != 1:
            raise ValueError("BGE-M3 returned the wrong number of query embeddings")
        scores = self.vectors @ query[0]
        eligible = [(float(scores[i]), row) for i, row in enumerate(self.rows)
                    if row["value"].get("objective_id") in objectives]
        return [{"id": row["id"], "source_group": row["source_group"],
                 "score": round(score, 8), "value": copy.deepcopy(row["value"])}
                for score, row in sorted(eligible, key=lambda item: (-item[0], item[1]["id"]))[:limit]]


def _correction_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _without_reason_fields(value):
    hidden = {"reason", "rationale", "justification", "explanation", "reviewer_note", "notes", "why"}
    if isinstance(value, dict):
        return {key: _without_reason_fields(item) for key, item in value.items()
                if str(key).casefold() not in hidden}
    if isinstance(value, list):
        return [_without_reason_fields(item) for item in value]
    return value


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


def few_shot(memory, transcript, objective_ids, limit=2):
    if not isinstance(memory, BGECorrectionMemory):
        raise ValueError("few_shot requires a frozen BGE-M3 correction memory")
    return [row["value"] for row in memory.retrieve(transcript, objective_ids, limit)]


def few_shot_for_judge(memory, transcript, objective_ids, manifest, limit=2):
    """Return provenance-wrapped development examples for LearningJudge.

    Source identifiers stay in the runner manifest and are stripped before the
    judge call. This interface prevents selection or test partitions entering
    the BGE-mediated example condition.
    """
    if not isinstance(memory, BGECorrectionMemory):
        raise ValueError("Few-shot supervision requires the frozen BGE-M3 correction memory")
    groups = manifest.get("source_groups") if isinstance(manifest, dict) else None
    if not isinstance(groups, dict):
        raise ValueError("Few-shot supervision needs the frozen source partition")
    rows = memory.retrieve(transcript, objective_ids, limit)
    result = []
    for row in rows:
        source_group = row.get("source_group")
        if groups.get(source_group) != "development":
            raise ValueError("Few-shot selection crossed the frozen development partition")
        result.append({"id": row["id"], "source_group": source_group,
                       "split": "development", "value": row["value"]})
    return result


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


def _selection_key(row):
    return row["source_group"], row["id"]


def select_candidate(results, baseline, limits):
    # One aligned vote per assignment. An extra successful retry must never
    # outweigh the parent, nor may zip() hide an unmatched vector suffix.
    expected = {_selection_key(row) for row in results[baseline]}
    if len(expected) != len(results[baseline]):
        raise ValueError("Duplicate baseline selection assignment")
    base = aggregate(results[baseline])
    required = ("coverage", "neighbour_accuracy", "feedback_with_unsupported")
    if (base["failed"] or base["source_groups"] < limits["minimum_labelled_groups"]
            or any(base[name] is None for name in required)):
        raise ValueError("Baseline selection evidence is incomplete")
    vectors = {}
    for k,items in results.items():
        m = aggregate(items)
        if (m["failed"] or len(items) != len(expected)
                or {_selection_key(row) for row in items} != expected
                or any(m[name] is None for name in required)):
            continue
        if (m["coverage"] < base["coverage"]-limits["max_coverage_loss"] or
            m["neighbour_accuracy"] < base["neighbour_accuracy"]-limits["max_neighbour_loss"] or
            m["feedback_with_unsupported"] > base["feedback_with_unsupported"]+limits["max_unfounded_increase"]):
            continue
        vectors[k] = [int(not x["checks"]["errors"]) for x in sorted(items, key=_selection_key)]
    frontier = pareto_frontier(vectors)
    return {"selected":max(frontier,key=lambda k:(sum(vectors[k]),k==baseline,k)),
            "frontier":frontier,"feasible":list(vectors),"rejected":[k for k in results if k not in vectors],
            "metrics":{k:aggregate(v) for k,v in results.items()}}
