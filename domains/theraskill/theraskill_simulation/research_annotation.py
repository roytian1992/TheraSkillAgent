"""Validate independent supervision labels and blinded agent-output ratings."""
from __future__ import annotations

import hashlib
import json
import math
import platform
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


GOLD_LABELS = {"feedback_needed", "no_feedback_needed", "unscorable"}
RATING_DIMENSIONS = (
    "diagnosis_correct",
    "citation_supported",
    "next_step_actionable",
    "contradiction_free",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _nonempty(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value.strip()


def _check_evidence(evidence: Any, transcript: dict[str, dict[str, Any]], label: str) -> None:
    if not isinstance(evidence, list) or not evidence:
        raise ValueError(f"{label} needs at least one transcript evidence span")
    for span in evidence:
        if not isinstance(span, dict):
            raise ValueError(f"{label} evidence spans must be objects")
        turn_id = _nonempty(span.get("turn_id"), f"{label}.turn_id")
        quote = _nonempty(span.get("quote"), f"{label}.quote")
        turn = transcript.get(turn_id)
        if not turn or turn["text"].count(quote) != 1:
            raise ValueError(f"{label} evidence must identify one exact quote in its source turn")


def validate_gold_opportunities(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Check supervisor labels independently of any agent output.

    Each target records whether feedback is warranted, the evidence that supports
    that decision, and the acceptable teaching response when correction is needed.
    """
    if not records:
        raise ValueError("Gold corpus is empty")
    seen_records: set[str] = set()
    groups: set[str] = set()
    labels: Counter[str] = Counter()
    target_count = 0
    near_neighbour_count = 0

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each gold case must be an object")
        record_id = _nonempty(record.get("id"), "id")
        source_group = _nonempty(record.get("source_group"), "source_group")
        source = _nonempty(record.get("source"), "source")
        if record_id in seen_records:
            raise ValueError(f"Duplicate gold case ID: {record_id}")
        seen_records.add(record_id)
        groups.add(source_group)
        if source not in {"synthetic_design", "authorized_teaching", "actor_roleplay"}:
            raise ValueError(f"Unsupported research source: {source}")
        if source != "synthetic_design":
            if record.get("research_authorized") is not True:
                raise ValueError(f"Case {record_id} lacks research-use authorization")
            _nonempty(record.get("authorization_ref"), f"{record_id}.authorization_ref")

        transcript_rows = record.get("transcript")
        if not isinstance(transcript_rows, list) or not transcript_rows:
            raise ValueError(f"Case {record_id} needs a transcript")
        transcript: dict[str, dict[str, Any]] = {}
        for turn in transcript_rows:
            turn_id = _nonempty(turn.get("turn_id"), f"{record_id}.turn_id")
            role = _nonempty(turn.get("role"), f"{record_id}.role")
            text = _nonempty(turn.get("text"), f"{record_id}.text")
            if turn_id in transcript:
                raise ValueError(f"Case {record_id} has duplicate turn ID {turn_id}")
            transcript[turn_id] = {"role": role, "text": text}

        targets = record.get("targets")
        if not isinstance(targets, list) or not targets:
            raise ValueError(f"Case {record_id} needs at least one scored target")
        target_ids: set[str] = set()
        for target in targets:
            if not isinstance(target, dict):
                raise ValueError(f"Case {record_id} targets must be objects")
            if "arm_outputs" in target:
                raise ValueError(f"Case {record_id} gold labels must not contain model outputs")
            target_id = _nonempty(target.get("target_id"), f"{record_id}.target_id")
            if target_id in target_ids:
                raise ValueError(f"Case {record_id} repeats target {target_id}")
            target_ids.add(target_id)
            label = target.get("gold_label")
            if label not in GOLD_LABELS:
                raise ValueError(f"Target {target_id} has an invalid gold_label")
            _nonempty(target.get("rationale"), f"{target_id}.rationale")
            _check_evidence(target.get("evidence"), transcript, target_id)
            if label == "feedback_needed":
                _nonempty(target.get("error_type"), f"{target_id}.error_type")
                acceptable = target.get("acceptable_feedback")
                if not isinstance(acceptable, list) or not acceptable or any(not isinstance(v, str) or not v.strip() for v in acceptable):
                    raise ValueError(f"Target {target_id} needs acceptable_feedback examples")
                criteria = target.get("next_step_criteria")
                if not isinstance(criteria, list) or not criteria or any(not isinstance(v, str) or not v.strip() for v in criteria):
                    raise ValueError(f"Target {target_id} needs next_step_criteria")
            labels[label] += 1
            target_count += 1

        neighbours = record.get("near_neighbours", [])
        if not isinstance(neighbours, list):
            raise ValueError(f"Case {record_id}.near_neighbours must be an array")
        neighbours = list(neighbours)
        for target in targets:
            target_neighbours = target.get("near_neighbours", [])
            if not isinstance(target_neighbours, list):
                raise ValueError(f"Target {target['target_id']}.near_neighbours must be an array")
            neighbours.extend(target_neighbours)
        neighbour_ids: set[str] = set()
        for neighbour in neighbours:
            if not isinstance(neighbour, dict):
                raise ValueError(f"Case {record_id} near neighbours must be objects")
            neighbour_id = _nonempty(neighbour.get("id"), f"{record_id}.near_neighbour.id")
            if neighbour_id in neighbour_ids:
                raise ValueError(f"Case {record_id} repeats near neighbour {neighbour_id}")
            neighbour_ids.add(neighbour_id)
            _nonempty(neighbour.get("rationale"), f"{neighbour_id}.rationale")
            _check_evidence(neighbour.get("evidence"), transcript, neighbour_id)
            near_neighbour_count += 1

    return {
        "records": len(records),
        "source_groups": len(groups),
        "targets": target_count,
        "gold_labels": dict(sorted(labels.items())),
        "near_neighbours": near_neighbour_count,
    }


def freeze_run_manifest(config: dict[str, Any], artifacts: list[Path], *, bindings: dict[str, Path]) -> dict[str, Any]:
    """Bind an experimental comparison to model, arms, data, rubric and code."""
    if not isinstance(config, dict) or config.get("schema_version") != "theraskill_study_run_config_v1":
        raise ValueError("Unsupported study run config schema")
    for field in ("study_id", "protocol_sha256", "source_release_sha256", "partition_sha256", "rubric_sha256"):
        value = _nonempty(config.get(field), field)
        if field.endswith("_sha256") and (len(value) != 64 or any(char not in "0123456789abcdef" for char in value)):
            raise ValueError(f"{field} must be a lowercase SHA-256 fingerprint")
    if isinstance(config.get("seed"), bool) or not isinstance(config.get("seed"), (int, str)):
        raise ValueError("seed must be a fixed integer or string")
    model = config.get("model")
    if not isinstance(model, dict) or not model.get("id") or not model.get("config_sha256"):
        raise ValueError("Run config needs a pinned model ID and config hash")
    model_hash = model["config_sha256"]
    if not isinstance(model_hash, str) or len(model_hash) != 64 or any(char not in "0123456789abcdef" for char in model_hash):
        raise ValueError("model.config_sha256 must be a lowercase SHA-256 fingerprint")
    for field in ("prompt_sha256", "judge_sha256", "runtime_sha256"):
        value = _nonempty(config.get(field), field)
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError(f"{field} must be a lowercase SHA-256 fingerprint")
    controls = config.get("generation")
    if not isinstance(controls, dict) or not {"temperature", "top_p", "max_tokens"}.issubset(controls):
        raise ValueError("Run config needs temperature, top_p and max_tokens")
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
           for value in controls.values()):
        raise ValueError("Generation parameters must be finite numeric values")
    if type(controls["max_tokens"]) is not int or controls["max_tokens"] < 1:
        raise ValueError("generation.max_tokens must be a positive integer")
    planned_items = config.get("items")
    if not isinstance(planned_items, list) or not planned_items:
        raise ValueError("Run config must freeze its planned case/target items")
    planned_ids = set()
    for item in planned_items:
        if not isinstance(item, dict):
            raise ValueError("Each planned item must be an object")
        case_id = _nonempty(item.get("case_id"), "item.case_id")
        target_id = _nonempty(item.get("target_id"), "item.target_id")
        _nonempty(item.get("source_group"), "item.source_group")
        input_hash = _nonempty(item.get("input_sha256"), "item.input_sha256")
        if len(input_hash) != 64 or any(char not in "0123456789abcdef" for char in input_hash):
            raise ValueError("item.input_sha256 must be a lowercase SHA-256 fingerprint")
        planned_key = (case_id, target_id)
        if planned_key in planned_ids:
            raise ValueError(f"Duplicate planned case/target item: {planned_key}")
        planned_ids.add(planned_key)
    arms = config.get("arms")
    if not isinstance(arms, list) or len(arms) < 2:
        raise ValueError("A paired run needs at least two arms")
    arm_ids: set[str] = set()
    for arm in arms:
        if not isinstance(arm, dict):
            raise ValueError("Each experimental arm must be an object")
        arm_id = _nonempty(arm.get("id"), "arm.id")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", arm_id):
            raise ValueError(f"Arm ID {arm_id!r} is not safe for a result directory")
        if arm_id in arm_ids:
            raise ValueError(f"Duplicate experimental arm ID: {arm_id}")
        arm_ids.add(arm_id)
        skill_hash = _nonempty(arm.get("skill_sha256"), f"{arm_id}.skill_sha256")
        if len(skill_hash) != 64 or any(char not in "0123456789abcdef" for char in skill_hash):
            raise ValueError(f"{arm_id}.skill_sha256 must be a lowercase SHA-256 fingerprint")
        retrieval = arm.get("retrieval")
        if not isinstance(retrieval, dict) or not isinstance(retrieval.get("enabled"), bool):
            raise ValueError(f"Arm {arm_id} needs an explicit retrieval setting")
        if retrieval["enabled"]:
            _nonempty(retrieval.get("index_id"), f"{arm_id}.retrieval.index_id")
            index_hash = _nonempty(retrieval.get("index_manifest_sha256"), f"{arm_id}.retrieval.index_manifest_sha256")
            if len(index_hash) != 64 or any(char not in "0123456789abcdef" for char in index_hash):
                raise ValueError(f"{arm_id}.retrieval.index_manifest_sha256 must be a SHA-256 fingerprint")

    binding_fields = {
        "source_release": "source_release_sha256",
        "partition_manifest": "partition_sha256",
        "rubric": "rubric_sha256",
    }
    binding_artifacts = {}
    for name, config_field in binding_fields.items():
        path = Path(bindings[name]).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"Run binding artifact is not a file: {path}")
        actual_hash = _sha256(path)
        if actual_hash != config[config_field]:
            raise ValueError(f"{config_field} does not match {path}")
        binding_artifacts[name] = {"path": str(path), "sha256": actual_hash}

    for arm in arms:
        retrieval = arm["retrieval"]
        if not retrieval["enabled"]:
            continue
        manifest_path = Path(_nonempty(retrieval.get("index_manifest_path"), f"{arm['id']}.retrieval.index_manifest_path")).expanduser().resolve()
        if not manifest_path.is_file():
            raise ValueError(f"Retrieval index manifest is not a file: {manifest_path}")
        actual_hash = _sha256(manifest_path)
        if actual_hash != retrieval["index_manifest_sha256"]:
            raise ValueError(f"Retrieval manifest hash does not match {manifest_path}")
        index_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if index_manifest.get("index_id") != retrieval["index_id"]:
            raise ValueError(f"Retrieval index ID does not match {manifest_path}")
        if (index_manifest.get("embedding") or {}).get("name") != "bge-m3":
            raise ValueError("Retrieval enabled in a study run must use the frozen BGE-M3 index")
        artifacts.append(manifest_path)

    files = []
    for raw_path in sorted({Path(path).expanduser().resolve() for path in [*artifacts, *(Path(item["path"]) for item in binding_artifacts.values())]}, key=str):
        if not raw_path.is_file():
            raise ValueError(f"Run artifact is not a file: {raw_path}")
        files.append({"path": str(raw_path), "bytes": raw_path.stat().st_size, "sha256": _sha256(raw_path)})
    frozen_hashes = {item["sha256"] for item in files}
    required_artifact_hashes = {
        "model.config_sha256": model_hash,
        "prompt_sha256": config["prompt_sha256"],
        "judge_sha256": config["judge_sha256"],
        "runtime_sha256": config["runtime_sha256"],
        **{f"{arm['id']}.skill_sha256": arm["skill_sha256"] for arm in arms},
    }
    for field, expected_hash in required_artifact_hashes.items():
        if expected_hash not in frozen_hashes:
            raise ValueError(f"{field} must match a file included in the frozen artifacts")
    config_digest = hashlib.sha256(
        json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": "theraskill_study_run_manifest_v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "study_id": config["study_id"],
        "config": config,
        "config_sha256": config_digest,
        "binding_artifacts": binding_artifacts,
        "artifacts": files,
        "runtime": {"python": sys.version.split()[0], "platform": platform.platform()},
        "status": "frozen_before_scoring",
    }


def import_blind_expert_ratings(rows: list[dict[str, Any]], lookup: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Require two independent ratings and adjudication for any disagreement."""
    if not lookup:
        raise ValueError("Blind lookup is empty")
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen: set[tuple[str, str, str]] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each expert rating must be an object")
        item_id = _nonempty(row.get("item"), "item")
        reviewer = _nonempty(row.get("reviewer"), "reviewer")
        kind = row.get("kind")
        if item_id not in lookup or kind not in {"independent", "adjudication"}:
            raise ValueError("Unknown item or rating kind")
        key = (item_id, reviewer, kind)
        if key in seen:
            raise ValueError("Duplicate rater/item/kind record")
        seen.add(key)
        ratings = row.get("ratings")
        if not isinstance(ratings, dict) or any(type(ratings.get(name)) is not bool for name in RATING_DIMENSIONS):
            raise ValueError("Each rating must contain all four boolean dimensions")
        _nonempty(row.get("rationale"), "rationale")
        _nonempty(row.get("version_guess"), "version_guess")
        confidence = row.get("guess_confidence")
        if type(confidence) is not int or not 0 <= confidence <= 100:
            raise ValueError("guess_confidence must be an integer from 0 to 100")
        unsupported = row.get("unsupported_claims", [])
        if not isinstance(unsupported, list) or any(not isinstance(value, str) for value in unsupported):
            raise ValueError("unsupported_claims must be an array of strings")
        grouped[item_id].append(dict(row))

    final = []
    agreements = Counter()
    disagreements = Counter()
    adjudicated = 0
    for item_id in lookup:
        votes = grouped.get(item_id, [])
        independent = [row for row in votes if row["kind"] == "independent"]
        adjudications = [row for row in votes if row["kind"] == "adjudication"]
        if len(independent) != 2 or len({row["reviewer"] for row in independent}) != 2:
            raise ValueError(f"Item {item_id} needs exactly two independent reviewers")
        if len(adjudications) > 1:
            raise ValueError(f"Item {item_id} has more than one adjudication")
        if adjudications and adjudications[0]["reviewer"] in {row["reviewer"] for row in independent}:
            raise ValueError(f"Item {item_id} adjudicator must be independent of the initial ratings")
        disagreement = {}
        consensus = {}
        for dimension in RATING_DIMENSIONS:
            left, right = (row["ratings"][dimension] for row in independent)
            agreements[dimension] += int(left == right)
            disagreements[dimension] += int(left != right)
            disagreement[dimension] = left != right
            consensus[dimension] = left if left == right else None
        if any(disagreement.values()) and not adjudications:
            raise ValueError(f"Item {item_id} needs adjudication for disagreeing ratings")
        if adjudications:
            adjudicated += 1
            final_ratings = adjudications[0]["ratings"]
        else:
            final_ratings = consensus
        final.append({
            "item": item_id,
            **lookup[item_id],
            "ratings": final_ratings,
            "independent_ratings": independent,
            "adjudication": adjudications[0] if adjudications else None,
            "dimension_disagreement": disagreement,
            "version_guesses": [
                {"reviewer": row["reviewer"], "guess": row["version_guess"], "confidence": row["guess_confidence"]}
                for row in independent
            ],
        })

    count = len(lookup)
    return {
        "schema_version": "theraskill_blind_ratings_v1",
        "items": final,
        "summary": {
            "items": count,
            "adjudicated_items": adjudicated,
            "raw_agreement": {key: agreements[key] / count for key in RATING_DIMENSIONS},
            "disagreements": dict(disagreements),
        },
    }
