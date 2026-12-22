import copy
import hashlib
import json

import pytest

from domains.theraskill.theraskill_simulation.learning_judge import EVIDENCE_PROMPT, LearningJudge, load_guidance
from domains.theraskill.theraskill_simulation.paired_evaluation import PairPreflightError, run_pair, run_pair_and_save


OBJECTIVES = [{"id":"response", "description":"Assess response to the client's expressed preference.",
               "observable_behaviors":["Reflects the stated preference", "Checks understanding"]}]
TRANSCRIPT = [{"turn_id":"p1", "role":"patient", "text":"I want to discuss the housework today."},
              {"turn_id":"t1", "role":"trainee", "text":"It sounds important to discuss the housework. Did I understand?"}]
REFERENCE = {"unit_id":"card-1", "text":"First reflect the client's stated priority. Do not infer an unstated motive."}
RETRIEVAL = {"matches":[REFERENCE], "index_id":"snapshot-7", "knowledge_sha256":"a" * 64,
             "retrieval_mode":"frozen_selection"}


def guides():
    initial = load_guidance()
    text = initial["text"] + "\nPaired test guidance says to distinguish reflecting a priority from making an inference."
    evolved = {**initial, "text":text, "sha256":hashlib.sha256(text.encode()).hexdigest()}
    return {"A":initial, "E":evolved}


def result_for(payload):
    trainee = next(row for row in payload["transcript"] if row["role"] in {"trainee", "therapist"})
    finding = {"observation":"observed", "rating":4, "rationale":"The response names a stated preference.",
               "transcript_evidence":[{"turn_id":trainee["turn_id"], "quote":trainee["text"][:35]}],
               "knowledge_evidence":[], "knowledge_note":"The reference is not needed to support this judgment."}
    if payload["references"]:
        reference = payload["references"][0]
        finding["knowledge_evidence"] = [{"unit_id":reference["unit_id"], "quote":reference["text"]}]
        finding["knowledge_note"] = ""
    return {"objective_id":payload["objective"]["objective_id"], **copy.deepcopy(finding),
            "behaviors":[{"behavior_id":row["behavior_id"], **copy.deepcopy(finding)}
                         for row in payload["objective"]["behaviors"]],
            "strengths":["The response restates the expressed priority."],
            "next_practice":["Check whether the client wants to continue with this topic."]}


class Client:
    model = "test-paired-model"
    temperature = 0
    max_output_tokens = 2048
    def __init__(self):
        self.calls = []
        self.evidence_calls = 0

    def chat(self, prompt, payload, **kwargs):
        self.last_response_model = self.model
        self.calls.append((prompt, copy.deepcopy(payload)))
        if prompt == EVIDENCE_PROMPT:
            self.evidence_calls += 1
            evidence = []
            for row in reversed(payload["transcript"]):
                if row["role"] in {"trainee", "therapist"}:
                    evidence.append({"turn_id":row["turn_id"], "quote":row["text"][:120]})
                    break
            return json.dumps({"evidence":evidence}, ensure_ascii=False)
        return json.dumps(result_for(payload), ensure_ascii=False)


def test_paired_run_uses_common_snapshot_and_is_resumable(tmp_path):
    client = Client()
    live = []
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client,
                          retrieve=lambda *a, **k: live.append((a, k)))
    output = tmp_path / "run" / "pair-a"
    first = run_pair_and_save(judge, output_dir=output, pair_id="source-a/item-1",
                              objectives=OBJECTIVES, transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL,
                              guidance=guides(), context={"scope":"target turn"})
    assert first["status"] == "complete"
    assert len(client.calls) == 2 and client.evidence_calls == 0 and live == []
    assert first["arms"]["A"]["result"]["retrieval"] == first["arms"]["E"]["result"]["retrieval"]
    assert first["arms"]["A"]["result"]["provenance"]["references_sha256"] == \
           first["arms"]["E"]["result"]["provenance"]["references_sha256"]
    assert first["arms"]["A"]["result"]["calls"][0]["input_sha256"] == \
           first["arms"]["E"]["result"]["calls"][0]["input_sha256"]
    assert first == run_pair_and_save(judge, output_dir=output, pair_id="source-a/item-1",
                                      objectives=OBJECTIVES, transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL,
                                      guidance=guides(), context={"scope":"target turn"})
    assert len(client.calls) == 2
    with pytest.raises(ValueError, match="different inputs"):
        run_pair_and_save(judge, output_dir=output, pair_id="source-a/item-1",
                          objectives=OBJECTIVES, transcript=TRANSCRIPT + [{"turn_id":"p2", "role":"patient", "text":"More."}],
                          retrieval_bundle=RETRIEVAL, guidance=guides(), context={"scope":"target turn"})


