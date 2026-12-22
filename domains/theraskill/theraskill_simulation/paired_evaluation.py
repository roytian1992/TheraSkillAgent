"""Condition-fair, resumable paired evaluation for supervision studies.

The module freezes the visible case and retrieved knowledge once, chooses a
common transcript-evidence path for both guidance versions, and records each
arm separately. It provides software execution controls only. It does not
assign clinical labels, adjudicate feedback, or certify study readiness.
"""
from __future__ import annotations

import hashlib
import json
import os
import fcntl
from pathlib import Path
import time
from typing import Any
import uuid

from . import learning_judge as learning_judge_module
from .learning_judge import (
    EVIDENCE_PROMPT, JUDGE_PROMPT, PROMPT_BUDGET, PROMPT_ID, BASE_GUIDANCE,
    TRAINEE_ROLES, MAX_REFERENCES, _fingerprint, _objectives, _reference, _training_examples, _transcript,
    prompt_budget_report,
)


class PairPreflightError(ValueError):
    """The two planned arms cannot receive a verified common input."""


def _model_sha256(judge) -> str:
    concrete = getattr(judge.client, "_hosted_client", None)
    client = getattr(concrete, "_client", judge.client)
    controls = {key: getattr(client, key, None) for key in (
        "model", "base_url", "temperature", "max_output_tokens", "thinking", "reasoning_effort",
        "seed", "enable_thinking", "chat_template_kwargs", "response_format_json", "timeout_seconds",
        "retry_attempts",
    )}
    return _fingerprint(controls)


def _payloads(objectives, transcript, references, context, language, *, evidence=None, training_examples=None):
    payloads = {}
    by_objective = evidence.get("by_objective", {}) if evidence else {}
    for objective in objectives:
        obj_id = objective["objective_id"]
        rows = by_objective[obj_id] if evidence else transcript
        payloads[obj_id] = {"objective": objective, "transcript": rows, "references": references,
                            "output_language": language, "exercise_context": context,
                            "training_examples": training_examples or [],
                            "trainee_roles": sorted(TRAINEE_ROLES),
                            "stage": "objective_feedback_from_evidence" if evidence else "objective_feedback"}
    return payloads


