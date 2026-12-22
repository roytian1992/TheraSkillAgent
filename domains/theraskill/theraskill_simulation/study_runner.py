"""Plan-bound, resumable execution for paired supervision studies.

The runner executes only assignments explicitly supplied by its caller. It
does not generate cases, label them, choose candidate guidance, or approve a
formal experiment. Source text stays in memory and per-pair checkpoints remain
inside a private local output directory.
"""
from __future__ import annotations

import hashlib
import json
import fcntl
import os
from pathlib import Path
from typing import Any, Callable

from .learning_judge import EVIDENCE_PROMPT, JUDGE_PROMPT, PROMPT_BUDGET, PROMPT_ID, _training_examples
from .paired_evaluation import _atomic_json, _fingerprint, _model_sha256, run_pair_and_save


SPLITS = frozenset({"development", "selection", "audit", "confirmatory"})


class StudyPlanError(ValueError):
    """The assignment plan is incomplete, leaking, or not safely resumable."""


def _validate_assignments(assignments: Any) -> list[dict[str, Any]]:
    if not isinstance(assignments, list) or not assignments:
        raise StudyPlanError("A nonempty frozen assignment list is required")
    result = []
    ids = set()
    group_splits = {}
    permitted_fields = {"assignment_id", "source_group", "split", "objectives", "transcript",
                        "retrieval_bundle", "context", "language", "training_examples"}
    for row in assignments:
        if not isinstance(row, dict):
            raise StudyPlanError("Every study assignment must be an object")
        if not set(row).issubset(permitted_fields):
            raise StudyPlanError("Assignment contains fields outside the declared visible-input contract")
        assignment_id = row.get("assignment_id")
        group = row.get("source_group")
        split = row.get("split")
        if not isinstance(assignment_id, str) or not assignment_id.strip() or assignment_id in ids:
            raise StudyPlanError("Assignment IDs must be unique nonempty strings")
        if not isinstance(group, str) or not group.strip() or split not in SPLITS:
            raise StudyPlanError("Every assignment needs a source group and registered study split")
        if group in group_splits and group_splits[group] != split:
            raise StudyPlanError("A source group cannot cross development, selection, audit, or confirmation")
        if not isinstance(row.get("objectives"), list) or not isinstance(row.get("transcript"), list):
            raise StudyPlanError("Assignments need frozen objectives and a visible transcript")
        retrieval = row.get("retrieval_bundle")
        if not isinstance(retrieval, dict) or not isinstance(retrieval.get("matches"), list):
            raise StudyPlanError("Assignments need a frozen retrieval bundle or explicit skip")
        if row.get("language", "zh") not in {"zh", "en"}:
            raise StudyPlanError("Assignment language must be zh or en")
        if row.get("context") is not None and not isinstance(row["context"], dict):
            raise StudyPlanError("Assignment context must be an object")
        try:
            _training_examples(row.get("training_examples"))
        except (TypeError, ValueError) as exc:
            raise StudyPlanError("Assignment training examples must be bounded development-only annotations") from exc
        context = row.get("context")
        if (not isinstance(context, dict) or set(context) != {"scope", "source_kind", "target_turn_id"}
                or any(not isinstance(context.get(key), str) or not context[key].strip()
                       for key in ("scope", "source_kind", "target_turn_id"))):
            raise StudyPlanError("Visible context must contain only scope, source kind, and target turn ID")
        turns = row["transcript"]
        if len(turns) < 2 or any(not isinstance(turn, dict) or set(turn) != {"turn_id", "role", "text"}
                                 or not all(isinstance(turn.get(key), str) and turn[key].strip()
                                            for key in ("turn_id", "role", "text")) for turn in turns):
            raise StudyPlanError("Transcript rows must have exact IDs, roles, and nonempty text")
        if len({turn["turn_id"] for turn in turns}) != len(turns):
            raise StudyPlanError("Transcript turn IDs must be unique")
        if (turns[-1]["turn_id"] != context["target_turn_id"] or turns[-1]["role"] != "trainee"
                or not any(turn["role"] == "patient" for turn in turns[:-1])
                or any(turn["role"] not in {"patient", "prior_counselor"} for turn in turns[:-1])):
            raise StudyPlanError("Only a final trainee response with a visible patient cue can be scored")
        _fingerprint({key: row.get(key) for key in (
            "assignment_id", "source_group", "split", "objectives", "transcript",
            "retrieval_bundle", "context", "language")})
        ids.add(assignment_id)
        group_splits[group] = split
        result.append(dict(row))
    return result


