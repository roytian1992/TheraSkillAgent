#!/usr/bin/env python3
"""Freeze an experimental run, validate supervisor gold, and import blind ratings."""
from __future__ import annotations

import fcntl
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from datetime import datetime, timezone

from domains.theraskill.theraskill_simulation.mechanism_dataset import (
    export_blind,
    pseudonym,
    read_jsonl,
    redact_excerpt,
)
from domains.theraskill.theraskill_simulation.research_annotation import (
    freeze_run_manifest,
    import_blind_expert_ratings,
    validate_gold_opportunities,
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    digest_value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest_value.update(chunk)
    return digest_value.hexdigest()


def verify_manifest(manifest):
    if manifest.get("schema_version") != "theraskill_study_run_manifest_v1":
        raise ValueError("Unsupported frozen study run manifest")
    config = manifest.get("config")
    if not isinstance(config, dict) or not isinstance(config.get("arms"), list):
        raise ValueError("Frozen run manifest has no valid config")
    if digest(config) != manifest.get("config_sha256"):
        raise ValueError("Frozen run config hash does not match its manifest")
    for arm in config["arms"]:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", arm["id"]):
            raise ValueError(f"Unsafe arm ID in frozen run: {arm['id']!r}")
    return manifest


def verify_frozen_artifacts(manifest):
    frozen_files = {}
    for artifact in manifest.get("artifacts", []):
        path = Path(artifact["path"])
        if not path.is_file() or path.stat().st_size != artifact["bytes"]:
            raise ValueError(f"Frozen artifact is missing or changed in size: {path}")
        if file_sha256(path) != artifact["sha256"]:
            raise ValueError(f"Frozen artifact hash changed: {path}")
        frozen_files[str(path.resolve())] = artifact["sha256"]

    for name, binding in manifest["binding_artifacts"].items():
        path = str(Path(binding["path"]).resolve())
        if frozen_files.get(path) != binding["sha256"]:
            raise ValueError(f"Run binding {name} is absent from the verified artifact set")
    required_hashes = {
        manifest["config"]["model"]["config_sha256"],
        manifest["config"]["prompt_sha256"],
        manifest["config"]["judge_sha256"],
        manifest["config"]["runtime_sha256"],
        *(arm["skill_sha256"] for arm in manifest["config"]["arms"]),
    }
    if not required_hashes.issubset(set(frozen_files.values())):
        raise ValueError("A model, prompt, judge, runtime or Skill artifact is absent from the verified set")
    for arm in manifest["config"]["arms"]:
        retrieval = arm["retrieval"]
        if retrieval["enabled"]:
            path = str(Path(retrieval["index_manifest_path"]).resolve())
            if frozen_files.get(path) != retrieval["index_manifest_sha256"]:
                raise ValueError(f"Frozen retrieval index manifest is absent or changed for arm {arm['id']}")
    return frozen_files


def freeze(args) -> None:
    output = args.output.resolve()
    if output.exists():
        raise ValueError("Choose a new run directory to preserve previous experiment records")
    bindings = {
        "source_release": args.source_release,
        "partition_manifest": args.partition_manifest,
        "rubric": args.rubric,
    }
    artifacts = [args.config, *args.artifact]
    manifest = freeze_run_manifest(read_json(args.config), artifacts, bindings=bindings)
    output.mkdir(parents=True)
    write_json(output / "run-manifest.json", manifest)
    write_json(output / "run-status.json", {"status": "frozen_before_scoring", "arms": {
        arm["id"]: {"planned": len(manifest["config"]["items"]), "completed": 0, "failed": 0,
                    "abstained": 0, "not_started": len(manifest["config"]["items"])}
        for arm in manifest["config"]["arms"]
    }})
    print(json.dumps({"output": str(output), "config_sha256": manifest["config_sha256"],
                      "arms": [arm["id"] for arm in manifest["config"]["arms"]]}, ensure_ascii=False))


def record_result(args) -> None:
    output = args.output.resolve()
    manifest = verify_manifest(read_json(output / "run-manifest.json"))
    result = read_json(args.result)
    if result.get("arm_id") not in {arm["id"] for arm in manifest["config"]["arms"]}:
        raise ValueError("Result references an arm outside the frozen run")
    if result.get("status") not in {"completed", "failed", "abstained"}:
        raise ValueError("Result status must be completed, failed or abstained")
    for field in ("case_id", "target_id", "input_sha256", "request_sha256"):
        if not isinstance(result.get(field), str) or not result[field].strip():
            raise ValueError(f"Result needs {field}")
    for field in ("input_sha256", "request_sha256"):
        if not re.fullmatch(r"[0-9a-f]{64}", result[field]):
            raise ValueError(f"Result {field} must be a lowercase SHA-256 fingerprint")
    request = result.get("request")
    if not isinstance(request, dict) or digest(request) != result["request_sha256"]:
        raise ValueError("Result request_sha256 must match the saved full request object")
    if result["status"] == "completed" and not isinstance(result.get("output"), str):
        raise ValueError("Completed result needs the exact model output")
    if result["status"] == "completed" and not result["output"].strip():
        raise ValueError("Completed result output cannot be empty")
    if result["status"] == "failed" and not result.get("error_type"):
        raise ValueError("Failed result needs error_type")
    if result["status"] == "abstained" and not result.get("abstention_reason"):
        raise ValueError("Abstained result needs abstention_reason")
    planned = {(item["case_id"], item["target_id"]): item for item in manifest["config"]["items"]}
    planned_item = planned.get((result["case_id"], result["target_id"]))
    if not planned_item:
        raise ValueError("Result case/target is outside the frozen run")
    if result["input_sha256"] != planned_item["input_sha256"]:
        raise ValueError("Result input hash differs from the frozen case/target")
    arm = next(arm for arm in manifest["config"]["arms"] if arm["id"] == result["arm_id"])
    if result.get("skill_sha256") != arm["skill_sha256"]:
        raise ValueError("Result skill hash differs from the frozen experimental arm")
    retrieval = arm["retrieval"]
    if retrieval["enabled"]:
        if result.get("retrieval_index_id") != retrieval["index_id"]:
            raise ValueError("Result retrieval index differs from the frozen arm")
        hits = result.get("retrieval_hit_ids")
        if not isinstance(hits, list) or any(not isinstance(hit, str) or not hit for hit in hits):
            raise ValueError("Retrieval-enabled result needs the actual hit IDs")
    elif result.get("retrieval_index_id") is not None or result.get("retrieval_hit_ids") is not None:
        raise ValueError("A retrieval-disabled arm cannot record retrieval hits")
    item_id = digest([result["arm_id"], result["case_id"], result["target_id"]])
    record_path = output / "results" / result["arm_id"] / f"{item_id}.json"
    source_result_hash = file_sha256(args.result)
    already_recorded = False
    status_path = output / "run-status.json"
    with (output / ".run-status.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        status = read_json(status_path)
        if status.get("status") == "completed":
            raise ValueError("A finalized run cannot accept additional results")
        if record_path.exists():
            if read_json(record_path).get("source_result_sha256") != source_result_hash:
                raise ValueError("A result already exists for this arm, case and target")
            already_recorded = True
        else:
            record = {
                **result,
                "item_id": item_id,
                "run_config_sha256": manifest["config_sha256"],
                "source_result_sha256": source_result_hash,
                "output_sha256": hashlib.sha256((result.get("output") or "").encode("utf-8")).hexdigest(),
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }
            record_path.parent.mkdir(parents=True, exist_ok=True)
            write_json(record_path, record)
        status["arms"] = {
            arm["id"]: {"planned": len(manifest["config"]["items"]), "completed": 0,
                        "failed": 0, "abstained": 0, "not_started": len(manifest["config"]["items"])}
            for arm in manifest["config"]["arms"]
        }
        for result_path in (output / "results").glob("*/*.json"):
            saved = read_json(result_path)
            counts = status["arms"][saved["arm_id"]]
            counts[saved["status"]] += 1
        for counts in status["arms"].values():
            completed = counts["completed"] + counts["failed"] + counts["abstained"]
            counts["not_started"] = counts["planned"] - completed
        status["status"] = "scoring_in_progress"
        status["updated_at"] = datetime.now(timezone.utc).isoformat()
        write_json(status_path, status)
        fcntl.flock(lock, fcntl.LOCK_UN)
    print(json.dumps({"status": "already_recorded" if already_recorded else result["status"], "item_id": item_id}, ensure_ascii=False))


def finalize(args) -> None:
    output = args.output.resolve()
    manifest = verify_manifest(read_json(output / "run-manifest.json"))
    verify_frozen_artifacts(manifest)
    status_path = output / "run-status.json"
    with (output / ".run-status.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        status = read_json(status_path)
        if status.get("status") == "completed":
            raise ValueError("Run is already finalized")
        incomplete = {arm: counts["not_started"] for arm, counts in status["arms"].items() if counts["not_started"]}
        if incomplete:
            raise ValueError("Run still has unrecorded items: " + json.dumps(incomplete, sort_keys=True))
        status["status"] = "completed"
        status["completed_at"] = datetime.now(timezone.utc).isoformat()
        status["config_sha256"] = manifest["config_sha256"]
        write_json(status_path, status)
        fcntl.flock(lock, fcntl.LOCK_UN)
    print(json.dumps({"status": "completed", "arms": status["arms"]}, ensure_ascii=False))


def validate_gold(args) -> None:
    records = read_jsonl(args.input)
    report = validate_gold_opportunities(records)
    report.update({"source_path": str(args.input.resolve()), "source_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest()})
    write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=False))


def blind_export(args) -> None:
    key = os.environ.get("THERASKILL_BLIND_KEY", "").encode("utf-8")
    if not key:
        raise ValueError("THERASKILL_BLIND_KEY must be set in the environment")
    rows = read_jsonl(args.input)
    validate_gold_opportunities(rows)
    run_directory = args.run_directory.resolve()
    manifest = verify_manifest(read_json(run_directory / "run-manifest.json"))
    verify_frozen_artifacts(manifest)
    run_status = read_json(run_directory / "run-status.json")
    if run_status.get("status") != "completed":
        raise ValueError("Blind export requires a finalized run")
    if run_status.get("config_sha256") != manifest["config_sha256"]:
        raise ValueError("Run status config hash differs from the frozen manifest")
    source_binding = manifest["binding_artifacts"]["source_release"]
    if file_sha256(args.input) != source_binding["sha256"]:
        raise ValueError("Gold source file does not match the frozen run release")

    rows_by_pair = {}
    for row in rows:
        for target in row["targets"]:
            rows_by_pair[(row["id"], target["target_id"])] = (row, target)
    plan = {(item["case_id"], item["target_id"]): item for item in manifest["config"]["items"]}
    for pair, item in plan.items():
        source = rows_by_pair.get(pair)
        if source is None or source[0]["source_group"] != item["source_group"]:
            raise ValueError(f"Frozen run item {pair} does not match the gold release")
    frozen_arms = {arm["id"]: arm for arm in manifest["config"]["arms"]}
    result_rows = {}
    counts = {arm_id: {"planned": len(plan), "completed": 0, "failed": 0, "abstained": 0, "not_started": 0}
              for arm_id in frozen_arms}
    for result_path in (run_directory / "results").glob("*/*.json"):
        saved = read_json(result_path)
        arm_id = saved.get("arm_id")
        pair = (saved.get("case_id"), saved.get("target_id"))
        if arm_id not in frozen_arms or pair not in plan or result_path.parent.name != arm_id:
            raise ValueError(f"Unexpected result file in frozen run: {result_path}")
        result_key = (arm_id, *pair)
        if result_key in result_rows:
            raise ValueError(f"Duplicate result for {result_key}")
        if saved.get("run_config_sha256") != manifest["config_sha256"]:
            raise ValueError(f"Result {result_key} belongs to a different run configuration")
        if not isinstance(saved.get("request"), dict) or digest(saved["request"]) != saved.get("request_sha256"):
            raise ValueError(f"Result {result_key} request hash does not match its saved request")
        if saved.get("input_sha256") != plan[pair]["input_sha256"]:
            raise ValueError(f"Result {result_key} input hash differs from the frozen plan")
        arm = frozen_arms[arm_id]
        if saved.get("skill_sha256") != arm["skill_sha256"]:
            raise ValueError(f"Result {result_key} skill hash differs from the frozen arm")
        if saved.get("status") not in {"completed", "failed", "abstained"}:
            raise ValueError(f"Result {result_key} has an invalid status")
        output_hash = hashlib.sha256((saved.get("output") or "").encode("utf-8")).hexdigest()
        if saved.get("output_sha256") != output_hash:
            raise ValueError(f"Result {result_key} output hash does not match")
        if arm["retrieval"]["enabled"]:
            if saved.get("retrieval_index_id") != arm["retrieval"]["index_id"]:
                raise ValueError(f"Result {result_key} retrieval index differs from the frozen arm")
            if not isinstance(saved.get("retrieval_hit_ids"), list):
                raise ValueError(f"Result {result_key} lacks retrieval hit IDs")
        elif saved.get("retrieval_index_id") is not None or saved.get("retrieval_hit_ids") is not None:
            raise ValueError(f"Result {result_key} records retrieval for a disabled arm")
        counts[arm_id][saved["status"]] += 1
        result_rows[result_key] = saved
    for arm_id, arm_counts in counts.items():
        arm_counts["not_started"] = arm_counts["planned"] - sum(
            arm_counts[status] for status in ("completed", "failed", "abstained")
        )
        if arm_counts["not_started"]:
            raise ValueError(f"Finalized run has unrecorded items in arm {arm_id}")
    if run_status.get("arms") != counts:
        raise ValueError("Run status counts do not match the recorded result files")

    prepared = []
    for pair, (row, target) in rows_by_pair.items():
        if pair not in plan:
            continue
        for arm_id in frozen_arms:
            arm_result = result_rows[(arm_id, *pair)]
            if arm_result["status"] != "completed":
                continue
            source_key = f"{row['id']}:{target['target_id']}:{arm_id}"
            prepared.append({"source_item_id": pseudonym(key, source_key), "case": row,
                             "target": target, "arm_id": arm_id, "result": arm_result})
    if not prepared:
        raise ValueError("No completed model outputs are available for blind review")

    ratings = []
    private_outcomes = {}
    for entry in prepared:
        row, target, arm_result = entry["case"], entry["target"], entry["result"]
        source_item_id = entry["source_item_id"]
        private_outcomes[source_item_id] = {
            "id": row["id"], "source_group": row["source_group"], "source": row["source"],
            "condition": entry["arm_id"], "skill_sha256": arm_result["skill_sha256"], "target_id": target["target_id"],
            "gold_key_id": pseudonym(key, f"{row['id']}:{target['target_id']}"),
        }
        ratings.append({
            "id": source_item_id, "source_group": row["source_group"],
            "source": row["source"], "condition": entry["arm_id"],
            "turn_id": [turn["turn_id"] for turn in row["transcript"]],
            "export_authorized": True,
            "objective": target.get("objective") or row.get("objective", ""),
            "excerpt": row["transcript"], "judgment": arm_result["output"],
        })

    packets, private = export_blind(
        ratings, key, seed=args.seed,
        redact=lambda value: redact_excerpt(value, args.identity),
    )
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "reviewer-packet.json", packets)
    write_json(output / "private-map.json", private)
    write_json(output / "private-outcome-map.json", {
        packet["item"]: private_outcomes[private[packet["item"]]["id"]]
        for packet in packets
    })
    gold = {}
    for pair, (row, target) in rows_by_pair.items():
        if pair in plan:
            item_id = pseudonym(key, f"{row['id']}:{target['target_id']}")
            gold[item_id] = {
                "case_id": row["id"], "target_id": target["target_id"],
                "gold_label": target["gold_label"], "rationale": target["rationale"],
                "evidence": target["evidence"], "error_type": target.get("error_type"),
                "acceptable_feedback": target.get("acceptable_feedback", []),
                "next_step_criteria": target.get("next_step_criteria", []),
            }
    write_json(output / "gold-key.json", gold)
    print(json.dumps({"output": str(output), "items": len(packets)}, ensure_ascii=False))


def import_ratings(args) -> None:
    value = import_blind_expert_ratings(read_jsonl(args.input), read_json(args.private_map))
    outcomes = read_json(args.private_outcome_map)
    gold_key = read_json(args.gold_key)
    for item in value["items"]:
        outcome = outcomes.get(item["item"])
        if not outcome or outcome.get("condition") != item.get("condition"):
            raise ValueError(f"Missing or mismatched private outcome for item {item['item']}")
        gold = gold_key.get(outcome.get("gold_key_id"))
        if not gold or gold.get("case_id") != outcome.get("id") or gold.get("target_id") != outcome.get("target_id"):
            raise ValueError(f"Missing or mismatched gold label for item {item['item']}")
        item["outcome"] = outcome
        item["gold"] = gold
    write_json(args.output, value)
    print(json.dumps(value["summary"], ensure_ascii=False))


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    sub = result.add_subparsers(dest="command", required=True)

    run = sub.add_parser("freeze")
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--source-release", type=Path, required=True)
    run.add_argument("--partition-manifest", type=Path, required=True)
    run.add_argument("--rubric", type=Path, required=True)
    run.add_argument("--artifact", type=Path, action="append", default=[])
    run.add_argument("--output", type=Path, required=True)
    run.set_defaults(action=freeze)

    record = sub.add_parser("record-result")
    record.add_argument("--output", type=Path, required=True, help="Frozen study run directory")
    record.add_argument("--result", type=Path, required=True, help="One item result as JSON")
    record.set_defaults(action=record_result)

    complete = sub.add_parser("finalize")
    complete.add_argument("--output", type=Path, required=True, help="Frozen study run directory")
    complete.set_defaults(action=finalize)

    gold = sub.add_parser("validate-gold")
    gold.add_argument("input", type=Path)
    gold.add_argument("output", type=Path)
    gold.set_defaults(action=validate_gold)

    packet = sub.add_parser("blind-export")
    packet.add_argument("input", type=Path)
    packet.add_argument("output", type=Path)
    packet.add_argument("--run-directory", type=Path, required=True)
    packet.add_argument("--seed", type=int, default=1209)
    packet.add_argument("--identity", action="append", default=[])
    packet.set_defaults(action=blind_export)

    ratings = sub.add_parser("blind-import")
    ratings.add_argument("input", type=Path)
    ratings.add_argument("private_map", metavar="private-map", type=Path)
    ratings.add_argument("private_outcome_map", metavar="private-outcome-map", type=Path)
    ratings.add_argument("gold_key", metavar="gold-key", type=Path)
    ratings.add_argument("output", type=Path)
    ratings.set_defaults(action=import_ratings)
    return result


def main() -> int:
    args = parser().parse_args()
    args.action(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