def prepare_pair(judge, *, pair_id: str, objectives: list[dict], transcript: list[dict],
                 retrieval_bundle: dict, guidance: dict[str, dict], context: dict | None = None,
                 language: str = "zh", checkpoint_dir: Path | None = None,
                 training_examples: list[dict] | None = None) -> dict[str, Any]:
    """Preflight A/E and produce a single evidence artifact for both conditions."""
    if not isinstance(pair_id, str) or not pair_id.strip():
        raise PairPreflightError("A stable paired-case identifier is required")
    if not isinstance(retrieval_bundle, dict) or not isinstance(retrieval_bundle.get("matches"), list):
        raise PairPreflightError("A frozen retrieval bundle is required for both arms")
    snapshot = retrieval_bundle.get("index_id")
    corpus_hash = retrieval_bundle.get("knowledge_sha256")
    mode = retrieval_bundle.get("retrieval_mode")
    if (not isinstance(snapshot, str) or not snapshot.strip()
            or not isinstance(corpus_hash, str) or len(corpus_hash) != 64
            or any(char not in "0123456789abcdef" for char in corpus_hash)
            or mode not in {"frozen_selection", "explicit_skip"}
            or bool(retrieval_bundle["matches"]) != (mode == "frozen_selection")):
        raise PairPreflightError("Frozen retrieval must identify one version and an explicit selection or skip")
    matches = retrieval_bundle["matches"]
    if len(matches) > min(MAX_REFERENCES, 6):
        raise PairPreflightError("The frozen bundle exceeds the declared retrieval limit")
    match_ids = []
    for raw in matches:
        normalized = _reference(raw)
        if not normalized:
            raise PairPreflightError("Every selected knowledge item must be a usable, permitted reference")
        match_ids.append(normalized["unit_id"])
        row_index = raw.get("source_index_id") or raw.get("index_id")
        row_hash = raw.get("knowledge_sha256")
        if row_index is not None and row_index != snapshot:
            raise PairPreflightError("A selected knowledge item belongs to a different index snapshot")
        if row_hash is not None and row_hash != corpus_hash:
            raise PairPreflightError("A selected knowledge item belongs to a different corpus digest")
    if len(match_ids) != len(set(match_ids)):
        raise PairPreflightError("The frozen knowledge bundle contains duplicate unit IDs")
    if not isinstance(guidance, dict) or set(guidance) != {"A", "E"}:
        raise PairPreflightError("Provide the predeclared A and E guidance conditions")
    if len({g.get("sha256") for g in guidance.values() if isinstance(g, dict)}) != 2:
        raise PairPreflightError("A and E guidance must be distinct versions")
    for row in guidance.values():
        if not isinstance(row, dict) or not isinstance(row.get("text"), str) or not row["text"].strip() \
                or hashlib.sha256(row["text"].encode()).hexdigest() != row.get("sha256"):
            raise PairPreflightError("Guidance text does not match its pinned digest")
    if context is not None and not isinstance(context, dict):
        raise PairPreflightError("Exercise context must be an object")
    if language not in {"zh", "en"}:
        raise PairPreflightError("Unsupported output language")
    context = context or {}
    try:
        examples = _training_examples(training_examples)
        normalized_objectives = _objectives(objectives)
        normalized_transcript = _transcript(transcript)
    except (TypeError, ValueError, KeyError) as exc:
        raise PairPreflightError("Scoring inputs or development examples failed validation") from exc
    try:
        references, retrieval = judge._knowledge(normalized_objectives, normalized_transcript, [], retrieval_bundle)
    except Exception as exc:
        raise PairPreflightError("The frozen knowledge bundle cannot be normalized") from exc
    if len(references) != len(matches):
        raise PairPreflightError("A selected knowledge item was omitted or merged during normalization")
    prompts = {arm: JUDGE_PROMPT.replace(BASE_GUIDANCE, row["text"], 1)
               for arm, row in guidance.items()}
    initial_payloads = _payloads(normalized_objectives, normalized_transcript, references, context, language,
                                 training_examples=examples)
    knowledge_only = _payloads(normalized_objectives, [], references, context, language, evidence={
        "by_objective": {row["objective_id"]: [] for row in normalized_objectives}}, training_examples=examples)
    if any(prompt_budget_report(prompt, payload, PROMPT_BUDGET)["over_budget"]
           for prompt in prompts.values() for payload in knowledge_only.values()):
        raise PairPreflightError("Pinned knowledge and rubric exceed the scoring budget before evidence preparation")
    initial_budgets = {
        arm: {obj_id: prompt_budget_report(prompt, payload, PROMPT_BUDGET)
              for obj_id, payload in initial_payloads.items()}
        for arm, prompt in prompts.items()
    }
    needs_evidence = any(report["over_budget"] for arm in initial_budgets.values() for report in arm.values())
    shared_evidence = None
    final_payloads = initial_payloads
    if needs_evidence:
        if checkpoint_dir is None:
            raise PairPreflightError("Long paired input requires a durable shared-evidence checkpoint directory")
        try:
            shared_evidence = judge.prepare_shared_evidence(
                objectives=objectives, transcript=transcript,
                checkpoint_dir=Path(checkpoint_dir) / "shared-evidence",
                checkpoint_scope=pair_id,
            )
        except Exception as exc:
            raise PairPreflightError("Shared transcript evidence could not be prepared") from exc
        final_payloads = _payloads(normalized_objectives, normalized_transcript, references, context,
                                   language, evidence=shared_evidence, training_examples=examples)

    final_budgets = {
        arm: {obj_id: prompt_budget_report(prompt, payload, PROMPT_BUDGET)
              for obj_id, payload in final_payloads.items()}
        for arm, prompt in prompts.items()
    }
    over = [(arm, obj_id) for arm, rows in final_budgets.items() for obj_id, report in rows.items()
            if report["over_budget"]]
    if over:
        raise PairPreflightError("The common paired evidence and pinned knowledge exceed the scoring budget")

    shared_hash = shared_evidence.get("provenance", {}).get("evidence_sha256") if shared_evidence else None
    input_binding = {"pair_id_sha256": hashlib.sha256(pair_id.encode()).hexdigest(),
                     "objectives_sha256": _fingerprint(normalized_objectives),
                     "transcript_sha256": _fingerprint(normalized_transcript),
                     "context_sha256": _fingerprint(context), "references_sha256": _fingerprint(references),
                     "retrieval_sha256": _fingerprint(retrieval), "retrieval_bundle_sha256": _fingerprint(retrieval_bundle),
                     "training_examples_sha256": _fingerprint(examples),
                     "shared_evidence_sha256": shared_hash, "language": language,
                     "model_sha256": _model_sha256(judge), "prompt_id": PROMPT_ID,
                     "guidance_sha256": {arm: row["sha256"] for arm, row in guidance.items()},
                     "common_stage": "shared_evidence" if shared_evidence else "full_transcript"}
    input_binding["binding_sha256"] = _fingerprint(input_binding)
    return {"status": "prepared", "binding": input_binding,
            "references": references, "retrieval": retrieval, "shared_evidence": shared_evidence,
            "guidance": guidance, "payload_sha256": _fingerprint(final_payloads),
            "budget": {arm: {obj_id: {k: row[k] for k in ("estimated_prompt_tokens", "max_prompt_tokens", "estimator")}
                             for obj_id, row in values.items()} for arm, values in final_budgets.items()}}