def _validate_source_partition(rows: list[dict[str, Any]], manifest: Any) -> dict[str, str]:
    """Bind case and few-shot provenance to one explicit source-group split map."""
    has_examples = any(row.get("training_examples") for row in rows)
    if manifest is None and not has_examples:
        return {}
    if not isinstance(manifest, dict) or set(manifest) != {"groups", "sha256"}:
        raise StudyPlanError("A source-group split manifest is required for development examples")
    groups = manifest.get("groups")
    if not isinstance(groups, dict) or not groups or any(
            not isinstance(group, str) or not group.strip() or split not in SPLITS
            for group, split in groups.items()):
        raise StudyPlanError("The source-group split manifest is malformed")
    if _fingerprint(groups) != manifest.get("sha256"):
        raise StudyPlanError("The source-group split manifest digest is invalid")
    assignment_groups = {row["source_group"] for row in rows}
    for row in rows:
        if groups.get(row["source_group"]) != row["split"]:
            raise StudyPlanError("An assignment does not match the frozen source-group partition")
        for example in row.get("training_examples", []):
            source_group = example["source_group"]
            if groups.get(source_group) != "development":
                raise StudyPlanError("Few-shot examples must come from the frozen development split")
            if source_group in assignment_groups:
                raise StudyPlanError("A development example cannot share a source group with an evaluated case")
            if row["split"] == "development":
                raise StudyPlanError("Development examples cannot be evaluated on the development split")
    return dict(groups)


def _validate_visibility_locks(rows: list[dict[str, Any]], locks: Any) -> dict[str, dict[str, str]]:
    if not isinstance(locks, dict) or set(locks) != {row["assignment_id"] for row in rows}:
        raise StudyPlanError("An independently prepared visibility lock is required for every assignment")
    result = {}
    for row in rows:
        locked = locks[row["assignment_id"]]
        if (not isinstance(locked, dict) or set(locked) != {"source_group", "split", "visible_sha256"}
                or locked.get("source_group") != row["source_group"] or locked.get("split") != row["split"]
                or not isinstance(locked.get("visible_sha256"), str)
                or len(locked["visible_sha256"]) != 64
                or any(char not in "0123456789abcdef" for char in locked["visible_sha256"])):
            raise StudyPlanError("Visibility lock metadata does not match an assignment")
        visible_sha = _fingerprint({"transcript": row["transcript"], "context": row["context"]})
        if visible_sha != locked["visible_sha256"]:
            raise StudyPlanError("Visible turns or target context differ from the independent source lock")
        result[row["assignment_id"]] = {"source_group": row["source_group"], "split": row["split"],
                                        "visible_sha256": visible_sha}
    return result


def _condition_orders(assignments: list[dict[str, Any]], seed: int) -> dict[str, list[str]]:
    by_split: dict[str, list[str]] = {}
    for row in assignments:
        by_split.setdefault(row["split"], []).append(row["assignment_id"])
    result = {}
    for split, ids in by_split.items():
        randomized = sorted(ids, key=lambda value: hashlib.sha256(
            f"{seed}|{split}|{value}".encode()).digest())
        extra_first = int(hashlib.sha256(f"{seed}|{split}|first".encode()).hexdigest()[:2], 16) % 2 == 0
        first_count = (len(randomized) + 1) // 2 if extra_first else len(randomized) // 2
        for index, assignment_id in enumerate(randomized):
            first = "A" if index < first_count else "E"
            result[assignment_id] = [first, "E" if first == "A" else "A"]
    return result


