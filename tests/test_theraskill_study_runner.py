"""Synthetic plan tests for the resumable A/E executor."""
import copy
import fcntl
import hashlib
import json
import os

import pytest

from domains.theraskill.theraskill_simulation.learning_judge import EVIDENCE_PROMPT, LearningJudge, load_guidance
from domains.theraskill.theraskill_simulation.study_runner import StudyPlanError, _fingerprint, run_paired_plan


class Client:
    model = "synthetic-runner-test-model"
    temperature = 0
    max_output_tokens = 1024

    def __init__(self, calls):
        self.calls = calls

    def chat(self, prompt, payload, **options):
        self.last_response_model = self.model
        self.calls.append((prompt, copy.deepcopy(payload)))
        trainee = next(row for row in payload["transcript"] if row["role"] == "trainee")
        finding = {"observation": "observed", "rating": 4,
                   "rationale": "The trainee response addresses the stated topic.",
                   "transcript_evidence": [{"turn_id": trainee["turn_id"], "quote": trainee["text"]}],
                   "knowledge_evidence": [], "knowledge_note": "No selected source is needed for this fixture."}
        result = {"objective_id": payload["objective"]["objective_id"], **copy.deepcopy(finding),
                  "behaviors": [{"behavior_id": item["behavior_id"], **copy.deepcopy(finding)}
                                for item in payload["objective"]["behaviors"]],
                  "strengths": ["The response names the stated topic."],
                  "next_practice": ["Check whether the learner wishes to continue."]}
        return json.dumps(result, ensure_ascii=False)


def assignment(assignment_id, source_group, split="selection"):
    return {"assignment_id": assignment_id, "source_group": source_group, "split": split,
            "objectives": [{"id": "goal", "description": "Respond to the stated topic.",
                            "observable_behaviors": ["The response reflects the stated topic."]}],
            "transcript": [{"turn_id": "p1", "role": "patient", "text": "I want to discuss work."},
                           {"turn_id": "t1", "role": "trainee", "text": "You want to discuss work."}],
            "retrieval_bundle": {"index_id": "frozen-synthetic", "knowledge_sha256": "b" * 64,
                                 "retrieval_mode": "explicit_skip", "matches": []},
            "context": {"scope": "target_turn", "source_kind": "software_test_fixture",
                        "target_turn_id": "t1"}, "language": "en"}


def visibility_locks(rows):
    return {row["assignment_id"]: {"source_group": row["source_group"], "split": row["split"],
            "visible_sha256": _fingerprint({"transcript": row["transcript"], "context": row["context"]})}
            for row in rows}


def guidance_pair():
    fixed = load_guidance()
    revised_text = fixed["text"] + "\nSynthetic test addition about preserving an explicitly named topic."
    revised = {**fixed, "text": revised_text, "sha256": hashlib.sha256(revised_text.encode()).hexdigest()}
    return {"A": fixed, "E": revised}


def test_frozen_plan_balances_order_hides_source_labels_and_resumes(tmp_path):
    calls = []
    def factory():
        return LearningJudge(tmp_path, tmp_path / "unused", client=Client(calls), retrieve=lambda *_a, **_k: None)

    rows = [assignment("item-1", "group-1"), assignment("item-2", "group-2")]
    options = {"assignments": rows, "guidance": guidance_pair(), "output_dir": tmp_path / "study",
               "visibility_manifest": visibility_locks(rows),
               "design_id": "synthetic-preflight", "seed": 39, "workers": 1}
    first = run_paired_plan(factory, **options)
    assert first["status"] == "complete" and first["assigned"] == 2
    assert first["status_counts"]["complete"] == 2
    assert first["recorded_calls"] == 4 and len(calls) == 4
    orders = [row["execution_order"] for row in first["assignments"]]
    assert sorted(orders) == [["A", "E"], ["E", "A"]]
    manifest_text = (tmp_path / "study" / "run-manifest.json").read_text()
    assert "group-1" not in manifest_text and "group-2" not in manifest_text

    resumed = run_paired_plan(factory, **options)
    assert resumed == first
    assert len(calls) == 4


def test_plan_rejects_source_group_leakage_and_changed_resume_input(tmp_path):
    calls = []
    def factory():
        return LearningJudge(tmp_path, tmp_path / "unused", client=Client(calls), retrieve=lambda *_a, **_k: None)
    rows = [assignment("item-1", "same-source", "development"),
            assignment("item-2", "same-source", "confirmatory")]
    with pytest.raises(StudyPlanError, match="cannot cross"):
        run_paired_plan(factory, assignments=rows, guidance=guidance_pair(), visibility_manifest={},
                        output_dir=tmp_path / "leak",
                        design_id="synthetic-preflight", seed=3)
    assert calls == []

    rows = [assignment("item-1", "same-source", "selection")]
    options = {"assignments": rows, "guidance": guidance_pair(), "output_dir": tmp_path / "bound",
               "visibility_manifest": visibility_locks(rows), "design_id": "synthetic-preflight", "seed": 3}
    run_paired_plan(factory, **options)
    changed = copy.deepcopy(rows)
    changed[0]["transcript"][0]["text"] = "Changed after the run was frozen."
    with pytest.raises(StudyPlanError, match="independent source lock"):
        run_paired_plan(factory, **{**options, "assignments": changed})