def run_pair(judge, *, pair_id: str, objectives: list[dict], transcript: list[dict],
             retrieval_bundle: dict, guidance: dict[str, dict], context: dict | None = None,
             language: str = "zh", checkpoint_dir: Path,
             execution_order: tuple[str, str] | list[str] = ("A", "E"),
             training_examples: list[dict] | None = None) -> dict[str, Any]:
    """Run both guidance versions with the same frozen retrieval and evidence."""
    checkpoint_dir = Path(checkpoint_dir)
    if checkpoint_dir.is_symlink():
        raise PairPreflightError("Paired checkpoint directory cannot be a symbolic link")
    checkpoint_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    checkpoint_dir.chmod(0o700)
    if list(execution_order) not in (["A", "E"], ["E", "A"]):
        return {"status": "preflight_failed", "pair_id_sha256": hashlib.sha256(pair_id.encode()).hexdigest(),
                "error_type": "PairPreflightError", "error": "Execution order must contain A and E exactly once"}
    try:
        prepared = prepare_pair(judge, pair_id=pair_id, objectives=objectives, transcript=transcript,
                                retrieval_bundle=retrieval_bundle, guidance=guidance, context=context,
                                language=language, checkpoint_dir=checkpoint_dir,
                                training_examples=training_examples)
    except PairPreflightError as exc:
        return {"status": "preflight_failed", "pair_id_sha256": hashlib.sha256(pair_id.encode()).hexdigest(),
                "error_type": type(exc).__name__, "error": str(exc)}

    arms = {}
    for arm in execution_order:
        guide = guidance[arm]
        try:
            result = judge.evaluate(objectives=objectives, transcript=transcript, references=None,
                                    retrieval_bundle=retrieval_bundle, context=context, language=language,
                                    guidance=guide, checkpoint_dir=checkpoint_dir / arm,
                                    checkpoint_scope=f"{pair_id}/{arm}",
                                    shared_evidence=prepared["shared_evidence"],
                                    training_examples=training_examples)
            arms[arm] = {"status": "complete", "result": result}
        except Exception as exc:
            arms[arm] = {"status": "failed", "error_type": type(exc).__name__}
        arms[arm]["call_audit"] = _call_audit(checkpoint_dir / arm)

    complete = all(row["status"] == "complete" for row in arms.values())
    shared_call_audit = _call_audit(checkpoint_dir / "shared-evidence")
    if complete:
        retrieval_hashes = {_fingerprint(row["result"]["retrieval"]) for row in arms.values()}
        reference_hashes = {row["result"]["provenance"]["references_sha256"] for row in arms.values()}
        evidence_hashes = {row["result"]["provenance"].get("shared_evidence_sha256") for row in arms.values()}
        payload_hashes = {row["result"]["provenance"].get("score_payload_sha256") for row in arms.values()}
        model_footprints = {_fingerprint({
            "configured_models": row["call_audit"]["configured_models"],
            "response_models": row["call_audit"]["response_models"],
        }) for row in arms.values()}
        returned_model_ids = {model for row in arms.values()
                              for model in row["call_audit"]["response_models"]}
        shared_model_footprint = _fingerprint({
            "configured_models": shared_call_audit["configured_models"],
            "response_models": shared_call_audit["response_models"],
        })
        if (len(retrieval_hashes) != 1 or len(reference_hashes) != 1
                or len(model_footprints) != 1
                or not returned_model_ids or "unreported" in returned_model_ids
                or (shared_call_audit["recorded_calls"] > 0
                    and (len(model_footprints) != 1 or shared_model_footprint not in model_footprints
                         or "unreported" in shared_call_audit["response_models"]))
                or payload_hashes != {prepared["payload_sha256"]} or evidence_hashes != {
                prepared["binding"]["shared_evidence_sha256"]}):
            complete = False
            status = "incomparable"
        else:
            status = "complete"
    else:
        status = "partial"
    return {"status": status, "pair_id_sha256": prepared["binding"]["pair_id_sha256"],
            "execution_order": list(execution_order),
            "binding": prepared["binding"], "payload_sha256": prepared["payload_sha256"],
            "budget": prepared["budget"], "shared_evidence_call_audit": shared_call_audit,
            "arms": arms,
            "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    temp = path.with_name(path.name + f".{os.getpid()}.{uuid.uuid4().hex}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        dfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if temp.exists():
            temp.unlink()


def _call_audit(folder: Path) -> dict[str, Any]:
    paths = sorted(folder.glob("call-*.json")) if folder.exists() else []
    records = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    return {"recorded_calls": len(records),
            "returned": sum(row.get("status") == "returned" for row in records),
            "failed": sum(row.get("status") == "failed" for row in records),
            "configured_models": sorted({str(row.get("model")) for row in records if row.get("model") is not None}),
            "response_models": sorted({str(row.get("response_model") or "unreported") for row in records
                                        if row.get("status") == "returned"}),
            "stages": {stage: sum(row.get("stage") == stage for row in records)
                       for stage in sorted({row.get("stage") for row in records})},
            "failure_types": sorted({row.get("error_type") for row in records if row.get("error_type")}),
            "call_record_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths},
            "checkpoint_file_sha256": {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(folder.glob("*.json"))
            } if folder.exists() else {}}


def _load_completed(final_path: Path, output_dir: Path, request_binding: str) -> dict[str, Any] | None:
    if not final_path.exists():
        return None
    saved = json.loads(final_path.read_text(encoding="utf-8"))
    if (saved.get("schema") != "theraskill_paired_attempt_v1"
            or saved.get("request_binding_sha256") != request_binding):
        raise ValueError("Existing paired result is bound to different inputs or versions")
    payload = saved.get("payload")
    if (not isinstance(payload, dict) or _fingerprint(payload) != saved.get("payload_sha256")
            or payload.get("status") != "complete"):
        raise ValueError("Existing paired result failed its integrity check")
    arms = payload.get("arms")
    if not isinstance(arms, dict) or set(arms) != {"A", "E"} or any(
            not isinstance(row, dict) or row.get("status") != "complete" for row in arms.values()):
        raise ValueError("Existing paired result has an incomplete or unexpected condition set")
    for arm in ("A", "E"):
        folder = output_dir / "checkpoints" / arm
        if _call_audit(folder) != payload["arms"][arm].get("call_audit"):
            raise ValueError("A completed paired call record is missing or has changed")
    shared = _call_audit(output_dir / "checkpoints" / "shared-evidence")
    if shared != payload.get("shared_evidence_call_audit"):
        raise ValueError("The shared evidence call record is missing or has changed")
    attempt_paths = sorted(output_dir.glob("attempt-*.json"))
    if not attempt_paths:
        raise ValueError("The completed paired result has no attempt record")
    matching = []
    for path in attempt_paths:
        envelope = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(envelope, dict) or envelope.get("schema") != "theraskill_paired_attempt_v1"
                or envelope.get("request_binding_sha256") != request_binding
                or not isinstance(envelope.get("payload"), dict)
                or _fingerprint(envelope.get("payload")) != envelope.get("payload_sha256")):
            raise ValueError("An earlier paired attempt is corrupted or belongs to different inputs")
        if envelope.get("payload_sha256") == saved.get("payload_sha256"):
            matching.append(path)
    if not matching:
        raise ValueError("The completed result does not match an immutable attempt record")
    return payload