def _run_paired_plan_locked(judge_factory: Callable[[], Any], *, assignments: list[dict[str, Any]],
                            guidance: dict[str, dict], visibility_manifest: dict[str, dict],
                            source_split_manifest: dict[str, Any] | None = None,
                            output_dir: Path, design_id: str,
                            seed: int, workers: int = 1) -> dict[str, Any]:
    """Execute a frozen plan and resume complete pairs without repeating calls.

    `judge_factory` must return a fresh configured judge per worker. Only a
    maximum of four concurrent workers is accepted. Assignment source text is
    never copied into the plan manifest or summary.
    """
    if not callable(judge_factory):
        raise StudyPlanError("Provide a judge factory so concurrent workers do not share provider state")
    if not isinstance(design_id, str) or not design_id.strip() or any(
            ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in design_id):
        raise StudyPlanError("Design ID contains unsupported characters")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise StudyPlanError("A nonnegative randomization seed is required")
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 4:
        raise StudyPlanError("Worker count must be between one and four")
    if not isinstance(guidance, dict) or set(guidance) != {"A", "E"}:
        raise StudyPlanError("The plan must contain the predeclared A and E conditions")
    rows = _validate_assignments(assignments)
    visibility = _validate_visibility_locks(rows, visibility_manifest)
    source_splits = _validate_source_partition(rows, source_split_manifest)
    for arm, guide in guidance.items():
        if (not isinstance(guide, dict) or not isinstance(guide.get("text"), str)
                or hashlib.sha256(guide["text"].encode()).hexdigest() != guide.get("sha256")):
            raise StudyPlanError(f"Guidance condition {arm} failed its content-digest check")

    output_dir = Path(output_dir)
    if output_dir.is_symlink():
        raise StudyPlanError("Study output directory cannot be a symbolic link")
    output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    output_dir.chmod(0o700)
    first_judge = judge_factory()
    assignment_orders = _condition_orders(rows, seed)
    assignment_manifest = []
    for row in sorted(rows, key=lambda item: item["assignment_id"]):
        data = {key: row.get(key) for key in (
            "assignment_id", "source_group", "split", "objectives", "transcript",
            "retrieval_bundle", "context", "language", "training_examples")}
        assignment_manifest.append({
            "assignment_id_sha256": hashlib.sha256(row["assignment_id"].encode()).hexdigest(),
            "source_group_sha256": hashlib.sha256(row["source_group"].encode()).hexdigest(),
            "split": row["split"], "input_sha256": _fingerprint(data),
            "execution_order": assignment_orders[row["assignment_id"]],
        })
    code_files = [Path(__file__), Path(__import__("domains.theraskill.theraskill_simulation.paired_evaluation",
                                                   fromlist=["__file__"]).__file__),
                  Path(__import__("domains.theraskill.theraskill_simulation.learning_judge",
                                  fromlist=["__file__"]).__file__)]
    plan = {
        "schema": "theraskill_paired_study_plan_v1", "design_id": design_id, "seed": seed,
        "worker_count": workers, "model_sha256": _model_sha256(first_judge),
        "guidance_sha256": {arm: guide["sha256"] for arm, guide in guidance.items()},
        "prompt_id": PROMPT_ID, "judge_prompt_sha256": hashlib.sha256(JUDGE_PROMPT.encode()).hexdigest(),
        "evidence_prompt_sha256": hashlib.sha256(EVIDENCE_PROMPT.encode()).hexdigest(),
        "prompt_budget": PROMPT_BUDGET,
        "visibility_lock_sha256": _fingerprint(visibility),
        "source_split_manifest_sha256": _fingerprint(source_splits),
        "code_sha256": {str(path.name): hashlib.sha256(path.read_bytes()).hexdigest() for path in code_files},
        "assignments": assignment_manifest,
    }
    plan_binding = _fingerprint(plan)
    manifest_path = output_dir / "run-manifest.json"
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        if existing.get("plan_binding_sha256") != plan_binding or existing.get("plan") != plan:
            raise StudyPlanError("This run directory is already bound to a different frozen plan")
    else:
        _atomic_json(manifest_path, {"status": "planned", "plan_binding_sha256": plan_binding, "plan": plan})

    expected_model_sha256 = plan["model_sha256"]
    from concurrent.futures import ThreadPoolExecutor

    def execute(row):
        assignment_id = row["assignment_id"]
        folder_name = hashlib.sha256(assignment_id.encode()).hexdigest()[:24]
        pair_dir = output_dir / "pairs" / folder_name
        try:
            judge = judge_factory()
            if _model_sha256(judge) != expected_model_sha256:
                raise StudyPlanError("Worker judge configuration differs from the frozen study model")
            payload = run_pair_and_save(
                judge, output_dir=pair_dir, pair_id=f"{design_id}/{assignment_id}",
                objectives=row["objectives"], transcript=row["transcript"],
                retrieval_bundle=row["retrieval_bundle"], guidance=guidance,
                context=row.get("context"), language=row.get("language", "zh"),
                execution_order=assignment_orders[assignment_id],
                training_examples=row.get("training_examples"))
            return {"assignment_id_sha256": hashlib.sha256(assignment_id.encode()).hexdigest(),
                    "source_group_sha256": hashlib.sha256(row["source_group"].encode()).hexdigest(),
                    "split": row["split"], "status": payload["status"],
                    "execution_order": assignment_orders[assignment_id],
                    "pair_path": str(pair_dir.relative_to(output_dir)),
                    "pair_sha256": hashlib.sha256((pair_dir / "pair.json").read_bytes()).hexdigest()
                    if (pair_dir / "pair.json").is_file() else None,
                    "arm_status": {arm: value.get("status") for arm, value in payload.get("arms", {}).items()},
                    "response_models": sorted({model for value in payload.get("arms", {}).values()
                                                for model in value.get("call_audit", {}).get("response_models", [])}),
                    "call_counts": {arm: value.get("call_audit", {}).get("recorded_calls", 0)
                                    for arm, value in payload.get("arms", {}).items()},
                    "shared_evidence_calls": payload.get("shared_evidence_call_audit", {}).get("recorded_calls", 0)}
        except Exception as exc:
            return {"assignment_id_sha256": hashlib.sha256(assignment_id.encode()).hexdigest(),
                    "source_group_sha256": hashlib.sha256(row["source_group"].encode()).hexdigest(),
                    "split": row["split"], "status": "runner_failed",
                    "execution_order": assignment_orders[assignment_id],
                    "error_type": type(exc).__name__, "pair_path": str(pair_dir.relative_to(output_dir)),
                    "pair_sha256": None, "arm_status": {}, "response_models": [],
                    "call_counts": {}, "shared_evidence_calls": 0}

    _atomic_json(manifest_path, {"status": "running", "plan_binding_sha256": plan_binding, "plan": plan})
    with ThreadPoolExecutor(max_workers=workers) as pool:
        observed = list(pool.map(execute, rows))
    status_counts = {key: sum(row["status"] == key for row in observed)
                     for key in ("complete", "partial", "incomparable", "preflight_failed", "runner_failed")}
    by_split = {split: {key: sum(row["split"] == split and row["status"] == key for row in observed)
                        for key in status_counts} for split in sorted({row["split"] for row in observed})}
    total_calls = sum(sum(row["call_counts"].values()) + row["shared_evidence_calls"] for row in observed)
    response_models = sorted({model for row in observed for model in row["response_models"]}) or ["unreported"]
    summary = {"schema": "theraskill_paired_study_run_v1", "design_id": design_id,
               "plan_binding_sha256": plan_binding, "assigned": len(observed),
               "status_counts": status_counts, "by_split": by_split,
               "recorded_calls": total_calls, "response_models": response_models, "assignments": observed,
               "status": "complete" if status_counts["complete"] == len(observed) and len(response_models) == 1
               else "partial"}
    _atomic_json(output_dir / "run-summary.json", summary)
    _atomic_json(manifest_path, {"status": summary["status"], "plan_binding_sha256": plan_binding, "plan": plan})
    return summary


def run_paired_plan(judge_factory: Callable[[], Any], *, assignments: list[dict[str, Any]],
                    guidance: dict[str, dict], visibility_manifest: dict[str, dict],
                    source_split_manifest: dict[str, Any] | None = None,
                    output_dir: Path, design_id: str,
                    seed: int, workers: int = 1) -> dict[str, Any]:
    """Hold an exclusive run lock so concurrent resume attempts cannot race."""
    target = Path(output_dir)
    if target.is_symlink():
        raise StudyPlanError("Study output directory cannot be a symbolic link")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    target.chmod(0o700)
    descriptor = os.open(target / ".study-run-lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise StudyPlanError("Another worker is already running this study plan") from None
        return _run_paired_plan_locked(
            judge_factory, assignments=assignments, guidance=guidance,
            visibility_manifest=visibility_manifest, source_split_manifest=source_split_manifest,
            output_dir=target, design_id=design_id, seed=seed, workers=workers)
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)