def test_long_pair_selects_evidence_once_and_shares_it_before_scoring(tmp_path):
    client = Client()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    transcript = [{"turn_id":f"t{i}", "role":"trainee" if i % 2 else "patient",
                   "text":"练习中的长轮次" * 22} for i in range(420)]
    result = run_pair_and_save(judge, output_dir=tmp_path / "long-pair", pair_id="source-long/item-2",
                               objectives=OBJECTIVES, transcript=transcript, retrieval_bundle=RETRIEVAL,
                               guidance=guides())
    assert result["status"] == "complete", {arm: {key: value for key, value in row.items()
                                                    if key != "result"}
                                             for arm, row in result["arms"].items()}
    output = tmp_path / "long-pair"
    assert ((output / "checkpoints" / "shared-evidence").stat().st_mode & 0o777) == 0o700
    assert client.evidence_calls > 1
    evidence_hashes = {row["result"]["provenance"]["shared_evidence_sha256"] for row in result["arms"].values()}
    assert len(evidence_hashes) == 1 and None not in evidence_hashes
    assert result["arms"]["A"]["result"]["calls"][0]["input_sha256"] == \
           result["arms"]["E"]["result"]["calls"][0]["input_sha256"]
    assert result["arms"]["A"]["result"]["calls"][0]["stage"] == "objective_feedback_from_evidence"


def test_pair_stops_before_scoring_when_frozen_knowledge_cannot_fit(tmp_path):
    client = Client()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    large_bundle = {**RETRIEVAL, "matches":[{"unit_id":f"u{i}", "text":"知识材料" * 1400} for i in range(6)]}
    result = run_pair_and_save(judge, output_dir=tmp_path / "too-large", pair_id="source-z/item-4",
                               objectives=OBJECTIVES, transcript=TRANSCRIPT, retrieval_bundle=large_bundle,
                               guidance=guides())
    assert result["status"] == "preflight_failed", result
    assert client.calls == []


def test_completed_pair_rejects_stale_guidance_and_tampered_call_record(tmp_path):
    client = Client()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    output = tmp_path / "integrity-pair"
    run_pair_and_save(judge, output_dir=output, pair_id="source-i/item-7", objectives=OBJECTIVES,
                      transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())
    stale = guides()
    stale["E"]["text"] += " Changed text without updating the declared digest."
    with pytest.raises(ValueError, match="match their declared digests"):
        run_pair_and_save(judge, output_dir=output, pair_id="source-i/item-7", objectives=OBJECTIVES,
                          transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=stale)

    call_record = next((output / "checkpoints" / "A").glob("call-*.json"))
    call_record.write_text(call_record.read_text() + " ")
    with pytest.raises(ValueError, match="call record is missing or has changed"):
        run_pair_and_save(judge, output_dir=output, pair_id="source-i/item-7", objectives=OBJECTIVES,
                          transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())


def test_development_few_shot_context_is_identical_in_both_paired_arms(tmp_path):
    client = Client()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    examples = [{"id": "private-id", "source_group": "development-family", "split": "development",
                 "value": {"objective_id": "response", "error_type": "cue_mismatch",
                           "excerpt": "An unrelated earlier cue.", "reason": "Training explanation only."}}]
    result = run_pair_and_save(judge, output_dir=tmp_path / "few-shot-pair", pair_id="source-few/item-8",
        objectives=OBJECTIVES, transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL,
        guidance=guides(), training_examples=examples)
    assert result["status"] == "complete", result
    calls = {arm: result["arms"][arm]["result"]["calls"][0] for arm in ("A", "E")}
    assert calls["A"]["input_sha256"] == calls["E"]["input_sha256"]
    assert result["arms"]["A"]["result"]["provenance"]["score_payload_sha256"] == result["payload_sha256"]
    assert result["arms"]["E"]["result"]["provenance"]["score_payload_sha256"] == result["payload_sha256"]
    payloads = [payload for prompt, payload in client.calls if prompt != EVIDENCE_PROMPT]
    assert len(payloads) == 2 and payloads[0]["training_examples"] == payloads[1]["training_examples"]
    assert "private-id" not in json.dumps(payloads) and "development-family" not in json.dumps(payloads)


def test_interrupted_arm_resumes_without_repeating_the_completed_arm(tmp_path):
    class IntermittentClient(Client):
        fail_e = True
        def chat(self, prompt, payload, **kwargs):
            if "Paired test guidance says" in prompt and self.fail_e:
                self.calls.append((prompt, copy.deepcopy(payload)))
                self.fail_e = False
                raise TimeoutError("private endpoint diagnostic")
            return super().chat(prompt, payload, **kwargs)

    client = IntermittentClient()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    output = tmp_path / "recoverable-pair"
    first = run_pair_and_save(judge, output_dir=output, pair_id="source-r/item-5", objectives=OBJECTIVES,
                              transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())
    assert first["status"] == "partial" and first["arms"]["A"]["status"] == "complete"
    before = len(client.calls)
    second = run_pair_and_save(judge, output_dir=output, pair_id="source-r/item-5", objectives=OBJECTIVES,
                               transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())
    assert second["status"] == "complete"
    assert len(client.calls) == before + 1
    assert len(list(output.glob("attempt-*.json"))) == 2 and (output / "pair.json").exists()