def run_pair_and_save(judge, *, output_dir: Path, pair_id: str, objectives: list[dict],
                      transcript: list[dict], retrieval_bundle: dict, guidance: dict[str, dict],
                      context: dict | None = None, language: str = "zh",
                      execution_order: tuple[str, str] | list[str] = ("A", "E"),
                      training_examples: list[dict] | None = None) -> dict[str, Any]:
    """Durably save attempts and make a verified complete pair idempotent."""
    output_dir = Path(output_dir)
    if output_dir.is_symlink():
        raise ValueError("Paired result directory cannot be a symbolic link")
    output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    output_dir.chmod(0o700)
    final_path = output_dir / "pair.json"
    if not isinstance(guidance, dict) or set(guidance) != {"A", "E"} or any(
            not isinstance(row, dict) or not isinstance(row.get("text"), str)
            or hashlib.sha256(row["text"].encode()).hexdigest() != row.get("sha256")
            for row in guidance.values()):
        raise ValueError("A and E guidance text must match their declared digests")
    guide_hashes = {arm: {"declared": row["sha256"],
                          "actual": hashlib.sha256(row["text"].encode()).hexdigest()}
                    for arm, row in guidance.items()}
    request_binding = _fingerprint([pair_id, _fingerprint(objectives), _fingerprint(transcript),
                                    _fingerprint(context or {}), _fingerprint(retrieval_bundle), guide_hashes,
                                    _model_sha256(judge), PROMPT_ID,
                                    hashlib.sha256(JUDGE_PROMPT.encode()).hexdigest(),
                                    hashlib.sha256(EVIDENCE_PROMPT.encode()).hexdigest(), PROMPT_BUDGET,
                                    hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                    hashlib.sha256(Path(learning_judge_module.__file__).read_bytes()).hexdigest(),
                                    language, list(execution_order),
                                    _fingerprint(_training_examples(training_examples))])
    lock_path = output_dir / ".run-lock"
    lock = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another worker is running this paired assignment") from None
        complete = _load_completed(final_path, output_dir, request_binding)
        if complete is not None:
            return complete
        attempt_paths = sorted(output_dir.glob("attempt-*.json"))
        for path in attempt_paths:
            previous = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(previous, dict) or previous.get("schema") != "theraskill_paired_attempt_v1"
                    or previous.get("request_binding_sha256") != request_binding
                    or not isinstance(previous.get("payload"), dict)
                    or _fingerprint(previous.get("payload")) != previous.get("payload_sha256")):
                raise ValueError("An earlier paired attempt is corrupted or belongs to different inputs")
        attempt = max((int(path.stem.removeprefix("attempt-")) for path in attempt_paths), default=0) + 1
        payload = run_pair(judge, pair_id=pair_id, objectives=objectives, transcript=transcript,
                           retrieval_bundle=retrieval_bundle, guidance=guidance, context=context,
                           language=language, checkpoint_dir=output_dir / "checkpoints",
                           execution_order=execution_order, training_examples=training_examples)
        envelope = {"schema": "theraskill_paired_attempt_v1", "request_binding_sha256": request_binding,
                    "payload_sha256": _fingerprint(payload), "payload": payload}
        _atomic_json(output_dir / f"attempt-{attempt:04d}.json", envelope)
        if payload["status"] == "complete":
            _atomic_json(final_path, envelope)
        return payload
    finally:
        try:
            fcntl.flock(lock, fcntl.LOCK_UN)
        finally:
            os.close(lock)
