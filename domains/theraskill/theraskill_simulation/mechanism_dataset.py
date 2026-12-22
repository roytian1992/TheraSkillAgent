"""Source-grouped research data and blind packets for the learning mechanisms."""
from __future__ import annotations

import hashlib
import hmac
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from .mechanism_audit import digest


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def freeze_groups(records, protocol, rubric):
    lineage = {r.get("id", r["source_group"]): r["source_group"] for r in records}
    for r in records:
        parent = r.get("parent_id") or r.get("parent_scenario_id")
        if parent and lineage.get(parent) != r["source_group"]:
            raise ValueError("Derived examples must keep the original group of their parent")
    groups = sorted({r["source_group"] for r in records})
    if any(not isinstance(g, str) or not g.strip() for g in groups):
        raise ValueError("Every example requires its original source group")
    ndev, nval, ntest = (protocol[k + "_groups"] for k in ("development", "selection", "test"))
    if min(ndev, nval, ntest) < 1 or ndev + nval + ntest != len(groups):
        raise ValueError("The split must cover every source group exactly once")
    random.Random(protocol["seed"]).shuffle(groups)
    members = {g: "development" if i < ndev else "selection" if i < ndev+nval else "test"
               for i, g in enumerate(groups)}
    return {"source_groups": members, "source_sha256": digest(records), "protocol_sha256": digest(protocol),
            "rubric_sha256": digest(rubric), "split_sha256": digest(members)}


def check_partitions(manifest, records, retrieval_documents=(), few_shot=()):
    if digest(records) != manifest["source_sha256"]:
        raise ValueError("Corpus changed since the split was frozen")
    groups = manifest["source_groups"]
    if (digest(groups) != manifest["split_sha256"]
            or set(groups) != {row["source_group"] for row in records}):
        raise ValueError("Source split changed since it was frozen")
    few_shot = list(few_shot)
    locked = {r["source_group"] for r in records if groups[r["source_group"]] != "development"}
    for example in few_shot:
        if groups.get(example.get("source_group")) != "development":
            raise ValueError("Correction memory must contain development groups only")
    held_out = [r for r in records if r["source_group"] in locked]
    for item in [*retrieval_documents, *({"source_group":e["source_group"], "text":json.dumps(e, ensure_ascii=False)} for e in few_shot)]:
        group = item.get("source_group")
        if not isinstance(group, str) or not group.strip():
            raise ValueError("Research retrieval entries need an audited source group")
        if group in locked:
            raise ValueError("Held-out family in the retrieval index")
        if not isinstance(item.get("text"), str) or not item["text"].strip():
            raise ValueError("Research retrieval entries need audited text")
        passage = "".join(item["text"].split()).casefold()
        for case in held_out:
            texts = [case["cue"], *case["actions"].values(), *case.get("answer_keys", [])]
            if any("".join(t.split()).casefold() in passage for t in texts if t.strip()):
                raise ValueError("Held-out text or answer in the retrieval index")
        if groups.get(group) != "development":
            raise ValueError("Unregistered retrieval source group")


def pseudonym(key: bytes, value: str):
    if not key:
        raise ValueError("A private packet key is required")
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()[:24]


def export_blind(rows, key, *, seed, redact):
    """The caller supplies authorized, de-identified excerpts or a redactor.

    Keep the private lookup separate from the file shown to reviewers.
    """
    packets, lookup = [], {}
    for row in rows:
        if not row.get("export_authorized"):
            raise ValueError("An export row has no permission for research use")
        item_id = pseudonym(key, row["id"])
        if item_id in lookup:
            raise ValueError("Duplicate blind item")
        excerpt = [{k: redact(t[k]) if k == "text" else t[k] for k in ("role", "text")} for t in row["excerpt"]]
        packets.append({"item": item_id, "objective": redact(row["objective"]),
                        "excerpt": excerpt, "judgment": redact(row.get("judgment", ""))})
        lookup[item_id] = {k:row[k] for k in ("id", "source_group", "condition", "turn_id", "source")}
    random.Random(seed).shuffle(packets)
    return packets, lookup


def import_blind(rows, lookup):
    judgments = defaultdict(list)
    seen = set()
    for row in rows:
        k = (row["item"], row["reviewer"], row["kind"])
        if k in seen or row["item"] not in lookup or not row["reviewer"].strip():
            raise ValueError("Unknown item, reviewer, or duplicate judgment")
        if row["kind"] not in {"independent", "adjudication"} or not isinstance(row.get("supported"), bool):
            raise ValueError("Invalid blind judgment")
        seen.add(k)
        judgments[row["item"]].append(dict(row))
    return [{"item": k, **lookup[k], "judgments": votes,
             "disagreement": len({v["supported"] for v in votes if v["kind"] == "independent"}) > 1}
            for k, votes in judgments.items()]


def redact_excerpt(text, identities=()):
    for name in sorted(identities, key=len, reverse=True):
        if name:
            text = text.replace(name, "[redacted]")
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", text)
    return re.sub(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)", "[phone]", text)