def test_plan_rejects_unbounded_workers_and_invalid_guidance_before_calls(tmp_path):
    calls = []
    factory = lambda: LearningJudge(tmp_path, tmp_path / "unused", client=Client(calls))
    with pytest.raises(StudyPlanError, match="between one and four"):
        run_paired_plan(factory, assignments=[assignment("one", "g")], guidance=guidance_pair(),
                        visibility_manifest=visibility_locks([assignment("one", "g")]),
                        output_dir=tmp_path / "workers", design_id="test", seed=1, workers=5)
    guidance = guidance_pair()
    guidance["A"] = {**guidance["A"], "text": "stale content"}
    with pytest.raises(StudyPlanError, match="digest"):
        run_paired_plan(factory, assignments=[assignment("one", "g")], guidance=guidance,
                        visibility_manifest=visibility_locks([assignment("one", "g")]),
                        output_dir=tmp_path / "guidance", design_id="test", seed=1)
    assert calls == []


def test_few_shot_annotations_require_a_disjoint_frozen_development_group(tmp_path):
    calls = []
    def factory():
        return LearningJudge(tmp_path, tmp_path / "unused", client=Client(calls), retrieve=lambda *_a, **_k: None)

    row = assignment("heldout-1", "audit-family", "audit")
    row["training_examples"] = [{"id": "dev-note-1", "source_group": "dev-family", "split": "development",
                                 "value": {"objective_id": "goal", "error_type": "cue_mismatch",
                                           "reason": "Synthetic development-only reason."}}]
    groups = {"audit-family": "audit", "dev-family": "development"}
    source_manifest = {"groups": groups, "sha256": _fingerprint(groups)}
    options = {"assignments": [row], "guidance": guidance_pair(),
               "visibility_manifest": visibility_locks([row]), "source_split_manifest": source_manifest,
               "output_dir": tmp_path / "with-development-examples", "design_id": "few-shot-check",
               "seed": 20, "workers": 1}
    result = run_paired_plan(factory, **options)
    assert result["status"] == "complete"
    assert result["recorded_calls"] == 2
    assert result["assignments"][0]["status"] == "complete"
    assert "dev-family" not in (tmp_path / "with-development-examples" / "run-manifest.json").read_text()
    scored = [payload for prompt, payload in calls if prompt != EVIDENCE_PROMPT]
    assert len(scored) == 2 and scored[0]["training_examples"] == scored[1]["training_examples"]
    assert scored[0]["training_examples"][0]["example_id"] == "development-example-1"

    bad = copy.deepcopy(row)
    bad["training_examples"][0]["source_group"] = "audit-family"
    with pytest.raises(StudyPlanError, match="development split"):
        run_paired_plan(factory, **{**options, "assignments": [bad],
                                    "visibility_manifest": visibility_locks([bad]),
                                    "output_dir": tmp_path / "leaking-development-example"})

    with pytest.raises(StudyPlanError, match="split manifest is required"):
        run_paired_plan(factory, **{**options, "source_split_manifest": None,
                                    "output_dir": tmp_path / "unbound-development-example"})
    assert len(calls) == 2


def test_study_output_symlink_is_rejected_before_judge_factory(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    target.chmod(0o755)
    alias = tmp_path / "alias"
    alias.symlink_to(target, target_is_directory=True)
    constructed = []
    def factory():
        constructed.append(True)
        return LearningJudge(tmp_path, tmp_path / "unused", client=Client([]))
    rows = [assignment("single", "group")]
    with pytest.raises(StudyPlanError, match="cannot be a symbolic link"):
        run_paired_plan(factory, assignments=rows, guidance=guidance_pair(),
                        visibility_manifest=visibility_locks(rows), output_dir=alias,
                        design_id="symlink-preflight", seed=1)
    assert target.stat().st_mode & 0o777 == 0o755
    assert constructed == []


def test_study_run_lock_rejects_a_second_concurrent_resume(tmp_path):
    output = tmp_path / "locked-study"
    output.mkdir()
    lock_fd = os.open(output / ".study-run-lock", os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    constructed = []
    def factory():
        constructed.append(True)
        return LearningJudge(tmp_path, tmp_path / "unused", client=Client([]))
    rows = [assignment("single", "group")]
    try:
        with pytest.raises(StudyPlanError, match="already running"):
            run_paired_plan(factory, assignments=rows, guidance=guidance_pair(),
                            visibility_manifest=visibility_locks(rows), output_dir=output,
                            design_id="concurrent-preflight", seed=1)
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)
    assert constructed == []


def test_workers_must_match_the_frozen_judge_configuration(tmp_path):
    calls = []
    made = []
    def factory():
        model = "frozen-model" if not made else "worker-drift-model"
        made.append(model)
        client = Client(calls)
        client.model = model
        return LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    rows = [assignment("one", "group")]
    result = run_paired_plan(factory, assignments=rows, guidance=guidance_pair(),
                             visibility_manifest=visibility_locks(rows), output_dir=tmp_path / "model-drift",
                             design_id="model-drift-check", seed=1)
    assert result["status"] == "partial"
    assert result["status_counts"]["runner_failed"] == 1
    assert result["assignments"][0]["error_type"] == "StudyPlanError"
    assert calls == []
