"""Assemble authorized correction and ordinary-success examples from saved learning jobs."""
from __future__ import annotations

import json
from collections import defaultdict

from .mechanism_dataset import pseudonym,redact_excerpt


def export_corrections(jobs, actions, permissions, secret,*, identities=()):
    """Permissions bind source_id to its original (pre-translation/branch) case family."""
    by_job=defaultdict(list)
    for row in actions:
        if row["kind"]=="correction":
            by_job[row["job_id"]].append(row)
    result=[]
    for job in jobs:
        req=job.get("request") or {}
        permit=permissions.get(req.get("source_id"))
        if job.get("status")!="completed" or not permit or not permit.get("export_authorized"):
            continue
        if not permit.get("source_group") or permit.get("source") not in {"synthetic_design","authorized_teaching"}:
            raise ValueError("Export requires a known original group and source")
        transcript=req["snapshot"]["transcript"]
        for goal in job["result"]["objectives"]:
            for finding in [goal,*goal.get("behaviors",[])]:
                evidence=finding.get("transcript_evidence",[])
                turn_ids={c["turn_id"] for c in evidence}
                positions={j for i,r in enumerate(transcript) if r["turn_id"] in turn_ids for j in (max(0,i-1),i)}
                excerpt=[{"role":transcript[i]["role"],"text":redact_excerpt(transcript[i]["text"],identities)} for i in sorted(positions)]
                target=(goal["objective_id"],finding.get("behavior_id"))
                votes=[v for v in by_job[job["job_id"]] if (v["objective_id"],v.get("behavior_id"))==target]
                if not evidence and not votes:
                    continue
                disagreement=len({v["decision"] for v in votes})>1
                for review in votes or [None]:
                    raw_id="/".join([job["job_id"],target[0],target[1] or "overall",review["request_id"] if review else "ordinary"])
                    rec={"id":pseudonym(secret,raw_id),"source_group":permit["source_group"],
                         "source":("synthetic_design" if permit["source"]=="synthetic_design" else "teacher_revision") if review else "model",
                         "objective_id":target[0],"behavior_id":target[1],"excerpt":excerpt,
                         "original_judgment":redact_excerpt(finding["rationale"],identities),
                         "guidance_version":(req.get("guidance") or {}).get("sha256"),"disagreement":disagreement,
                         "error_type":review.get("error_type") if review else None,
                         "reviewer":pseudonym(secret,review["reviewer"]) if review else None,
                         "reason":redact_excerpt(review["reason"],identities) if review else None,
                         "near_neighbour":redact_excerpt(review.get("near_neighbour") or "",identities) if review else None,
                         "decision":review["decision"] if review else None,
                         "citations":[{"turn_id":e["turn_id"],"quote":redact_excerpt(e["quote"],identities)} for e in evidence],
                         "rubric_sha256":review.get("rubric_sha256") if review else (job["result"].get("provenance") or {}).get("rubric_sha256"),
                         "knowledge_version":job["result"].get("retrieval",{}).get("knowledge_sha256"),
                         "ordinary_sample":review is None or review["decision"]=="agree"}
                    if review:
                        rec["ai_visibility"] = review.get("ai_visibility", "unknown")
                        if review.get("independent_judgment"):
                            rec["independent_judgment"] = redact_excerpt(review["independent_judgment"], identities)
                    result.append((rec,{"job_id":job["job_id"],"source_id":req["source_id"],"turn_ids":sorted(turn_ids),
                                       "objective_id":target[0],"behavior_id":target[1]}))
    return result