def test_tampered_completed_pair_is_rejected_on_resume(tmp_path):
    client = Client()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    output = tmp_path / "tampered-pair"
    run_pair_and_save(judge, output_dir=output, pair_id="source-x/item-6", objectives=OBJECTIVES,
                      transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())
    saved = json.loads((output / "pair.json").read_text())
    saved["payload"]["status"] = "partial"
    (output / "pair.json").write_text(json.dumps(saved))
    with pytest.raises(ValueError, match="integrity check"):
        run_pair_and_save(judge, output_dir=output, pair_id="source-x/item-6", objectives=OBJECTIVES,
                          transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())


def test_result_directory_symlink_is_rejected_without_changing_target_permissions(tmp_path):
    target = tmp_path / "real-output"
    target.mkdir()
    target.chmod(0o755)
    alias = tmp_path / "output-link"
    alias.symlink_to(target, target_is_directory=True)
    client = Client()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    with pytest.raises(ValueError, match="cannot be a symbolic link"):
        run_pair_and_save(judge, output_dir=alias, pair_id="source-symlink/item-1", objectives=OBJECTIVES,
                          transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())
    assert target.stat().st_mode & 0o777 == 0o755
    assert not client.calls


def test_checkpoint_directory_is_private_and_symlinked_checkpoints_are_rejected(tmp_path):
    client = Client()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    output = tmp_path / "private-pair"
    result = run_pair_and_save(judge, output_dir=output, pair_id="source-private/item-2",
                               objectives=OBJECTIVES, transcript=TRANSCRIPT,
                               retrieval_bundle=RETRIEVAL, guidance=guides())
    assert result["status"] == "complete"
    assert (output.stat().st_mode & 0o777) == 0o700
    assert ((output / "checkpoints").stat().st_mode & 0o777) == 0o700
    assert all(((output / "checkpoints" / arm).stat().st_mode & 0o777) == 0o700 for arm in ("A", "E"))
    call_file = next((output / "checkpoints" / "A").glob("call-*.json"))
    assert (call_file.stat().st_mode & 0o777) == 0o600

    target = tmp_path / "shared-checkpoints"
    target.mkdir()
    target.chmod(0o755)
    alias = tmp_path / "checkpoint-link"
    alias.symlink_to(target, target_is_directory=True)
    before = len(client.calls)
    with pytest.raises(PairPreflightError, match="cannot be a symbolic link"):
        run_pair(judge, checkpoint_dir=alias, pair_id="source-private/item-3", objectives=OBJECTIVES,
                 transcript=TRANSCRIPT, retrieval_bundle=RETRIEVAL, guidance=guides())
    assert target.stat().st_mode & 0o777 == 0o755
    assert len(client.calls) == before


def test_pair_marks_provider_model_mismatch_incomparable(tmp_path):
    class SwitchingProviderClient(Client):
        model = "same-configured-alias"
        def chat(self, prompt, payload, **kwargs):
            output = super().chat(prompt, payload, **kwargs)
            self.last_response_model = "served-A" if "Paired test guidance says" not in prompt else "served-E"
            return output

    client = SwitchingProviderClient()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    result = run_pair_and_save(judge, output_dir=tmp_path / "provider-mismatch", pair_id="source-model/item-4",
                               objectives=OBJECTIVES, transcript=TRANSCRIPT,
                               retrieval_bundle=RETRIEVAL, guidance=guides())
    assert result["status"] == "incomparable"
    assert result["arms"]["A"]["call_audit"]["response_models"] == ["served-A"]
    assert result["arms"]["E"]["call_audit"]["response_models"] == ["served-E"]
    assert not (tmp_path / "provider-mismatch" / "pair.json").exists()


def test_pair_without_provider_response_model_is_not_research_complete(tmp_path):
    class UnreportedClient(Client):
        def chat(self, prompt, payload, **kwargs):
            output = super().chat(prompt, payload, **kwargs)
            self.last_response_model = None
            return output

    client = UnreportedClient()
    judge = LearningJudge(tmp_path, tmp_path / "unused", client=client, retrieve=lambda *_a, **_k: None)
    result = run_pair_and_save(judge, output_dir=tmp_path / "unreported-model", pair_id="source-model/item-5",
                               objectives=OBJECTIVES, transcript=TRANSCRIPT,
                               retrieval_bundle=RETRIEVAL, guidance=guides())
    assert result["status"] == "incomparable"
    assert result["arms"]["A"]["call_audit"]["response_models"] == ["unreported"]
