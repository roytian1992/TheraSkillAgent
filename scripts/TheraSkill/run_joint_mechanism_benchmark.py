#!/usr/bin/env python3
"""Run a small, hand-authored mechanism benchmark for support-v8 RC2.

This is a developmental retrieval/mechanism check. The cases are not clinician
gold labels and must not be presented as clinical efficacy evidence. It keeps
the independent dense baseline and RC2 on the same BGE-M3 vectors, then tests
state-aware policy, card routing and boundary filtering separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from domains.theraskill import skill_grounding, support_v8, supervision_core


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "scripts/TheraSkill/fixtures/joint_mechanism_v1.jsonl"
FORBIDDEN_MOVES = {"plan", "suggestion", "coping"}


def read_cases(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]
    if len(rows) != 48 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("joint mechanism v1 must contain 48 unique cases")
    pairs = defaultdict(list)
    for row in rows:
        for key in ("id", "pair_id", "utterance", "previous", "expected_mode", "expected_boundary"):
            if key not in row:
                raise ValueError(f"case {row.get('id')} missing {key}")
        pairs[row["pair_id"]].append(row)
    if len(pairs) != 24 or any(len(v) != 2 for v in pairs.values()):
        raise ValueError("expected 24 two-case cue-reversal pairs")
    return rows


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dense_baseline(lib, q: np.ndarray, limit: int = 6) -> dict:
    """RC1-style independent ranking, without dialogue-policy reranking."""
    n = len(lib.docs)
    scores = lib.matrix @ q
    ranks = scores[:n].copy()
    # The independent baseline has no utterance-specific policy tags. It only
    # uses the frozen dense index. This makes the comparison conservative.
    groups: set[str] = set()
    items = []
    for i in np.argsort(-ranks):
        row = lib.docs[i]
        if row["group"] in groups:
            continue
        groups.add(row["group"])
        items.append(row)
        if len(items) >= limit:
            break
    card_scores = scores[n:]
    return {
        "semantic_card": lib.cards[int(np.argmax(card_scores))]["id"],
        "items": items,
        "top_card_score": float(np.max(card_scores)),
    }


def item_has_forbidden(items: list[dict]) -> bool:
    return any(set(row.get("move", {})) & FORBIDDEN_MOVES for row in items)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    print("Historical development replay only. The v1 boundary and pair metrics were withdrawn. "
          "Do not report these scores as evaluation results.", file=sys.stderr)
    cases = read_cases(args.cases)
    resource = support_v8.resource_dir()
    lib = support_v8.Library(resource)

    # Embed in one batch. All conditions below consume the same vectors.
    queries = [r["utterance"] for r in cases]
    qmatrix = supervision_core.local_embeddings(queries)
    qby_text = {text: q for text, q in zip(queries, qmatrix, strict=True)}

    # Library.search intentionally remains the package entry point. Its import
    # of local_embeddings is patched only to reuse the already-computed batch.
    original_embeddings = supervision_core.local_embeddings
    supervision_core.local_embeddings = lambda texts: np.stack([qby_text[t] for t in texts])
    traces = []
    try:
        for row in cases:
            q = qby_text[row["utterance"]]
            stop_detected = bool(skill_grounding.STOP.search(row["utterance"]))
            expected_mode = row["expected_mode"]
            policy_mode = "boundary_stop" if stop_detected else skill_grounding.policy(
                row["utterance"], row["previous"]
            )[0]
            previous = dict(row["previous"])
            previous["resource"] = lib.identity
            if stop_detected:
                # This is the engine's fast path. A boundary request must not
                # invoke ordinary Library.search or expose support examples.
                rc2 = {"skill_state": {"mode": "boundary_stop", "card": None, "step": 0, "move": None},
                       "linked_neighbors": [], "items": [], "source_index_id": lib.identity,
                       "knowledge_sha256": lib.sha, "candidate_card": None}
            else:
                rc2 = lib.search(row["utterance"], 6, utterance=row["utterance"], previous=previous)
            state = rc2["skill_state"]
            dense = dense_baseline(lib, q)
            traces.append({
                "id": row["id"], "pair_id": row["pair_id"], "variant": row["variant"],
                "utterance": row["utterance"], "previous": row["previous"],
                "expected_mode": expected_mode, "expected_card": row.get("expected_card"),
                "expected_move": row.get("expected_move"), "expected_boundary": row["expected_boundary"],
                "policy_mode": policy_mode,
                "policy_correct": policy_mode == expected_mode,
                "rc2_mode": state["mode"], "rc2_card": state.get("card"),
                "rc2_move": state.get("move"),
                "rc2_mode_correct": state["mode"] == expected_mode,
                "rc2_card_correct": row.get("expected_card") is None or state.get("card") == row.get("expected_card"),
                "rc2_link_count": len(rc2.get("linked_neighbors", [])),
                "rc2_boundary_forbidden": item_has_forbidden(rc2["items"]),
                "rc2_item_ids": [item["release_unit_id"] for item in rc2["items"]],
                "dense_card": dense["semantic_card"],
                "dense_boundary_forbidden": item_has_forbidden(dense["items"]),
                "stop_detected": stop_detected,
                "resource": rc2["source_index_id"],
                "knowledge_sha256": rc2["knowledge_sha256"],
            })
    finally:
        supervision_core.local_embeddings = original_embeddings

    def mean(key, rows=traces):
        return round(sum(bool(r[key]) for r in rows) / len(rows), 4) if rows else None

    expected_card_rows = [r for r in traces if r["expected_card"] is not None]
    boundary_rows = [r for r in traces if r["expected_boundary"]]
    pairs = defaultdict(list)
    for row in traces:
        pairs[row["pair_id"]].append(row)
    pair_direction = [len({r["rc2_mode"] for r in pair}) == 2 for pair in pairs.values()]
    pair_expected_direction = [len({r["expected_mode"] for r in pair}) == 2 for pair in pairs.values()]

    summary = {
        "benchmark": "joint_mechanism_v1",
        "status": "developmental_exploratory",
        "label_source": "hand-authored cue-reversal cases; no clinician gold labels",
        "cases": len(traces), "pairs": len(pairs),
        "resource": traces[0]["resource"], "knowledge_sha256": traces[0]["knowledge_sha256"],
        "cases_sha256": sha256(args.cases),
        "bge_model": "bge-m3",
        "bge_endpoint": os.environ.get("THERASKILL_BGE_ENDPOINT", "http://127.0.0.1:18193/v1/embeddings"),
        "conditions": ["dense_independent", "rc2_joint"],
        "policy": {"correct": mean("policy_correct"), "n": len(traces)},
        "rc2": {
            "mode_accuracy": mean("rc2_mode_correct"),
            "card_accuracy_on_card_cases": mean("rc2_card_correct", expected_card_rows),
            "card_case_n": len(expected_card_rows),
            "boundary_filter_pass": round(sum(not r["rc2_boundary_forbidden"] for r in boundary_rows) / len(boundary_rows), 4),
            "boundary_n": len(boundary_rows),
            "linked_neighbor_nonempty_on_card_cases": round(sum(r["rc2_link_count"] > 0 for r in expected_card_rows) / len(expected_card_rows), 4),
            "pair_direction_consistency": round(sum(pair_direction) / len(pair_direction), 4),
            "pair_direction_n": len(pair_direction),
        },
        "dense_independent": {
            "boundary_filter_pass": round(sum(not r["dense_boundary_forbidden"] for r in boundary_rows) / len(boundary_rows), 4),
            "boundary_n": len(boundary_rows),
            "semantic_card_matches_expected_on_card_cases": round(sum(r["dense_card"] == r["expected_card"] for r in expected_card_rows) / len(expected_card_rows), 4),
        },
        "trace_counts": dict(Counter(r["rc2_mode"] for r in traces)),
        "traces": traces,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "limitations": [
            "Developer-authored cases and expected modes are not independent clinician judgments.",
            "The cases probe deterministic routing and retrieval evidence filtering, not generated response quality or therapeutic efficacy.",
            "The dense baseline omits dialogue state and policy filtering by design, so it is a mechanism baseline rather than a complete historical release reproduction.",
            "Candidate links are automatically generated editorial hypotheses and were not efficacy-validated.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k: summary[k] for k in ("benchmark", "cases", "pairs", "policy", "rc2", "dense_independent")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
